"""Tests for the level characterization probe (``python/ai/probe_level.py``).

Only the pure helpers are covered here — the geometry/episode probes need the native
runtime and are exercised by Stage-1 runs; these tests lock the selection rule and
summaries the reports depend on.
"""
import importlib.util
import random
import sys
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "probe_level.py"


@pytest.fixture(scope="module")
def probe():
    sys.path.insert(0, str(MODULE_PATH.parent))
    spec = importlib.util.spec_from_file_location("probe_level", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as error:  # native/torch runtime unavailable
        pytest.skip("probe_level requires the origamo_ai runtime: %s" % error)
    return module


def _candidates():
    from origamo_ai.candidate_options import CandidateKind, CandidateOption
    return tuple(
        [CandidateOption(CandidateKind.TRY, 9, r, t, 0) for r in range(4) for t in range(10)]
        + [CandidateOption(CandidateKind.WAIT, duration=d) for d in (1, 4, 16, 64)]
        + [CandidateOption(CandidateKind.DUMP)]
    )


def test_pick_family_random_never_returns_none_for_live_sets_and_stays_in_set(probe):
    candidates = _candidates()
    rng = random.Random(7)
    picked = {probe.pick_family_random(candidates, rng) for _ in range(200)}
    assert picked <= set(candidates)
    kinds = {c.kind for c in picked}
    assert kinds == {c.kind for c in candidates}  # every family reachable
    assert probe.pick_family_random((), rng) is None


def test_pick_family_random_is_family_balanced_not_size_weighted(probe):
    candidates = _candidates()  # 40 TRY vs 1 DUMP
    rng = random.Random(11)
    kinds = [probe.pick_family_random(candidates, rng).kind for _ in range(2000)]
    dump_share = kinds.count(candidates[-1].kind) / len(kinds)
    assert dump_share > 0.1  # ~1/3 of families present, independent of TRY bulk


def test_summarize_reports_mean_min_max_and_ignores_missing(probe):
    rows = [{"x": 2.0}, {"x": 4.0}, {"y": 1}]
    assert probe.summarize(rows, "x") == {"mean": 3.0, "min": 2.0, "max": 4.0}
    assert probe.summarize(rows, "z") is None
