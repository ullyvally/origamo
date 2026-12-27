"""Small, testable acceptance metrics for AI007 diagnostics.

Rows are plain dictionaries so the probe does not need to know how a replay
entry was loaded.  Every metric here uses only executed placement labels from
the replay journal; no simulator validity oracle is consulted.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np


def auc(scores, labels):
    """Rank AUC with average ranks for ties (NaN when one class is absent)."""
    scores = np.asarray(scores, np.float64)
    labels = np.asarray(labels)
    if len(scores) == 0:
        return float("nan")
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(len(scores))
    ranks[order] = np.arange(1, len(scores) + 1)
    ordered = scores[order]
    i = 0
    while i < len(ordered):
        j = i
        while j + 1 < len(ordered) and ordered[j + 1] == ordered[i]:
            j += 1
        if j > i:
            ranks[order[i:j + 1]] = (i + 1 + j + 1) / 2.0
        i = j + 1
    positive = labels == 1
    negative = ~positive
    if positive.sum() == 0 or negative.sum() == 0:
        return float("nan")
    return float((ranks[positive].sum() - positive.sum() * (positive.sum() + 1) / 2.0) /
                 (positive.sum() * negative.sum()))


def precision_at_k(scores, labels, k):
    if k <= 0 or len(scores) == 0:
        return float("nan")
    index = np.argsort(-np.asarray(scores), kind="mergesort")[:k]
    return float(np.asarray(labels)[index].mean())


def first_attempt_mask(keys):
    """True only for the first occurrence of each key, preserving order."""
    seen = set()
    result = []
    for key in keys:
        first = key not in seen
        seen.add(key)
        result.append(first)
    return result


def per_level_metrics(rows, min_rows=1):
    """Global and per-level AUC / precision at the number of positives."""
    grouped = defaultdict(list)
    for row in rows:
        grouped[int(row["level"])].append(row)
    result = {}
    for level, group in sorted(grouped.items()):
        if len(group) < min_rows:
            continue
        scores = [row["score"] for row in group]
        labels = [int(row["label"]) for row in group]
        positive = sum(labels)
        negative = len(labels) - positive
        result[str(level)] = {
            "rows": len(group),
            "positives": positive,
            "negatives": negative,
            "base_rate": positive / max(1, len(group)),
            "auc": _none_if_nan(auc(scores, labels)),
            "precision_at_positives": _none_if_nan(precision_at_k(scores, labels, positive)),
        }
    return result


def within_state_metrics(rows, k=4):
    """Rank metrics only for exact states that contain both labels.

    Replay usually stores one executed action per state, so this is intentionally
    reported with its mixed-state count.  The broader, label-free check on every
    logged state is the executed-candidate rank computed by the probe.
    """
    grouped = defaultdict(dict)
    for row in rows:
        # Keep the first attempt for each (state, candidate) pair.
        grouped[row["state_key"]].setdefault(row["candidate_key"], row)
    top1 = []
    topk_precision = []
    topk_recall = []
    pairwise = []
    positives = negatives = candidates = 0
    for group in grouped.values():
        attempts = list(group.values())
        labels = [int(row["label"]) for row in attempts]
        if 0 not in labels or 1 not in labels:
            continue
        candidates += len(attempts)
        positives += sum(labels)
        negatives += len(labels) - sum(labels)
        ordered = sorted(attempts, key=lambda row: (-float(row["score"]), repr(row["candidate_key"])))
        top1.append(int(ordered[0]["label"]))
        width = min(k, len(ordered))
        chosen = ordered[:width]
        topk_precision.append(sum(int(row["label"]) for row in chosen) / width)
        topk_recall.append(sum(int(row["label"]) for row in chosen) / sum(labels))
        positive_rows = [row for row in ordered if int(row["label"]) == 1]
        negative_rows = [row for row in ordered if int(row["label"]) == 0]
        pair_scores = []
        for positive in positive_rows:
            for negative in negative_rows:
                if positive["score"] > negative["score"]:
                    pair_scores.append(1.0)
                elif positive["score"] == negative["score"]:
                    pair_scores.append(0.5)
                else:
                    pair_scores.append(0.0)
        pairwise.append(float(np.mean(pair_scores)))
    mixed = len(top1)
    result = {
        "states": len(grouped),
        "mixed_states": mixed,
        "mixed_candidates": candidates,
        "mixed_positives": positives,
        "mixed_negatives": negatives,
        "top1_precision": float(np.mean(top1)) if top1 else None,
        "topk_precision": float(np.mean(topk_precision)) if topk_precision else None,
        "topk_recall": float(np.mean(topk_recall)) if topk_recall else None,
        "pairwise_auc": float(np.mean(pairwise)) if pairwise else None,
        "k": k,
    }
    if k == 4:
        result["top4_precision"] = result["topk_precision"]
        result["top4_recall"] = result["topk_recall"]
    return result


def _rank_summary(records):
    if not records:
        return None
    ranks = np.asarray([record["rank"] for record in records], np.float64)
    counts = np.asarray([record["count"] for record in records], np.float64)
    percentiles = 1.0 - (ranks - 1.0) / np.maximum(1.0, counts - 1.0)
    return {
        "samples": len(records),
        "top1_rate": float(np.mean(ranks == 1)),
        "top4_rate": float(np.mean(ranks <= 4)),
        "median_rank": float(np.median(ranks)),
        "mean_percentile": float(np.mean(percentiles)),
    }


def rank_metrics(records):
    """Summarise the rank of the executed candidate among all enumerated ones.

    ``records`` need ``rank`` (1-based), ``count`` (candidate-set size) and
    ``label`` (executed placement outcome).  Rank is label-free for unexecuted
    candidates, so the positive subset is a recall@k proxy and the negative
    subset reports how often known-bad executions still rank near the top.
    """
    accepted = [record for record in records if int(record["label"]) == 1]
    rejected = [record for record in records if int(record["label"]) == 0]
    return {"all": _rank_summary(records), "accepted": _rank_summary(accepted),
            "rejected": _rank_summary(rejected)}


def _none_if_nan(value):
    return None if value is None or not np.isfinite(value) else float(value)
