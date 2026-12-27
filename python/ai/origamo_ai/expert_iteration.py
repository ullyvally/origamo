"""Expert-iteration data pipeline for AI007 v5 (README-DETAILED-AI.md §5, Stage 3).

The agent's own archived victories — written by ``ai007_train.run``/``evaluate``
with the win-schema-v2 decision log — are the strategic teacher. Nothing else
may enter the pool: no human replays, no simulator validity queries, no external
demonstrations. Each decision record stores the visible state, the option history,
the played candidate, the config-convention option reward, elapsed ticks, and the
placement outcome; the value target is the discounted return-to-go recomputed by
the same SMDP recursion the n-step replay uses:

    G_i = r_i + gamma_per_tick ** elapsed_i * G_(i+1),    G_N+1 = 0 (terminal win)

Usage::

    dataset = WinDataset(["models/<arm>/wins/*.json"], config)
    batch = dataset.sample_batch(rng, 16)
    metrics = learner.train_win_batch(batch)
"""
from __future__ import annotations
import glob, json
from pathlib import Path

from .ai007 import AI007Config, rec_event_vector
from .candidate_options import (CandidateKind, CandidateOption, OptionHistoryEvent,
                                OptionOutcome, VisibleState, enumerate_candidates)

WIN_SCHEMA_WITH_DECISIONS = 2


def decision_record(transition, history_before, entry_reward):
    """Serialize one executed option into a win-archive decision record.

    ``history_before`` is the lane's option history as of the decision moment
    (the same tuple fed to the learner), ``entry_reward`` is the config-convention
    option reward from ``transition_entry`` (identical to the replay entry).
    """
    return {
        "state": transition.start_observation.to_dict(),
        "history": [event.to_dict() for event in history_before],
        "candidate": transition.candidate.to_dict(),
        "reward": float(entry_reward),
        "elapsed": int(transition.elapsed_ticks_total),
        "placement_label": 1 if transition.placement_accepted else 0 if transition.placement_rejected else -1,
        "outcome": transition.option_outcome.name,
    }


def _decode(row):
    state = VisibleState.from_dict(row["state"])
    history = tuple(OptionHistoryEvent.from_dict(event) for event in row.get("history", ()))
    candidate = CandidateOption.from_dict(row["candidate"])
    outcome = OptionOutcome[row.get("outcome", "WAITED")]
    return {"state": state, "history": history, "candidate": candidate,
            "reward": float(row["reward"]), "elapsed": int(row["elapsed"]),
            "placement_label": int(row.get("placement_label", -1)),
            "outcome": outcome}


def _returns_to_go(rows, config):
    """Reverse SMDP recursion; identical composition rule to replay n-step targets."""
    running = 0.0
    for row in reversed(rows):
        running = row["reward"] + (config.gamma_per_tick ** row["elapsed"]) * running
        row["target"] = running
    return rows


class WinDataset:
    """Pooled decisions from self-generated verified win archives (schema v2+)."""

    def __init__(self, paths, config=None, decision_filter="all"):
        self.config = config or AI007Config()
        self.files = []
        self.rows = []
        self.event_sequences = []
        self.decision_filter = decision_filter
        for path in sorted(set(str(p) for p in paths)):
            loaded = self._load_file(Path(path))
            if loaded:
                self.files.append(loaded)
        self._apply_filter()
        if not self.rows:
            raise ValueError("no win archives with decision logs were found "
                             "(win_schema >= 2 required; rerun evaluate with the v5 build to harvest)")

    def _load_file(self, path):
        if not path.exists():
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        if int(value.get("win_schema", 1)) < WIN_SCHEMA_WITH_DECISIONS:
            return None
        decisions = value.get("decisions")
        if not decisions:
            return None
        metadata = {"path": str(path), "level": int(value["level"]), "seed": int(value["seed"]),
                    "difficulty": int(value.get("difficulty", 0)),
                    "completion_ticks": int(value.get("completion_ticks", 0))}
        rows = _returns_to_go([_decode(row) for row in decisions], self.config)
        events = []
        for index, row in enumerate(rows):
            next_progress = rows[index + 1]["state"].progress() if index + 1 < len(rows) else 1.0
            events.append(rec_event_vector(
                int(row["candidate"].kind), row["candidate"].rotation_delta,
                row["candidate"].anchor, row["candidate"].duration, int(row["outcome"]),
                next_progress - row["state"].progress(), row["elapsed"]))
        file_index = len(self.event_sequences)
        self.event_sequences.append(tuple(events))
        for position, row in enumerate(rows):
            row["win"] = metadata
            row["file"] = file_index
            row["position"] = position
        self.rows.extend(rows)
        return metadata

    def _apply_filter(self):
        if self.decision_filter == "placement":
            self.rows = [row for row in self.rows if row.get("placement_label", -1) >= 0]
        elif self.decision_filter != "all":
            raise ValueError(f"unknown decision filter: {self.decision_filter}")

    def __len__(self):
        return len(self.rows)

    def stats(self):
        return {"files": len(self.files), "decisions": len(self.rows),
                "wins": [{"level": file["level"], "seed": file["seed"],
                          "completion_ticks": file["completion_ticks"]} for file in self.files]}

    def sample_batch(self, rng, batch_size):
        """Sample decisions and enumerate their candidate sets lazily.

        Enumeration is a pure function of the visible state, so the label must be
        present; a mismatch (schema drift, tampered archive) is a hard error, not
        a silent skip.
        """
        batch = []
        attempts = 0
        while len(batch) < batch_size and attempts < batch_size * 40:
            attempts += 1
            row = self.rows[rng.randrange(len(self.rows))]
            candidates = enumerate_candidates(row["state"])
            try:
                label = list(candidates).index(row["candidate"])
            except ValueError:
                raise ValueError("win archive label is not in the enumerated candidate set — "
                                 "archive/env schema mismatch")
            batch.append({"state": row["state"], "history": row["history"], "candidates": candidates,
                          "label": label, "target": row["target"],
                          "placement_label": row["placement_label"],
                          "prefix_events": self.event_sequences[row["file"]][:row["position"]]})
        if len(batch) < batch_size:
            raise ValueError("insufficient decisions for the requested batch")
        return batch


def _target_group(state, candidate):
    for row in state.targets:
        if int(row[0]) == int(candidate.target_id):
            return int(row[5])
    return -1


def goal_examples(paths, positives=4, negatives=12, seed=1):
    """Features/labels for the goal head from our own winning trajectories.

    Positive = candidate targeting the same visible group as the placement the
    winning play actually made. No future state, hidden answer, or external data
    is read; this is a group-level behavioural prior from self-generated wins.
    """
    import random
    from .ai007 import group_features
    rng = random.Random(seed)
    examples = []
    for path in paths:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if int(data.get("win_schema", 1)) < WIN_SCHEMA_WITH_DECISIONS:
            continue
        for row in data.get("decisions", ()):
            state = VisibleState.from_dict(row["state"])
            played = CandidateOption.from_dict(row["candidate"])
            if played.kind not in (CandidateKind.TRY, CandidateKind.TRY_SELECTED):
                continue
            group = _target_group(state, played)
            if group < 0:
                continue
            candidates = enumerate_candidates(state)
            same = [c for c in candidates if _target_group(state, c) == group]
            other = [c for c in candidates if _target_group(state, c) != group]
            rng.shuffle(same); rng.shuffle(other)
            for candidate in same[:positives]:
                examples.append((group_features(state, candidate), 1.0))
            for candidate in other[:negatives]:
                examples.append((group_features(state, candidate), 0.0))
    if not examples:
        raise ValueError("no goal examples could be built from the supplied win archives")
    return examples


def discover_win_archives(model_dirs):
    """All win archives under the given model directories (or explicit file paths)."""
    paths = []
    for entry in model_dirs:
        candidate = Path(entry)
        if candidate.is_dir():
            paths.extend(glob.glob(str(candidate / "wins" / "*.json")))
        elif candidate.suffix == ".json":
            paths.append(str(candidate))
    return sorted(set(paths))
