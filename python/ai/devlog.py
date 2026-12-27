#!/usr/bin/env python3
"""AI007 developer log window.

Renders ``<model>/info/brief.report`` live.  The training side owns that file
and rewrites it atomically (write ``*.tmp`` then ``os.replace``) on its own
clock.  This process is read-only and never touches training state.

The report is machine-readable, not human-facing.  Schema (all fields
optional; unknown fields are displayed too):

    {
      "schema": 1,
      "model": "models/_triage3/s8000",
      "run": "s8000-2026-10-20T14-05",
      "updated": 1792484123.4,                # unix seconds, report write time
      "process": {"pid": 12345, "alive": true, "started": 1792480000.0},
      "training": {
        "options": 12500, "options_delta": 2510, "native_ticks": 140233,
        "updates": 1560, "episodes": 21, "victories": 3,
        "epsilon": 0.05, "options_per_second": 4.9,
        "updates_per_second": 0.6, "replay": 12500,
        "td_loss": 0.0049, "auxiliary_loss": 0.077, "q_mean": 0.39,
        "gradient_norm": 0.33,
        "target_seconds": 0.8, "backward_seconds": 0.02
      },
      "checkpoint": {
        "options": 12000, "name": "000000012000-...-000000001500-...",
        "updated": 1792483000.0, "is_new": true
      },
      "eval": {
        "state": "new",                      # new | stale | running | pending
        "options": 10000, "timestamp": 1792482000.0,
        "progress": 0.482, "wins": 3, "seeds": 48, "solved": 0,
        "score": null, "running_seconds": null,
        "best_progress": 0.482, "best_wins": 3, "trend": "improving"
      },
      "timing": {
        "started": 1792480000.0, "elapsed_seconds": 4123.0,
        "budget_seconds": 18000.0, "remaining_seconds": 13877.0,
        "deadline": 1792498000.0, "target_options": 25000, "eta_seconds": 9000.0
      },
      "control": {
        "stop_requested": true, "stop_request_time": 1792484000.0,
        "stop_applies_at": "next checkpoint (options 13,000)", "stop_applied": false
      },
      "gate": {"status": "improving", "note": "2 chunks above baseline"},
      "events": [{"time": 1792483000.0, "kind": "checkpoint",
                  "text": "checkpoint 12,000 committed"}]
    }

Buttons:
    * ``Request stop`` writes ``<model>/info/REQUEST-STOP`` (JSON with
      ``requested_at``).  It never kills anything: the training driver checks
      the marker at each milestone (chunk/checkpoint boundary), stops cleanly,
      commits its checkpoint, and reports ``control.stop_applied``.  Pressing
      the button again while the marker exists cancels the request and removes
      the file.
    * ``reload`` forces a re-read; ``pause`` freezes the display; ``on top``
      keeps the window above others.

Usage:
    python devlog.py --model-dir models/_triage3/s8000
    python devlog.py --report C:\\...\\brief.report
    python devlog.py --model-dir <dir> --demo          # synthetic report
    python devlog.py --model-dir <dir> --demo --headless --once
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

DEFAULT_STALE_SECONDS = 150.0  # 2 min cadence + 30 s grace
STOP_MARKER_NAME = "REQUEST-STOP"
TIME_KEYS = frozenset(
    {
        "updated",
        "timestamp",
        "time",
        "started",
        "since",
        "run_started",
        "eval_time",
        "last_eval_time",
        "checkpoint_time",
    }
)


def _is_time_key(key: str) -> bool:
    return key in TIME_KEYS or key.endswith("_at") or key.endswith("_time")


def _fmt_time(value: float) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(value)))
    except (OverflowError, OSError, ValueError):
        return str(value)


def _fmt_age(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60:02d}s"
    return f"{seconds // 3600}h {(seconds % 3600) // 60:02d}m"


def _fmt_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 3600}h {(seconds % 3600) // 60:02d}m {seconds % 60:02d}s"


def _bar(fraction: float, width: int = 20) -> str:
    fraction = 0.0 if fraction != fraction else max(0.0, min(1.0, fraction))
    filled = int(round(fraction * width))
    return "[" + "#" * filled + "-" * (width - filled) + f"] {fraction * 100:3.0f}%"


def _stop_marker(path: Path) -> tuple[bool, dict[str, Any]]:
    """Return (exists, payload) for the request-stop marker.  Never raises."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return True, payload if isinstance(payload, dict) else {}
    except FileNotFoundError:
        return False, {}
    except (OSError, ValueError):
        return path.exists(), {}



def _fmt_scalar(key: str, value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        if _is_time_key(key):
            return _fmt_time(value)
        if isinstance(value, int):
            return f"{value:,}"
        if value != 0 and (abs(value) < 1e-3 or abs(value) >= 1e6):
            return f"{value:.3e}"
        return f"{value:.4f}".rstrip("0").rstrip(".")
    if value is None:
        return "-"
    if isinstance(value, (list, tuple)):
        return ", ".join(_fmt_scalar(key, item) for item in value) if value else "-"
    if isinstance(value, dict):
        return json.dumps(value, separators=(",", ":"), sort_keys=True)
    return str(value)


def _report_age(report: dict[str, Any], fallback_mtime: float, now: float) -> float:
    stamp = report.get("updated")
    if isinstance(stamp, (int, float)):
        return max(0.0, now - float(stamp))
    return max(0.0, now - fallback_mtime)


def read_report(path: Path) -> tuple[dict[str, Any] | None, float, str | None]:
    """Return (report, mtime, error).  Never raises."""
    try:
        stat = path.stat()
    except OSError as exc:
        return None, 0.0, f"missing: {exc.strerror or exc}"
    try:
        with path.open("r", encoding="utf-8") as stream:
            value = json.load(stream)
    except (OSError, ValueError) as exc:
        return None, stat.st_mtime, f"unreadable: {exc}"
    if not isinstance(value, dict):
        return None, stat.st_mtime, "unreadable: report is not a JSON object"
    return value, stat.st_mtime, None


def _section(title: str, body: Any, lines: list[list[tuple[str, str]]], indent: int = 2) -> None:
    lines.append([(title, "section")])
    if isinstance(body, dict) and body:
        for key, value in body.items():
            if isinstance(value, dict) and value:
                lines.append([(" " * indent + str(key), "key")])
                for child_key, child_value in value.items():
                    _kv(child_key, child_value, lines, indent + 2)
            elif isinstance(value, list) and value and isinstance(value[0], dict):
                lines.append([(" " * indent + str(key), "key")])
                for item in value:
                    text = " ".join(_fmt_scalar(k, v) for k, v in item.items())
                    lines.append([(" " * (indent + 2) + text, "value")])
            else:
                _kv(key, value, lines, indent)
    elif body is None:
        lines.append([(" " * indent + "-", "dim")])
    else:
        lines.append([(" " * indent + _fmt_scalar(title.lower(), body), "value")])


def _kv(key: str, value: Any, lines: list[list[tuple[str, str]]], indent: int = 2, tag: str = "value") -> None:
    lines.append([(" " * indent + f"{key:<24}", "key"), (_fmt_scalar(key, value), tag)])


def render(
    report: dict[str, Any] | None,
    *,
    report_path: Path,
    now: float,
    stale_after: float,
    fallback_mtime: float = 0.0,
    error: str | None = None,
    waiting: bool = False,
    stop_marker: Path | None = None,
) -> list[list[tuple[str, str]]]:
    """Turn a report object into tagged display lines."""
    lines: list[list[tuple[str, str]]] = []
    lines.append([("AI007 training dev log", "title")])

    state = "WAITING"
    state_tag = "dim"
    age: float | None = None
    if report is not None:
        age = _report_age(report, fallback_mtime, now)
        process = report.get("process") if isinstance(report.get("process"), dict) else {}
        dead = process.get("alive") is False
        expected = bool(process.get("expected_exit"))
        if dead and expected:
            state, state_tag = "DONE", "ok"
        elif dead:
            state, state_tag = "DEAD", "err"
        elif age > stale_after:
            state, state_tag = "STALE", "warn"
        else:
            state, state_tag = "LIVE", "ok"

    model = (report or {}).get("model") or "-"
    run = (report or {}).get("run") or "-"
    pid = ((report or {}).get("process") or {}).get("pid") if isinstance((report or {}).get("process"), dict) else None
    lines.append([("model      ", "key"), (str(model), "value")])
    lines.append([("run        ", "key"), (str(run), "value")])
    lines.append([("pid        ", "key"), (f"{pid if pid is not None else '-'}", "value")])
    if report is not None and age is not None:
        lines.append(
            [
                ("updated    ", "key"),
                (f"{_fmt_time(report.get('updated', now))}  ({_fmt_age(age)} ago)  ", "value"),
                (f"[{state}]", state_tag),
            ]
        )
    else:
        lines.append([("updated    ", "key"), (f"[{state}]", state_tag), (f"  {error or ''}", "dim")])

    if report is None:
        lines.append([])
        lines.append([("Waiting for the training side to write brief.report.", "dim")])
        lines.append([(str(report_path), "dim")])
        if error:
            lines.append([(error, "warn")])
        return lines

    lines.append([])
    timing = report.get("timing") if isinstance(report.get("timing"), dict) else {}
    process = report.get("process") if isinstance(report.get("process"), dict) else {}
    training = report.get("training") if isinstance(report.get("training"), dict) else {}
    started = timing.get("started") if timing.get("started") is not None else process.get("started")
    elapsed = timing.get("elapsed_seconds")
    if elapsed is None and isinstance(started, (int, float)):
        elapsed = now - float(started)
    budget = timing.get("budget_seconds")
    remaining = timing.get("remaining_seconds")
    if remaining is None and isinstance(budget, (int, float)) and isinstance(elapsed, (int, float)):
        remaining = max(0.0, float(budget) - float(elapsed))
    if remaining is None and isinstance(timing.get("deadline"), (int, float)):
        remaining = float(timing["deadline"]) - now
    if remaining is None and isinstance(timing.get("eta_seconds"), (int, float)):
        remaining = timing["eta_seconds"]
    if remaining is None:
        rate = training.get("options_per_second")
        target = timing.get("target_options")
        done = training.get("options")
        if all(isinstance(value, (int, float)) for value in (rate, target, done)) and rate > 0:
            remaining = max(0.0, (float(target) - float(done)) / float(rate))
    lines.append([("SUMMARY", "section")])
    if isinstance(elapsed, (int, float)):
        _kv("elapsed", _fmt_duration(float(elapsed)), lines)
        if isinstance(started, (int, float)):
            lines.append([(" " * 2 + f"{'started':<24}", "key"), (_fmt_time(float(started)), "value")])
    else:
        _kv("elapsed", "-", lines)
    if isinstance(budget, (int, float)):
        _kv("budget", _fmt_duration(float(budget)), lines)
    if isinstance(remaining, (int, float)) and remaining >= 0:
        _kv("remaining", _fmt_duration(float(remaining)), lines)
        lines.append([(" " * 2 + f"{'eta':<24}", "key"),
                      (_fmt_time(now + float(remaining)), "value"),
                      ("  (if nothing changes)", "dim")])
        if isinstance(budget, (int, float)) and budget > 0:
            lines.append([(" " * 2 + f"{'time'.ljust(24)}", "key"), (_bar(float(elapsed or 0) / float(budget)), "value")])
    else:
        _kv("remaining", "unknown", lines)
    if isinstance(training.get("options"), int) and isinstance(timing.get("target_options"), int):
        done, target = training["options"], timing["target_options"]
        lines.append([(" " * 2 + f"{'options'.ljust(24)}", "key"),
                      (f"{done:,} / {target:,}", "value")])
        lines.append([(" " * 26, "key"), (_bar(done / target if target else 0.0), "value")])
    lines.append([])
    _section("TRAINING", report.get("training"), lines)
    lines.append([])
    checkpoint = report.get("checkpoint")
    if isinstance(checkpoint, dict):
        lines.append([("CHECKPOINT", "section")])
        if checkpoint.get("is_new"):
            lines.append([("  new since last brief", "ok")])
        for key, value in checkpoint.items():
            if key == "is_new":
                continue
            _kv(key, value, lines)
    else:
        _section("CHECKPOINT", checkpoint, lines)

    lines.append([])
    evaluation = report.get("eval")
    if isinstance(evaluation, dict):
        eval_state = str(evaluation.get("state") or "?").lower()
        eval_tag = {"new": "ok", "stale": "warn", "running": "warn", "pending": "dim"}.get(
            eval_state, "value"
        )
        lines.append([("EVAL ", "section"), (f"[{eval_state.upper()}]", eval_tag)])
        for key, value in evaluation.items():
            if key == "state":
                continue
            tag = "value"
            if key == "trend":
                tag = {"improving": "ok", "flat": "warn", "degraded": "err"}.get(str(value).lower(), "value")
            elif key in ("score", "best_score"):
                tag = "ok"
            _kv(key, value, lines, tag=tag)
        stamp = evaluation.get("timestamp")
        if isinstance(stamp, (int, float)):
            lines.append([(" " * 2 + f"{'age':<24}", "key"), (_fmt_age(now - float(stamp)), "dim")])
    else:
        _section("EVAL", evaluation, lines)

    lines.append([])
    lines.append([("CONTROL", "section")])
    control = report.get("control") if isinstance(report.get("control"), dict) else {}
    stop_present, _stop_payload = _stop_marker(stop_marker) if stop_marker is not None else (False, {})
    requested = bool(control.get("stop_requested")) or stop_present
    if requested:
        source = "trainer" if control.get("stop_requested") else "this window (marker)"
        lines.append([(" " * 2 + f"{'stop requested':<24}", "key"), (f"YES - {source}", "warn")])
        if isinstance(control.get("stop_request_time"), (int, float)):
            lines.append([(" " * 2 + f"{'requested at':<24}", "key"),
                          (_fmt_time(float(control["stop_request_time"])), "value")])
        applies = control.get("stop_applies_at")
        lines.append([(" " * 2 + f"{'applies at':<24}", "key"),
                      (str(applies or "next milestone (chunk/checkpoint)"), "warn")])
        lines.append(
            [
                (" " * 2 + f"{'applied':<24}", "key"),
                (
                    "yes - training stopped cleanly"
                    if control.get("stop_applied")
                    else "no - waiting for the trainer to reach the milestone",
                    "value",
                ),
            ]
        )
    else:
        lines.append([(" " * 2 + f"{'stop requested':<24}", "key"), ("no", "ok")])
        lines.append([(" " * 2 + f"{'applies at':<24}", "key"), ("-  (press Request stop)", "dim")])
    if stop_marker is not None:
        lines.append([(" " * 2 + f"{'marker'.ljust(24)}", "key"), (str(stop_marker), "dim")])

    lines.append([])
    _section("GATE", report.get("gate"), lines)

    events = report.get("events")
    if isinstance(events, list) and events:
        lines.append([])
        lines.append([("EVENTS", "section")])
        for event in events[-12:]:
            if isinstance(event, dict):
                stamp = event.get("time")
                clock = time.strftime("%H:%M:%S", time.localtime(float(stamp))) if isinstance(stamp, (int, float)) else "--:--:--"
                kind = str(event.get("kind") or "event")
                text = str(event.get("text") or "")
                lines.append([(f"  {clock}  ", "dim"), (f"{kind:<12}", "key"), (text, "value")])
            else:
                lines.append([("  " + str(event), "value")])

    known = {"schema", "model", "run", "updated", "process", "timing", "training",
             "checkpoint", "eval", "control", "gate", "events"}
    extra = {key: value for key, value in report.items() if key not in known}
    if extra:
        lines.append([])
        _section("OTHER", extra, lines)

    lines.append([])
    lines.append([("report ", "key"), (str(report_path), "dim")])
    lines.append([("refresh ", "key"), ("1s", "dim"), ("   stale after ", "key"), (f"{int(stale_after)}s", "dim")])
    if error:
        lines.append([("last error ", "key"), (error, "warn")])
    return lines


def render_text(lines: list[list[tuple[str, str]]]) -> str:
    return "\n".join("".join(text for text, _tag in line) for line in lines)


def split_columns(lines: list[list[tuple[str, str]]]) -> tuple[list[list[tuple[str, str]]], list[list[tuple[str, str]]]]:
    """Left: header/summary/training/checkpoint.  Right: eval onwards."""
    for index, line in enumerate(lines):
        if line and line[0][0].startswith("EVAL"):
            return lines[:index], lines[index:]
    return lines, []


def _demo_write(path: Path, tick: int) -> None:
    """Write a synthetic report so the window can be exercised without training."""
    now = time.time()
    options = 2500 + tick * 120
    phase = tick % 5
    marker_present, _marker = _stop_marker(path.parent / STOP_MARKER_NAME)
    if phase == 0:
        eval_state, progress, wins, eval_options = "pending", None, 0, 0
    elif phase <= 2:
        eval_state, progress, wins, eval_options = "running", 0.482, 3, 10000
    else:
        eval_state, progress, wins, eval_options = "new", 0.482 + 0.01 * (tick // 5), 3 + tick // 5, 10000
    payload = {
        "schema": 1,
        "model": str(path.parent.parent),
        "run": "demo",
        "updated": now,
        "process": {"pid": os.getpid(), "alive": True, "started": now - 900},
        "timing": {
            "started": now - (tick * 2 + 5),
            "budget_seconds": 1800,
            "target_options": 25000,
        },
        "control": {
            "stop_requested": marker_present,
            "stop_request_time": now - 30 if marker_present else None,
            "stop_applies_at": f"next checkpoint (options {((options // 1000) + 1) * 1000:,})" if marker_present else None,
            "stop_applied": False,
        },
        "training": {
            "options": options,
            "options_delta": 120,
            "native_ticks": options * 11,
            "updates": options // 8,
            "episodes": options // 600,
            "victories": tick // 5,
            "epsilon": 0.05,
            "options_per_second": 4.9,
            "updates_per_second": 0.61,
            "replay": options,
            "td_loss": 0.0049,
            "auxiliary_loss": 0.077,
            "q_mean": 0.39,
            "gradient_norm": 0.33,
            "target_seconds": 0.81,
            "backward_seconds": 0.02,
        },
        "checkpoint": {
            "options": (options // 1000) * 1000,
            "name": f"{(options // 1000) * 1000:012d}-...-000000001500",
            "updated": now - 90,
            "is_new": phase == 0,
        },
        "eval": {
            "state": eval_state,
            "options": eval_options,
            "timestamp": now - 240,
            "progress": progress,
            "wins": wins,
            "seeds": 48,
            "solved": wins,
            "score": 300000 + wins * 50000,
            "score_per_puzzle": 8500.0,
            "fill_points": 2337.5,
            "solve_points": wins * 100000,
            "tick_points": 90000.0,
            "mean_ticks": 3838,
            "best_progress": 0.482,
            "best_wins": 3,
            "best_score": 495298,
            "trend": "improving",
        },
        "gate": {"status": "improving", "note": "demo data"},
        "events": [
            {"time": now - 90, "kind": "checkpoint", "text": f"checkpoint {(options // 1000) * 1000:,} committed"},
            {"time": now - 240, "kind": "eval", "text": f"{eval_state}: progress {progress} wins {wins}"},
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp, path)


class Viewer:
    def __init__(self, args: argparse.Namespace) -> None:
        import tkinter as tk

        self.tk = tk
        self.args = args
        self.path: Path = args.report_path
        self.stop_marker: Path = args.stop_marker
        self.root = tk.Tk()
        self.root.title(f"AI007 dev log - {args.label}")
        self.root.configure(bg="#101216")
        self.root.geometry("1440x820")
        if args.topmost:
            self.root.attributes("-topmost", True)
        self.root.minsize(900, 600)

        bar = tk.Frame(self.root, bg="#101216")
        bar.pack(fill="x", padx=8, pady=(8, 4))
        self.status = tk.Label(bar, text="starting", anchor="w", fg="#e6e6e6", bg="#101216",
                               font=("Consolas", 10, "bold"))
        self.status.pack(side="left")
        self.paused_var = tk.BooleanVar(value=False)
        self.top_var = tk.BooleanVar(value=args.topmost)
        tk.Checkbutton(bar, text="pause", variable=self.paused_var, command=self._toggle_pause,
                       fg="#e6e6e6", bg="#101216", selectcolor="#20242b", activebackground="#101216",
                       activeforeground="#ffffff").pack(side="right")
        tk.Checkbutton(bar, text="on top", variable=self.top_var, command=self._toggle_top,
                       fg="#e6e6e6", bg="#101216", selectcolor="#20242b", activebackground="#101216",
                       activeforeground="#ffffff").pack(side="right", padx=(0, 10))
        tk.Button(bar, text="reload", command=self._force_reload, fg="#e6e6e6", bg="#20242b",
                  activebackground="#2b3038", activeforeground="#ffffff", relief="flat").pack(side="right", padx=(0, 10))
        self.stop_button = tk.Button(bar, text="Request stop", command=self._request_stop, fg="#ffb703",
                                     bg="#20242b", activebackground="#2b3038", activeforeground="#ffffff",
                                     relief="flat")
        self.stop_button.pack(side="right", padx=(0, 10))

        body = tk.Frame(self.root, bg="#101216")
        body.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1, uniform="col")
        body.grid_columnconfigure(2, weight=1, uniform="col")
        left = tk.Frame(body, bg="#101216")
        left.grid(row=0, column=0, sticky="nsew")
        tk.Frame(body, bg="#2b3038", width=1).grid(row=0, column=1, sticky="ns", padx=6)
        right = tk.Frame(body, bg="#101216")
        right.grid(row=0, column=2, sticky="nsew")
        self.left_text = self._make_text(left)
        self.right_text = self._make_text(right)

        self.paused = False
        self.tick = 0
        self.last_left = ""
        self.last_right = ""
        self.last_error: str | None = None
        self.root.after(50, self.refresh)
        if args.exit_after:
            self.root.after(int(args.exit_after * 1000), self.root.destroy)

    def _make_text(self, parent):
        tk = self.tk
        scroll = tk.Scrollbar(parent)
        scroll.pack(side="right", fill="y")
        text = tk.Text(parent, wrap="none", bg="#101216", fg="#e6e6e6", insertbackground="#e6e6e6",
                       relief="flat", font=("Consolas", 10), padx=10, pady=8, yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True)
        scroll.config(command=text.yview)
        text.tag_configure("title", foreground="#8ecae6", font=("Consolas", 14, "bold"))
        text.tag_configure("section", foreground="#ffb703", font=("Consolas", 10, "bold"))
        text.tag_configure("key", foreground="#8a8f98")
        text.tag_configure("value", foreground="#e6e6e6")
        text.tag_configure("ok", foreground="#7bd88f", font=("Consolas", 10, "bold"))
        text.tag_configure("warn", foreground="#ffb703", font=("Consolas", 10, "bold"))
        text.tag_configure("err", foreground="#ff6b6b", font=("Consolas", 10, "bold"))
        text.tag_configure("dim", foreground="#6c757d")
        text.config(state="disabled")
        return text

    def _toggle_pause(self) -> None:
        self.paused = bool(self.paused_var.get())
        self.status.config(text="paused - last report kept" if self.paused else "resuming...")

    def _toggle_top(self) -> None:
        self.root.attributes("-topmost", bool(self.top_var.get()))

    def _force_reload(self) -> None:
        self.last_left = ""
        self.last_right = ""

    def _update(self, widget, lines, attr: str) -> None:
        text = render_text(lines)
        if getattr(self, attr) == text:
            return
        view = widget.yview()[0]
        widget.config(state="normal")
        widget.delete("1.0", "end")
        for line in lines:
            for chunk, tag in line:
                widget.insert("end", chunk, tag)
            widget.insert("end", "\n")
        widget.config(state="disabled")
        widget.yview_moveto(view)
        setattr(self, attr, text)

    def _request_stop(self) -> None:
        """Write or remove the stop marker.  Never kills the training process."""
        present, _payload = _stop_marker(self.stop_marker)
        if present:
            try:
                self.stop_marker.unlink()
            except OSError as exc:
                self.status.config(text=f"could not remove marker: {exc}", fg="#ff6b6b")
                return
            self.last_left = ""
            self.last_right = ""
            return

        if not self.args.assume_yes:
            from tkinter import messagebox

            confirmed = messagebox.askyesno(
                "Request stop",
                "Ask training to stop at the next milestone?\n\n"
                "This does not kill the process. The driver sees the marker,\n"
                "finishes the current chunk, commits its checkpoint and exits.\n\n"
                f"Marker: {self.stop_marker}",
                parent=self.root,
            )
            if not confirmed:
                return

        try:
            self.stop_marker.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "requested_at": time.time(),
                "requested_by": "devlog",
                "request": "stop-at-next-milestone",
            }
            tmp = self.stop_marker.with_suffix(self.stop_marker.suffix + ".tmp")
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(tmp, self.stop_marker)
        except OSError as exc:
            self.status.config(text=f"could not write marker: {exc}", fg="#ff6b6b")
            return
        self.last_left = ""
        self.last_right = ""

    def refresh(self) -> None:
        if self.paused:
            self.status.config(text="paused - last report kept")
            self.root.after(int(self.args.interval * 1000), self.refresh)
            return
        if self.args.demo:
            _demo_write(self.path, self.tick)
            self.tick += 1
        report, mtime, error = read_report(self.path)
        self.last_error = error
        lines = render(report, report_path=self.path, now=time.time(),
                       stale_after=self.args.stale_after, fallback_mtime=mtime, error=error,
                       stop_marker=self.stop_marker)
        left_lines, right_lines = split_columns(lines)
        self._update(self.left_text, left_lines, "last_left")
        self._update(self.right_text, right_lines, "last_right")
        if report is None:
            self.status.config(text=f"WAITING for {self.path.name}", fg="#ffb703")
        else:
            age = _report_age(report, mtime, time.time())
            process = report.get("process") if isinstance(report.get("process"), dict) else {}
            if process.get("alive") is False:
                if process.get("expected_exit"):
                    self.status.config(text="DONE - run finished", fg="#7bd88f")
                else:
                    self.status.config(text="DEAD - training process is not running", fg="#ff6b6b")
            elif age > self.args.stale_after:
                self.status.config(text=f"STALE - no brief for {_fmt_age(age)}", fg="#ffb703")
            else:
                self.status.config(text=f"LIVE - updated {_fmt_age(age)} ago", fg="#7bd88f")
        present, _ = _stop_marker(self.stop_marker)
        control = report.get("control") if isinstance(report, dict) and isinstance(report.get("control"), dict) else {}
        if control.get("stop_applied"):
            self.stop_button.config(text="Stop applied", state="disabled", fg="#6c757d")
        else:
            self.stop_button.config(
                text="Cancel stop" if present else "Request stop",
                state="normal",
                fg="#ffb703" if present else "#e6e6e6",
            )
        self.root.after(int(self.args.interval * 1000), self.refresh)


def _headless(args: argparse.Namespace) -> int:
    tick = 0
    while True:
        if args.demo:
            if args.once:
                tick = 0
            _demo_write(args.report_path, tick)
            tick += 1
        report, mtime, error = read_report(args.report_path)
        lines = render(report, report_path=args.report_path, now=time.time(),
                       stale_after=args.stale_after, fallback_mtime=mtime, error=error,
                       stop_marker=args.stop_marker)
        print(render_text(lines), flush=True)
        if args.once:
            return 0
        print("-" * 100, flush=True)
        time.sleep(args.interval)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model-dir", default=None, help="model directory containing info/brief.report")
    p.add_argument("--report", default=None, help="explicit path to brief.report")
    p.add_argument("--interval", type=float, default=1.0, help="screen refresh seconds (default 1.0)")
    p.add_argument("--stale-after", type=float, default=DEFAULT_STALE_SECONDS,
                   help=f"mark report stale after this many seconds (default {DEFAULT_STALE_SECONDS:g})")
    p.add_argument("--topmost", action="store_true", help="keep the window above others")
    p.add_argument("--headless", action="store_true", help="print to stdout instead of opening a window")
    p.add_argument("--once", action="store_true", help="render one report and exit (headless)")
    p.add_argument("--demo", action="store_true", help="write a synthetic brief.report while running")
    p.add_argument("--exit-after", type=float, default=0.0, help="close the window after N seconds")
    p.add_argument("--stop-marker", default=None,
                   help="request-stop marker path (default: <report dir>/REQUEST-STOP)")
    p.add_argument("--assume-yes", action="store_true", help="do not confirm the stop request")
    return p


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    p = parser()
    args = p.parse_args(argv)
    if args.report:
        args.report_path = Path(args.report)
        args.label = args.report_path.parent.parent.name or args.report_path.parent.name
    elif args.model_dir:
        args.report_path = Path(args.model_dir) / "info" / "brief.report"
        args.label = Path(args.model_dir).name
    elif args.demo:
        args.report_path = Path(tempfile.gettempdir()) / "origamo_devlog_demo" / "info" / "brief.report"
        args.label = "demo"
    else:
        p.error("--model-dir or --report is required (or use --demo)")
    args.stop_marker = Path(args.stop_marker) if args.stop_marker else args.report_path.parent / STOP_MARKER_NAME
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    if args.headless or args.once:
        return _headless(args)
    try:
        viewer = Viewer(args)
    except Exception as exc:  # no display, missing tkinter, ...
        print(f"dev log window unavailable ({exc}); falling back to --headless", file=sys.stderr)
        return _headless(args)
    viewer.root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
