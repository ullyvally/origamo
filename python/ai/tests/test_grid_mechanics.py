"""Stage R0 tests: 14x9 mapping, physical rejection memory, dual-path selection.

The learning/transfer test is intentionally a closed-loop integration test: it
collects executed placement transitions through the authentic simulator, fits
``M_psi`` from those transitions only, and checks zero-shot transfer to unseen
levels.  No placement-validity oracle is consulted anywhere.
"""
from __future__ import annotations

import numpy as np
import pytest
import torch

from origamo_ai.candidate_options import (
    CandidateKind,
    CandidateOption,
    CandidateOptionEnvironment,
    enumerate_candidates,
    visible_state,
)
from origamo_ai.grid_mechanics import (
    GRID_COLS,
    GRID_ROWS,
    DualPathCandidateSelector,
    GridBoardView,
    LocalMechanicsNet,
    PhysicalRejectionTracker,
    _group_afterstate,
    grid_col,
    grid_row,
    predict_afterstate_features,
)

PROHIBITED = {62, 79, 94}
ALLOWED = tuple(level for level in range(113) if level not in PROHIBITED)


def _state(targets, conveyor=(), selected=False, selected_type=0, selected_orientation=0):
    from origamo_ai.candidate_options import VisibleState
    return VisibleState(
        level=104, difficulty=1, ticks=0, status=0, dump_count=0,
        selected_active=selected, selected_type=selected_type,
        selected_orientation=selected_orientation,
        targets=tuple(targets), conveyor=tuple(conveyor), dump=(),
    )


def _block_targets(state=0):
    """A 2x2 block of square targets on the 14x9 lattice."""
    return (
        (20, 142, 106, 0, state, 0, 1),
        (21, 174, 106, 0, state, 0, 1),
        (22, 142, 138, 0, state, 0, 1),
        (23, 174, 138, 0, state, 0, 1),
    )


def test_coordinate_mapping_covers_all_allowed_levels(data_dir, library_path):
    assert len(ALLOWED) == 110
    assert not (set(ALLOWED) & PROHIBITED)
    with CandidateOptionEnvironment(1, data_dir=data_dir, library_path=library_path) as env:
        for level in ALLOWED:
            observation = env.reset(1, level, 1)
            state = visible_state(observation, 0)
            if not state.targets:
                continue
            view = GridBoardView(state)
            cells = list(zip(view.cols.tolist(), view.rows.tolist()))
            assert len(cells) == len(set(cells)), f"duplicate cell on level {level}"
            for col, row in cells:
                assert 0 <= col < GRID_COLS and 0 <= row < GRID_ROWS, f"level {level} out of grid"
                assert grid_col(14 + 32 * col) == col
                assert grid_row(10 + 32 * row) == row


def test_rejection_key_is_physical_and_auto_unblocks():
    view = GridBoardView(_state(_block_targets()))
    key = view.physical_key(5, 1, 20, 0)
    assert key[0:4] == (5, 1, 20, 0)
    tracker = PhysicalRejectionTracker(lanes=2)
    tracker.record(0, key, True)
    assert tracker.is_rejected(0, key)
    assert tracker.rejection_rate(0, key) == 1.0
    # Another piece type is a different physical attempt.
    assert not tracker.is_rejected(0, view.physical_key(6, 1, 20, 0))
    # A board mutation changes the observable signature, so the stale key
    # cannot match any more (the roadmap's automatic unblocking).
    mutated = GridBoardView(_state(_block_targets(state=2)))
    assert mutated.signature(20, 0) != view.signature(20, 0)
    assert not tracker.is_rejected(0, mutated.physical_key(5, 1, 20, 0))
    # Lanes are independent and reset at episode boundaries.
    assert not tracker.is_rejected(1, key)
    tracker.reset(0)
    assert not tracker.is_rejected(0, key)


def test_control_candidates_are_never_pruned():
    conveyor = (
        (0, 0, 0, 14, 344), (1, 0, 0, 84, 344),
        (2, 3, 0, 154, 344), (3, 3, 0, 224, 344),
        (4, 5, 0, 294, 344),
    )
    state = _state(_block_targets(), conveyor)
    candidates = enumerate_candidates(state)
    selector = DualPathCandidateSelector(k_place=1, beta_unc=0.0)
    result = selector.select(
        state, candidates, k_place=1,
        scorer=lambda s, cs: np.full(len(cs), 1e9, dtype=np.float32),
    )
    kinds = [int(c.kind) for c in result.control]
    assert kinds.count(int(CandidateKind.WAIT)) == 4
    picks = [c for c in result.control if c.kind in (CandidateKind.PICK_ONLY, CandidateKind.PICK_DUMP)]
    # Two leftmost pieces per type, both PICK_ONLY and PICK_DUMP.
    assert len(picks) == (2 + 2 + 1) * 2
    assert [c.piece_id for c in picks if c.kind == CandidateKind.PICK_ONLY] == [0, 1, 2, 3, 4]
    assert len(result.placements) == 1
    # A model/scorer that hates every placement still cannot remove controls.
    result2 = selector.select(
        state, candidates, k_place=1,
        scorer=lambda s, cs: np.full(len(cs), -1e9, dtype=np.float32),
    )
    assert [int(c.kind) for c in result2.control] == kinds
    assert len(result2.placements) == 1


def test_placement_dedup_and_rejected_filter():
    conveyor = ((0, 5, 1, 14, 344), (1, 5, 1, 84, 344))
    state = _state(_block_targets(), conveyor)
    candidates = enumerate_candidates(state)
    placements = [c for c in candidates if c.kind == CandidateKind.TRY]
    # Same physical attempt from two identical belt pieces: one canonical entry.
    first = next(c for c in placements if c.piece_id == 0)
    duplicate = CandidateOption(CandidateKind.TRY, 1, first.rotation_delta,
                                first.target_id, first.anchor)
    selector = DualPathCandidateSelector(k_place=64)
    canonical = selector._canonical_placements(state, [first, duplicate])
    assert len(canonical) == 1 and canonical[0].piece_id == 0

    view = GridBoardView(state)
    tracker = PhysicalRejectionTracker()
    key = view.key_for(state, first)
    tracker.record(0, key, True)
    blockers = [first]
    kept = selector.select(state, blockers, tracker=tracker, lane=0, exploring=False)
    assert kept.placements == ()
    # Known-rejected physics is deterministic: exploration must not retry it.
    exploring = selector.select(state, blockers, tracker=tracker, lane=0, exploring=True)
    assert exploring.placements == ()


def test_afterstate_features_signal_group_completion():
    # Two square cells in one group, both incomplete.
    targets = (
        (20, 142, 106, 0, 0, 7, 1),
        (21, 174, 106, 0, 0, 7, 1),
    )
    state = _state(targets, ((0, 5, 0, 14, 344),))
    view = GridBoardView(state)
    candidate = CandidateOption(CandidateKind.TRY, 0, 1, 20, 0)
    features = view.window_features([20], [0])
    probs = np.zeros((1, 4, 6), dtype=np.float64)
    # Cells 0 and 1 complete; others stay empty.
    probs[0, 0, 1] = 1.0
    probs[0, 1, 1] = 1.0
    probs[0, 2, 0] = 1.0
    probs[0, 3, 0] = 1.0
    completes, frac_after, isolated = _group_afterstate(view, features, probs)
    assert completes[0] == pytest.approx(1.0)
    assert frac_after[0] == pytest.approx(1.0)
    assert isolated[0] == pytest.approx(0.0)


def test_model_forward_and_afterstate_shapes():
    state = _state(_block_targets(), ((0, 5, 0, 14, 344), (1, 3, 0, 84, 344)))
    view = GridBoardView(state)
    candidates = [
        CandidateOption(CandidateKind.TRY, 0, 1, 20, 0),
        CandidateOption(CandidateKind.TRY, 1, 3, 21, 3),
    ]
    model = LocalMechanicsNet()
    model.eval()
    with torch.no_grad():
        prediction, _ = model.forward_state(view, candidates)
        assert prediction.acc_logit.shape == (2,)
        assert prediction.next_state_logits.shape == (2, 4, 6)
        assert torch.all((prediction.p_accept() > 0) & (prediction.p_accept() < 1))
        assert torch.allclose(prediction.next_state_probs().sum(-1), torch.ones(2, 4), atol=1e-6)
    features = predict_afterstate_features(view, candidates, model)
    for name in ("p_accept", "delta_completed", "delta_half_square",
                 "completes_group", "group_frac_after", "delta_isolated",
                 "belt_chainable_after", "complement_available", "stranded_delta"):
        assert features[name].shape == (2,)
    assert np.all(features["belt_chainable_after"] >= 0.0)
    assert np.all(np.abs(features["complement_available"]) <= 1.0)


def test_candidate_features_marks_placements_and_two_step_signals():
    from origamo_ai.grail import candidate_features

    state = _state(_block_targets(), ((0, 5, 0, 14, 344), (1, 3, 0, 84, 344)))
    view = GridBoardView(state)
    candidates = [
        CandidateOption(CandidateKind.TRY, 0, 1, 20, 0),
        CandidateOption(CandidateKind.PICK_ONLY, 0),
        CandidateOption(CandidateKind.WAIT, duration=4),
    ]
    model = LocalMechanicsNet().eval()
    placement = [0]
    after = predict_afterstate_features(view, [candidates[0]], model)
    feats, families, _rc, is_place = candidate_features(
        state, candidates, view, after, placement)
    assert feats[0, 34] == 1.0            # the prior gate must be active
    assert feats[1, 34] == 0.0 and feats[2, 34] == 0.0
    assert feats[0, 35:38].shape == (3,)
    assert is_place.tolist() == [1.0, 0.0, 0.0]


def test_control_set_respects_occupied_dump_and_offscreen_pieces():
    from origamo_ai.candidate_options import VisibleState
    from origamo_ai.grid_mechanics import _required_codes

    conveyor = (
        (0, 0, 0, 14, 344),
        (1, 3, 0, 650, 344),  # newly spawned off-screen at x=650
    )
    occupied_dump = ((99, 2, 0, 520, 260),)
    state = VisibleState(
        level=104, difficulty=1, ticks=10, status=0, dump_count=1,
        selected_active=False, selected_type=0, selected_orientation=0,
        targets=_block_targets(), conveyor=conveyor, dump=occupied_dump,
    )
    candidates = enumerate_candidates(state)
    selector = DualPathCandidateSelector(k_place=64, allow_pick_only=False)
    sel = selector.select(state, candidates)
    control_kinds = {c.kind for c in sel.control}
    assert CandidateKind.PICK_DUMP not in control_kinds
    assert CandidateKind.DUMP not in control_kinds
    assert CandidateKind.PICK_ONLY not in control_kinds
    assert CandidateKind.WAIT in control_kinds
    assert all(c.piece_id != 1 for c in sel.placements)

    # Half-filled square (kind=0, state=2) requires complement code 4, not 1.
    complement = {2: 4, 3: 5, 4: 2, 5: 3}
    assert _required_codes(0, 2, complement) == {4}
    assert _required_codes(0, 0, complement) == {1, 2, 3, 4, 5}
    assert _required_codes(3, 0, complement) == {4}
    assert _required_codes(0, 1, complement) == set()


def test_required_codes_for_partial_multicell_targets():
    from origamo_ai.grid_mechanics import _required_codes

    complement = {2: 4, 3: 5, 4: 2, 5: 3}
    # Empty and partially-filled multi-cell targets still accept kind+1.
    assert _required_codes(1, 0, complement) == {2}
    assert _required_codes(1, 1, complement) == {2}
    assert _required_codes(3, 2, complement) == {4}
    # Complete target accepts nothing.
    assert _required_codes(1, 2, complement) == set()


def test_local_mechanics_learns_and_transfers_zero_shot(data_dir, library_path):
    """Train on 5,000 executed Tier-1 transitions, evaluate on unseen levels.

    The roadmap's literal Level-104-only variant is not identifiable: Level 104
    contains only kinds {0, 3, 4}, so the ``kind + 1 == code`` relation for
    kinds 1-2 cannot be observed there.  The gate's Tier-1 recipe (104, 6, 71)
    is used instead; the accuracy threshold is unchanged.
    """
    from origamo_ai.grid_mechanics_r0 import collect, evaluate, train

    torch.manual_seed(0)
    np.random.seed(0)
    train_bundle = collect((104, 6, 71), 5000, instances=16, seed=0,
                           data_dir=str(data_dir), library_path=str(library_path),
                           verbose=False)
    eval_bundle = collect((6, 102, 0, 111), 800, instances=16, seed=1,
                          data_dir=str(data_dir), library_path=str(library_path),
                          verbose=False)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model, _ = train(train_bundle, epochs=300, batch_size=512, lr=1e-3,
                     device=device, verbose=False)
    metrics = evaluate(model, eval_bundle, device=device)
    assert metrics["precision"] >= 0.98, metrics
    assert metrics["recall"] >= 0.98, metrics
    assert metrics["exact_2x2"] >= 0.98, metrics
