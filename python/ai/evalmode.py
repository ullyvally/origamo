"""Evaluate a chosen AI007 snapshot under an overridden selection rule.

No training.  Loads a named checkpoint manifest (latest.json / previous.json),
overrides ``extraction``/``extraction_temperature``/``rejection_mask`` and reruns
the same rollout as ``ai007_train.evaluate``.

Usage
-----
  python evalmode.py models/_triage2/v3-softmax --manifest previous.json \
      --modes "softmax:0.02,softmax:0.1,softmax:1e6" --episodes 40
"""
import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from origamo_ai.ai007 import AI007Config, transition_entry
from origamo_ai.ai007_train import (DoubleDQN, select, rec_event_for, instance_max_ticks,
                                    win_archive_path, atomic_json)
from origamo_ai.expert_iteration import decision_record
from origamo_ai.candidate_options import CandidateOptionEnvironment, visible_state


def load_snapshot(root, device, manifest_name):
    manifest = json.loads((Path(root) / "checkpoints" / manifest_name).read_text())
    payload = torch.load(Path(root) / "checkpoints" / "snapshots" / manifest["checkpoint"],
                         map_location="cpu", weights_only=False)
    config = AI007Config(**payload["config"]).validate()
    learner = DoubleDQN(config, device)
    learner.online.load_state_dict(payload["online"])
    learner.target.load_state_dict(payload["target"])
    return manifest["checkpoint"], config, learner


def rollout(config, learner, data, episodes, extraction, temperature, seed, rejection_mask, levels=None,
            archive_root=None, mode_label="", seed_start=None, seed_end=None):
    config.extraction = extraction
    config.extraction_temperature = temperature
    config.rejection_mask = rejection_mask
    torch.manual_seed(seed)
    rng = random.Random(seed)
    levels = [int(level) for level in levels] if levels else [config.evaluation_levels[0]]
    progresses, wins, attempts, accepted = [], 0, 0, 0
    with CandidateOptionEnvironment(1, 2, data_dir=data, gamma_per_tick=config.gamma_per_tick,
                                    history_length=config.history_length) as env:
        for episode in range(episodes):
            first = config.evaluation_seed_start if seed_start is None else int(seed_start)
            last = config.evaluation_seed_end if seed_end is None else int(seed_end)
            s = first + episode % (last - first + 1)
            env.reset(s, levels[episode % len(levels)], config.evaluation_difficulty,
                      int(instance_max_ticks(config, [levels[episode % len(levels)]])[0]))
            learner.ensure_lanes(1);learner.reset_lane(0)
            rejected = set()
            primitives, decisions = [], []
            transition = None
            while int(env.observation.global_state[0, 4]) == 0:
                state = visible_state(env.observation, 0)
                before = env.history(0)
                choice = select(learner, [state], [before], env.candidates(), [0.], rng, True,
                                rejected=[rejected] if rejection_mask else None, rec=learner.lane_rows())[0]
                if choice is None:
                    break
                transition = env.execute([choice])[0]
                if not (transition.terminated or transition.truncated):
                    learner.advance_lanes([0], [rec_event_for(transition)])
                if rejection_mask and transition.placement_rejected:
                    rejected.add(choice.key())
                if transition.placement_accepted or transition.placement_rejected:
                    attempts += 1
                    accepted += 1 if transition.placement_accepted else 0
                primitives.extend(record.to_dict() for record in transition.primitive_actions)
                decisions.append(decision_record(transition, before,
                                                 transition_entry(transition, before, env.history(0), 0, config).reward))
            progresses.append(float(env.env.progress(env.observation)[0]))
            if bool(env.env.sim.results()[0]["success"]):
                wins += 1
                if archive_root is not None:
                    nonce = "".join(c if c.isalnum() else "-" for c in mode_label) or "evalmode"
                    atomic_json(win_archive_path(archive_root, transition, 0, nonce=nonce),
                                {"level": transition.level, "difficulty": transition.difficulty, "seed": transition.seed,
                                 "completion_ticks": transition.end_observation.ticks, "primitives": primitives,
                                 "win_schema": 2, "decisions": decisions, "source": f"evalmode {mode_label}"})
    return {"progress": float(np.mean(progresses)), "wins": wins,
            "acceptance": accepted / attempts if attempts else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--data", default="../../original_files")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--manifest", default="latest.json")
    ap.add_argument("--modes", default="softmax:0.05")
    ap.add_argument("--episodes", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--rejection-mask", action="store_true")
    ap.add_argument("--levels", default=None, help="comma-separated level overrides (default: first checkpoint eval level)")
    ap.add_argument("--seed-start", type=int, default=None, help="override first evaluation seed")
    ap.add_argument("--seed-end", type=int, default=None, help="override last evaluation seed")
    ap.add_argument("--difficulty", type=int, default=None, choices=(0, 1, 2),
                    help="override evaluation difficulty (0 standard, 1 easy, 2 expert)")
    ap.add_argument("--archive", action="store_true",
                    help="record schema-v2 win archives under <root>/wins for replay verification (verify-wins)")
    ap.add_argument("--archive-dir", default=None,
                    help="archive wins here instead of <root>/wins (keeps frozen anchors untouched)")
    args = ap.parse_args()

    checkpoint, config, learner = load_snapshot(args.root, args.device, args.manifest)
    if args.difficulty is not None:
        config.evaluation_difficulty = int(args.difficulty)
    archive_root = args.archive_dir if args.archive_dir else args.root
    if args.archive:
        Path(archive_root, "wins").mkdir(parents=True, exist_ok=True)
    print(f"snapshot={checkpoint} manifest={args.manifest} episodes={args.episodes} "
          f"difficulty={config.evaluation_difficulty} mask={args.rejection_mask}", flush=True)
    for spec in args.modes.split(","):
        name, _, temperature = spec.partition(":")
        if name == "uniform":
            extraction, temperature = "softmax", 1e6
        elif name == "softmax_mix":
            parts = temperature.split("+")
            extraction = "softmax_mix"
            temperature = float(parts[0] or 0.05)
            config.extraction_temperature_secondary = float(parts[1] if len(parts) > 1 else 0.1)
        else:
            extraction, temperature = name, float(temperature or 0.05)
        report = rollout(config, learner, args.data, args.episodes, extraction, temperature,
                         args.seed, args.rejection_mask,
                         args.levels.split(",") if args.levels else None,
                         archive_root=archive_root if args.archive else None, mode_label=spec,
                         seed_start=args.seed_start, seed_end=args.seed_end)
        acceptance = "n/a" if report["acceptance"] is None else f"{report['acceptance']:.4f}"
        print(f"  {spec:<14} progress={report['progress']:.3f} wins={report['wins']} acceptance={acceptance}", flush=True)


if __name__ == "__main__":
    main()
