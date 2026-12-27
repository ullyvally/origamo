"""Throughput benchmark for the AI007 rollout/training loop.

This is a measurement harness, not an experiment: it creates a fresh model,
runs the same candidate-enumeration -> selection -> simulator -> replay ->
update loop as ``ai007_train.run``, and reports the phase timings.  It never
writes a checkpoint or a replay journal.  Use ``--no-train`` to measure rollout
throughput alone, and ``--levels`` to compare cheap (62) and large-candidate
(0) levels.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from origamo_ai.ai007 import AI007Config, DoubleDQN, ReplayBuffer, transition_entry
from origamo_ai.ai007_train import select
from origamo_ai.candidate_options import CandidateOptionEnvironment, visible_state


def _sync(device):
    if device.type == "cuda":
        torch.cuda.synchronize()


def _clock(device):
    _sync(device)
    return time.perf_counter()


def benchmark(instances, args):
    levels = [int(value) for value in args.levels.split(",") if value.strip()]
    config = AI007Config(architecture=args.architecture, hidden_dim=args.hidden_dim,
                         attention_layers=args.attention_layers, n_step=args.n_step,
                         batch_size=args.batch_size, warmup_options=args.warmup,
                         candidate_chunk_size=args.chunk,
                         rejection_history_features=args.rejection_history_features,
                         training_levels=[levels[0]], evaluation_levels=[levels[0]])
    config.validate()
    device = torch.device(args.device)
    learner = DoubleDQN(config, device)
    replay = ReplayBuffer(max(10000, args.warmup * 4))
    rng = random.Random(args.seed)
    counters = {"candidate_seconds": 0.0, "selection_seconds": 0.0, "simulator_seconds": 0.0,
                "sample_seconds": 0.0, "learner_seconds": 0.0, "target_seconds": 0.0,
                "backward_seconds": 0.0}
    options = updates = episodes = training_errors = 0
    candidate_total = candidate_states = candidate_max = 0
    seeds = np.asarray([args.seed + i for i in range(instances)], np.uint32)
    level_values = np.asarray([levels[i % len(levels)] for i in range(instances)], np.uint32)
    started = _clock(device)
    with CandidateOptionEnvironment(instances, args.threads, data_dir=args.data,
                                    gamma_per_tick=config.gamma_per_tick,
                                    history_length=config.history_length) as env:
        env.reset(seeds, level_values, args.difficulty, config.max_episode_ticks)
        while options < args.options:
            tick = _clock(device)
            before = [env.history(i) for i in range(instances)]
            states = [visible_state(env.observation, i) for i in range(instances)]
            candidate_sets = env.candidates()
            counters["candidate_seconds"] += _clock(device) - tick
            candidate_total += sum(map(len, candidate_sets))
            candidate_states += len(candidate_sets)
            candidate_max = max(candidate_max, max(map(len, candidate_sets), default=0))

            tick = _clock(device)
            chosen = select(learner, states, before, candidate_sets, [0.0] * instances, rng, greedy=True)
            counters["selection_seconds"] += _clock(device) - tick
            active = [i for i, choice in enumerate(chosen) if choice is not None]
            if not active:
                env.reset(seeds, level_values, args.difficulty, config.max_episode_ticks)
                continue

            tick = _clock(device)
            transitions = env.execute([chosen[i] for i in active], np.asarray(active, np.uint32))
            counters["simulator_seconds"] += _clock(device) - tick
            for i, transition in zip(active, transitions):
                entry = transition_entry(transition, before[i], env.history(i), i, config)
                replay.add(entry)
                options += 1
                if transition.terminated or transition.truncated:
                    episodes += 1
                    seeds[i] = seeds[i] + instances
                    level_values[i] = levels[(episodes + i) % len(levels)]
                    env.reset_selected(np.asarray([i], np.uint32), np.asarray([seeds[i]], np.uint32),
                                       np.asarray([level_values[i]], np.uint32), args.difficulty,
                                       config.max_episode_ticks)

            if args.train and replay.size >= max(config.batch_size, config.warmup_options):
                tick = _clock(device)
                try:
                    samples = replay.sample_mixture(config.batch_size, config.n_step, config.gamma_per_tick,
                                                    config.truncate_as_terminal, rng,
                                                    config.replay_positive_fraction,
                                                    config.replay_placement_fraction)
                except ValueError:
                    training_errors += 1
                    samples = None
                counters["sample_seconds"] += _clock(device) - tick
                if samples is not None:
                    tick = _clock(device)
                    metrics = learner.train_batch(samples, replay=replay)
                    counters["learner_seconds"] += _clock(device) - tick
                    counters["target_seconds"] += metrics["target_seconds"]
                    counters["backward_seconds"] += metrics["backward_seconds"]
                    updates += 1
    elapsed = _clock(device) - started
    return {
        "instances": instances,
        "levels": levels,
        "architecture": config.architecture,
        "rejection_history_features": config.rejection_history_features,
        "training": bool(args.train),
        "options": options,
        "updates": updates,
        "episodes": episodes,
        "training_errors": training_errors,
        "elapsed_seconds": elapsed,
        "options_per_second": options / max(elapsed, 1e-9),
        "updates_per_second": updates / max(elapsed, 1e-9),
        "updates_per_option": updates / max(options, 1),
        "candidate_mean": candidate_total / max(1, candidate_states),
        "candidate_max": candidate_max,
        "candidate_seconds": counters["candidate_seconds"],
        "selection_seconds": counters["selection_seconds"],
        "simulator_seconds": counters["simulator_seconds"],
        "sample_seconds": counters["sample_seconds"],
        "learner_seconds": counters["learner_seconds"],
        "target_seconds": counters["target_seconds"],
        "backward_seconds": counters["backward_seconds"],
        "candidate_ms_per_state": 1000 * counters["candidate_seconds"] / max(1, candidate_states),
        "selection_ms_per_state": 1000 * counters["selection_seconds"] / max(1, candidate_states),
        "simulator_ms_per_option": 1000 * counters["simulator_seconds"] / max(1, options),
        "learner_ms_per_update": 1000 * counters["learner_seconds"] / max(1, updates),
        "device": str(device),
        "threads": args.threads,
        "worker_count": env.worker_count,
    }


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--instances", default="8,16,32", help="comma-separated instance counts")
    p.add_argument("--options", type=int, default=2000, help="committed options per configuration")
    p.add_argument("--levels", default="104", help="comma-separated level ids, cycled over instances")
    p.add_argument("--difficulty", type=int, default=0)
    p.add_argument("--data", default=str(ROOT / "original_files"))
    p.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    p.add_argument("--threads", type=int, default=0)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--architecture", choices=("candidate_double_dqn_v1", "candidate_double_dqn_v2",
                                              "candidate_double_dqn_v3", "candidate_double_dqn_v4"),
                   default="candidate_double_dqn_v3")
    p.add_argument("--hidden-dim", type=int, default=128)
    p.add_argument("--attention-layers", type=int, default=2)
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--n-step", type=int, default=1)
    p.add_argument("--warmup", type=int, default=256)
    p.add_argument("--chunk", type=int, default=4096)
    p.add_argument("--rejection-history-features", action="store_true")
    p.add_argument("--no-train", dest="train", action="store_false")
    p.add_argument("--json", help="write results to this path")
    p.set_defaults(train=True)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    results = []
    for instances in [int(value) for value in args.instances.split(",") if value.strip()]:
        result = benchmark(instances, args)
        results.append(result)
        print(json.dumps(result, sort_keys=True), flush=True)
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {args.json}")
    print(f"\n{'inst':>5}{'options':>9}{'updates':>9}{'episodes':>9}{'opt/s':>9}{'upd/s':>9}{'UTD':>8}"
          f"{'cand ms':>9}{'select ms':>10}{'sim ms':>9}{'learn ms':>10}{'cand mean':>10}")
    for r in results:
        print(f"{r['instances']:>5}{r['options']:>9}{r['updates']:>9}{r['episodes']:>9}"
              f"{r['options_per_second']:>9.2f}{r['updates_per_second']:>9.2f}{r['updates_per_option']:>8.3f}"
              f"{r['candidate_ms_per_state']:>9.2f}{r['selection_ms_per_state']:>10.2f}"
              f"{r['simulator_ms_per_option']:>9.2f}{r['learner_ms_per_update']:>10.2f}{r['candidate_mean']:>10.1f}")


if __name__ == "__main__":
    main()
