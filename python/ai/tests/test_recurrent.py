"""Tests for the Stage-7 recurrent lane memory (candidate_recurrent_v6)."""
import json
import random
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from origamo_ai.ai007 import (AI007Config, CandidateQNetwork, DoubleDQN, ReplayBuffer,
                              ReplayEntry, REC_EVENT_DIM, rec_event_vector)
from origamo_ai.ai007_train import select
from origamo_ai.candidate_options import CandidateKind, CandidateOption, VisibleState


def v6_config(**overrides):
    return AI007Config(architecture="candidate_recurrent_v6", hidden_dim=32, attention_layers=1,
                       training_levels=[104], evaluation_levels=[104], **overrides)


def state(tick=0):
    return VisibleState(104, 0, tick, 0, 0, True, 1, 0, ((3, 100, 80, 2, 1, 4, 0),), ((9, 1, 0, 40, 344),), ())


def entry(sequence, env=0, episode=7, terminal=False, reward=0.05):
    row = ReplayEntry(env, episode, sequence, state(sequence), (),
                      CandidateOption(CandidateKind.TRY_SELECTED, 9, 0, 3, 0),
                      reward, 1, state(sequence + 1), (), terminal, False, 1, 1, 104, 5)
    return row


def test_v6_recurrent_modules_gated_and_validated():
    plain = CandidateQNetwork(AI007Config(architecture="candidate_double_dqn_v4", hidden_dim=32, attention_layers=1))
    assert plain.v6 is False and not hasattr(plain, "rec_gru")
    v6 = CandidateQNetwork(v6_config())
    assert v6.v6 and v6.rec_hidden == 32
    keys = set(v6.state_dict())
    assert any(k.startswith("rec_gru.") for k in keys) and any(k.startswith("rec_proj.") for k in keys)
    # zero-init modulation: an untrained v6 adds exactly nothing to the global context
    with torch.no_grad():
        assert float(v6.rec_proj.weight.abs().sum()) == 0.0
    with pytest.raises(ValueError):
        v6_config(rec_burn_in=8, rec_seq_len=8).validate()
    with pytest.raises(ValueError):
        v6_config(rec_seq_len=1).validate()
    with pytest.raises(ValueError):
        v6_config(recurrent_hidden=-1).validate()


def test_rec_event_vector_shape_and_determinism():
    vec = rec_event_vector(4, 2, 1, 0, 1, 0.1, 12)
    assert len(vec) == REC_EVENT_DIM and all(np.isfinite(vec))
    assert rec_event_vector(4, 2, 1, 0, 1, 0.1, 12) == vec


def test_sample_sequences_follows_episode_chains_and_boundaries():
    config = v6_config(n_step=1)
    replay = ReplayBuffer(64, config.replay_win_retention)
    for sequence in range(10):
        replay.add(entry(sequence, env=0, episode=1))
    for sequence in range(6):
        replay.add(entry(sequence, env=1, episode=2, terminal=sequence == 5))
    rng = random.Random(0)
    chains = replay.sample_sequences(3, 8, 4, rng)
    assert len(chains) == 3
    for chain in chains:
        env_id, episode_id = chain[0].environment_id, chain[0].episode_id
        assert not chain[0].terminated  # terminal entries never start a chain
        for offset, row in enumerate(chain):
            assert (row.environment_id, row.episode_id) == (env_id, episode_id)
            assert row.sequence == chain[0].sequence + offset  # contiguous, no cross-episode jumps
        if len(chain) > 1:
            assert not chain[-2].terminated  # chains stop AT terminals, never through them
        if chain[-1].terminated:
            assert chain[-1].episode_id in (1, 2)  # only env 1 episode 2 can terminate


def test_train_seq_batch_updates_and_carries_grads_through_memory():
    torch.manual_seed(5)
    learner = DoubleDQN(v6_config(n_step=1, batch_size=8, warmup_options=8, target_update_interval=1000,
                                  rec_seq_len=6, rec_burn_in=2, rec_sequences=2))
    replay = ReplayBuffer(64, learner.config.replay_win_retention)
    for sequence in range(12):
        replay.add(entry(sequence))
    sequences = replay.sample_sequences(2, 6, 4, random.Random(3))
    proj_before = learner.online.rec_proj.weight.clone()
    metrics = learner.train_seq_batch(sequences)
    assert np.isfinite([metrics["td_loss"], metrics["q_mean"], metrics["gradient_norm"]]).all()
    assert metrics["rec_steps"] > 0 and learner.updates == 1
    # zero-init modulation head moves first (its gradient path is direct)...
    assert not torch.equal(proj_before, learner.online.rec_proj.weight)
    # ...and only once it is nonzero does gradient reach the GRU itself (second update)
    gru_before = learner.online.rec_gru.weight_ih.clone()
    learner.train_seq_batch(replay.sample_sequences(2, 6, 4, random.Random(4)))
    assert learner.updates == 2 and not torch.equal(gru_before, learner.online.rec_gru.weight_ih)


def test_select_uses_lane_memory_rows():
    torch.manual_seed(9)
    learner = DoubleDQN(v6_config(n_step=1))
    learner.online.eval()
    candidates = tuple(CandidateOption(CandidateKind.TRY_SELECTED, 9, 0, 3, a) for a in range(4))
    zeros = learner.ensure_lanes(1)
    with torch.no_grad():
        learner.online.rec_proj.weight.fill_(0.3)  # make the memory actually shift the global context
    boosted = learner.online.rec_zero(1).fill_(5.0)
    plain = select(learner, [state()], [()], [candidates], [0.], random.Random(0), greedy=True, rec=zeros)[0]
    shifted = select(learner, [state()], [()], [candidates], [0.], random.Random(0), greedy=True, rec=boosted)[0]
    assert plain is not None and shifted is not None
    with torch.no_grad():  # different memory must be observable in the scores (argmax may or may not flip)
        q_plain, _, _ = learner.online.score_encoded(learner.online.encode_states([state()], [()], rec=zeros), [state()], [candidates])
        q_mem, _, _ = learner.online.score_encoded(learner.online.encode_states([state()], [()], rec=boosted), [state()], [candidates])
    assert not torch.allclose(q_plain, q_mem)


@pytest.mark.skipif(not (Path(__file__).resolve().parents[3] / "cpp" / "simulator" /
                         ("origamo_sim_native.dll" if __import__("sys").platform == "win32" else "liborigamo_sim_native.so")).exists(),
                    reason="native simulator unavailable")
def test_run_integration_recurrent_lanes_and_telemetry(tmp_path, data_dir):
    from origamo_ai.ai007_train import initialize, run
    config = v6_config(batch_size=16, n_step=1, warmup_options=16, updates_per_iteration=1,
                       rec_seq_len=6, rec_burn_in=2, rec_sequences=2,
                       checkpoint_interval_options=20, telemetry_interval_options=20,
                       max_episode_ticks=40)
    root = tmp_path / "v6"
    initialize(root, config)
    summary = run(root, str(data_dir), "cpu", 2, 1, 60, seed=1)
    assert summary["options"] >= 60
    assert summary["updates"] >= 1
    rows = [json.loads(line) for line in (root / "info" / "training_metrics.jsonl").read_text().splitlines() if line.strip()]
    assert rows and any("rec_steps" in row for row in rows)  # recurrent updates really ran
