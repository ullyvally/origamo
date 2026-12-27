#!/usr/bin/env python3
"""Training driver + brief.report writer for AI007 (CPU by default, --device cuda).

Runs ``ai007_train run`` in short chunks (default 500 options).  A chunk ends
with a checkpoint, so a ``REQUEST-STOP`` marker is honored at the next chunk
boundary without ever killing the trainer.  While a chunk or an evaluation is
running the driver rewrites ``<model>/info/brief.report`` every couple of
seconds for ``devlog.py``.

Why chunks: the trainer only checks SIGINT, and a hard kill would lose the
current chunk.  Restarting from the latest checkpoint costs a few seconds and
gives deterministic stop points plus fresh checkpoints every ``--chunk``
options.

Usage:
    python learn.py --model-dir models/_triage3/s8000 --options 2500
    python learn.py --model-dir models/_triage3/s8000 --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA = ROOT.parent.parent / "original_files"
BRIEF_SECONDS = 2.0
DEFAULT_RATE = 4.0          # options/s until the first telemetry line
EVAL_SECONDS_PER_EPISODE = 3.0
PLAN_RATE = 24.0            # options/s used to size a wall-clock run
FILL_VALUE = 100.0
SOLVE_VALUE = 100_000.0
TICKS_VALUE = 100_000.0


def puzzle_score(victory: bool, ticks: int, progress: float, max_ticks: int) -> float:
    """Same composite as session.puzzle_score: fill + completion + speed."""
    score = FILL_VALUE * float(progress)
    if victory:
        remaining = max(0.0, max_ticks - int(ticks)) / max(1, int(max_ticks))
        score += SOLVE_VALUE + TICKS_VALUE * remaining
    return score


def score_trend(new_score: float, new_wins: int, old_score: Any, old_wins: Any) -> str:
    if isinstance(old_wins, (int, float)):
        if new_wins > int(old_wins):
            return "improving"
        if new_wins < int(old_wins):
            return "degraded"
    if isinstance(old_score, (int, float)) and old_score > 0:
        delta = float(new_score) - float(old_score)
        if abs(delta) < max(1000.0, 0.02 * float(old_score)):
            return "flat"
        return "improving" if delta > 0 else "degraded"
    return "first score"


def plan_options(hours: float, score_every: float, eval_episodes: int) -> int:
    """Options cap for a wall-clock run; the deadline remains the real limit."""
    if hours <= 0:
        return 2500
    per_eval = (eval_episodes * EVAL_SECONDS_PER_EPISODE + 20.0) if eval_episodes > 0 else 0.0
    cycle = max(60.0, score_every) if score_every > 0 else 0.0
    evals = int(hours * 3600 / (cycle + per_eval)) + 1 if per_eval else 0
    training_seconds = max(60.0, hours * 3600 - evals * per_eval)
    return max(1, int(training_seconds * PLAN_RATE))


def _now() -> float:
    return time.time()


def _stamp(value: float | None = None) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(value if value is not None else _now()))


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, payload: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    # Windows refuses os.replace while another process (the dev-log reader,
    # antivirus, an editor) has the destination open.  Retry briefly instead
    # of killing a multi-hour run over a transient sharing violation.
    for attempt in range(50):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 49:
                raise
            time.sleep(0.1)


def append_jsonl(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(payload) + "\n")


def load_status(model: Path) -> dict[str, Any]:
    value = read_json(model / "info" / "status.json", {})
    return value if isinstance(value, dict) else {}


def load_last_metrics(model: Path) -> dict[str, Any]:
    path = model / "info" / "training_metrics.jsonl"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    for line in reversed(lines):
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return {}


def load_checkpoint(model: Path) -> dict[str, Any]:
    latest = read_json(model / "checkpoints" / "latest.json", {})
    if not isinstance(latest, dict):
        return {}
    save_id = str(latest.get("save_id") or "")
    try:
        options = int(save_id.split("-", 1)[0])
    except ValueError:
        options = int(latest.get("replay_generation") or 0)
    path = model / "checkpoints" / "snapshots" / f"{save_id}.pt"
    try:
        updated = path.stat().st_mtime
    except OSError:
        try:
            updated = (model / "checkpoints" / "latest.json").stat().st_mtime
        except OSError:
            updated = None
    return {"options": options, "name": save_id, "updated": updated}


def load_baseline(model: Path) -> dict[str, Any]:
    saved = read_json(model / "info" / "eval.json")
    if isinstance(saved, dict) and isinstance(saved.get("progress"), (int, float)):
        return saved
    sweep = read_json(model.parent / "sweep_results.json", {})
    for row in (sweep.get("results") or []) if isinstance(sweep, dict) else []:
        if row.get("name") == model.name:
            return {
                "progress": row.get("progress"),
                "wins": row.get("wins"),
                "seeds": sweep.get("episodes"),
                "options": row.get("options"),
                "source": str(model.parent / "sweep_results.json"),
            }
    return {}


def read_eval_output(path: Path) -> dict[str, Any] | None:
    """Parse the first JSON object in eval stdout, ignoring any stray lines."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    start = text.find("{")
    if start < 0:
        return None
    try:
        value, _end = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


class Driver:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.model = Path(args.model_dir).resolve()
        self.data = Path(args.data).resolve()
        self.marker = Path(args.stop_marker) if args.stop_marker else self.model / "info" / "REQUEST-STOP"
        self.started = _now()
        config = read_json(self.model / "config.json", {})
        self.max_ticks = int(config.get("max_episode_ticks") or 5000) if isinstance(config, dict) else 5000
        self.baseline = load_baseline(self.model)
        self.last_score_time = self.started
        self.eval_result: dict[str, Any] | None = None
        self.eval_state = "baseline" if self.baseline else "none"
        self.eval_started: float | None = None
        self.eval_running = False
        self.eval_options: int | None = None
        self.committed = int(load_status(self.model).get("options") or 0)
        self.initial_options = self.committed
        self.target_options = self.initial_options + args.options
        self.chunk_no = 0
        self.chunks = max(1, (args.options + args.chunk - 1) // args.chunk) if args.options else 0
        self.chunk_started: float | None = None
        self.chunk_target: int | None = None
        self.proc: subprocess.Popen | None = None
        self.phase = "starting"
        self.stop_requested = False
        self.stop_time: float | None = None
        self.stop_applied = False
        self.failed = False
        self.done = False
        self.events: list[dict[str, Any]] = []
        self.eval_history = self.model / "info" / "eval_history.jsonl"
        self.last_checkpoint: str | None = load_checkpoint(self.model).get("name")
        self.event("start", f"CPU run: {args.options:,} options in {self.chunks} x {args.chunk:,}")

    # -- report ---------------------------------------------------------
    def event(self, kind: str, text: str) -> None:
        self.events.append({"time": _now(), "kind": kind, "text": text})
        del self.events[:-40]

    def marker_state(self) -> tuple[bool, dict[str, Any]]:
        try:
            payload = json.loads(self.marker.read_text(encoding="utf-8"))
            return True, payload if isinstance(payload, dict) else {}
        except FileNotFoundError:
            return False, {}
        except (OSError, ValueError):
            return self.marker.exists(), {}

    def note_stop(self) -> None:
        present, payload = self.marker_state()
        if present and not self.stop_requested:
            self.stop_requested = True
            stamp = payload.get("requested_at")
            self.stop_time = float(stamp) if isinstance(stamp, (int, float)) else _now()
            self.event("stop", "stop requested; applies at the next chunk boundary")

    def rate(self, metrics: dict[str, Any]) -> float:
        value = metrics.get("options_per_second")
        return float(value) if isinstance(value, (int, float)) and value > 0.2 else DEFAULT_RATE

    def options_estimate(self, metrics: dict[str, Any]) -> int:
        committed = int(load_status(self.model).get("options") or self.committed)
        if self.chunk_started is None or self.proc is None or self.proc.poll() is not None:
            return committed
        estimate = committed + int((_now() - self.chunk_started) * self.rate(metrics))
        if self.chunk_target is not None:
            estimate = min(estimate, self.chunk_target)
        return min(estimate, self.target_options)

    def build_report(self) -> dict[str, Any]:
        now = _now()
        status = load_status(self.model)
        metrics = load_last_metrics(self.model)
        committed = int(status.get("options") or self.initial_options)
        estimate = self.options_estimate(metrics)
        checkpoint = load_checkpoint(self.model)
        checkpoint_new = bool(
            checkpoint.get("updated")
            and checkpoint["options"] > self.initial_options
            and now - float(checkpoint["updated"]) < 120
        )
        rate = self.rate(metrics)

        if self.eval_running and self.eval_started is not None:
            eval_seconds_left = max(0.0, self.args.eval_episodes * EVAL_SECONDS_PER_EPISODE - (now - self.eval_started))
        elif self.eval_result is not None or self.eval_state == "skipped":
            eval_seconds_left = 0.0
        else:
            eval_seconds_left = self.args.eval_episodes * EVAL_SECONDS_PER_EPISODE

        training_left = max(0.0, (self.target_options - estimate) / max(rate, 0.2))
        if self.done or self.failed or self.stop_applied:
            remaining = 0.0
        elif self.eval_running:
            remaining = eval_seconds_left
        else:
            remaining = training_left + eval_seconds_left

        eval_payload: dict[str, Any]
        if self.eval_running:
            eval_payload = {
                "state": "running",
                "options": self.eval_options or committed,
                "seeds": self.args.eval_episodes,
                "running_seconds": now - (self.eval_started or now),
                "best_progress": self.baseline.get("progress"),
                "best_wins": self.baseline.get("wins"),
            }
        elif self.eval_result is not None:
            result = self.eval_result
            eval_payload = {
                "state": "new",
                "options": result.get("options"),
                "timestamp": result.get("timestamp"),
                "progress": result.get("progress"),
                "wins": result.get("wins"),
                "seeds": result.get("seeds"),
                "solved": result.get("wins"),
                "score": result.get("score"),
                "score_per_puzzle": result.get("score_per_puzzle"),
                "fill_points": result.get("fill_points"),
                "solve_points": result.get("solve_points"),
                "tick_points": result.get("tick_points"),
                "mean_ticks": result.get("mean_ticks"),
                "best_progress": result.get("best_progress"),
                "best_wins": result.get("best_wins"),
                "best_score": result.get("best_score"),
                "trend": result.get("trend"),
                "baseline_progress": self.baseline.get("progress"),
                "baseline_wins": self.baseline.get("wins"),
                "baseline_score": self.baseline.get("score"),
            }
        elif self.eval_state == "skipped":
            eval_payload = {"state": "pending", "note": "evaluation skipped", "seeds": self.args.eval_episodes}
        elif self.baseline:
            eval_payload = {
                "state": "baseline",
                "options": self.baseline.get("options"),
                "progress": self.baseline.get("progress"),
                "wins": self.baseline.get("wins"),
                "seeds": self.baseline.get("seeds"),
                "solved": self.baseline.get("wins"),
                "score": self.baseline.get("score"),
                "best_score": self.baseline.get("best_score", self.baseline.get("score")),
                "best_progress": self.baseline.get("progress"),
                "best_wins": self.baseline.get("wins"),
                "note": "previous held-out result; new eval after training",
            }
        else:
            eval_payload = {"state": "pending", "note": "no held-out evaluation yet", "seeds": self.args.eval_episodes}

        applies_at = None
        if self.stop_requested or self.stop_applied:
            if self.chunk_target is not None and not self.stop_applied:
                applies_at = f"chunk boundary ({self.chunk_target:,} options)"
            elif self.stop_applied:
                applies_at = "applied - training stopped cleanly"
            else:
                applies_at = "next chunk boundary"

        phase = self.phase
        expected_exit = self.done or self.stop_applied or self.failed
        alive = (self.proc is not None and self.proc.poll() is None) or not expected_exit
        base_progress = self.baseline.get("progress")
        base_wins = self.baseline.get("wins")
        base_progress_text = f"{float(base_progress):.3f}" if isinstance(base_progress, (int, float)) else "-"
        base_wins_text = f"{int(base_wins):,}" if isinstance(base_wins, (int, float)) else "-"
        report = {
            "schema": 1,
            "model": str(self.model),
            "run": f"{self.model.name}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(self.started))}",
            "updated": now,
            "process": {
                "pid": self.proc.pid if self.proc is not None else os.getpid(),
                "alive": alive,
                "expected_exit": expected_exit,
                "phase": phase,
                "started": self.started,
            },
            "timing": {
                "started": self.started,
                "elapsed_seconds": now - self.started,
                "budget_seconds": (now - self.started) + remaining,
                "remaining_seconds": remaining,
                "target_options": self.target_options,
                "eta_seconds": remaining,
            },
            "training": {
                "options": estimate,
                "options_committed": committed,
                "options_delta": estimate - self.initial_options,
                "options_estimate": bool(self.chunk_started is not None and self.proc is not None and self.proc.poll() is None),
                "native_ticks": status.get("native_ticks"),
                "episodes": status.get("episodes"),
                "victories": status.get("victories"),
                "updates": status.get("updates"),
                "epsilon": metrics.get("epsilon"),
                "options_per_second": metrics.get("options_per_second"),
                "updates_per_second": metrics.get("updates_per_second"),
                "replay": status.get("replay_size"),
                "td_loss": metrics.get("td_loss"),
                "auxiliary_loss": metrics.get("auxiliary_loss"),
                "q_mean": metrics.get("q_mean"),
                "gradient_norm": metrics.get("gradient_norm"),
                "target_seconds": metrics.get("target_seconds"),
                "backward_seconds": metrics.get("backward_seconds"),
                "learner_seconds": metrics.get("learner_seconds"),
                "inference_seconds": metrics.get("inference_seconds"),
                "metrics_options": metrics.get("options"),
            },
            "checkpoint": {
                "options": checkpoint.get("options"),
                "name": checkpoint.get("name"),
                "updated": checkpoint.get("updated"),
                "is_new": checkpoint_new,
            },
            "eval": eval_payload,
            "control": {
                "stop_requested": bool(self.stop_requested or self.marker_state()[0]),
                "stop_request_time": self.stop_time,
                "stop_applies_at": applies_at,
                "stop_applied": self.stop_applied,
            },
            "gate": {
                "status": phase,
                "note": f"chunk {self.chunk_no}/{self.chunks} | base progress "
                        f"{base_progress_text} | base wins {base_wins_text}",
            },
            "events": self.events[-20:],
        }
        return report

    def write_report(self) -> None:
        write_json(self.model / "info" / "brief.report", self.build_report())

    # -- subprocesses ---------------------------------------------------
    def command(self, extra: list[str]) -> list[str]:
        return [
            sys.executable,
            "-m",
            "origamo_ai.ai007_train",
            *extra,
            "--model-dir",
            str(self.model),
            "--data",
            str(self.data),
            "--device",
            str(self.args.device),
            "--threads",
            str(self.args.threads),
        ]

    def spawn(self, command: list[str], stdout, stderr) -> subprocess.Popen:
        return subprocess.Popen(command, cwd=str(ROOT), stdout=stdout, stderr=stderr, text=True)

    def wait(self, proc: subprocess.Popen) -> int:
        last_write = 0.0
        while proc.poll() is None:
            self.note_stop()
            if _now() - last_write >= BRIEF_SECONDS:
                self.write_report()
                last_write = _now()
            time.sleep(0.5)
        self.write_report()
        return int(proc.returncode or 0)

    def train_chunk(self, amount: int) -> int:
        log_path = self.model / "info" / "learn.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as log:
            command = self.command(
                [
                    "run",
                    "--instances",
                    str(self.args.instances),
                    "--additional-options",
                    str(amount),
                    "--seed",
                    str(self.args.seed),
                    "--checkpoint-interval-options",
                    str(self.args.chunk),
                ]
            )
            log.write(f"\n{_stamp()} $ {' '.join(command)}\n")
            log.flush()
            self.proc = self.spawn(command, log, subprocess.STDOUT)
        return self.wait(self.proc)

    def run_eval(self, options: int) -> dict[str, Any] | None:
        out_path = self.model / "info" / "eval.out"
        command = self.command(
            ["eval", "--episodes", str(self.args.eval_episodes)]
        )
        self.eval_running = True
        self.eval_started = _now()
        self.eval_options = options
        self.phase = "evaluating"
        self.event("eval", f"held-out evaluation: {self.args.eval_episodes} seeds from {options:,} options")
        with out_path.open("w", encoding="utf-8") as out:
            self.proc = self.spawn(command, out, subprocess.DEVNULL)
        return_code = self.wait(self.proc)
        self.proc = None
        self.eval_running = False
        if return_code != 0:
            self.event("error", f"evaluation exited with code {return_code}")
            self.failed = True
            return None
        payload = read_eval_output(out_path)
        if not isinstance(payload, dict) or "average_progress" not in payload:
            self.event("error", "evaluation output was not parseable")
            self.failed = True
            return None
        progress = float(payload["average_progress"])
        wins = int(payload.get("victories") or 0)
        rows = payload.get("results") or []
        scores = [
            puzzle_score(
                bool(row.get("victory")),
                int(row.get("ticks") or 0),
                float(row.get("progress") or 0.0),
                self.max_ticks,
            )
            for row in rows
        ]
        total_score = sum(scores)
        fill_points = sum(FILL_VALUE * float(row.get("progress") or 0.0) for row in rows)
        solve_points = sum(SOLVE_VALUE for row in rows if row.get("victory"))
        tick_points = total_score - fill_points - solve_points
        win_ticks = [int(row.get("ticks") or 0) for row in rows if row.get("victory")]
        mean_ticks = sum(win_ticks) / len(win_ticks) if win_ticks else None
        previous = self.eval_result if isinstance(self.eval_result, dict) else self.baseline
        old_score = previous.get("score")
        old_wins = previous.get("wins")
        old_progress = previous.get("progress")
        prior_best_score = 0.0
        prior_best_wins = 0
        for source in (self.baseline, self.eval_result):
            if isinstance(source, dict):
                prior_best_score = max(
                    prior_best_score,
                    float(source.get("best_score") or source.get("score") or 0),
                )
                prior_best_wins = max(prior_best_wins, int(source.get("best_wins") or source.get("wins") or 0))
        result = {
            "timestamp": _now(),
            "options": options,
            "seeds": int(payload.get("episodes") or self.args.eval_episodes),
            "progress": progress,
            "wins": wins,
            "solved": wins,
            "score": int(round(total_score)),
            "score_per_puzzle": round(total_score / max(1, len(rows)), 1),
            "fill_points": round(fill_points, 1),
            "solve_points": int(round(solve_points)),
            "tick_points": round(tick_points, 1),
            "mean_ticks": round(mean_ticks, 0) if mean_ticks is not None else None,
            "trend": score_trend(total_score, wins, old_score, old_wins),
            "best_score": int(round(max(total_score, prior_best_score))),
            "best_wins": max(wins, prior_best_wins),
            "best_progress": max(progress, float(old_progress)) if isinstance(old_progress, (int, float)) else progress,
            "results": rows,
        }
        write_json(self.model / "info" / "eval.json", {**result, "baseline": self.baseline})
        append_jsonl(self.eval_history, result)
        self.eval_result = result
        self.last_score_time = _now()
        self.event("eval", f"{wins} wins, score {result['score']:,}, progress {progress:.3f} ({result['trend']})")
        return result

    # -- main -----------------------------------------------------------
    def run(self) -> int:
        self.phase = "training"
        self.write_report()
        remaining = self.args.options
        while remaining > 0:
            self.note_stop()
            if self.stop_requested:
                break
            amount = min(self.args.chunk, remaining)
            self.chunk_no += 1
            self.chunk_target = self.committed + amount
            self.chunk_started = _now()
            self.phase = "training"
            self.event("chunk", f"chunk {self.chunk_no}/{self.chunks}: {self.committed:,} -> {self.chunk_target:,}")
            return_code = self.train_chunk(amount)
            self.proc = None
            self.chunk_started = None
            self.chunk_target = None
            if return_code != 0:
                self.event("error", f"training chunk exited with code {return_code}")
                self.failed = True
                break
            self.committed = int(load_status(self.model).get("options") or self.committed)
            remaining -= amount
            checkpoint = load_checkpoint(self.model)
            if checkpoint.get("name") and checkpoint.get("name") != self.last_checkpoint:
                self.last_checkpoint = checkpoint.get("name")
                self.event("checkpoint", f"checkpoint {checkpoint.get('options'):,} committed")
            self.note_stop()
            if (
                remaining > 0
                and not self.stop_requested
                and self.args.score_every > 0
                and _now() - self.last_score_time >= self.args.score_every
            ):
                self.run_eval(self.committed)
                if self.failed:
                    break
                self.phase = "training"

        if self.stop_requested:
            self.stop_applied = True
            self.chunk_target = None
            try:
                self.marker.unlink()
            except OSError:
                pass
            self.event("stop", "training stopped cleanly; checkpoint committed")

        if self.args.eval_episodes > 0 and not self.stop_applied and not self.failed:
            self.run_eval(self.committed)
        elif self.args.eval_episodes <= 0:
            self.eval_state = "skipped"
            self.event("eval", "evaluation disabled")
        else:
            self.eval_state = "skipped"
            self.event("eval", "evaluation skipped (run was stopped)")

        self.phase = "stopped" if self.stop_applied else ("failed" if self.failed else "done")
        self.done = not self.failed
        self.event("done", f"{self.phase} at {self.committed:,} options")
        self.write_report()
        return 1 if self.failed else 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model-dir", required=True)
    p.add_argument("--data", default=str(DEFAULT_DATA))
    p.add_argument("--options", type=int, default=2500, help="additional options this run")
    p.add_argument("--chunk", type=int, default=500, help="options per process / stop milestone")
    p.add_argument("--instances", type=int, default=8)
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--device", default="cpu", help="torch device for training/eval (default cpu)")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--eval-episodes", type=int, default=48, help="held-out episodes per score cycle; 0 disables")
    p.add_argument("--score-every", type=float, default=1800.0,
                   help="run a held-out score at least this often during long runs, seconds (0 disables)")
    p.add_argument("--stop-marker", default=None, help="default <model>/info/REQUEST-STOP")
    p.add_argument("--dry-run", action="store_true", help="write the initial report and print the first command")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.options <= 0 or args.chunk <= 0:
        raise SystemExit("--options and --chunk must be positive")
    for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "8"
    if str(args.device).lower() == "cpu":
        os.environ["CUDA_VISIBLE_DEVICES"] = ""
    driver = Driver(args)
    if args.dry_run:
        write_json(driver.model / "info" / "brief.report.dry", driver.build_report())
        command = driver.command(
            ["run", "--instances", str(args.instances), "--additional-options", str(min(args.chunk, args.options)),
             "--seed", str(args.seed), "--checkpoint-interval-options", str(args.chunk)]
        )
        print(" ".join(command))
        return 0
    return driver.run()


if __name__ == "__main__":
    raise SystemExit(main())
