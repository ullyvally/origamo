"""Collect an AI007 model's archived wins into ``<model>/info/wins.txt``.

Each win archive under ``<model>/wins/`` records the level ordinal, difficulty,
seed, completion time in ticks, and the recorded primitive action sequence.  It
does **not** record the in-game score: the native simulator has no score concept
(score lives only in the C++ game), so no score column is produced here.

The report is meant to drive live re-verification.  For every win it prints the
exact developer-console command::

    goto <level title> ai <model> <seed> <difficulty>

Run that in the game (F12 console) with the AI bridge up to watch the model play
the archived scenario live.  The policy that produced these archives samples with
softmax, so a live run starts from the identical RNG state but may take a
different path: a live **win** is real evidence, a live **loss** is not a
disproof.  ``ai007_train verify-wins`` separately proves each archive is a
genuine valid win (the recorded actions really do solve that seed).

Usage (from ``python/ai``)::

    python wins.py --model-dir models/_triage3/s2500
    python wins.py --model-dir models/_triage3/s2500 --output -
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path

DIFFICULTY_NAMES = {0: "Standard", 1: "Easy", 2: "Expert"}
DIFFICULTY_TOKENS = {0: "standard", 1: "easy", 2: "expert"}

# {"tod2", "WISE", "Wise Men", "origam10.xmi"}, // 62
_LEVEL_ROW = re.compile(
    r'\{\s*"[^"]*"\s*,\s*"[^"]*"\s*,\s*"([^"]*)"\s*,\s*"[^"]*"\s*\}\s*,?\s*//\s*(\d+)'
)


def level_titles(repo_root: Path) -> dict[int, str]:
    """Ordinal -> title, parsed from the single C++ source of truth.

    Returns an empty mapping if the table cannot be found; callers fall back to
    ``#<ordinal>``.  Parsing the table avoids duplicating 119 titles in Python
    where they would silently drift.
    """
    source = repo_root / "cpp" / "game" / "original_exe_data.cpp"
    if not source.is_file():
        return {}
    text = source.read_text(encoding="utf-8", errors="replace")
    titles = {}
    for title, ordinal in _LEVEL_ROW.findall(text):
        titles[int(ordinal)] = title
    return titles


def resolve_model_token(model_dir: Path, models_dir: Path | None) -> str:
    """The name the bridge ``resolve_model`` accepts for this model."""
    model_dir = model_dir.resolve()
    if models_dir is not None:
        try:
            return model_dir.relative_to(models_dir.resolve()).as_posix()
        except ValueError:
            pass
    parts = model_dir.parts
    if "models" in parts:
        index = len(parts) - 1 - parts[::-1].index("models")
        relative = "/".join(parts[index + 1:])
        if relative:
            return relative
    return model_dir.name


def seed_class(seed: int, config: dict) -> str:
    """Classify a seed as a held-out evaluation seed, a training seed, or other."""
    evaluation = (config.get("evaluation_seed_start"), config.get("evaluation_seed_end"))
    training = (config.get("training_seed_start"), config.get("training_seed_end"))
    if None not in evaluation and evaluation[0] <= seed <= evaluation[1]:
        return "eval"
    if None not in training and training[0] <= seed <= training[1]:
        return "train"
    return "other"


def load_wins(model_dir: Path) -> list[dict]:
    wins = []
    for path in sorted((model_dir / "wins").glob("*.json")):
        try:
            payload = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        wins.append({
            "file": path.name,
            "level": int(payload.get("level", 0)),
            "difficulty": int(payload.get("difficulty", 0)),
            "seed": int(payload.get("seed", 0)),
            "ticks": int(payload.get("completion_ticks", 0)),
            "actions": len(payload.get("primitives", []) or []),
        })
    return wins


def render(model_dir: Path, model_token: str, wins: list[dict], titles: dict[int, str],
           config: dict) -> str:
    lines = []
    lines.append("Origamo AI007 win archive")
    lines.append("model      : %s" % model_dir)
    lines.append("bridge name: %s" % model_token)
    lines.append("generated  : %s" % time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    lines.append("wins       : %d" % len(wins))
    lines.append("note       : archives record level, difficulty, seed, completion time")
    lines.append("             (ticks) and the recorded primitive actions.  The native")
    lines.append("             simulator does not track the in-game score, so no score is")
    lines.append("             listed.  The policy is stochastic (softmax): re-verify live")
    lines.append("             with the last column - a live win is evidence, a live loss")
    lines.append("             is not a disproof.")
    lines.append("")
    if not wins:
        lines.append("no wins recorded under %s" % (model_dir / "wins"))
        return "\n".join(lines) + "\n"

    rows = []
    for win in sorted(wins, key=lambda w: w["seed"]):
        title = titles.get(win["level"], "#%d" % win["level"])
        difficulty = DIFFICULTY_NAMES.get(win["difficulty"], str(win["difficulty"]))
        command = "goto %s ai %s %d %s" % (
            title, model_token, win["seed"],
            DIFFICULTY_TOKENS.get(win["difficulty"], str(win["difficulty"])))
        rows.append([
            str(win["level"]), title, difficulty, str(win["seed"]),
            str(win["ticks"]), str(win["actions"]), seed_class(win["seed"], config),
            command,
        ])

    headers = ["level", "title", "difficulty", "seed", "ticks", "actions", "class", "verify"]
    widths = [max(len(headers[i]), max(len(row[i]) for row in rows)) for i in range(len(headers))]
    lines.append("  #  " + "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    for index, row in enumerate(rows, start=1):
        cells = "  ".join(row[i].ljust(widths[i]) for i in range(len(headers)))
        lines.append("%3d  %s" % (index, cells))

    ticks = [win["ticks"] for win in wins]
    lines.append("")
    lines.append("summary: %d wins; ticks min %d / median %d / max %d" % (
        len(wins), min(ticks), int(statistics.median(ticks)), max(ticks)))
    training_wins = [win for win in wins if seed_class(win["seed"], config) == "train"]
    if training_wins:
        lines.append("warning: %d win(s) came from training seeds (%s); the model saw" % (
            len(training_wins), ", ".join(str(win["seed"]) for win in training_wins)))
        lines.append("         those seeds during training, so they are not evidence of")
        lines.append("         generalization.")
    return "\n".join(lines) + "\n"


def build_report(model_dir: Path, repo_root: Path, models_dir: Path | None) -> str:
    config = {}
    config_path = model_dir / "config.json"
    if config_path.is_file():
        try:
            config = json.loads(config_path.read_text())
        except ValueError:
            config = {}
    titles = level_titles(repo_root)
    model_token = resolve_model_token(model_dir, models_dir)
    return render(model_dir, model_token, load_wins(model_dir), titles, config)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Collect an AI007 model's wins into info/wins.txt")
    parser.add_argument("--model-dir", required=True, help="model directory containing config.json and wins/")
    parser.add_argument("--models-dir", default=None,
                        help="models root used to name the model for the bridge (default: infer from the path)")
    parser.add_argument("--repo-root", default=None,
                        help="repository root holding cpp/game/original_exe_data.cpp (default: inferred)")
    parser.add_argument("--output", default=None,
                        help="output file (default <model-dir>/info/wins.txt; '-' writes to stdout)")
    args = parser.parse_args(argv)

    model_dir = Path(args.model_dir)
    if not model_dir.is_dir():
        parser.error("model directory not found: %s" % model_dir)
    repo_root = Path(args.repo_root) if args.repo_root else Path(__file__).resolve().parents[2]
    models_dir = Path(args.models_dir) if args.models_dir else None

    text = build_report(model_dir, repo_root, models_dir)
    if args.output == "-":
        sys.stdout.write(text)
        return 0
    output = Path(args.output) if args.output else model_dir / "info" / "wins.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8")
    print("wrote %s" % output)
    for line in text.splitlines():
        if line.startswith("summary:") or line.startswith("wins "):
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
