"""Compare two planmode/eval JSON reports game-by-game (paired screen summary)."""
import argparse
import json
from pathlib import Path


def load(path):
    report = json.loads(Path(path).read_text())
    return report, {int(row["seed"]): row for row in report.get("results", [])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline")
    parser.add_argument("arm")
    args = parser.parse_args()
    base, base_rows = load(args.baseline)
    arm, arm_rows = load(args.arm)
    seeds = sorted(set(base_rows) | set(arm_rows))
    rows = []
    for seed in seeds:
        b, a = base_rows.get(seed, {}), arm_rows.get(seed, {})
        rows.append({
            "seed": seed,
            "base_win": bool(b.get("victory")),
            "arm_win": bool(a.get("victory")),
            "base_progress": b.get("progress"),
            "arm_progress": a.get("progress"),
            "progress_delta": None if not b or not a else
                float(a.get("progress", 0.0)) - float(b.get("progress", 0.0)),
            "base_options": b.get("options"),
            "arm_options": a.get("options"),
            "base_ticks": b.get("ticks"),
            "arm_ticks": a.get("ticks"),
        })
    both = sum(r["base_win"] and r["arm_win"] for r in rows)
    arm_only = sum(r["arm_win"] and not r["base_win"] for r in rows)
    base_only = sum(r["base_win"] and not r["arm_win"] for r in rows)
    summary = {
        "games": len(rows),
        "baseline_wins": sum(r["base_win"] for r in rows),
        "arm_wins": sum(r["arm_win"] for r in rows),
        "wins_both": both,
        "wins_arm_only": arm_only,
        "wins_baseline_only": base_only,
        "baseline_progress": base.get("progress"),
        "arm_progress": arm.get("progress"),
        "progress_delta": (None if base.get("progress") is None or arm.get("progress") is None
                           else float(arm["progress"]) - float(base["progress"])),
        "baseline_mean_options": base.get("mean_options"),
        "arm_mean_options": arm.get("mean_options"),
        "baseline_mean_ticks": base.get("mean_ticks"),
        "arm_mean_ticks": arm.get("mean_ticks"),
        "arm_truncations": sum(1 for r in rows
                               if r["arm_ticks"] is not None and r["arm_ticks"] >= 5000),
        "baseline_truncations": sum(1 for r in rows
                                    if r["base_ticks"] is not None and r["base_ticks"] >= 5000),
    }
    print(json.dumps({"summary": summary, "games": rows}, indent=2))


if __name__ == "__main__":
    main()
