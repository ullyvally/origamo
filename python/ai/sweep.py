"""Cheap closed-loop triage sweep for AI007.

Methodology
-----------
Train several small, cheap configuration variants to a *short* budget, measure a
**closed-loop** signal, and only expand the variants that show progress.  Long
runs are the wrong instrument while nothing is demonstrably learning.

Metrics are deliberately closed-loop:
  * ``progress``    - greedy mean final completion over held-out seeds
  * ``acceptance``  - in-training accepted/(accepted+rejected); the random
                      reference is ~0.012, so a learning policy must exceed it
  * ``wins``        - completed episodes

The offline acceptance-head probe is NOT used as a signal: it scores AUC 0.98
offline while its greedy policy is worse than random in closed loop.

Usage
-----
  python sweep.py --data ../../original_files --device cuda \
      --budget 2500 --episodes 10 --variants wave1.json --root models/_triage
"""
import argparse
import contextlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataclasses import asdict
from origamo_ai.ai007 import AI007Config
from origamo_ai.ai007_train import initialize, run, evaluate, append_jsonl, warm_start, load_config
from origamo_ai.ai007_diagnostics import evaluate_diagnostics


def build_config(overrides, base=None):
    cfg = AI007Config(**asdict(base)) if base is not None else AI007Config()
    for key, value in overrides.items():
        if not hasattr(cfg, key):
            raise KeyError(f"unknown config field: {key}")
        setattr(cfg, key, value)
    return cfg.validate()


def latest_metrics(root):
    path = Path(root) / "info/training_metrics.jsonl"
    if not path.exists():
        return {}
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    return rows[-1] if rows else {}


def by_level_from_cycling(results, levels):
    """Split an evaluate() results list by level using the documented cycling order."""
    out = {}
    for index, row in enumerate(results):
        level = int(levels[index % len(levels)])
        bucket = out.setdefault(level, {"episodes": 0, "wins": 0, "progress": 0.0})
        bucket["episodes"] += 1
        bucket["wins"] += int(bool(row["victory"]))
        bucket["progress"] += float(row["progress"])
    for bucket in out.values():
        bucket["progress"] = bucket["progress"] / max(1, bucket["episodes"])
    return out


def fresh_dir(path,parent=None):
    path=Path(path)
    # A driver once passed an empty arm name and wiped the whole sweep root.
    # Reset only paths that are direct children of the given parent.
    if parent is not None and path.parent.resolve()!=Path(parent).resolve():
        raise ValueError(f"refusing to reset {path}: not a direct child of {parent}")
    if path.exists():
        shutil.rmtree(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--budget", type=int, default=2500)
    ap.add_argument("--episodes", type=int, default=10)
    ap.add_argument("--instances", type=int, default=4)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--variants", required=True)
    ap.add_argument("--root", default="models/_triage")
    ap.add_argument("--only", default=None, help="comma-separated variant names")
    ap.add_argument("--checkpoint-interval", type=int, default=None,
                    help="override checkpoint cadence; default honors each arm's config/runtime value (mid-arm checkpoints are kept)")
    ap.add_argument("--eval-interval", type=int, default=0,
                    help=">0 trains in chunks and evaluates every N options so a killed arm leaves interim evidence")
    ap.add_argument("--eval-episodes", type=int, default=8, help="held-out episodes used for interim evaluations")
    ap.add_argument("--abandon-below", type=float, default=0.0,
                    help="interim held-out progress threshold for the predeclared abandon rule; 0 disables it")
    ap.add_argument("--abandon-consecutive", type=int, default=2,
                    help="abandon an arm after this many consecutive interim evals below --abandon-below")
    args = ap.parse_args()

    variants = json.loads(Path(args.variants).read_text())
    if args.only:
        keep = set(args.only.split(","))
        variants = [v for v in variants if v["name"] in keep]
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)

    # ---- references (measured once, same held-out seeds) -------------------
    fresh = fresh_dir(root / "_reference_fresh", parent=root)
    reference_config = build_config(variants[0].get("init", {}))
    initialize(fresh, reference_config)
    t0 = time.time()
    fresh_eval = evaluate(fresh, args.data, args.device, args.episodes, args.threads)
    random_report = evaluate_diagnostics(fresh, args.data, args.device, args.episodes, args.threads, policy="family-random")
    family_by_level = {}
    for report in random_report.get("episodes", []):
        level = int(report["level"])
        bucket = family_by_level.setdefault(level, {"episodes": 0, "progress": 0.0, "acceptance": []})
        bucket["episodes"] += 1
        bucket["progress"] += float(report["final_completion"])
        attempts = report["accepted"] + report["rejected"]
        if attempts:
            bucket["acceptance"].append(report["accepted"] / attempts)
    for bucket in family_by_level.values():
        bucket["progress"] /= max(1, bucket["episodes"])
        bucket["acceptance"] = sum(bucket["acceptance"]) / max(1, len(bucket["acceptance"]))
    reference = {
        "fresh_progress": fresh_eval["average_progress"],
        "fresh_by_level": by_level_from_cycling(fresh_eval["results"], reference_config.evaluation_levels),
        "family_random_progress": random_report["completion_summary"]["mean"],
        "family_random_acceptance": random_report["acceptance_rate_summary"]["mean"],
        "family_random_by_level": family_by_level,
        "seconds": time.time() - t0,
    }
    print(f"reference: fresh={reference['fresh_progress']:.3f}  "
          f"family-random={reference['family_random_progress']:.3f} "
          f"(acc_rate={reference['family_random_acceptance']:.4f})  [{reference['seconds']:.0f}s]", flush=True)

    results = []
    for variant in variants:
        name = str(variant.get("name", "")).strip()
        if not name:
            raise ValueError(f"variant without a usable name: {variant}")
        directory = fresh_dir(root / name, parent=root)
        started = time.time()
        budget = int(variant.get("budget", args.budget))
        source = variant.get("init_from")
        config = build_config(variant.get("init", {}), base=load_config(source) if source else None)
        if source:
            warm_start(directory, source, config)
        else:
            initialize(directory, config)
        # Stage 0: arms train in resumable chunks. run() keeps committing ordinary
        # checkpoints mid-arm (never the historical 1,000,000 override), and interim
        # held-out evaluations mean an arm interrupted by anything still leaves
        # weights AND measured evidence behind.
        interim = []
        spent = 0
        accepted_total = rejected_total = 0
        abandoned = False
        low_streak = 0
        mode_label = f"{config.extraction}:{config.extraction_temperature}"
        arm_seed = int(variant.get("seed", 1))  # disjoint training-seed stream per arm
        while spent < budget and not abandoned:
            step = budget - spent if args.eval_interval <= 0 else min(args.eval_interval, budget - spent)
            with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
                summary = run(directory, args.data, args.device, args.instances, args.threads, step, seed=arm_seed,
                              checkpoint_interval_options=args.checkpoint_interval)
            spent = int(summary.get("options", spent + step))
            accepted_total += int(summary.get("accepted", 0))
            rejected_total += int(summary.get("rejected", 0))
            if args.eval_interval > 0 and spent < budget:
                with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
                    ev = evaluate(directory, args.data, args.device, args.eval_episodes, args.threads)
                row = {"options": spent, "updates": int(summary.get("updates", 0)), "mode": mode_label,
                       "progress": ev["average_progress"], "wins": int(ev["victories"]),
                       "by_level": by_level_from_cycling(ev["results"], config.evaluation_levels)}
                interim.append(row)
                append_jsonl(Path(directory) / "info" / "interim_evals.jsonl", row)
                print(f"  {name} interim {row}", flush=True)
                # Predeclared stop rule: consecutive weak interim evals abandon the arm.
                low_streak = low_streak + 1 if args.abandon_below > 0 and row["progress"] < args.abandon_below else 0
                if low_streak >= args.abandon_consecutive:
                    abandoned = True
                    print(f"  {name} ABANDONED at {spent} options "
                          f"({args.abandon_consecutive} consecutive interim evals < {args.abandon_below})", flush=True)
        summary["accepted"] = accepted_total
        summary["rejected"] = rejected_total
        config_epsilon = max(config.epsilon_end, config.epsilon_start + min(1.0, budget / max(1, config.epsilon_decay_options)) * (config.epsilon_end - config.epsilon_start))
        train_seconds = time.time() - started
        evaluation = evaluate(directory, args.data, args.device, args.episodes, args.threads)
        metrics = latest_metrics(directory)
        attempts = summary.get("accepted", 0) + summary.get("rejected", 0)
        row = {
            "name": name,
            "progress": evaluation["average_progress"],
            "wins": evaluation["victories"],
            "train_acceptance": summary.get("accepted", 0) / attempts if attempts else None,
            "train_wins": summary.get("victories"),
            "train_episodes": summary.get("episodes"),
            "updates": summary.get("updates"),
            "epsilon": config_epsilon,
            "options_per_second": summary.get("options_per_second"),
            "train_seconds": train_seconds,
            "abandoned": abandoned,
            "seed": arm_seed,
            "by_level": by_level_from_cycling(evaluation["results"], config.evaluation_levels),
            "interim": interim,
            "init": variant.get("init", {}),
        }
        results.append(row)
        print(f"{name:<26} progress={row['progress']:.3f} wins={row['wins']} "
              f"acc={row['train_acceptance'] if row['train_acceptance'] is None else round(row['train_acceptance'], 4)} "
              f"updates={row['updates']} eps={row['epsilon'] and round(row['epsilon'], 3)} "
              f"[{train_seconds:.0f}s]", flush=True)

    results.sort(key=lambda r: (-r["progress"], -(r["train_acceptance"] or 0)))
    out = root / "sweep_results.json"
    out.write_text(json.dumps({"reference": reference, "budget": args.budget, "episodes": args.episodes,
                               "results": results}, indent=2))
    print("\nranked:")
    for row in results:
        print(f"  {row['name']:<26} progress={row['progress']:.3f}  acc="
              f"{'n/a' if row['train_acceptance'] is None else round(row['train_acceptance'], 4)}  wins={row['wins']}")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
