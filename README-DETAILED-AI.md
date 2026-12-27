# Origamo AI — Detailed Reference (current roadmap + compact history)

**Audience: AI agents.** This is the single source of truth for the AI part of the project:
mission, binding rules, current state, the **current GRAIL roadmap** (`ROADMAP-AI.md`), the
historical HBAC line, and a compact history of what is already closed. The pre-rewrite full
history is archived at `.tmp/README-DETAILED-AI-v9-full-history.md` (history only; do not
reconstruct current state from it). Engine/port details live in `README-DETAILED.md`;
human-facing build/run in `README.md`.

**New-thread contract:** read §1–§4 before acting. When a stage ends, update §3 (current state),
§4 (roadmap/gates), §5 (history, one line per closed stage) — in the same working-tree change as
the stage's work. Touch root `README.md` only when human-facing facts change.

**Autonomous mode (2026-11-01 user directive):** the agent also holds the user decision role for
stage transitions, GO/NO-GO, budgets, arms, levels, and seeds, and runs uninterrupted until the
acceptance bar or a genuine hard blocker. It does not ask “go stage N”. Read §2.10 before acting.
A user prompt is a manual-inspection override.

---

## 1. Mission (fixed — do not dilute or replace)

Build an AI agent that learns to play Origamo **from scratch** through its own interaction with the
authentic native simulator, reaching **expert human-level play**: reliable, replay-verified
victories on previously unseen seeds AND levels, under both Standard and the game's Expert
difficulty setting. In-game Expert is a coverage axis, not the definition of success.

“From scratch” means:
- randomly initialized at the lineage origin; learning only from self-generated experience and
  simulator interaction (later stages may warm-start from our own self-trained checkpoints);
- no hand-coded strategy, no encoded solution sequences, no expert demonstrations, no hidden game
  answers;
- **no placement-validity oracle**, no oracle-derived masks: the simulator returns real outcomes
  only after the agent acts; known replays and the victory fixture
  (`cpp/simulator/fixtures/level0_seed5.replay`) are engine tests only, never policy targets;
- normal observations and structurally valid candidate enumeration are allowed (they define what
  the agent can see/attempt, not what will succeed);
- the native Origamo simulator stays authoritative; never simplify or silently change rules.

Success is measured by learned gameplay (fixed-seed evaluation, verified wins, generalization),
not code volume, loss curves, or plausible-looking curves. Zero wins means not achieved.

**Current operational bar:** ≥80% replay-verified wins on the frozen acceptance block
**4000000400–4000000495** (96 seeds, ≥12 levels, Standard + in-game Expert); ≥50% verified wins on
never-trained levels; every claimed win `verify-wins`-checked; mission-integrity audit; reproducible
package. The bar is unchanged.

**Binding human-expert definition (2026-11-02):** solve **≥107 of the 110 allowed original puzzles**
(at most 3 unsolved) across Tier 1–4 sizes, under Standard and in-game Expert, plus generalization
to unseen generated levels. This is a coverage definition, not a substitute for the acceptance bar:
both apply. Recorded in §4.5 and `ROADMAP-AI.md`.

## 2. Binding directives and discipline

1. **Prohibited puzzle set {62 Wise Men, 94 Click, 79 Heaven}: never used for training OR
   evaluation/tests.** They share the structure signature (8 targets, kinds {1×2,2×2,3×2,4×2}) and
   94/79 are structural replays of 62. Screen every candidate level with the twin scan
   (`python/ai/info/stage6_twinscan.py`). Known twin groups {17,64}, {29,87}, {52,96} must never
   both sit in one held-out set. Standard base level: **104 (You)**.
2. **Agents never run `git commit`/`git push`.** The user commits manually. In autonomous mode this
   remains true unless the user explicitly orders a commit in a prompt.
3. **Training console:** starting a training run may open the developer console for the user
   (`devlog_bridge.py --root <sweep-root>` + `devlog.py --model-dir <root>/_live`; for `learn.py`
   point `devlog.py` at the model dir). **Never close user windows**; the user closes them. Headless
   → run with logs and give exact full-path commands.
4. **One stage at a time, self-approved in autonomous mode.** The agent selects the next stage,
   writes arms/budget/metrics/stop-rules in §4 BEFORE launch, executes, and records the verdict.
   Keep diagnosis / architecture decision / implementation / training-evaluation separate. No
   speculative redesign during diagnostic-only tasks. No silent budget extensions: write any
   extension in §4 before using it.
5. **Evidence discipline:** closed-loop held-out results and replay-verified wins only
   (`verify-wins` before ANY win claim). Offline proxies are diagnostics only; report means and
   uncertainty; wins separated from progress; ties count against the claimed effect; never select
   winners from partial progress; compare policies on identical held-out cases; training/eval seed
   ranges disjoint.
6. **Preservation:** versioned architectures; old checkpoints stay loadable; incompatible changes
   are new arms, never silent overwrites; model dirs/journals/telemetry stay local (gitignored).
7. **Level-scale hygiene:** every level entering training/held-out passes the twin scan; eval levels
   pass a candidate-count cost check (`probe_level.py`); big boards are an explicit deferral until
   cost-probed.
8. **Measurement corrections in force:** piece counts are NOT `Σ(kind+1)` (real accepts per solve:
   62-class→6, 104→9–12, 6→10); progress counts completed records; an accepted placement can reset
   earlier record state (negative progress is real); the native simulator exposes **no state
   snapshot/clone** (reset-from-seed + replay is the only reconstruction path).
9. **Warm-start lineage:** new stages initialize from the best existing self-trained checkpoint of
   the matching architecture (V2 for v6 work, A4 for v4 work). New modules are zero-init so a
   warm-started arm reproduces its base at initialization; base checkpoints stay frozen as paired
   anchors and are never overwritten. External checkpoints/demos remain forbidden.
10. **Autonomous operating contract:** the agent holds the user role for roadmap decisions and
    runs uninterrupted. Autonomy does **not** override mission integrity (§1), evidence discipline
    (§2.5), anchor preservation (§2.6/§2.9), the acceptance bar, or the no-commit rule. If the
    predeclared line and its fallback both fail, the agent reports “blocked” with evidence and may
    pivot to a different legal line; it never lowers the bar or claims partial progress as success.
    A user prompt pauses autonomy.
11. **Block ledger (prevent reuse bias):**
    - **screening:** 4000000000–4000000095 (already used; diagnostics only)
    - **teacher:** 4000000100–4000000147 (search/data generation; never eval)
    - **guard:** 4000000200–4000000215 (dose/architecture selection)
    - **development:** 4000000300–4000000395 (stage gates; already used for T=0.05/G1)
    - **acceptance:** 4000000400–4000000495 (**untouched**; final bar only)
    No training or model selection on the acceptance block.

## 3. Current state (cold start)

**Current measured champion (2026-11-02):** `python/ai/models/_grail_r11c` (`grail_v1`, 14,000
options, greedy family extraction):
- **60/96 (62.5%) verified wins on the development block** 4000000300–4000000395 (mean progress
  **0.947**, Q-gap **0.515**)
- **9/16 (56.25%) verified wins on the guard block** 4000000200–4000000215 (mean progress
  **0.931**, Q-gap **0.525**)
- **301/301 archived wins replay-verified** (`verify-wins`).

**Historical best non-GRAIL anchor (2026-11-01):** `candidate_recurrent_v6`, 6,000 options,
softmax T=0.1 (T=0.05 is an alternative extraction with
higher progress but a near-disjoint win set):
- **9/96 verified wins on the development block** 4000000300–4000000395
  (progress 0.719 at T=0.1; 0.748 at T=0.05, only 1 shared win seed)
- **3/96 verified wins at in-game Expert** (difficulty 2, progress 0.618)
- A4 (`v4+rejh`) anchor: 3/96 on the same standard protocol; its historical 5/48 is a lucky draw
  (re-rolls 5→3→1).

**GRAIL line (2026-11-02; active roadmap = `ROADMAP-AI.md`):**
- **R0 representation — PASS.** `M_psi` (factorized 2×2 mechanics) reaches precision 1.000,
  recall 0.9989, exact 2×2 post-state 0.9998 on unseen 102/0/40/111; 13.5–24.4× faster than V2;
  zero key conflicts; code table 112/112 identified from `board_changes`.
- **R1 flat afterstate actor-critic — FAIL.** Guard 0/16 (need ≥6/16); dev 6/96 (need ≥35/96);
  progress 0.697 (need 0.82); Q-gap 0.029 (need >0.15); 2 verified training wins in 40,000
  options. This is **below V2's 9/96**, so the initial flat GRAIL arm did not break the wall.
- **R1.1 bugfix + control/chainability pass — PASS.** Fixed the 6 R1 implementation bugs plus the
  3 `DUMP_BLOCKED` / off-screen `PICK` / half-square chainability defects: guard **9/16 (56.25%)**
  (need ≥6/16, progress **0.931**, group completion **56.25%**, Q-gap **0.525**); dev **60/96
  (62.5%)** (need ≥35/96, progress **0.947**, Q-gap **0.515**); **301/301** archived wins
  replay-verified.
- Consequence: **`models/_grail_r11c` (14k checkpoint) remains the balanced reference**, beating V2
  (`9/96` dev, `1/16` guard) by **6.67× on dev and 9× on guard**. **`models/_grail_r2c` now holds
  the Level-104 record (67/96)** but fails the multi-level/unseen gates, so no arm passes the full
  bar yet.
- **R2 hierarchical goals — FAIL; R2.1 bugfix pass — FAIL (gates).** *(Pre-fix: the R2.x loops had a
  belt-velocity bug, so these numbers are lineage only; see §4.12.)* The first 80k arm
  `models/_grail_r2` collapsed to dump-only play (goal gradients corrupted the shared encoders).
  The fixed arm `models/_grail_r2b` (detached goal head, normalised segment advantages, goal LR
  1e-4, gated belt relief) recovered fully — 10k screening 4/4 and PLACE probability 0.86 — and
  finished 80k with **368/887 training wins (41.5%)**, **483/483** verified wins, Level 104
  **53/96**, six Tier-1 levels **41/96** (groups 1.7875), unseen `{101,103,109}` **30/96**. All
  three gates miss, and the §4.8 extension band is not met (6-level 41 < 44, unseen 30 < 39), so
  no extension was launched. Level 102 is the main weak point (1/16 dev, 26 training wins).
  Details in §4.8–§4.9. `R1.1` remains the measured champion.
- **R2.2 architecture-completion pass — FAIL (gates); Level-104 record.** *(Pre-fix; see §4.12.)*
  Closed the three
  spec-vs-code gaps (aux jam/queued/demand heads, domino + SE + axial encoder, full 2×2 window).
  Training 210/650 wins (32.3%); **333/333** wins verified. Gates: Level 104 **67/96 (69.8%) —
  PASS and a new Level-104 record** (R1.1 was 60/96), but six-tier level set **42/96** (groups
  1.625) and unseen **22/96** fail. No extension was launched; the full report was sent and user
  allowance is required (§4.8/§4.10). Level 102 (2/16) and unseen 103 (6/32) remain the weak
  points.
- **R2.3 coverage / belt-survival pass — FAIL (gates), strongest coverage arm.** *(Pre-fix; see
  §4.12.)* User-approved targeted pass (no extension): 15-level curriculum with 2× `6`/`102`,
  `k_place=96`, LR `5e-5`, WAIT-into-jam penalty `0.1`, earlier relief; warm start `_grail_r2c`. Training 179/573 wins
  (31.2%); **323/323** verified. Gates: Level 104 **63/96 PASS** (progress 0.952), Tier-1
  **46/96** with **1.95 groups PASS**, unseen **41/96** (from 22). Remaining blockers: Level 103
  (`6/32`), `6` (4/16), `84` (6/16). The advisory extension band is **fully met**, but no
  extension is launched without explicit user approval (§4.8/§4.11). Generated-level OOD check
  (10 × 30%-fill = 38 cells, 16 seeds each): **9/160 wins (5.6%)**, progress **0.859** — Tier-3
  scaling gap, not the R2 gate.
- **R2.4 belt-velocity bugfix retrain — FAIL (gates), mixed trade-off.** The R2.x loops diffed
  `prev_positions` against the option's own end state, so belt velocity was always 0,
  `is_stationary` always 1, the WAIT-into-jam penalty and aux jam labels were wrong, and the belief
  encoder lost the movement signal. Fixed to store each option's **start** state in
  `grail_train.py` (run + eval) and `bridge.py`; `BELT_RELIEF` now persists while pressure remains in
  both train and bridge. Regression tests added; targeted suites **52 passed**. Arm `_grail_r2e`
  warm-started from `_grail_r2c` with the exact R2.3 recipe (17 entries, `k_place=96`, LR `5e-5`,
  jam penalty `0.1`), 80k. Gates: Level 104 **53/96 FAIL**, Tier-1 **49/96** (need 55) with
  **1.9125 groups PASS**, unseen **49/96 PASS**; **318/318** verified. Generated 30% OOD
  **2/160** (pre-fix 9/160). The fix improves unseen/generalization but loses the Level-104
  specialization; a fresh-init retrain is the logical next test (§4.12). All R2.1–R2.3 numbers
  above are pre-fix.
- **R2.5 fresh-init retrain — FAIL (gates); hypothesis rejected (2026-11-03).** Arm `_grail_r2f`,
  fresh random init (`--from` omitted) with the exact R2.4 recipe, 80k options: **241/574** training
  wins (42.0%); Level 104 **54/96**, Tier-1 **22/96** (groups **1.20**), unseen **25/96**;
  **335/335** verified. Removing the warm start does **not** recover Level 104 and collapses
  multi-level/unseen coverage (unseen 25 vs R2.4's 49; Level 102 0/16), so the R2.4 regression was
  **not** a warm-start/feature mismatch — the warm-start lineage carries real capability. Details
  §4.14.
- **R3 afterstate-pruned search + KL-AWR distillation — FAIL (gates) (2026-11-03).** Built
  `python/ai/planmode_grail.py` (modes `analytical` + `sim_beam`); teacher-block harvest 119→148 wins
  (41.3%→51.4%) with all archives `verify-wins`-checked (129/129); AWR seed + KL anchor wired into
  `grail_train.py` (`--awr-from/--awr-weight/--awr-kl`). Two distillation rounds to 80k options:
  Level 104 **54→57/96**, Tier-1 **47→46/96**, guard **9→11/16** (best guard of any GRAIL arm);
  **880/880** verified. All gates fail (need 80/72/13). Details §4.15.
- **R1–R3 root-cause inspection — 3 root causes found (2026-11-04, read-only).** Every claim measured
  on the real arms; **no repository file modified** and the win-archive counts are unchanged.
  **(1) `k_place=96` is a hard ceiling on the larger boards** — only 26–43% of board cells are reachable
  per decision and the action set is *empty* in 7–39% of decisions; widening to 384 at eval with the same
  weights takes Level 102 from 7/32 to **16/32** and Tier-1 **49→53/96**. **(2) The actor's policy
  gradient is 5.5% of the update** (value 36.5%, AWR 45.6%) and the global `max_grad_norm=5.0` clip
  scales every gradient by 0.122 against a measured \|g\| of 41. **(3) R3's distillation was inert** — the
  teacher buffer was silently evicted by the pre-existing `win_buffer[-2048:]` cap (Levels 6/71 dropped
  in round 1, 6/71/84 in round 2; teacher data gone after ~58 of 656 online wins), the AWR weight is
  critic-error dominated (median weight 0.12), and the KL anchor has exactly zero gradient at round
  start. **(4) Model selection was never done** — 42–43 snapshots per arm, only the last evaluated; the
  48k checkpoint of `_grail_r2e` scores 33/48 on Level-104 dev vs the pinned final's 26/48. Refuted: the
  `max_options=600` cap, the eval temperature, and the goal sampling rule. Details §4.16.

**Diagnostic (decisive, V2):** with argmax/global selection V2 collapses to 0/8, completion 0.334,
acceptance 0.0106. `Q(accepted)=0.1107` vs `Q(rejected)=0.1129` (no separation), acceptance
recall 0, and `maximum_completed_groups_observable = 0` in every episode. Q-to-return correlation
is 0.734: **value is informative; action ranking and group/outline sequencing are not.**
The GRAIL R1 one-step greedy-afterstate diagnostic (0/16 at 0.775–0.819 progress) confirms the
remaining bottleneck is multi-step belt/piece sequencing, not local placement prediction.

**Formulation status:** the candidate-option Q family is **blocked at ~9–10% on level 104**.
Search deployment, CE/KL distillation, group/goal/acceptance heads, temperature/mixture, and rank
rules all failed their predeclared gates (§5). The flat GRAIL actor also failed its R1 gate. Do not
retry the closed lines; continue with R2/R3.

**Environment:** Python 3.13, NumPy 2.5, Torch 2.7 + CUDA, `origamo-ai` installed editable, native
`origamo_sim_native.dll` built. Tests after the R2.4 bugfix: targeted contracts
(`test_grid_mechanics.py`, `test_grail.py`, `test_bridge.py`) → **52 passed**. The full suite keeps
the pre-existing `test_analysis.py::test_concurrent_archive_updates_are_locked_and_retained`
archive-lock timeout (unrelated to R0/R1/R2).

**Artifact roots:** `models/_grail_r0` (mechanics), `_grail_r1c` (R1 arm), `_grail_r11c` (R1.1
arm; 14k checkpoint pinned), `_grail_r2` (broken R2 arm, lineage), `_grail_r2b` (R2.1 multi-level
arm), `_grail_r2c` (R2.2 architecture-complete arm, Level-104 record), `_grail_r2d` (R2.3 coverage
arm, pre-fix), `_grail_r2e` (R2.4 post-fix arm), `_grail_r2f` (R2.5 fresh-init arm), `_grail_r3`
(R3 distilled arm, 80k), `_grail_r3_teacher` (R3 teacher buffers `buffer_teacher*.pt` + win archives),
`_stage9/diag_v2.json` (teacher/acceptance diagnostic). The pre-GRAIL stage checkpoints were removed in
the 2026-11-03 cleanup; their measured results remain in §5. Tools listed in §6.

**Next action:** the R1–R3 root-cause inspection (§4.16) closed the question of *why* the stages
under-delivered: the candidate set was capped, the actor's gradient share was 5.5%, and R3's
distillation was inert — this was not a modelling failure. **R4 is therefore re-scoped before it
starts**: it must (a) train *and* evaluate with a board-sized candidate set (`k_place` 256–384, or
`k_place = f(T)`), (b) split the actor's optimiser and grad-norm clip from the critic's, (c) log pruning
telemetry and per-term gradient norms, and (d) select the checkpoint by ladder on the dev block with
confirmation on a second block. Search/AWR work is deferred until (a) and (b) are in place, because it
was optimising an already-capped action set. No retrain is launched automatically; user direction is
required. Champions unchanged: `_grail_r2c` (Level-104 record 67/96), `_grail_r11c` (balanced 60/96 dev),
`_grail_r2e` (best unseen 49/96).

## 4. Roadmaps, stages, gates

**Active plan: GRAIL v1 (`ROADMAP-AI.md`).** The stage ledger is §4.3, the executed stage records
are §4.6 (R0) and §4.7 (R1), and the success definition is §4.5.

**Historical predecessor: HBAC (stages 11–15).** The model/training text in §4.1–§4.2 and the
stages 11–15 table in §4.3 are kept for lineage only; they are not the active plan.

**Why HBAC was proposed.** The diagnostic says the bottleneck is not value estimation but **action ranking
under partial observability plus multi-step group/outline sequencing**. The current model uses a
depth-1 Q torso and a softmax lottery. HBAC replaces the policy with an explicit actor, adds a
learned belief over the hidden conveyor, and adds a high-level goal selector over visible groups.
A learned world model is an auxiliary representation/planning component, not the product.

### 4.1 Model

```
visible state + executed option event
        │
        ▼
Belief encoder (GRU/SSM) ──► z_t  (belief over board + hidden conveyor)
        │                         │
        │                         ├── auxiliary heads: next visible summary, reward,
        │                         │   terminal, Δgroup completion, next spawn type
        │                         ▼
        │            High-level Goal Selector (every K options / at group completion)
        │                actions: visible target group / no-goal / dump
        │                         │ goal embedding g
        ▼                         ▼
Placement Actor π(a | z_t, g, candidates) ──► option
        │
Placement Critic V(z_t, g) / Q(z_t, g, candidate)
```

- **Belief encoder:** recurrent latent over observations and executed-option events. Trained
  self-supervised on own replay. Predicts observable outcomes only; never reads hidden state/RNG.
- **Placement actor:** explicit categorical policy over the enumerated candidates, conditioned on
  belief and goal. Does **not** use softmax-over-Q as the only extraction; Q/advantage is an
  auxiliary critic.
- **Goal selector:** discrete policy over visible target groups/outlines (plus no-goal/dump),
  trained with segment return; temporal abstraction (a goal persists until completion/timeout).
- **World model (auxiliary):** same belief/prediction stack; may be used for imagination/MPC after
  prediction is validated. Optional in Stage 12, explicit in Stage 13.
- **Warm start:** initialize the visible-state encoder/candidate trunk from V2 where compatible;
  new actor/critic/goal/belief heads are zero-init or fresh. V2 stays the frozen baseline.
- **Data:** own replay and verified wins only. Search is allowed as a diagnostic/teacher, never as
  the deployed policy.

### 4.2 Training

- Self-play on level 104@Standard first; then twin-free levels and in-game Expert.
- Actor-critic: PPO/clipped A2C over option-level transitions, with belief recurrence; critic
  bootstraps from the existing `terminal_potential` reward. No external demonstrations.
- High-level: REINFORCE/PPO over goal segments, reward = progress/victory over the segment.
- World-model aux: smooth-L1/CE on next visible summaries, reward, terminal, Δgroup; optional
  latent-imagination loss.
- Checkpoints, telemetry, replay stay in the model dir; anchors are never overwritten.

### 4.3 Stages, gates, budgets (predeclare before each launch)

#### GRAIL line (`ROADMAP-AI.md`) — executed stage ledger

| stage | verdict | measured evidence |
|---|---|---|
| **R0** representation | **PASS** | precision 1.000, recall 0.9989, exact 2×2 0.9998 on unseen 102/0/40/111; 379k/527k options/s vs V2 28.1k/21.6k (13.5×/24.4×); 0 key conflicts; 112/112 code-table entries identified |
| **R1** flat afterstate actor-critic | **FAIL** | guard **0/16** (need ≥6/16), dev **6/96** (need ≥35/96), progress 0.697 (need 0.82), Q-gap guard 0.029 / dev 0.026 (need >0.15); 2 verified training wins; below V2 (9/96) |
| **R1.1** R1 bugfix pass | **PASS** | six R1 bugs + 3 control/chainability fixes; guard **9/16 (56.25%)** (need ≥6), progress **0.931**, group completion **9/16 (56.25%)**, Q-gap **0.525**; dev **60/96 (62.5%)** (need ≥35/96), progress **0.947**, Q-gap **0.515**; **301/301** archived wins verified |
| **R2** hierarchical group goals | **FAIL** (implementation) | 80k arm `_grail_r2` collapsed to dump-only: every checked checkpoint from 10k onward had PLACE family probability 0.0 and 0 board progress; **0/4** on Level-104 dev seeds vs **3/4** for the warm start. Goal logits exploded (0.17/0.13 → +38.6/−13.1 by 6k). Diagnosis/fix in §4.9. |
| **R2.1** R2 bugfix pass | **FAIL** (gates, pre-fix) | *(belt-velocity bug; §4.12)* bug fixed and recovery confirmed, but gates miss: Level 104 **53/96** (need ≥60), Tier-1 6-level **41/96** (need ≥55) with **1.7875** groups (need ≥1.8), unseen `{101,103,109}` **30/96** (need ≥48); **483/483** wins verified; §4.8 extension band not met (41 < 44, 30 < 39) so no +80k extension |
| **R2.2** architecture-completion pass | **FAIL** (gates, pre-fix) | *(belt-velocity bug; §4.12)* aux heads + domino/SE/axial encoder + full 2×2 window; 210/650 training wins (32.3%); Level 104 **67/96 (69.8%, new 104 record)** but Tier-1 6-level **42/96** (need ≥55) with **1.625** groups (need ≥1.8) and unseen **22/96** (need ≥48); **333/333** wins verified; extension not launched — report sent, user approval required |
| **R2.3** coverage/belt-survival pass | **FAIL** (gates, pre-fix) | *(belt-velocity bug; §4.12)* broader 15-level curriculum + 2× 6/102 + `k_place=96` + LR 5e-5 + WAIT-into-jam penalty + earlier relief; 179/573 training wins (31.2%); Level 104 **63/96 (PASS)**, Tier-1 **46/96** (need 55) with **1.95 groups (PASS)**, unseen **41/96** (need 48); **323/323** verified; advisory band now met but extension requires user approval — report sent |
| **R2.4** belt-velocity bugfix retrain | **FAIL** (gates) | fixed `prev_positions` (store option **start**) in run/eval/bridge and `BELT_RELIEF` staleness; review fixes #1–#3 applied; **52** targeted tests. Arm `_grail_r2e`, warm start `_grail_r2c`, exact R2.3 recipe, 80k; **172/542** training wins; Level 104 **53/96** (FAIL), Tier-1 **49/96** with **1.9125** groups (wins FAIL, groups PASS), unseen **49/96 (PASS)**; **318/318** verified; generated 30% **2/160**. Fresh-init retrain is the next test (§4.12) |
| **R2.5** fresh-init retrain | **FAIL** (gates) | fresh random init (no `--from`), exact R2.4 recipe, arm `_grail_r2f`, 80k; **241/574** training wins (42.0%); Level 104 **54/96** (FAIL), Tier-1 **22/96** (need 55) with **1.20** groups (FAIL), unseen **25/96** (need 48) (FAIL); **335/335** verified. Hypothesis rejected: removing the warm start does not recover 104 and collapses multi-level/unseen coverage (§4.14) |
| **R3** afterstate-pruned search + KL-AWR | **FAIL** (gates) | built `planmode_grail.py` (`analytical`/`sim_beam`); teacher-block harvest 119→148 wins (41→51%), archives verified 129/129; AWR seed + KL anchor wired into `grail_train.py`. Two rounds to 80k: Level 104 **54→57/96**, Tier-1 **47→46/96**, guard **9→11/16**; **880/880** verified. Gates need 80/72/13; teacher too weak for the bar (§4.15) |
| **Audit** R1–R3 root-cause inspection | **3 root causes found** | read-only; every claim measured on the real arms (repo untouched, archive counts unchanged). (1) `k_place=96` caps the big boards — Level 102 7/32 → **16/32** at `k_place=384` with the same weights, Tier-1 49→53/96. (2) actor policy gradient = **5.5%** of the update (value 36.5%); the global clip scales every gradient by 0.122. (3) R3 distillation inert — teacher buffer evicted by `win_buffer[-2048:]`, AWR weight median 0.12, KL anchor 0 gradient. (4) model selection never done: `_grail_r2e` @48k = 33/48 vs the pinned final's 26/48 on Level-104 dev. Refuted: the `max_options` cap, eval temperature, goal sampling (§4.16) |
| **R4** full 110-level scaling | not started | — |
| **R5** in-game Expert | not started | — |
| **R6** final acceptance | not started | — |

#### Historical HBAC line (superseded by GRAIL; kept for lineage)

| stage | build | gate | budget |
|---|---|---|---|
| **11** | Belief + **flat** placement actor-critic on 104@0 (no hierarchy). Warm-start V2 trunk; explicit actor; belief aux. | **G11a:** held-out prediction error beats no-belief; closed-loop dev ≥9/96 wins, progress ≥0.709 (no regression). **G11b:** dev ≥12/96, ≥3 wins on base-loss seeds, ≤1 base win lost, progress ≥0.709. | ≤6 h |
| **12** | **Hierarchical** goal selector over visible groups; low-level actor conditioned on goal; V2 low-level control arm. | **G12:** dev ≥16/96 verified, ≥3 new, ≤1 base lost, progress ≥0.72; then guard 4200–4215 no regression. | ≤10 h |
| **13** | **World model** (RSSM) + latent planning/imagination on the Stage-12 policy, if Stage 11 prediction is strong. | **G13:** dev ≥20/96 verified, progress ≥0.72; otherwise skip and keep Stage 12. | ≤12 h |
| **14** | Generalization: twin-free levels (start 6/102/104), in-game Expert, cost-probed catalog; freeze the final split. | **G14:** ≥50% verified on trained multi-level set, ≥25% on unseen levels, Expert included. | ≤24 h |
| **15** | Final acceptance on the untouched block 4400–4495. | **G15:** §1 bar (≥80% on ≥96 seeds/≥12 levels, ≥50% never-trained), verify-wins, audit, repro. | ≤4 h |

Ties and partial progress do not count. Every claimed win is `verify-wins`-checked. No silent
budget extension; if a stage hits its cap, stop and report.

### 4.4 Pivot / stop rules

- If **G11a** fails prediction or closed-loop regression, drop the belief aux and run G11b on V2
  features; do not over-invest.
- If **G11b** fails (flat actor <12/96), try a **residual actor** on the frozen V2 critic
  (bounded, zero-init); if that still fails, report the formulation blocked.
- If **G12** fails, run the hierarchical selector with the frozen V2 low-level as a control; if it
  still fails, go to G13 only if the world model predicts well; otherwise report blocked.
- If **G13** fails, close the world-model line; do not add more heads or retry closed lines.
- If **G14** plateaus below 25% unseen-level wins, report the gap rather than lowering G15.

### 4.5 What would count as success

A single self-trained model (plus optional learned belief/world model, no oracle) that:
- solves **≥107 of the 110 allowed original puzzles** (at most 3 unsolved) — the binding
  human-expert definition,
- wins ≥80% of the frozen 96-game/12-level acceptance set (Standard + Expert),
- wins ≥50% on never-trained levels,
- has every win replay-verified,
- passes the mission-integrity audit and ships a reproducibility package.

### 4.6 GRAIL Stage R0 record (2026-11-02) — **PASS**

**Objective.** Remove the three pre-RL bottlenecks: exact 14×9 / 2×2 footprint representation,
state-aware physical rejection memory + dual-path candidate reduction, and a self-supervised
local-mechanics model `M_psi`.

**Build.**
- `python/ai/origamo_ai/grid_mechanics.py`: `GridBoardView` (14×9 mapping, anchor-shifted 2×2
  windows, physical keys), `PhysicalRejectionTracker` (per-lane, signature-keyed, auto-unblocking),
  `LocalMechanicsNet` (factorized acceptance/state model; flat variant retained for ablation),
  `DualPathCandidateSelector` (all control actions kept; placements deduplicated + Top-K),
  `predict_afterstate_features` (completed cells, half-square, group completion, group fraction,
  isolated singletons).
- `python/ai/origamo_ai/grid_mechanics_r0.py`: collect → train → evaluate → G-R0 report.
- `python/ai/tests/test_grid_mechanics.py`: 7 tests.

**Protocol.**
- Collection: only executed `TRY`/`TRY_SELECTED` transitions via the authentic simulator; random
  exploratory policy; no placement-validity oracle.
- Train: 10,000 transitions from Tier-1 levels `104, 6, 71`; 400 epochs; batch 512; AdamW 1e-3;
  focal BCE + 4-cell post-state CE + self-supervised code-table CE. The code table is installed
  by smoothed majority vote from `board_changes` (changed empty cell → queried code; completed
  half-square → complement). No `kActionTable` read.
- Eval: 4,002 executed transitions from unseen `102, 0, 40, 111` (1,000/level + collection tail).

**G-R0 gate.**

| requirement | measured | result |
|---|---|---|
| held-out acceptance precision ≥0.98 | **1.000** | PASS |
| held-out acceptance recall ≥0.98 | **0.9989** | PASS |
| exact 2×2 post-state accuracy ≥0.98 | **0.99975** | PASS |
| Level 104 throughput ≥80 options/s | **379,513/s** | PASS |
| Level 0 throughput ≥40 options/s | **527,381/s** | PASS |
| ≥5× faster than V2 | **13.5× / 24.4×** (V2 28,088 / 21,611) | PASS |
| all existing tests + new tests | 7/7 new; 179 passed + 1 pre-existing failure (at R0 close) | PASS* |

\*The one failure is `test_analysis.py::test_concurrent_archive_updates_are_locked_and_retained`
(archive-lock timeout in this environment); it imports no R0 code and fails in isolation.

**Independent checks.**
- 2×2 claim: **604/604** accepted Level-104 placements mutated only cells inside
  `W(target, anchor)`; zero out-of-window mutations.
- Key determinism: **0** acceptance/next-state conflicts over 5,097 train + 2,642 eval keys
  (7,328 merged keys), i.e. the 2×2 window signature fully determines the local transition.
- Code table: **112/112** `(piece_type, orient, slot)` entries consistent across data and equal
  to the native table.
- 110-level coordinate sweep: every target maps to a unique in-bounds `(col, row)`.

**Deviations recorded (not gate changes).**
1. The flat 120→128→128 MLP from the roadmap memorises: 100% train, ~83% unseen. The default is
   the factorized variant (learned per-slot code table + shared compatibility head); the flat
   variant remains as `variant="flat"` for ablation. Without this R0 cannot pass.
2. The literal "5,000 transitions from Level 104 only" test cannot identify `kind+1==code` for
   kinds 1–2 because Level 104 contains only kinds {0,3,4}. Test (d) uses the gate's Tier-1 recipe
   (104/6/71) with the unchanged ≥99% threshold.

**Artifacts / reproduction.**
- `python/ai/models/_grail_r0/{train.npz, eval.npz, mechanics.pt, r0_report.json}` (local,
  gitignored).
- `python -m origamo_ai.grid_mechanics_r0 --train-attempts 10000 --eval-attempts 1000 --epochs 400`
- `pytest python/ai/tests/test_grid_mechanics.py -q`

**Verdict: PASS.** `M_psi` is frozen and reused by R1 (`mechanics_checkpoint`).

### 4.7 GRAIL Stage R1 record (2026-11-02) — **FAIL**

**Objective.** Build the full GRAIL stack and the scale-invariant reward on Level 104, and test
whether the flat afterstate actor-critic breaks the historical V2 wall (9/96).

**Build.**
- `python/ai/origamo_ai/grail.py`: `SpatialGridEncoder` (19-channel 14×9 grid → 64-dim, three
  residual conv blocks), `BeltBeliefEncoder` (17 features/piece, GRU-64 over an 8-event window,
  dump/global projection), `GrailActorCritic` (five-family decomposed policy + dueling
  `V(s)+A(s,a)` critic), learnable afterstate priors, `grail_potential` / `grail_option_reward`,
  `MechanicsAdapter` (frozen R0 `M_psi`, dual-path Top-K=64, physical rejection tracker).
- `python/ai/origamo_ai/grail_train.py`: option-level PPO with SMDP `gamma^dt` GAE, afterstate
  candidate pruning, checkpoint/manifest and win-archive CLI (`init`, `run`, `eval`,
  `verify-wins`, `status`).
- `python/ai/origamo_ai/bridge.py`: transparent `grail_v1` F12 path (model load, feature build,
  greedy/temperature decision, rejection memory); v1–v6 path unchanged.
- `python/ai/tests/test_grail.py`: family-normalization invariance, belief continuity, reward
  telescoping, checkpoint round-trip, bridge load/decide.

**Configuration as run.**
- Reward: `Phi_grail = 1.2 * mean(cell credit) + 0.8 * mean(group fraction^2)`; victory `+5`,
  failure `-1`, time `-1e-4/tick`, WAIT `-0.02`, rejection `-0.05`.
- Policy: family-decomposed `pi_family * pi_within`; afterstate priors on `p_accept`,
  `delta_completed`, `completes_group` (learnable scalars, init 1.0 / 1.5 / 2.0).
- PPO: rollout 256 options, batch 128, UTD 4, lr 3e-4, clip 0.2, GAE λ=0.95, γ=0.9998,
  entropy 0.01, max ticks 8,000.
- Arm: `python/ai/models/_grail_r1c`; 16 lanes; Level 104 Standard; seeds 1–3,999,999,999.

**Training result.** 40,000 options, 156 updates, 317,743 native ticks, 892 s (33.6 options/s).
Training telemetry: **2 wins / 115 episodes (1.7%)**. Both wins are archived and
`verify-wins`-verified (completion ticks 902 and 1568).

**Gates (frozen blocks; guard greed + stochastic T=0.05, dev greedy).**

| gate | requirement | measured | result |
|---|---|---|---|
| G-R1a guard `4000000200–4215` | ≥6/16 wins | **0/16** | FAIL |
| G-R1a mean progress | ≥0.80 | 0.700 | FAIL |
| G-R1a group completion | ≥50% of episodes | 0/16 (0%) | FAIL |
| G-R1a Q(accepted) − Q(rejected) | >0.15 | **0.029** | FAIL |
| G-R1a low-temp / argmax stability | no collapse | greedy 0/16 (progress 0.700); stochastic T=0.05 0/16 (progress 0.606) | FAIL (no wins either way) |
| G-R1b dev `4000000300–4395` | ≥35/96 wins | **6/96 (6.25%)** | FAIL |
| G-R1b mean progress | ≥0.82 | 0.697 | FAIL |
| G-R1b group completion | (diagnostic) | 6/96 episodes | — |
| G-R1b `verify-wins` | 100% | 2/2 archived wins | PASS |

**Diagnosis.**
- The actor learns valid placements (M_psi is accurate; the afterstate prior is active) and
  reaches ~70% board progress, but cannot finish the last cells or retire a group.
- A model-free **one-step greedy-afterstate diagnostic** reaches mean progress **0.775** (0.819
  with a complement-availability check) and still scores **0/16**. Therefore the bottleneck is
  multi-step belt/piece sequencing and half-square complement management, not local placement
  prediction.
- The critic does not separate accepted from rejected candidates (Q-gap ≈ 0.03); the family actor
  improves progress but not the value ranking.
- The flat arm is **below the V2 baseline (9/96)**, so R1 did not break the wall.

**Deviations / limitations (explicit).**
1. KL-AWR was not enabled: the plan requires ≥8 verified wins, and only 2 were archived.
2. Truncation bootstrapping is **not** implemented in GAE; truncated episodes are treated as
   terminal (`alive=0`) even though `truncate_as_terminal=False`. This is a known correctness gap.
3. The belief GRU uses an 8-event truncated window, not full-episode BPTT.
4. The R1 actor has no belt-demand / complementary-code-availability input and no explicit
   group-goal conditioning (that is R2).
5. The 40k-option budget was not extended and no gate was lowered.

**Artifacts / reproduction.**
- `python/ai/models/_grail_r1c/{config.json, checkpoints/, wins/, guard_final.json,
  guard_stochastic.json, dev_final.json, train_30k.log}` (local, gitignored).
- `python -m origamo_ai.grail_train init --model-dir python/ai/models/_grail_r1c ...`
- `python -m origamo_ai.grail_train run --model-dir python/ai/models/_grail_r1c --data original_files --device cuda --instances 16 --additional-options 40000`
- `python -m origamo_ai.grail_train eval --model-dir ... --seeds 4000000200:4000000215 --level 104`
- `python -m origamo_ai.grail_train eval --model-dir ... --seeds 4000000300:4000000395 --level 104`
- `python -m origamo_ai.grail_train verify-wins --model-dir ... --data original_files`
- `pytest python/ai/tests/test_grail.py -q`

**Verdict: FAIL.** No gate was lowered and no partial progress is claimed as success. The next
legal line is **R2** (explicit group-goal conditioning + belt-relief mode), then **R3**
(afterstate-pruned depth-1/2 search). Before re-claiming R1, add belt-demand /
complementary-code availability features and truncation bootstrapping.

### 4.7.1 GRAIL Stage R1.1 bugfix pass (2026-11-02) — **PASS**

**Trigger.** A line-by-line inspection of R1 found six implementation bugs that disabled its key
mechanisms, followed by three control/chainability defects in the initial R1.1 evaluation (`5/16`
guard, `41/96` dev, where 54 of the 55 dev non-wins were cut off at `max_options=200` due to
7,323 `DUMP_BLOCKED` clicks while the dump chute was visibly occupied).

**Six R1 bugs + three control/chainability defects fixed (all confirmed in code).**

1. **Afterstate priors multiplied by zero.** `candidate_features` computed `is_place` into a
   separate array and returned it; it never wrote `feats[:, 34]`, while
   `GrailActorCritic.forward` multiplied every afterstate prior by `cand[..., 34]`. Fixed by
   writing `feats[k, 34] = is_place[k]`.
2. **Rejection loops / no physics cutoff.** `DualPathCandidateSelector` had no `min_p_accept`
   threshold and skipped tracker filtering when `exploring=True`. A held piece with no valid
   placement returned 64 doomed `TRY_SELECTED` candidates, producing 195-option rejection loops
   (guard seed 4000000200, options 5–200 in `guard_final.json`). Added a `min_p_accept=0.15`
   calibrated cutoff and always-on known-rejection filtering; an empty placement set now forces
   DUMP/WAIT.
3. **Q head never trained.** The critic loss used only `out["value"]`; `out["q"]` (and the
   dueling advantage head) received no gradient. Added
   `q_loss = smooth_l1(Q(s, a_taken), return)` with `q_coef=0.5`.
4. **Normalized advantages discarded.** GAE advantages were normalized into a local array but
   minibatches read the unnormalized `record["advantage"]`. Fixed by writing the normalized value
   back.
5. **Evaluation blind to history and belt motion.** `evaluate()` hard-coded zero event windows and
   never computed belt velocity, so the belief GRU was silent during every guard/dev run. Per-lane
   event deques and `dx` velocity are now maintained in `evaluate`, `run`, and `bridge`.
6. **No boundary/truncation bootstrap.** GAE used `next_value=0` at rollout boundaries and treated
   truncations as terminal. Added `V(s_next)` bootstrapping (`bootstrap_truncation=True`) and
   grouped GAE by `(lane, episode)` so episode resets break the recursion.
7. **Visible dump-occupied / off-screen pickup preconditions (`grid_mechanics.py`).** `_control_set`
   previously offered `DUMP` and `PICK_DUMP` even when `state.dump` was visibly occupied
   (`len(state.dump) > 0`), causing `PICK_DUMP` to pick up an unplaceable piece and fail its second
   primitive with `DUMP_BLOCKED`, trapping the agent in 135-step `DUMP_BLOCKED` loops. `_control_set`
   and `_canonical_placements` now offer `DUMP`/`PICK_DUMP` only when `not state.dump`, filter out
   off-screen belt pieces (`x >= 640`), and omit `PICK_ONLY` in GRAIL (`allow_pick_only=False`).
8. **Closed `DUMP_BLOCKED` / `ABORTED` reward loophole (`grail.py`).** `grail_option_reward`
   previously penalized `WAIT` (`-0.02`) while charging `0.0` penalty for 1-tick `DUMP_BLOCKED` and
   `ABORTED` options. Both now receive `reject_penalty` (`-0.05`), and `wait_penalty` is `-0.005`.
9. **Half-square complement in `belt_chainable_after` + `max_options=600` (`grid_mechanics.py`,
   `grail_train.py`).** `_required_codes` now uses the complementary triangle code
   (`{2:4, 3:5, 4:2, 5:3}`) for half-filled squares (`kind=0, state in 2..5`) instead of `kind+1=1`,
   and `evaluate` defaults to `max_options=600` so episodes run to their native 8,000-tick horizon.

**R2 prerequisites also added (not gate changes).**
- `CAND_DIM` 35→38: predicted `belt_chainable_after`, `complement_available`, and
  `stranded_delta` from frozen `M_psi`, so the actor sees two-step belt/lockout consequences.
- Half-square potential credit reduced 0.45→0.20 (an unpaired half-square is not a completion).
- PLACE-family afterstate bonus plus a learned `place_bias` (init 2.0); late-game dump/wait
  transitions otherwise dominate PPO and greedy extraction collapses to DUMP.
- Evaluation/training CLI: `--checkpoint`, `--learning-rate`, `--entropy-coef`,
  `--extraction {family,q}`, `--min-p-accept`, `--max-options`.

**Measured (arm `_grail_r11c`; selected checkpoint = 14,000 options).**
- **14k checkpoint, guard `4000000200–4215` (`guard_r11_fix13.json`):** **9/16 wins (56.25%)**,
  mean progress **0.931**, **9/16 (56.25%)** episodes with a completed group, Q-gap **0.525**.
- **14k checkpoint, dev `4000000300–4395` (`dev_r11_fix13.json`):** **60/96 wins (62.5%)**, mean
  progress **0.947**, **60/96 (62.5%)** episodes with a completed group, Q-gap **0.515**.
- **G-R1a (Guard):** wins **PASS** (9/16 ≥6/16); progress **PASS** (0.931 ≥0.80); group completion
  **PASS** (56.25% ≥50%); Q-gap **PASS** (0.525 >0.15).
- **G-R1b (Dev):** wins **PASS** (60/96 ≥35/96); progress **PASS** (0.947 ≥0.82).
- `verify-wins`: **301/301** archived replays verified (100%).

**Verdict: PASS.** Both G-R1a (guard) and G-R1b (dev) pass all predeclared criteria, beating the
historical V2 baseline (`9/96` dev, `1/16` guard) by **6.67× on dev and 9× on guard**. Next legal
line is **R2** (explicit group-goal conditioning + belt relief on Tier-1 multi-group levels), then
**R3** (afterstate-pruned search).

**Artifacts.** `python/ai/models/_grail_r11c/` (selected checkpoint pinned in
`checkpoints/latest.json`; `guard_r11_fix13.json`, `dev_r11_fix13.json`, `guard_final.json`,
`dev_14k_lowlr.json`, training logs). Earlier R1.1 arms were removed in the 2026-11-03 cleanup. Tests:
`test_grid_mechanics.py`, `test_grail.py`, `test_bridge.py` = **30 passed**.

### 4.8 GRAIL Stage R2 predeclaration (2026-11-02) — **RUNNING**

**Objective.** Add hierarchical group-goal conditioning and belt-relief mode on top of the R1.1
champion, so the agent commits to completing one target group at a time (triggering native
`retire()` belt clearing) and switches to `BELT_RELIEF` only when the belt is at risk.

**Build (implemented, tests 32 passed across the R0/R1/R2 contracts).**
- `grail.py`: `GroupGoalHead` (per-group tokens from the 14×9 grid + 7-way goal logits over native
  group ids `0..5` and `BELT_RELIEF`), zero-initialised FiLM goal conditioning of candidate
  tokens, learnable goal touch/complete/relief priors, `goal_intrinsic_reward`,
  `group_progress`, `goal_index`.
- `grail_train.py`: temporal goal persistence (`h_goal = 12` options without goal progress),
  goal-conditioned rollout/evaluation, dual GAE (extrinsic for the critic/Q head and goal policy;
  extrinsic+intrinsic for the low-level actor), and a segment-return REINFORCE loss for the goal
  head. `init --hierarchical/--h-goal/--from` supports zero-init warm starts; `load_model_state`
  keeps R1.1 checkpoints loadable.
- `bridge.py`: hierarchical F12 path (greedy goal selection, persistence, re-conditioned forward).

**Protocol as launched.** Arm `python/ai/models/_grail_r2`, warm-started from the pinned
`_grail_r11c` 14,000-option checkpoint. Training levels `6, 71, 84, 102, 104, 106` (the Tier-1
multi-group set), 8,000 ticks per level, Standard difficulty, 16 lanes, 80,000 additional options,
seeds `1–3999999999`. Goal bonuses: `+0.25` advance, `+1.0` complete; `goal_coef = 1.0`.

**Gates (G-R2, development block `4000000300–4000000395`).**

| gate | requirement |
|---|---|
| Level 104 @ Standard | **≥60/96** replay-verified wins |
| 6 Tier-1 training levels (16 dev seeds × 6 = 96 games) | **≥55/96** replay-verified wins and mean completed groups **≥1.8** on multi-group levels |
| Unseen Tier-1 `{101,103,109}` (32 dev seeds × 3 = 96 games) | **≥48/96** zero-shot replay-verified wins |

Every claimed win is `verify-wins`-checked. No gate is lowered.

**Extension policy (2026-11-03 user directive): explicit user approval required.**
- **No extension is launched automatically**, regardless of how close the gates are. After the
  80,000-option run, publish a full report first: training telemetry (options, episodes, wins,
  ticks, throughput, losses), the three gate tables with per-level breakdowns, `verify-wins`,
  aux-head diagnostics, and the failure analysis. Then **ask the user for allowance**.
- If the user allows an extension: new arm `_grail_r2_ext`, warm-started from the selected
  checkpoint (the source arm stays frozen), up to +80,000 options with a hard cap of 160,000 total.
  Checkpoint every 10,000 options and select on the Level-104 dev block plus the 6-level Tier-1 dev
  set only; never select on the unseen set or the acceptance block.
- The former 20% authorization band (104 ≥48/96, 6-level ≥44/96, unseen ≥39/96, progress ≥0.90) is
  retained **only as a recommendation signal in the report**; it no longer authorizes a launch.
- If the user declines, do not extend: proceed to R3 or stop as directed.
- If allowed: stop early if 30,000 additional options pass without dev-block improvement. Any
  extension beyond 160,000 total requires a new user approval.

### 4.9 GRAIL Stage R2.1 bugfix pass (2026-11-03) — **FAIL (gates)**

**Trigger.** The R2 arm `_grail_r2` collapsed. Snapshot diagnostics (4 dev seeds, Level 104,
greedy extraction):

| checkpoint | wins | progress |
|---|---|---|
| `initial.pt` (R1.1 warm start) | 3/4 | 0.975 |
| 2k / 4k / 6k / 8k / 10k | 0/4 | 0.0 |
| 40k / 82k | 0/4 | 0.0 |

**Diagnosis.** The goal-head REINFORCE gradient flowed through the shared grid/belief/state
encoders. Goal logits exploded from `0.17/0.13` at init to `+38.6/−13.1` by 6k options; the PLACE
family probability fell from `0.877` to `0.0` by 10k, and every episode looped
`PICK → DUMP_STARTED → WAIT` until the 50-dump failure. The initial checkpoint (same weights plus
the new zero-init modules) still scored 3/4, so the regression is the training signal, not the
warm start.

**Fixes (all confirmed in code + 38 targeted tests pass).**
1. `GroupGoalHead` detaches its grid/state inputs, and the goal vectors are detached before the
   FiLM projection: the high-level loss can no longer modify the shared encoders or the actor.
2. Segment advantages are normalised across selection records and clamped to `[-5, 5]`.
3. The goal modules use a separate optimizer group at LR `1e-4`; `goal_coef` is `0.25`.
4. `BELT_RELIEF` is selectable only under real belt pressure (`x ≥ 580`, ≥40 belt pieces, or
   ≥40 dumps) and expires immediately when pressure clears; the relief prior is `0.5`.
5. Base fine-tuning LR is `1e-4` to preserve the R1.1 warm start.

**Protocol.** Arm `python/ai/models/_grail_r2b`, warm-started from `_grail_r11c` 14k, same six
Tier-1 training levels, 8,000 ticks, 16 lanes, Standard difficulty, seeds `1–3999999999`.
Screening: 10,000 options; checkpoint diagnostics on 4 Level-104 dev seeds every 2,000 options. If
PLACE probability and progress remain healthy, continue to 80,000 total options.

**Gates and extension.** Identical to §4.8 (Level 104 ≥60/96; 6-level set ≥55/96 with ≥1.8
completed groups; unseen `{101,103,109}` ≥48/96; `verify-wins`). The §4.8 +80k authorization band
applies only if the R2.1 80k gates land inside it; no gate is lowered and the acceptance block is
untouched.

**Measured (arm `_grail_r2b`, 80,000 options; final checkpoint pinned in `checkpoints/latest.json`).**
Training telemetry: **368/887 episodes won (41.5%)**, 312 updates, 1.62M native ticks, 27.6
options/s. Screening was healthy: the 10k checkpoint scored 4/4 on the four Level-104 diagnostic
seeds and PLACE probability stayed 0.86.

| gate | requirement | measured | result |
|---|---|---|---|
| Level 104 dev `4000000300–4395` | ≥60/96 | **53/96 (55.2%)**, progress **0.9198**, Q-gap **0.685** | FAIL |
| 6 Tier-1 levels (16 seeds each) | ≥55/96 | **41/96 (42.7%)**, progress **0.844**, groups **1.7875** | FAIL |
| unseen `{101,103,109}` (32 seeds each) | ≥48/96 | **30/96 (31.3%)**, progress **0.840** | FAIL |
| `verify-wins` | 100% | **483/483** | PASS |

Per-level Tier-1 wins: `6` 8/16, `71` 6/16, `84` 6/16, `102` **1/16**, `104` 9/16, `106` 11/16.
Per-level unseen wins: `101` 8/32, `103` **5/32**, `109` 17/32. Training wins by level: 104 (87),
106 (78), 6 (61), 71 (61), 84 (55), **102 (26)** — Level 102 is the clear weak point.

**Extension decision.** The §4.8 authorization band requires every gate to be passed or within
20% (104 ≥48, 6-level ≥44, unseen ≥39) and 104 progress ≥0.90. The 6-level gate (41 < 44) and the
unseen gate (30 < 39) are outside the band, so **the +80k extension was not launched**. No gate was
lowered.

**Verdict: FAIL.** R2.1 fixes the implementation collapse and establishes real multi-level
capability (41/96 on six training levels, 30/96 zero-shot on unseen Tier-1, 483 verified wins vs
V2's `9/96` single-level ceiling), but misses all three predeclared gates and does not beat the
R1.1 champion on Level 104 (53 vs 60). The 6-level failure is concentrated in Level 102 (18 cells)
and the unseen failure in Level 103 (17 cells, one group). Next legal line: **R3** (afterstate-
pruned search teacher + KL-AWR) or a targeted R2.2 fixing large-board completion; the champion
remains `_grail_r11c` (60/96 dev).

**Artifacts.** `python/ai/models/_grail_r2b/` (final checkpoint pinned; `gates_r2b.json`, `dev_r2b_*.json`,
`gates.log`, `train_10k.log`, `train_80k.log`, 483 win archives). The broken `_grail_r2` arm is kept
for lineage. Targeted tests: **38 passed**.

### 4.10 GRAIL Stage R2.2 architecture-completion pass (2026-11-03) — **FAIL (gates)**

**Trigger.** A spec-vs-code audit found three `grail_v1_hier` gaps that the R2/R2.1 arms did not
implement:
1. §3.5 auxiliary belief heads were absent (`BeltBeliefEncoder` had no heads).
2. §3.4's domino convolutions / SE / axial attention were absent (plain 3×3 residual blocks).
3. §3.6's full 2×2 window embedding was absent (the actor gathered only the primary cell).

**Build (implemented, 44 targeted tests pass).**
- `grail.py` `_ResidualConv`: unchanged 3×3 `body` plus zero-init `2×1`/`1×2` domino branches and a
  zero-init SE residual gate (`1 + tanh(se)`); `_AxialAttention` (row+column MHA) after the blocks
  with a zero-init output projection.
- `grail.py` actor: `window_token` on the four anchor-shifted `W(target, anchor)` cells, zero-init
  output; `jam_head`, `queued_head`, `demand_head` on the GRU belief state.
- `grail_train.py`: observable self-supervised targets `self_supervised_labels` — jam = stationary
  piece at `x ≥ 580` (or native failure), queued = type in the DUMP lane (the type that will
  respawn), demand = normalized 7-vector from the frozen `M_psi` code table (`piece_demand`).
  Aux loss (BCE + masked CE + MSE) with `aux_coef = 0.1`.
- Warm-start compatibility: every new module is zero-init identity, and `load_model_state` accepts
  exactly the new aux/window/domino/SE/axial/goal keys. The `initial.pt` of `_grail_r2c` reproduces
  the R1.1 warm start exactly (3/4 dev seeds, progress 0.975, identical Q).

**Protocol.** Arm `python/ai/models/_grail_r2c`, warm-started from `_grail_r11c` 14k; six Tier-1
levels `6,71,84,102,104,106`, 8,000 ticks, Standard, 16 lanes, 80,000 options, seeds
`1–3999999999`; base LR `1e-4`, `hierarchical=True`, `h_goal=12`, `goal_coef=0.25`, `aux_coef=0.1`.
10k screening with leaf diagnostics, then continuation to 80k if PLACE probability and progress stay
healthy.

**Gates.** Identical to G-R2 (§4.8): Level 104 ≥60/96; six Tier-1 levels ≥55/96 with ≥1.8 completed
groups on multi-group levels; unseen `{101,103,109}` ≥48/96; `verify-wins` 100%. Diagnostics (not
gates): aux jam/queued accuracy, demand MSE, PLACE family probability, and per-level wins. No
extension is automatic: after the 80k run, publish the full report and request explicit user
allowance per §4.8; no gate is lowered and the acceptance block is untouched.

**Measured (arm `_grail_r2c`, 80,000 options; final checkpoint pinned).** Training: **210/650
episodes won (32.3%)**, 312 updates, 1,746,934 native ticks, 24.97 options/s, ~56 min wall-clock.
`verify-wins`: **333/333**

| gate | requirement | measured | result |
|---|---|---|---|
| Level 104 dev `4000000300–4395` | ≥60/96 | **67/96 (69.8%)**, progress **0.958**, Q-gap **0.849** | **PASS** (new 104 record) |
| 6 Tier-1 levels (16 seeds each) | ≥55/96 | **42/96 (43.8%)**, progress **0.855**, groups **1.625** | FAIL |
| unseen `{101,103,109}` (32 seeds each) | ≥48/96 | **22/96 (22.9%)**, progress **0.842** | FAIL |

Per-level Tier-1 wins: `6` 4/16, `71` 8/16, `84` 10/16, `102` **2/16**, `104` 11/16, `106` 7/16.
Unseen: `101` 9/32, `103` **6/32**, `109` 7/32. Compared with R2.1: Level 104 53 → **67**,
6-level 41 → 42, unseen 30 → **22** (the architecture-completion pass helps the single-group
104 case and small/medium groups but regresses zero-shot unseen play).

Aux diagnostics (greedy 16-seed rollouts, 1,280 decisions): demand MSE **0.056–0.061**; jam
accuracy 1.0 but with **0 positive examples** in these rollouts (uninformative); queued samples 0
(the greedy policy never leaves a piece in the DUMP lane at a decision boundary), so queued
accuracy is not measurable from this sample.

**Verdict: FAIL.** One gate passes decisively (104: 67/96, above the R1.1 champion's 60/96) but the
multi-level and unseen gates fail; mean completed groups (1.625) is below 1.8. The §4.8 advisory
band is not met (6-level 42 < 44, unseen 22 < 39), but **no extension decision is made
automatically**: per the 2026-11-03 directive, the full report is sent to the user and explicit
allowance is required before any +80k run.

### 4.11 GRAIL Stage R2.3 coverage / belt-survival pass (2026-11-03) — **FAIL (gates), pre-fix**

**Trigger.** The user chose the targeted coverage pass (option 1) after the R2.2 report instead of a
+80k extension. Gate-file analysis of the R2.2 failures: losses on 102/103/6/101 end after a median
20–56 options (none hit the 600-option cap) with only 1–8 dumps, and the last primitive is `WAIT`.
So the blocker is **belt-jam survival at ~0.80–0.82 board progress**, not timeouts or dump-limit, and
multi-group/unseen coverage is the secondary gap.

**Changes (all predeclared before launch).**
1. **Broader Tier-1 training set:** all 15 allowed Tier-1 training levels
   `6, 65, 71, 73, 74, 75, 77, 84, 91, 95, 97, 99, 102, 104, 106`; `6` and `102` are duplicated
   (2× sampling) because they are the weakest gated levels. Held-out `{101,103,109}` remain unseen
   and are never trained.
2. **Candidate breadth:** `k_place = 96` (the 17–18-cell boards 102/103 exceed the old 64-candidate
   pruning).
3. **Fine-tune LR `5e-5`** (was `1e-4`) warm-started from the `_grail_r2c` 80k checkpoint, to add
   coverage without discarding the 67/96 Level-104 policy.
4. **WAIT-into-jam penalty `0.1`:** a WAIT whose end state has a stationary piece at `x ≥ 580`
   (the observable jam label already computed by the aux head) pays an extra `-0.1`. This teaches
   the exact failure seen in the gates instead of relying on the sparse `-1.0` terminal.
5. **Earlier belt relief:** `BELT_RELIEF` becomes selectable at `x ≥ 520`, ≥32 belt pieces, or ≥30
   dumps (was 580/40/40), so relief can act before the belt is committed to a jam.

**Protocol.** Arm `python/ai/models/_grail_r2d`, warm-started from `_grail_r2c`, 80,000 options,
16 lanes, 8,000 ticks, Standard difficulty, seeds `1–3999999999`, `hierarchical=True`, `h_goal=12`,
`goal_coef=0.25`, `aux_coef=0.1`, base LR `5e-5`. 10k screening with leaf diagnostics, then 80k.

**Gates and stop rules.** Same G-R2 gates as §4.8. Regression guard: stop and report without
further training if the 80k arm drops below **60/96 on Level 104** or below **41/96 on the six
Tier-1 levels**. No extension is automatic; any +80k requires explicit user approval. No gate is
lowered and the acceptance block is untouched.

**Superseded by §4.12 (2026-11-03).** After this run a belt-velocity bug was found in the
R2.x training/eval loops: `prev_positions` was refreshed from `transition.end_observation`, so the
next decision diffed the end state against itself and **belt velocity was always 0**
(`is_stationary` always 1). Because the bug corrupted both the training signal (WAIT-into-jam
penalty, aux jam labels, belief input) and the evaluation features, every R2.1–R2.3 number in this
section is **pre-fix** and kept only as lineage. The R2.4 retrain (§4.12) is the current record.

**Measured (arm `_grail_r2d`, 80,000 options; final checkpoint pinned).** Training: **179/573
episodes won (31.2%)**, 312 updates, 2,248,894 native ticks, 24.77 options/s, ~54 min wall-clock.
`verify-wins`: **323/323 (100%)**.

| gate | requirement | measured | result |
|---|---|---|---|
| Level 104 dev | ≥60/96 | **63/96 (65.6%)**, progress **0.952**, Q-gap **0.812** | **PASS** |
| 6 Tier-1 levels × 16 | ≥55/96; groups ≥1.8 | **46/96 (47.9%)**, progress **0.893**, groups **1.95** | wins FAIL, groups **PASS** |
| unseen `{101,103,109}` × 32 | ≥48/96 | **41/96 (42.7%)**, progress **0.888** | FAIL |

Per-level Tier-1: `6` 4/16, `71` 10/16, `84` 6/16, `102` 4/16, `104` 10/16, `106` 12/16.
Unseen: `101` 14/32, `103` **6/32**, `109` 21/32.

### R2.1 → R2.2 → R2.3 progression

| metric | R2.1 | R2.2 | R2.3 |
|---|---|---|---|
| Level 104 | 53/96 | **67/96** | 63/96 |
| Tier-1 wins | 41/96 | 42/96 | **46/96** |
| Tier-1 groups | 1.7875 | 1.625 | **1.95** |
| unseen wins | 30/96 | 22/96 | **41/96** |
| verified | 483/483 | 333/333 | **323/323** |

**Verdict: FAIL (gates), but the strongest coverage arm so far.** Level 104 stays above the
threshold (63/96), the completed-groups gate passes (1.95 ≥ 1.8), and unseen wins nearly doubled
(22 → 41; Level 109 alone 7 → 21). Remaining gap: Level 103 (`6/32`, 17-cell single group), plus
Level 6 (`4/16`) and Level 84 (`6/16`). **The §4.8 advisory band is now fully met** (104 63 ≥ 48;
6-level 46 ≥ 44; unseen 41 ≥ 39; 104 progress 0.952 ≥ 0.90), but per the 2026-11-03 directive the
report is sent to the user and **no extension/training is launched without explicit approval**.

**Generated-level OOD diagnostic (2026-11-03, not a gate).** Ten freshly generated levels from the
shared native generator (`Resources.create_generated`), **30% fill = 38 cells** each, group counts
`[1,2,3,4,5,1,2,3,4,5]`, generation seeds `2026110300–2026110309`, 16 dev seeds per level
(`4000000300–4000000315`) = **160 games**, greedy extraction, 600 options, 8k ticks:

- **9/160 wins (5.6%)**, mean progress **0.859**, 6/10 levels with at least one win.
- Per level wins: 1, 1, 3, 0, 0, 0, 2, 1, 0, 1.
- The two 38-cell **single-group** levels produced **1/32** wins; the best level (3 groups) produced
  3/16. Progress 0.82–0.89 on every level.
- Interpretation: this is **Tier-3 out-of-distribution** (R2.3 trained on 8–18 cells). The policy
  constructs most of a 38-cell board but rarely finishes; this is the expected R4 scaling gap and is
  consistent with the Level-103 single-group weakness. No gate was changed.

### 4.12 GRAIL Stage R2.4 belt-velocity bugfix retrain (2026-11-03) — **FAIL (gates)**

**Trigger.** Review found a bug in the R2.x training/eval loops (present since R2, so in `_grail_r2`,
`_grail_r2b`, `_grail_r2c`, `_grail_r2d`):

```python
prev_positions[lane] = {int(r[0]): float(r[3]) for r in transition.end_observation.conveyor}
```

The next decision then computed `belt_velocity(prev_positions, current.conveyor)`, diffing the end
state of the previous option against itself. Consequences:

- Belt velocity (`belt[i, 15]`) was **always 0** and `is_stationary` (`belt[i, 16]`) **always 1**.
- The R2.3 WAIT-into-jam penalty fired on any piece near the spawn, moving or not.
- The auxiliary `jam_head` learned "piece near spawn" instead of a real stall.
- The recurrent belief encoder never received the partially-observable movement signal.

**Fix.** Store the **start** of each option instead:

```python
prev_positions[lane] = {int(r[0]): float(r[3]) for r in transition.start_observation.conveyor}
```

The next decision now measures real movement `end_of_option − start_of_option`. Applied in the run
loop, the eval loop, and the F12 bridge (`bridge.py`), with the aux-label and truncated-bootstrap
paths using the same definition. Secondary fix: `note_goal_stale` returns `0` for `BELT_RELIEF`, so
relief is not aged out while the belt is still under pressure; it ends when `relief_available()` is
false. Regression test: `test_belt_velocity_uses_previous_option_start` (dx 16 → velocity `+1.0`,
`is_stationary` 0; buggy self-diff → 0). Targeted suites: **49 passed** after the review fixes below.

**Protocol.** Arm `python/ai/models/_grail_r2e`, warm-started from `_grail_r2c` (identical to R2.3,
so the only change is the bug fix), 80,000 options, 16 lanes, 8,000 ticks, Standard difficulty,
seeds `1–3999999999`, `hierarchical=True`, `h_goal=12`, `goal_coef=0.25`, `aux_coef=0.1`,
`jam_wait_penalty=0.1`, `k_place=96`, base LR `5e-5`. Same 17-entry curriculum
(`6,6,65,71,73,74,75,77,84,91,95,97,99,102,102,104,106`); `{101,103,109}` stay unseen. 10k
screening, then 80k. Config verified byte-identical to `_grail_r2d` except the model path.

**Why warm start rather than fresh init.** The R2.3 recipe is the one being corrected; keeping it
isolates the bug fix. The `_grail_r2c` warm start still scores **4/4** on the four Level-104
diagnostic seeds with the fixed features. If the retrain collapses, the fallback is a fresh-init
80k run with the same curriculum.

**10k screening (measured).** **22/56 wins (39.3%)** vs R2.3's 18/63 (28.6%). Snapshot Level-104
(4 dev seeds): initial 4/4, 2k 4/4, 4k 4/4, 6k 3/4, 8k 2/4, 10k 3/4 — no collapse. The auxiliary
loss is higher (≈1.2–1.4 vs 0.74 pre-fix) because `jam_head` now sees real stalls instead of
"any piece near spawn"; this is expected, not a regression.

**Gates and stop rules.** Same G-R2 gates as §4.8 and the same regression guard (stop and report if
Level 104 < 60/96 or the six Tier-1 set < 41/96). No extension is automatic; any +80k requires
explicit user approval. No gate is lowered and the acceptance block is untouched.

**Measured (arm `_grail_r2e`, 80,000 options; final checkpoint pinned).** Training **172/542 wins
(31.7%)**, 312 updates, 2,158,383 native ticks, 24.59 options/s, ~58 min wall-clock. `verify-wins`:
**318/318 (100%)**.

| gate | requirement | measured | result |
|---|---|---|---|
| Level 104 dev | ≥60/96 | **53/96 (55.2%)**, progress 0.931, Q-gap 1.003 | **FAIL** |
| 6 Tier-1 levels × 16 | ≥55/96; groups ≥1.8 | **49/96 (51.0%)**, progress 0.887, groups **1.9125** | wins FAIL, groups **PASS** |
| unseen `{101,103,109}` × 32 | ≥48/96 | **49/96 (51.0%)**, progress 0.910 | **PASS** |

Per-level Tier-1: `6` **8/16**, `71` 8/16, `84` 8/16, `102` 4/16, `104` 9/16, `106` 12/16.
Unseen: `101` 16/32, `103` **11/32**, `109` 22/32.

**Generated-level OOD diagnostic (same protocol as §4.11).** **2/160 wins (1.25%)**, mean progress
**0.833**, 2/10 levels with a win (pre-fix R2.3: 9/160, 0.859, 6/10).

### R2.1 → R2.2 → R2.3 → R2.4 progression

| metric | R2.1 | R2.2 | R2.3 | R2.4 (fixed) |
|---|---|---|---|---|
| Level 104 | 53/96 | **67/96** | 63/96 | 53/96 |
| Tier-1 wins | 41/96 | 42/96 | 46/96 | **49/96** |
| Tier-1 groups | 1.7875 | 1.625 | **1.95** | 1.9125 |
| unseen wins | 30/96 | 22/96 | 41/96 | **49/96** |
| generated 30% wins | — | — | 9/160 | 2/160 |
| verified | 483/483 | 333/333 | 323/323 | 318/318 |

**Verdict: FAIL (gates), with a clear trade-off.** The fixed signal improves generalization:
unseen **41 → 49** (Level 103 alone 6 → 11/32), Tier-1 wins **46 → 49**, and Level 6 **4 → 8/16**.
But the Level-104 specialization regresses **63 → 53** and the generated-level OOD test drops
**9 → 2/160**. Level 102 remains the weakest Tier-1 level (4/16). Because the warm start
(`_grail_r2c`) itself learned the zero-velocity encoder, the regression is plausibly a
warm-start/feature-distribution mismatch rather than the fixed signal being worse; a **fresh-init**
80k run with the same curriculum is the clean next test. No extension or retrain is launched
automatically.

**Code-review fixes applied (2026-11-03).**

1. **Bridge relief staleness (#1).** `bridge.PolicySession.decide` no longer ages `BELT_RELIEF` out
   by stale count; it now matches `note_goal_stale` (persist until `relief_available()` is false).
   Regression test `test_bridge_relief_does_not_age_out` runs more than `h_goal` pressured
   decisions and asserts `goal_group == -1` and `goal_stale == 0`.
2. **AWR win buffer (#2).** New `win_buffer_decisions(decisions, lane, episode)` filters the winning
   episode only (previously the whole lane's rollout, including prior losing episodes); `run()` also
   seeds the global `random` module. Test `test_win_buffer_filters_to_the_winning_episode`.
   `awr_weight` is still `0.0` in every arm, so this remains dormant.
3. **Config persistence (#3).** `run()` now writes the effective config (CLI overrides + the
   hierarchical 1e-4 cap) to `config.json` via `persist_effective_config`; `restore()` therefore
   reproduces the run without re-passing flags. Test
   `test_effective_config_is_persisted_for_resume`. All five GRAIL arm configs were rewritten from
   their checkpoint payloads (R1.1 LR 1e-4/entropy 0.02; R2.1/R2.2 LR 1e-4; R2.3/R2.4 LR 5e-5).

Minor review items (first-observation stationary default, `γ^max(1,dt)`, latent GAE path,
window-sum telemetry, dead code) were accepted as noted. The first-observation default changes the
feature layout, so it is deferred rather than patched mid-comparison.

### 4.13 GRAIL review round 2: config/window/belt fixes (2026-11-03)

Three additional claims were checked empirically against the code.

1. **`episode_ticks_by_level` round-trip — TRUE, fixed.** JSON stringifies dict keys, so
   `{"104": 8000}` survived `load_config` while every lookup used an int (`grail_train.py:527`,
   `:554`, `:962`) and silently fell back to `max_episode_ticks`. Verified:
   `loaded.get(111) is None` after writing `{111: 45000}`. `GrailConfig.validate()` now coerces
   keys/values to `int` and rejects non-positive ticks. Test
   `test_episode_ticks_by_level_survives_config_round_trip`. Current arms were masked by the
   all-8000 init values and are unchanged.
2. **Goal-touch edge window — TRUE, fixed.** The goal path clamped the window origin *before*
   adding the 2×2 offsets, so an off-board window was pulled onto the board. Probe: target
   `(0,0)`, anchor 3 has a true window `(-1,-1)..(0,0)` with only `(0,0)` on-board, but the old
   code sampled `(0,0),(0,1),(1,0),(1,1)`. With group 1 at `(0,0)` and group 0 at `(1,1)`, the old
   code reported a touch and the correct window does not. New `goal_touch_flags()` mirrors
   `window_token`: unclamped origin, `inside` mask, clamp only for indexing. Test
   `test_goal_touch_flags_ignores_offboard_edge_cells`. The Level-104 96-seed eval is
   **bit-identical** post-fix (53/96, progress 0.931), so the recorded 104 gate was not distorted.
   The full round-2 gates and generated check are also **byte-identical** to round 1: 104 **53/96**,
   Tier-1 **49/96** (groups **1.9125**), unseen **49/96**, generated **2/160**; `verify-wins`
   **513/513** on the expanded archive set. The window fix corrected the logic without moving any
   recorded result.
3. **Empty-belt phantom — PARTLY FALSE; hardened.** An empty conveyor does emit one all-zero row
   and `forward_batch` masks it valid, but the fill loop is skipped, so it is **not** a synthetic
   piece at `x=0` with `left_stop=1`/`is_stationary=1` (verified: all feature channels 0.0). The
   row is a deliberate null token that keeps the encoder's pooled max finite; removing it would
   feed `-1e9` into the MLP (all-false mask). `BeltBeliefEncoder.forward` now explicitly zeroes the
   pooled max when no belt row is valid and handles `P == 0`, so the guard can be removed safely in
   future. Test `test_empty_belt_is_a_zero_null_token`. No train/serve skew; no retrain needed.

Targeted suites after these fixes: **52 passed**. Full suite: **211 passed, 1 failed** — only the
known pre-existing Windows `test_concurrent_archive_updates_are_locked_and_retained` lock flake.

### 4.14 GRAIL Stage R2.5 fresh-init retrain (2026-11-03) — **FAIL (gates)**

**Trigger / hypothesis.** R2.4 (§4.12) fixed the belt-velocity bug but regressed the Level-104
specialization (`63 → 53/96`) while improving generalization (unseen `41 → 49/96`, Tier-1 `46 →
49/96`). Because the `_grail_r2c` warm start was itself trained with the zero-velocity bug, the
regression is plausibly a **warm-start/feature-distribution mismatch**, not the fixed signal being
worse. R2.5 removes the warm start — a **fresh random init** (`--from` omitted) with the byte-identical
R2.4 recipe — so the outcome is attributable to the fixed signal alone. This is the "fresh-init
retrain" named as the logical next test in §3 and §4.12; launched on explicit user approval
(2026-11-03).

**Protocol.** Arm `python/ai/models/_grail_r2f`, **fresh init (no `--from`)**. Recipe identical to
`_grail_r2e` (§4.12): 17-entry curriculum `6,6,65,71,73,74,75,77,84,91,95,97,99,102,102,104,106`
(2× `6`/`102`), `k_place=96`, 8,000 ticks, Standard difficulty, 16 lanes, 80,000 options, seeds
`1–3999999999`, `hierarchical=True`, `h_goal=12`, `goal_coef=0.25`, `aux_coef=0.1`,
`jam_wait_penalty=0.1`, base LR `5e-5` (hierarchical cap 1e-4 not binding), frozen R0
`mechanics.pt`. `{101,103,109}` remain unseen; the acceptance block is untouched. 10k screening with
leaf diagnostics, then continuation to 80k if PLACE probability and progress stay healthy.

**Gates.** Identical to G-R2 (§4.8): Level 104 dev `4000000300–4395` **≥60/96**; six Tier-1 levels
`6,71,84,102,104,106` (16 dev seeds each = 96 games) **≥55/96** with mean completed groups **≥1.8**;
unseen `{101,103,109}` (32 dev seeds each = 96 games) **≥48/96** zero-shot; `verify-wins` 100%.
Diagnostics (not gates): per-level wins, PLACE family probability, aux jam/queued/demand. No gate is
lowered.

**Stop / regression rule.** Stop and report without further training if the 80k arm drops below
**60/96 on Level 104** or **41/96 on the six Tier-1 levels**. No extension is automatic; any `+80k`
requires a fresh explicit user approval. No gate is lowered and the acceptance block is untouched.

**Integrity.** No oracle/validity/hidden-state reads; no prohibited levels `{62,79,94}`; train seeds
`< 4000000000`; no `git commit`; no user windows closed.

**Measured (arm `_grail_r2f`, 80,000 options; final checkpoint pinned).** Training **241/574
episodes won (42.0%)**, 312 updates, 1,358,173 native ticks, ~15.4 options/s (~86 min wall-clock).
`verify-wins`: **335/335 (100%)**.

| gate | requirement | measured | result |
|---|---|---|---|
| Level 104 dev `4000000300–4395` | ≥60/96 | **54/96 (56.25%)**, progress **0.922**, Q-gap **0.430** | FAIL |
| 6 Tier-1 levels × 16 | ≥55/96; groups ≥1.8 | **22/96 (22.9%)**, groups **1.20** | FAIL |
| unseen `{101,103,109}` × 32 | ≥48/96 | **25/96 (26.0%)**, progress 0.797 | FAIL |

Per-level Tier-1 wins: `6` 4/16, `71` 3/16, `84` 3/16, `102` **0/16**, `104` 9/16, `106` 3/16.
Unseen: `101` 6/32, `103` 7/32, `109` 12/32. Groups `1.20` is the mean of the per-level
completed-group means over the multi-group levels `{6,71,84,102,106}` (the same method that reproduces
R2.4's `1.9125`; Level 104 is single-group and excluded).

**Verdict: FAIL (gates) — the warm-start/feature-mismatch hypothesis is not supported.** Removing the
warm start does **not** recover the Level-104 specialization (104 **54/96** vs R2.4's warm-started
53/96 — statistically tied, both below 60; R2.2 still holds the 104 record at 67/96) and it collapses
multi-level and unseen coverage (Tier-1 **22/96** vs R2.4's 49/96; unseen **25/96** vs 49/96; Level 102
**0/16** vs 4/16; groups **1.20** vs 1.91). The warm-start lineage was carrying real capability that
80,000 options from random init do not replace, so the R2.4 Level-104 regression was **not** caused by
the fixed signal interacting with a mismatched warm start, and a fresh init is not a valid rescue.
Comparison (R2.5 fresh → R2.4 warm-started): Level 104 `54 → 53`, Tier-1 `22 → 49`, unseen `25 → 49`,
groups `1.20 → 1.91`. `_grail_r11c` remains the balanced champion (60/96 dev), `_grail_r2c` the 104
record (67/96), `_grail_r2e` the best unseen/generalization arm (49/96). Next legal line: **R3**
(afterstate-pruned reset+replay search teacher + KL-AWR) or a targeted Level-102 fix.

### 4.15 GRAIL Stage R3 afterstate-pruned search + KL-AWR distillation (2026-11-03) — **FAIL (gates)**

**Objective.** Combine `grail_v1_hier` with afterstate-pruned decision-time search (`planmode_v2`)
as a data-generating teacher for KL-anchored advantage-weighted regression (AWR) self-distillation,
lifting Tier-1 performance from the R2.4 level toward the ≥80% bar. Legal under the same 5b ruling as
legacy `planmode.py` (2026-11-01): search only executes ordinary candidate options in the authentic
simulator; a branch is reconstructed by reset-from-seed + replay of the executed option prefix (the
native simulator has no snapshot API); no hidden-state/oracle reads.

**Files.** Create `python/ai/planmode_grail.py` (two modes: `analytical` = M_psi afterstate score on
the frozen model, no simulator reset; `sim_beam` = authentic reset+replay depth-1/2 width-4 beam over
`p_accept`-filtered placements + the best control candidate, leaves scored by
`V_ω(s_leaf) + Φ_grail(s_leaf)`). Extend `grail_train.py` with an AWR-seeded run path (the AWR term
already exists but is dormant at `awr_weight=0.0`; GRAIL win archives store only primitives, so the
teacher's per-decision records are the data source).

**Protocol.** Warm start from the best available arm (`_grail_r2e` for generalization / `_grail_r2c`
for Level 104). Run `planmode_grail.py` on the **Teacher Block `4000000100–4000000147`** across
Tier-1/Tier-2 levels; every harvested win is `verify-wins`-checked. Then 2 rounds of KL-anchored AWR +
online RL: each round seeds the AWR win buffer from the harvested teacher decisions and runs online
options with `awr_weight>0`, checkpointing every 10k. Model selection on the Level-104 dev block and
the 6-level Tier-1 dev set only; never on the unseen set or the acceptance block.

**Gates (G-R3, no-search distilled policy; development block `4000000300–4000000395`).** Level 104
**≥80/96**; Tier-1 multi-level set **≥72/96**; guard `4000000200–4215` **≥13/16** (no collapse);
`verify-wins` 100%. Budget ≤6 h wall-clock. No gate is lowered; the acceptance block is untouched.

**Stop rule.** Stop and report if the teacher harvest produces no verified wins on the teacher block
within budget, or if a distilled round collapses the guard below 13/16.

**Round 1 (measured).** Teacher harvest (arm `_grail_r3`, warm-started from `_grail_r2e`): teacher
block `4000000100–4000000147` on the six Tier-1 gate levels `6,71,84,102,104,106` = **288 episodes,
119 wins (41.3%)**, progress **0.783**, a **3,901-decision** buffer; **129/129** archived wins
`verify-wins`-checked. *(Deviation: the Tier-2 harvest portion was time-boxed out — level 0 ran
~5 min/episode from O(prefix) replay — to stay inside the ≤6 h budget; recorded, no gate change.)*

Round-1 distillation (AWR `weight=1.0`, `temperature=1.0`, KL `0.5`, LR `5e-5`, +38,000 options, 16
lanes, seeds `1–3999999999`): **40,000 total options, 236/550 training wins (42.9%)**. Gates (greedy
family extraction): Level 104 dev **54/96**; Tier-1 six-level set **47/96** (`6` 6/16, `71` 9/16, `84`
7/16, `102` 3/16, `104` 9/16, `106` 13/16); guard **9/16**. All three gates fail (need 80 / 72 / 13).

**Round 2 (measured).** Fresh teacher harvest from the round-1 policy (same 288 episodes): **148 wins
(51.4%)**, progress 0.843, a 5,210-decision buffer. Distillation (+40,000 options → **80,000 total**,
same AWR/KL settings): **581/1229** training wins (47.3%). Final gates: Level 104 dev **57/96 (59.4%)**;
Tier-1 six-level **46/96** (`6` 8/16, `71` 11/16, `84` 5/16, `102` 4/16, `104` 8/16, `106` 10/16);
guard **11/16 (68.75%)**. `verify-wins`: **880/880 (100%)**.

**Verdict: FAIL (gates).** The search+AWR machinery is built and validated end-to-end (`planmode_grail.py`
both modes; teacher-block harvests verified 129/129 and 880/880; AWR seeding + KL anchor wired into
`grail_train.py`), and distillation nudged Level 104 `54 → 57/96` and the guard `9 → 11/16` (best guard
of any GRAIL arm), but neither approaches the ≥80/96 and ≥13/16 gates, and Tier-1 is flat (`47 →
46/96`). The teacher itself wins only ~41–51% of teacher-block games, so the distillation signal is too
weak to reach the bar. `_grail_r2c` (104 record, 67/96) and `_grail_r11c` (balanced champion, 60/96 dev)
are unchanged; no gate was lowered and the acceptance block is untouched. Candidate next lines: a
stronger teacher (deeper/wider beam or `sim_beam` depth 2), R4-style scaling, or a targeted Tier-1 fix
(`84` 5/16, `102` 4/16 remain the weak points).

### 4.16 R1–R3 root-cause inspection — read-only (2026-11-04) — **3 ROOT CAUSES FOUND**

**Why.** R3 closed "mixed" (Level 104 57/96, Tier-1 46/96, guard 11/16 — all three gates fail) and the
expected lift never materialised. A read-only inspection of the R1→R3 decision path was run to decide
whether the cause was the implementation, the model selection, or a bug. **No repository file was
modified by the inspection**; every evaluation ran with `save_wins=False` and the win-archive counts
are unchanged (`_grail_r3` 880, `_grail_r2c` 333, `_grail_r2e` 513).

**Method.** The unmodified `evaluate()` from `grail_train.py` on the real arms, with the candidate-set
knobs overridden in a *scratchpad* copy of each arm's `config.json` (the repo is never touched).
Per-term gradient norms from a real 512-decision rollout driven through the real `train_update`, with
each loss term back-propagated separately.

**Finding 1 — `k_place=96` is a hard ceiling on the larger boards (CONFIRMED by A/B, no retraining).**
Measured on the real eval path (arm `_grail_r3`):

| | 104 (T=10) | 106 (T=12) | 6 (T=12) | 102 (T=18) |
|---|---|---|---|---|
| canonical placements | 669 | 629 | 486 | 1142 |
| kept after `min_p_accept=0.15` | 29 | 23 | 15 | 60 |
| **board cells reachable** | **32.5%** | **25.6%** | **28.1%** | **42.7%** |
| decisions with **zero** placements (control-only) | 30% | 39% | 18% | 7% |

Same weights, same seeds, only the candidate width changed:

| arm | level | `k_place=96` | `k_place=384` |
|---|---|---|---|
| `_grail_r2e` | 104 (96 seeds) | 53/96 | 51/96 |
| `_grail_r2e` | **102** (32 seeds) | 7/32 | **16/32** (progress 0.842→0.915, groups 0.78→1.34) |
| `_grail_r2e` | Tier-1 6×16 | **49/96** (reproduces the ledger exactly) | **53/96** |
| `_grail_r3` | Tier-1 6×16 | 46/96 | **52/96** |

The gain lands exactly where the board is large enough for Top-K to bite (102: 4→9, 106: 12→14); small
boards are flat or slightly down. `min_p_accept=0.0` is catastrophic (104: 53→8), so **the cutoff must
stay — the fix is width, not removal**. `beta_unc=0` in production, so Top-K membership is decided by
`p_accept` alone; `p_accept` is constant within window-content strata, so the stable argsort keeps an
enumeration-order *prefix* of the board.

**Finding 2 — the actor's policy gradient is 5.5% of the update; the critic's is 36.5%.**

| term | weighted \|g\| | share |
|---|---|---|
| AWR imitation | 56.7 | 45.6% |
| **value** | 45.3 | **36.5%** |
| q | 12.5 | 10.1% |
| **policy (PPO actor)** | 6.8 | **5.5%** |
| goal head | 2.2 | 1.8% (confined to `goal_head`; `z` is detached) |
| aux / entropy | 0.6 | 0.5% |
| **KL anchor** | 0.0 | **0.0%** |

Combined \|g\| = **41.0** vs `max_grad_norm=5.0` → the global clip scales *every* gradient by
**0.122**. The value loss puts 67.7 of its 90.7 gradient norm into the **shared trunk**, not the value
head — the critic reshapes the representation the actor reads. This loss code is identical in R1, R2
and R3, which is why every stage moved the critic/goal/aux metrics and barely moved the win rate.

**Finding 3 — R3's distillation was inert (three independent causes).**
1. **Teacher buffer silently evicted (implementation defect).** `win_buffer = win_buffer[-2048:]` fires
   on every online win. Round 1 discarded Levels **6 and 71** teacher data at the *first* online win
   (84 → 20.7%); round 2 discarded **6, 71, 84** (102 → 13.5%). Teacher data was fully gone after ~58
   of 656 online wins → **>90% of both rounds distilled from the policy's own wins.**
2. **The AWR weight is critic error, not advantage.** On the real buffers `V(s)` under the policy =
   **+6.11** vs the teacher's own return `G` = **+4.33** → mean advantage **−1.79**, **median weight
   0.12**, only 3.5% saturating the clamp. (A static reading predicted saturation; measurement refutes
   it and finds something worse — the critic is over-optimistic, so AWR mostly *ignored* the teacher.)
   It is also a *state*-level advantage, so it can never rank the teacher's action against the model's
   alternatives.
3. **The KL anchor contributes exactly zero gradient at round start** (reference == initial policy ⇒
   ∇KL(p_ref‖p_cur) = −E_p[∇log p] = 0), and its weight is ~1/100 of the imitation term.

**Finding 4 — model selection was never performed (CONFIRMED).** 42–43 snapshots exist per arm; only
the **last** was ever evaluated. Level-104 dev (48 seeds):

| `_grail_r2e` | 2k | 16k | 32k | 48k | 64k | 80k (pinned) |
|---|---|---|---|---|---|---|
| wins/48 | 31 | 27 | 23 | **33** | 25 | **26** |

| `_grail_r3` | 2k | 16k | 32k | 46k | 62k | 78k | 80k (pinned) |
|---|---|---|---|---|---|---|---|
| wins/48 | 25 | 17 | 25 | 27 | **31** | 24 | **26** |

The pinned checkpoint is not the best — **≈+7/48 (≈+14 points) on Level 104 was left on the table.**
Ladder selection on the dev block is itself noisy, so a winner must be confirmed on a second block.

**Refuted — do not chase these.** `max_options=600` eval cap (never fires; max 49 options used); eval
temperature 0.05 vs train 1.0 (2–6% action divergence); greedy vs sampled goal at eval (0% divergence);
the goal head corrupting the trunk (it does not — `z` is detached); `min_p_accept=0.15` (load-bearing —
removing it collapses 104 to 8/96).

**Recommendations, in expected-value order.**
1. **Train and evaluate with a board-sized candidate set** (`k_place` 256–384, or `k_place = f(T)`). The
   eval-only A/B already yields +4–6/96 Tier-1 and Level 102 nearly doubling; a retrain should do
   better because the actor then learns to rank a wider set. Cheapest and highest-value change by far.
2. **Split actor from critic in the update** — separate optimiser *and* separate grad-norm clip, or
   detach the trunk from the value loss. Today the actor gets 5.5% of a gradient that is then globally
   scaled by 0.122.
3. **Log the pruning telemetry and per-term gradient norms** (`n_canonical → n_after_p_accept → n_kept`,
   target-id coverage, control-only rate, per-term \|g\|). `selection.info` already carries the counts
   and nothing consumes them; every defect above was invisible for exactly this reason.
4. **Do real model selection**: ladder on the dev block, confirm on a separate block, pin the winner
   rather than the last.
5. **Make eval and train agree on the "nothing valid" branch** (`exploring=True` at eval) so the PLACE
   family is never masked to −1e9 at grade time.
6. **If R3 continues**: detach the AWR weight, use the model's own `q` head for an *action*-level
   advantage, normalise the weights, keep the teacher buffer in a **separate** buffer from the
   2048-capped online buffer, and log the AWR/KL magnitudes.
7. **Consider per-size specialists or a narrower curriculum** — 9 of 17 curriculum slots (53%) are levels
   in no gate, and one trunk serves 15 board configurations with different pruning regimes.

**Gate hygiene (no gate is lowered).** The guard bar of 13/16 is an 81% requirement on 16 seeds (6.25%
granularity); R3's 11/16 is the best of any GRAIL arm and a true 60% rate clears that bar only ~5% of
the time. Report binomial CIs and stop reading 16-seed guard deltas as collapses — the bar itself
stays as declared.

**Status.** No retrain is launched by this inspection. The next stage must (a) train *and* evaluate
with a board-sized candidate set and (b) separate the actor's optimiser/clip from the critic's, then
re-measure before any further search or AWR work.

## 5. History (compact — do not retry)

Full pre-rewrite history: `.tmp/README-DETAILED-AI-v9-full-history.md`. All numbers below are
measured; artifacts are in `python/ai/models/`.

### 5.1 Baselines and blocks

| model / block | result |
|---|---|
| V2 v6-longmem, screening 4000–4095 | 8/96 verified, progress 0.693 |
| V2, development 4300–4395 | **9/96** verified, 0.719 (T=0.1); 9/96, 0.748 (T=0.05, **1 shared win**) |
| V2, in-game Expert, 4300–4395 | **3/96** verified, progress 0.618 |
| A4 v4+rejh, development | 3/96 verified, 0.675 (5/48 historic = lucky draw) |
| W1 v6-longmem@12k, screening | 2/96 verified, 0.706 |
| Teacher 4100–4147: V2 policy / search | 3/48 vs 5/48 (search 5 new trajectories, loses all 3 base wins) |
| Guard 4200–4215: V2 | 1/16, progress 0.694 |

### 5.2 Stage verdicts (0–10c)

| stage | verdict |
|---|---|
| 0 Foundation/economy | DONE — C1–C8 diagnosis, batching, UTD, telemetry, kill-resilience |
| 1 104 characterization | DONE — geometry, 9–12 accepts/solve, 1,462 initial candidates, references 0.000/0.400 |
| 2 Value learning | MIXED — A4 beat no-Q twin 5–0 (+0.168 rejh), but Q rank gate failed; Q = tilt |
| 3 v5 expert iteration | DONE — win schema v2, `train_win_batch`, `supervise`, `iterate.py` |
| 4 Self-imitation E0–E2 | NO-GO — sequential CE poisons softmax; 6–11% lottery |
| 5 Depth-1 lookahead L0–L3 | NO-GO — near-constant progress marginal; greedy-fill failure |
| 6 Curriculum M0–M2 | NO-GO curriculum / transfer GO (level-6 win); 94/79 prohibited |
| 7 Recurrence V0–V2 | Gate NO-GO; V2 4/48 but best progress (0.706), level-6 transfer |
| 7b v6-longmem 12k | NO-GO — progress 0.663 < 0.706; pooled wins 4/96 < 8; line closed |
| 8 Best-model conversion/search | DONE — baselines; search teacher 5 new wins; deployment NO-GO |
| 9 Search → distillation | **NO-GO** — D1/D2 collapsed 0/96; D3–D6 guard 0.563–0.625 vs 0.694 |
| 9b Group/outline head | **NO-GO** — G1 10/96 vs 9 (gate 12), G2 0/16 0.681, G3 0/16 |
| 10b Acceptance head | **NO-GO** — A1 1/16 0.737; A2 blends 0; direct acceptance 0/16 0.444 |
| 10c Hindsight goal prior | **NO-GO** — G4 0/16, 0.394 |
| 10 Q formulation | **BLOCKED** at ~9–10% |

### 5.3 Closed lines — do not retry

- **Search deployment:** Q depth-1 1/16 0.650; placement-only 1/16 0.6375; rollout leaf 0/16
  0.669 (52 min/16) — all lose the base win. Search is a teacher only.
- **CE distillation:** D1/D2 0/96 (0.010/0.023); tiny dose D3 0.625; KL D5 0.594; placement-only
  D6 0.563. The objective is toxic, not the dose.
- **Structure heads:** RL group head G1 10/96 vs 9; Δgroup G2 0.681; scaled G3 0.588–0.663;
  acceptance A1/A2; hindsight goal G4 0.394. All fail.
- **Extraction:** T=0.05 same 9/96 with near-disjoint wins; per-decision mixture 0/16 0.681;
  rank rules 0/16 (0.337–0.4375). No promotion.
- **Old pre-directive screens** (Screen 1, wave1–3) — superseded.
- **Do not tune Q/softmax/heads further**; the wall is the formulation.

### 5.4 Decisive diagnostic

`models/_stage9/diag_v2.json`: argmax/global 0/8, completion 0.334; Q(accepted)=0.1107 vs
Q(rejected)=0.1129; acceptance recall 0; `maximum_completed_groups_observable=0`;
Q-to-return correlation 0.734. Value is informative; **ranking and group sequencing are not**.

### 5.5 Historical lineage (brief)

PPO era (batch-first semantic env, masked-set PPO, feasibility hierarchy) reached partial progress
but no reliable wins and was retired (code preserved). AI007 then introduced candidate-option
semantics, v3/v4 twin/joint scoring + rejection history, v5 expert iteration, v6 recurrent lane
memory. All details are in the archived full history. 62-era numbers are historical only.

### 5.6 GRAIL closed stages (2026-11-02 / 11-03)

| stage | verdict | evidence |
|---|---|---|
| **R0** representation | **PASS** | 2×2 key deterministic (0/7,328 conflicts); 112/112 code-table entries; precision 1.000 / recall 0.9989 / exact 2×2 0.9998 on unseen 102/0/40/111; 13.5×/24.4× faster than V2 |
| **R1** flat afterstate actor-critic | **FAIL** | 40k options; 2/115 training wins; guard 0/16; dev 6/96 (6.25%) vs 35/96 required; progress 0.697 vs 0.82; Q-gap 0.029 vs 0.15; below V2 9/96 |
| **R1.1** R1 bugfix pass | **PASS** | 6 R1 bugs + 3 control/chainability fixes; selected 14k checkpoint guard **9/16 (56.25%)** (need ≥6), progress **0.931**, Q-gap **0.525**; dev **60/96 (62.5%)** (need ≥35/96), progress **0.947**, Q-gap **0.515**; **301/301** wins verified |
| **R2** hierarchical group goals | **FAIL** (implementation) | 80k `_grail_r2` collapsed to dump-only (goal gradients corrupted shared encoders; PLACE 0.877 → 0.0 by 10k); 0/4 dev seeds vs 3/4 warm start |
| **R2.1** R2 bugfix pass | **FAIL** (gates, pre-fix) | 80k `_grail_r2b`; **368/887** training wins; Level 104 **53/96** (need 60), Tier-1 6-level **41/96** (need 55) with **1.7875** groups (need 1.8), unseen **30/96** (need 48); **483/483** verified |
| **R2.2** architecture completion | **FAIL** (gates, pre-fix) | aux heads + domino/SE/axial + 2×2 window; **210/650** training wins; Level 104 **67/96** (PASS, new 104 record), 6-level **42/96** (groups 1.625), unseen **22/96**; **333/333** verified; extension awaiting user allowance |
| **R2.3** coverage / belt survival | **FAIL** (gates, pre-fix) | broader 15-level curriculum, 2× 6/102, `k_place=96`, LR 5e-5, WAIT-into-jam penalty; **179/573** training wins; Level 104 **63/96** (PASS), 6-level **46/96** (groups **1.95** PASS), unseen **41/96**; **323/323** verified; advisory band met, awaiting user allowance |
| **R2.4** belt-velocity bugfix retrain | **FAIL** (gates) | fixed `prev_positions` start-state storage + `BELT_RELIEF` staleness + review fixes; **52** targeted tests; `_grail_r2e` warm start `_grail_r2c`, exact R2.3 recipe; Level 104 **53/96**, Tier-1 **49/96** (groups 1.9125), unseen **49/96**, generated **2/160**; **318/318** verified |
| **R2.5** fresh-init retrain | **FAIL** (gates) | fresh random init (no `--from`), exact R2.4 recipe, arm `_grail_r2f`; **241/574** training wins; Level 104 **54/96**, Tier-1 **22/96** (groups 1.20), unseen **25/96**; **335/335** verified. Hypothesis rejected: the warm-start lineage carries the multi-level capability |
| **R3** afterstate-pruned search + KL-AWR | **FAIL** (gates) | built `planmode_grail.py` (`analytical`/`sim_beam`); teacher harvest 119→148 wins (41→51%), archives 129/129 verified; AWR seed + KL anchor in `grail_train.py`. Two rounds to 80k (`_grail_r3`, warm start `_grail_r2e`): Level 104 **54→57/96**, Tier-1 **47→46/96**, guard **9→11/16**; **880/880** verified. Gates 80/72/13 miss |
| **Audit** R1–R3 root-cause inspection | **3 root causes found** | read-only, every claim measured on the real arms: `k_place=96` caps the big boards (Level 102 **7/32 → 16/32** at `k_place=384` with the same weights, Tier-1 49→53/96); actor policy gradient = **5.5%** of the update (value 36.5%); R3 distillation inert (teacher buffer evicted by `win_buffer[-2048:]`, AWR weight median 0.12, KL anchor 0 gradient); model selection never done (48k checkpoint 33/48 vs the pinned final's 26/48) (§4.16) |

No gate was lowered. R0's `M_psi` is retained; the R1.1 arm is `models/_grail_r11c` with the 14k
checkpoint pinned in `checkpoints/latest.json`. The one-step greedy-afterstate diagnostic
(0/16 at 0.775–0.819 progress) localises the remaining failure to multi-step belt/piece sequencing
and half-square complement management. R2.1's `models/_grail_r2b` is the first arm with real
multi-level capability (41/96 on six training levels, 30/96 zero-shot unseen) but missed its gates;
its checkpoint is pinned in that arm's `checkpoints/latest.json`.

## 6. Architecture and tools reference

### 6.1 Privacy boundary

Gameplay mechanics live only in native `PuzzleRuntime`/`SimulationBatch`. Python owns candidate
enumeration (pure function of VISIBLE state: TRY/PICK_ONLY/PICK_DUMP when unheld;
TRY_SELECTED/DUMP when held; WAIT 1/4/16/64 in stable order), option execution into primitives
(PICK → 0–3 ROTATE → PLACE…), SMDP timing (`R_option = Σ γ^{e_i}·r_i`), observation of
board/conveyor/dump/selected/global + 32-event history. Never expose validity masks or oracle
queries; aborted options keep partial outcomes; rejection/dump-block are normal outcomes.

### 6.2 Reward

`existing` (primitive progress + 5 victory) or `terminal_potential`:
`victory·5·γ^off + γ^d·Φ(next) − Φ(now) + time_cost(d) − wait_penalty`, Φ = completed-record
fraction. v2+ arms add time cost (−1e-4/tick) and v3+ wait penalty (−0.05). Victory=COMPLETED;
failure=FAILED (belt overflow/blocked dump); TICK_LIMIT → truncated.

**GRAIL reward (`grail.py`):** `Phi_grail = 1.2·mean(cell credit) + 0.8·mean(group fraction²)`,
cell credit `1.0` complete / `0.20` half-square (R1.1; was `0.45`) / `0.0` empty /
`min(0.999, state/(kind+1))` partial; terminal victory `+5`, failure `−1`, time `−1e-4/tick`,
WAIT `−0.02`, rejection `−0.05`. Victory is `TerminalReason.SOLVED`; the shaping is SMDP `γ^dt`
exact.

### 6.3 Networks and selection (V2 baseline)

`CandidateQNetwork` (hidden 128, 2-layer 4-head transformer over visible objects + history
attention) with v4 joint twin critics, focal acceptance head, family-balanced top-12 proposal;
v6 adds a GRU lane memory over executed-option events, entering scoring as a zero-init additive
modulation. Rejection-history features are 6 per-candidate observables (never masks).
Selection: `extraction ∈ {argmax, softmax, softmax_mix, family_balanced, acceptance}`,
temperature, `acceptance_blend`, `rejection_mask`, lookahead modes, `updates_per_iteration`,
`replay_weight_mode`, `replay_stratum_cap`, etc. Defaults are backward compatible.
HBAC replaces softmax-over-Q with an explicit actor + critic; the old selection remains for baselines.

**GRAIL v1 (`grail.py`, active line):** 19-channel 14×9 grid → 64-dim residual CNN (3 blocks with
3×3 + 2×1/1×2 domino branches, SE residual gating, and row/column axial attention); belt encoder
(17 features/piece) + GRU-64 over an 8-event window with aux heads (`jam` risk, `queued` spawn type,
7-vector piece `demand`); five-family decomposed actor (PLACE / PICK_DUMP / DUMP / PICK_ONLY /
WAIT) with within-family logits conditioned on the goal and on the full anchor-shifted 2×2 window;
dueling `V(s)+A(s,a)` critic; frozen R0 `M_psi` afterstate features (`p_accept`, completed cells,
half-square, group completion/fraction, isolated singletons, R1.1 belt chainability, complement
availability, stranded-cell delta); dual-path Top-K=64 candidate reducer with `min_p_accept=0.15`;
always-on physical rejection memory. R1.1 actor priors also add a PLACE-family bonus plus learned
`place_bias`; R2 adds the group-goal head and belt relief. Arms: `models/_grail_r11c` (champion,
14k), `models/_grail_r2b` (multi-level R2.1), `models/_grail_r2c` (R2.2).

**R1.1 training loop (`grail_train.py`):** PPO/GAE per `(lane, episode)`; `V(s_next)` bootstrapped at
rollout boundaries and truncations; `q_coef=0.5` supervises the dueling Q head; per-lane event and
belt-velocity state during evaluation; `--checkpoint` / learning-rate / entropy / extraction
overrides for dev-block model selection.

### 6.4 Replay/checkpointing

Format-4 commits `(replay_log, journal_end, generation)`; CRC’d compressed append journal; two
recovery snapshots + `.pin`; atomic manifests; `runtime.json` owns checkpoint cadence. Resume starts
fresh native episodes with monotonic IDs. Win archives: schema v1 primitives → v2 adds decisions;
`verify-wins` replays primitives.

### 6.5 Tools (from `python/ai`)

- `grail_train {init,run,eval,verify-wins,status}` — GRAIL v1 option PPO / afterstate pruning /
  frozen-block evaluation. `eval --checkpoint NAME --extraction {family,q}`; `run --checkpoint NAME
  --learning-rate LR` resumes a snapshot. `run --awr-weight W --awr-kl B --awr-from BUF.pt` enables
  KL-anchored AWR seeded from a teacher decision buffer (R3). R1.1 dev gate passed; guard did not
  (§4.7.1).
- `planmode_grail.py --model-dir ARM --levels ... --seed-start/--seed-end ... --mode {analytical,sim_beam}
  [--width W] [--out BUFFER.pt] [--archive-dir DIR]` — R3 afterstate-pruned decision-time search /
  teacher harvesting (reset-from-seed + replay; teacher block `4000000100–4000000147`).
- **Candidate-set A/B without touching the repo.** Copy the arm's `config.json` into a scratch dir,
  override `min_p_accept` / `k_place`, and point `checkpoints/latest.json` at the absolute snapshot
  path; then call `grail_train.evaluate(scratch_dir, ..., save_wins=False)`. The `eval` CLI has **no**
  `--no-save-wins` flag, so it always appends to `<model-dir>/wins` — use the Python entry point for a
  read-only evaluation (the §4.16 method).
- `grid_mechanics_r0 --train-attempts N --eval-attempts N` — R0 collect → train → G-R0 report.
- `pytest tests/test_grail.py tests/test_grid_mechanics.py -q` — R0/R1 contract tests.
- `ai007_train {init,warm-start,run,stage,eval,status,verify-wins,supervise,group-fit,
  acceptance-fit,goal-fit,diagnose,compare,selection-ablation,storage-*,metrics}`.
  `warm-start --model-dir <new> --from <anchor> [--set key=value ...]`; `supervise --wins ...`;
  the frozen-head fits are diagnostics/history, not the current roadmap.
- `sweep.py --data ..\..\original_files --variants <json> --root models\<root>` — arms with
  `init`, `init_from`, `budget`, `seed`; `by_level` breakdowns.
- `evalmode.py <model> --modes "softmax:0.1,acceptance:0.1,softmax_mix:0.05+0.1" --episodes N
  [--levels 104 --difficulty 2 --seed-start/--seed-end --archive --archive-dir <dir>]`.
- `planmode.py` — bounded reset+replay search (depth 0/1/2, Q/rollout leaf); teacher/diagnostic.
- `iterate.py` — v5/v6 RL+supervise sessions (closed for now).
- `probe_level.py` + `info/stage6_twinscan.py` — mandatory level onboarding/twin scan.
- `origamo_ai.generate_level(seed, fill_percent, groups)` / `Resources.create_generated(...)` —
  shared native level generator; generated levels are ordinal 113 in the latter resource set.
- `compare_screens.py`, `compare_winsets.py` — paired win/progress gate helpers.
- `devlog.py`/`devlog_bridge.py`, `wins.py`, `benchmark_throughput.py`, `learn.py`, `session.py`,
  `overnight.py` — console/throughput/historical drivers.

### 6.6 Environment / operations

MSYS2 MinGW64 (Windows) or Linux; build `make -C cpp/simulator native`; library resolution
`ORIGAMO_SIM_NATIVE` → repo build; MinGW DLLs auto-located (`ORIGAMO_MINGW_BIN` override). Tests as
§3. Long unattended runs die with the agent process tree — use Task Scheduler/detached chunking;
small checkpoint intervals; a hard kill can corrupt the newest snapshot (`previous.json` fallback).
PowerShell is cp1251 and `>` writes UTF-16 — write logs from Python with utf-8.

## 7. Why the model plateaued (condensed C1–C8)

- **C1 reward identifiability:** only completions/victories pay; positives ≈0.5–5% of options.
- **C2 max-of-noise bootstrap:** argmax over proposals from a weakly ranking critic injects bias;
  `q_within_state_std ≈ q_across_state_std`.
- **C3 sample economy:** fixed by batching/UTD; remaining cost is Python feature building.
- **C4 mixture self-cancellation:** fixed by `unweighted` + stratum cap.
- **C5 horizon/truncation:** tick cap + truncate-as-terminal can erase futures; per-level ticks set.
- **C6 exploration mismatch:** winning early arms trained at high ε (behavior ≈ random).
- **C7 factorized blindness:** v4 joint fixed structure but not the data/rank problem.
- **C8 infrastructure mysteries:** fixed checkpoint intervals/interim evals/kill tests.
- **Measured conclusion:** strategic content is multi-step outline sequencing under a stochastic,
  partially observable conveyor. Depth-1 Q and all head/search variants plateau at ~9–10%. HBAC
  targets ranking (actor), sequencing (goal), and belief (recurrent/world model) directly.

## 8. Do-not list

- Don’t retry the closed lines in §5.3: CE/KL/placement distillation, Q/placement/rollout search
  deployment, group/goal/acceptance heads, acceptance blends, rank rules, temperature/mixture
  promotion.
- Don’t tune or claim from offline proxies, partial progress, single lucky seeds, or tiny evals;
  don’t abandon arms early without the declared rule; don’t mix v4/v5 features into declared
  baselines silently.
- Don’t touch user consoles/windows; don’t commit; don’t train on prohibited levels (§2.1); don’t
  add oracle/validity/hidden-state paths; don’t rewrite old model dirs (copy to harvest).
- Don’t re-run big-level evals without the cost probe; don’t trust Σ(kind+1); don’t assume the
  bridge mirrors every selection rule.
- Don’t conflate in-game Expert with expert human-level play; don’t lower the acceptance bar.
- Don’t train/select on the acceptance block 4400–4495; the block ledger is binding.
- In autonomous mode don’t stall waiting for approval — predeclare, execute, record. Pause only for
  a genuine hard blocker or a user inspection request.
