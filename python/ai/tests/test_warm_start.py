import json

import pytest
import torch

from origamo_ai.ai007 import AI007Config
from origamo_ai.ai007_train import (apply_config_overrides, initialize, load_config,
                                    warm_start)


def small_config(**overrides):
    values = dict(architecture="candidate_double_dqn_v4", hidden_dim=32,
                  attention_layers=1, attention_heads=4,
                  rejection_history_features=True, expected_progress_head=False)
    values.update(overrides)
    return AI007Config(**values).validate()


def snapshot(root):
    manifest = json.loads((root / "checkpoints/latest.json").read_text())
    return torch.load(root / "checkpoints/snapshots" / manifest["checkpoint"],
                      map_location="cpu", weights_only=False)


def test_warm_start_copies_weights_and_resets_counters(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    initialize(source, small_config())
    source_payload = snapshot(source)

    target_config = apply_config_overrides(
        AI007Config(**source_payload["config"]),
        ["training_difficulty=2", "evaluation_difficulty=2"],
    )
    report = warm_start(target, source, target_config)

    assert report["missing_keys"] == []
    assert report["unexpected_keys"] == []
    assert load_config(target).training_difficulty == 2
    copied = snapshot(target)
    assert copied["updates"] == 0
    assert copied["counters"]["options"] == 0
    for key, value in source_payload["online"].items():
        assert torch.equal(copied["online"][key], value)
    assert json.loads((target / "checkpoints/initial.json").read_text()) == \
        json.loads((target / "checkpoints/latest.json").read_text())


def test_warm_start_v4_to_v6_keeps_recurrence_zero(tmp_path):
    source, target = tmp_path / "source", tmp_path / "v6"
    initialize(source, small_config())
    config = apply_config_overrides(load_config(source),
                                    ["architecture=candidate_recurrent_v6"])
    report = warm_start(target, source, config)
    assert "rec_proj.weight" in report["missing_keys"]
    payload = snapshot(target)
    assert float(payload["online"]["rec_proj.weight"].abs().max()) == 0.0
    assert float(payload["online"]["rec_proj.bias"].abs().max()) == 0.0


def test_warm_start_refuses_nonempty_directory(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    initialize(source, small_config())
    target.mkdir()
    (target / "junk").write_text("x")
    with pytest.raises(FileExistsError):
        warm_start(target, source, load_config(source))


def test_apply_config_overrides_parses_typed_values():
    config = apply_config_overrides(
        AI007Config(),
        ["training_difficulty=2", "rejection_mask=true", "training_levels=[104,6]",
         'episode_ticks_by_level={"6": 8000}'],
    )
    assert config.training_difficulty == 2
    assert config.rejection_mask is True
    assert config.training_levels == [104, 6]
    assert config.episode_ticks_by_level == {6: 8000}


def test_warm_start_rejects_incompatible_features(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    initialize(source, small_config(rejection_history_features=False))
    config = apply_config_overrides(load_config(source),
                                    ["rejection_history_features=true"])
    with pytest.raises(ValueError, match="rejection_history_features"):
        warm_start(target, source, config)
