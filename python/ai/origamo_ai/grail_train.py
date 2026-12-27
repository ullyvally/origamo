"""GRAIL v1 Stage R1 trainer (option-level recurrent PPO + afterstate pruning).

CLI (compatible in spirit with ``ai007_train``):

    python -m origamo_ai.grail_train init   --model-dir python/ai/models/_grail_r2e
    python -m origamo_ai.grail_train run    --model-dir ... --data original_files --additional-options 40000
    python -m origamo_ai.grail_train eval   --model-dir ... --data original_files --seeds 4000000200:4000000215
    python -m origamo_ai.grail_train verify-wins --model-dir ... --data original_files

The trainer only executes enumerated candidate options through the authentic
simulator; the frozen R0 mechanics model supplies afterstate features and
rejection memory, never placement validity.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import random
import signal
import time
from collections import Counter, deque
from dataclasses import asdict
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from .candidate_options import (
    CandidateKind,
    CandidateOption,
    CandidateOptionEnvironment,
    OptionOutcome,
    enumerate_candidates,
    visible_state,
)
from .grail import (
    BELT_RELIEF,
    CAND_DIM,
    EVENT_DIM,
    GLOBAL_DIM,
    GOAL_COUNT,
    GRID_CHANNELS,
    N_FAMILIES,
    GrailActorCritic,
    GrailConfig,
    MechanicsAdapter,
    candidate_features,
    candidate_log_probs,
    event_features,
    goal_index,
    goal_intrinsic_reward,
    grail_option_reward,
    grail_potential,
    group_progress,
    policy_entropy,
    state_features,
)
from .grid_mechanics import GridBoardView, PhysicalRejectionTracker, piece_demand
from .simulator import EpisodeStatus, TerminalReason

PROHIBITED = {62, 79, 94}


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, default=dict), encoding="utf-8")
    os.replace(tmp, path)


def append_jsonl(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(value, default=dict) + "\n")


def win_archive_path(root, level, difficulty, seed, options, nonce=None):
    nonce = nonce or f"{time.time_ns()}"
    return Path(root) / "wins" / f"win-l{level}-d{difficulty}-s{seed}-o{options}-{nonce}.json"


def initialize(root, config: GrailConfig, initial_state=None):
    root = Path(root)
    for child in ("checkpoints/snapshots", "replay", "wins", "info"):
        (root / child).mkdir(parents=True, exist_ok=True)
    config = config.validate()
    atomic_json(root / "config.json", asdict(config))
    atomic_json(root / "runtime.json", {"checkpoint_interval_options": 2000})
    model = GrailActorCritic(config.hidden_dim, config.grid_embed_dim, config.belief_hidden,
                             hierarchical=config.hierarchical)
    if initial_state is not None:
        load_model_state(model, initial_state)
    counters = {"options": 0, "episodes": 0, "victories": 0, "updates": 0, "native_ticks": 0}
    save(root, config, model, counters, label="initial")
    return root


def load_model_state(model, state):
    """Load a checkpoint state dict, tolerating the new R2 goal modules.

    R1.1 checkpoints predate the hierarchical goal head.  Warm-starting from one
    must copy every shared tensor and initialise only the goal modules, never
    silently ignore an unexpected/incompatible key.
    """
    missing, unexpected = model.load_state_dict(state, strict=False)
    if unexpected:
        raise ValueError("checkpoint has unknown parameters: %s" % ", ".join(sorted(unexpected)))
    allowed = ("film.weight", "film.bias", "goal_touch_prior", "goal_complete_prior",
               "goal_relief_prior")
    allowed_fragments = (".domino_h.", ".domino_v.", ".domino_out.", ".se.")
    bad = [key for key in missing
           if not (key.startswith("goals.") or key.startswith("jam_head.")
                   or key.startswith("queued_head.") or key.startswith("demand_head.")
                   or key.startswith("window_token.") or key.startswith("axial.")
                   or key.startswith("grid.axial.")
                   or key in allowed
                   or any(fragment in key for fragment in allowed_fragments))]
    if bad:
        raise ValueError("checkpoint is missing parameters: %s" % ", ".join(sorted(bad)))
    return {"missing": list(missing)}


def load_config(root) -> GrailConfig:
    return GrailConfig(**json.loads((Path(root) / "config.json").read_text())).validate()


def persist_effective_config(root, config) -> None:
    """Write the effective config (CLI overrides + caps) to ``config.json``.

    ``restore`` reads ``config.json``, not the checkpoint payload, so without
    this a resume launched without the run-time overrides silently falls back
    to the init defaults (and the hierarchical 1e-4 cap).
    """
    atomic_json(Path(root) / "config.json", asdict(config))


def save(root, config, model, counters, label=None):
    root = Path(root)
    snap = root / "checkpoints/snapshots"
    snap.mkdir(parents=True, exist_ok=True)
    save_id = label or f"{counters['options']:012d}-{counters['updates']:012d}-{time.time_ns()}"
    checkpoint = snap / f"{save_id}.pt"
    payload = {
        "version": 1,
        "architecture": "grail_v1",
        "config": asdict(config),
        "model": model.state_dict(),
        "counters": counters,
        "save_id": save_id,
    }
    tmp = checkpoint.with_suffix(".pt.tmp")
    torch.save(payload, tmp)
    os.replace(tmp, checkpoint)
    latest = root / "checkpoints/latest.json"
    if latest.exists():
        atomic_json(root / "checkpoints/previous.json", json.loads(latest.read_text()))
    atomic_json(latest, {"save_id": save_id, "checkpoint": checkpoint.name})
    atomic_json(root / "info/status.json", {**counters, "save_id": save_id})
    return {"checkpoint": checkpoint.name, "bytes": checkpoint.stat().st_size}


def restore(root, device="cpu", checkpoint=None):
    root = Path(root)
    config = load_config(root)
    if checkpoint is None:
        manifest = json.loads((root / "checkpoints/latest.json").read_text())
        checkpoint = manifest["checkpoint"]
    path = Path(checkpoint)
    if not path.exists():
        path = root / "checkpoints/snapshots" / str(checkpoint)
    payload = torch.load(path, map_location="cpu", weights_only=False)
    if payload.get("architecture") != "grail_v1":
        raise ValueError("not a GRAIL checkpoint")
    model = GrailActorCritic(config.hidden_dim, config.grid_embed_dim, config.belief_hidden,
                             hierarchical=config.hierarchical)
    load_model_state(model, payload["model"])
    model.to(device)
    counters = payload.get("counters", {"options": 0, "episodes": 0, "victories": 0,
                                       "updates": 0, "native_ticks": 0})
    return config, model, counters


# ---------------------------------------------------------------------------
# Batch helpers
# ---------------------------------------------------------------------------
def pad_sequence(arrays, width, fill=0.0):
    out = np.full((len(arrays), width) + arrays[0].shape[1:], fill, dtype=np.float32)
    for i, array in enumerate(arrays):
        out[i, :len(array)] = array
    return out


def forward_batch(model, records, device, burn_in):
    """Rebuild the model forward pass from stored decision tensors."""
    B = len(records)
    grids = torch.tensor(np.stack([r["grid"] for r in records]), dtype=torch.float32, device=device)
    max_belt = max(r["belt"].shape[0] for r in records)
    belts = np.zeros((B, max_belt, records[0]["belt"].shape[1]), dtype=np.float32)
    belt_mask = np.zeros((B, max_belt), dtype=bool)
    for i, r in enumerate(records):
        belts[i, :r["belt"].shape[0]] = r["belt"]
        belt_mask[i, :r["belt"].shape[0]] = True
    max_cand = max(r["cand"].shape[0] for r in records)
    cands = np.zeros((B, max_cand, CAND_DIM), dtype=np.float32)
    cand_mask = np.zeros((B, max_cand), dtype=bool)
    families = np.zeros((B, max_cand), dtype=np.int64)
    target_rc = np.zeros((B, max_cand, 2), dtype=np.int64)
    for i, r in enumerate(records):
        n = r["cand"].shape[0]
        cands[i, :n] = r["cand"]
        cand_mask[i, :n] = True
        families[i, :n] = r["family"]
        target_rc[i, :n] = r["target_rc"]
    events = torch.tensor(np.stack([r["events"] for r in records]), dtype=torch.float32, device=device)
    glob = torch.tensor(np.stack([r["global"] for r in records]), dtype=torch.float32, device=device)
    goal_group = torch.tensor([int(r.get("goal_group", BELT_RELIEF)) for r in records],
                              dtype=torch.long, device=device)
    h0 = model.belief.zero_belief(B, device=device)
    out = model(
        grids,
        torch.tensor(belts, dtype=torch.float32, device=device),
        torch.tensor(belt_mask, dtype=torch.bool, device=device),
        glob,
        events,
        h0,
        torch.tensor(cands, dtype=torch.float32, device=device),
        torch.tensor(cand_mask, dtype=torch.bool, device=device),
        torch.tensor(families, dtype=torch.long, device=device),
        torch.tensor(target_rc, dtype=torch.long, device=device),
        goal_group=goal_group,
    )
    out["cand_mask_t"] = torch.tensor(cand_mask, dtype=torch.bool, device=device)
    out["family_t"] = torch.tensor(families, dtype=torch.long, device=device)
    return out


def goal_batch(model, records, device):
    """High-level goal logits for a batch of state records."""
    B = len(records)
    grids = torch.tensor(np.stack([r["grid"] for r in records]), dtype=torch.float32, device=device)
    max_belt = max(r["belt"].shape[0] for r in records)
    belts = np.zeros((B, max_belt, records[0]["belt"].shape[1]), dtype=np.float32)
    belt_mask = np.zeros((B, max_belt), dtype=bool)
    for i, r in enumerate(records):
        belts[i, :r["belt"].shape[0]] = r["belt"]
        belt_mask[i, :r["belt"].shape[0]] = True
    events = torch.tensor(np.stack([r["events"] for r in records]), dtype=torch.float32, device=device)
    glob = torch.tensor(np.stack([r["global"] for r in records]), dtype=torch.float32, device=device)
    h0 = model.belief.zero_belief(B, device=device)
    logits, valid = model.goal_logits_from_state(
        grids,
        torch.tensor(belts, dtype=torch.float32, device=device),
        torch.tensor(belt_mask, dtype=torch.bool, device=device),
        glob, events, h0,
    )
    return logits.cpu().numpy(), valid.cpu().numpy()


def value_batch(model, records, device):
    """Value-only forward pass used for truncation/segment bootstrapping."""
    B = len(records)
    grids = torch.tensor(np.stack([r["grid"] for r in records]), dtype=torch.float32, device=device)
    max_belt = max(r["belt"].shape[0] for r in records)
    belts = np.zeros((B, max_belt, records[0]["belt"].shape[1]), dtype=np.float32)
    belt_mask = np.zeros((B, max_belt), dtype=bool)
    for i, r in enumerate(records):
        belts[i, :r["belt"].shape[0]] = r["belt"]
        belt_mask[i, :r["belt"].shape[0]] = True
    events = torch.tensor(np.stack([r["events"] for r in records]), dtype=torch.float32, device=device)
    glob = torch.tensor(np.stack([r["global"] for r in records]), dtype=torch.float32, device=device)
    h0 = model.belief.zero_belief(B, device=device)
    return model.value_from_state(
        grids,
        torch.tensor(belts, dtype=torch.float32, device=device),
        torch.tensor(belt_mask, dtype=torch.bool, device=device),
        glob, events, h0,
    )


def belt_velocity(previous: dict[int, float], conveyor) -> dict[int, float]:
    """Per-piece dx since the previous observed state (0 for new pieces)."""
    return {int(r[0]): float(r[3]) - float(previous.get(int(r[0]), r[3]))
            for r in conveyor}


def sample_action(out, row, temperature, greedy, rng, extraction="family"):
    family = out["family_t"][row]
    mask = out["cand_mask_t"][row]
    logits_f = out["family_logits"][row] / max(temperature, 1e-6)
    logits_w = out["within_logits"][row] / max(temperature, 1e-6)
    logp = candidate_log_probs(logits_f.unsqueeze(0), logits_w.unsqueeze(0),
                               mask.unsqueeze(0), family.unsqueeze(0))[0]
    if greedy:
        if extraction == "q":
            q = out["q"][row].masked_fill(~mask, -1e9)
            index = int(torch.argmax(q))
        else:
            index = int(torch.argmax(logp))
        return index, float(logp[index])
    if extraction == "q":
        q = out["q"][row].masked_fill(~mask, -1e9)
        index = int(torch.multinomial(torch.softmax(q / max(temperature, 1e-6), dim=-1), 1))
        return index, float(logp[index])
    probs_f = torch.softmax(logits_f, dim=-1)
    f = int(torch.multinomial(probs_f, 1))
    m = (family == f) & mask
    if not m.any():
        index = int(torch.argmax(logp))
        return index, float(logp[index])
    probs = torch.softmax(logits_w.masked_fill(~m, -1e9), dim=-1)
    index = int(torch.multinomial(probs, 1))
    return index, float(logp[index])


# ---------------------------------------------------------------------------
# Rollout
# ---------------------------------------------------------------------------
def self_supervised_labels(state, velocity, model, failed=False):
    """Observable R2.2 aux targets: jam risk, queued spawn type, piece demand."""
    near_spawn_stationary = any(
        float(row[3]) >= 580.0
        and abs(float(velocity.get(int(row[0]), 0.0))) < 1e-9
        for row in state.conveyor)
    jam = 1.0 if (near_spawn_stationary or failed) else 0.0
    queued = int(state.dump[0][1]) if state.dump else -1
    demand = piece_demand(GridBoardView(state), model)
    return jam, queued, demand


def wait_into_jam_penalty(candidate_kind, jam_label, config) -> float:
    """R2.3: charge a WAIT that leaves a piece stationary near the spawn."""
    if (config.jam_wait_penalty > 0.0 and jam_label > 0.0
            and int(candidate_kind) == int(CandidateKind.WAIT)):
        return -float(config.jam_wait_penalty)
    return 0.0


def _lane_state(episode, burn_in):
    return {"events": deque(maxlen=burn_in), "episode": episode,
            "goal": BELT_RELIEF, "goal_stale": 0, "goal_selected": False}


class Rollout:
    def __init__(self, config: GrailConfig, mech: MechanicsAdapter, tracker: PhysicalRejectionTracker,
                 device, rng):
        self.config = config
        self.mech = mech
        self.tracker = tracker
        self.device = device
        self.rng = rng
        self.decisions = []
        self.lanes = {}

    def prepare(self, lane, state, exploring=True, velocity=None):
        candidates = enumerate_candidates(state)
        if not candidates:
            return None
        selection = self.mech.select(state, candidates, tracker=self.tracker, lane=lane,
                                     exploring=exploring, k_place=self.config.k_place)
        chosen = list(selection.control) + list(selection.placements)
        if not chosen:
            return None
        view = selection.info.get("view") or GridBoardView(state)
        placement_indices = [i for i, c in enumerate(chosen) if c.kind in (0, 4)]
        placements = [chosen[i] for i in placement_indices]
        after = self.mech.afterstate(view, placements, tracker=self.tracker, lane=lane)
        features, families, target_rc, _ = candidate_features(
            state, chosen, view, after, placement_indices)
        return {
            "chosen": chosen,
            "cand": features,
            "family": families,
            "target_rc": target_rc,
            "state": state_features(state, self.config.max_episode_ticks, velocity=velocity),
        }


def _pad_events(events, burn_in):
    out = np.zeros((burn_in, EVENT_DIM), dtype=np.float32)
    if events:
        trimmed = np.asarray(list(events)[-burn_in:], dtype=np.float32)
        out[-len(trimmed):] = trimmed
    return out


def select_goal(logits, valid, rng=None, greedy=False) -> int:
    """Pick a high-level goal slot from ``(logits, valid)``."""
    logits = np.asarray(logits, dtype=np.float64)
    valid = np.asarray(valid, dtype=bool)
    masked = np.where(valid, logits, -1e9)
    if greedy or rng is None:
        return int(np.argmax(masked))
    weights = np.exp(masked - masked.max())
    weights[~valid] = 0.0
    total = weights.sum()
    if total <= 0:
        return int(np.argmax(masked))
    return int(rng.choices(range(len(weights)), weights=weights)[0])


def relief_available(state) -> bool:
    """BELT_RELIEF is only legal when the conveyor is actually under pressure.

    R2.3 lowered the thresholds (was x>=580 / 40 pieces / 40 dumps) because the
    R2.2 losses ended on WAIT at ~0.80 progress: relief arrived after the belt
    was already committed to a jam.
    """
    if int(state.dump_count) >= 30:
        return True
    if len(state.conveyor) >= 32:
        return True
    return any(float(row[3]) >= 520.0 for row in state.conveyor)


def goal_reselect_needed(state, current, stale, h_goal, relief_ok=True) -> bool:
    """Temporal goal persistence: keep a goal until it completes or times out."""
    if current is None:
        return True
    current = int(current)
    if current < 0:  # BELT_RELIEF ends as soon as the belt is not at risk
        return (not relief_ok) or int(stale) >= int(h_goal)
    done, total = group_progress(state, current)
    if total == 0 or done >= total:
        return True
    return int(stale) >= int(h_goal)


def note_goal_stale(stale, start, end, group) -> int:
    """Consecutive decisions without progress on the active goal group."""
    if group is None or int(group) < 0:
        # BELT_RELIEF persists while the belt is under pressure; do not age it
        # out by stale count.  The caller will reselect when relief_available()
        # returns False.
        return 0
    before, _ = group_progress(start, int(group))
    after, _ = group_progress(end, int(group))
    return 0 if after > before else int(stale) + 1


def alive_goal(goal, stale, state, logits, valid, h_goal, rng=None, greedy=False):
    """Return ``(goal, stale, selected)`` with persistence and relief gating."""
    valid = np.array(valid, dtype=bool)
    relief_ok = relief_available(state)
    if not relief_ok and valid[:-1].any():
        valid[-1] = False
    if goal_reselect_needed(state, goal, stale, h_goal, relief_ok=relief_ok):
        slot = select_goal(logits, valid, rng, greedy)
        group = BELT_RELIEF if slot == GOAL_COUNT - 1 else int(slot)
        return group, 0, True
    return int(goal), int(stale), False


def win_buffer_decisions(decisions, lane, episode):
    """Decisions from the episode that just won, not earlier ones in the lane.

    A lane can finish several episodes inside one rollout; filtering by lane
    alone would copy a prior losing episode's actions into the AWR win buffer.
    """
    return [r for r in decisions
            if r["lane"] == lane and r["episode"] == episode]


def _record(rollout, lane, step, prepared, index, logp, value, q, episode, events):
    sf = prepared["state"]
    return {
        "lane": lane, "episode": episode, "step": step,
        "grid": sf["grid"], "belt": sf["belt"], "global": sf["global"],
        "events": events, "cand": prepared["cand"], "family": prepared["family"],
        "target_rc": prepared["target_rc"], "index": int(index),
        "logp": float(logp), "value": float(value), "q": float(q),
        "reward": 0.0, "dt": 0, "done": False,
    }


def run(root, data, device="cpu", instances=16, additional_options=40000, seed=1,
        checkpoint_interval_options=2000, verbose=True, learning_rate=None,
        entropy_coef=None, checkpoint=None, awr_weight=None, awr_temperature=None,
        awr_kl=None, awr_from=None):
    config, model, counters = restore(root, device, checkpoint)
    if learning_rate is not None:
        config.learning_rate = float(learning_rate)
    if entropy_coef is not None:
        config.entropy_coef = float(entropy_coef)
    if awr_weight is not None:
        config.awr_weight = float(awr_weight)
    if awr_temperature is not None:
        config.awr_temperature = float(awr_temperature)
    if awr_kl is not None:
        config.awr_kl = float(awr_kl)
    # Hierarchical warm-start from an R1.1 checkpoint is unstable at the
    # default 3e-4; the R2.1 recovery used 1e-4.  Cap automatically if the
    # caller did not explicitly request a lower rate.
    if config.hierarchical and config.learning_rate > 1e-4:
        print("grail_train: capping hierarchical learning_rate %.2e -> 1e-4"
              % config.learning_rate, flush=True)
        config.learning_rate = 1e-4
    persist_effective_config(root, config)
    # KL-anchored AWR: freeze a reference of the warm-start policy for this round.
    reference = None
    if awr_from is not None:
        reference = copy.deepcopy(model).to(device)
        reference.eval()
        for parameter in reference.parameters():
            parameter.requires_grad_(False)
    runtime_path = Path(root) / "runtime.json"
    runtime = json.loads(runtime_path.read_text()) if runtime_path.exists() else {}
    interval = int(runtime.get("checkpoint_interval_options", checkpoint_interval_options))
    model.train()
    mech = MechanicsAdapter(config.mechanics_checkpoint, device=device, k_place=config.k_place,
                            min_p_accept=config.min_p_accept,
                            allow_pick_only=config.allow_pick_only)
    tracker = PhysicalRejectionTracker(instances)
    rng = random.Random(seed)
    random.seed(seed)
    torch.manual_seed(seed)
    np.random.seed(seed)
    base_params, goal_params = [], []
    for name, parameter in model.named_parameters():
        if name.startswith("goals.") or name.startswith("film.") or name.startswith("goal_"):
            goal_params.append(parameter)
        else:
            base_params.append(parameter)
    # The high-level head is trained by its own return signal; a lower learning
    # rate keeps that signal from swamping the shared low-level policy.
    optimizer = torch.optim.AdamW([
        {"params": base_params, "lr": config.learning_rate},
        {"params": goal_params, "lr": min(config.learning_rate, 1e-4)},
    ])
    env = CandidateOptionEnvironment(instances, data_dir=data,
                                     library_path="cpp/simulator/origamo_sim_native.dll")
    levels = list(config.training_levels)
    lane_level = np.array([levels[i % len(levels)] for i in range(instances)], dtype=np.int64)
    lane_seed = np.array([rng.randint(config.training_seed_start, config.training_seed_end)
                          for _ in range(instances)], dtype=np.int64)
    lane_diff = np.full(instances, config.training_difficulty, dtype=np.int64)
    max_ticks = np.array([config.episode_ticks_by_level.get(int(l), config.max_episode_ticks)
                          for l in lane_level], dtype=np.int64)
    observation = env.reset(lane_seed, lane_level, lane_diff, max_ticks)
    episodes = [0] * instances
    steps = [0] * instances
    primitives = [[] for _ in range(instances)]
    prev_positions = [dict() for _ in range(instances)]
    rollout = Rollout(config, mech, tracker, device, rng)
    for lane in range(instances):
        rollout.lanes[lane] = _lane_state(episodes[lane], config.belief_burn_in)
        tracker.reset(lane)
    win_buffer = []
    if awr_from is not None:
        seeded = torch.load(awr_from, map_location="cpu", weights_only=False)
        win_buffer = list(seeded)
        print("grail_train: seeded %d AWR decisions from %s" % (len(win_buffer), awr_from),
              flush=True)
    started = time.perf_counter()
    last_report = started
    next_checkpoint = ((counters["options"] // interval) + 1) * interval
    target_options = counters["options"] + additional_options
    losses = Counter()

    def reset_lane(lane):
        episodes[lane] += 1
        steps[lane] = 0
        primitives[lane] = []
        prev_positions[lane] = {}
        tracker.reset(lane)
        rollout.lanes[lane] = _lane_state(episodes[lane], config.belief_burn_in)
        level = levels[int(rng.randrange(len(levels)))]
        new_seed = rng.randint(config.training_seed_start, config.training_seed_end)
        ticks = config.episode_ticks_by_level.get(level, config.max_episode_ticks)
        return env.reset_selected(np.array([lane], dtype=np.uint32),
                                  np.array([new_seed], dtype=np.int64),
                                  np.array([level], dtype=np.int64),
                                  np.array([config.training_difficulty], dtype=np.int64),
                                  np.array([ticks], dtype=np.int64))

    while counters["options"] < target_options:
        active, prepared, states = [], [], []
        for lane in range(instances):
            state = visible_state(observation, lane)
            if state.status != EpisodeStatus.IN_PROGRESS:
                observation = reset_lane(lane)
                state = visible_state(observation, lane)
            prep = rollout.prepare(lane, state, exploring=True,
                                   velocity=belt_velocity(prev_positions[lane], state.conveyor))
            if prep is None:
                observation = reset_lane(lane)
                continue
            active.append(lane)
            prepared.append(prep)
            states.append(state)
        if not active:
            continue
        # Forward all active lanes in one policy batch.
        records = []
        for lane, prep in zip(active, prepared):
            sf = prep["state"]
            records.append({
                "grid": sf["grid"], "belt": sf["belt"], "global": sf["global"],
                "events": _pad_events(rollout.lanes[lane]["events"], config.belief_burn_in),
                "cand": prep["cand"], "family": prep["family"],
                "target_rc": prep["target_rc"],
            })
        if config.hierarchical:
            with torch.no_grad():
                goal_logits, goal_valid = goal_batch(model, records, device)
            for row, lane in enumerate(active):
                info = rollout.lanes[lane]
                group, stale, selected = alive_goal(
                    info.get("goal", BELT_RELIEF), info.get("goal_stale", 0),
                    states[row], goal_logits[row], goal_valid[row],
                    config.h_goal, rng)
                info["goal"], info["goal_stale"], info["goal_selected"] = group, stale, selected
                prepared[row]["goal_group"] = group
        else:
            for prep in prepared:
                prep["goal_group"] = BELT_RELIEF
        for record, prep in zip(records, prepared):
            record["goal_group"] = prep["goal_group"]
            prep["events"] = record["events"]
        with torch.no_grad():
            out = forward_batch(model, records, device, config.belief_burn_in)
        actions, chosen_list, logps, values, qs = [], [], [], [], []
        for row, (lane, prep) in enumerate(zip(active, prepared)):
            index, logp = sample_action(out, row, 1.0, False, rng)
            actions.append(prep["chosen"][index])
            chosen_list.append(index)
            logps.append(logp)
            values.append(float(out["value"][row]))
            qs.append(float(out["q"][row, index]))
        transitions = env.execute(actions, np.asarray(active, dtype=np.uint32))
        truncated_context = []
        for row, (lane, prep, transition) in enumerate(zip(active, prepared, transitions)):
            observation = env.observation
            state = prep["state"]
            chosen = prep["chosen"][chosen_list[row]]
            reward = grail_option_reward(transition, config)
            # Rejection memory is keyed by the physical attempt.
            if transition.candidate.kind in (CandidateKind.TRY, CandidateKind.TRY_SELECTED):
                view = GridBoardView(transition.start_observation)
                key = view.key_for(transition.start_observation, transition.candidate)
                tracker.record(lane, key, bool(transition.placement_rejected))
            event = event_features(transition)
            rollout.lanes[lane]["events"].append(event)
            for primitive in transition.primitive_actions:
                primitives[lane].append({
                    "kind": int(primitive.kind),
                    "object_id": int(primitive.object_id),
                    "parameter": int(primitive.parameter),
                    "outcome": int(primitive.outcome),
                })
            record = _record(rollout, lane, steps[lane], prep, chosen_list[row],
                             logps[row], values[row], qs[row], episodes[lane],
                             prep["events"])
            info = rollout.lanes[lane]
            goal = info.get("goal", BELT_RELIEF)
            record["goal_group"] = int(goal)
            record["goal_index"] = goal_index(goal)
            record["goal_selected"] = bool(info.get("goal_selected", False))
            record["intrinsic"] = float(goal_intrinsic_reward(
                transition.start_observation, transition.end_observation, goal, config))
            info["goal_stale"] = note_goal_stale(
                info.get("goal_stale", 0), transition.start_observation,
                transition.end_observation, goal)
            end_state = transition.end_observation
            # Velocity during this option = end - start.  prev_positions still
            # holds the start of the *previous* option, so use the current
            # option's start directly.
            start_positions = {int(r[0]): float(r[3])
                             for r in transition.start_observation.conveyor}
            end_velocity = belt_velocity(start_positions, end_state.conveyor)
            failed = bool(transition.terminated and int(transition.native_terminal_reason)
                          == int(TerminalReason.ORIGINAL_FAILURE))
            jam_label, queued_label, demand_label = self_supervised_labels(
                end_state, end_velocity, mech.model, failed=failed)
            record["jam_label"] = jam_label
            record["queued_label"] = queued_label
            record["demand_label"] = demand_label
            reward += wait_into_jam_penalty(chosen.kind, jam_label, config)
            record["reward"] = reward
            record["dt"] = int(transition.elapsed_ticks_total)
            record["done"] = bool(transition.terminated or transition.truncated)
            record["truncated"] = bool(transition.truncated)
            record["placement_accepted"] = bool(transition.placement_accepted)
            record["placement_rejected"] = bool(transition.placement_rejected)
            record["level"] = int(transition.level)
            record["seed"] = int(transition.seed)
            rollout.decisions.append(record)
            if record["truncated"] and config.bootstrap_truncation and not config.truncate_as_terminal:
                end_sf = state_features(transition.end_observation,
                                        config.max_episode_ticks,
                                        velocity=belt_velocity(start_positions,
                                                               transition.end_observation.conveyor))
                truncated_context.append((record, {
                    "grid": end_sf["grid"], "belt": end_sf["belt"],
                    "global": end_sf["global"],
                    "events": _pad_events(rollout.lanes[lane]["events"],
                                          config.belief_burn_in),
                }))
            # Store the START of this option so the next decision can compute
            # real belt movement (end - start).  Using end_observation made
            # velocity identically zero and broke the jam/partial-observability
            # signal (R2.x bug).
            prev_positions[lane] = {int(r[0]): float(r[3])
                                    for r in transition.start_observation.conveyor}
            counters["options"] += 1
            counters["native_ticks"] += int(transition.elapsed_ticks_total)
            steps[lane] += 1
            won = bool(transition.terminated and
                       int(transition.native_terminal_reason) == int(TerminalReason.SOLVED))
            if won:
                counters["victories"] += 1
                archive = {
                    "level": int(transition.level), "difficulty": int(transition.difficulty),
                    "seed": int(transition.seed),
                    "completion_ticks": int(transition.end_observation.ticks),
                    "primitives": primitives[lane], "win_schema": 2, "decisions": [],
                }
                atomic_json(win_archive_path(root, transition.level, transition.difficulty,
                                             transition.seed, counters["options"]), archive)
                win_buffer.extend(win_buffer_decisions(
                    rollout.decisions, lane, record["episode"]))
                win_buffer = win_buffer[-2048:]
            if record["done"]:
                counters["episodes"] += 1
                observation = reset_lane(lane)
            observation = env.observation
        if truncated_context:
            values = value_batch(model, [item[1] for item in truncated_context], device)
            for (record, _value_record), value in zip(truncated_context, values):
                record["bootstrap_value"] = float(value)
        if len(rollout.decisions) >= config.rollout_options:
            _assign_segment_bootstrap(rollout, model, observation, config, device,
                                      prev_positions)
            metrics = train_update(model, optimizer, rollout, config, device, win_buffer,
                                   reference)
            counters["updates"] += 1
            losses.update(metrics)
            rollout.decisions = []
        if counters["options"] >= next_checkpoint:
            save(root, config, model, counters)
            while next_checkpoint <= counters["options"]:
                next_checkpoint += interval
        now = time.perf_counter()
        if verbose and now - last_report >= 10:
            last_report = now
            elapsed = max(now - started, 1e-9)
            public = {k: int(v) for k, v in counters.items()}
            print(json.dumps({**public,
                              "win_rate": counters["victories"] / max(1, counters["episodes"]),
                              "options_per_second": (counters["options"] - (target_options - additional_options)) / elapsed,
                              **{f"loss_{k}": float(v) for k, v in losses.items()}}), flush=True)
            losses = Counter()
    save(root, config, model, counters)
    env.close()
    elapsed = max(time.perf_counter() - started, 1e-9)
    return {**counters, "seconds": elapsed,
            "options_per_second": additional_options / elapsed,
            "win_rate": counters["victories"] / max(1, counters["episodes"])}


def _assign_segment_bootstrap(rollout, model, observation, config, device, prev_positions):
    """Attach ``V(s_next)`` to the last decision of every unfinished lane episode.

    Without this the GAE recursion bootstraps from 0 at each rollout boundary,
    which biases every segment boundary toward the time cost and is a large
    part of the R1 value-ranking failure.
    """
    last = {}
    for record in rollout.decisions:
        last[(record["lane"], record["episode"])] = record
    pending = []
    for (lane, _episode), record in last.items():
        if record["done"]:
            continue
        state = visible_state(observation, lane)
        if state.status != EpisodeStatus.IN_PROGRESS:
            continue
        sf = state_features(state, config.max_episode_ticks,
                            velocity=belt_velocity(prev_positions[lane], state.conveyor))
        pending.append((record, {
            "grid": sf["grid"], "belt": sf["belt"], "global": sf["global"],
            "events": _pad_events(rollout.lanes[lane]["events"], config.belief_burn_in),
        }))
    if not pending:
        return
    with torch.no_grad():
        values = value_batch(model, [item[1] for item in pending], device)
    for (record, _value_record), value in zip(pending, values):
        record["bootstrap_value"] = float(value)


def train_update(model, optimizer, rollout, config, device, win_buffer, reference=None):
    records = rollout.decisions
    if not records:
        return {}
    # GAE per (lane, episode): an episode reset must break the recursion.
    by_episode = {}
    for record in records:
        by_episode.setdefault((record["lane"], record["episode"]), []).append(record)
    gamma = config.gamma_per_tick

    def compute_gae(reward_key, advantage_key, return_key=None):
        for episode_records in by_episode.values():
            gae = 0.0
            for i in range(len(episode_records) - 1, -1, -1):
                record = episode_records[i]
                if i + 1 < len(episode_records):
                    next_value = episode_records[i + 1]["value"]
                else:
                    next_value = record.get("bootstrap_value", 0.0)
                terminal = bool(record["done"])
                if (terminal and record.get("truncated")
                        and config.bootstrap_truncation
                        and not config.truncate_as_terminal):
                    terminal = False
                alive = 0.0 if terminal else 1.0
                discount = gamma ** max(1, record["dt"])
                delta = record[reward_key] + discount * next_value * alive - record["value"]
                gae = delta + discount * config.gae_lambda * alive * gae
                record[advantage_key] = gae
                if return_key is not None:
                    record[return_key] = gae + record["value"]
        values = np.array([r[advantage_key] for r in records], dtype=np.float32)
        for record, value in zip(records, values):
            record["raw_" + advantage_key] = float(value)
        if len(values) > 1:
            values = (values - values.mean()) / (values.std() + 1e-8)
        for record, value in zip(records, values):
            record[advantage_key] = float(value)

    compute_gae("reward", "advantage", "return")
    advantage_key = "advantage"
    if config.hierarchical:
        # The critic and the high-level goal policy use the true extrinsic
        # return; only the low-level actor sees the intrinsic goal bonus.
        for record in records:
            record["reward_total"] = record["reward"] + record.get("intrinsic", 0.0)
        compute_gae("reward_total", "advantage_low")
        advantage_key = "advantage_low"
        for episode_records in by_episode.values():
            current = None
            running = 0.0
            for record in episode_records:
                if record.get("goal_selected"):
                    if current is not None:
                        current["goal_adv"] = running
                    current, running = record, 0.0
                if current is not None:
                    running += record["raw_advantage_low"]
            if current is not None:
                current["goal_adv"] = running
    indices = np.arange(len(records))
    metrics = {}
    model.train()
    for epoch in range(config.updates_per_iteration):
        np.random.shuffle(indices)
        totals = Counter()
        for start in range(0, len(indices), config.batch_decisions):
            batch = [records[int(i)] for i in indices[start:start + config.batch_decisions]]
            out = forward_batch(model, batch, device, config.belief_burn_in)
            mask = out["cand_mask_t"]
            family = out["family_t"]
            logp_all = candidate_log_probs(out["family_logits"], out["within_logits"], mask, family)
            action = torch.tensor([r["index"] for r in batch], dtype=torch.long, device=device)
            logp = logp_all.gather(1, action[:, None]).squeeze(1)
            old_logp = torch.tensor([r["logp"] for r in batch], dtype=torch.float32, device=device)
            adv = torch.tensor([r[advantage_key] for r in batch], dtype=torch.float32, device=device)
            ret = torch.tensor([r["return"] for r in batch], dtype=torch.float32, device=device)
            ratio = torch.exp(logp - old_logp)
            policy_loss = -torch.min(ratio * adv,
                                     torch.clamp(ratio, 1 - config.clip, 1 + config.clip) * adv).mean()
            value_loss = F.mse_loss(out["value"], ret)
            # The dueling advantage head is supervised through Q(s, a_taken).
            # Without this line out["q"] (and therefore the acceptance ranking
            # gate) receives no gradient at all.
            q_taken = out["q"].gather(1, action[:, None]).squeeze(1)
            q_loss = F.smooth_l1_loss(q_taken, ret)
            entropy = policy_entropy(out["family_logits"], out["within_logits"], mask, family).mean()
            goal_loss = torch.zeros((), dtype=torch.float32, device=device)
            if (config.hierarchical and config.goal_coef > 0
                    and out.get("goal_logits") is not None):
                selected = [i for i, record in enumerate(batch)
                            if record.get("goal_selected")]
                if selected:
                    goal_logits = out["goal_logits"][selected]
                    goal_action = torch.tensor(
                        [batch[i]["goal_index"] for i in selected],
                        dtype=torch.long, device=device)
                    goal_logp = torch.log_softmax(goal_logits, dim=-1).gather(
                        1, goal_action[:, None]).squeeze(1)
                    goal_adv = torch.tensor(
                        [batch[i].get("goal_adv", 0.0) for i in selected],
                        dtype=torch.float32, device=device)
                    if goal_adv.numel() > 1:
                        goal_adv = ((goal_adv - goal_adv.mean())
                                    / (goal_adv.std() + 1e-8)).clamp(-5.0, 5.0)
                    else:
                        goal_adv = goal_adv.clamp(-5.0, 5.0)
                    goal_loss = -(goal_logp * goal_adv).mean()
            loss = (policy_loss + config.value_coef * value_loss
                    + config.q_coef * q_loss - config.entropy_coef * entropy
                    + config.goal_coef * goal_loss)
            aux_loss = torch.zeros((), dtype=torch.float32, device=device)
            aux = out.get("aux")
            if config.aux_coef > 0 and aux is not None:
                jam_target = torch.tensor(
                    [float(r.get("jam_label", 0.0)) for r in batch],
                    dtype=torch.float32, device=device)
                aux_loss = F.binary_cross_entropy_with_logits(aux["jam_logit"], jam_target)
                queued_label = [int(r.get("queued_label", -1)) for r in batch]
                queued_rows = [i for i, value in enumerate(queued_label) if value >= 0]
                if queued_rows:
                    queued_index = torch.tensor(queued_rows, dtype=torch.long, device=device)
                    queued_target = torch.tensor(
                        [queued_label[i] for i in queued_rows],
                        dtype=torch.long, device=device)
                    aux_loss = aux_loss + F.cross_entropy(
                        aux["queued_logits"][queued_index], queued_target)
                demand_target = torch.tensor(
                    np.stack([np.asarray(r.get("demand_label", np.zeros(7)),
                                         dtype=np.float32) for r in batch]),
                    dtype=torch.float32, device=device)
                aux_loss = aux_loss + F.mse_loss(aux["demand"], demand_target)
                loss = loss + config.aux_coef * aux_loss
            if win_buffer and config.awr_weight > 0:
                win_batch = random.sample(win_buffer, min(len(win_buffer), len(batch)))
                wout = forward_batch(model, win_batch, device, config.belief_burn_in)
                wlogp = candidate_log_probs(wout["family_logits"], wout["within_logits"],
                                            wout["cand_mask_t"], wout["family_t"])
                waction = torch.tensor([r["index"] for r in win_batch], dtype=torch.long, device=device)
                wlp = wlogp.gather(1, waction[:, None]).squeeze(1)
                wr = torch.tensor([r.get("return", 0.0) for r in win_batch],
                                  dtype=torch.float32, device=device)
                wv = wout["value"]
                weight = torch.exp((wr - wv) / max(config.awr_temperature, 1e-6)).clamp_max(5.0)
                loss = loss - config.awr_weight * (weight * wlp).mean()
                if reference is not None and config.awr_kl > 0:
                    # KL anchor to the warm-start policy on the win states.
                    with torch.no_grad():
                        rout = forward_batch(reference, win_batch, device, config.belief_burn_in)
                        rlogp = candidate_log_probs(rout["family_logits"], rout["within_logits"],
                                                    rout["cand_mask_t"], rout["family_t"])
                    kl = (rlogp.exp() * (rlogp - wlogp)).sum(dim=1).mean()
                    loss = loss + config.awr_kl * kl
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), config.max_grad_norm)
            optimizer.step()
            totals["policy"] += float(policy_loss)
            totals["value"] += float(value_loss)
            totals["q"] += float(q_loss)
            totals["entropy"] += float(entropy)
            totals["goal"] += float(goal_loss)
            totals["aux"] += float(aux_loss)
            totals["batches"] += 1
        metrics = {k: v / max(1, totals["batches"]) for k, v in totals.items() if k != "batches"}
    return metrics


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
def _parse_range(spec):
    if ":" in spec:
        a, b = spec.split(":")
        return list(range(int(a), int(b) + 1))
    return [int(v) for v in spec.split(",") if v]


@torch.no_grad()
def evaluate(model_dir, data, device="cpu", seeds=None, level=104, difficulty=0,
             temperature=0.05, greedy=True, save_wins=True, max_options=600,
             checkpoint=None, extraction="family", min_p_accept=None, resources=None):
    config, model, counters = restore(model_dir, device, checkpoint)
    if min_p_accept is not None:
        config.min_p_accept = float(min_p_accept)
    model.eval()
    mech = MechanicsAdapter(config.mechanics_checkpoint, device=device, k_place=config.k_place,
                            min_p_accept=config.min_p_accept,
                            allow_pick_only=config.allow_pick_only)
    seeds = seeds or list(range(config.evaluation_seed_start, config.evaluation_seed_end + 1))
    instances = len(seeds)
    if resources is not None:
        # Generated level (ordinal resources.level_count - 1); the caller owns
        # and closes the resources object.
        env = CandidateOptionEnvironment(instances, resources=resources)
    else:
        env = CandidateOptionEnvironment(instances, data_dir=data,
                                         library_path="cpp/simulator/origamo_sim_native.dll")
    ticks = config.episode_ticks_by_level.get(int(level), config.max_episode_ticks)
    observation = env.reset(np.array(seeds, dtype=np.int64),
                            np.full(instances, int(level), dtype=np.int64),
                            np.full(instances, int(difficulty), dtype=np.int64),
                            np.full(instances, int(ticks), dtype=np.int64))
    tracker = PhysicalRejectionTracker(instances)
    for lane in range(instances):
        tracker.reset(lane)
    episodes = [{"seed": int(s), "level": int(level), "difficulty": int(difficulty),
                 "options": 0, "primitives": [], "max_groups": 0,
                 "q_accepted": [], "q_rejected": []} for s in seeds]
    events = [deque(maxlen=config.belief_burn_in) for _ in range(instances)]
    prev_positions = [dict() for _ in range(instances)]
    active = list(range(instances))
    done = [False] * instances
    goals = [BELT_RELIEF] * instances
    goal_stale = [0] * instances
    rng = random.Random(0)
    while active:
        prepared = []
        rows = []
        for lane in active:
            state = visible_state(observation, lane)
            if state.status != EpisodeStatus.IN_PROGRESS:
                done[lane] = True
                continue
            if episodes[lane]["options"] >= max_options:
                done[lane] = True
                continue
            candidates = enumerate_candidates(state)
            selection = mech.select(state, candidates, tracker=tracker, lane=lane,
                                    exploring=False, k_place=config.k_place)
            chosen = list(selection.control) + list(selection.placements)
            if not chosen:
                done[lane] = True
                continue
            view = selection.info.get("view") or GridBoardView(state)
            placement_indices = [i for i, c in enumerate(chosen) if c.kind in (0, 4)]
            after = mech.afterstate(view, [chosen[i] for i in placement_indices],
                                    tracker=tracker, lane=lane)
            feats, fam, trc, _ = candidate_features(state, chosen, view, after, placement_indices)
            sf = state_features(state, ticks,
                                velocity=belt_velocity(prev_positions[lane], state.conveyor))
            prepared.append({"lane": lane, "chosen": chosen, "cand": feats, "family": fam,
                             "target_rc": trc, "state": sf, "view": view})
            rows.append(lane)
        if not prepared:
            break
        records = [{"grid": p["state"]["grid"], "belt": p["state"]["belt"],
                    "global": p["state"]["global"],
                    "events": _pad_events(events[p["lane"]], config.belief_burn_in),
                    "cand": p["cand"], "family": p["family"],
                    "target_rc": p["target_rc"]} for p in prepared]
        if config.hierarchical:
            goal_logits, goal_valid = goal_batch(model, records, device)
            for row, prep in enumerate(prepared):
                lane = prep["lane"]
                group, stale, _selected = alive_goal(
                    goals[lane], goal_stale[lane],
                    visible_state(observation, lane),
                    goal_logits[row], goal_valid[row], config.h_goal, greedy=True)
                goals[lane], goal_stale[lane] = group, stale
                prep["goal_group"] = group
        else:
            for prep in prepared:
                prep["goal_group"] = BELT_RELIEF
        for record, prep in zip(records, prepared):
            record["goal_group"] = prep["goal_group"]
        out = forward_batch(model, records, device, config.belief_burn_in)
        actions = []
        for row, prep in enumerate(prepared):
            index, _ = sample_action(out, row, temperature, greedy, rng, extraction)
            actions.append(prep["chosen"][index])
            q = float(out["q"][row, index])
            if prep["chosen"][index].kind in (CandidateKind.TRY, CandidateKind.TRY_SELECTED):
                episodes[prep["lane"]]["pending_q"] = q
        transitions = env.execute(actions, np.asarray(rows, dtype=np.uint32))
        for lane, prep, transition in zip(rows, prepared, transitions):
            state = prep["state"]
            ep = episodes[lane]
            ep["options"] += 1
            ep["primitives"].extend({
                "kind": int(p.kind), "object_id": int(p.object_id),
                "parameter": int(p.parameter), "outcome": int(p.outcome),
            } for p in transition.primitive_actions)
            groups = _completed_groups(transition.end_observation)
            ep["max_groups"] = max(ep["max_groups"], groups)
            if transition.candidate.kind in (CandidateKind.TRY, CandidateKind.TRY_SELECTED):
                q = ep.pop("pending_q", 0.0)
                if transition.placement_accepted:
                    ep["q_accepted"].append(q)
                elif transition.placement_rejected:
                    ep["q_rejected"].append(q)
            if transition.candidate.kind in (CandidateKind.TRY, CandidateKind.TRY_SELECTED):
                view = GridBoardView(transition.start_observation)
                tracker.record(lane, view.key_for(transition.start_observation, transition.candidate),
                               bool(transition.placement_rejected))
            goal_stale[lane] = note_goal_stale(
                goal_stale[lane], transition.start_observation,
                transition.end_observation, goals[lane])
            won = bool(transition.terminated and
                       int(transition.native_terminal_reason) == int(TerminalReason.SOLVED))
            ep["won"] = won
            ep["final_progress"] = float(transition.end_observation.progress())
            if won and save_wins:
                archive = {
                    "level": int(transition.level), "difficulty": int(transition.difficulty),
                    "seed": int(transition.seed),
                    "completion_ticks": int(transition.end_observation.ticks),
                    "primitives": ep["primitives"], "win_schema": 2, "decisions": [],
                }
                atomic_json(win_archive_path(model_dir, transition.level, transition.difficulty,
                                             transition.seed, counters.get("options", 0)), archive)
            if transition.terminated or transition.truncated:
                done[lane] = True
            events[lane].append(event_features(transition))
            # Store the START of this option so the next decision can compute
            # real belt movement (end - start).  Using end_observation made
            # velocity identically zero and broke the jam/partial-observability
            # signal (R2.x bug).
            prev_positions[lane] = {int(r[0]): float(r[3])
                                    for r in transition.start_observation.conveyor}
        observation = env.observation
        active = [i for i in range(instances) if not done[i]]
    env.close()
    for ep in episodes:
        ep.setdefault("won", False)
        ep.setdefault("final_progress", 0.0)
    wins = sum(1 for ep in episodes if ep.get("won"))
    qa = [q for ep in episodes for q in ep["q_accepted"]]
    qr = [q for ep in episodes for q in ep["q_rejected"]]
    import statistics
    return {
        "games": len(episodes),
        "wins": int(wins),
        "win_rate": wins / max(1, len(episodes)),
        "mean_progress": float(np.mean([ep.get("final_progress", 0.0) for ep in episodes])),
        "max_groups_mean": float(np.mean([ep["max_groups"] for ep in episodes])),
        "episodes_with_completed_group": int(sum(1 for ep in episodes if ep["max_groups"] >= 1)),
        "q_accepted": float(np.mean(qa)) if qa else None,
        "q_rejected": float(np.mean(qr)) if qr else None,
        "q_gap": (float(np.mean(qa)) - float(np.mean(qr))) if qa and qr else None,
        "details": episodes,
    }


def _completed_groups(state) -> int:
    groups = {}
    for row in state.targets:
        kind, st, group = int(row[3]), int(row[4]), int(row[5])
        groups.setdefault(group, []).append(st == kind + 1)
    return sum(1 for values in groups.values() if all(values))


def verify_wins(model_dir, data, threads=1):
    from .ai007_train import verify_wins as verify
    return verify(model_dir, data, threads)


def parser():
    p = argparse.ArgumentParser(description="GRAIL v1 trainer")
    sub = p.add_subparsers(dest="command", required=True)
    i = sub.add_parser("init")
    i.add_argument("--model-dir", required=True)
    i.add_argument("--training-levels", default="104")
    i.add_argument("--evaluation-levels", default="104")
    i.add_argument("--training-seeds", default="1:3999999999")
    i.add_argument("--evaluation-seeds", default="4000000200:4000000215")
    i.add_argument("--max-episode-ticks", type=int, default=8000)
    i.add_argument("--k-place", type=int, default=64)
    i.add_argument("--hidden-dim", type=int, default=128)
    i.add_argument("--belief-burn-in", type=int, default=8)
    i.add_argument("--mechanics-checkpoint", default="python/ai/models/_grail_r0/mechanics.pt")
    i.add_argument("--hierarchical", action="store_true",
                   help="enable Stage R2 group-goal conditioning")
    i.add_argument("--h-goal", type=int, default=12)
    i.add_argument("--goal-coef", type=float, default=1.0)
    i.add_argument("--aux-coef", type=float, default=0.1)
    i.add_argument("--jam-wait-penalty", type=float, default=0.0)
    i.add_argument("--from", dest="from_checkpoint", default=None,
                   help="warm-start weights from an existing model directory")
    r = sub.add_parser("run")
    r.add_argument("--model-dir", required=True)
    r.add_argument("--data", required=True)
    r.add_argument("--device", default="cpu")
    r.add_argument("--instances", type=int, default=16)
    r.add_argument("--additional-options", type=int, required=True)
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--checkpoint-interval-options", type=int, default=2000)
    r.add_argument("--checkpoint", default=None)
    r.add_argument("--learning-rate", type=float, default=None)
    r.add_argument("--entropy-coef", type=float, default=None)
    r.add_argument("--awr-weight", type=float, default=None)
    r.add_argument("--awr-temperature", type=float, default=None)
    r.add_argument("--awr-kl", type=float, default=None)
    r.add_argument("--awr-from", default=None,
                   help="seed the AWR win buffer from a teacher decision buffer (.pt)")
    r.add_argument("--quiet", action="store_true")
    e = sub.add_parser("eval")
    e.add_argument("--model-dir", required=True)
    e.add_argument("--data", required=True)
    e.add_argument("--device", default="cpu")
    e.add_argument("--seeds", default=None)
    e.add_argument("--level", type=int, default=104)
    e.add_argument("--difficulty", type=int, default=0)
    e.add_argument("--temperature", type=float, default=0.05)
    e.add_argument("--stochastic", action="store_true")
    e.add_argument("--checkpoint", default=None)
    e.add_argument("--extraction", choices=("family", "q"), default="family")
    e.add_argument("--min-p-accept", type=float, default=None)
    e.add_argument("--max-options", type=int, default=600)
    e.add_argument("--output")
    v = sub.add_parser("verify-wins")
    v.add_argument("--model-dir", required=True)
    v.add_argument("--data", required=True)
    v.add_argument("--threads", type=int, default=1)
    s = sub.add_parser("status")
    s.add_argument("--model-dir", required=True)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    if args.command == "init":
        training = [int(v) for v in args.training_levels.split(",")]
        evaluation = [int(v) for v in args.evaluation_levels.split(",")]
        if set(training) & PROHIBITED or set(evaluation) & PROHIBITED:
            raise SystemExit("prohibited level requested")
        a, b = args.training_seeds.split(":")
        c, d = args.evaluation_seeds.split(":")
        config = GrailConfig(
            training_levels=training, evaluation_levels=evaluation,
            training_seed_start=int(a), training_seed_end=int(b),
            evaluation_seed_start=int(c), evaluation_seed_end=int(d),
            max_episode_ticks=args.max_episode_ticks, k_place=args.k_place,
            hidden_dim=args.hidden_dim, belief_burn_in=args.belief_burn_in,
            mechanics_checkpoint=args.mechanics_checkpoint,
            episode_ticks_by_level={level: args.max_episode_ticks for level in training},
            hierarchical=args.hierarchical, h_goal=args.h_goal,
            goal_coef=args.goal_coef, aux_coef=args.aux_coef,
            jam_wait_penalty=args.jam_wait_penalty,
        ).validate()
        initial_state = None
        if args.from_checkpoint:
            _source_config, source_model, _counters = restore(args.from_checkpoint, "cpu")
            initial_state = source_model.state_dict()
        initialize(args.model_dir, config, initial_state)
        print(json.dumps(asdict(config), indent=2))
    elif args.command == "run":
        print(json.dumps(run(args.model_dir, args.data, args.device, args.instances,
                             args.additional_options, args.seed,
                             args.checkpoint_interval_options, not args.quiet,
                             args.learning_rate, args.entropy_coef,
                             args.checkpoint, args.awr_weight, args.awr_temperature,
                             args.awr_kl, args.awr_from), indent=2))
    elif args.command == "eval":
        seeds = _parse_range(args.seeds) if args.seeds else None
        report = evaluate(args.model_dir, args.data, args.device, seeds, args.level,
                          args.difficulty, args.temperature, not args.stochastic,
                          max_options=args.max_options,
                          checkpoint=args.checkpoint, extraction=args.extraction,
                          min_p_accept=args.min_p_accept)
        summary = {k: v for k, v in report.items() if k != "details"}
        if args.output:
            Path(args.output).write_text(json.dumps(report, indent=2, default=float),
                                         encoding="utf-8")
        print(json.dumps(summary, indent=2, default=float))
    elif args.command == "verify-wins":
        print(json.dumps(verify_wins(args.model_dir, args.data, args.threads), indent=2))
    elif args.command == "status":
        print(json.dumps(json.loads((Path(args.model_dir) / "info/status.json").read_text()), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
