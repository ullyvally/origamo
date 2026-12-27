"""Supervised multi-arm AI007 training session with a composite puzzle score.

The session trains one arm (model) at a time and, on a fixed cadence, scores the
current checkpoint on a fixed held-out puzzle suite.  It prints a live status
line, writes the same state to files, abandons an arm that stops improving or
that degrades, and moves on to the next arm until the session time budget runs
out.  Nothing here starts implicitly: it is a standalone tool you run by hand.

Score
-----
Score is summed over every puzzle in the suite (default: five levels x eight
held-out seeds).  Per puzzle::

    solved            -> +SOLVE_VALUE                              (100000)
    solved, faster    -> +TICKS_VALUE * (max_ticks - ticks)/max_ticks
    always            -> +FILL_VALUE * progress                    (0..100)

``SOLVE_VALUE`` dwarfs the total partial-fill credit of any real suite
(``FILL_VALUE * puzzles`` is a few thousand), so filling forty puzzles to 90%
never outranks solving one.  Solving is king, ticks are the secondary reward,
partial fill is minor credit - exactly the requested shape.

The score is deterministic on a given checkpoint: selection is argmax (the
policy's mode), so a repeated score with no training in between is identical.

Auto-stop
---------
An arm is abandoned when either

  * ``best`` score has not improved for ``--plateau-minutes`` (default 60), or
  * the score fell below ``best`` by more than ``--degrade-margin`` (or
    ``--degrade-fraction`` of ``best``) for ``--degrade-snapshots`` in a row.

A per-arm budget (``--arm-minutes``) and the session budget
(``--session-minutes``) also end an arm so all arms get tried.

Supervision
-----------
Ctrl+C ends the current training chunk and then the whole session (the session
summary is still written).  You can also create a marker file to steer without
touching the terminal:

  * ``<session-dir>/STOP-ARM``     abandon the current arm, try the next
  * ``<session-dir>/STOP-SESSION`` end the session

Files (under ``--session-dir``)::

    session_status.txt     human-readable live status (append on every snapshot)
    session_status.json    machine-readable current state
    session_metrics.jsonl  one record per snapshot, including per-puzzle rows
    session_summary.json   per-arm outcome at the end
    <arm>/                 a normal AI007 model directory (config, checkpoints,
                           wins, info/session_training.log)

Usage (from ``python/ai``)::

    python session.py --session-dir models/_session1 --session-minutes 300
"""
from __future__ import annotations

import argparse
import contextlib
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from origamo_ai.ai007 import AI007Config
from origamo_ai.ai007_train import (append_jsonl, atomic_json, epsilon, initialize,
                                    restore, run, select)
from origamo_ai.candidate_options import CandidateOptionEnvironment, visible_state

SOLVE_VALUE = 100_000.0
TICKS_VALUE = 100_000.0
FILL_VALUE = 100.0

# Ordered arms tried when the current one is abandoned.  Each entry overrides the
# shared v3 recipe from :func:`build_config`.
DEFAULT_ARMS = (
    ("v3-t010", {}),
    ("v3-t010-lr3e4", {"learning_rate": 3e-4}),
    ("v3-t010-h256", {"hidden_dim": 256}),
    ("v3-t005-p24", {"extraction_temperature": 0.05, "acceptance_proposal": 24}),
)


def _hms(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return "%02d:%02d:%02d" % (seconds // 3600, (seconds // 60) % 60, seconds % 60)


def _iso(seconds: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def build_config(args) -> AI007Config:
    """The shared v3 recipe every arm overrides."""
    evaluation_end = args.eval_seed_start + max(0, args.suite_seeds - 1)
    config = AI007Config(
        architecture="candidate_double_dqn_v3",
        hidden_dim=128, attention_layers=2, n_step=3,
        reward_mode="terminal_potential", time_cost_per_tick=-1e-4,
        replay_positive_fraction=.25, replay_placement_fraction=.25,
        training_levels=list(args.levels), evaluation_levels=list(args.levels),
        training_difficulty=0, evaluation_difficulty=0,
        training_seed_start=1, training_seed_end=3999999999,
        evaluation_seed_start=args.eval_seed_start, evaluation_seed_end=evaluation_end,
        max_episode_ticks=5000, checkpoint_interval_options=1000,
        epsilon_decay_options=args.epsilon_decay, warmup_options=250,
        extraction="softmax", extraction_temperature=args.temperature,
    )
    return config.validate()


def build_suite(args) -> list[tuple[int, int]]:
    """Fixed (level, seed) puzzles scored after every snapshot."""
    return [(level, args.eval_seed_start + index)
            for level in args.levels for index in range(args.suite_seeds)]


def score_suite(learner, data: str, suite: list[tuple[int, int]], threads: int,
                instances: int, max_decisions: int = 1500,
                stall_options: int = 300) -> dict:
    """Composite score of the current policy over a fixed puzzle suite.

    Deterministic: extraction is forced to argmax for the duration, so the score
    compares checkpoints rather than sampling luck.

    Each puzzle is capped at ``max_decisions`` option decisions (and at the
    simulator's own tick limit).  A policy that idles with short waits can
    otherwise take one decision per tick and make one snapshot's evaluation take
    far longer than a training chunk; the cap bounds that cost.  ``stall_options``
    drops a puzzle that makes no tick progress for that many decisions, which
    should never happen but cannot be allowed to spin.
    """
    config = learner.config
    saved_extraction = config.extraction
    config.extraction = "argmax"
    rng = random.Random(0)
    rows = []
    try:
        width = max(1, min(instances, len(suite)))
        with CandidateOptionEnvironment(width, threads, data_dir=data,
                                        gamma_per_tick=config.gamma_per_tick,
                                        history_length=config.history_length) as env:
            for base in range(0, len(suite), width):
                wave = suite[base:base + width]
                ids = np.arange(len(wave), dtype=np.uint32)
                seeds = np.asarray([seed for _level, seed in wave], dtype=np.uint32)
                levels = np.asarray([level for level, _seed in wave], dtype=np.uint32)
                env.reset_selected(ids, seeds, levels, config.evaluation_difficulty,
                                   config.max_episode_ticks)
                active = set(range(len(wave)))
                rejected = [set() for _ in wave]
                decisions = [0] * len(wave)
                truncated = [False] * len(wave)
                last_tick = [int(env.observation.global_state[i, 3]) for i in range(len(wave))]
                stalled = [0] * len(wave)
                while active:
                    order = sorted(active)
                    states = [visible_state(env.observation, i) for i in order]
                    histories = [env.history(i) for i in order]
                    candidates = env.candidates()
                    choice = select(learner, states, histories, [candidates[i] for i in order],
                                    [0.0] * len(order), rng, True,
                                    rejected=[rejected[i] for i in order] if config.rejection_mask else None)
                    options, exec_ids = [], []
                    for slot, i in enumerate(order):
                        if choice[slot] is None:
                            active.discard(i)
                            continue
                        options.append(choice[slot])
                        exec_ids.append(i)
                    if not options:
                        break
                    transitions = env.execute(options, np.asarray(exec_ids, dtype=np.uint32))
                    for i, transition in zip(exec_ids, transitions):
                        if config.rejection_mask and transition.placement_rejected:
                            rejected[i].add(transition.candidate.key())
                        decisions[i] += 1
                        tick = int(env.observation.global_state[i, 3])
                        stalled[i] = stalled[i] + 1 if tick == last_tick[i] else 0
                        last_tick[i] = tick
                        if transition.terminated or transition.truncated:
                            active.discard(i)
                        elif decisions[i] >= max_decisions or stalled[i] >= stall_options:
                            truncated[i] = True
                            active.discard(i)
                results = env.env.sim.results()
                for i, (level, seed) in enumerate(wave):
                    result = results[i]
                    victory = bool(result["success"])
                    ticks = int(result["ticks_executed"])
                    progress = float(env.env.progress(env.observation)[i])
                    score = puzzle_score(victory, ticks, progress, config.max_episode_ticks)
                    rows.append({"level": int(level), "seed": int(seed), "victory": victory,
                                 "ticks": ticks, "progress": progress, "score": score,
                                 "decisions": decisions[i], "truncated": truncated[i]})
    finally:
        config.extraction = saved_extraction
    solved_ticks = [row["ticks"] for row in rows if row["victory"]]
    return {"score": int(round(sum(row["score"] for row in rows))),
            "solved": sum(1 for row in rows if row["victory"]),
            "puzzles": len(rows),
            "mean_progress": sum(row["progress"] for row in rows) / max(1, len(rows)),
            "mean_ticks": sum(solved_ticks) / len(solved_ticks) if solved_ticks else None,
            "truncated": sum(1 for row in rows if row["truncated"]),
            "rows": rows}


def puzzle_score(victory: bool, ticks: int, progress: float, max_ticks: int) -> float:
    """Composite score for one puzzle.  Solving dominates ticks dominates fill."""
    score = FILL_VALUE * progress
    if victory:
        remaining = max(0.0, max_ticks - ticks) / max(1, max_ticks)
        score += SOLVE_VALUE + TICKS_VALUE * remaining
    return score


def _marker(session_dir: Path, name: str) -> bool:
    return (session_dir / name).exists()


def _status_lines(args, arm_index, arm_count, name, snapshots, planned, temperature,
                  state, start_report, best_report, report, options, rate, eps_value,
                  no_improve, degraded_streak, session_elapsed) -> list[str]:
    mean_ticks = "-" if report["mean_ticks"] is None else "%d" % round(report["mean_ticks"])
    return [
        "=== [%s / %s]  arm %d/%d %s  progress %d/%d  temp %.2f  %s ===" % (
            _hms(session_elapsed), _hms(args.session_minutes * 60), arm_index, arm_count,
            name, snapshots, planned, temperature, state),
        "    score  start %d (%d/%d solved)  max %d (%d/%d solved)  now %d (%d/%d solved)" % (
            start_report["score"], start_report["solved"], start_report["puzzles"],
            best_report["score"], best_report["solved"], best_report["puzzles"],
            report["score"], report["solved"], report["puzzles"]),
        "    fill   %.1f%%  mean_ticks %s  options %d (%.1f/s)  eps %.3f  eval-trunc %d/%d" % (
            report["mean_progress"] * 100.0, mean_ticks, options, rate, eps_value,
            report.get("truncated", 0), report["puzzles"]),
        "    stop   no-improve %s / %s   degraded %d/%d" % (
            _hms(no_improve), _hms(args.plateau_minutes * 60), degraded_streak, args.degrade_snapshots),
    ]


def _run_arm(args, name, arm_dir: Path, device: str, session_dir: Path, suite, arm_index,
             arm_count, planned, session_start, session_deadline) -> dict:
    started = time.time()
    arm_deadline = min(started + args.arm_minutes * 60, session_deadline)
    config, learner, _, counters = restore(arm_dir, device, load_replay=False)
    options_start = counters["options"]
    start_report = best_report = None
    best_time = started
    degraded_streak = snapshots = 0
    stop_reason = "arm-budget"
    try:
        start_report = score_suite(learner, args.data, suite, args.threads, args.eval_instances,
                                   args.eval_max_decisions, args.eval_stall_options)
        best_report = start_report
        lines = _status_lines(args, arm_index, arm_count, name, snapshots, planned,
                              config.extraction_temperature, "baseline", start_report,
                              best_report, start_report, options_start, 0.0,
                              epsilon(config, options_start), 0.0, 0, time.time() - session_start)
        _emit(session_dir, args, arm_dir, name, "baseline", lines)
        last_snapshot = time.time()
        while True:
            if _marker(session_dir, "STOP-SESSION"):
                stop_reason = "stop-session"
                break
            if _marker(session_dir, "STOP-ARM"):
                stop_reason = "stop-arm"
                break
            if time.time() >= session_deadline:
                stop_reason = "session-time"
                break
            if time.time() >= arm_deadline:
                stop_reason = "arm-budget"
                break
            log_path = arm_dir / "info" / "session_training.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with log_path.open("a", encoding="utf-8") as log, contextlib.redirect_stdout(log):
                    training = run(arm_dir, args.data, device, args.instances, args.threads,
                                   args.chunk_options, seed=args.seed)
            except RuntimeError as error:
                stop_reason = "fault: %s" % error
                break
            if training.get("interrupted"):
                stop_reason = "interrupted"
                break
            options = training["options"]
            if time.time() - last_snapshot < args.snapshot_seconds:
                print("[%s] %-16s training  options %d  eps %.3f" % (
                    _hms(time.time() - session_start), name, options,
                    epsilon(config, options)), flush=True)
                continue
            last_snapshot = time.time()
            snapshots += 1
            elapsed = time.time() - started
            rate = (options - options_start) / max(elapsed, 1e-9)
            config, learner, _, counters = restore(arm_dir, device, load_replay=False)
            report = score_suite(learner, args.data, suite, args.threads, args.eval_instances,
                                 args.eval_max_decisions, args.eval_stall_options)
            score = report["score"]
            if best_report is None or score > best_report["score"]:
                best_report = report
                best_time = time.time()
                degraded_streak = 0
            else:
                floor = best_report["score"] - max(args.degrade_margin,
                                                   args.degrade_fraction * abs(best_report["score"]))
                degraded_streak = degraded_streak + 1 if score < floor else 0
            no_improve = time.time() - best_time
            record = {"arm": name, "arm_index": arm_index, "snapshot": snapshots,
                      "planned_snapshots": planned, "timestamp": _iso(time.time()),
                      "elapsed_seconds": elapsed, "options": options,
                      "epsilon": epsilon(config, options), "score": score,
                      "start_score": start_report["score"], "best_score": best_report["score"],
                      "solved": report["solved"], "puzzles": report["puzzles"],
                      "mean_progress": report["mean_progress"], "mean_ticks": report["mean_ticks"],
                      "no_improve_seconds": no_improve, "degraded_streak": degraded_streak,
                      "rows": report["rows"]}
            append_jsonl(session_dir / "session_metrics.jsonl", record)
            lines = _status_lines(args, arm_index, arm_count, name, snapshots, planned,
                                  config.extraction_temperature, "running", start_report,
                                  best_report, report, options, rate, record["epsilon"],
                                  no_improve, degraded_streak, time.time() - session_start)
            _emit(session_dir, args, arm_dir, name, "running", lines, record)
            if no_improve >= args.plateau_minutes * 60:
                stop_reason = "plateau"
                break
            if degraded_streak >= args.degrade_snapshots:
                stop_reason = "degraded"
                break
    except KeyboardInterrupt:
        stop_reason = "interrupted"
    return {"name": name, "stop_reason": stop_reason, "elapsed_seconds": time.time() - started,
            "snapshots": snapshots, "options": counters["options"] - options_start,
            "start_score": start_report["score"] if start_report else None,
            "best_score": best_report["score"] if best_report else None,
            "final_solved": best_report["solved"] if best_report else None}


def _emit(session_dir: Path, args, arm_dir: Path, name: str, state: str,
          lines: list[str], record: dict | None = None) -> None:
    text = "\n".join(lines) + "\n"
    print(text, end="", flush=True)
    with (session_dir / "session_status.txt").open("a", encoding="utf-8") as stream:
        stream.write(text)
    atomic_json(session_dir / "session_status.json", {
        "arm": name, "state": state, "updated": _iso(time.time()),
        "session_minutes": args.session_minutes, "arm_minutes": args.arm_minutes,
        "plateau_minutes": args.plateau_minutes, "levels": list(args.levels),
        "suite_seeds": args.suite_seeds, "lines": lines, "snapshot": record})


def _write_summary(session_dir: Path, summary: dict) -> None:
    atomic_json(session_dir / "session_summary.json", summary)


def run_session(args) -> dict:
    device = args.device
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    suite = build_suite(args)
    session_dir = Path(args.session_dir)
    session_dir.mkdir(parents=True, exist_ok=True)
    arms = list(DEFAULT_ARMS[:args.arms])
    session_start = time.time()
    session_deadline = session_start + args.session_minutes * 60
    planned = max(1, int(args.arm_minutes * 60 // args.snapshot_seconds))
    summary = {"session_dir": str(session_dir), "device": device,
               "levels": list(args.levels), "suite": [list(p) for p in suite],
               "suite_seeds": args.suite_seeds, "started": _iso(session_start),
               "arms": []}
    print("Origamo AI007 supervised session")
    print("  dir        : %s" % session_dir)
    print("  device     : %s   instances %d   eval-instances %d" % (device, args.instances, args.eval_instances))
    print("  levels     : %s   suite %d puzzles (seeds %d..%d)" % (
        ", ".join(str(l) for l in args.levels), len(suite), args.eval_seed_start,
        args.eval_seed_start + args.suite_seeds - 1))
    print("  arms       : %s" % ", ".join(name for name, _ in arms))
    print("  budget     : %d min (arm %d min, snapshot ~%d min)" % (
        args.session_minutes, args.arm_minutes, args.snapshot_seconds // 60))
    print("  stop rule  : plateau %d min OR degrade %d snapshot(s) below best" % (
        args.plateau_minutes, args.degrade_snapshots))
    print("  score      : solve %d + ticks<=%d + fill<=%d per puzzle" % (
        int(SOLVE_VALUE), int(TICKS_VALUE), int(FILL_VALUE)))
    print("  eval       : argmax, <=%d decisions/puzzle, %d instances" % (
        args.eval_max_decisions, args.eval_instances), flush=True)
    for arm_index, (name, overrides) in enumerate(arms, start=1):
        if time.time() >= session_deadline:
            summary["stopped"] = "session-time"
            break
        arm_dir = session_dir / name
        if not (arm_dir / "config.json").exists():
            config = build_config(args)
            for key, value in overrides.items():
                setattr(config, key, value)
            parameters = initialize(arm_dir, config.validate())
            atomic_json(arm_dir / "info" / "arm.json",
                        {"name": name, "overrides": overrides, "parameters": parameters})
        record = _run_arm(args, name, arm_dir, device, session_dir, suite, arm_index,
                          len(arms), planned, session_start, session_deadline)
        summary["arms"].append(record)
        _write_summary(session_dir, summary)
        if record["stop_reason"] == "stop-session":
            summary["stopped"] = "stop-session"
            break
    summary["ended"] = _iso(time.time())
    _write_summary(session_dir, summary)
    print("session ended: %s" % summary.get("stopped", "complete"))
    for record in summary["arms"]:
        print("  %-16s stop=%-14s best=%s start=%s options=%d in %s" % (
            record["name"], record["stop_reason"], record["best_score"],
            record["start_score"], record["options"], _hms(record["elapsed_seconds"])))
    return summary


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Supervised multi-arm AI007 training session")
    p.add_argument("--session-dir", default="models/_session1")
    p.add_argument("--data", default="../../original_files")
    p.add_argument("--device", default="cpu")
    p.add_argument("--session-minutes", type=int, default=300)
    p.add_argument("--arm-minutes", type=int, default=75)
    p.add_argument("--snapshot-seconds", type=int, default=900)
    p.add_argument("--plateau-minutes", type=int, default=60)
    p.add_argument("--degrade-snapshots", type=int, default=2)
    p.add_argument("--degrade-fraction", type=float, default=0.05)
    p.add_argument("--degrade-margin", type=float, default=0.0)
    p.add_argument("--levels", default="6,14,27,40,111,112")
    p.add_argument("--suite-seeds", type=int, default=2)
    p.add_argument("--eval-seed-start", type=int, default=4000000000)
    p.add_argument("--instances", type=int, default=8)
    p.add_argument("--threads", type=int, default=0)
    p.add_argument("--eval-instances", type=int, default=8)
    p.add_argument("--eval-max-decisions", type=int, default=1000)
    p.add_argument("--eval-stall-options", type=int, default=300)
    p.add_argument("--chunk-options", type=int, default=1000)
    p.add_argument("--epsilon-decay", type=int, default=2500)
    p.add_argument("--temperature", type=float, default=0.1)
    p.add_argument("--arms", type=int, default=len(DEFAULT_ARMS))
    p.add_argument("--seed", type=int, default=1)
    return p


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    args.levels = [int(token) for token in str(args.levels).replace(" ", "").split(",") if token]
    if not args.levels:
        raise SystemExit("--levels must list at least one level")
    if args.session_minutes * 60 < args.snapshot_seconds:
        raise SystemExit("--session-minutes must span at least one snapshot")
    if args.arm_minutes * 60 < args.snapshot_seconds:
        raise SystemExit("--arm-minutes must span at least one snapshot")
    if args.arms < 1:
        raise SystemExit("--arms must be at least 1")
    run_session(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
