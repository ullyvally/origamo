import torch

from origamo_ai.ai007 import (AI007Config, CandidateQNetwork, DoubleDQN,
                              GROUP_FEATURE_DIM, group_features)
from origamo_ai.candidate_options import CandidateKind, CandidateOption, VisibleState


def config(**overrides):
    values = dict(architecture="candidate_double_dqn_v4", hidden_dim=32,
                  attention_layers=1, attention_heads=4,
                  group_bias_features=True, freeze_base=True)
    values.update(overrides)
    return AI007Config(**values).validate()


def test_group_features_are_visible_group_structure():
    state = VisibleState(104, 0, 100, 0, 0, False, -1, 0,
                         ((10, 320, 200, 0, 0, 5, 1),
                          (11, 352, 200, 0, 1, 5, 1),
                          (12, 384, 200, 3, 0, 6, 2)), (), ())
    features = group_features(state, CandidateOption(CandidateKind.TRY, 1, 0, 10, 0))
    assert len(features) == GROUP_FEATURE_DIM
    assert features[1] == 0.2          # group size 2 / 10
    assert features[2] == 0.1          # one completed / 10
    assert features[3] == 0.1          # one remaining / 10
    assert features[4] == 0.5          # group completion fraction


def test_group_bias_is_zero_init_and_only_head_trains():
    learner = DoubleDQN(config())
    assert float(learner.online.group_bias[2].weight.abs().max()) == 0.0
    assert float(learner.online.group_bias[2].bias.abs().max()) == 0.0
    trainable = [name for name, parameter in learner.online.named_parameters()
                 if parameter.requires_grad]
    assert trainable and all(name.startswith("group_bias") for name in trainable)
    assert sum(p.numel() for p in learner.online.group_bias.parameters()) == 673


def test_group_bias_head_preserves_base_at_init():
    torch.manual_seed(7)
    base = CandidateQNetwork(config(group_bias_features=False, freeze_base=False))
    torch.manual_seed(7)
    biased = CandidateQNetwork(config())
    # The base network is constructed first with the same seed, so shared tensors
    # are identical; the biased copy loads them and keeps the zero head.
    biased.load_state_dict(base.state_dict(), strict=False)
    assert torch.equal(biased.group_bias[2].weight,
                       torch.zeros_like(biased.group_bias[2].weight))
    state = VisibleState(104, 0, 100, 0, 0, False, -1, 0,
                         ((10, 320, 200, 0, 0, 5, 1),), (), ())
    candidate = CandidateOption(CandidateKind.TRY, 1, 0, 10, 0)
    encoded = biased.encode_states([state], [()])
    q, _, _ = biased.score_selection(encoded, [state], [(candidate,)])
    # A zero head adds exactly zero; compare against the same forward with the head off.
    biased.group_bias = None
    q_base, _, _ = biased.score_selection(encoded, [state], [(candidate,)])
    assert torch.equal(q, q_base)
