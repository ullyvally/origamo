"""Afterstate-pruned decision-time search for GRAIL (Stage R3).

Legal under the same 5b ruling as legacy ``planmode.py``: the search only
executes ordinary candidate options in the authentic simulator.  It never reads
hidden state, validity, or future spawns.  Because the native simulator exposes
no snapshot API, a branch is reconstructed by resetting from the episode seed
and replaying the already-executed option prefix.

Two modes (ROADMAP-AI.md Stage R3):

* ``analytical`` -- no simulator reset.  Scores the feasible placements with the
  frozen ``M_psi`` afterstate prediction blended into the model's within-family
  logits.  A fast inference-time booster.
* ``sim_beam`` -- authentic reset+replay, depth-1 beam of width ``W`` over the
  ``p_accept``-filtered placements plus the best control candidate.  Leaves are
  scored by ``V(s_leaf) + Phi_grail(s_leaf)``.  This is the teacher that
  harvests winning trajectories for KL-anchored AWR distillation.

Usage
-----
  python planmode_grail.py --model-dir models/_grail_r2e --data ../../original_files \
      --levels 6,71,84,102,104,106 --seed-start 4000000100 --seed-end 4000000147 \
      --mode sim_beam --width 4 --device cuda --archive-dir models/_grail_r2e \
      --out models/_grail_r2e/teacher_buffer.pt
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from origamo_ai.candidate_options import (CandidateKind, CandidateOptionEnvironment,
                                          enumerate_candidates, visible_state)
from origamo_ai.grail import (BELT_RELIEF, MechanicsAdapter, candidate_features,
                              event_features, grail_option_reward, grail_potential,
                              state_features)
from origamo_ai.grail_train import (_pad_events, alive_goal, atomic_json, belt_velocity,
                                    forward_batch, goal_batch, note_goal_stale, restore,
                                    sample_action, value_batch, win_archive_path)
from origamo_ai.grid_mechanics import GridBoardView, PhysicalRejectionTracker
from origamo_ai.simulator import EpisodeStatus, TerminalReason

PLACEMENT_KINDS = (int(CandidateKind.TRY), int(CandidateKind.TRY_SELECTED))


def _max_ticks(config, level):
    return int(config.episode_ticks_by_level.get(int(level), config.max_episode_ticks))


def prepare(config, mech, tracker, lane, state, velocity):
    """Per-decision payload: mirrors ``grail_train.Rollout.prepare``."""
    candidates = enumerate_candidates(state)
    if not candidates:
        return None
    selection = mech.select(state, candidates, tracker=tracker, lane=lane,
                            exploring=False, k_place=config.k_place)
    chosen = list(selection.control) + list(selection.placements)
    if not chosen:
        return None
    view = selection.info.get("view") or GridBoardView(state)
    placement_indices = [i for i, c in enumerate(chosen) if int(c.kind) in PLACEMENT_KINDS]
    placements = [chosen[i] for i in placement_indices]
    after = mech.afterstate(view, placements, tracker=tracker, lane=lane)
    features, families, target_rc, _ = candidate_features(
        state, chosen, view, after, placement_indices)
    return {"chosen": chosen, "cand": features, "family": families, "target_rc": target_rc,
            "state": state_features(state, config.max_episode_ticks, velocity=velocity),
            "placement_indices": placement_indices, "after": after}


def _state_only(sf, events):
    return {"grid": sf["grid"], "belt": sf["belt"], "global": sf["global"], "events": events}


def _full_record(prep, events, goal_group):
    return {"grid": prep["state"]["grid"], "belt": prep["state"]["belt"],
            "global": prep["state"]["global"], "events": events, "cand": prep["cand"],
            "family": prep["family"], "target_rc": prep["target_rc"],
            "goal_group": int(goal_group)}


def analytical_choice(prep, out, beta_after=0.25):
    """Score placements from the frozen afterstate prediction; no simulator call."""
    within = out["within_logits"][0].detach().cpu().numpy()
    after = prep["after"] or {}
    scores = np.array(within, dtype=np.float64)
    place = prep["placement_indices"]
    if place and after:
        bonus = (beta_after * (np.asarray(after["delta_completed"], dtype=np.float64)
                               + np.asarray(after["completes_group"], dtype=np.float64)
                               + np.asarray(after["group_frac_after"], dtype=np.float64)))
        for k, idx in enumerate(place):
            scores[idx] += bonus[k]
    mask = out["cand_mask_t"][0].detach().cpu().numpy()
    scores[~mask] = -1e18
    return int(np.argmax(scores))


def sim_beam_choice(config, model, mech, search_env, state, events, prefix, prep, out,
                    seed, level, difficulty, max_ticks, width, min_p_accept, device):
    """Authentic reset+replay beam; returns the index into ``prep['chosen']``."""
    chosen = prep["chosen"]
    within = out["within_logits"][0].detach().cpu().numpy()
    after = prep["after"] or {}
    pacc = np.asarray(after["p_accept"], dtype=np.float64) if after.get("p_accept") is not None \
        else np.zeros(len(prep["placement_indices"]))

    ranked = []
    for k, idx in enumerate(prep["placement_indices"]):
        if pacc[k] > min_p_accept:
            ranked.append((float(within[idx]), int(idx)))
    ranked.sort(key=lambda t: -t[0])
    root_idx = [idx for _, idx in ranked[:max(1, width - 1)]]
    control = [i for i, c in enumerate(chosen) if int(c.kind) not in PLACEMENT_KINDS]
    if control:
        root_idx.append(max(control, key=lambda i: float(within[i])))
    seen = set()
    root_idx = [i for i in root_idx if not (i in seen or seen.add(i))]
    if not root_idx:
        return None

    count = min(len(root_idx), search_env.instance_count)
    root_idx = root_idx[:count]
    root_options = [chosen[i] for i in root_idx]
    ids = np.arange(count, dtype=np.uint32)
    search_env.reset(seed, level, difficulty, int(max_ticks))

    s_events = [deque(maxlen=config.belief_burn_in) for _ in range(count)]
    s_prev = [dict() for _ in range(count)]
    s_tracker = PhysicalRejectionTracker(count)
    for lane in range(count):
        s_tracker.reset(lane)
    for option in prefix:
        transitions = search_env.execute([option] * count, ids)
        for lane, transition in enumerate(transitions):
            s_events[lane].append(event_features(transition))
            s_prev[lane] = {int(r[0]): float(r[3]) for r in transition.start_observation.conveyor}
            if int(transition.candidate.kind) in PLACEMENT_KINDS:
                view = GridBoardView(transition.start_observation)
                s_tracker.record(lane, view.key_for(transition.start_observation,
                                                    transition.candidate),
                                 bool(transition.placement_rejected))

    # Replay is deterministic: a fresh replay must reproduce the real state.
    if prefix:
        replay_state = visible_state(search_env.observation, 0)
        if replay_state != state:
            raise RuntimeError("sim_beam prefix replay did not reproduce the root state")

    transitions = search_env.execute(root_options, ids)
    scores = [None] * count
    leaf_records, leaf_slots = [], []
    for lane, transition in enumerate(transitions):
        if transition.terminated or transition.truncated:
            scores[lane] = grail_option_reward(transition, config)
            continue
        events_l = _pad_events(list(s_events[lane]) + [event_features(transition)],
                               config.belief_burn_in)
        leaf = transition.end_observation
        sf = state_features(leaf, config.max_episode_ticks,
                            velocity=belt_velocity(s_prev[lane], leaf.conveyor))
        leaf_records.append({"grid": sf["grid"], "belt": sf["belt"], "global": sf["global"],
                             "events": events_l})
        leaf_slots.append(lane)
    if leaf_records:
        values = value_batch(model, leaf_records, device).detach().cpu().numpy()
        for slot, value in zip(leaf_slots, values):
            transition = transitions[slot]
            scores[slot] = grail_option_reward(transition, config) + (
                config.gamma_per_tick ** transition.elapsed_ticks_total) * (
                float(value) + grail_potential(transition.end_observation))
    best = int(np.argmax([s if s is not None else -1e18 for s in scores]))
    return root_idx[best]


@torch.no_grad()
def run_search(model_dir, data, levels, seed_start, seed_end, mode="sim_beam", width=4,
               min_p_accept=0.5, every=1, min_progress=0.0, max_options=600, threads=2,
               device="cpu", checkpoint=None, archive_dir=None, buffer_path=None,
               limit=None, beta_after=0.25, seed=7, verbose=True):
    config, model, counters = restore(model_dir, device, checkpoint)
    model.eval()
    mech = MechanicsAdapter(config.mechanics_checkpoint, device=device, k_place=config.k_place,
                            min_p_accept=config.min_p_accept,
                            allow_pick_only=config.allow_pick_only)
    results = []
    buffer = []
    totals = {"decisions": 0, "searched": 0, "search_seconds": 0.0, "wins": 0}
    instances = max(1, width)
    with CandidateOptionEnvironment(1, threads, data_dir=data,
                                    gamma_per_tick=config.gamma_per_tick) as real_env, \
            CandidateOptionEnvironment(instances, threads, data_dir=data,
                                       gamma_per_tick=config.gamma_per_tick) as search_env:
        episode = 0
        for level in levels:
            for game_seed in range(int(seed_start), int(seed_end) + 1):
                if limit is not None and episode >= limit:
                    break
                episode += 1
                difficulty = config.evaluation_difficulty
                ticks = _max_ticks(config, level)
                real_env.reset(int(game_seed), int(level), difficulty, ticks)
                tracker = PhysicalRejectionTracker(1)
                tracker.reset(0)
                events = deque(maxlen=config.belief_burn_in)
                prev_positions = {}
                goal, goal_stale = BELT_RELIEF, 0
                prefix, primitives, decisions = [], [], []
                options = 0
                search_due = 0
                transition = None
                won = False
                while options < max_options:
                    state = visible_state(real_env.observation, 0)
                    if int(state.status) != int(EpisodeStatus.IN_PROGRESS):
                        break
                    velocity = belt_velocity(prev_positions, state.conveyor)
                    prep = prepare(config, mech, tracker, 0, state, velocity)
                    if prep is None:
                        break
                    events_padded = _pad_events(list(events), config.belief_burn_in)
                    if config.hierarchical:
                        logits, valid = goal_batch(
                            model, [_state_only(prep["state"], events_padded)], device)
                        goal, goal_stale, _sel = alive_goal(
                            goal, goal_stale, state, logits[0], valid[0], config.h_goal,
                            greedy=True)
                    out = forward_batch(model, [_full_record(prep, events_padded, goal)],
                                        device, config.belief_burn_in)

                    index = None
                    if (mode != "off" and search_due >= every
                            and state.progress() >= min_progress):
                        started = time.perf_counter()
                        if mode == "analytical":
                            index = analytical_choice(prep, out, beta_after)
                        else:
                            index = sim_beam_choice(
                                config, model, mech, search_env, state, events_padded,
                                prefix, prep, out, int(game_seed), int(level), difficulty,
                                ticks, width, min_p_accept, device)
                        totals["searched"] += 1
                        totals["search_seconds"] += time.perf_counter() - started
                        if index is not None:
                            search_due = 0
                    if index is None:
                        index, _logp = sample_action(out, 0, 1.0, True, None, "family")

                    option = prep["chosen"][index]
                    transition = real_env.execute([option])[0]
                    options += 1
                    search_due += 1
                    prefix.append(option)
                    primitives.extend(rec.to_dict() for rec in transition.primitive_actions)
                    reward = grail_option_reward(transition, config)
                    dt = int(transition.elapsed_ticks_total)
                    decisions.append({
                        "grid": prep["state"]["grid"], "belt": prep["state"]["belt"],
                        "global": prep["state"]["global"], "events": events_padded,
                        "cand": prep["cand"], "family": prep["family"],
                        "target_rc": prep["target_rc"], "index": int(index),
                        "goal_group": int(goal), "reward": float(reward), "dt": dt,
                    })
                    events.append(event_features(transition))
                    prev_positions = {int(r[0]): float(r[3])
                                      for r in transition.start_observation.conveyor}
                    if int(transition.candidate.kind) in PLACEMENT_KINDS:
                        view = GridBoardView(transition.start_observation)
                        tracker.record(0, view.key_for(transition.start_observation,
                                                       transition.candidate),
                                       bool(transition.placement_rejected))
                    goal_stale = note_goal_stale(goal_stale, transition.start_observation,
                                                 transition.end_observation, goal)
                    totals["decisions"] += 1
                    if transition.terminated or transition.truncated:
                        won = bool(transition.terminated and int(transition.native_terminal_reason)
                                   == int(TerminalReason.SOLVED))
                        break

                if won:
                    totals["wins"] += 1
                    discounted = 0.0
                    for rec in reversed(decisions):
                        discounted = rec["reward"] + (config.gamma_per_tick ** rec["dt"]) * discounted
                        rec["return"] = float(discounted)
                    buffer.extend(decisions)
                    if archive_dir is not None:
                        nonce = f"plan-{mode}-w{width}"
                        path = win_archive_path(archive_dir, transition.level,
                                                transition.difficulty, transition.seed,
                                                options, nonce=nonce)
                        atomic_json(path, {
                            "level": int(transition.level),
                            "difficulty": int(transition.difficulty),
                            "seed": int(transition.seed),
                            "completion_ticks": int(transition.end_observation.ticks),
                            "primitives": primitives, "win_schema": 2, "decisions": [],
                            "source": f"planmode_grail mode={mode} width={width}"})
                results.append({"seed": int(game_seed), "level": int(level), "victory": bool(won),
                                "progress": float(state.progress()), "options": options})
                if verbose and episode % 8 == 0:
                    print(f"[planmode_grail] {episode} episodes, "
                          f"{totals['wins']} wins, {totals['searched']} searched", flush=True)
            if limit is not None and episode >= limit:
                break

    if buffer_path is not None and buffer:
        torch.save(buffer, buffer_path)
    aggregate = {
        "episodes": len(results), "wins": totals["wins"],
        "progress": sum(r["progress"] for r in results) / max(1, len(results)),
        "mode": mode, "width": width, "levels": list(levels),
        "seed_start": int(seed_start), "seed_end": int(seed_end),
        "buffer_decisions": len(buffer), "buffer_path": str(buffer_path) if buffer_path else None,
        **{k: totals[k] for k in ("decisions", "searched", "search_seconds")},
        "results": results,
    }
    return aggregate


def main():
    parser = argparse.ArgumentParser(description="GRAIL afterstate-pruned search / teacher harvest")
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--data", default="../../original_files")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--levels", default="104")
    parser.add_argument("--seed-start", type=int, default=4000000100)
    parser.add_argument("--seed-end", type=int, default=4000000147)
    parser.add_argument("--mode", choices=("analytical", "sim_beam", "off"), default="sim_beam")
    parser.add_argument("--width", type=int, default=4)
    parser.add_argument("--min-p-accept", type=float, default=0.5)
    parser.add_argument("--beta-after", type=float, default=0.25)
    parser.add_argument("--every", type=int, default=1)
    parser.add_argument("--min-progress", type=float, default=0.0)
    parser.add_argument("--max-options", type=int, default=600)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--archive-dir", default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    levels = [int(x) for x in args.levels.split(",") if x.strip()]
    report = run_search(args.model_dir, args.data, levels, args.seed_start, args.seed_end,
                        mode=args.mode, width=args.width, min_p_accept=args.min_p_accept,
                        every=args.every, min_progress=args.min_progress,
                        max_options=args.max_options, threads=args.threads, device=args.device,
                        checkpoint=args.checkpoint, archive_dir=args.archive_dir,
                        buffer_path=args.out, limit=args.limit, beta_after=args.beta_after)
    rendered = json.dumps(report, indent=2, default=float)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2,
                     default=float))


if __name__ == "__main__":
    main()
