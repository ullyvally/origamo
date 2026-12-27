"""Tests for the supervised training session (``python/ai/session.py``).

The pure score/planning helpers need no checkpoint or native library; the tests
skip automatically when the torch/native runtime the module imports is absent.
"""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

MODULE_PATH = Path(__file__).resolve().parents[1] / "session.py"


@pytest.fixture(scope="module")
def session():
    sys.path.insert(0, str(MODULE_PATH.parent))
    spec = importlib.util.spec_from_file_location("session", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as error:  # torch/native runtime unavailable
        pytest.skip("session module requires torch/native runtime: %s" % error)
    return module


def _args(**overrides):
    values = {"levels": [6, 14, 27, 40, 62], "suite_seeds": 8,
              "eval_seed_start": 4000000000, "epsilon_decay": 2500, "temperature": 0.1}
    values.update(overrides)
    return SimpleNamespace(**values)


def test_puzzle_score_rewards_solving_over_ticks_over_fill(session):
    assert session.puzzle_score(False, 5000, 0.9, 5000) == pytest.approx(90.0)
    assert session.puzzle_score(True, 5000, 1.0, 5000) == pytest.approx(100100.0)
    assert session.puzzle_score(True, 0, 1.0, 5000) == pytest.approx(200100.0)
    assert session.puzzle_score(True, 2500, 1.0, 5000) == pytest.approx(150100.0)
    # ticks beyond the cap cannot make the tick term negative.
    assert session.puzzle_score(True, 9000, 1.0, 5000) == pytest.approx(100100.0)


def test_one_solve_outranks_filling_the_whole_suite(session):
    one_solve = session.puzzle_score(True, 5000, 1.0, 5000)
    fill_only = sum(session.puzzle_score(False, 5000, 0.9, 5000) for _ in range(40))
    assert one_solve > fill_only


def test_build_suite_is_level_major_and_held_out(session):
    suite = session.build_suite(_args(levels=[6, 14], suite_seeds=3))
    assert suite == [(6, 4000000000), (6, 4000000001), (6, 4000000002),
                     (14, 4000000000), (14, 4000000001), (14, 4000000002)]


def test_build_config_shares_one_v3_recipe(session):
    config = session.build_config(_args(levels=[6, 62], suite_seeds=4))
    assert config.architecture == "candidate_double_dqn_v3"
    assert config.extraction == "softmax" and config.extraction_temperature == 0.1
    assert config.training_levels == [6, 62] and config.evaluation_levels == [6, 62]
    assert config.evaluation_seed_start == 4000000000
    assert config.evaluation_seed_end == 4000000003
    assert config.epsilon_decay_options == 2500
