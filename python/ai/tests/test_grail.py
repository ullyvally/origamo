"""Stage R1 tests for GRAIL v1: encoder, belief, actor, reward, checkpoints, bridge."""
from __future__ import annotations

import json
import types
from pathlib import Path
import numpy as np
import pytest
import torch

from origamo_ai.candidate_options import CandidateKind, CandidateOption, VisibleState
from origamo_ai.grail import (
    BELT_DIM,
    CAND_DIM,
    EVENT_DIM,
    GLOBAL_DIM,
    GRID_CHANNELS,
    GrailActorCritic,
    GrailConfig,
    candidate_features,
    candidate_log_probs,
    grail_option_reward,
    grail_potential,
    state_features,
)
from origamo_ai.grid_mechanics import GridBoardView

MECHANICS = Path("python/ai/models/_grail_r0/mechanics.pt")


def _state(targets=None, conveyor=None, selected=False, selected_type=0, selected_orientation=0):
    targets = targets or (
        (20, 142, 106, 0, 0, 0, 1),
        (21, 174, 106, 0, 0, 0, 1),
        (22, 142, 138, 3, 0, 0, 1),
        (23, 174, 138, 4, 0, 0, 1),
    )
    conveyor = conveyor or ((0, 5, 0, 14, 344), (1, 3, 0, 84, 344), (2, 0, 0, 154, 344))
    return VisibleState(104, 1, 0, 0, 0, selected, selected_type, selected_orientation,
                        tuple(targets), tuple(conveyor), ())


def _candidate_batch(state, model):
    from origamo_ai.grid_mechanics import GridBoardView
    view = GridBoardView(state)
    candidates = [
        CandidateOption(CandidateKind.TRY, 0, 1, 20, 0),
        CandidateOption(CandidateKind.TRY, 1, 3, 22, 3),
        CandidateOption(CandidateKind.PICK_ONLY, 0),
        CandidateOption(CandidateKind.PICK_DUMP, 0),
        CandidateOption(CandidateKind.WAIT, duration=4),
    ]
    placement = [i for i, c in enumerate(candidates) if c.kind in (0, 4)]
    with torch.no_grad():
        after = model.afterstate(view, [candidates[i] for i in placement])
    features, families, target_rc, _ = candidate_features(
        state, candidates, view, after, placement)
    sf = state_features(state, 8000)
    record = {
        "grid": sf["grid"], "belt": sf["belt"], "global": sf["global"],
        "events": np.zeros((4, EVENT_DIM), dtype=np.float32),
        "cand": features, "family": families, "target_rc": target_rc,
    }
    return record, candidates


@pytest.mark.skipif(not MECHANICS.exists(), reason="R0 mechanics checkpoint is not present")
def test_actor_family_normalization_and_invariance():
    from origamo_ai.grail import MechanicsAdapter
    from origamo_ai.grail_train import forward_batch
    state = _state()
    mech = MechanicsAdapter(MECHANICS, device="cpu")
    record, candidates = _candidate_batch(state, mech)
    model = GrailActorCritic(hidden=64, grid_embed=32, belief_hidden=32).eval()
    with torch.no_grad():
        out = forward_batch(model, [record], "cpu", 4)
        logp = candidate_log_probs(out["family_logits"], out["within_logits"],
                                   out["cand_mask_t"], out["family_t"])
        assert torch.allclose(logp.exp().sum(-1), torch.ones(1), atol=1e-5)
        # Duplicating a candidate cannot change family probabilities (max pool).
        duplicated = dict(record)
        duplicated["cand"] = np.concatenate((record["cand"], record["cand"][:1]), axis=0)
        duplicated["family"] = np.concatenate((record["family"], record["family"][:1]))
        duplicated["target_rc"] = np.concatenate((record["target_rc"], record["target_rc"][:1]))
        out2 = forward_batch(model, [duplicated], "cpu", 4)
        assert torch.allclose(out["family_logits"], out2["family_logits"], atol=1e-5)


def test_recurrent_belief_continuity():
    from origamo_ai.grail import BeltBeliefEncoder
    encoder = BeltBeliefEncoder(hidden=32, belief_hidden=16).eval()
    belt = torch.zeros(1, 2, 17)
    belt[:, 0, 5] = 1.0
    mask = torch.ones(1, 2, dtype=torch.bool)
    glob = torch.zeros(1, 12)
    events = torch.zeros(1, 4, EVENT_DIM)
    events[0, 1, 6] = 1.0  # accepted outcome
    h0 = torch.zeros(1, 16)
    with torch.no_grad():
        first, h1 = encoder(belt, mask, glob, events, h0)
        second, h2 = encoder(belt, mask, glob, events, h0)
        changed, h3 = encoder(belt, mask, glob, events + 1.0, h0)
    assert torch.allclose(first, second) and torch.allclose(h1, h2)
    assert not torch.allclose(first, changed)
    assert not torch.allclose(h1, h3)


def test_reward_telescopes_with_potential():
    config = GrailConfig(time_cost_per_tick=0.0, wait_penalty=0.0, reject_penalty=0.0)
    states = [
        _state(targets=((20, 142, 106, 0, 0, 0, 1),)),
        _state(targets=((20, 142, 106, 0, 3, 0, 1),)),
        _state(targets=((20, 142, 106, 0, 1, 0, 1),)),
    ]
    durations = [4, 2]
    total = 0.0
    elapsed = 0
    for start, end, duration in zip(states, states[1:], durations):
        transition = types.SimpleNamespace(
            start_observation=start, end_observation=end,
            elapsed_ticks_total=duration,
            candidate=types.SimpleNamespace(kind=CandidateKind.TRY),
            placement_rejected=False, terminated=False,
            native_terminal_reason=0, primitive_actions=[],
        )
        total += (config.gamma_per_tick ** elapsed) * grail_option_reward(transition, config)
        elapsed += duration
    gamma = config.gamma_per_tick
    expected = (gamma ** elapsed) * grail_potential(states[-1]) - grail_potential(states[0])
    assert total == pytest.approx(expected, abs=1e-6)


def test_checkpoint_path_resolves_outside_repo_root(tmp_path, monkeypatch):
    from origamo_ai.grail import resolve_checkpoint_path

    monkeypatch.chdir(tmp_path)
    assert resolve_checkpoint_path(MECHANICS).is_file()


def test_checkpoint_roundtrip(tmp_path):
    from origamo_ai.grail_train import initialize, restore
    config = GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16,
                         training_levels=[104], evaluation_levels=[104])
    initialize(tmp_path, config)
    loaded, model, counters = restore(tmp_path, "cpu")
    assert loaded.hidden_dim == 32 and loaded.architecture == "grail_v1"
    assert counters["options"] == 0
    assert model.belief.belief_hidden == 16
    manifest = json.loads((tmp_path / "checkpoints/latest.json").read_text())
    assert (tmp_path / "checkpoints/snapshots" / manifest["checkpoint"]).exists()


@pytest.mark.skipif(not MECHANICS.exists(), reason="R0 mechanics checkpoint is not present")
def test_bridge_loads_grail_checkpoint(tmp_path):
    from origamo_ai.bridge import PolicySession
    from origamo_ai.grail_train import initialize
    config = GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16,
                         training_levels=[104], evaluation_levels=[104],
                         mechanics_checkpoint=str(MECHANICS))
    initialize(tmp_path, config)
    session = PolicySession(tmp_path, device="cpu", greedy=True)
    params = dict(session.parameters())
    assert params["architecture"] == "grail_v1"
    choice, q = session.decide(_state())
    assert choice is not None and isinstance(q, float)


def _training_record(lane=0, episode=0, index=0):
    rng = np.random.default_rng(0)
    return {
        "lane": lane, "episode": episode,
        "grid": rng.random((GRID_CHANNELS, 9, 14), dtype=np.float32),
        "belt": rng.random((2, BELT_DIM), dtype=np.float32),
        "global": rng.random((GLOBAL_DIM,), dtype=np.float32),
        "events": np.zeros((4, EVENT_DIM), dtype=np.float32),
        "cand": rng.random((3, CAND_DIM), dtype=np.float32),
        "family": np.array([0, 1, 3], dtype=np.int64),
        "target_rc": np.zeros((3, 2), dtype=np.int64),
        "index": index, "logp": -1.0, "value": 0.0,
        "reward": 0.1, "dt": 1, "done": False,
    }


def test_train_update_writes_normalized_advantages_and_trains_q_head():
    from origamo_ai.grail import GrailActorCritic
    from origamo_ai.grail_train import train_update

    torch.manual_seed(0)
    model = GrailActorCritic(hidden=32, grid_embed=16, belief_hidden=16)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
    records = [_training_record(index=i % 3) for i in range(4)]
    rollout = types.SimpleNamespace(decisions=records)
    config = GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16,
                         belief_burn_in=4, updates_per_iteration=1,
                         batch_decisions=4, training_levels=[104],
                         evaluation_levels=[104])
    metrics = train_update(model, optimizer, rollout, config, "cpu", [])
    advantages = np.array([r["advantage"] for r in records], dtype=np.float32)
    assert advantages.mean() == pytest.approx(0.0, abs=1e-5)
    assert advantages.std() == pytest.approx(1.0, abs=1e-4)
    grad = model.advantage[-1].weight.grad
    assert grad is not None and float(grad.abs().sum()) > 0.0
    assert "q" in metrics
    assert "aux" in metrics


def test_truncated_episode_bootstraps_instead_of_terminal():
    from origamo_ai.grail import GrailActorCritic
    from origamo_ai.grail_train import train_update

    torch.manual_seed(0)
    model = GrailActorCritic(hidden=32, grid_embed=16, belief_hidden=16)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
    records = [_training_record(), _training_record(index=1)]
    records[-1]["done"] = True
    records[-1]["truncated"] = True
    records[-1]["bootstrap_value"] = 5.0
    rollout = types.SimpleNamespace(decisions=records)
    config = GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16,
                         belief_burn_in=4, updates_per_iteration=1,
                         batch_decisions=2, training_levels=[104],
                         evaluation_levels=[104], truncate_as_terminal=False)
    train_update(model, optimizer, rollout, config, "cpu", [])
    # With truncation bootstrapping the final return must include gamma*V(next);
    # treating it as terminal would give 0.
    assert records[-1]["return"] > 1.0


def test_grail_option_reward_penalizes_dump_blocked_and_aborted():
    from origamo_ai.candidate_options import OptionOutcome

    config = GrailConfig(time_cost_per_tick=0.0, wait_penalty=-0.005, reject_penalty=-0.05)
    st = _state(targets=((20, 142, 106, 0, 0, 0, 1),))
    dump_blocked = types.SimpleNamespace(
        start_observation=st, end_observation=st, elapsed_ticks_total=1,
        candidate=types.SimpleNamespace(kind=CandidateKind.DUMP),
        option_outcome=int(OptionOutcome.DUMP_BLOCKED),
        aborted=False, placement_rejected=False, terminated=False,
        native_terminal_reason=0, primitive_actions=[],
    )
    aborted_tr = types.SimpleNamespace(
        start_observation=st, end_observation=st, elapsed_ticks_total=1,
        candidate=types.SimpleNamespace(kind=CandidateKind.TRY),
        option_outcome=int(OptionOutcome.ABORTED),
        aborted=True, placement_rejected=False, terminated=False,
        native_terminal_reason=0, primitive_actions=[],
    )
    assert grail_option_reward(dump_blocked, config) == pytest.approx(-0.05, abs=1e-4)
    assert grail_option_reward(aborted_tr, config) == pytest.approx(-0.05, abs=1e-4)


# ---------------------------------------------------------------------------
# Stage R2: hierarchical group goals
# ---------------------------------------------------------------------------
_TWO_GROUPS = (
    (20, 142, 106, 0, 0, 0, 1),
    (21, 174, 106, 0, 0, 0, 1),
    (22, 142, 138, 3, 0, 1, 1),
    (23, 174, 138, 4, 0, 1, 1),
)


@pytest.mark.skipif(not MECHANICS.exists(), reason="R0 mechanics checkpoint is not present")
def test_hierarchical_goal_logits_mask_and_conditioning():
    from origamo_ai.grail import MechanicsAdapter
    from origamo_ai.grail_train import forward_batch

    state = _state(targets=_TWO_GROUPS)
    mech = MechanicsAdapter(MECHANICS, device="cpu")
    record, _candidates = _candidate_batch(state, mech)
    model = GrailActorCritic(hidden=64, grid_embed=32, belief_hidden=32,
                             hierarchical=True).eval()
    outputs = []
    with torch.no_grad():
        for goal in (0, 1, -1):
            conditioned = dict(record)
            conditioned["goal_group"] = goal
            outputs.append(forward_batch(model, [conditioned], "cpu", 4))
    logits = outputs[0]["goal_logits"][0]
    assert logits.shape == (7,)
    # Only the two incomplete groups and BELT_RELIEF are selectable.
    assert torch.isfinite(logits[0]) and torch.isfinite(logits[1])
    assert torch.isfinite(logits[6])
    assert (logits[2:6] < -1e8).all()
    # The candidates' 2x2 windows happen to cover both groups in this layout,
    # so goal 0 and goal 1 condition the same candidates.  The important check
    # is that active-goal conditioning differs from BELT_RELIEF (-1), where
    # goal touches are disabled.
    assert not torch.allclose(outputs[0]["within_logits"], outputs[2]["within_logits"])
    assert not torch.allclose(outputs[1]["within_logits"], outputs[2]["within_logits"])
    for out in outputs:
        logp = candidate_log_probs(out["family_logits"], out["within_logits"],
                                   out["cand_mask_t"], out["family_t"])
        assert torch.allclose(logp.exp().sum(-1), torch.ones(1), atol=1e-5)


@pytest.mark.skipif(not MECHANICS.exists(), reason="R0 mechanics checkpoint is not present")
def test_goal_touch_sees_secondary_group_cell_in_window():
    """A domino placement whose 2x2 window covers the goal group via a
    secondary cell must receive the goal-touch prior, even when the primary
    target_id belongs to a different group.
    """
    from origamo_ai.grail import MechanicsAdapter
    from origamo_ai.grail_train import forward_batch

    # Two horizontally-adjacent square cells: (4,3) group 0, (5,3) group 1.
    targets = (
        (20, 142, 106, 0, 0, 0, 1),
        (21, 174, 106, 0, 0, 1, 1),
    )
    state = _state(targets=targets)
    mech = MechanicsAdapter(MECHANICS, device="cpu")
    view = GridBoardView(state)
    domino = CandidateOption(CandidateKind.TRY, 0, 0, 20, 0)
    with torch.no_grad():
        after = mech.afterstate(view, [domino])
    feats, families, target_rc, _ = candidate_features(
        state, [domino], view, after, [0])
    sf = state_features(state, 8000)
    record = {
        "grid": sf["grid"], "belt": sf["belt"], "global": sf["global"],
        "events": np.zeros((4, EVENT_DIM), dtype=np.float32),
        "cand": feats, "family": families, "target_rc": target_rc,
    }
    model = GrailActorCritic(hidden=64, grid_embed=32, belief_hidden=32,
                             hierarchical=True).eval()
    with torch.no_grad():
        out_primary = forward_batch(
            model, [{**record, "goal_group": 0}], "cpu", 4)
        out_secondary = forward_batch(
            model, [{**record, "goal_group": 1}], "cpu", 4)
        out_absent = forward_batch(
            model, [{**record, "goal_group": 2}], "cpu", 4)
    # Group 0 (primary target) and group 1 (secondary cell in window) both
    # touch the placement, so they receive the goal-touch prior and differ
    # from group 2 which is absent from the window.
    assert not torch.allclose(
        out_primary["within_logits"], out_absent["within_logits"], atol=1e-6)
    assert not torch.allclose(
        out_secondary["within_logits"], out_absent["within_logits"], atol=1e-6)


def test_goal_intrinsic_reward_and_persistence():
    from origamo_ai.grail import goal_intrinsic_reward, group_progress
    from origamo_ai.grail_train import goal_reselect_needed, note_goal_stale

    start = _state(targets=_TWO_GROUPS)
    advanced = _state(targets=(
        _TWO_GROUPS[0], _TWO_GROUPS[1],
        (22, 142, 138, 3, 4, 1, 1), _TWO_GROUPS[3]))
    complete = _state(targets=(
        _TWO_GROUPS[0], _TWO_GROUPS[1],
        (22, 142, 138, 3, 4, 1, 1), (23, 174, 138, 4, 5, 1, 1)))
    config = GrailConfig()
    assert group_progress(start, 1) == (0, 2)
    assert goal_intrinsic_reward(start, advanced, 1, config) == pytest.approx(0.25)
    assert goal_intrinsic_reward(start, complete, 1, config) == pytest.approx(1.25)
    assert goal_intrinsic_reward(start, advanced, 0, config) == pytest.approx(0.0)
    assert goal_intrinsic_reward(start, complete, -1, config) == pytest.approx(0.0)
    assert not goal_reselect_needed(start, 1, 11, 12)
    assert goal_reselect_needed(start, 1, 12, 12)
    assert goal_reselect_needed(complete, 1, 0, 12)
    assert note_goal_stale(0, start, advanced, 1) == 0
    assert note_goal_stale(3, start, start, 1) == 4
    # BELT_RELIEF should persist while the belt is under pressure, not age out.
    assert note_goal_stale(0, start, start, -1) == 0


def test_belt_velocity_uses_previous_option_start():
    """Regression: storing the end state as ``prev_positions`` made dx == 0."""
    from origamo_ai.grail_train import belt_velocity

    conveyor = ((7, 5, 0, 116.0, 344), (8, 3, 0, 600.0, 344))
    velocity = belt_velocity({7: 100.0}, conveyor)
    assert velocity[7] == pytest.approx(16.0)
    assert velocity[8] == 0.0  # a newly observed piece has no previous row

    # The buggy version diffed the end state against itself, always zero.
    assert belt_velocity({7: 116.0}, ((7, 5, 0, 116.0, 344),))[7] == 0.0

    state = _state(targets=_TWO_GROUPS, conveyor=conveyor)
    sf = state_features(state, 8000, velocity=velocity)
    rows = sorted(state.conveyor, key=lambda r: int(r[3]))
    moved = next(i for i, r in enumerate(rows) if int(r[0]) == 7)
    still = next(i for i, r in enumerate(rows) if int(r[0]) == 8)
    # dx 16 -> +1.0 on the velocity channel and is_stationary == 0.
    assert sf["belt"][moved, 15] == pytest.approx(1.0)
    assert sf["belt"][moved, 16] == 0.0
    # A stationary piece keeps is_stationary == 1.
    assert sf["belt"][still, 16] == 1.0


def test_stored_event_window_excludes_the_decisions_own_outcome():
    """A1: a decision's stored window must be the pre-execution window the
    sampler used.  Recording after e_t is appended leaks the action's own
    accept/reject into the policy input and skews PPO's old-vs-new logp."""
    from origamo_ai.grail_train import _lane_state, _pad_events, _record

    burn = 3
    rollout = types.SimpleNamespace(
        lanes={0: _lane_state(0, burn)},
        config=types.SimpleNamespace(belief_burn_in=burn))
    prepared = {"state": {"grid": 0, "belt": 0, "global": 0},
                "cand": 0, "family": 0, "target_rc": 0}
    earlier = np.zeros(EVENT_DIM, dtype=np.float32)
    earlier[0] = 1.0  # a prior, non-accepted option
    rollout.lanes[0]["events"].append(earlier)
    sampled_window = _pad_events(rollout.lanes[0]["events"], burn)

    own = np.zeros(EVENT_DIM, dtype=np.float32)
    own[22] = 1.0  # the option being scored was an accepted placement
    rollout.lanes[0]["events"].append(own)  # run() appends e_t before _record

    record = _record(rollout, 0, 0, prepared, 0, -1.0, 0.0, 0.0, 0, sampled_window)
    assert np.array_equal(record["events"], sampled_window)
    assert not np.any(record["events"][:, 22])


def test_goal_credit_is_not_biased_by_segment_length():
    """A3: goal credit must sum raw low-level advantages.  Summing the
    rollout-z-scored values adds a length-dependent offset -n*mu/sigma, so a
    segment's credit depended on how many decisions it spanned."""
    from origamo_ai.grail_train import train_update

    torch.manual_seed(0)
    model = GrailActorCritic(hidden=32, grid_embed=16, belief_hidden=16, hierarchical=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3)
    config = GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16,
                         belief_burn_in=4, updates_per_iteration=1, batch_decisions=8,
                         training_levels=[104], evaluation_levels=[104],
                         hierarchical=True, goal_coef=0.25, gamma_per_tick=1.0)

    records = []
    for i in range(8):
        record = _training_record(index=0)
        record["episode"] = 0
        record["reward"] = 0.5 if i < 2 else -0.1 * (i % 2)
        record["done"] = i == 7
        record["truncated"] = False
        record["intrinsic"] = 0.0
        record["goal_group"] = 0 if i < 5 else 1
        record["goal_selected"] = i in (0, 5)
        record["goal_index"] = 0 if i < 5 else 1
        records.append(record)
    rollout = types.SimpleNamespace(decisions=records)
    train_update(model, optimizer, rollout, config, "cpu", [])

    short_segment, long_segment = records[0], records[5]
    raw_short = sum(r["raw_advantage_low"] for r in records[0:5])
    raw_long = sum(r["raw_advantage_low"] for r in records[5:8])
    assert short_segment["goal_adv"] == pytest.approx(raw_short, rel=1e-5)
    assert long_segment["goal_adv"] == pytest.approx(raw_long, rel=1e-5)


def test_win_buffer_filters_to_the_winning_episode():
    from origamo_ai.grail_train import win_buffer_decisions

    decisions = [
        {"lane": 0, "episode": 4, "step": 0},   # prior losing episode
        {"lane": 0, "episode": 4, "step": 1},
        {"lane": 0, "episode": 5, "step": 0},   # winning episode
        {"lane": 0, "episode": 5, "step": 1},
        {"lane": 1, "episode": 5, "step": 0},   # other lane
    ]
    kept = win_buffer_decisions(decisions, 0, 5)
    assert [(r["episode"], r["step"]) for r in kept] == [(5, 0), (5, 1)]


def test_effective_config_is_persisted_for_resume(tmp_path):
    from origamo_ai.grail_train import (initialize, persist_effective_config,
                                        restore)

    config = GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16,
                         learning_rate=3e-4, hierarchical=True)
    initialize(tmp_path, config)
    effective = config.validate()
    effective.learning_rate = 5e-5
    persist_effective_config(tmp_path, effective)
    loaded, _model, _counters = restore(tmp_path, "cpu")
    assert loaded.learning_rate == pytest.approx(5e-5)
    assert loaded.hierarchical


def test_episode_ticks_by_level_survives_config_round_trip(tmp_path):
    """JSON stringifies dict keys; every lookup uses an int level."""
    from origamo_ai.grail_train import initialize, load_config

    config = GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16,
                         episode_ticks_by_level={104: 8000, 111: 45000})
    initialize(tmp_path, config)
    loaded = load_config(tmp_path)
    assert loaded.episode_ticks_by_level == {104: 8000, 111: 45000}
    assert loaded.episode_ticks_by_level.get(111) == 45000

    # Also coerce hand-written string keys through validate().
    normalized = GrailConfig(
        episode_ticks_by_level={"111": "45000"}).validate()
    assert normalized.episode_ticks_by_level == {111: 45000}


def test_goal_touch_flags_ignores_offboard_edge_cells():
    """Regression: clamping the window origin pulled off-board cells inside."""
    from origamo_ai.grail import GRID_COLS, GRID_ROWS, goal_touch_flags

    grid = torch.zeros(1, 19, GRID_ROWS, GRID_COLS)
    grid[0, 0, 0, 0] = 1.0
    grid[0, 0, 1, 1] = 1.0
    grid[0, 15, 0, 0] = 1.0 / 6.0  # real target cell is group 1
    grid[0, 15, 1, 1] = 0.0        # spurious clamped cell is group 0
    target = torch.tensor([[[0, 0]]], dtype=torch.long)
    anchor = torch.tensor([[3]], dtype=torch.long)
    goal = torch.tensor([0])

    # Anchor 3 at (0,0) has a true window of (-1,-1)..(0,0); only (0,0) is on
    # the board and it belongs to group 1, so there is no touch.
    assert not bool(goal_touch_flags(grid, target, anchor, goal)[0, 0])

    # Control: make the real on-board cell group 0; now it must touch.
    control = grid.clone()
    control[0, 15, 0, 0] = 0.0
    assert bool(goal_touch_flags(control, target, anchor, goal)[0, 0])


def test_empty_belt_is_a_zero_null_token():
    from origamo_ai.grail import (BELT_DIM, EVENT_DIM, GLOBAL_DIM,
                                  BeltBeliefEncoder)

    state = VisibleState(104, 0, 0, 0, 0, False, 0, 0,
                         ((20, 142, 106, 0, 0, 0, 1),), (), ())
    sf = state_features(state, 8000)
    assert sf["belt"].shape == (1, BELT_DIM)
    assert not sf["belt"].any()  # all-zero null row, not a synthetic piece
    belt = torch.from_numpy(sf["belt"]).unsqueeze(0)
    glob = torch.zeros(1, GLOBAL_DIM)
    events = torch.zeros(1, 4, EVENT_DIM)
    model = BeltBeliefEncoder(hidden=16, belief_hidden=8).eval()
    h0 = model.zero_belief(1)
    with torch.no_grad():
        valid, _ = model(belt, torch.ones(1, 1, dtype=torch.bool),
                         glob, events, h0)
        empty, _ = model(belt, torch.zeros(1, 1, dtype=torch.bool),
                         glob, events, h0)
        no_rows, _ = model(torch.zeros(1, 0, BELT_DIM),
                           torch.zeros(1, 0, dtype=torch.bool),
                           glob, events, h0)
    for out in (valid, empty, no_rows):
        assert torch.isfinite(out).all()


@pytest.mark.skipif(not MECHANICS.exists(), reason="R0 mechanics checkpoint is not present")
def test_bridge_relief_does_not_age_out(tmp_path):
    """Regression: BELT_RELIEF must not hit h_goal while pressure remains."""
    from origamo_ai.bridge import PolicySession
    from origamo_ai.grail_train import initialize

    config = GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16,
                         training_levels=[104], evaluation_levels=[104],
                         mechanics_checkpoint=str(MECHANICS), hierarchical=True,
                         h_goal=2)
    initialize(tmp_path, config)
    session = PolicySession(tmp_path, device="cpu", greedy=True)
    session.goal_group = -1
    session.goal_stale = 0
    pressured = _state(targets=_TWO_GROUPS,
                       conveyor=((0, 5, 0, 640, 344), (1, 3, 0, 600, 344)))
    for _ in range(4):  # more than h_goal decisions under sustained pressure
        choice, _q = session.decide(pressured)
        assert choice is not None
        assert session.goal_group == -1
        assert session.goal_stale == 0


def test_warm_start_from_non_hierarchical_checkpoint(tmp_path):
    from origamo_ai.grail_train import initialize, load_model_state, restore

    source_root = tmp_path / "source"
    initialize(source_root, GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16))
    _config, source_model, _counters = restore(source_root, "cpu")
    target_root = tmp_path / "target"
    initialize(target_root,
               GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16,
                           hierarchical=True),
               source_model.state_dict())
    loaded_config, model, _counters = restore(target_root, "cpu")
    assert loaded_config.hierarchical and model.hierarchical
    source_state = source_model.state_dict()
    loaded_state = model.state_dict()
    for key, value in source_state.items():
        assert torch.equal(loaded_state[key], value)
    with pytest.raises(ValueError):
        load_model_state(model, {"bogus": torch.zeros(1)})


@pytest.mark.skipif(not MECHANICS.exists(), reason="R0 mechanics checkpoint is not present")
def test_goal_loss_is_isolated_from_shared_encoders():
    from origamo_ai.grail import MechanicsAdapter
    from origamo_ai.grail_train import forward_batch

    state = _state(targets=_TWO_GROUPS)
    mech = MechanicsAdapter(MECHANICS, device="cpu")
    record, _candidates = _candidate_batch(state, mech)
    model = GrailActorCritic(hidden=64, grid_embed=32, belief_hidden=32,
                             hierarchical=True)
    record = dict(record)
    record["goal_group"] = 0
    out = forward_batch(model, [record], "cpu", 4)
    out["goal_logits"].sum().backward()
    assert all(parameter.grad is None for parameter in model.grid.parameters())
    assert all(parameter.grad is None for parameter in model.belief.parameters())
    assert any(parameter.grad is not None for parameter in model.goals.parameters())


def test_relief_goal_requires_belt_pressure():
    from origamo_ai.grail_train import alive_goal, relief_available

    calm = _state(targets=_TWO_GROUPS)
    urgent = _state(targets=_TWO_GROUPS,
                    conveyor=((0, 5, 0, 640, 344), (1, 3, 0, 600, 344)))
    early = _state(targets=_TWO_GROUPS, conveyor=((0, 5, 0, 530, 344),))
    crowded = _state(targets=_TWO_GROUPS,
                     conveyor=tuple((i, 0, 0, 100, 344) for i in range(32)))
    logits = np.zeros(7, dtype=np.float32)
    valid = np.ones(7, dtype=bool)
    assert not relief_available(calm) and relief_available(urgent)
    assert relief_available(early) and relief_available(crowded)
    goal, _stale, selected = alive_goal(-1, 99, calm, logits, valid, 12, greedy=True)
    assert selected and goal != -1
    goal, _stale, _selected = alive_goal(-1, 0, urgent, logits, valid, 12, greedy=True)
    assert goal == -1


def test_wait_into_jam_penalty():
    from origamo_ai.grail_train import wait_into_jam_penalty

    config = GrailConfig(jam_wait_penalty=0.1)
    assert wait_into_jam_penalty(CandidateKind.WAIT, 1.0, config) == pytest.approx(-0.1)
    assert wait_into_jam_penalty(CandidateKind.TRY, 1.0, config) == 0.0
    assert wait_into_jam_penalty(CandidateKind.WAIT, 0.0, config) == 0.0
    assert wait_into_jam_penalty(CandidateKind.WAIT, 1.0, GrailConfig()) == 0.0


@pytest.mark.skipif(not MECHANICS.exists(), reason="R0 mechanics checkpoint is not present")
def test_bridge_hierarchical_session(tmp_path):
    from origamo_ai.bridge import PolicySession
    from origamo_ai.grail_train import initialize

    config = GrailConfig(hidden_dim=32, grid_embed_dim=16, belief_hidden=16,
                         training_levels=[104], evaluation_levels=[104],
                         mechanics_checkpoint=str(MECHANICS), hierarchical=True)
    initialize(tmp_path, config)
    session = PolicySession(tmp_path, device="cpu", greedy=True)
    assert dict(session.parameters())["hierarchical"] is True
    choice, q = session.decide(_state(targets=_TWO_GROUPS))
    assert choice is not None and isinstance(q, float)
    assert session.goal_group in (-1, 0, 1)


# ---------------------------------------------------------------------------
# Stage R2.2: aux belief heads, domino/SE/axial encoder, full 2x2 window
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not MECHANICS.exists(), reason="R0 mechanics checkpoint is not present")
def test_auxiliary_belief_heads_shapes_and_gradients():
    from origamo_ai.grail import MechanicsAdapter
    from origamo_ai.grail_train import forward_batch

    state = _state(targets=_TWO_GROUPS)
    mech = MechanicsAdapter(MECHANICS, device="cpu")
    record, _candidates = _candidate_batch(state, mech)
    model = GrailActorCritic(hidden=64, grid_embed=32, belief_hidden=32)
    out = forward_batch(model, [record], "cpu", 4)
    assert out["aux"]["jam_logit"].shape == (1,)
    assert out["aux"]["queued_logits"].shape == (1, 7)
    assert out["aux"]["demand"].shape == (1, 7)
    assert float(out["aux"]["demand"].min()) >= 0.0
    assert float(out["aux"]["demand"].max()) <= 1.0
    loss = (out["aux"]["jam_logit"].sum() + out["aux"]["queued_logits"].sum()
            + out["aux"]["demand"].sum())
    loss.backward()
    for head in (model.jam_head, model.queued_head, model.demand_head):
        assert head.weight.grad is not None
        assert float(head.weight.grad.abs().sum()) > 0.0


@pytest.mark.skipif(not MECHANICS.exists(), reason="R0 mechanics checkpoint is not present")
def test_window_token_and_grid_branches_get_policy_gradient():
    from origamo_ai.grail import MechanicsAdapter
    from origamo_ai.grail_train import forward_batch

    state = _state(targets=_TWO_GROUPS)
    mech = MechanicsAdapter(MECHANICS, device="cpu")
    record, _candidates = _candidate_batch(state, mech)
    model = GrailActorCritic(hidden=64, grid_embed=32, belief_hidden=32)
    out = forward_batch(model, [record], "cpu", 4)
    logp = candidate_log_probs(out["family_logits"], out["within_logits"],
                               out["cand_mask_t"], out["family_t"])
    (-logp.sum()).backward()
    assert float(model.window_token[-1].weight.grad.abs().sum()) > 0.0
    assert float(model.grid.blocks[0].domino_out.weight.grad.abs().sum()) > 0.0
    assert float(model.grid.blocks[0].se[-1].weight.grad.abs().sum()) > 0.0
    assert float(model.grid.axial.out.weight.grad.abs().sum()) > 0.0


@pytest.mark.skipif(not MECHANICS.exists(), reason="R0 mechanics checkpoint is not present")
def test_self_supervised_labels_and_demand():
    from origamo_ai.grail import MechanicsAdapter
    from origamo_ai.grail_train import self_supervised_labels
    from origamo_ai.grid_mechanics import GridBoardView, piece_demand

    mech = MechanicsAdapter(MECHANICS, device="cpu")
    calm = _state(targets=_TWO_GROUPS)
    urgent = _state(targets=_TWO_GROUPS,
                    conveyor=((0, 5, 0, 600, 344), (1, 3, 0, 300, 344)))
    with_dump = VisibleState(104, 1, 0, 0, 0, False, 0, 0,
                             _TWO_GROUPS,
                             ((0, 5, 0, 14, 344),),
                             ((7, 4, 0, 480, 344, 0),))
    jam, queued, demand = self_supervised_labels(urgent, {0: 0.0, 1: 0.0}, mech.model)
    assert jam == 1.0 and queued == -1 and demand.shape == (7,)
    jam_calm, _, _ = self_supervised_labels(calm, {0: 1.0, 1: 1.0}, mech.model)
    assert jam_calm == 0.0
    _, queued_dump, _ = self_supervised_labels(with_dump, {}, mech.model)
    assert queued_dump == 4
    demand = piece_demand(GridBoardView(calm), mech.model)
    assert demand.shape == (7,)
    assert demand.min() >= 0.0 and demand.max() <= 1.0 and demand.sum() > 0.0
    demand = piece_demand(GridBoardView(with_dump), mech.model)
    assert demand.shape == (7,)


def test_new_modules_are_identity_at_warm_start(tmp_path):
    from origamo_ai.grail_train import load_model_state

    torch.manual_seed(0)
    model = GrailActorCritic(hidden=32, grid_embed=16, belief_hidden=16)
    record = _training_record()
    with torch.no_grad():
        reference = model(
            torch.tensor(np.stack([record["grid"]]), dtype=torch.float32),
            torch.tensor(np.stack([record["belt"]]), dtype=torch.float32),
            torch.tensor(np.ones((1, record["belt"].shape[0])), dtype=torch.bool),
            torch.tensor(np.stack([record["global"]]), dtype=torch.float32),
            torch.tensor(np.stack([record["events"]]), dtype=torch.float32),
            model.belief.zero_belief(1),
            torch.tensor(np.stack([record["cand"]]), dtype=torch.float32),
            torch.tensor(np.ones((1, record["cand"].shape[0])), dtype=torch.bool),
            torch.tensor(np.stack([record["family"]]), dtype=torch.long),
            torch.tensor(np.stack([record["target_rc"]]), dtype=torch.long),
        )
    new_prefixes = ("jam_head.", "queued_head.", "demand_head.", "window_token.",
                    "axial.", "goals.", "film.")
    old_state = {key: value for key, value in model.state_dict().items()
                 if not key.startswith(new_prefixes)
                 and ".domino_" not in key and ".se." not in key}
    clone = GrailActorCritic(hidden=32, grid_embed=16, belief_hidden=16)
    load_model_state(clone, old_state)
    with torch.no_grad():
        warm = clone(
            torch.tensor(np.stack([record["grid"]]), dtype=torch.float32),
            torch.tensor(np.stack([record["belt"]]), dtype=torch.float32),
            torch.tensor(np.ones((1, record["belt"].shape[0])), dtype=torch.bool),
            torch.tensor(np.stack([record["global"]]), dtype=torch.float32),
            torch.tensor(np.stack([record["events"]]), dtype=torch.float32),
            clone.belief.zero_belief(1),
            torch.tensor(np.stack([record["cand"]]), dtype=torch.float32),
            torch.tensor(np.ones((1, record["cand"].shape[0])), dtype=torch.bool),
            torch.tensor(np.stack([record["family"]]), dtype=torch.long),
            torch.tensor(np.stack([record["target_rc"]]), dtype=torch.long),
        )
    assert torch.allclose(reference["within_logits"], warm["within_logits"], atol=1e-5)
    with torch.no_grad():
        clone.grid.blocks[0].domino_out.weight.normal_()
        changed = clone(
            torch.tensor(np.stack([record["grid"]]), dtype=torch.float32),
            torch.tensor(np.stack([record["belt"]]), dtype=torch.float32),
            torch.tensor(np.ones((1, record["belt"].shape[0])), dtype=torch.bool),
            torch.tensor(np.stack([record["global"]]), dtype=torch.float32),
            torch.tensor(np.stack([record["events"]]), dtype=torch.float32),
            clone.belief.zero_belief(1),
            torch.tensor(np.stack([record["cand"]]), dtype=torch.float32),
            torch.tensor(np.ones((1, record["cand"].shape[0])), dtype=torch.bool),
            torch.tensor(np.stack([record["family"]]), dtype=torch.long),
            torch.tensor(np.stack([record["target_rc"]]), dtype=torch.long),
        )
    assert not torch.allclose(changed["within_logits"], warm["within_logits"])
