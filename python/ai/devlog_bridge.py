#!/usr/bin/env python3
"""Read-only brief.report bridge for sweep.py runs.

``sweep.py`` trains through ``ai007_train run`` directly, which writes
``info/training_metrics.jsonl`` and ``info/status.json`` but not the
``info/brief.report`` file consumed by ``devlog.py``.  This process watches a
sweep root, follows whichever arm is currently writing metrics, and mirrors a
small read-only report into a stable location:

    <root>/_live/info/brief.report

It never writes into the model directories and never talks to the trainer.
Point ``devlog.py`` at ``<root>/_live`` while a sweep is running.

Usage:
    python devlog_bridge.py --root models/_screen1 --target-options 75000
    python devlog_bridge.py --root models/_screen1 --target-options 75000 --once
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    for attempt in range(50):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 49:
                raise
            time.sleep(0.1)


def last_metrics(path: Path) -> dict[str, Any]:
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


def active_arm(root: Path) -> tuple[Path | None, Path | None, dict[str, Any]]:
    """Return (model_dir, metrics_path, metrics) for the newest live arm."""
    best: tuple[float, Path, Path, dict[str, Any]] | None = None
    for metrics_path in root.glob("*/info/training_metrics.jsonl"):
        model = metrics_path.parent.parent
        if model.name.startswith("_"):
            continue
        metrics = last_metrics(metrics_path)
        if not metrics:
            continue
        try:
            stamp = metrics_path.stat().st_mtime
        except OSError:
            continue
        if best is None or stamp > best[0]:
            best = (stamp, model, metrics_path, metrics)
    if best is None:
        return None, None, {}
    return best[1], best[2], best[3]


def checkpoint_info(model: Path, previous_name: str | None) -> dict[str, Any]:
    latest = read_json(model / "checkpoints" / "latest.json", {})
    if not isinstance(latest, dict):
        latest = {}
    name = str(latest.get("save_id") or "")
    try:
        options = int(name.split("-", 1)[0])
    except ValueError:
        options = 0
    path = model / "checkpoints" / "snapshots" / f"{name}.pt"
    try:
        updated = path.stat().st_mtime
    except OSError:
        updated = None
    return {
        "options": options,
        "name": name or None,
        "updated": updated,
        "is_new": bool(name and name != previous_name),
        "note": "initial; sweep.py writes its final checkpoint at the end",
    }


def build_report(
    model: Path,
    metrics: dict[str, Any],
    metrics_path: Path,
    *,
    target_options: int,
    previous_name: str | None,
    last_options: int | None,
) -> dict[str, Any]:
    now = time.time()
    try:
        metrics_age = max(0.0, now - metrics_path.stat().st_mtime)
    except OSError:
        metrics_age = 0.0
    options = int(metrics.get("options") or 0)
    rate = metrics.get("options_per_second")
    elapsed = metrics.get("elapsed_seconds")
    started = now - float(elapsed) if isinstance(elapsed, (int, float)) else None
    remaining = None
    if isinstance(rate, (int, float)) and rate > 0 and target_options > options:
        remaining = (target_options - options) / float(rate)
    delta = None if last_options is None else options - last_options

    training = {
        "options": options,
        "options_delta": delta,
        "native_ticks": metrics.get("native_ticks"),
        "updates": metrics.get("updates"),
        "episodes": metrics.get("episodes"),
        "victories": metrics.get("victories"),
        "epsilon": metrics.get("epsilon"),
        "options_per_second": rate,
        "updates_per_second": metrics.get("updates_per_second"),
        "replay": metrics.get("replay"),
        "td_loss": metrics.get("td_loss"),
        "auxiliary_loss": metrics.get("auxiliary_loss"),
        "q_mean": metrics.get("q_mean"),
        "gradient_norm": metrics.get("gradient_norm"),
        "target_seconds": metrics.get("target_seconds"),
        "backward_seconds": metrics.get("backward_seconds"),
        "learner_seconds": metrics.get("learner_seconds"),
        "inference_seconds": metrics.get("inference_seconds"),
        "accepted": metrics.get("accepted"),
        "rejected": metrics.get("rejected"),
    }

    return {
        "schema": 1,
        "model": str(model),
        "run": model.name,
        "updated": now,
        "process": {
            "pid": None,
            "alive": metrics_age < 180.0,
            "expected_exit": False,
            "phase": "training" if metrics_age < 180.0 else "no recent telemetry",
            "started": started,
        },
        "timing": {
            "started": started,
            "elapsed_seconds": elapsed,
            "target_options": target_options or None,
            "eta_seconds": remaining,
        },
        "training": training,
        "checkpoint": checkpoint_info(model, previous_name),
        "eval": {
            "state": "pending",
            "note": "held-out evaluation runs after this arm finishes",
            "seeds": 20,
            "levels": "102,112",
        },
        "control": {
            "stop_requested": False,
            "stop_applies_at": "not available through sweep.py; stop the sweep process instead",
            "stop_applied": False,
        },
        "gate": {
            "status": "running",
            "note": "3-arm screen: v3-baseline / v4-joint / v4-joint-rejh",
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", required=True, help="sweep root containing the arm directories")
    parser.add_argument("--target-options", type=int, default=0, help="options per arm for the progress bar/ETA")
    parser.add_argument("--out", default=None, help="report path (default <root>/_live/info/brief.report)")
    parser.add_argument("--interval", type=float, default=2.0, help="seconds between report rewrites")
    parser.add_argument("--idle-exit", type=float, default=900.0, help="exit after this many seconds without new metrics")
    parser.add_argument("--once", action="store_true", help="write one report and exit")
    args = parser.parse_args(argv)

    root = Path(args.root)
    out = Path(args.out) if args.out else root / "_live" / "info" / "brief.report"
    previous_name: str | None = None
    previous_arm: Path | None = None
    last_options: int | None = None
    last_metrics_mtime: float | None = None
    last_change = time.time()

    while True:
        model, metrics_path, metrics = active_arm(root)
        if model is None or metrics_path is None:
            if args.once:
                print(f"no training metrics under {root}", flush=True)
                return 1
            time.sleep(args.interval)
            continue

        try:
            mtime = metrics_path.stat().st_mtime
        except OSError:
            mtime = 0.0
        if model != previous_arm:
            previous_arm = model
            last_options = None
        if last_metrics_mtime is None or mtime > last_metrics_mtime:
            last_metrics_mtime = mtime
            last_change = time.time()

        report = build_report(
            model,
            metrics,
            metrics_path,
            target_options=args.target_options,
            previous_name=previous_name,
            last_options=last_options,
        )
        write_json(out, report)
        previous_name = str((report.get("checkpoint") or {}).get("name") or "") or None
        last_options = int(metrics.get("options") or 0)
        if args.once:
            print(str(out))
            return 0
        if args.idle_exit > 0 and time.time() - last_change > args.idle_exit:
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
