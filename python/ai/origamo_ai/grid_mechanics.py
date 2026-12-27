"""Stage R0 (GRAIL): grid-relational 2x2 footprint mechanics.

This module is the representation firewall of the GRAIL roadmap:

* :class:`GridBoardView` maps a public :class:`VisibleState` onto the exact
  14x9 playfield grid and extracts the anchor-shifted 2x2 window that the
  native placement query actually inspects.
* :class:`PhysicalRejectionTracker` remembers *physical* rejection keys
  ``(piece_type, final_orient, target_id, anchor, window_signature)``.  Because
  the board signature is part of the key, a board mutation automatically makes
  every stale entry unmatchable.
* :class:`LocalMechanicsNet` is the self-supervised local physics model
  ``M_psi``: it predicts placement acceptance and the post-placement state of
  all four window cells from discrete embeddings only.
* :class:`DualPathCandidateSelector` keeps every control action and reduces
  the (potentially huge) placement family to a scored Top-K set.

Everything here consumes only visible observations produced by the authentic
simulator.  No oracle, native validity probe, or hidden state is read.
"""
from __future__ import annotations

from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

import numpy as np
import torch
from torch import nn

from .candidate_options import CandidateKind, CandidateOption, VisibleState

GRID_COLS = 14
GRID_ROWS = 9
CELL_PIXELS = 32
GRID_ORIGIN_X = 14
GRID_ORIGIN_Y = 10

# Anchor -> window origin offset (in cells), matching cpp/game/puzzle_core.cpp
# (dx = {0, 32, 0, 32}, dy = {0, 0, 32, 32}) and
# cpp/simulator/simulation.cpp::semantic_step.
ANCHOR_DC = (0, 1, 0, 1)
ANCHOR_DR = (0, 0, 1, 1)

MISSING_KIND = 5  # embedding row reserved for "no active target"
MISSING_STATE = 6  # embedding row reserved for "no active target"
STATE_CLASSES = 6  # post-placement state labels are 0..5


def grid_col(x: float) -> int:
    """Column index of a visible pixel coordinate (round half up)."""
    return int(np.floor((float(x) - GRID_ORIGIN_X) / CELL_PIXELS + 0.5))


def grid_row(y: float) -> int:
    """Row index of a visible pixel coordinate (round half up)."""
    return int(np.floor((float(y) - GRID_ORIGIN_Y) / CELL_PIXELS + 0.5))


def subgrid_dx(x: float, col: int) -> float:
    """Sub-cell residual in [-1, 1] (0 when the target sits on the lattice)."""
    return (float(x) - (GRID_ORIGIN_X + CELL_PIXELS * int(col))) / (CELL_PIXELS / 2.0)


def subgrid_dy(y: float, row: int) -> float:
    return (float(y) - (GRID_ORIGIN_Y + CELL_PIXELS * int(row))) / (CELL_PIXELS / 2.0)


def anchor_origin(target_col: int, target_row: int, anchor: int) -> tuple[int, int]:
    """Top-left cell of the 2x2 window for a target/anchor pair."""
    if not 0 <= int(anchor) <= 3:
        raise ValueError("anchor must be in [0, 3]")
    return (
        int(target_col) - ANCHOR_DC[int(anchor)],
        int(target_row) - ANCHOR_DR[int(anchor)],
    )


def resolve_piece(state: VisibleState, candidate: CandidateOption) -> tuple[int, int]:
    """Return ``(piece_type, final_orientation)`` for a candidate.

    ``TRY_SELECTED`` rotates the held piece relative to its current
    orientation; ``TRY`` rotates the belt piece it picks up.  This is the
    canonicalisation that the old v1-v6 rejection mask got wrong.
    """
    if candidate.kind in (CandidateKind.TRY_SELECTED, CandidateKind.DUMP):
        piece_type = int(state.selected_type)
        base = int(state.selected_orientation)
    else:
        row = next((r for r in state.conveyor if int(r[0]) == candidate.piece_id), None)
        if row is None:
            raise KeyError(f"piece {candidate.piece_id} is not on the belt")
        piece_type = int(row[1])
        base = int(row[2])
    return piece_type, (base + int(candidate.rotation_delta)) % 4


class GridBoardView:
    """Static 14x9 mapping of the currently visible targets."""

    __slots__ = (
        "state", "_index", "target_ids", "cols", "rows", "kinds", "states",
        "groups", "group_size", "group_remaining", "dense_target", "dense_kind",
        "dense_state", "dense_group", "dense_x", "dense_y",
    )

    def __init__(self, state: VisibleState):
        self.state = state
        rows = [tuple(int(v) for v in r) for r in state.targets]
        self.target_ids = np.array([r[0] for r in rows], dtype=np.int64)
        self.cols = np.array([grid_col(r[1]) for r in rows], dtype=np.int64)
        self.rows = np.array([grid_row(r[2]) for r in rows], dtype=np.int64)
        self.kinds = np.array([r[3] for r in rows], dtype=np.int64)
        self.states = np.array([r[4] for r in rows], dtype=np.int64)
        self.groups = np.array([r[5] for r in rows], dtype=np.int64)
        self._index = {int(r[0]): i for i, r in enumerate(rows)}

        self.dense_target = np.full((GRID_ROWS, GRID_COLS), -1, dtype=np.int64)
        self.dense_kind = np.full((GRID_ROWS, GRID_COLS), -1, dtype=np.int64)
        self.dense_state = np.full((GRID_ROWS, GRID_COLS), 0, dtype=np.int64)
        self.dense_group = np.full((GRID_ROWS, GRID_COLS), -1, dtype=np.int64)
        self.dense_x = np.zeros((GRID_ROWS, GRID_COLS), dtype=np.float64)
        self.dense_y = np.zeros((GRID_ROWS, GRID_COLS), dtype=np.float64)
        for i, r in enumerate(rows):
            c, rr = int(self.cols[i]), int(self.rows[i])
            if not (0 <= c < GRID_COLS and 0 <= rr < GRID_ROWS):
                continue
            self.dense_target[rr, c] = int(r[0])
            self.dense_kind[rr, c] = int(r[3])
            self.dense_state[rr, c] = int(r[4])
            self.dense_group[rr, c] = int(r[5])
            self.dense_x[rr, c] = float(r[1])
            self.dense_y[rr, c] = float(r[2])

        self.group_size: dict[int, int] = {}
        self.group_remaining: dict[int, int] = {}
        for i, g in enumerate(self.groups):
            g = int(g)
            self.group_size[g] = self.group_size.get(g, 0) + 1
            if int(self.states[i]) != int(self.kinds[i]) + 1:
                self.group_remaining[g] = self.group_remaining.get(g, 0) + 1

    def __len__(self) -> int:
        return int(len(self.target_ids))

    def index(self, target_id: int) -> int:
        return self._index[int(target_id)]

    def window(self, target_id: int, anchor: int) -> tuple[tuple[int, int], ...]:
        """The four grid cells of ``W(target, anchor)`` in roadmap order."""
        i = self.index(target_id)
        c0, r0 = anchor_origin(int(self.cols[i]), int(self.rows[i]), anchor)
        return ((c0, r0), (c0 + 1, r0), (c0, r0 + 1), (c0 + 1, r0 + 1))

    # ------------------------------------------------------------------ batch
    def _gather(self, dense: np.ndarray, cs: np.ndarray, rs: np.ndarray,
                valid: np.ndarray, fill) -> np.ndarray:
        out = np.full(cs.shape, fill, dtype=dense.dtype)
        if valid.any():
            out[valid] = dense[rs[valid], cs[valid]]
        return out

    def window_features(self, target_ids, anchors) -> dict[str, np.ndarray]:
        """Vectorised feature batch for ``(target_id, anchor)`` pairs.

        Returns arrays of shape ``(N, 4)``.  Missing cells carry the dedicated
        "empty" embedding indices (``MISSING_KIND`` / ``MISSING_STATE``).
        """
        ids = np.atleast_1d(np.asarray(target_ids, dtype=np.int64))
        anchors = np.atleast_1d(np.asarray(anchors, dtype=np.int64))
        if ids.shape != anchors.shape:
            raise ValueError("target_ids and anchors must have the same shape")
        idx = np.array([self._index[int(v)] for v in ids], dtype=np.int64)
        c0 = self.cols[idx] - np.asarray(ANCHOR_DC, dtype=np.int64)[anchors]
        r0 = self.rows[idx] - np.asarray(ANCHOR_DR, dtype=np.int64)[anchors]
        cs = np.stack((c0, c0 + 1, c0, c0 + 1), axis=1)
        rs = np.stack((r0, r0, r0 + 1, r0 + 1), axis=1)
        valid = (cs >= 0) & (cs < GRID_COLS) & (rs >= 0) & (rs < GRID_ROWS)

        target = self._gather(self.dense_target, cs, rs, valid, -1)
        kind = self._gather(self.dense_kind, cs, rs, valid, -1)
        state = self._gather(self.dense_state, cs, rs, valid, 0)
        group = self._gather(self.dense_group, cs, rs, valid, -1)
        x = self._gather(self.dense_x, cs, rs, valid, np.nan)
        y = self._gather(self.dense_y, cs, rs, valid, np.nan)
        exists = valid & (target >= 0)

        kind_in = np.where(exists, kind, MISSING_KIND)
        state_in = np.where(exists, state, MISSING_STATE)
        complete = exists & (state == kind + 1)
        half = exists & (kind == 0) & (state >= 2) & (state <= 5)
        dx = np.where(exists, (x - (GRID_ORIGIN_X + CELL_PIXELS * cs)) / (CELL_PIXELS / 2.0), 0.0)
        dy = np.where(exists, (y - (GRID_ORIGIN_Y + CELL_PIXELS * rs)) / (CELL_PIXELS / 2.0), 0.0)
        return {
            "exists": exists.astype(np.float32),
            "kind": kind_in.astype(np.int64),
            "state": state_in.astype(np.int64),
            "group": np.where(exists, group, -1).astype(np.int64),
            "target_id": np.where(exists, target, -1).astype(np.int64),
            "dx": dx.astype(np.float32),
            "dy": dy.astype(np.float32),
            "is_complete": complete.astype(np.float32),
            "is_half_square": half.astype(np.float32),
            "signature_kind": np.where(exists, kind, -1).astype(np.int64),
            "signature_state": np.where(exists, state, -1).astype(np.int64),
        }

    def signature(self, target_id: int, anchor: int) -> tuple[tuple[int, int], ...]:
        """Observable 2x2 state tuple; ``(-1, -1)`` marks a missing cell."""
        i = self.index(target_id)
        c0, r0 = anchor_origin(int(self.cols[i]), int(self.rows[i]), anchor)
        result = []
        for c, r in ((c0, r0), (c0 + 1, r0), (c0, r0 + 1), (c0 + 1, r0 + 1)):
            if 0 <= c < GRID_COLS and 0 <= r < GRID_ROWS and self.dense_target[r, c] >= 0:
                result.append((int(self.dense_kind[r, c]), int(self.dense_state[r, c])))
            else:
                result.append((-1, -1))
        return tuple(result)

    def physical_key(self, piece_type: int, final_orient: int, target_id: int,
                     anchor: int) -> tuple:
        """Exact observable key of one physical placement attempt."""
        return (
            int(piece_type),
            int(final_orient) % 4,
            int(target_id),
            int(anchor),
            self.signature(target_id, anchor),
        )

    def key_for(self, state: VisibleState, candidate: CandidateOption) -> tuple:
        piece_type, orient = resolve_piece(state, candidate)
        return self.physical_key(piece_type, orient, candidate.target_id, candidate.anchor)


class PhysicalRejectionTracker:
    """Per-lane memory of physically rejected placements.

    Keys embed the board signature, so an entry stops matching as soon as any
    cell of its 2x2 window changes state.  A new piece therefore cannot be
    poisoned by a rejection recorded for an older, different piece.
    """

    def __init__(self, lanes: int = 1, max_keys: int = 4096):
        if lanes < 1:
            raise ValueError("lanes must be positive")
        self.lanes = int(lanes)
        self.max_keys = int(max_keys)
        self._rejected: list[OrderedDict] = [OrderedDict() for _ in range(self.lanes)]
        self._attempts: list[defaultdict] = [defaultdict(int) for _ in range(self.lanes)]
        self._rejections: list[defaultdict] = [defaultdict(int) for _ in range(self.lanes)]

    def _lane(self, lane: int) -> int:
        lane = int(lane)
        if not 0 <= lane < self.lanes:
            raise IndexError("lane out of range")
        return lane

    def reset(self, lane: int | None = None) -> None:
        """Reset one lane (or all lanes) at episode start."""
        if lane is None:
            self._rejected = [OrderedDict() for _ in range(self.lanes)]
            self._attempts = [defaultdict(int) for _ in range(self.lanes)]
            self._rejections = [defaultdict(int) for _ in range(self.lanes)]
            return
        i = self._lane(lane)
        self._rejected[i].clear()
        self._attempts[i].clear()
        self._rejections[i].clear()

    def record(self, lane: int, key: tuple, rejected: bool) -> None:
        i = self._lane(lane)
        self._attempts[i][key] += 1
        if rejected:
            self._rejections[i][key] += 1
            self._rejected[i][key] = None
            self._rejected[i].move_to_end(key)
            while len(self._rejected[i]) > self.max_keys:
                self._rejected[i].popitem(last=False)

    def is_rejected(self, lane: int, key: tuple) -> bool:
        i = self._lane(lane)
        return key in self._rejected[i]

    def observed(self, lane: int, key: tuple) -> int:
        i = self._lane(lane)
        return int(self._attempts[i].get(key, 0))

    def rejection_rate(self, lane: int, key: tuple) -> float:
        """Empirical rejection rate for a key (0.0 when never attempted)."""
        i = self._lane(lane)
        attempts = int(self._attempts[i].get(key, 0))
        if attempts == 0:
            return 0.0
        return float(self._rejections[i].get(key, 0)) / attempts

    def __len__(self) -> int:
        return sum(len(d) for d in self._rejected)


class _ResidualBlock(nn.Module):
    def __init__(self, hidden: int):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Linear(hidden, hidden),
            nn.LayerNorm(hidden),
            nn.SiLU(),
            nn.Linear(hidden, hidden),
            nn.LayerNorm(hidden),
        )
        self.act = nn.SiLU()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.act(x + self.layers(x))


@dataclass
class MechanicsPrediction:
    acc_logit: torch.Tensor
    next_state_logits: torch.Tensor
    code_logits: torch.Tensor | None = None

    def p_accept(self) -> torch.Tensor:
        return torch.sigmoid(self.acc_logit)

    def next_state_probs(self) -> torch.Tensor:
        return torch.softmax(self.next_state_logits, dim=-1)


class LocalMechanicsNet(nn.Module):
    """Self-supervised 2x2 placement mechanics model ``M_psi``.

    Inputs are discrete embeddings of ``(piece_type, final_orient, anchor)``
    plus four cells of the anchor-shifted window.  Outputs are the acceptance
    logit and the post-placement state distribution of each window cell.

    Two variants share the same public contract:

    ``variant="factorized"`` (default, R0 winner)
        A learned ``(piece_type, orient, anchor, slot) -> code`` table plus a
        *shared* per-slot compatibility network.  Acceptance is the sum of the
        four per-slot log-odds, which encodes the native rule's conjunction
        structure.  This is what lets the model generalise from three sparse
        Tier-1 levels to dense unseen boards; the flat variant memorises.

    ``variant="flat"``
        The original roadmap sketch: one 120-dim residual MLP over the four
        concatenated cells.  Kept for ablation and regression tests.
    """

    CELL_DIM = 22  # exists(1) + kind(8) + state(8) + complete(1) + half(1) + dx + dy + rej_rate
    INPUT_DIM = 16 + 8 + 8 + 4 * CELL_DIM

    def __init__(self, hidden: int = 128, piece_dim: int = 16,
                 orient_dim: int = 8, anchor_dim: int = 8,
                 kind_dim: int = 8, state_dim: int = 8, blocks: int = 3,
                 variant: str = "factorized", slot_dim: int = 8, code_dim: int = 6):
        super().__init__()
        if variant not in ("factorized", "flat"):
            raise ValueError("variant must be 'factorized' or 'flat'")
        self.variant = variant
        self.hidden = int(hidden)
        self.piece_type_emb = nn.Embedding(7, piece_dim)
        self.orient_emb = nn.Embedding(4, orient_dim)
        self.anchor_emb = nn.Embedding(4, anchor_dim)
        self.kind_emb = nn.Embedding(6, kind_dim)
        self.state_emb = nn.Embedding(7, state_dim)
        if variant == "flat":
            self.input_proj = nn.Sequential(
                nn.Linear(self.INPUT_DIM, hidden),
                nn.LayerNorm(hidden),
                nn.SiLU(),
            )
            self.blocks = nn.Sequential(*[_ResidualBlock(hidden) for _ in range(int(blocks))])
            self.acc_head = nn.Linear(hidden, 1)
            self.next_state_head = nn.Linear(hidden, 4 * STATE_CLASSES)
        else:
            # Learned local query table: which code (0=suppressed..5) each slot
            # of a (piece_type, orientation) placement asks for.  Anchor is NOT
            # an index: it only shifts which window cell lands in which slot.
            # The table is initialised blind (no kActionTable access) and
            # identified only from executed transitions; the +1 prior on class 0
            # reflects that unqueried slots are the majority.
            self.code_table = nn.Parameter(torch.zeros(7, 4, 4, code_dim))
            nn.init.normal_(self.code_table, std=0.02)
            with torch.no_grad():
                self.code_table[..., 0] += 1.0
            self.slot_emb = nn.Embedding(4, slot_dim)
            token_dim = self.CELL_DIM + code_dim + slot_dim
            self.compat = nn.Sequential(
                nn.Linear(token_dim, hidden), nn.LayerNorm(hidden), nn.SiLU(),
                nn.Linear(hidden, hidden), nn.LayerNorm(hidden), nn.SiLU(),
                nn.Linear(hidden, 1),
            )
            self.next_state_head = nn.Sequential(
                nn.Linear(token_dim + 2, hidden), nn.LayerNorm(hidden), nn.SiLU(),
                nn.Linear(hidden, STATE_CLASSES),
            )

    def cell_features(self, exists: torch.Tensor, kind: torch.Tensor, state: torch.Tensor,
                      dx: torch.Tensor, dy: torch.Tensor,
                      rejection_rate: torch.Tensor) -> torch.Tensor:
        exists_f = exists.to(dtype=torch.float32)
        kind_l = kind.to(dtype=torch.long).clamp(0, 5)
        state_l = state.to(dtype=torch.long).clamp(0, 6)
        present = exists_f > 0.5
        complete = (present & (state_l == kind_l + 1)).to(dtype=torch.float32)
        half = (present & (kind_l == 0) & (state_l >= 2) & (state_l <= 5)).to(dtype=torch.float32)
        return torch.cat((
            exists_f.unsqueeze(-1),
            self.kind_emb(kind_l),
            self.state_emb(state_l),
            complete.unsqueeze(-1),
            half.unsqueeze(-1),
            dx.unsqueeze(-1),
            dy.unsqueeze(-1),
            rejection_rate.unsqueeze(-1),
        ), dim=-1)

    def _flat_forward(self, cells: torch.Tensor, piece_type: torch.Tensor,
                      final_orient: torch.Tensor, anchor: torch.Tensor) -> MechanicsPrediction:
        flat = torch.cat((
            self.piece_type_emb(piece_type.to(dtype=torch.long).clamp(0, 6)),
            self.orient_emb(final_orient.to(dtype=torch.long) % 4),
            self.anchor_emb(anchor.to(dtype=torch.long).clamp(0, 3)),
            cells.flatten(1),
        ), dim=-1)
        hidden = self.blocks(self.input_proj(flat))
        return MechanicsPrediction(
            acc_logit=self.acc_head(hidden).squeeze(-1),
            next_state_logits=self.next_state_head(hidden).view(-1, 4, STATE_CLASSES),
        )

    def _factorized_forward(self, cells: torch.Tensor, piece_type: torch.Tensor,
                            final_orient: torch.Tensor, anchor: torch.Tensor) -> MechanicsPrediction:
        batch = cells.shape[0]
        pt = piece_type.to(dtype=torch.long).clamp(0, 6).view(batch, 1)
        orient = (final_orient.to(dtype=torch.long) % 4).view(batch, 1)
        code_logits = self.code_table[pt, orient].squeeze(1)  # (B, 4 slots, 6 codes)
        soft = torch.softmax(code_logits, dim=-1)
        hard = torch.zeros_like(soft).scatter_(-1, soft.argmax(dim=-1, keepdim=True), 1.0)
        # Straight-through crisp code: the compatibility head sees one code
        # while the table still receives gradients from the auxiliary code loss.
        code_probs = hard + soft - soft.detach()
        slots = torch.arange(4, device=cells.device).view(1, 4).expand(batch, 4)
        slot = self.slot_emb(slots)
        tokens = torch.cat((cells, code_probs, slot), dim=-1)
        per_slot_logit = self.compat(tokens).squeeze(-1)  # (B, 4)
        per_slot_prob = torch.sigmoid(per_slot_logit)
        # Hard-AND surrogate: every queried slot must match.  A product (rather
        # than a sum of log-odds) prevents three permissive slots from
        # out-voting one incompatible slot.
        accept_prob = per_slot_prob.prod(dim=-1).clamp(1e-6, 1 - 1e-6)
        acc_logit = torch.log(accept_prob) - torch.log1p(-accept_prob)
        # The whole placement is all-or-nothing: the native engine mutates no
        # cell when any queried slot rejects.  Feed the global acceptance
        # probability to the state head so rejections stay identity maps.
        state_tokens = torch.cat((tokens, per_slot_prob.unsqueeze(-1),
                                  accept_prob.unsqueeze(-1).unsqueeze(-1).expand(-1, 4, 1)), dim=-1)
        logits = self.next_state_head(state_tokens)  # (B, 4, 6)
        return MechanicsPrediction(
            acc_logit=acc_logit,
            next_state_logits=logits,
            code_logits=code_logits,
        )

    def forward(self, piece_type: torch.Tensor, final_orient: torch.Tensor,
                anchor: torch.Tensor, exists: torch.Tensor, kind: torch.Tensor,
                state: torch.Tensor, dx: torch.Tensor, dy: torch.Tensor,
                rejection_rate: torch.Tensor) -> MechanicsPrediction:
        cells = self.cell_features(exists, kind, state, dx, dy, rejection_rate)
        if self.variant == "flat":
            return self._flat_forward(cells, piece_type, final_orient, anchor)
        return self._factorized_forward(cells, piece_type, final_orient, anchor)

    # --------------------------------------------------------------- helpers
    def forward_state(self, view: GridBoardView, candidates: Sequence[CandidateOption],
                      tracker: PhysicalRejectionTracker | None = None,
                      lane: int = 0, device: torch.device | str | None = None
                      ) -> tuple[MechanicsPrediction, dict[str, torch.Tensor]]:
        """Vectorised scoring of placement candidates for one visible state."""
        if not candidates:
            raise ValueError("at least one candidate is required")
        device = torch.device(device) if device is not None else next(self.parameters()).device
        batch = view.window_features(
            [c.target_id for c in candidates],
            [c.anchor for c in candidates],
        )
        resolved = [resolve_piece(view.state, c) for c in candidates]
        pieces = torch.tensor([p for p, _ in resolved], dtype=torch.long, device=device)
        orients = torch.tensor([o for _, o in resolved], dtype=torch.long, device=device)
        anchors = torch.tensor([c.anchor for c in candidates], dtype=torch.long, device=device)
        rejection = np.zeros((len(candidates), 4), dtype=np.float32)
        if tracker is not None:
            for i, c in enumerate(candidates):
                key = view.physical_key(int(pieces[i]), int(orients[i]), c.target_id, c.anchor)
                rejection[i, :] = tracker.rejection_rate(lane, key)
        tensors = {
            "exists": torch.tensor(batch["exists"], device=device),
            "kind": torch.tensor(batch["kind"], dtype=torch.long, device=device),
            "state": torch.tensor(batch["state"], dtype=torch.long, device=device),
            "dx": torch.tensor(batch["dx"], device=device),
            "dy": torch.tensor(batch["dy"], device=device),
            "rejection_rate": torch.tensor(rejection, device=device),
        }
        prediction = self(pieces, orients, anchors, **tensors)
        return prediction, tensors


def _group_afterstate(view: GridBoardView, features: Mapping[str, np.ndarray],
                      probs: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Group-completion, group-fraction and isolation features.

    ``probs`` is ``(N, 4, 6)`` post-placement state probabilities.
    """
    exists = features["exists"] > 0.5
    kind = features["kind"]
    state = features["state"]
    group = features["group"]
    n = probs.shape[0]
    complete_before = exists & (state == kind + 1)
    p_complete = np.zeros((n, 4), dtype=np.float64)
    for j in range(4):
        classes = np.arange(STATE_CLASSES)[None, :]
        p_complete[:, j] = np.where(
            exists[:, j],
            (probs[:, j, :] * (classes == (kind[:, j] + 1)[:, None])).sum(axis=1),
            0.0,
        )
    delta_completed = (p_complete - complete_before).sum(axis=1)

    p_state_1 = probs[:, :, 1]
    p_half = probs[:, :, 2:6].sum(axis=2)
    half_before = exists & (kind == 0) & (state >= 2) & (state <= 5)
    empty_square = exists & (kind == 0) & (state == 0)
    delta_half = (half_before * p_state_1).sum(axis=1) - (empty_square * p_half).sum(axis=1)

    completes = np.zeros(n, dtype=np.float64)
    frac_after = np.zeros(n, dtype=np.float64)
    for b in range(n):
        touched = sorted({int(g) for g in group[b] if g >= 0})
        for g in touched:
            remaining = int(view.group_remaining.get(g, 0))
            size = int(view.group_size.get(g, 0))
            if remaining <= 0 or size <= 0:
                continue
            cells = exists[b] & (group[b] == g) & ~complete_before[b]
            count = int(cells.sum())
            if count == 0:
                continue
            if count == remaining:
                completes[b] = max(completes[b], float(np.prod(p_complete[b][cells])))
            before = (size - remaining) / size
            delta = float(p_complete[b][cells].sum()) / size
            frac_after[b] = max(frac_after[b], before + delta)

    # Isolation: a neighbour becomes an isolated incomplete singleton when all
    # of its incomplete orthogonal neighbours are window cells that complete.
    delta_isolated = np.zeros(n, dtype=np.float64)
    for b in range(n):
        window = {}
        for j in range(4):
            if exists[b, j]:
                tid = int(features["target_id"][b, j])
                i = view.index(tid)
                window[(int(view.cols[i]), int(view.rows[i]))] = (j, int(tid))
        neighbours = set()
        for c, r in window:
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                pos = (c + dc, r + dr)
                if pos not in window and 0 <= pos[0] < GRID_COLS and 0 <= pos[1] < GRID_ROWS:
                    tid = int(view.dense_target[pos[1], pos[0]])
                    if tid >= 0:
                        neighbours.add(pos)
        for c, r in neighbours:
            tid = int(view.dense_target[r, c])
            i = view.index(tid)
            if int(view.states[i]) == int(view.kinds[i]) + 1:
                continue
            incomplete_neighbours = []
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                pos = (c + dc, r + dr)
                if pos in window:
                    j = window[pos][0]
                    if not complete_before[b, j]:
                        incomplete_neighbours.append(j)
                else:
                    other = int(view.dense_target[pos[1], pos[0]]) if 0 <= pos[0] < GRID_COLS and 0 <= pos[1] < GRID_ROWS else -1
                    if other >= 0:
                        k = view.index(other)
                        if int(view.states[k]) != int(view.kinds[k]) + 1:
                            incomplete_neighbours.append(-1)
            if incomplete_neighbours and all(j >= 0 for j in incomplete_neighbours):
                p_incomplete = 1.0
                if (c, r) in window:
                    p_incomplete = 1.0 - p_complete[b, window[(c, r)][0]]
                delta_isolated[b] += p_incomplete * float(np.prod([p_complete[b, j] for j in incomplete_neighbours]))
    return completes, frac_after, delta_isolated


def _stranded_cell_delta(view: GridBoardView, features: dict, coords, p_complete,
                         post_state: np.ndarray) -> np.ndarray:
    """Expected change in "hard cells with no incomplete target neighbour".

    A completed neighbour makes a triangle/half-square cell unreachable by the
    multi-cell piece types that dominate the belt, so this is the domino-lockout
    signal the R1 actor was missing.  Positive values mean the placement strands
    more cells.
    """
    n = p_complete.shape[0]
    exists = features["exists"] > 0.5
    kind = features["kind"]
    state = features["state"]
    delta = np.zeros(n, dtype=np.float64)
    for b in range(n):
        coord_to_slot = {tuple(coords[b][j]): j for j in range(4) if exists[b, j]}
        after_stranded = 0.0
        before_stranded = 0.0
        for j in range(4):
            if not exists[b, j]:
                continue
            c, r = int(coords[b][j][0]), int(coords[b][j][1])
            k = int(kind[b, j])
            st = int(state[b, j])
            hard_after = (k == 0 and int(post_state[b, j]) in (2, 3, 4, 5)) or (1 <= k <= 4)
            hard_before = (k == 0 and 2 <= st <= 5) or (1 <= k <= 4)
            if not (hard_after or hard_before):
                continue
            neighbours = []
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                pos = (c + dc, r + dr)
                if pos in coord_to_slot:
                    jn = coord_to_slot[pos]
                    if exists[b, jn]:
                        neighbours.append(float(p_complete[b, jn]))
                elif 0 <= pos[0] < GRID_COLS and 0 <= pos[1] < GRID_ROWS:
                    tid = int(view.dense_target[pos[1], pos[0]])
                    if tid >= 0:
                        idx = view.index(tid)
                        neighbours.append(
                            1.0 if int(view.states[idx]) == int(view.kinds[idx]) + 1 else 0.0)
            if not neighbours:
                continue
            p_all_after = float(np.prod(neighbours))
            if hard_after:
                after_stranded += (1.0 - float(p_complete[b, j])) * p_all_after
            if hard_before and st != k + 1:
                before_stranded += p_all_after
        delta[b] = after_stranded - before_stranded
    return delta.astype(np.float32)


def _required_codes(kind: int, state: int, complement: Mapping[int, int]) -> set[int]:
    """Codes that an incomplete target cell can still accept."""
    if state == kind + 1:
        return set()
    if kind == 0:
        if state in complement:
            return { int(complement[state]) }
        if state == 0:
            return {1, 2, 3, 4, 5}
        return set()
    if 1 <= kind <= 4 and state < kind + 1:
        return {kind + 1}
    return set()


def piece_demand(view: GridBoardView, model) -> np.ndarray:
    """Normalised 7-vector of piece-type demand still needed by the board.

    The mapping from target cell to acceptable *codes* comes from the frozen
    self-supervised ``M_psi`` code table (never the native action table), and
    the inverse code -> piece-type map is derived from that same table.
    """
    table = getattr(model, "code_table", None)
    if table is not None:
        code_map = table.argmax(-1).detach().cpu().numpy()
        type_codes = []
        for t in range(7):
            codes = {int(code_map[t, o, s]) for o in range(4) for s in range(4)}
            codes.discard(0)
            type_codes.append(codes)
    else:
        type_codes = [set(range(1, 6)) for _ in range(7)]
    complement = {2: 4, 3: 5, 4: 2, 5: 3}
    demand = np.zeros(7, dtype=np.float32)
    for i in range(len(view)):
        needed = _required_codes(int(view.kinds[i]), int(view.states[i]), complement)
        if not needed:
            continue
        for t in range(7):
            if type_codes[t] & needed:
                demand[t] += 1.0
    peak = float(demand.max()) if demand.size else 0.0
    if peak > 0:
        demand /= peak
    return demand


def predict_afterstate_features(view: GridBoardView, candidates: Sequence[CandidateOption],
                                model: LocalMechanicsNet,
                                tracker: PhysicalRejectionTracker | None = None,
                                lane: int = 0,
                                device: torch.device | str | None = None
                                ) -> dict[str, np.ndarray]:
    """Predicted afterstate features for every placement candidate.

    These are the features the strategic actor sees *before* acting: expected
    completed cells, half-square pairing, group completion (the 10-piece belt
    retirement trigger), group fraction, isolated singletons, plus the R1.1
    two-step signals (belt chainability, complement availability, lockout).
    """
    with torch.no_grad():
        prediction, _ = model.forward_state(view, candidates, tracker=tracker,
                                            lane=lane, device=device)
        probs = prediction.next_state_probs().detach().cpu().numpy()
        p_accept = prediction.p_accept().detach().cpu().numpy()
    features = view.window_features(
        [c.target_id for c in candidates],
        [c.anchor for c in candidates],
    )
    completes, frac_after, isolated = _group_afterstate(view, features, probs)
    exists = features["exists"] > 0.5
    kind = features["kind"]
    state = features["state"]
    complete_before = exists & (state == kind + 1)
    p_complete = np.zeros_like(probs[:, :, 0])
    classes = np.arange(STATE_CLASSES)[None, :]
    for j in range(4):
        p_complete[:, j] = np.where(
            exists[:, j],
            (probs[:, j, :] * (classes == (kind[:, j] + 1)[:, None])).sum(axis=1),
            0.0,
        )
    half_before = exists & (kind == 0) & (state >= 2) & (state <= 5)
    empty_square = exists & (kind == 0) & (state == 0)
    delta_half = (half_before * probs[:, :, 1]).sum(axis=1) - (empty_square * probs[:, :, 2:6].sum(axis=2)).sum(axis=1)

    post_state = probs.argmax(axis=-1)
    coords = [view.window(int(c.target_id), int(c.anchor)) for c in candidates]
    stranded = _stranded_cell_delta(view, features, coords, p_complete, post_state)

    # Code compatibility table learned by M_psi (never read from the native
    # action table).  Flat-variant models have no table, so treat all codes as
    # possible rather than inventing a signal.
    table = getattr(model, "code_table", None)
    if table is not None:
        code_map = table.argmax(-1).detach().cpu().numpy()
        type_codes = [set(int(code_map[t, o, s]) for o in range(4) for s in range(4))
                      for t in range(7)]
        for codes in type_codes:
            codes.discard(0)
    else:
        type_codes = [set(range(1, 6)) for _ in range(7)]
    complement = {2: 4, 3: 5, 4: 2, 5: 3}

    belt = [(int(r[0]), int(r[1])) for r in view.state.conveyor if float(r[3]) < 640.0]
    n = len(candidates)
    chainable = np.zeros(n, dtype=np.float32)
    complement_ok = np.zeros(n, dtype=np.float32)
    for b, cand in enumerate(candidates):
        if cand.kind == CandidateKind.TRY:
            available = [t for pid, t in belt if pid != int(cand.piece_id)]
        else:
            available = [t for _pid, t in belt]
        available_types = sorted(set(available))
        available_codes: set[int] = set()
        for t in available_types:
            available_codes |= type_codes[t]
        window_needed_codes: set[int] = set()
        for j in range(4):
            if exists[b, j]:
                window_needed_codes |= _required_codes(
                    int(kind[b, j]), int(post_state[b, j]), complement)
        if not window_needed_codes:
            # If all 4 window cells are now complete, check remaining incomplete
            # board cells outside the window so chainability reflects whether
            # remaining belt pieces can continue playing on the board.
            win_tids = {int(features["target_id"][b, j]) for j in range(4) if exists[b, j]}
            for idx_t, tid in enumerate(view.target_ids):
                if int(tid) not in win_tids:
                    window_needed_codes |= _required_codes(
                        int(view.kinds[idx_t]), int(view.states[idx_t]), complement)
        chain_types = {t for t in available_types
                       if bool(type_codes[t] & window_needed_codes)}
        chainable[b] = len(chain_types) / 7.0
        needed = []
        for j in range(4):
            if not exists[b, j] or int(kind[b, j]) != 0:
                continue
            ps = int(post_state[b, j])
            if ps in complement and ps != int(state[b, j]):
                needed.append(complement[ps])
        if needed:
            complement_ok[b] = 1.0 if all(code in available_codes for code in needed) else -1.0

    return {
        "p_accept": p_accept.astype(np.float32),
        "delta_completed": (p_complete - complete_before).sum(axis=1).astype(np.float32),
        "delta_half_square": delta_half.astype(np.float32),
        "completes_group": completes.astype(np.float32),
        "group_frac_after": frac_after.astype(np.float32),
        "delta_isolated": isolated.astype(np.float32),
        "belt_chainable_after": chainable,
        "complement_available": complement_ok,
        "stranded_delta": stranded,
        "next_state_probs": probs.astype(np.float32),
    }


@dataclass(frozen=True)
class CandidateSelection:
    control: tuple[CandidateOption, ...]
    placements: tuple[CandidateOption, ...]
    scores: np.ndarray
    info: dict

    @property
    def candidates(self) -> tuple[CandidateOption, ...]:
        return self.control + self.placements


class DualPathCandidateSelector:
    """Control actions are never pruned; placements are deduplicated and Top-K.

    ``min_p_accept`` is the calibrated-physics cutoff used when a mechanics
    model is supplied.  Without it the selector happily returns 64 placements
    whose predicted acceptance is ~0, so a held piece with no physically valid
    placement traps the agent in a long rejection loop instead of forcing
    DUMP/WAIT.  Known-rejected tracker keys are always dropped (even during
    exploration) because a rejected physical attempt is deterministic.
    """

    def __init__(self, k_place: int = 64, beta_unc: float = 1.0,
                 control_pieces_per_type: int = 2, min_p_accept: float = 0.0,
                 allow_pick_only: bool = True):
        if k_place < 1:
            raise ValueError("k_place must be positive")
        self.k_place = int(k_place)
        self.beta_unc = float(beta_unc)
        self.control_pieces_per_type = int(control_pieces_per_type)
        self.min_p_accept = float(min_p_accept)
        self.allow_pick_only = bool(allow_pick_only)

    @staticmethod
    def _split(candidates: Sequence[CandidateOption]):
        control = [c for c in candidates
                   if c.kind in (CandidateKind.WAIT, CandidateKind.DUMP,
                                 CandidateKind.PICK_ONLY, CandidateKind.PICK_DUMP)]
        placements = [c for c in candidates
                      if c.kind in (CandidateKind.TRY, CandidateKind.TRY_SELECTED)]
        return control, placements

    def _control_set(self, state: VisibleState,
                     control: Sequence[CandidateOption]) -> list[CandidateOption]:
        kept: list[CandidateOption] = []
        dump_free = not bool(state.dump)
        # Only on-screen belt pieces (x < 640) have a valid clickable pickup point.
        belt = {int(r[0]): (int(r[1]), int(r[3]))
                for r in state.conveyor if float(r[3]) < 640.0}
        for c in control:
            if c.kind == CandidateKind.WAIT:
                kept.append(c)
            elif c.kind == CandidateKind.DUMP:
                if state.selected_active and dump_free:
                    kept.append(c)
        by_type: dict[int, list[int]] = defaultdict(list)
        for piece_id, (ptype, x) in belt.items():
            by_type[ptype].append(piece_id)
        chosen: set[int] = set()
        for ptype, ids in by_type.items():
            ids.sort(key=lambda pid: belt[pid][1])
            for pid in ids[: self.control_pieces_per_type]:
                chosen.add(pid)
        for c in control:
            if c.piece_id not in chosen:
                continue
            if c.kind == CandidateKind.PICK_DUMP and dump_free:
                kept.append(c)
            elif c.kind == CandidateKind.PICK_ONLY and self.allow_pick_only:
                kept.append(c)
        order = {int(kind): i for i, kind in enumerate((CandidateKind.WAIT, CandidateKind.DUMP,
                                                        CandidateKind.PICK_ONLY,
                                                        CandidateKind.PICK_DUMP))}
        kept.sort(key=lambda c: (order[int(c.kind)], c.piece_id, c.duration))
        return kept

    def _canonical_placements(self, state: VisibleState,
                              placements: Sequence[CandidateOption]
                              ) -> list[CandidateOption]:
        """Collapse equivalent belt pieces and drop known-rejected physics."""
        pieces = {int(r[0]): (int(r[1]), int(r[2]), float(r[3]))
                  for r in state.conveyor if float(r[3]) < 640.0}
        groups: dict[tuple, list[tuple[CandidateOption, float]]] = defaultdict(list)
        for c in placements:
            if c.kind == CandidateKind.TRY_SELECTED:
                ptype, base, x = int(state.selected_type), int(state.selected_orientation), 0.0
            else:
                if int(c.piece_id) not in pieces:
                    continue
                ptype, base, x = pieces[int(c.piece_id)]
            orient = (base + int(c.rotation_delta)) % 4
            groups[(ptype, orient, c.target_id, c.anchor)].append((c, x))
        kept: list[CandidateOption] = []
        for (_ptype, _orient, _target, _anchor), entries in groups.items():
            if len(entries) == 1:
                kept.append(entries[0][0])
                continue
            entries.sort(key=lambda item: (item[1], item[0].piece_id))
            kept.append(entries[0][0])
            if entries[-1][1] > 550 and entries[-1][0] is not entries[0][0]:
                kept.append(entries[-1][0])
        return kept

    def select(self, state: VisibleState, candidates: Sequence[CandidateOption],
               model: LocalMechanicsNet | None = None,
               tracker: PhysicalRejectionTracker | None = None,
               lane: int = 0, exploring: bool = False,
               k_place: int | None = None,
               scorer=None,
               device: torch.device | str | None = None) -> CandidateSelection:
        control, placements = self._split(candidates)
        control_kept = self._control_set(state, control)

        view = GridBoardView(state)
        canonical = self._canonical_placements(state, placements)
        keys = None
        if tracker is not None:
            # A rejected physical attempt is deterministic: never retry it,
            # even during exploratory rollouts.  This is what stops the
            # 160-combination rejection loops seen in the R1 traces.
            keys = [view.key_for(state, c) for c in canonical]
            canonical_and_keys = [(c, k) for c, k in zip(canonical, keys)
                                  if not tracker.is_rejected(lane, k)]
            canonical = [c for c, _ in canonical_and_keys]
            keys = [k for _, k in canonical_and_keys]

        cap = self.k_place if k_place is None else int(k_place)
        if not canonical:
            return CandidateSelection(tuple(control_kept), (), np.zeros(0, dtype=np.float32),
                                      {"pruned_rejected": True})

        if scorer is not None:
            p_accept = np.asarray(scorer(state, canonical), dtype=np.float32)
        elif model is not None:
            with torch.no_grad():
                prediction, _ = model.forward_state(view, canonical, tracker=tracker,
                                                    lane=lane, device=device)
                p_accept = prediction.p_accept().detach().cpu().numpy().astype(np.float32)
        else:
            p_accept = np.full(len(canonical), 0.5, dtype=np.float32)

        # Calibrated physics cutoff.  Only applies to the learned model: an
        # arbitrary scorer may intentionally return out-of-range utilities.
        if model is not None and self.min_p_accept > 0.0:
            above = p_accept >= self.min_p_accept
            if above.any():
                canonical = [c for c, ok in zip(canonical, above) if ok]
                p_accept = p_accept[above]
                if keys is not None:
                    keys = [k for k, ok in zip(keys, above) if ok]
            else:
                if not exploring:
                    return CandidateSelection(
                        tuple(control_kept), (), np.zeros(0, dtype=np.float32),
                        {"pruned_physics": True, "n_placements": len(canonical)})
                # Exploration still needs *some* placements; keep the most
                # plausible few so the model can learn from their outcomes.
                keep = np.argsort(-p_accept, kind="stable")[: min(4, len(canonical))]
                canonical = [canonical[int(i)] for i in keep]
                p_accept = p_accept[keep]
                if keys is not None:
                    keys = [keys[int(i)] for i in keep]

        if tracker is not None and self.beta_unc > 0:
            if keys is None:
                keys = [view.key_for(state, c) for c in canonical]
            uncertainty = np.array([
                1.0 / np.sqrt(1.0 + tracker.observed(lane, key)) for key in keys
            ], dtype=np.float32)
        else:
            uncertainty = np.ones(len(canonical), dtype=np.float32)

        scores = p_accept + self.beta_unc * uncertainty
        order = np.argsort(-scores, kind="stable")
        keep = [int(i) for i in order[:cap]]
        kept_placements = [canonical[i] for i in keep]
        return CandidateSelection(
            control=tuple(control_kept),
            placements=tuple(kept_placements),
            scores=scores[keep],
            info={
                "n_control": len(control_kept),
                "n_placements": len(canonical),
                "n_kept": len(kept_placements),
                "p_accept": p_accept,
                "uncertainty": uncertainty,
                "view": view,
            },
        )


__all__ = [
    "GRID_COLS", "GRID_ROWS", "CELL_PIXELS", "GRID_ORIGIN_X", "GRID_ORIGIN_Y",
    "ANCHOR_DC", "ANCHOR_DR", "MISSING_KIND", "MISSING_STATE",
    "STATE_CLASSES", "grid_col", "grid_row", "subgrid_dx", "subgrid_dy",
    "anchor_origin", "resolve_piece", "GridBoardView", "PhysicalRejectionTracker",
    "LocalMechanicsNet", "MechanicsPrediction", "predict_afterstate_features",
    "DualPathCandidateSelector", "CandidateSelection", "piece_demand",
]
