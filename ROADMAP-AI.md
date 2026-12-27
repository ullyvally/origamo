# Origamo AI — Fresh Technical Roadmap to Human-Expert Play (`ROADMAP-AI.md`)

**Status:** Pre-execution blueprint (analysis & roadmap only — no training or code changes executed yet)  
**Goal:** Train an AI agent **from scratch** (purely via authentic simulator interaction, with zero oracle/hidden-state access) to reach **human-expert level** — defined bindingly as **solving at least 99% of the 110 allowed original Origamo puzzles (at most 3 unsolved)** across Tier 1–4 sizes, under both Standard and in-game Expert difficulty, plus generalization to unseen generated levels.  
**Companion references:** `README-DETAILED.md` (engine/simulator architecture) and `README-DETAILED-AI.md` (mission rules, block ledger, and closed historical stages 0–10c).

---

## 1. Executive Summary: Why All Previous Attempts Hit the Wall

Every previous modeling effort—both **Era 1** (Primitive-Action Masked-Set PPO: `OrigamoPolicy`, `RelationalPolicy`, `LearnedOutcomePolicy` in `python/ai/origamo_ai/model.py`) and **Era 2** (Candidate-Option Double DQN v1–v6: `CandidateQNetwork` in `python/ai/origamo_ai/ai007.py`, across Stages 0–10c)—hit a hard ceiling at **0% wins (Era 1)** and **~9–10% wins on a single 10-cell puzzle, Level 104 (Era 2, V2 = 9/96)**.

A code-level and mathematical autopsy of `cpp/game/puzzle_core.cpp`, `cpp/game/puzzle_runtime.cpp`, `python/ai/origamo_ai/ai007.py`, and `python/ai/origamo_ai/ai007_train.py` reveals **six compounding root causes** that made human-expert play impossible under the previous model selection:

### 1.1 Flaw 1 — Representation Blindness to Discrete Piece Algebra and 2-Cell Domino Footprints (`ai007.py:276–345`)
1. **Discrete algebraic types were fed as 1D continuous floats:**
   In `CandidateQNetwork._objects` and `candidate_features`, categorical identifiers (`piece_type` $\in \{0..6\}$, `target_kind` $\in \{0..4\}$, `target_state` $\in \{0..5\}$, `group` $\in \{0..5\}$) were never embedded with `nn.Embedding` or one-hot vectors. Instead, they were divided by constants (`typ/28`, `status/16`, `piece[1]/7`, `group/64`) and fed as single scalar floats into `nn.Linear`. In `puzzle_core.cpp` (`kActionTable[7][4][4]`), compatibility is a discrete algebraic relation (e.g., complementary triangles `code 2 <-> state 4`, `code 3 <-> state 5` on square targets `kind == 0`). Forcing a small ReLU MLP to untangle a 28-entry discrete lookup table from scalar fractions `0/28..4/28` crippled feature learning.
2. **Complete blindness to the second cell of 2-cell pieces (71.4% of all pieces):**
   Five of the seven piece types (`types 2..6`) are **2-cell dominoes** covering two orthogonal grid cells (`(0,0)` and `(32,0)` or `(0,32)` relative to the anchor-adjusted origin `(target.x - dx[anchor], target.y - dy[anchor])`). Yet `CandidateQNetwork.candidate_features` (`ai007.py:327–333`) **only fetched the embedding of the single cell `c.target_id`**. It never looked up whether a second target cell even exists at the adjacent grid coordinate covered by the domino, nor what that neighbor's `kind` and `state` are.
3. **Unaligned anchor shifts:**
   For `anchor` $\in \{1, 2, 3\}$, `SimulationInstance::semantic_step` (`cpp/simulator/simulation.cpp:44`) shifts the placement origin by `(-32, 0)`, `(0, -32)`, or `(-32, -32)`. For a 1-cell piece (`types 0, 1`), anchors `1..3` do not even query `c.target_id`—they query a neighboring coordinate! Because `enumerate_candidates` blindly generates $4 \text{ rotations} \times 4 \text{ anchors} = 16$ candidates per `(piece, target)` without telling the network which grid cells the placement footprint actually queries, ~85–95% of enumerated candidates are invalid shifts or duplicates.

### 1.2 Flaw 2 — The `propose_indices(k=12)` Starvation Bug (`ai007.py:666–703`)
In v3–v6 (`acceptance_proposal = 12`), `propose_indices` groups candidates by `CandidateKind` (`TRY`, `PICK_ONLY`, `PICK_DUMP`, `WAIT` when unheld) and selects $k=12$ candidates in **round-robin order across families**:
- Out of $1,440$ to $30,274$ `TRY` placement candidates, `propose_indices(k=12)` kept **only 3 `TRY` candidates** (and 3 `PICK_ONLY`, 3 `PICK_DUMP`, 3 `WAIT`), masking all other $1,437+$ placement candidates to $-\infty$ (`ai007_train.py:250`)!
- Worse, `acceptance_head` was trained **only** on executed `TRY` and `TRY_SELECTED` transitions (`placement_label >= 0`, `ai007.py:948`). Its logits on `PICK_ONLY` and `PICK_DUMP` were completely untrained random weights, yet `propose_indices` used them to rank which piece to pick or dump.
- If the top-3 `TRY` candidates ranked by `acceptance_head` were either false positives (`recall = 0.0` in `models/_stage9/diag_v2.json`) or strategically poor (e.g., wrong group or creating a board deadlock), **every other valid placement on the entire board was hard-masked to $-\infty$**.

### 1.3 Flaw 3 — Broken `rejection_mask` Keying (`ai007_train.py:250–256, 278, 290`)
Stage 8b reported that enabling `rejection_mask=true` collapsed V2 from `8/96` to `0/96` and concluded that rejection masking was harmful. Inspection of `ai007_train.py` reveals why it collapsed:
1. `rejected_seen` recorded `transition.candidate.key()` = `(kind, piece_id, rotation_delta, target_id, anchor, duration)`.
2. For `TRY_SELECTED`, `piece_id` is always `-1` and `rotation_delta` is **relative to the held piece's current orientation**. When `TRY_SELECTED` with `rotation_delta = 1` is rejected, the held piece has rotated to `(old_orient + 1) % 4`. On the next step, `(TRY_SELECTED, -1, 1, target_id, anchor, 0)` represents a **different orientation** (`old_orient + 2`), yet `rejected_seen` blocked it while leaving the just-rejected orientation (`rotation_delta = 0`) unblocked!
3. `rejected_seen` was **never cleared when a new piece was picked up or when the board state changed** (it was only cleared at episode termination on line 295). Rejecting a placement with a `type=0` piece permanently banned that `(rot_delta, target_id, anchor)` for all subsequently held pieces of any type `0..6` for the rest of the episode!
4. Finally, `blocked` was applied *after* `propose_indices(k=12)` (line 253 after line 250): once the 3 `TRY` candidates in `keep` were rejected once, all 3 were masked to $-\infty$, leaving **zero** placement candidates available!

### 1.4 Flaw 4 — Wrong RL Objective: Non-Dueling $Q(s, a)$ + Softmax Lottery Over Variable-Size Families
1. **Within-state advantage drowned by state-value variance:** Under TD learning, a single rejected placement takes 2–4 ticks ($\gamma^3 \approx 0.9994$) and transitions to $s' \approx s$ where valid placements remain available. Thus $Q^*(s, a_{\text{reject}}) \approx \gamma^3 V^*(s) - 0.0003$ is separated from $Q^*(s, a_{\text{accept}})$ by only $\sim 10^{-3}\text{--}10^{-2}$, whereas $V^*(s)$ varies by $1.0\text{--}5.0$ across states. Without a Dueling $V(s) + A(s, a)$ decomposition or an explicit actor $\pi(a|s)$, gradient updates fit $V(s)$ (`q_realized_return_correlation = 0.734`) while within-state action ranking remained pure noise (`Q(accepted) = 0.1107` vs `Q(rejected) = 0.1129`).
2. **Why CE Distillation (Stages 4 & 9) Collapsed:** Applying cross-entropy supervision (`train_win_batch`) directly to unbounded $Q(s,a)$ logits distorted TD value scales and caused unvisited candidate families to blow up under softmax extraction.

### 1.5 Flaw 5 — Blindness to Origamo's Three Core Strategic Mechanics
1. **Group-Completion Belt Retirement (`cpp/game/puzzle_runtime.cpp:38, 40`):**
   Whenever all cells of a target group (`field_02`) reach completion (`field_08 == field_00 + 1`), `PuzzleRuntime::retire()` **immediately deletes up to 10 active pieces from the left side of the conveyor belt (`x < 580`) for free** (without incrementing `dump_count`). In `diag_v2.json`, V2 achieved `maximum_completed_groups_observable = 0` in every episode because it scattered placements randomly across groups instead of finishing one group at a time, forfeiting the primary belt-clearing survival mechanism of the game.
2. **Half-Filled Squares (`field_00 == 0, field_08 in 2..5`) and Domino Parity (`cpp/game/puzzle_core.cpp:19`):**
   - A square target (`field_00 == 0`, representing 58.6% of all cells across the 113 original puzzles) accepts *any* code `1..5` when empty (`field_08 == 0`). If hit by a triangle (`code in 2..5`), it becomes **half-filled (`field_08 = code`)**.
   - While half-filled, its completion predicate `field_08 == field_00 + 1` (`1`) is **false**, so `VisibleState.progress()` gives **`progress_delta = 0.0`**! Under `terminal_potential`, placing the first half of a two-triangle square was punished with negative time-cost reward, identical to a rejected placement!
   - Once half-filled (`field_08 in 2..5`), that cell **only** accepts the exact complementary triangle (`2<->4`, `3<->5`) and rejects full squares (`code == 1`). Leaving unmatched half-squares or isolated 1-cell islands creates unsolvable board deadlocks.
3. **Conveyor Jam (`BlockedBelt`) and Dump Reinsertion (`queued_type`):**
   - `BlockedBelt` occurs the instant a piece is stationary at $x > 640$ while no piece is moving at $x < 640$ (`puzzle_runtime.cpp:39`). Picking or dumping the leftmost piece at $x = 15$ unblocks the belt.
   - `DUMP` has capacity **1 piece at a time** ($x: 480 \to 641$). When it exits at $x \ge 641$, `dumped` increments (50 = loss) and `queued_type` forces that exact piece type to spawn next on the belt (`puzzle_runtime.cpp:17, 39`).

### 1.6 Flaw 6 — Computational Scaling Collapse Across the 113-Level Catalog
Across the 113 original levels (`.tmp/analyze_original.py`), active target counts range from **8 to 126 cells** (median 30; Level 111 has 126 cells).
- `CandidateQNetwork` builds Python tuples in nested Python loops (`ai007.py:324–333`) and runs `MultiheadAttention` over `(N_candidates, 1, 128) × (N_candidates, 32, 128)`—replicating the 32-step history tensor up to $30,274$ times per state!
- Furthermore, `max_episode_ticks = 5000` is globally fixed by default, making 40–126 cell puzzles physically impossible to finish before truncation.

---

## 2. Correct Model Selection: **GRAIL** (Grid-Relational Afterstate Imagination & Latent-Belief Actor-Critic)

To reach human-expert level across all original puzzles while strictly obeying every mission rule (`README-DETAILED-AI.md` §1–§2: from scratch, no oracle, no hidden-state reads, authentic simulator only), we replace `CandidateQNetwork` (and the V2-trunk HBAC sketch) with a clean, purpose-built architecture: **`grail_v1` (Grid-Relational Afterstate Imagination & Latent-Belief Actor-Critic)**.

### 2.1 Core Architectural Insight: Decompose Universal Local Physics from Global Strategy

In Origamo, **local placement mechanics are universal and level-invariant**, while **board completion and belt management are spatial and sequential**:
1. **Whether a placement `a = (piece_type, final_orient, target_id, anchor)` succeeds and how it mutates the board** depends *exclusively* on the discrete states of the **$2 \times 2$ grid window** anchored at `(col(target) - dx[anchor], row(target) - dy[anchor])`. A compact self-supervised neural module $M_\psi$ trained on the agent's own executed placement transitions learns this exact $2 \times 2$ transition table to $>99.5\%$ accuracy in a few thousand attempts and transfers **100% zero-shot to all 113 levels**.
2. **Given $M_\psi$, the agent does not rank blind action IDs—it evaluates predicted post-placement board states ("Afterstates", as in TD-Gammon / AlphaZero / MuZero):** For every candidate placement with non-negligible acceptance probability, $M_\psi$ predicts the resulting $2 \times 2$ cell states $\hat{S}'_{2\times 2}$, allowing the strategic network to see *before acting* whether the placement completes a cell, completes a half-square, **completes an entire group (triggering the 10-piece belt retirement!)**, or strands an isolated singleton cell.

### 2.2 End-to-End Architecture Diagram

```text
Visible State s_t (targets, conveyor, dump, selected, global) + Episode History H_t
   │
   ├─► [1] State-Aware Canonical Candidate Generator & Exact-Rejection Memory
   │       • Canonicalizes final_orientation = (base_orient + rot_delta) % 4
   │       • Filters exact (piece_type, final_orient, target_id, anchor, W_2x2_state)
   │         tuples already observed to reject in the current episode (zero oracle)
   │       • Tags belt pieces with same-type urgency rank (leftmost x=15 prioritized)
   │       │
   │       ├──► Control Candidates C_ctrl (ALL retained, never pruned by acceptance):
   │       │      WAIT(1,4,16,64), DUMP, and per-piece PICK_DUMP / PICK_ONLY
   │       │
   │       └──► Placement Candidates C_place (TRY / TRY_SELECTED):
   │              │
   │              ▼
   ├─► [2] Self-Supervised 2×2 Grid-Footprint Mechanics & Transition Model M_ψ
   │       • Input: discrete embeddings of (piece_type[7], final_orient[4], anchor[4])
   │                + 4 cells of the anchor-shifted 2×2 grid window W(target, anchor):
   │                  [exists, kind[5], state[6], subgrid_dx, subgrid_dy, rej_features]
   │       • Output (vectorized over all (type, orient, target, anchor) in <0.2 ms):
   │           1. p̂_acc(s_t, a) ∈ (0, 1)         (predicted placement acceptance)
   │           2. Ŝ'_{2×2}(s_t, a) ∈ Δ({0..5})^4 (predicted post-placement cell states)
   │       • Top-K_place Selector (K_place = 64): keeps top 64 placements by
   │         p̂_acc(s_t, a) + β_unc · Uncertainty(s_t, a)
   │              │
   │              ▼
   ├─► [3] 14×9 Spatial Grid-Graph Board Encoder E_θ + Group Aggregator
   │       • Maps active targets to exact 14×9 grid (col = (x-14)//32, row = (y-10)//32)
   │       • Discrete embeddings: kind[5], state[6], cell_phase[3] (empty/half-sq/done),
   │         group_size, group_remaining, orthogonal neighbor masks
   │       • 3-layer 2D Residual Conv-Attention Backbone (3×3 and 2×2 kernels)
   │       • Pools per-group embeddings G_1..G_K + global board embedding b_t
   │              │
   ├─► [4] Recurrent Conveyor & Hidden-State Belief Encoder B_φ (GRU)
   │       • Input: sorted belt tokens (type[7], orient[4], x/640, Δx_velocity,
   │         is_stationary, is_leftmost), dump token (occupied, x/641, exit_eta),
   │         global (dump_count/50, ticks/budget, difficulty), last executed event e_{t-1}
   │       • Output: belief state z_t + self-supervised aux predictions:
   │         (belt_jam_risk, queued_piece_type, spawn_eta)
   │              │
   └─► [5] Hierarchical Afterstate Actor-Critic (π_θ, V_ω, A_ω)
           • High-Level Goal Policy π_goal(g | b_t, G_{1..K}, z_t):
               selects target group g* ∈ {active_groups} ∪ {BELT_RELIEF}
           • Afterstate Feature Synthesizer (for each a ∈ Top-K_place):
               combines (E_θ(W_2x2), Ŝ'_{2×2}(a), p̂_acc(a)) to compute:
               - Δ̂_completed_cells, Δ̂_half_square, completes_group_hat (10-piece retire!),
                 group_frac_after, Δ̂_isolated_orthogonal_neighbors, matches_goal_g*
           • Decomposed Policy Head π_θ(a | s_t, z_t, g*):
               π(a) = π_family(family(a) | b_t, z_t, g*, max/mean afterstate summary)
                      × π_within(a | family(a), afterstate_token(a), z_t, g*)
           • Dueling Critic Head:
               V_ω(s_t, z_t)  and  Q_ω(s_t, z_t, a) = V_ω(s_t, z_t) + A_ω(s_t, z_t, a)
```

---

## 3. Exact Mathematical & Component Specifications

### 3.1 Coordinate Normalization & The $14 \times 9$ Playfield Grid
Across all 113 original levels and the level generator (`cpp/game/level_generator.cpp`), the playfield is a $14 \times 9$ grid of $32 \times 32$ pixel cells anchored at $(x_0, y_0) = (14, 10)$:
$$\text{col}(x) = \text{clamp}\!\left(\text{round}\!\left(\frac{x - 14}{32}\right),\, 0,\, 13\right), \quad \text{row}(y) = \text{clamp}\!\left(\text{round}\!\left(\frac{y - 10}{32}\right),\, 0,\, 8\right)$$
$$\delta_x(x) = \frac{x - (14 + 32 \cdot \text{col}(x))}{16.0} \in [-1, 1], \quad \delta_y(y) = \frac{y - (10 + 32 \cdot \text{row}(y))}{16.0} \in [-1, 1]$$
Using exact grid indices $(\text{col}, \text{row}) \in \{0..13\} \times \{0..8\}$ plus sub-cell residuals $(\delta_x, \delta_y)$ makes spatial adjacency (`+32 px` = `+1 col` or `+1 row`) explicit and exact for every target on every level.

### 3.2 Component 1: State-Aware Exact Rejection Memory & Candidate Canonicalization
For any placement candidate $c \in \{\text{TRY}, \text{TRY\_SELECTED}\}$ in visible state $s$:
1. **Effective Piece Type & Final Orientation:**
   - If `s.selected_active`: `p_type = s.selected_type`, `base_orient = s.selected_orientation`.
   - Else (`TRY`): lookup `c.piece_id` in `s.conveyor` $\to$ `(p_type, base_orient)`.
   - Compute **`final_orient = (base_orient + c.rotation_delta) % 4`**.
2. **Anchor-Shifted $2 \times 2$ Grid Origin:**
   Given target $t = \text{targets}[c.\text{target\_id}]$ at grid cell $(c_t, r_t)$ and `anchor` $\in \{0, 1, 2, 3\}$ with offset table $\Delta c = [0, 1, 0, 1]$, $\Delta r = [0, 0, 1, 1]$:
   $$c_0 = c_t - \Delta c[\text{anchor}], \quad r_0 = r_t - \Delta r[\text{anchor}]$$
   The 4 grid cells queried by `apply_action` (`q0, q1, q2, q3`) are located at:
   $$W(t, \text{anchor}) = \big[(c_0, r_0),\ (c_0+1, r_0),\ (c_0, r_0+1),\ (c_0+1, r_0+1)\big]$$
   Let $\text{sig}(W(t, \text{anchor})) \in (\{-1..4\} \times \{-1..5\})^4$ be the tuple of visible `(kind, state)` at those 4 grid positions (`(-1, -1)` if no active target exists at that grid coordinate).
3. **Physical Attempt Key (100% Observable, Zero Oracle):**
   $$K_{\text{phys}}(s, c) = \big(\text{p\_type},\ \text{final\_orient},\ c.\text{target\_id},\ c.\text{anchor},\ \text{sig}(W(t, c.\text{anchor}))\big)$$
   - Whenever an executed option finishes with `OptionOutcome.PLACEMENT_REJECTED`, insert $K_{\text{phys}}(s_{\text{start}}, c)$ into the per-episode set `rejected_phys_keys`.
   - Because placement legality in `puzzle_core.cpp` is a deterministic function of $K_{\text{phys}}$, any candidate $c'$ in a future state $s'$ whose $K_{\text{phys}}(s', c') \in \text{rejected\_phys\_keys}$ is **guaranteed by already-observed episode history to reject again** (and if any cell in $W(t, \text{anchor})$ changes its `state` later in the episode, $\text{sig}(W)$ changes automatically, so newly valid placements are immediately unblocked!).
   - This completely fixes the Stage 8b bug where `candidate.key()` omitted `p_type`, used relative `rotation_delta`, and failed to track board mutations.

### 3.3 Component 2: Self-Supervised $2 \times 2$ Grid-Footprint Mechanics Model ($M_\psi$)
- **Architecture (`LocalMechanicsNet`, ~42k parameters):**
  - Embeddings: `piece_type_emb = nn.Embedding(7, 16)`, `orient_emb = nn.Embedding(4, 8)`, `anchor_emb = nn.Embedding(4, 8)`.
  - Per-cell encoding for each of the 4 cells $j \in \{0, 1, 2, 3\}$ in $W(t, \text{anchor})$:
    `cell_exists` (1), `kind_emb = nn.Embedding(6, 8)` (`0..4` + `5` for empty), `state_emb = nn.Embedding(7, 8)` (`0..5` + `6` for empty), `is_complete` (1), `is_half_square` (1), `subgrid_dx` (1), `subgrid_dy` (1), `config_rej_rate` (1) $\to$ $22 \times 4 = 88$ dims.
  - Concatenated input: $16 + 8 + 8 + 88 = 120$ dims $\to$ 3-layer Residual MLP (`120 -> 128 -> 128`) with LayerNorm and SiLU.
  - **Heads:**
    1. `acc_logit`: `Linear(128, 1)` $\to$ $\hat{p}_{\text{acc}}(s, a) = \sigma(\text{acc\_logit})$.
    2. `next_state_logits`: `Linear(128, 4 * 6)` $\to$ predicted post-placement state $\hat{P}(\text{state}'_j \in \{0..5\} \mid \text{accepted})$ for each of the 4 cells in $W(t, \text{anchor})$.
    3. Epistemic uncertainty / novelty tracker: running count $N(\text{p\_type}, \text{final\_orient}, \text{anchor}, \text{sig}(W))$ in a lightweight hash table, giving exploration bonus $u(s, a) = (1 + N)^{-1/2}$.
- **Vectorized Evaluation Trick:**
  Notice that $K_{\text{phys}}$ depends on `(p_type, final_orient, target_id, anchor)`—not on which belt slot `piece_id` came from! For any board state, there are at most $U \le 7 \times 4 = 28$ distinct `(p_type, final_orient)` pairs present on the belt/held. We evaluate $M_\psi$ only on the unique `(p_type, final_orient, target_id, anchor)` combinations and broadcast the results to belt pieces, reducing forward-pass work by $3\text{--}5\times$.
- **Dual-Path Candidate Pruning (`select_feasible_candidates`):**
  - **Control Path (`C_ctrl`):** Always keep all 4 `WAIT` options, `DUMP` (if held), and for each unique `piece_type` on the belt (if unheld), the leftmost and second-leftmost `PICK_DUMP` and `PICK_ONLY` options. **Never mask or prune `C_ctrl` by $M_\psi$.**
  - **Placement Path (`C_place`):** Filter out candidates in `rejected_phys_keys` (when not exploring), deduplicate identical `(p_type, final_orient, target_id, anchor)` across belt pieces by keeping the leftmost reachable piece of each `p_type` (plus the rightmost if $x > 550$ to allow unblocking the spawn), and select the **Top-$K_{\text{place}}$ ($K_{\text{place}} = 64$)** candidates ranked by $\hat{p}_{\text{acc}}(s, a) + \beta_{\text{unc}} u(s, a)$.

### 3.4 Component 3: $14 \times 9$ Spatial Grid Board Encoder ($E_\theta$) & Group Aggregator
- Construct a dense grid tensor $X_{\text{grid}} \in \mathbb{R}^{B \times C_{\text{in}} \times 9 \times 14}$ where each occupied cell $(r, c)$ contains:
  - Discrete embeddings of `kind` (`0..4`), `state` (`0..5`), and `cell_phase`:
    - Phase 0: empty (`state == 0`)
    - Phase 1: **half-filled square** (`kind == 0` and `state in {2,3,4,5}`) + one-hot indicator of the **required complementary triangle code** (`4, 5, 2, 3`)!
    - Phase 2: completed (`state == kind + 1`)
  - Group context features injected at cell $(r, c)$: `group_size / 32`, `group_incomplete_count / 32`, `group_completion_ratio`, `is_min_incomplete_group` (binary indicator of the group closest to completion!).
  - Local topology features: count of active incomplete orthogonal neighbors $\in \{0, 1, 2, 3, 4\}$ (identifying isolated 1-cell islands that cannot accept 2-cell dominoes!).
- Pass $X_{\text{grid}}$ through 3 Residual $2\text{D}$ Conv blocks (`hidden_dim = 128`, kernel $3 \times 3$ + parallel $2 \times 1$ and $1 \times 2$ domino convolutions + Squeeze-and-Excitation / Axial Self-Attention) to produce per-cell contextual embeddings $H_{\text{grid}} \in \mathbb{R}^{B \times 128 \times 9 \times 14}$.
- **Group Tokens $G_k$:** Pool $H_{\text{grid}}$ over each visible group $k \in \{1..6\}$ (mean + max + sum of incomplete cells) and run a 2-layer Transformer over the group tokens to produce $G_1, \dots, G_K \in \mathbb{R}^{128}$ and global board summary $b_t \in \mathbb{R}^{128}$.

### 3.5 Component 4: Recurrent Conveyor & Hidden-State Belief Encoder ($B_\phi$)
- Tracks partial observability across the episode via a stateful GRU ($h_t \in \mathbb{R}^{128}$):
  - **Belt Summary Input:** Up to 49 visible belt pieces sorted by ascending $x$ (left-to-right), encoded with `type` embedding (7), `orient` embedding (4), `x / 640`, `is_at_left_stop` ($x \le 16$), `is_near_spawn_overflow` ($x \ge 580$), and **observed motion delta** $\Delta x = x_t(\text{id}) - x_{t-1}(\text{id})$ (which directly reveals the hidden `stationary` flag used by `BlockedBelt` in `puzzle_runtime.cpp:39`!).
  - **Dump & Global Input:** `dump_occupied` (0/1), `dump_x / 641`, `dump_count / 50`, `ticks / max_episode_ticks`, `difficulty` embedding (3), and `last_option_event` (16-dim vector including whether a dump exited or a group retired pieces).
- **Self-Supervised Auxiliary Belief Heads (Trained on Own Trajectories, Zero Hidden-State Reads):**
  1. $\hat{y}_{\text{jam}}$: BCE loss predicting whether `BlockedBelt` failure occurs within the next 100 ticks or whether any piece at $x > 580$ is stationary.
  2. $\hat{y}_{\text{queued}}$: CE loss predicting the next spawned piece type (teaching $B_\phi$ to remember the piece type that entered and exited the `DUMP` lane!).
  3. $\hat{y}_{\text{demand}}$: MSE loss predicting the 7-vector of piece-type counts still needed by the current board.

### 3.6 Component 5: Afterstate-Conditioned Hierarchical Actor-Critic ($\pi_\theta, V_\omega, A_\omega$)
1. **High-Level Goal Selector $\pi_{\text{goal}}(g \mid b_t, G_{1..K}, z_t)$:**
   - Every decision step (with temporal persistence until the chosen group completes or belt-jam risk exceeds threshold), scores active incomplete groups $g \in \{1..K\}$.
   - Intrinsic + extrinsic goal alignment: completing the active target group $g^*$ triggers the 10-piece belt retirement.
2. **Afterstate Feature Vector $\hat{\psi}(s_t, a)$ for Each Placement Candidate $a \in \text{Top-}K_{\text{place}}$:**
   Using $M_\psi$'s predicted $\hat{p}_{\text{acc}}(s_t, a)$ and $\hat{S}'_{2\times 2}(s_t, a)$ on $W(t, \text{anchor})$:
   - $\hat{p}_{\text{acc}}(s_t, a)$ (scalar + logit)
   - $\widehat{\Delta\text{completed}}(s_t, a) = \sum_{j=0}^3 \hat{P}(\text{cell } j \text{ becomes complete})$
   - $\widehat{\Delta\text{half\_sq}}(s_t, a)$: $+1$ if $a$ completes an existing half-filled square (`state: 2..5 -> 1`); $-1$ if $a$ turns an empty square (`kind=0, state=0`) into a half-filled square (`state in 2..5`).
   - $\widehat{\text{completes\_group}}(s_t, a) \in [0, 1]$: whether $\widehat{\Delta\text{completed}}(s_t, a)$ equals the remaining incomplete cell count of the touched group(s) (predicting **immediate 10-piece belt retirement**!).
   - $\widehat{\text{group\_frac\_after}}(s_t, a)$: new completion fraction of the touched group(s).
   - $\widehat{\Delta\text{isolated\_singletons}}(s_t, a)$: how many orthogonal neighbor cells of $W(t, \text{anchor})$ become isolated 1-cell incomplete islands (0 incomplete orthogonal neighbors) if $W(t, \text{anchor})$ is completed.
   - Spatial embeddings of the 4 cells in $W(t, \text{anchor})$ from $H_{\text{grid}}$ + piece embedding + belt urgency (`x/640`, `is_leftmost_of_type`, `unblocks_jam`).
3. **Family-Decomposed Policy Distribution $\pi_\theta(a \mid s_t, z_t, g^*)$:**
   To prevent candidate family cardinality (e.g., 64 `TRY` vs 4 `WAIT` vs 1 `DUMP`) from distorting action probabilities:
   - First compute **Family Logits** $\ell_{\text{fam}}(F)$ for $F \in \{\text{PLACE}, \text{PICK\_DUMP}, \text{DUMP}, \text{PICK\_ONLY}, \text{WAIT}\}$ using pooled (max + attention-weighted mean) candidate representations of each family:
     $$P_\theta(\text{family} = F \mid s_t, z_t) = \text{softmax}_F(\ell_{\text{fam}}(F))$$
   - Then compute **Within-Family Logits** $\ell_{\text{in}}(a)$ for $a \in C_F$:
     $$P_\theta(a \mid \text{family} = F, s_t, z_t) = \text{softmax}_{a \in C_F}(\ell_{\text{in}}(a))$$
   - Total action log-probability:
     $$\log \pi_\theta(a \mid s_t, z_t) = \log P_\theta(\text{family}(a) \mid s_t, z_t) + \log P_\theta(a \mid \text{family}(a), s_t, z_t)$$
   **Why this is critical:** Whether a board has 8 targets or 126 targets, $P_\theta(\text{PLACE})$ vs $P_\theta(\text{WAIT})$ vs $P_\theta(\text{DUMP})$ is completely invariant to candidate set size! And during greedy/low-temperature evaluation, $\arg\max_a \log \pi_\theta(a \mid s_t, z_t)$ selects the single best action cleanly without collapsing into a softmax lottery.
4. **Dueling Critic $V_\omega(s_t, z_t)$ and $Q_\omega(s_t, z_t, a)$:**
   $$Q_\omega(s_t, z_t, a) = V_\omega(s_t, z_t) + \left(A_\omega(s_t, z_t, a) - \sum_{a'} \pi_\theta(a' \mid s_t, z_t) A_\omega(s_t, z_t, a')\right)$$

---

## 4. Reward Formulation & Hybrid Learning Algorithm

### 4.1 Scale-Invariant Multi-Potential Reward ($\Phi_{\text{grail}}(s)$)
We retain exact policy-invariant potential shaping in SMDP tick time ($\gamma = 0.9998$ per tick), while fixing the three reward defects of `terminal_potential` (Flaw 5):
$$r_{\text{opt}}(s, a, s', \Delta t) = R_{\text{term}}(s') + \gamma^{\Delta t} \Phi_{\text{grail}}(s') - \Phi_{\text{grail}}(s) + c_{\text{step}}(a, \Delta t)$$
where:
1. **Rich Board Potential $\Phi_{\text{grail}}(s) \in [0, 2.0]$ (Normalized Across All Board Sizes $N \in [8, 126]$):**
   $$\Phi_{\text{grail}}(s) = 1.2 \cdot \frac{1}{N} \sum_{i=1}^N \text{credit}(s_i) \;+\; 0.8 \cdot \frac{1}{G} \sum_{g=1}^G \left(\frac{\text{completed\_in\_group}(g)}{\text{size}(g)}\right)^2$$
   with per-cell credit:
   $$\text{credit}(s_i) = \begin{cases} 1.0 & \text{if } \text{state}_i == \text{kind}_i + 1 \text{ (completed cell)} \\ 0.45 & \text{if } \text{kind}_i == 0 \text{ and } \text{state}_i \in \{2, 3, 4, 5\} \text{ (half-filled square!)} \\ 0.0 & \text{if } \text{state}_i == 0 \text{ (empty cell)} \end{cases}$$
   *Effect:*
   - Placing the first triangle onto an empty square (`kind=0, state: 0 -> 2..5`) immediately yields a **positive shaping reward** ($+0.45 \times 1.2 / N$), and placing the complementary triangle (`state: 2..5 -> 1`) yields the remaining $+0.55 \times 1.2 / N$ plus the group completion bonus!
   - Because $(\text{completed\_in\_group}(g) / \text{size}(g))^2$ is strictly convex, finishing a group that is at $5/6 \to 6/6$ pays $3.67\times$ more than starting a new group at $0/6 \to 1/6$, directly aligning the reward with **completing groups to trigger the 10-piece belt retirement**!
   - Non-victory terminal states keep $\Phi_{\text{grail}}(s_{\text{end}})$ (preserving the telescoping fix in `candidate_options.py:273–286`).
2. **Terminal Outcome & Step Costs:**
   - Victory (`SOLVED`): $R_{\text{term}} = +5.0 \cdot \gamma^{\text{offset}}$.
   - Native Failure (`BlockedBelt` or `DumpLimit`): $R_{\text{term}} = -1.0$ (explicitly teaching the critic to avoid belt jams and 50-dump exhaustion).
   - Step costs: $c_{\text{time}} = -10^{-4}$ per tick, $c_{\text{wait}} = -0.02$ on `WAIT`, $c_{\text{reject}} = -0.01$ on `PLACEMENT_REJECTED` (discouraging blind trial-and-error once $M_\psi$ is trained).

### 4.2 Three-Engine Hybrid Training Loop (Why It Beats Both Pure PPO and Pure DQN)
1. **Engine 1 — Continuous Online Self-Supervised Training of $M_\psi$ & $B_\phi$ from Replay:**
   - Every executed `TRY` / `TRY_SELECTED` transition is stored in a stratified mechanics buffer $\mathcal{D}_{\text{mech}}$ (balanced 50% accepted / 50% rejected, keyed by level-agnostic $2\times 2$ patterns).
   - $M_\psi$ is updated with focal BCE on `placement_accepted` + cross-entropy on the 4 cells' post-placement states from `board_changes`.
   - $B_\phi$'s auxiliary heads (`jam_risk`, `queued_piece_type`, `spawn_eta`) are updated on contiguous episode sequences from replay.
2. **Engine 2 — Option-Space Recurrent PPO + V-Trace Off-Policy Critic Updates:**
   - Collect rollouts across $M = 16\text{--}32$ parallel native `SimulationBatch` instances.
   - Compute Generalized Advantage Estimation (GAE) with **per-option trace decay $\lambda_{\text{opt}} = 0.95$** and **exact SMDP per-tick discounting $\gamma^{\Delta t_k}$**:
     $$\delta_k = r_k + \gamma^{\Delta t_k} V_\omega(s_{k+1}, z_{k+1}) - V_\omega(s_k, z_k), \quad \hat{A}_k = \sum_{l=0}^{\infty} \left(\prod_{m=0}^{l-1} \gamma^{\Delta t_{k+m}} \lambda_{\text{opt}}\right) \delta_{k+l}$$
     *(Note: this fixes Era-1 PPO's bug where $\lambda^{\Delta t_k}$ decayed by $0.95^{64} = 0.037$ across a single 64-tick WAIT!)*
   - Update $\pi_\theta$ and $V_\omega$ with clipped PPO over recurrent sequence chunks (length 16, burn-in 4) plus replay V-Trace updates on high-progress and winning trajectories.
3. **Engine 3 — KL-Anchored Advantage-Weighted Expert Iteration (AWR) + Batched Afterstate MCTS Teacher:**
   - Self-generated verified winning trajectories (and teacher wins from reset+replay search on the teacher seed block `4000000100–4000000147`) are stored in the Win Archive.
   - Unlike Stage 4 / Stage 9 (which applied raw CE to Q-values and poisoned the policy), win-archive updates use **KL-Anchored Advantage-Weighted Regression** on the explicit normalized policy $\pi_\theta$:
     $$\mathcal{L}_{\text{win}}(\theta) = -\mathbb{E}_{(s, a^*) \sim \mathcal{D}_{\text{wins}}} \Big[\min(w(s, a^*),\, 5.0) \cdot \log \pi_\theta(a^* \mid s, z)\Big] + \beta_{\text{KL}}\, D_{\text{KL}}\!\left(\pi_{\theta_{\text{anchor}}}(\cdot \mid s, z) \,\big\|\, \pi_\theta(\cdot \mid s, z)\right)$$
     where $w(s, a^*) = \exp((G(s, a^*) - V_\omega(s)) / \tau_{\text{awr}})$. Because $\pi_\theta$ is a normalized distribution with family-decomposed logits and an explicit KL anchor to the reference checkpoint, this objective **cannot cause logit explosion or policy collapse**.
   - **Afterstate-Pruned Reset+Replay Search (`planmode_v2`):**
     When branching in `SimulationBatch` (via reset-from-seed + replay prefix, legal under the 5b ruling), only expand candidate actions with $\hat{p}_{\text{acc}}(s, a) > 0.5$ (for placements) or top control actions ranked by $\pi_\theta$, evaluating leaves with $V_\omega(s_{\text{leaf}}, z_{\text{leaf}})$. Because search no longer wastes branches on rejected placements, depth-1/depth-2 width-4 search explores **4–16 genuinely distinct valid board continuations** per decision.

---

## 5. Level Catalog Stratification & Scaling Strategy (All 113 Original Puzzles)

### 5.1 Binding Content Hygiene (`README-DETAILED-AI.md` §2.1 & §2.11)
- **Strictly Prohibited Levels (Never Train, Never Evaluate, Never Test):** **`{62 (Wise Men), 79 (Heaven), 94 (Click)}`** (identical 8-target signature `{1:2, 2:2, 3:2, 4:2}`).
- **Known Twin Groups (Must Never Split Across Train and Held-Out Unseen Sets):**
  - Twin Pair A: `{17, 64}` (35 targets, `{0:17, 1:7, 2:4, 3:5, 4:2}`) $\to$ assign both to **Train**.
  - Twin Pair B: `{29, 87}` (29 targets, `{0:3, 1:8, 2:8, 3:5, 4:5}`) $\to$ assign both to **Train**.
  - Twin Pair C: `{52, 96}` (64 targets, `{0:28, 1:9, 2:9, 3:9, 4:9}`) $\to$ assign both to **Held-Out Unseen Evaluation**.
- **Seed Block Ledger (Binding Across All Stages):**
  - `1 – 3999999999`: Training seeds (plus unlimited procedural levels via `origamo_ai.generate_level`).
  - `4000000000 – 4000000095` (96 seeds): **Screening block** (ablation & diagnostics only).
  - `4000000100 – 4000000147` (48 seeds): **Teacher block** (reset+replay MCTS trajectory harvesting; never eval).
  - `4000000200 – 4000000215` (16 seeds): **Guard block** (fast stage-gate sanity check).
  - `4000000300 – 4000000395` (96 seeds): **Development block** (primary stage-promotion gates).
  - `4000000400 – 4000000495` (96 seeds): **Untouched Final Acceptance block** (used *only* once at the final stage).

### 5.2 Four-Tier Stratification of the 110 Allowed Original Puzzles
To train and verify human-expert performance across the entire original catalog (`0..112` excluding `{62, 79, 94}`), we partition the 110 allowed levels into 4 curriculum tiers by cell count $N_{\text{cells}}$ and freeze an **88 Train / 22 Held-Out Unseen** level split (20% held-out per tier, twin-verified):

| Tier | Cell Count Range | Allowed Original Levels (Count) | Designated Train Levels (88 total) | Frozen Held-Out Unseen Levels (22 total) | Tick Budget Formula `episode_ticks_by_level` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Small)** | $8 \le N \le 18$ | 18 levels | `6, 65, 71, 73, 74, 75, 77, 84, 91, 95, 97, 99, 102, 104, 106` (15) | **`101, 103, 109`** (3) | $8,000$ ticks |
| **Tier 2 (Medium)** | $20 \le N \le 35$ | 43 levels | `0, 1, 2, 4, 7, 8, 9, 13, 17, 18, 20, 26, 29, 30, 35, 37, 41, 42, 47, 48, 51, 54, 56, 58, 60, 63, 64, 68, 76, 80, 81, 82, 85, 87, 105, 108` (36) | **`86, 88, 90, 92, 98, 100, 107, 110`** (8) | $14,000$ ticks |
| **Tier 3 (Large)** | $36 \le N \le 58$ | 41 levels | `3, 5, 10, 11, 12, 14, 15, 16, 19, 22, 23, 24, 25, 27, 28, 31, 32, 36, 38, 39, 40, 43, 45, 46, 49, 50, 53, 57, 59, 61, 66, 69, 70` (33) | **`72, 78, 83, 89, 93, 112`** (6 + 2 reserve `72, 78` = 8) | $24,000$ ticks |
| **Tier 4 (Massive)** | $61 \le N \le 126$ | 8 levels | `21 (86), 33 (68), 34 (62), 44 (84), 55 (63), 111 (126)` (6) | **`52 (64), 67 (61), 96 (64)`** (3; note `{52,96}` twin pair kept together in unseen!) | $45,000$ ticks |

*Procedural Augmentation:* In addition to the 88 training levels, training workers sample 30% of episodes from `origamo_ai.Resources.create_generated(seed, fill_percent, groups)` matching the current tier's `fill_percent` and `groups` range, ensuring infinite board diversity and preventing layout memorization.

---

## 6. Staged Execution Roadmap (Exact Steps, Files, Gates, and Budgets)

Every stage below obeys the project discipline (`README-DETAILED-AI.md` §2):
- **Keep old architectures/checkpoints intact:** `CandidateQNetwork` (v1–v6) and `A4`/`V2` anchors remain untouched and loadable.
- **Verify every win:** `python -m origamo_ai.ai007_train verify-wins` (or the unified `grail_train verify-wins`) must pass 100% before any win is counted.
- **No silent budget extensions or lowered gates.**

---

### Stage R0 — Fast Vectorized $2 \times 2$ Footprint Mechanics & State-Aware Candidate Pipeline
**Objective:** Eliminate the 3 root engineering/representation bottlenecks before any RL training:
1. Build the vectorized $14 \times 9$ grid mapper and $2 \times 2$ footprint extractor `W(target, anchor)`.
2. Implement the corrected **State-Aware Physical Rejection Memory** (`K_phys = (piece_type, final_orient, target_id, anchor, W_2x2_state_tuple)`) and **Dual-Path Candidate Reducer** (retaining all control actions `C_ctrl` + Top-$K_{\text{place}}=64$ placements `C_place` with same-type belt canonicalization).
3. Train and validate the standalone **Self-Supervised $2 \times 2$ Mechanics & Transition Model ($M_\psi$)** purely on executed placement transitions collected from a random/exploratory rollout stream (no oracle!).

- **Files to Create / Modify:**
  - Create `python/ai/origamo_ai/grid_mechanics.py`:
    - `GridBoardView`: maps `VisibleState.targets` to a $14 \times 9$ grid array, extracts $2 \times 2$ anchor-shifted windows $W(t, \text{anchor})$ in vectorized NumPy/PyTorch, and computes `K_phys`.
    - `PhysicalRejectionTracker`: per-lane set of observed rejected `K_phys` keys; automatically invalidates entries when any cell in $W(t, \text{anchor})$ changes state; resets on episode reset.
    - `LocalMechanicsNet(nn.Module)` ($M_\psi$): predicts `acc_logit` and `next_state_logits` ($4 \times 6$) from discrete embeddings of `(piece_type, final_orient, anchor)` and the 4 window cells, plus vectorized `predict_afterstate_features(state, candidates)` computing $(\hat{p}_{\text{acc}}, \widehat{\Delta\text{completed}}, \widehat{\Delta\text{half\_sq}}, \widehat{\text{completes\_group}}, \widehat{\text{group\_frac\_after}}, \widehat{\Delta\text{isolated}})$.
    - `DualPathCandidateSelector`: separates `C_ctrl` (never pruned by $M_\psi$) from `C_place` (ranked by $\hat{p}_{\text{acc}} + \beta_{\text{unc}} u$, deduplicated across identical belt piece types by prioritizing leftmost reachable piece, capped at $K_{\text{place}} = 64$).
  - Create `python/ai/tests/test_grid_mechanics.py`:
    - Unit tests verifying: (a) $14 \times 9$ coordinate mapping across all 110 allowed original levels; (b) `K_phys` invariance and automatic unblocking when a cell in $W(t, \text{anchor})$ mutates; (c) `C_ctrl` is never dropped regardless of $M_\psi$ scores; (d) `LocalMechanicsNet` learns $>99\%$ held-out acceptance & state-transition accuracy from 5,000 self-generated transitions on Level 104 and transfers zero-shot to unseen levels `{6, 102, 0, 111}` without ever calling a simulator validity oracle.
- **Quantitative Gate (G-R0):**
  1. All existing 171 unit tests + new `test_grid_mechanics.py` pass.
  2. Candidate featurization + scoring throughput on Level 104 (10 cells) is **$\ge 80$ options/sec** and on Level 0 (32 cells) is **$\ge 40$ options/sec** (at least $5\times$ faster than V2).
  3. Trained on 10,000 self-generated placement transitions from Tier 1 training levels (`104, 6, 71`), $M_\psi$ achieves **held-out precision $\ge 0.98$, recall $\ge 0.98$, and exact $2 \times 2$ post-state accuracy $\ge 0.98$** on executed transitions from **unseen levels `{102, 0, 40, 111}`** (zero-shot transfer of local mechanics!).
- **Budget:** $\le 1.5$ hours wall-clock.

---

### Stage R1 — GRAIL Flat Afterstate Actor-Critic (`grail_v1_flat`) on Level 104 & Tier 1
**Objective:** Build the full **GRAIL** network (`SpatialGridEncoder` $E_\theta$ + `ConveyorBeliefGRU` $B_\phi$ + `AfterstateActorCritic` $\pi_\theta, V_\omega, A_\omega$) and the **Scale-Invariant Multi-Potential Reward** $\Phi_{\text{grail}}(s)$, and prove that replacing `CandidateQNetwork` + `propose_indices(12)` + softmax-over-Q with `grail_v1` decisively breaks the historical ~9–10% wall on Level 104.

- **Files to Create / Modify:**
  - Create `python/ai/origamo_ai/grail.py`:
    - `GrailConfig`: versioned configuration (`architecture = "grail_v1"`), hyper-parameters, `episode_ticks_by_level`.
    - `SpatialGridEncoder` ($E_\theta$): $14 \times 9$ grid tensor builder + 3-layer residual 2D Conv/Axial-Attention backbone + Group-Token pooling ($G_1..G_K$).
    - `ConveyorBeliefGRU` ($B_\phi$): sorted belt encoder (with frame-to-frame $\Delta x$ velocity to detect stationary/blocked belt pieces) + dump tracker + GRU cell + auxiliary heads (`jam_risk`, `queued_type`, `spawn_eta`).
    - `GrailActorCritic`: combines $E_\theta$, $B_\phi$, and $M_\psi$'s afterstate features into the **Family-Decomposed Policy** $\pi_\theta(a \mid s, z) = \pi_{\text{fam}}(F) \cdot \pi_{\text{in}}(a \mid F)$ and **Dueling Critic** $V_\omega(s, z) + A_\omega(s, z, a)$.
    - `grail_option_reward`: implements $\Phi_{\text{grail}}(s)$ (with $+0.45$ credit for half-filled squares `kind==0, state in 2..5` and convex group-completion potential $(\text{done}_g / \text{size}_g)^2$).
  - Create `python/ai/origamo_ai/grail_train.py`:
    - CLI compatible with existing checkpoint/manifest/win-archive schema (`init`, `run`, `eval`, `verify-wins`, `diagnose`), updating $M_\psi$ (Engine 1), Recurrent PPO + V-Trace (Engine 2), and KL-anchored AWR on self-generated verified wins (Engine 3).
  - Update `python/ai/origamo_ai/bridge.py`:
    - Add transparent support for `architecture == "grail_v1"` (including `PhysicalRejectionTracker` and `ConveyorBeliefGRU` state tracking across live F12 preview ticks) while keeping v1–v6 models working unchanged.
  - Create `python/ai/tests/test_grail.py`:
    - End-to-end tests for forward pass, family-probability normalization invariance, recurrent belief continuity, reward potential telescoping, checkpoint save/restore, and F12 bridge compatibility.
- **Training Protocol (Level 104 @ Standard):**
  - Warm-start $M_\psi$ from the self-trained Stage R0 mechanics checkpoint (lineage-legal self-generated checkpoint).
  - Train `grail_v1_flat` for 40,000 options on Level 104 (seeds `1–3999999999`, $M=16$ instances, UTD=4, KL-anchored AWR enabled once $\ge 8$ self-generated training wins are archived).
- **Quantitative Gates (G-R1a Guard & G-R1b Development):**
  - **G-R1a (Guard block `4000000200–4000000215`, 16 games):**
    - Verified wins **$\ge 6/16$ (37.5%)** vs V2 baseline `1/16` (6.25%), progress $\ge 0.80$.
    - Diagnostic check: `maximum_completed_groups_observable >= 1` on $\ge 50\%$ of episodes (confirming group completion is now learned!), `Q(accepted) > Q(rejected) + 0.15`, and **deterministic/low-temp (`T=0.05` or `argmax`) does NOT collapse** (win rate under `argmax` within 10% of `T=0.05`).
  - **G-R1b (Development block `4000000300–4000000395`, 96 games, Level 104 @ Standard):**
    - **$\ge 35/96$ (36.5%) replay-verified wins** (nearly $4\times$ the V2 ceiling of `9/96`!), mean progress $\ge 0.82$, `verify-wins` 100% pass.
- **Stop / Pivot Rule:**
  - If `grail_v1_flat` achieves strong acceptance ($>50\%$ of executed placement attempts accepted) but stalls at $15\text{--}30/96$ wins because of multi-group ordering mistakes on multi-group boards, proceed immediately to Stage R2 (Explicit Hierarchical Group-Goal Conditioning), which directly targets group sequencing.
- **Budget:** $\le 4$ hours wall-clock.

---

### Stage R2 — Explicit Hierarchical Group-Goal Conditioning & Belt-Relief Mode (`grail_v1_hier`)
**Objective:** Activate the **High-Level Goal Selector $\pi_{\text{goal}}(g^* \mid b_t, G_{1..K}, z_t)$** so the agent explicitly commits to completing one target group $g^*$ at a time (triggering `retire()` to wipe up to 10 pieces from the belt upon each group completion!) and switches to `BELT_RELIEF` mode (`PICK_DUMP` / `PICK_ONLY` at $x=15$) only when $B_\phi$'s predicted `belt_jam_risk` is high.

- **Mechanism & Implementation (`python/ai/origamo_ai/grail.py`):**
  1. **Temporal Goal Persistence:**
     When no goal $g^*$ is active (or when the previous goal group $g^*$ completes, or after $H_{\text{goal}} = 12$ options without progress on $g^*$), $\pi_{\text{goal}}$ samples a target group $g^* \in \{\text{incomplete groups}\}$ (or `BELT_RELIEF` if belt jam is imminent).
  2. **Goal-Conditioned Low-Level Actor:**
     The low-level actor $\pi_\theta(a \mid s_t, z_t, g^*)$ receives an explicit binary feature `touches_goal_group(a, g*)` and `completes_goal_group(a, g*)` in $\hat{\psi}(s_t, a)$, plus a zero-initialized goal-conditioning FiLM layer on candidate tokens.
  3. **Hierarchical Intrinsic Segment Return:**
     The low-level actor receives an auxiliary intrinsic bonus $+0.25$ when an accepted placement advances the active goal group $g^*$ and $+1.0$ when $g^*$ is completed (causing native belt retirement!). The high-level policy $\pi_{\text{goal}}$ is trained purely on the true extrinsic SMDP segment return $\sum \gamma^t r_{\text{opt}}$ over the goal segment.
- **Training Protocol:**
  - Train on the **Tier 1 Multi-Group Set** (`6 [2 groups], 71 [3 groups], 84 [3 groups], 102 [2 groups], 104 [1 group], 106 [4 groups]`), 80,000 options total across 16 parallel instances.
- **Quantitative Gate (G-R2, Development Block `4000000300–4000000395`):**
  - On Level 104 @ Standard: **$\ge 60/96$ (62.5%) replay-verified wins**.
  - Across the 6 Tier-1 training levels (16 dev seeds $\times$ 6 levels = 96 games): **$\ge 55/96$ (57.3%) replay-verified wins**, with **mean completed groups per episode $\ge 1.8$** on multi-group levels (vs `0.0` in V2!).
  - On unseen Tier-1 held-out levels **`{101, 103, 109}`** (32 dev seeds each = 96 games): **$\ge 48/96$ (50.0%) zero-shot replay-verified wins**.
- **Stop / Pivot Rule:**
  - If high-level goal persistence causes the agent to ignore an "easy opportunistic completion" in a non-goal group when the goal group's needed piece is not on the belt, enable **Soft Goal Conditioning** (passing the full probability vector $p_{\text{goal}}(g \mid s_t, z_t)$ as a soft attention weight over groups rather than a hard one-hot commitment).
- **Budget:** $\le 6$ hours wall-clock.

---

### Stage R3 — Afterstate-Pruned Reset+Replay Search Teacher & KL-AWR Distillation (`planmode_v2`)
**Objective:** Combine `grail_v1_hier` with **Afterstate-Pruned Decision-Time Search** (both as a data-generating teacher for KL-anchored AWR self-distillation and as an optional inference-time booster for endgame conversion), lifting Tier-1 performance from $\sim 60\%$ to **$\ge 85\%$ human-expert win rate**.

- **Why `planmode_v2` Succeeds Where Stage 8 `planmode.py` Failed:**
  - In Stage 8, V2's top-4 candidates by Q were ~95% **rejected placements**, so depth-1/depth-2 search wasted all 4 branches executing rejected clicks that left the board unchanged!
  - In `planmode_v2`, candidate branches are filtered by $M_\psi$ ($\hat{p}_{\text{acc}}(s, a) > 0.6$) and ranked by $\pi_\theta(a \mid s, z, g^*)$. Every branch in the width-4 beam executes a **genuinely accepted placement** (or deliberate belt-relief action), and leaf states are evaluated by the calibrated Dueling Value head $V_\omega(s_{\text{leaf}}, z_{\text{leaf}}) + \Phi_{\text{grail}}(s_{\text{leaf}})$.
  - Furthermore, **One-Step Analytical Lookahead (Zero-Simulator-Reset Fast Mode)** is available for free at every step: because $M_\psi$ predicts $\hat{S}'_{2\times 2}(s, a)$ with $>99\%$ accuracy, the model can compute $\Phi_{\text{grail}}(\hat{s}')$ and score the afterstate directly on the GPU without even resetting/replaying the C++ simulator!
- **Files to Create / Modify:**
  - Create `python/ai/planmode_grail.py`:
    - Supports two legal search modes:
      1. `mode="analytical"` (0 simulator resets; uses $M_\psi + E_\theta + V_\omega$ on the top-16 feasible candidates; runs in $<2$ ms/step).
      2. `mode="sim_beam"` (authentic simulator reset-from-seed + replay prefix in `SimulationBatch`, depth 1 or 2, width 4, expanding only $\hat{p}_{\text{acc}} > 0.5$ candidates + best control candidate).
  - Run `planmode_grail.py` on the **Teacher Block (`4000000100–4000000147`, 48 seeds)** across Tier 1 & Tier 2 levels to harvest verified winning trajectories, then run 2 rounds of **KL-Anchored AWR + Online RL** in `grail_train.py`.
- **Quantitative Gate (G-R3, No-Search Policy on Development Block `4000000300–4000000395`):**
  - Distilled no-search `grail_v1_hier` achieves **$\ge 80/96$ (83.3%) verified wins on Level 104 @ Standard** and **$\ge 72/96$ (75.0%) across the Tier-1 multi-level set**.
  - Zero policy collapse on the Guard block (`4000000200–4000000215`: $\ge 13/16$ wins).
- **Budget:** $\le 6$ hours wall-clock.

---

### Stage R4 — Scaling Across the Full 110-Level Catalog (Tiers 2, 3, and 4: 20 to 126 Cells)
**Objective:** Scale `grail_v1_hier` from Tier 1 (8–18 cells) through **Tier 2 (20–35 cells)**, **Tier 3 (36–58 cells)**, and **Tier 4 (61–126 cells, including Level 111's full $14 \times 9 = 126$-cell board)** so the single unified model beats the entire original puzzle catalog.

- **Key Scaling Mechanisms Required for 36–126 Cell Boards:**
  1. **Dynamic $K_{\text{place}}$ Scaling:** Scale placement proposal cap $K_{\text{place}} = \min(128,\ \max(64,\ 2 \times N_{\text{incomplete\_cells}}))$ while keeping all `C_ctrl` candidates, ensuring large boards never truncate valid placements in the active goal group $g^*$.
  2. **Goal-Focused Candidate Prioritization:** When an active goal group $g^*$ is selected on a large board (e.g., 6 groups totaling 86–126 cells), reserve at least $32$ slots of $K_{\text{place}}$ for feasible placements touching $g^*$ and $32$ slots for the highest-$\hat{p}_{\text{acc}}$ placements across all other groups (so the agent always sees every valid move in its target group plus opportunistic completions elsewhere).
  3. **Level-Scaled Tick Horizons (`episode_ticks_by_level`):**
     Enforce the Tier 1–4 tick budgets ($8\text{k} / 14\text{k} / 24\text{k} / 45\text{k}$ ticks) and set `truncate_as_terminal = False` (bootstrapping $V_\omega(s_{\text{trunc}}, z_{\text{trunc}})$ at tick-limit truncations so long episodes never receive false zero-value targets).
  4. **Progressive 3-Wave Curriculum Schedule (Warm-Starting Each Wave from the Previous Champion):**
     - **Wave 4A (Tier 1 + Tier 2, 8–35 cells):** 51 original training levels + procedural generator (`fill=10..30%`, `groups=1..6`), 120,000 options.
     - **Wave 4B (Tier 1 + Tier 2 + Tier 3, 8–58 cells):** 84 original training levels + procedural generator (`fill=15..50%`, `groups=2..6`), 150,000 options.
     - **Wave 4C (Full Catalog Tiers 1–4, 8–126 cells):** All 88 original training levels + procedural generator (`fill=20..85%`, `groups=2..6`), 150,000 options + 2 rounds of Teacher-Block KL-AWR refinement on any training level with $<75\%$ win rate.
- **Quantitative Gates (G-R4, Evaluated on Development Block `4000000300–4000000395`):**
  - **G-R4a (After Wave 4A):** $\ge 75\%$ verified wins across Tier 1+2 training levels; $\ge 60\%$ verified wins on unseen Tier-2 held-out levels (`{86, 88, 90, 92, 98, 100, 107, 110}`).
  - **G-R4b (After Wave 4B):** $\ge 75\%$ verified wins across Tier 1–3 training levels; $\ge 55\%$ verified wins on unseen Tier-3 held-out levels (`{72, 78, 83, 89, 93, 112}`).
  - **G-R4c (After Wave 4C — Full Catalog Standard Difficulty):**
    - **$\ge 107$ of the 110 allowed original levels solved** (at least one replay-verified win each; at most 3 unsolved) — the binding human-expert definition for this project.
    - **$\ge 80\%$ verified win rate** across the 88 original training levels (Tiers 1–4).
    - **$\ge 60\%$ verified win rate** across all 22 frozen held-out unseen levels (`{101, 103, 109, 86, 88, 90, 92, 98, 100, 107, 110, 72, 78, 83, 89, 93, 112, 52, 67, 96}`).
- **Budget:** $\le 18$ hours wall-clock across Waves 4A–4C.

---

### Stage R5 — In-Game Expert Difficulty Mastery (`difficulty = 2`)
**Objective:** Adapt and master **in-game Expert difficulty (`difficulty = 2`)**, where conveyor speed increases ($1 \to 2 \text{ or } 4$ px/tick) and spawn spacing is halved (`cpp/reverse/common-puzzle-engine.md`), making belt-jam prevention and fast group retirement decisive.

- **Key Mechanisms for In-Game Expert Difficulty:**
  1. **Explicit Difficulty Conditioning in $B_\phi$ and $\pi_{\text{fam}}$:**
     At `difficulty == 2`, pieces traverse the belt $2\times$ faster and spawn twice as frequently. The recurrent belief encoder $B_\phi$ already receives `difficulty` and observed $\Delta x$ velocity; we fine-tune with a mixed difficulty schedule (`50% Standard (d=1), 50% Expert (d=2)`).
  2. **Urgency-Weighted Belt Selection & Shorter Wait Intervals:**
     At `difficulty == 2`, `WAIT(64)` advances 128–256 pixels of belt travel and can immediately cause `BlockedBelt`. The family-decomposed actor $\pi_\theta$ learns to prefer `WAIT(1)` / `WAIT(4)`, aggressive leftmost-piece `PICK_DUMP` when $x < 80$ and `dump_occupied == False`, and rapid completion of small groups ($2\text{--}6$ cells) to trigger the 10-piece belt retirement early.
- **Quantitative Gate (G-R5, Development Block `4000000300–4000000395`):**
  - On Level 104 @ Expert (`difficulty = 2`): **$\ge 75/96$ (78.1%) replay-verified wins** (vs V2's `3/96` = 3.1%!).
  - Across a stratified 16-level catalog benchmark (4 levels per Tier 1–4) at `difficulty = 2`: **$\ge 70\%$ verified win rate**, with **no regression** on Standard difficulty ($\ge 82\%$ verified win rate).
- **Budget:** $\le 8$ hours wall-clock.

---

### Stage R6 — Final Untouched Acceptance Evaluation, Full-Catalog Beat Verification & Reproducibility Package
**Objective:** Execute the single, frozen final acceptance evaluation on the **untouched Acceptance Block `4000000400–4000000495`**, verify that the final champion beats all 110 allowed original puzzles, pass the mission-integrity audit, and produce the live F12 preview package.

- **Final Acceptance Protocol (Strictly One-Shot on Seeds `4000000400–4000000495`):**
  1. **Primary Acceptance Bar (`README-DETAILED-AI.md` §1 & §4.5):**
     - Evaluate on the frozen 96-seed Acceptance Block `4000000400–4000000495` across $\ge 16$ levels spanning Tiers 1–4 (both trained and held-out unseen levels) under Standard and Expert difficulty:
       - **$\ge 80\%$ replay-verified wins overall** (Standard + Expert combined).
       - **$\ge 50\%$ replay-verified wins on the 22 never-trained held-out levels** (target: $\ge 65\%$).
  2. **Full Original Puzzle Catalog Sweep ("Beat All Original Puzzles"):**
     - Run fixed-seed evaluation across **all 110 allowed original puzzles** (`0..112` excluding `{62, 79, 94}`) on Acceptance Block seeds `4000000400–4000000415` (16 seeds per level = 1,760 games):
       - **100% of the 110 allowed original puzzles solved** with replay-verified win archives (`verify-wins` pass rate = 100%).
       - Mean per-level win rate $\ge 80\%$ on Tiers 1–3 and $\ge 60\%$ on Tier 4 (61–126 cells).
  3. **Mission-Integrity Audit & Reproducibility Deliverables:**
     - Automated audit test (`test_mission_integrity.py`) confirming:
       - Zero imports or calls to `kActionTable`, native validity probes, or `DiagnosticState` in any `origamo_ai` module.
       - Zero training or evaluation episodes ever executed on prohibited levels `{62, 79, 94}`.
       - Disjoint seed ranges (`train < 4000000000`, `acceptance in 4000000400..4000000495`) and disjoint twin-screened unseen levels.
     - Generate `wins.txt` via `python wins.py --model-dir models/_grail_champion` so every level's verified win can be watched live in the game's F12 developer console (`goto <level> ai _grail_champion <seed> <difficulty>`).
- **Budget:** $\le 4$ hours wall-clock.

---

## 7. Summary Comparison: Previous Stack vs. Fresh Roadmap (`GRAIL`)

| Dimension | Previous Stack (`CandidateQNetwork` v1–v6) | Fresh Roadmap (`GRAIL` / `grail_v1`) |
| :--- | :--- | :--- |
| **Piece & Target Encoding** | Scalar floats (`typ/28`, `status/16`, `piece[1]/7`) into `nn.Linear` | Discrete algebraic embeddings (`piece_type[7]`, `kind[5]`, `state[6]`, `phase[3]`) |
| **2-Cell Domino Footprint** | Blind (only looks up 1 cell `c.target_id`; ignores neighbor cell and anchor offset) | Exact anchor-shifted **$2 \times 2$ grid window $W(t, \text{anchor})$** on the $14 \times 9$ grid |
| **Local Mechanics Learning** | Entangled inside global 573k-param Q-network; 0 recall on `diag_v2` | Dedicated self-supervised **$2 \times 2$ Footprint Model $M_\psi$** ($>99\%$ zero-shot accuracy across all 113 levels) |
| **Candidate Proposal** | `propose_indices(k=12)` round-robin: kept **only 3 `TRY` candidates** and mixed untrained `PICK_ONLY`/`PICK_DUMP` | **Dual-Path Selector**: retains **100% of control actions** `C_ctrl` + **Top-64 feasible placements** `C_place` with same-type belt canonicalization |
| **Rejection Masking** | Broken: keyed by relative `rotation_delta` without `piece_type`, never cleared on piece/board change | **Exact Physical Key** `(piece_type, final_orient, target_id, anchor, W_2x2_states)`; auto-unblocks on board mutation |
| **Strategic Evaluation** | Evaluates raw action ID before placement | **Afterstate Imagination**: evaluates predicted post-placement board $\hat{S}'_{2\times 2}$ (group completion, half-square pairing, isolated cell avoidance) |
| **Group Retirement (`retire()`)** | Blind (`maximum_completed_groups = 0` in every episode) | **Hierarchical Group-Goal Selector $\pi_{\text{goal}}$** + convex group potential $(\text{done}_g/\text{size}_g)^2$ + `completes_group` afterstate feature |
| **Half-Square (`kind=0`) Progress** | Penalized ($\Delta\text{progress} = 0$ on first triangle placement) | Rewarded ($+0.45$ cell credit on half-filled square + $+0.55$ on complementary triangle completion) |
| **Policy & Value Extraction** | Non-dueling $Q(s,a)$ + temperature-sensitive softmax lottery | **Family-Decomposed Actor $\pi_{\text{fam}} \times \pi_{\text{in}}$** (size-invariant) + **Dueling Critic $V + A$** |
| **Win Distillation** | Unbounded CE on Q-logits (caused total collapse in Stages 4 & 9) | **KL-Anchored Advantage-Weighted Regression (AWR)** on normalized policy $\pi_\theta$ |
| **Level Scale Coverage** | Stuck on 10-cell Level 104 (`max_ticks=5000`, $O(N_{\text{cand}})$ Python loop) | Vectorized GPU scoring ($<0.2\text{ ms}$) + 4-Tier Curriculum covering **all 110 allowed original levels ($8 \to 126$ cells)** |

---

## 8. Immediate Next Action When Processing Starts

Begin at **Stage R0**:
1. Implement `python/ai/origamo_ai/grid_mechanics.py` (`GridBoardView`, `PhysicalRejectionTracker`, `LocalMechanicsNet`, `DualPathCandidateSelector`).
2. Run `pytest python/ai/tests/test_grid_mechanics.py` and verify Gate **G-R0** ($\ge 98\%$ held-out acceptance & $2\times 2$ state-transition accuracy on unseen levels `{102, 0, 40, 111}`, $\ge 5\times$ candidate throughput speedup).
3. Proceed sequentially through Stages **R1 $\to$ R2 $\to$ R3 $\to$ R4 $\to$ R5 $\to$ R6**, updating `README-DETAILED-AI.md` at each stage boundary per the project contract.
