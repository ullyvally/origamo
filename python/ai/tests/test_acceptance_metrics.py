import numpy as np
import pytest

from origamo_ai.acceptance_metrics import (auc, first_attempt_mask, per_level_metrics,
                                           precision_at_k, rank_metrics, within_state_metrics)


def test_auc_and_precision_handle_ties_and_absent_classes():
    assert auc([.1, .2, .3, .4], [0, 0, 1, 1]) == pytest.approx(1.0)
    assert auc([.4, .3, .2, .1], [0, 0, 1, 1]) == pytest.approx(0.0)
    assert auc([.5, .5], [0, 1]) == pytest.approx(0.5)
    assert np.isnan(auc([.1], [0]))
    assert precision_at_k([.1, .9, .5], [0, 1, 0], 1) == pytest.approx(1.0)
    assert precision_at_k([.1, .9, .5], [0, 1, 0], 2) == pytest.approx(0.5)
    assert np.isnan(precision_at_k([], [], 0))


def test_first_attempt_mask_keeps_only_the_first_pair():
    assert first_attempt_mask([("a", 1), ("a", 1), ("a", 2), ("b", 1)]) == [True, False, True, True]


def test_per_level_metrics_report_each_level_and_skip_absent_classes():
    rows = [{"level": 62, "score": .9, "label": 1}, {"level": 62, "score": .1, "label": 0},
            {"level": 7, "score": .8, "label": 1}, {"level": 7, "score": .2, "label": 0}]
    result = per_level_metrics(rows)
    assert set(result) == {"62", "7"}
    assert result["62"]["rows"] == 2 and result["62"]["positives"] == 1
    assert result["62"]["auc"] == pytest.approx(1.0)
    assert result["7"]["precision_at_positives"] == pytest.approx(1.0)


def test_within_state_metrics_only_use_mixed_label_groups():
    rows = [
        {"state_key": "s1", "candidate_key": "good", "score": .9, "label": 1},
        {"state_key": "s1", "candidate_key": "bad", "score": .1, "label": 0},
        {"state_key": "s2", "candidate_key": "only", "score": .5, "label": 1},
        {"state_key": "s3", "candidate_key": "topbad", "score": .8, "label": 0},
        {"state_key": "s3", "candidate_key": "bottomgood", "score": .2, "label": 1},
    ]
    result = within_state_metrics(rows)
    assert result["states"] == 3 and result["mixed_states"] == 2
    assert result["mixed_candidates"] == 4 and result["mixed_positives"] == 2
    assert result["top1_precision"] == pytest.approx(.5)
    assert result["topk_precision"] == pytest.approx(.5)
    assert result["top4_precision"] == pytest.approx(.5)
    assert result["topk_recall"] == pytest.approx(1.0)
    assert result["top4_recall"] == pytest.approx(1.0)
    assert result["pairwise_auc"] == pytest.approx(.5)


def test_within_state_metrics_deduplicate_repeated_candidate_rows():
    rows = [{"state_key": "s", "candidate_key": "same", "score": .9, "label": 1},
            {"state_key": "s", "candidate_key": "same", "score": .9, "label": 1},
            {"state_key": "s", "candidate_key": "bad", "score": .1, "label": 0}]
    result = within_state_metrics(rows)
    assert result["mixed_states"] == 1 and result["mixed_candidates"] == 2
    assert result["top1_precision"] == pytest.approx(1.0)


def test_rank_metrics_split_accepted_and_rejected_executions():
    records = [{"rank": 1, "count": 10, "label": 1}, {"rank": 2, "count": 10, "label": 1},
               {"rank": 8, "count": 10, "label": 0}, {"rank": 10, "count": 10, "label": 0}]
    result = rank_metrics(records)
    assert result["accepted"]["samples"] == 2 and result["accepted"]["top1_rate"] == pytest.approx(.5)
    assert result["accepted"]["top4_rate"] == pytest.approx(1.0)
    assert result["rejected"]["top4_rate"] == pytest.approx(0.0)
    assert result["all"]["samples"] == 4
