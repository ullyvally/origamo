"""GRAIL v1 (Grid-Relational Afterstate Imagination & Latent-Belief Actor-Critic).

Stage R1 of ``ROADMAP-AI.md``.  The module contains:

* :class:`GrailConfig` — versioned architecture/training configuration.
* :class:`SpatialGridEncoder` — 14x9 residual grid encoder with group pooling.
* :class:`BeltBeliefEncoder` — belt/dump/global encoder feeding a GRU.
* :class:`GrailActorCritic` — family-decomposed policy over candidate options
  plus a dueling value/advantage critic.
* :func:`grail_potential` / :func:`grail_option_reward` — scale-invariant
  multi-potential shaping.
* :class:`MechanicsAdapter` — frozen R0 ``M_psi`` afterstate features and the
  dual-path candidate reducer.

All inputs are public simulator observations.  No oracle/hidden state is read.
"""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

from .candidate_options import CandidateKind, CandidateOption, OptionOutcome, VisibleState
from .grid_mechanics import (
    ANCHOR_DC,
    ANCHOR_DR,
    GRID_COLS,
    GRID_ROWS,
    DualPathCandidateSelector,
    GridBoardView,
    LocalMechanicsNet,
    PhysicalRejectionTracker,
    predict_afterstate_features,
    resolve_piece,
)
from .simulator import TerminalReason

FAMILIES = ("PLACE", "PICK_DUMP", "DUMP", "PICK_ONLY", "WAIT")
FAMILY_OF_KIND = {
    int(CandidateKind.TRY): 0,
    int(CandidateKind.TRY_SELECTED): 0,
    int(CandidateKind.PICK_DUMP): 1,
    int(CandidateKind.DUMP): 2,
    int(CandidateKind.PICK_ONLY): 3,
    int(CandidateKind.WAIT): 4,
}
N_FAMILIES = len(FAMILIES)

GRID_CHANNELS = 19
BELT_DIM = 17
GLOBAL_DIM = 12
CAND_DIM = 38
EVENT_DIM = 26
GRID_EMBED = 64


@dataclass
class GrailConfig:
    architecture: str = "grail_v1"
    hidden_dim: int = 128
    grid_embed_dim: int = GRID_EMBED
    belief_hidden: int = 64
    belief_burn_in: int = 8
    k_place: int = 64
    max_episode_ticks: int = 8000
    episode_ticks_by_level: dict = field(default_factory=dict)

    gamma_per_tick: float = 0.9998
    victory_bonus: float = 5.0
    failure_penalty: float = -1.0
    time_cost_per_tick: float = -1e-4
    wait_penalty: float = -0.005
    reject_penalty: float = -0.05
    truncate_as_terminal: bool = False
    min_p_accept: float = 0.15
    allow_pick_only: bool = False
    q_coef: float = 0.5
    bootstrap_truncation: bool = True

    # Stage R2 hierarchical group goals (``_grail_r2`` arm).  Non-hierarchical
    # checkpoints keep loading: the goal modules are only used when this flag is
    # set and old state dicts load with the missing goal keys initialised.
    hierarchical: bool = False
    h_goal: int = 12
    goal_coef: float = 0.25
    goal_advance_bonus: float = 0.25
    goal_complete_bonus: float = 1.0

    # Stage R2.2 auxiliary self-supervised belief heads (§3.5).
    aux_coef: float = 0.1

    # Stage R2.3 coverage pass: explicit WAIT-into-jam penalty (0 disables).
    jam_wait_penalty: float = 0.0

    learning_rate: float = 3e-4
    clip: float = 0.2
    value_coef: float = 0.5
    entropy_coef: float = 0.01
    gae_lambda: float = 0.95
    max_grad_norm: float = 5.0
    updates_per_iteration: int = 4
    rollout_options: int = 256
    batch_decisions: int = 128

    mechanics_checkpoint: str = "python/ai/models/_grail_r0/mechanics.pt"
    mechanics_frozen: bool = True
    awr_weight: float = 0.0
    awr_temperature: float = 1.0
    awr_kl: float = 0.0

    training_levels: list = field(default_factory=lambda: [104])
    evaluation_levels: list = field(default_factory=lambda: [104])
    training_difficulty: int = 0
    evaluation_difficulty: int = 0
    training_seed_start: int = 1
    training_seed_end: int = 3999999999
    evaluation_seed_start: int = 4000000200
    evaluation_seed_end: int = 4000000215

    def validate(self):
        # JSON stores dict keys as strings; every lookup uses an int level.
        # Normalise here so config round-trips do not silently disable the
        # per-level tick budgets (R4 tier budgets).
        self.episode_ticks_by_level = {
            int(level): int(ticks)
            for level, ticks in (self.episode_ticks_by_level or {}).items()
        }
        if any(ticks <= 0 for ticks in self.episode_ticks_by_level.values()):
            raise ValueError("episode_ticks_by_level values must be positive")
        if self.architecture != "grail_v1":
            raise ValueError("unsupported GRAIL architecture")
        if self.hidden_dim % 2:
            raise ValueError("hidden_dim must be even")
        if self.k_place < 1:
            raise ValueError("k_place must be positive")
        if not 0 < self.gamma_per_tick <= 1:
            raise ValueError("gamma_per_tick must be in (0, 1]")
        if not 0 < self.clip < 1:
            raise ValueError("clip must be in (0, 1)")
        if self.updates_per_iteration < 1:
            raise ValueError("updates_per_iteration must be positive")
        if self.belief_burn_in < 0:
            raise ValueError("belief_burn_in must be nonnegative")
        if not 0.0 <= self.min_p_accept <= 1.0:
            raise ValueError("min_p_accept must be in [0, 1]")
        if self.q_coef < 0.0:
            raise ValueError("q_coef must be nonnegative")
        if self.h_goal < 1:
            raise ValueError("h_goal must be positive")
        if self.goal_coef < 0.0:
            raise ValueError("goal_coef must be nonnegative")
        if self.aux_coef < 0.0:
            raise ValueError("aux_coef must be nonnegative")
        if self.jam_wait_penalty < 0.0:
            raise ValueError("jam_wait_penalty must be nonnegative")
        if not self.training_levels or not self.evaluation_levels:
            raise ValueError("level lists cannot be empty")
        return self


# ---------------------------------------------------------------------------
# Feature construction
# ---------------------------------------------------------------------------
def _kind_onehot(kind: int, width: int = 5) -> np.ndarray:
    out = np.zeros(width, dtype=np.float32)
    if 0 <= int(kind) < width:
        out[int(kind)] = 1.0
    return out


def _orient_onehot(orient: int) -> np.ndarray:
    out = np.zeros(4, dtype=np.float32)
    out[int(orient) % 4] = 1.0
    return out


def _type_onehot(ptype: int) -> np.ndarray:
    out = np.zeros(7, dtype=np.float32)
    if 0 <= int(ptype) < 7:
        out[int(ptype)] = 1.0
    return out


def _kind_state_channels(view: GridBoardView) -> np.ndarray:
    """(GRID_CHANNELS, 9, 14) dense tensor for the spatial encoder."""
    grid = np.zeros((GRID_CHANNELS, GRID_ROWS, GRID_COLS), dtype=np.float32)
    exists = view.dense_target >= 0
    grid[0] = exists
    for i in range(len(view)):
        c, r = int(view.cols[i]), int(view.rows[i])
        kind, state, group = int(view.kinds[i]), int(view.states[i]), int(view.groups[i])
        if not (0 <= c < GRID_COLS and 0 <= r < GRID_ROWS):
            continue
        if 0 <= kind < 5:
            grid[1 + kind, r, c] = 1.0
        if 0 <= state < 6:
            grid[6 + state, r, c] = 1.0
        if state == 0:
            grid[12, r, c] = 1.0
        if kind == 0 and 2 <= state <= 5:
            grid[13, r, c] = 1.0
        if state == kind + 1:
            grid[14, r, c] = 1.0
        grid[15, r, c] = group / 6.0
        grid[16, r, c] = view.group_size.get(group, 0) / 32.0
        grid[17, r, c] = view.group_remaining.get(group, 0) / 32.0
    # Incomplete orthogonal neighbours (identifies isolated singletons).
    for r in range(GRID_ROWS):
        for c in range(GRID_COLS):
            tid = int(view.dense_target[r, c])
            if tid < 0:
                continue
            i = view.index(tid)
            if int(view.states[i]) == int(view.kinds[i]) + 1:
                continue
            count = 0
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                rr, cc = r + dr, c + dc
                if 0 <= rr < GRID_ROWS and 0 <= cc < GRID_COLS:
                    other = int(view.dense_target[rr, cc])
                    if other >= 0:
                        k = view.index(other)
                        if int(view.states[k]) != int(view.kinds[k]) + 1:
                            count += 1
            grid[18, r, c] = count / 4.0
    return grid


def goal_touch_flags(grid: torch.Tensor, target_rc: torch.Tensor,
                     anchor: torch.Tensor,
                     goal_group: torch.Tensor) -> torch.Tensor:
    """Whether each placement's 2x2 window touches the active goal group.

    This mirrors the anchor-shifted window in ``window_token``: build the
    window from the **unclamped** origin, mask cells outside the board, and
    only then clamp for indexing.  Clamping the origin first pulls off-board
    cells back onto the board and can make a placement appear to touch a goal
    group it never reaches (the R2 goal-touch edge bug).

    Shapes: ``grid`` (B, C, R, C), ``target_rc`` (B, N, 2) long,
    ``anchor`` (B, N) long in 0..3, ``goal_group`` (B,) long.
    """
    B = grid.shape[0]
    dc = torch.tensor(ANCHOR_DC, device=grid.device)[anchor]
    dr = torch.tensor(ANCHOR_DR, device=grid.device)[anchor]
    origin_r = target_rc[..., 0] - dr
    origin_c = target_rc[..., 1] - dc
    rr = torch.stack((origin_r, origin_r, origin_r + 1, origin_r + 1), dim=-1)
    cc = torch.stack((origin_c, origin_c + 1, origin_c, origin_c + 1), dim=-1)
    inside = ((rr >= 0) & (rr < GRID_ROWS) & (cc >= 0) & (cc < GRID_COLS))
    safe_r = rr.clamp(0, GRID_ROWS - 1)
    safe_c = cc.clamp(0, GRID_COLS - 1)
    batch_idx = torch.arange(B, device=grid.device)[:, None, None]
    exists = (grid[:, 0] > 0.5).to(dtype=torch.float32)
    window_exists = exists[
        batch_idx.expand(B, rr.shape[1], 4), safe_r, safe_c
    ] * inside.to(dtype=torch.float32)
    group_grid = (grid[:, 15] * 6.0).round().long()
    window_groups = group_grid[
        batch_idx.expand(B, rr.shape[1], 4), safe_r, safe_c
    ]
    window_groups = torch.where(
        window_exists.bool(), window_groups, torch.full_like(window_groups, -1)
    )
    return (window_groups == goal_group[:, None, None]).any(dim=-1)


def state_features(state: VisibleState, max_ticks: int,
                   last_event: np.ndarray | None = None,
                   velocity: dict[int, float] | None = None) -> dict:
    """Pure NumPy state/belt/global tensors for one visible state."""
    view = GridBoardView(state)
    belt_rows = sorted(state.conveyor, key=lambda r: int(r[3]))
    leftmost: dict[int, int] = {}
    for row in belt_rows:
        leftmost.setdefault(int(row[1]), int(row[0]))
    belt = np.zeros((max(1, len(belt_rows)), BELT_DIM), dtype=np.float32)
    # An empty belt keeps one all-zero row as a null token.  It is masked valid
    # by forward_batch, which keeps the encoder's pooled max finite; do not
    # synthesise left-stop/stationary flags for it (the fill loop is skipped).
    for i, row in enumerate(belt_rows):
        ptype, orient, x = int(row[1]), int(row[2]), float(row[3])
        belt[i, :7] = _type_onehot(ptype)
        belt[i, 7:11] = _orient_onehot(orient)
        belt[i, 11] = x / 640.0
        belt[i, 12] = 1.0 if int(leftmost.get(ptype, -1)) == int(row[0]) else 0.0
        belt[i, 13] = 1.0 if x <= 16 else 0.0
        belt[i, 14] = 1.0 if x >= 580 else 0.0
        dx = float((velocity or {}).get(int(row[0]), 0.0))
        belt[i, 15] = max(-1.0, min(1.0, dx / 16.0))
        belt[i, 16] = 1.0 if dx == 0.0 else 0.0
    completed_groups = sum(
        1 for g in view.group_size if view.group_remaining.get(g, 0) == 0
    )
    fracs = [
        (view.group_size[g] - view.group_remaining.get(g, 0)) / max(1, view.group_size[g])
        for g in view.group_size
    ]
    glob = np.zeros(GLOBAL_DIM, dtype=np.float32)
    glob[0] = state.dump_count / 50.0
    glob[1] = state.ticks / max(1, max_ticks)
    glob[2] = state.difficulty / 2.0
    glob[3] = float(state.selected_active)
    glob[4] = state.selected_type / 6.0
    glob[5] = state.selected_orientation / 3.0
    glob[6] = 1.0 if state.dump else 0.0
    glob[7] = len(state.targets) / 126.0
    glob[8] = state.progress()
    glob[9] = completed_groups / 6.0
    glob[10] = max(fracs) if fracs else 0.0
    glob[11] = len(state.conveyor) / 49.0
    return {
        "grid": _kind_state_channels(view),
        "belt": belt,
        "global": glob,
        "event": np.zeros(EVENT_DIM, dtype=np.float32) if last_event is None else last_event,
        "view": view,
    }


def event_features(transition) -> np.ndarray:
    """Observable event summary of one executed option (``e_t``)."""
    ev = np.zeros(EVENT_DIM, dtype=np.float32)
    kind = int(transition.candidate.kind)
    if 0 <= kind < 6:
        ev[kind] = 1.0
    outcome = int(transition.option_outcome)
    if 0 <= outcome < 7:
        ev[6 + outcome] = 1.0
    piece_type = int(transition.history_event.piece_type)
    if 0 <= piece_type < 7:
        ev[13 + piece_type] = 1.0
    ev[20] = float(transition.progress_after - transition.progress_before)
    ev[21] = min(1.0, transition.elapsed_ticks_total / 64.0)
    ev[22] = 1.0 if transition.placement_accepted else 0.0
    ev[23] = 1.0 if transition.placement_rejected else 0.0
    ev[24] = 1.0 if any(old != new and new == 1 for _, old, new in transition.history_event.board_changes) else 0.0
    ev[25] = 1.0 if transition.end_observation.dump_count > transition.start_observation.dump_count else 0.0
    return ev


def candidate_features(state: VisibleState, candidates: Sequence[CandidateOption],
                       view: GridBoardView,
                       afterstate: dict | None = None,
                       placement_indices: Sequence[int] | None = None
                       ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Feature matrix, family ids, target (row,col) and placement mask."""
    n = len(candidates)
    feats = np.zeros((n, CAND_DIM), dtype=np.float32)
    families = np.zeros(n, dtype=np.int64)
    target_rc = np.zeros((n, 2), dtype=np.int64)
    is_place = np.zeros(n, dtype=np.float32)
    pieces = {int(r[0]): r for r in state.conveyor}
    leftmost: dict[int, int] = {}
    for row in sorted(state.conveyor, key=lambda r: int(r[3])):
        leftmost.setdefault(int(row[1]), int(row[0]))
    targets = {int(r[0]): r for r in state.targets}
    for k, cand in enumerate(candidates):
        kind = int(cand.kind)
        feats[k, kind] = 1.0
        feats[k, 6] = cand.rotation_delta / 3.0
        feats[k, 7] = cand.anchor / 3.0
        feats[k, 8] = cand.duration / 64.0
        if kind in (int(CandidateKind.TRY_SELECTED), int(CandidateKind.DUMP)):
            ptype, orient = int(state.selected_type), (int(state.selected_orientation) + cand.rotation_delta) % 4
            x = 0.0
            is_left = 0.0
        elif cand.kind in (CandidateKind.TRY, CandidateKind.PICK_ONLY, CandidateKind.PICK_DUMP):
            row = pieces.get(int(cand.piece_id))
            ptype, orient = (int(row[1]), (int(row[2]) + cand.rotation_delta) % 4) if row else (0, 0)
            x = float(row[3]) if row else 0.0
            is_left = 1.0 if row is not None and int(leftmost.get(int(row[1]), -1)) == int(row[0]) else 0.0
        else:
            ptype, orient, x, is_left = 0, 0, 0.0, 0.0
        feats[k, 9:16] = _type_onehot(ptype)
        feats[k, 16:20] = _orient_onehot(orient)
        feats[k, 20] = x / 640.0
        feats[k, 21] = is_left
        feats[k, 22] = 1.0 if x <= 16 else 0.0
        tid = int(cand.target_id)
        if tid in targets:
            row = targets[tid]
            col, rr = int(view.cols[view.index(tid)]), int(view.rows[view.index(tid)])
            target_rc[k] = (rr, col)
            feats[k, 23] = col / 13.0
            feats[k, 24] = rr / 8.0
            feats[k, 25] = 1.0
            feats[k, 32] = int(row[5]) / 6.0
            feats[k, 33] = view.group_remaining.get(int(row[5]), 0) / 32.0
        families[k] = FAMILY_OF_KIND.get(kind, 4)
        is_place[k] = 1.0 if kind in (0, 4) else 0.0
        feats[k, 34] = is_place[k]
    if afterstate is not None and placement_indices is not None and len(placement_indices):
        idx = np.asarray(list(placement_indices), dtype=np.int64)
        feats[idx, 26] = afterstate["p_accept"]
        feats[idx, 27] = afterstate["delta_completed"]
        feats[idx, 28] = afterstate["delta_half_square"]
        feats[idx, 29] = afterstate["completes_group"]
        feats[idx, 30] = afterstate["group_frac_after"]
        feats[idx, 31] = afterstate["delta_isolated"]
        feats[idx, 35] = afterstate["belt_chainable_after"]
        feats[idx, 36] = afterstate["complement_available"]
        feats[idx, 37] = afterstate["stranded_delta"]
    return feats, families, target_rc, is_place


# ---------------------------------------------------------------------------
# Potential shaping
# ---------------------------------------------------------------------------
BELT_RELIEF = -1
GOAL_COUNT = 7  # native group ids 0..5 plus BELT_RELIEF


def goal_index(group: int) -> int:
    """Map a physical group id (or ``BELT_RELIEF``) to the goal-head slot."""
    group = int(group)
    return GOAL_COUNT - 1 if group < 0 else max(0, min(5, group))


def group_progress(state: VisibleState, group: int) -> tuple[int, int]:
    """Completed and total cells of one visible target group."""
    done = total = 0
    for row in state.targets:
        if int(row[5]) != int(group):
            continue
        total += 1
        if int(row[4]) == int(row[3]) + 1:
            done += 1
    return done, total


def goal_intrinsic_reward(start: VisibleState, end: VisibleState, group: int,
                          config: GrailConfig) -> float:
    """Intrinsic R2 bonus for advancing/completing the active goal group."""
    if group is None or int(group) < 0:
        return 0.0
    before, total = group_progress(start, int(group))
    after, _ = group_progress(end, int(group))
    if total == 0:
        return 0.0
    bonus = 0.0
    if after > before:
        bonus += float(config.goal_advance_bonus)
    if after >= total and before < total:
        bonus += float(config.goal_complete_bonus)
    return bonus


def grail_potential(state: VisibleState) -> float:
    """Scale-invariant board+group potential in ``[0, 2]``."""
    targets = state.targets
    if not targets:
        return 0.0
    credits = []
    for row in targets:
        kind, st = int(row[3]), int(row[4])
        if st == kind + 1:
            credits.append(1.0)
        elif kind == 0 and 2 <= st <= 5:
            # An unpaired half-square is worth much less than a completed cell:
            # it only pays off when the exact complement arrives (R1.1 fix).
            credits.append(0.20)
        elif st == 0:
            credits.append(0.0)
        else:
            # Partially filled multi-cell target: monotone completion credit.
            credits.append(min(0.999, st / max(1, kind + 1)))
    completed_by_group: dict[int, int] = {}
    size_by_group: dict[int, int] = {}
    for row in targets:
        kind, st, group = int(row[3]), int(row[4]), int(row[5])
        size_by_group[group] = size_by_group.get(group, 0) + 1
        if st == kind + 1:
            completed_by_group[group] = completed_by_group.get(group, 0) + 1
    group_term = 0.0
    if size_by_group:
        group_term = sum(
            (completed_by_group.get(g, 0) / size_by_group[g]) ** 2 for g in size_by_group
        ) / len(size_by_group)
    return 1.2 * (sum(credits) / len(credits)) + 0.8 * group_term


def grail_option_reward(transition, config: GrailConfig,
                        start: VisibleState | None = None,
                        end: VisibleState | None = None) -> float:
    """SMDP reward: terminal outcome + tick-discounted potential shape + costs."""
    start = start or transition.start_observation
    end = end or transition.end_observation
    gamma = float(config.gamma_per_tick)
    duration = int(transition.elapsed_ticks_total)
    phi_start, phi_end = grail_potential(start), grail_potential(end)
    reward = (gamma ** duration) * phi_end - phi_start
    reward += config.time_cost_per_tick * duration
    if transition.candidate.kind == CandidateKind.WAIT:
        reward += config.wait_penalty
    outcome = getattr(transition, "option_outcome", None)
    aborted = bool(getattr(transition, "aborted", False))
    if (transition.placement_rejected
            or aborted
            or outcome in (int(OptionOutcome.PLACEMENT_REJECTED),
                           int(OptionOutcome.DUMP_BLOCKED),
                           int(OptionOutcome.ABORTED))):
        reward += config.reject_penalty
    victory = bool(transition.terminated and int(transition.native_terminal_reason) == int(TerminalReason.SOLVED))
    if victory:
        offset = sum(p.elapsed_ticks for p in transition.primitive_actions[:-1])
        reward += config.victory_bonus * (gamma ** offset)
    elif transition.terminated:
        reward += config.failure_penalty
    return float(reward)


# ---------------------------------------------------------------------------
# Networks
# ---------------------------------------------------------------------------
class _ResidualConv(nn.Module):
    """3x3 residual block plus zero-init domino and SE branches.

    The extra branches are zero-initialised so an R1.1 checkpoint warm-starts
    with identical behaviour; they only start contributing once training moves
    them off zero.
    """

    def __init__(self, channels: int):
        super().__init__()
        self.body = nn.Sequential(
            nn.Conv2d(channels, channels, 3, padding=1),
            nn.GroupNorm(4, channels),
            nn.SiLU(),
            nn.Conv2d(channels, channels, 3, padding=1),
            nn.GroupNorm(4, channels),
        )
        # 2x1 (vertical) and 1x2 (horizontal) domino-aware branches; the
        # dominant Origamo footprints.  Even kernels need asymmetric padding to
        # preserve the 9x14 grid shape.
        self.domino_v = nn.Conv2d(channels, channels, (2, 1), padding=0)
        self.domino_h = nn.Conv2d(channels, channels, (1, 2), padding=0)
        self.domino_out = nn.Conv2d(channels, channels, 1)
        nn.init.zeros_(self.domino_out.weight)
        nn.init.zeros_(self.domino_out.bias)
        # Squeeze-and-Excitation residual gate: 1 + tanh(...) is the identity
        # when the final linear layer starts at zero.
        self.se = nn.Sequential(
            nn.Linear(channels, max(1, channels // 2)), nn.SiLU(),
            nn.Linear(max(1, channels // 2), channels),
        )
        nn.init.zeros_(self.se[-1].weight)
        nn.init.zeros_(self.se[-1].bias)
        self.act = nn.SiLU()

    def forward(self, x):
        y = self.act(x + self.body(x))
        vertical = self.domino_v(F.pad(y, (0, 0, 1, 0)))
        horizontal = self.domino_h(F.pad(y, (1, 0, 0, 0)))
        domino = self.domino_out(F.silu(vertical) + F.silu(horizontal))
        pooled = y.mean(dim=(2, 3))
        gate = torch.tanh(self.se(pooled)).unsqueeze(-1).unsqueeze(-1)
        return y + domino + y * gate


class _AxialAttention(nn.Module):
    """Row/column self-attention with a zero-init residual output.

    Three 3x3 convolutions only see ~7x7; row+column attention lets every cell
    of the 14x9 board interact in one layer.  ``out`` starts at zero so the
    warm-started policy is unchanged at initialisation.
    """

    def __init__(self, channels: int, heads: int = 4):
        super().__init__()
        heads = max(1, min(int(heads), channels))
        while channels % heads:
            heads -= 1
        self.norm = nn.GroupNorm(4, channels)
        self.rows = nn.MultiheadAttention(channels, heads, batch_first=True)
        self.cols = nn.MultiheadAttention(channels, heads, batch_first=True)
        self.out = nn.Conv2d(channels, channels, 1)
        nn.init.zeros_(self.out.weight)
        nn.init.zeros_(self.out.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, C, H, W = x.shape
        z = self.norm(x)
        rows = z.permute(0, 2, 3, 1).reshape(B * H, W, C)
        rows, _ = self.rows(rows, rows, rows)
        rows = rows.reshape(B, H, W, C).permute(0, 3, 1, 2)
        cols = z.permute(0, 3, 2, 1).reshape(B * W, H, C)
        cols, _ = self.cols(cols, cols, cols)
        cols = cols.reshape(B, W, H, C).permute(0, 3, 2, 1)
        return x + self.out(rows + cols)


class SpatialGridEncoder(nn.Module):
    """14x9 residual CNN; returns per-cell embeddings and a global vector."""

    def __init__(self, hidden: int = GRID_EMBED, blocks: int = 3):
        super().__init__()
        self.input = nn.Sequential(
            nn.Conv2d(GRID_CHANNELS, hidden, 3, padding=1),
            nn.GroupNorm(4, hidden),
            nn.SiLU(),
        )
        self.blocks = nn.Sequential(*[_ResidualConv(hidden) for _ in range(blocks)])
        self.axial = _AxialAttention(hidden)
        self.out = nn.Sequential(nn.Conv2d(hidden, hidden, 1), nn.SiLU())

    def forward(self, grid: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        x = self.axial(self.blocks(self.input(grid)))
        x = self.out(x)
        return x, x.mean(dim=(2, 3))


class BeltBeliefEncoder(nn.Module):
    """Belt/dump/global encoder + GRU belief state."""

    def __init__(self, hidden: int = 128, belief_hidden: int = 64,
                 event_dim: int = EVENT_DIM):
        super().__init__()
        self.belief_hidden = int(belief_hidden)
        self.piece = nn.Sequential(
            nn.Linear(BELT_DIM, hidden), nn.SiLU(), nn.Linear(hidden, hidden), nn.SiLU()
        )
        self.belt = nn.Sequential(
            nn.Linear(2 * hidden, hidden), nn.SiLU(), nn.Linear(hidden, hidden), nn.SiLU()
        )
        self.global_mlp = nn.Sequential(
            nn.Linear(GLOBAL_DIM, hidden), nn.SiLU(), nn.Linear(hidden, hidden), nn.SiLU()
        )
        self.event = nn.Sequential(
            nn.Linear(event_dim, hidden), nn.SiLU(), nn.Linear(hidden, belief_hidden), nn.SiLU()
        )
        self.gru = nn.GRUCell(belief_hidden, belief_hidden)
        self.proj = nn.Sequential(nn.Linear(belief_hidden + 2 * hidden, hidden), nn.SiLU())

    def zero_belief(self, batch: int, device=None) -> torch.Tensor:
        return torch.zeros(batch, self.belief_hidden, device=device)

    def forward(self, belt: torch.Tensor, belt_mask: torch.Tensor,
                global_feat: torch.Tensor, events: torch.Tensor,
                h0: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        B, P, _ = belt.shape
        encoded = self.piece(belt)
        mask = belt_mask.unsqueeze(-1)
        mean = (encoded * mask).sum(1) / mask.sum(1).clamp_min(1.0)
        # Finite fallback when a sample has no belt pieces.  The feature builder
        # currently emits one zero "null" row, but this keeps the encoder
        # well-defined if that guard is ever removed.
        if encoded.shape[1] == 0:
            maxed = encoded.new_zeros((encoded.shape[0], encoded.shape[2]))
        else:
            maxed = encoded.masked_fill(~mask, -1e9).max(1).values
            maxed = torch.where(belt_mask.any(dim=1, keepdim=True),
                                maxed, torch.zeros_like(maxed))
        belt_vec = self.belt(torch.cat((mean, maxed), dim=-1))
        glob = self.global_mlp(global_feat)
        h = h0
        for k in range(events.shape[1]):
            h = self.gru(self.event(events[:, k]), h)
        return self.proj(torch.cat((h, belt_vec, glob), dim=-1)), h


class GroupGoalHead(nn.Module):
    """Per-group tokens and the 7-way high-level goal policy (R2).

    Index ``0..5`` are the six native target-group ids; index ``6`` is the
    ``BELT_RELIEF`` goal.  Absent or already-complete groups are masked out, so
    the selector always has at least ``BELT_RELIEF`` available.
    """

    def __init__(self, hidden: int = 128, grid_embed: int = GRID_EMBED,
                 groups: int = 6):
        super().__init__()
        self.groups = int(groups)
        self.group_mlp = nn.Sequential(
            nn.Linear(grid_embed + 4, hidden), nn.SiLU(),
            nn.Linear(hidden, hidden), nn.SiLU(),
        )
        self.relief = nn.Parameter(torch.zeros(hidden))
        self.score = nn.Sequential(
            nn.Linear(2 * hidden, hidden), nn.SiLU(), nn.Linear(hidden, 1)
        )

    def forward(self, grid: torch.Tensor, cells: torch.Tensor,
                z: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        # The high-level policy is trained by its own segment-return loss.  Its
        # inputs are detached so a noisy goal gradient can never corrupt the
        # shared grid/belief encoders (this was the R2 collapse: goal logits
        # exploded to +-38 and the placement family vanished).
        cells = cells.detach()
        z = z.detach()
        B = cells.shape[0]
        exists = grid[:, 0] > 0.5
        ids = torch.round(grid[:, 15] * 6.0).long()
        tokens = []
        present = []
        incomplete = []
        for g in range(self.groups):
            mask = exists & (ids == g)
            mf = mask.unsqueeze(1).to(cells.dtype)
            denom = mf.sum(dim=(2, 3)).clamp_min(1.0)
            pooled = (cells * mf).sum(dim=(2, 3)) / denom
            size = (grid[:, 16] * 32.0 * mask).amax(dim=(1, 2))
            remaining = (grid[:, 17] * 32.0 * mask).amax(dim=(1, 2))
            is_present = mask.any(dim=(1, 2))
            is_incomplete = is_present & (remaining > 0.5)
            frac = 1.0 - remaining / size.clamp_min(1.0)
            scalars = torch.stack((
                is_present.to(cells.dtype), size / 32.0, remaining / 32.0,
                frac * frac,
            ), dim=-1)
            tokens.append(self.group_mlp(torch.cat((pooled, scalars), dim=-1)))
            present.append(is_present)
            incomplete.append(is_incomplete)
        tokens = torch.stack(tokens, dim=1)                       # (B, 6, H)
        relief = self.relief.expand(B, -1).unsqueeze(1)           # (B, 1, H)
        tokens = torch.cat((tokens, relief), dim=1)               # (B, 7, H)
        z_expanded = z.unsqueeze(1).expand(-1, tokens.shape[1], -1)
        logits = self.score(torch.cat((tokens, z_expanded), dim=-1)).squeeze(-1)
        valid = torch.cat((
            torch.stack(incomplete, dim=1),
            torch.ones(B, 1, dtype=torch.bool, device=grid.device),
        ), dim=1)
        logits = logits.masked_fill(~valid, -1e9)
        return logits, tokens, valid


class GrailActorCritic(nn.Module):
    """Family-decomposed actor + dueling critic over a padded candidate set."""

    def __init__(self, hidden: int = 128, grid_embed: int = GRID_EMBED,
                 belief_hidden: int = 64, hierarchical: bool = False):
        super().__init__()
        self.hierarchical = bool(hierarchical)
        self.grid = SpatialGridEncoder(grid_embed)
        self.belief = BeltBeliefEncoder(hidden, belief_hidden)
        self.state = nn.Sequential(
            nn.Linear(grid_embed + hidden, hidden),
            nn.SiLU(), nn.Linear(hidden, hidden), nn.SiLU(),
        )
        self.token = nn.Sequential(
            nn.Linear(CAND_DIM + grid_embed, hidden), nn.SiLU(),
            nn.Linear(hidden, hidden), nn.SiLU(),
        )
        # R2.2: the actor also sees all four cells of W(target, anchor).  The
        # projection is zero-init so the R1.1 single-cell token is unchanged at
        # warm start.
        self.window_token = nn.Sequential(
            nn.Linear(4 * grid_embed, hidden), nn.SiLU(),
            nn.Linear(hidden, hidden),
        )
        nn.init.zeros_(self.window_token[-1].weight)
        nn.init.zeros_(self.window_token[-1].bias)
        self.family = nn.ModuleList([
            nn.Sequential(nn.Linear(hidden, hidden), nn.SiLU(), nn.Linear(hidden, 1))
            for _ in range(N_FAMILIES)
        ])
        self.within = nn.Sequential(nn.Linear(hidden, hidden), nn.SiLU(), nn.Linear(hidden, 1))
        # The actor sees M_psi's acceptance probability as a feature; this
        # scalar prior keeps early exploration on physically plausible
        # placements instead of burning the horizon on rejected clicks.  It is
        # learned and can be driven to zero by PPO.
        self.accept_prior = nn.Parameter(torch.tensor(1.0))
        self.complete_prior = nn.Parameter(torch.tensor(1.5))
        self.group_prior = nn.Parameter(torch.tensor(2.0))
        self.chain_prior = nn.Parameter(torch.tensor(0.5))
        self.complement_prior = nn.Parameter(torch.tensor(1.0))
        self.strand_prior = nn.Parameter(torch.tensor(-1.5))
        # Placing is almost always better than waiting while a physically valid
        # placement exists.  Late-game dump/wait transitions dominate the PPO
        # batch, so without this bias greedy extraction collapses to DUMP.
        self.place_bias = nn.Parameter(torch.tensor(2.0))
        # Stage R2 hierarchical conditioning: a zero-initialised FiLM layer keeps
        # the warm-started R1.1 policy exactly unchanged at initialisation, while
        # the goal priors reward candidates that advance/complete the active goal.
        self.goals = GroupGoalHead(hidden, grid_embed)
        self.film = nn.Linear(hidden, 2 * hidden)
        nn.init.zeros_(self.film.weight)
        nn.init.zeros_(self.film.bias)
        self.goal_touch_prior = nn.Parameter(torch.tensor(1.5))
        self.goal_complete_prior = nn.Parameter(torch.tensor(2.5))
        self.goal_relief_prior = nn.Parameter(torch.tensor(0.5))
        self.value = nn.Sequential(nn.Linear(hidden, hidden), nn.SiLU(), nn.Linear(hidden, 1))
        self.advantage = nn.Sequential(nn.Linear(hidden, hidden), nn.SiLU(), nn.Linear(hidden, 1))
        # R2.2 self-supervised belief heads (§3.5), trained on the GRU state.
        self.jam_head = nn.Linear(belief_hidden, 1)
        self.queued_head = nn.Linear(belief_hidden, 7)
        self.demand_head = nn.Linear(belief_hidden, 7)

    def forward(self, grid: torch.Tensor, belt: torch.Tensor, belt_mask: torch.Tensor,
                global_feat: torch.Tensor, events: torch.Tensor, h0: torch.Tensor,
                cand: torch.Tensor, cand_mask: torch.Tensor, family: torch.Tensor,
                target_rc: torch.Tensor, goal_group: torch.Tensor | None = None) -> dict:
        B, N = cand.shape[:2]
        cells, grid_global = self.grid(grid)              # (B,C,9,14), (B,C)
        belief, h = self.belief(belt, belt_mask, global_feat, events, h0)
        z = self.state(torch.cat((grid_global, belief), dim=-1))
        # Gather per-candidate target cell embeddings.
        cell_map = cells.permute(0, 2, 3, 1)              # (B,9,14,C)
        rows = target_rc[..., 0].clamp(0, GRID_ROWS - 1)
        cols = target_rc[..., 1].clamp(0, GRID_COLS - 1)
        batch_index = torch.arange(B, device=grid.device)[:, None]
        gathered = cell_map[batch_index, rows, cols]
        has_target = cand[..., 25:26]
        gathered = gathered * has_target
        tokens = self.token(torch.cat((cand, gathered), dim=-1)) + z.unsqueeze(1)
        # Full anchor-shifted 2x2 window embedding (§3.6).  Anchor offsets are
        # (0,1,0,1) columns and (0,0,1,1) rows for anchors 0..3.
        anchor = torch.round(cand[..., 7] * 3.0).long().clamp(0, 3)
        anchor_dc = torch.tensor((0, 1, 0, 1), device=grid.device)[anchor]
        anchor_dr = torch.tensor((0, 0, 1, 1), device=grid.device)[anchor]
        origin_r = rows - anchor_dr
        origin_c = cols - anchor_dc
        is_place = (cand[..., 34] > 0.5).to(cells.dtype)
        has_cell = has_target.squeeze(-1) > 0.5
        window_cells = []
        for dr, dc in ((0, 0), (0, 1), (1, 0), (1, 1)):
            cell_r, cell_c = origin_r + dr, origin_c + dc
            inside = ((cell_r >= 0) & (cell_r < GRID_ROWS)
                      & (cell_c >= 0) & (cell_c < GRID_COLS))
            sampled = cell_map[batch_index, cell_r.clamp(0, GRID_ROWS - 1),
                               cell_c.clamp(0, GRID_COLS - 1)]
            weight = inside.to(cells.dtype) * has_cell.to(cells.dtype) * is_place
            window_cells.append(sampled * weight.unsqueeze(-1))
        tokens = tokens + self.window_token(torch.cat(window_cells, dim=-1))
        goal_logits = goal_touches = goal_completes = relief_goal = None
        if self.hierarchical:
            goal_logits, goal_vectors, _valid = self.goals(grid, cells, z)
            if goal_group is not None:
                index = torch.where(
                    goal_group >= 0, goal_group,
                    torch.full_like(goal_group, goal_vectors.shape[1] - 1),
                ).clamp(0, goal_vectors.shape[1] - 1)
                gathered_goal = goal_vectors.gather(
                    1, index[:, None, None].expand(-1, 1, goal_vectors.shape[-1])
                ).squeeze(1)
                # FiLM is trained by the low-level policy; the goal head itself
                # is trained only by its segment-return objective.
                gamma, beta = self.film(gathered_goal.detach()).chunk(2, dim=-1)
                tokens = tokens * (1.0 + gamma.unsqueeze(1)) + beta.unsqueeze(1)
                has_goal = (goal_group >= 0).unsqueeze(1)
                is_place = cand[..., 34]
                # A placement can touch the goal group through any cell of its
                # 2x2 anchor-shifted window, not only through the primary
                # target_id.  Use the grid group channel to detect every touch.
                anchor_idx = torch.round(cand[..., 7] * 3.0).long().clamp(0, 3)
                goal_match = goal_touch_flags(grid, target_rc, anchor_idx, goal_group)
                goal_touches = (
                    goal_match & has_goal & (is_place > 0.5)
                ).to(tokens.dtype)
                goal_completes = goal_touches * cand[..., 29]
                relief_goal = (goal_group < 0).to(tokens.dtype)
        within = self.within(tokens).squeeze(-1)
        # Candidate columns: 26 p_accept, 27 delta_completed, 29 completes_group,
        # 34 is_placement, 35 belt chainability, 36 complement availability,
        # 37 stranded-cell delta.  These learnable priors implement the
        # roadmap's afterstate imagination as an action prior; PPO can drive
        # them to zero.
        within = within + self.accept_prior * (cand[..., 26] - 0.5) * cand[..., 34]
        within = within + self.complete_prior * cand[..., 27] * cand[..., 34]
        within = within + self.group_prior * cand[..., 29] * cand[..., 34]
        within = within + self.chain_prior * cand[..., 35] * cand[..., 34]
        within = within + self.complement_prior * cand[..., 36] * cand[..., 34]
        within = within + self.strand_prior * cand[..., 37] * cand[..., 34]
        goal_token_bonus = cand[..., 34] * 0.0
        if goal_touches is not None:
            goal_token_bonus = (self.goal_touch_prior * goal_touches
                                + self.goal_complete_prior * goal_completes)
            within = within + goal_token_bonus
            # BELT_RELIEF mode favours dumping the leftmost belt piece before
            # the conveyor jams (also see the PICK_DUMP family bump below).
            relief_bonus = (self.goal_relief_prior * relief_goal[:, None]
                            * cand[..., 2] * cand[..., 21] * cand[..., 22])
            within = within + relief_bonus
        # The same afterstate prior must also raise the *family* logit; the
        # within-family logits alone cannot stop the actor from dumping every
        # belt piece when the PLACE/DUMP family head is still untrained.
        placement_bonus = (
            self.accept_prior * (cand[..., 26] - 0.5)
            + self.complete_prior * cand[..., 27]
            + self.group_prior * cand[..., 29]
            + self.chain_prior * cand[..., 35]
            + self.complement_prior * cand[..., 36]
            + self.strand_prior * cand[..., 37]
        ) * cand[..., 34] + goal_token_bonus
        placement_bonus = placement_bonus.masked_fill(~cand_mask.bool(), -1e9)
        family_bonus = placement_bonus.max(dim=1).values
        has_place = (cand[..., 34] > 0.5).any(dim=1)
        family_bonus = torch.where(has_place, family_bonus, torch.zeros_like(family_bonus))
        family_logits = []
        for f in range(N_FAMILIES):
            mask = (family == f) & cand_mask.bool()
            pooled = tokens.masked_fill(~mask.unsqueeze(-1), -1e9).max(dim=1).values
            present = mask.any(dim=1)
            logit = self.family[f](pooled).squeeze(-1)
            family_logits.append(logit.masked_fill(~present, -1e9))
        family_logits = torch.stack(family_logits, dim=-1)
        family_logits = family_logits.clone()
        family_logits[:, 0] = family_logits[:, 0] + family_bonus
        family_logits[:, 0] = family_logits[:, 0] + self.place_bias * has_place.to(dtype=family_logits.dtype)
        if relief_goal is not None:
            relief_family = self.goal_relief_prior * relief_goal
            family_logits[:, 1] = family_logits[:, 1] + relief_family
            family_logits[:, 2] = family_logits[:, 2] + relief_family
        value = self.value(z).squeeze(-1)
        advantage = self.advantage(tokens).squeeze(-1)
        advantage = advantage.masked_fill(~cand_mask.bool(), 0.0)
        denom = cand_mask.sum(dim=1, keepdim=True).clamp_min(1.0)
        centred = advantage - (advantage * cand_mask).sum(dim=1, keepdim=True) / denom
        q = value.unsqueeze(1) + centred
        aux = {
            "jam_logit": self.jam_head(h).squeeze(-1),
            "queued_logits": self.queued_head(h),
            "demand": torch.sigmoid(self.demand_head(h)),
        }
        return {
            "family_logits": family_logits,
            "within_logits": within,
            "value": value,
            "q": q,
            "belief": h,
            "state": z,
            "goal_logits": goal_logits,
            "aux": aux,
        }

    def goal_logits_from_state(self, grid: torch.Tensor, belt: torch.Tensor,
                               belt_mask: torch.Tensor, global_feat: torch.Tensor,
                               events: torch.Tensor, h0: torch.Tensor):
        """High-level goal logits ``(B, 7)`` and valid mask without candidates."""
        cells, grid_global = self.grid(grid)
        belief, _ = self.belief(belt, belt_mask, global_feat, events, h0)
        z = self.state(torch.cat((grid_global, belief), dim=-1))
        logits, _, valid = self.goals(grid, cells, z)
        return logits, valid

    def value_from_state(self, grid: torch.Tensor, belt: torch.Tensor,
                         belt_mask: torch.Tensor, global_feat: torch.Tensor,
                         events: torch.Tensor, h0: torch.Tensor) -> torch.Tensor:
        """Bootstrap value ``V(s)`` without enumerating candidates."""
        _, grid_global = self.grid(grid)
        belief, _ = self.belief(belt, belt_mask, global_feat, events, h0)
        z = self.state(torch.cat((grid_global, belief), dim=-1))
        return self.value(z).squeeze(-1)


def candidate_log_probs(family_logits: torch.Tensor, within_logits: torch.Tensor,
                        cand_mask: torch.Tensor, family: torch.Tensor) -> torch.Tensor:
    """Per-candidate ``log pi(a|s)`` under the family decomposition."""
    B, N = within_logits.shape
    masked = within_logits.masked_fill(~cand_mask.bool(), -1e9)
    fam_logp = torch.log_softmax(family_logits, dim=-1)
    result = torch.full_like(within_logits, -1e9)
    for f in range(N_FAMILIES):
        m = (family == f) & cand_mask.bool()
        if not m.any():
            continue
        logp = torch.log_softmax(masked.masked_fill(~m, -1e9), dim=-1)
        result = torch.where(m, logp, result)
    result = result + fam_logp.gather(1, family.clamp(0, N_FAMILIES - 1))
    return result


def policy_entropy(family_logits: torch.Tensor, within_logits: torch.Tensor,
                   cand_mask: torch.Tensor, family: torch.Tensor) -> torch.Tensor:
    fam_logp = torch.log_softmax(family_logits, dim=-1)
    fam_p = fam_logp.exp()
    entropy = -(fam_p * fam_logp).sum(dim=-1)
    masked = within_logits.masked_fill(~cand_mask.bool(), -1e9)
    for f in range(N_FAMILIES):
        m = (family == f) & cand_mask.bool()
        if not m.any():
            continue
        logp = torch.log_softmax(masked.masked_fill(~m, -1e9), dim=-1)
        p = logp.exp()
        within_h = -(p * logp).sum(dim=-1)
        entropy = entropy + (fam_p[:, f] * within_h)
    return entropy


def resolve_checkpoint_path(path: str | Path) -> Path:
    """Resolve a config checkpoint path against the process cwd and source tree.

    ``GrailConfig.mechanics_checkpoint`` defaults to a repository-relative path
    (``python/ai/models/_grail_r0/mechanics.pt``).  Training CLIs run from the
    repository root, but the live F12 bridge is launched with ``python/ai`` as
    its working directory, so the same config must also resolve against the
    source tree.  Absolute paths and existing cwd-relative paths are untouched.
    """
    candidate = Path(path)
    if candidate.is_absolute() or candidate.is_file():
        return candidate
    for base in (Path.cwd(), *Path(__file__).resolve().parents):
        resolved = base / candidate
        if resolved.is_file():
            return resolved
    return candidate


class MechanicsAdapter:
    """Frozen R0 local-physics model + dual-path candidate reducer."""

    def __init__(self, checkpoint: str | Path, device="cpu", k_place: int = 64,
                 beta_unc: float = 0.0, min_p_accept: float = 0.15,
                 allow_pick_only: bool = False):
        self.device = torch.device(device)
        payload = torch.load(resolve_checkpoint_path(checkpoint), map_location="cpu",
                             weights_only=False)
        self.model = LocalMechanicsNet()
        self.model.load_state_dict(payload["model"] if "model" in payload else payload)
        self.model.to(self.device).eval()
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)
        self.selector = DualPathCandidateSelector(k_place=k_place, beta_unc=beta_unc,
                                                  min_p_accept=min_p_accept,
                                                  allow_pick_only=allow_pick_only)

    @torch.no_grad()
    def afterstate(self, view: GridBoardView, placements, tracker=None, lane=0):
        if not placements:
            return None
        return predict_afterstate_features(view, placements, self.model,
                                           tracker=tracker, lane=lane,
                                           device=self.device)

    def select(self, state: VisibleState, candidates, tracker=None, lane=0,
               exploring=False, k_place: int | None = None):
        return self.selector.select(state, candidates, model=self.model,
                                    tracker=tracker, lane=lane, exploring=exploring,
                                    k_place=k_place, device=self.device)


__all__ = [
    "GrailConfig", "GrailActorCritic", "GroupGoalHead", "SpatialGridEncoder",
    "BeltBeliefEncoder", "MechanicsAdapter", "grail_potential", "grail_option_reward",
    "state_features", "event_features", "candidate_features", "goal_index",
    "group_progress", "goal_intrinsic_reward", "BELT_RELIEF", "GOAL_COUNT",
    "candidate_log_probs", "policy_entropy", "FAMILIES", "FAMILY_OF_KIND",
    "N_FAMILIES", "GRID_CHANNELS", "BELT_DIM", "GLOBAL_DIM", "CAND_DIM", "EVENT_DIM",
    "resolve_checkpoint_path",
]
