"""Tests for the Stage-5a expected-progress head and lookahead selection."""
import json
import random
from dataclasses import asdict

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from origamo_ai.ai007 import AI007Config, CandidateQNetwork, DoubleDQN, ReplayBuffer, ReplayEntry
from origamo_ai.ai007_train import select
from origamo_ai.candidate_options import CandidateKind, CandidateOption, VisibleState


def v5_config(**overrides):
    return AI007Config(architecture="expert_iteration_v5", hidden_dim=32, attention_layers=1,
                       training_levels=[104], evaluation_levels=[104], **overrides)


def open_state(tick=0):
    # kind=2 target at state=1: needs 2 more accepted pieces; no progress yet
    return VisibleState(104, 0, tick, 0, 0, True, 1, 0, ((3, 100, 80, 2, 1, 4, 0),), ((9, 1, 0, 40, 344),), ())


def done_state(tick=1):
    return VisibleState(104, 0, tick, 0, 0, True, 1, 0, ((3, 100, 80, 2, 3, 4, 0),), ((9, 1, 0, 40, 344),), ())


def progress_entry(sequence, candidate):
    return ReplayEntry(0, 7, sequence, open_state(sequence), (), candidate, 0.1, 2,
                       done_state(sequence + 2), (), False, False, 1, 1, 104, 5)


def test_progress_head_absent_by_default_and_additive_when_enabled():
    plain = CandidateQNetwork(v5_config())
    assert plain.progress_head is None
    assert plain.progress_scores(plain.encode_states([open_state()], [()]), [open_state()], [()]) is None
    armed = CandidateQNetwork(v5_config(expected_progress_head=True))
    assert armed.progress_head is not None
    added = set(armed.state_dict()) - set(plain.state_dict())
    assert added and all(key.startswith("progress_head.") for key in added)
    # v1-v4 default networks are untouched
    for arch in ("candidate_double_dqn_v1", "candidate_double_dqn_v2", "candidate_double_dqn_v3", "candidate_double_dqn_v4"):
        assert CandidateQNetwork(AI007Config(architecture=arch, hidden_dim=32, attention_layers=1)).progress_head is None


def test_lookahead_config_validation_rules():
    with pytest.raises(ValueError):
        v5_config(lookahead_mode="combined").validate()  # head not enabled
    with pytest.raises(ValueError):
        v5_config(lookahead_mode="magic").validate()
    with pytest.raises(ValueError):
        v5_config(lookahead_progress_weight=-1).validate()
    with pytest.raises(ValueError):
        v5_config(expected_progress_head=True, progress_loss_weight=-.5).validate()
    config = v5_config(expected_progress_head=True, lookahead_mode="progress", lookahead_progress_weight=5.).validate()
    from dataclasses import asdict as _asdict
    assert _asdict(AI007Config(**json.loads(json.dumps(_asdict(config)))).validate()) == _asdict(config)


def test_legacy_config_dicts_load_with_lookahead_off():
    legacy = asdict(v5_config())  # pretend a stage-4-era file lacked the new keys
    for key in ("expected_progress_head", "progress_loss_weight", "lookahead_mode", "lookahead_progress_weight"):
        legacy.pop(key, None)
    config = AI007Config(**legacy).validate()
    assert config.lookahead_mode == "off" and not config.expected_progress_head
    assert DoubleDQN(config).online.progress_head is None  # old checkpoints load unchanged


def test_train_batch_reports_and_reduces_progress_loss():
    config = v5_config(batch_size=8, n_step=1, learning_rate=1e-3, target_update_interval=1000,
                       expected_progress_head=True, progress_loss_weight=1.0)
    torch.manual_seed(5)
    learner = DoubleDQN(config)
    replay = ReplayBuffer(64)
    candidate = CandidateOption(CandidateKind.TRY_SELECTED, -1, 0, 3, 0)
    for sequence in range(12):
        replay.add(progress_entry(sequence, candidate))
    first = last = None
    for update in range(40):
        metrics = learner.train_batch(replay.sample(8, 1, .9, True, random.Random(update)), replay=replay)
        assert np.isfinite([metrics["progress_loss"], metrics["progress_pred_mean"], metrics["progress_target_mean"]]).all()
        if first is None:
            first = metrics
        last = metrics
    assert last["progress_loss"] < first["progress_loss"]
    assert abs(last["progress_pred_mean"] - last["progress_target_mean"]) < abs(first["progress_pred_mean"] - first["progress_target_mean"]) + 1e-6


class _RampHead(torch.nn.Module):
    """Deterministic stand-in: score equals candidate row order."""

    def forward(self, joined):
        return torch.arange(joined.shape[0], device=joined.device, dtype=joined.dtype)[:, None]


def _candidates():
    return tuple([CandidateOption(CandidateKind.TRY_SELECTED, -1, 0, 3, a) for a in range(4)]
                 + [CandidateOption(CandidateKind.WAIT, duration=1)])


def _armed_learner(mode):
    config = v5_config(expected_progress_head=True, lookahead_mode=mode, lookahead_progress_weight=1000.)
    torch.manual_seed(3)
    learner = DoubleDQN(config)
    learner.online.progress_head = _RampHead()
    learner.online.eval()
    return learner


def test_select_progress_mode_follows_the_learned_model_deterministically():
    learner = _armed_learner("progress")
    candidates = _candidates()
    rng = random.Random(0)
    for _ in range(10):  # ramp head: the last enumerated candidate always dominates at any temperature
        choice = select(learner, [open_state()], [()], [candidates], [0.], rng, greedy=True)[0]
        assert candidates.index(choice) == len(candidates) - 1


def test_select_off_mode_matches_zero_weight_combination():
    learner = _armed_learner("off")
    candidates = _candidates()
    first = select(learner, [open_state()], [()], [candidates], [0.], random.Random(7), greedy=True)[0]
    learner.config.lookahead_mode = "combined"
    learner.config.lookahead_progress_weight = 0.0
    second = select(learner, [open_state()], [()], [candidates], [0.], random.Random(7), greedy=True)[0]
    assert first == second  # mode off == head-inert: the term provably does not touch selection
