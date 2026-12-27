"""Tests for the expert-iteration v5 learner (AI007 Stage 3).

Synthetic decision archives only — no native simulator, no training claims.
Covers: round-trip rehydration, win-schema dataset + return-to-go recursion,
supervised convergence on self-style win decisions, v5 configuration rules,
and the supervise() path committing checkpoints.
"""
import json
import random
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from origamo_ai.ai007 import AI007Config, CandidateQNetwork, DoubleDQN
from origamo_ai.candidate_options import (CandidateKind, CandidateOption, OptionHistoryEvent,
                                          VisibleState, enumerate_candidates)
from origamo_ai.expert_iteration import WinDataset, decision_record, discover_win_archives


def state(tick=0):
    return VisibleState(104, 0, tick, 0, 0, False, 0, 0,
                        ((3, 100, 80, 2, 1, 4, 0),), ((9, 1, 0, 40, 344),), ())


def v5_config(**overrides):
    return AI007Config(architecture="expert_iteration_v5", hidden_dim=32, attention_layers=1,
                       training_levels=[104], evaluation_levels=[104], **overrides)


def write_synthetic_win(path, decisions, level=104, seed=4000000001, completion_ticks=900):
    archive = {"level": level, "difficulty": 0, "seed": seed, "completion_ticks": completion_ticks,
               "primitives": [], "win_schema": 2, "decisions": decisions}
    Path(path).write_text(json.dumps(archive), encoding="utf-8")


def synthetic_decisions(config=None, count=3):
    """A chain of decisions whose candidates exist in each state's enumeration."""
    config = config or AI007Config(architecture="expert_iteration_v5")
    decisions = []
    choices = [CandidateOption(CandidateKind.TRY, 9, 0, 3, 0),
               CandidateOption(CandidateKind.PICK_ONLY, 9),
               CandidateOption(CandidateKind.WAIT, duration=4)]
    for index in range(count):
        current = state(index * 2)
        choice = choices[index % len(choices)]
        decisions.append({
            "state": current.to_dict(),
            "history": [OptionHistoryEvent(1, 5, index, 0, 9, 0, 3, 100, 80, 2, 1, 4, 0, 0, 0, 3, 1, False, 0.0, 1, index * 2, ((3, 0, 1),)).to_dict()],
            "candidate": choice.to_dict(),
            "reward": 0.1 * (index + 1),
            "elapsed": 1,
            "placement_label": 1 if choice.kind == CandidateKind.TRY else -1,
            "outcome": "PLACEMENT_ACCEPTED" if choice.kind == CandidateKind.TRY else "WAITED",
        })
    return decisions


def test_visible_state_and_history_event_roundtrip_through_json():
    original = state(7)
    revived = VisibleState.from_dict(json.loads(json.dumps(original.to_dict())))
    assert revived == original and hash(revived) == hash(original)
    event = OptionHistoryEvent(1, 5, 3, 0, 9, 2, 3, 100, 80, 2, 1, 4, 65535, 1, 2, 3, 1, False, 0.125, 4, 33, ((3, 0, 1), (4, 2, 3)))
    revived_event = OptionHistoryEvent.from_dict(json.loads(json.dumps(event.to_dict())))
    assert revived_event == event


def test_decision_record_shape_matches_dataset_decoder():
    from types import SimpleNamespace
    from origamo_ai.candidate_options import OptionOutcome
    transition = SimpleNamespace(
        start_observation=state(2), candidate=CandidateOption(CandidateKind.TRY, 9, 1, 3, 2),
        elapsed_ticks_total=3, placement_accepted=True, placement_rejected=False,
        option_outcome=OptionOutcome.PLACEMENT_ACCEPTED)
    record = decision_record(transition, (), 0.42)
    assert record["reward"] == pytest.approx(0.42) and record["elapsed"] == 3 and record["placement_label"] == 1
    row = json.loads(json.dumps({"d": record}))["d"]  # full JSON fidelity
    from origamo_ai.expert_iteration import _decode
    decoded = _decode(row)
    assert decoded["state"] == state(2) and decoded["candidate"] == transition.candidate
    assert decoded["history"] == () and decoded["placement_label"] == 1


def test_win_dataset_returns_to_go_matches_smdp_recursion():
    config = AI007Config(architecture="expert_iteration_v5", gamma_per_tick=0.5)
    decisions = synthetic_decisions(config, count=3)
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        wins = Path(directory) / "wins"
        wins.mkdir()
        path = wins / "win-a.json"
        write_synthetic_win(path, decisions)
        dataset = WinDataset(discover_win_archives([directory]), config)
        assert len(dataset) == 3 and dataset.stats()["files"] == 1
        # G_2 = r_2 ; G_1 = r_1 + .5^1 * G_2 ; G_0 = r_0 + .5^1 * G_1  (elapsed=1 each)
        r = [decision["reward"] for decision in decisions]
        g2 = r[2]
        g1 = r[1] + 0.5 * g2
        g0 = r[0] + 0.5 * g1
        targets = [row["target"] for row in dataset.rows]
        assert targets == pytest.approx([g0, g1, g2])


def test_win_dataset_skips_legacy_schema_and_samples_valid_labels():
    import tempfile
    from origamo_ai.candidate_options import enumerate_candidates
    config = AI007Config(architecture="expert_iteration_v5")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "wins").mkdir()
        (root / "wins" / "legacy.json").write_text(json.dumps({"level": 104, "seed": 1, "primitives": []}))
        write_synthetic_win(root / "wins" / "modern.json", synthetic_decisions(config, 3))
        paths = discover_win_archives([directory])
        assert len(paths) == 2  # both files discovered...
        dataset = WinDataset(paths, config)  # ...legacy silently excluded from the pool
        assert len(dataset) == 3
        rng = random.Random(0)
        batch = dataset.sample_batch(rng, 6)
        for item in batch:
            candidates = enumerate_candidates(item["state"])
            assert 0 <= item["label"] < len(candidates)
            assert tuple(candidates)[item["label"]] is not None
        dataset_legacy_only = None
        try:
            WinDataset([str(root / "wins" / "legacy.json")], config)
            raise AssertionError("legacy-only pool must be rejected")
        except ValueError as error:
            assert "decision logs" in str(error)


def test_v5_config_rules_and_network_shape_parity_with_v4():
    config = v5_config().validate()
    assert config.twin_critics and not config.factorized_scoring and config.acceptance_proposal == 12
    from dataclasses import asdict
    assert asdict(AI007Config(**json.loads(json.dumps(asdict(config)))).validate()) == asdict(config)
    with pytest.raises(ValueError):
        v5_config(factorized_scoring=True).validate()
    with pytest.raises(ValueError):
        v5_config(supervised_policy_weight=-1).validate()
    with pytest.raises(ValueError):
        v5_config(replay_win_retention=0).validate()
    assert v5_config(rejection_history_features=True).validate().rejection_history_features
    v4 = CandidateQNetwork(AI007Config(architecture="candidate_double_dqn_v4", hidden_dim=32, attention_layers=1))
    v5 = CandidateQNetwork(v5_config())
    assert set(v4.state_dict()) == set(v5.state_dict())  # same tensor family, no silent drift


def test_train_win_batch_reduces_policy_loss_and_raises_chosen_logprob():
    config = v5_config(batch_size=4, n_step=1, learning_rate=1e-3, target_update_interval=1000,
                       gamma_per_tick=0.9)
    torch.manual_seed(4)
    learner = DoubleDQN(config)
    dataset_rows = synthetic_decisions(config, 6)
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / "model"
        (root / "wins").mkdir(parents=True)
        write_synthetic_win(root / "wins" / "w1.json", dataset_rows)
        dataset = WinDataset(discover_win_archives([root]), config)
        rng = random.Random(9)
        first = None
        last = None
        for step in range(60):
            metrics = learner.train_win_batch(dataset.sample_batch(rng, 4))
            assert np.isfinite([metrics["policy_loss"], metrics["value_loss"], metrics["gradient_norm"]]).all()
            if first is None:
                first = metrics
            last = metrics
        assert learner.updates == 60
        assert last["policy_loss"] < first["policy_loss"] * 0.75
        assert last["chosen_logprob_mean"] > first["chosen_logprob_mean"]


def test_supervise_command_consumes_archives_and_commits_checkpoint(tmp_path):
    from origamo_ai.ai007_train import initialize, load_config, supervise
    config = v5_config(batch_size=2, n_step=1, learning_rate=1e-3, checkpoint_interval_options=1000)
    model = tmp_path / "v5"
    initialize(model, config)
    assert load_config(model).architecture == "expert_iteration_v5"
    wins = tmp_path / "pool"
    (wins / "wins").mkdir(parents=True)
    write_synthetic_win(wins / "wins" / "w1.json", synthetic_decisions(config, 5))
    summary = supervise(model, [str(wins)], "cpu", updates=8, batch=3, seed=1)
    assert summary["dataset"]["decisions"] == 5 and summary["learner_updates"] == 8
    assert all(np.isfinite([summary["last"]["policy_loss"], summary["last"]["value_loss"]]))
    manifest = json.loads((model / "checkpoints" / "latest.json").read_text())
    assert manifest["replay_generation"] == 0  # counters untouched: no simulator options consumed
    from origamo_ai.ai007_train import restore
    restored_config, restored_learner, restored_replay, counters = restore(model, "cpu")
    assert restored_learner.updates == 8 and restored_config.architecture == "expert_iteration_v5"


def test_supervise_refuses_non_v5_models(tmp_path):
    from origamo_ai.ai007_train import initialize, supervise
    model = tmp_path / "v4"
    initialize(model, AI007Config(architecture="candidate_double_dqn_v4", hidden_dim=32, attention_layers=1))
    with pytest.raises(ValueError, match="expert_iteration_v5"):
        supervise(model, [str(tmp_path)], "cpu", updates=1, batch=1, seed=1)
