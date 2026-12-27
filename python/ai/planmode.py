"""Decision-time planning around a trained AI007 checkpoint.

Legal under the mission (5b ruling, agent-as-user 2026-11-01): the search only
executes ordinary candidate options in the authentic simulator.  It never reads
hidden state, validity, or future spawns; a branch is reconstructed by resetting
from the episode seed and replaying the already-executed option prefix, because
the native simulator exposes no snapshot API.

The learned network supplies the candidate prior and the leaf value.  The
simulator supplies the real outcomes.  This module is a *screen*: small budgets,
paired against the same policy without search.

Usage
-----
  python planmode.py models/_stage2/A4-v4-rejh-fix --episodes 8 \
      --levels 104 --depth 1 --width 4 --every 4 --archive
  python planmode.py models/_stage2/A4-v4-rejh-fix --episodes 8 --depth 0
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from origamo_ai.ai007 import AI007Config, propose_indices, transition_entry
from origamo_ai.ai007_train import (DoubleDQN, atomic_json, instance_max_ticks,
                                    rec_event_for, select, win_archive_path)
from origamo_ai.candidate_options import (CandidateOptionEnvironment, option_reward,
                                          visible_state)
from origamo_ai.expert_iteration import decision_record


def load_snapshot(root, device, manifest_name):
    manifest = json.loads((Path(root) / "checkpoints" / manifest_name).read_text())
    payload = torch.load(Path(root) / "checkpoints" / "snapshots" / manifest["checkpoint"],
                         map_location="cpu", weights_only=False)
    config = AI007Config(**payload["config"]).validate()
    learner = DoubleDQN(config, device)
    learner.online.load_state_dict(payload["online"])
    learner.target.load_state_dict(payload["target"])
    learner.online.eval()
    learner.target.eval()
    return manifest["checkpoint"], config, learner


def reward(config, transition):
    return option_reward(
        transition, config.reward_mode, config.gamma_per_tick, config.victory_bonus,
        config.potential_coefficient, config.truncate_as_terminal,
        config.time_cost_per_tick if config.architecture in (
            "candidate_double_dqn_v2", "candidate_double_dqn_v3",
            "candidate_double_dqn_v4", "expert_iteration_v5",
            "candidate_recurrent_v6") else 0.,
        config.wait_penalty)


def rank(learner, states, histories, candidate_sets, rec=None, width=None):
    """Top candidates by the trained prior, with the same proposal mask as select()."""
    config = learner.config
    results = []
    if not states:
        return results
    was_training = learner.online.training
    learner.online.eval()
    try:
        with torch.no_grad():
            encoded = learner.online.encode_states(states, histories, rec=rec)
            for i, candidates in enumerate(candidate_sets):
                if not candidates:
                    results.append([])
                    continue
                scored, acceptances = [], []
                for start in range(0, len(candidates), config.candidate_chunk_size):
                    chunk = candidates[start:start + config.candidate_chunk_size]
                    sliced = learner.online.slice_encoded(encoded, i)
                    q, acceptance, _ = learner.online.score_encoded(sliced, [states[i]], [chunk])
                    scored.append(q)
                    acceptances.append(acceptance)
                q = torch.cat(scored)
                acceptance = torch.cat(acceptances)
                if learner.online.proposal and config.acceptance_proposal > 0:
                    keep = propose_indices(acceptance, candidates, config.acceptance_proposal)
                    masked = torch.full_like(q, float("-inf"))
                    masked[keep] = q[keep]
                    q = masked
                if config.acceptance_blend:
                    q = q + config.acceptance_blend * torch.sigmoid(acceptance)
                finite = torch.isfinite(q)
                count = min(int(width or len(candidates)), int(finite.sum()))
                if count <= 0:
                    results.append([])
                    continue
                values, indexes = torch.topk(q, count)
                results.append([(candidates[int(index)], float(value))
                                for value, index in zip(values, indexes)])
    finally:
        learner.online.train(was_training)
    return results


class _LaneContext:
    """Temporarily point the learner at a search-local lane-memory tensor."""
    def __init__(self, learner, rec):
        self.learner, self.rec, self.saved = learner, rec, None

    def __enter__(self):
        if self.rec is not None:
            self.saved = self.learner.lane_h
            self.learner.lane_h = self.rec
        return self

    def __exit__(self, *_):
        if self.rec is not None:
            self.learner.lane_h = self.saved


def _advance(learner, ids, transitions, rec):
    if rec is None:
        return
    with _LaneContext(learner, rec):
        learner.advance_lanes(ids, [rec_event_for(t) for t in transitions])


def _replay_prefix(env, prefix, count, learner, rec):
    ids = np.arange(count, dtype=np.uint32)
    for option in prefix:
        transitions = env.execute([option] * count, ids)
        _advance(learner, ids.tolist(), transitions, rec)
    if prefix:
        # The prefix is deterministic: a fresh replay must reproduce the visible state.
        expected = visible_state(env.observation, 0)
        for index in range(1, count):
            if visible_state(env.observation, index) != expected:
                raise RuntimeError("prefix replay diverged across instances")
    return expected if prefix else None


def _leaf_values(learner, env, indexes, rec, terminal):
    """Learned max-Q for non-terminal leaves; terminal leaves are worth zero extra."""
    states, histories, candidate_sets, recs, slots = [], [], [], [], []
    candidates = env.candidates()
    for index in indexes:
        if terminal[index]:
            continue
        states.append(visible_state(env.observation, index))
        histories.append(env.history(index))
        candidate_sets.append(candidates[index])
        recs.append(None if rec is None else rec[index:index + 1])
        slots.append(index)
    values = {index: 0.0 for index in indexes if terminal[index]}
    if states:
        ranked = rank(learner, states, histories, candidate_sets,
                      rec=torch.cat(recs) if rec is not None else None, width=1)
        for slot, rows in zip(slots, ranked):
            values[slot] = rows[0][1] if rows else 0.0
    return values


def _rollout_values(learner, env, indexes, rec, terminal, config, rng, options):
    """Outcome estimate by continuing the learned policy in the simulator."""
    values = {index: 0.0 for index in indexes if terminal[index]}
    active = [index for index in indexes if not terminal[index]]
    for _ in range(max(0, int(options))):
        if not active:
            break
        candidate_sets = env.candidates()
        states, histories, choices_sets, recs = [], [], [], []
        for index in active:
            states.append(visible_state(env.observation, index))
            histories.append(env.history(index))
            choices_sets.append(candidate_sets[index])
            recs.append(None if rec is None else rec[index:index + 1])
        choices = select(learner, states, histories, choices_sets, [0.] * len(active), rng,
                         True, rec=torch.cat(recs) if rec is not None else None)
        ids, options_list = [], []
        for index, choice in zip(active, choices):
            if choice is not None:
                ids.append(index)
                options_list.append(choice)
        if not ids:
            break
        transitions = env.execute(options_list, np.asarray(ids, np.uint32))
        _advance(learner, ids, transitions, rec)
        still = []
        for index, transition in zip(ids, transitions):
            values[index] = float(transition.progress_after) + (
                5.0 if int(transition.native_terminal_reason) == 1 else 0.0)
            if not (transition.terminated or transition.truncated):
                still.append(index)
        active = still
    for index in active:
        values[index] = float(visible_state(env.observation, index).progress())
    return values


def search_choice(learner, real_env, prefix, root_candidates, config, seed, level,
                  difficulty, max_ticks, search_env, depth, width, device,
                  leaf_mode="q", rollout_options=0, rng=None, families=None):
    """Return (candidate, stats) for one real decision, or (None, stats)."""
    started = time.perf_counter()
    if families:
        allowed = {name.strip().upper() for name in families}
        root_candidates = [c for c in root_candidates if c.kind.name in allowed]
        if not root_candidates:
            return None, None
    root_state = visible_state(real_env.observation, 0)
    root_history = real_env.history(0)
    root_rec = learner.lane_rows()
    ranked = rank(learner, [root_state], [root_history], [root_candidates],
                  rec=root_rec, width=width)[0]
    if not ranked:
        return None, {"decisions": 0, "nodes": 0, "prefix_steps": 0,
                      "prefix_options": 0, "seconds": 0.0}
    root_rank = ranked[:max(1, width)]
    count = len(root_rank) * (width if depth >= 2 else 1)
    count = min(count, search_env.instance_count)
    ids = np.arange(count, dtype=np.uint32)
    search_env.reset(seed, level, difficulty, int(max_ticks))
    # The search branch inherits the real episode's lane memory at this decision.
    # Replaying the prefix is still required to rebuild visible state/history, but
    # re-running the GRU over the prefix would be redundant and is the v6 cost sink.
    rec = (None if not learner.online.v6 or root_rec is None else
           root_rec.repeat(count, 1).clone())
    expected = _replay_prefix(search_env, prefix, count, learner, None)
    if expected is not None and expected != root_state:
        raise RuntimeError("prefix replay did not reproduce the real state")
    prefix_steps, prefix_options = len(prefix), len(prefix) * count

    if depth <= 1:
        root_options = [root_rank[i][0] for i in range(len(root_rank))]
        transitions = search_env.execute(root_options, ids)
        terminal = [bool(t.terminated or t.truncated) for t in transitions]
        _advance(learner, ids.tolist(), transitions, rec)
        leaves = (_rollout_values(learner, search_env, list(range(count)), rec, terminal,
                                  config, rng or random.Random(seed), rollout_options)
                  if leaf_mode == "rollout" else
                  _leaf_values(learner, search_env, list(range(count)), rec, terminal))
        scores = []
        for i, transition in enumerate(transitions):
            score = reward(config, transition)
            if not terminal[i]:
                score += (config.gamma_per_tick ** transition.elapsed_ticks_total) * leaves[i]
            else:
                score += (config.gamma_per_tick ** transition.elapsed_ticks_total) * 0.0
            scores.append(score)
        best = int(np.argmax(scores))
        stats = {"decisions": 1, "nodes": count, "prefix_steps": prefix_steps,
                 "prefix_options": prefix_options,
                 "seconds": time.perf_counter() - started,
                 "root_width": len(root_rank), "leaf_width": 0,
                 "best_score": float(scores[best])}
        return root_rank[best][0], stats

    # Depth 2: each root candidate gets `width` child slots in one batched replay.
    children_per_root = width
    root_options = []
    for candidate, _ in root_rank:
        root_options.extend([candidate] * children_per_root)
    root_options = root_options[:count]
    transitions1 = search_env.execute(root_options, ids)
    _advance(learner, ids.tolist(), transitions1, rec)
    candidate_sets = search_env.candidates()
    child_options, child_slots = [], []
    terminal1 = [bool(t.terminated or t.truncated) for t in transitions1]
    for group in range(len(root_rank)):
        base = group * children_per_root
        if terminal1[base]:
            continue
        state = visible_state(search_env.observation, base)
        history = search_env.history(base)
        child_rank = rank(learner, [state], [history], [candidate_sets[base]],
                          rec=None if rec is None else rec[base:base + 1],
                          width=children_per_root)[0]
        if not child_rank:
            continue
        for slot in range(children_per_root):
            index = base + slot
            if index >= count or terminal1[index]:
                continue
            child_options.append(child_rank[slot % len(child_rank)][0])
            child_slots.append(index)
    transitions2 = search_env.execute(child_options, np.asarray(child_slots, np.uint32)) if child_options else ()
    if child_slots:
        _advance(learner, child_slots, transitions2, rec)
    terminal2 = {slot: bool(t.terminated or t.truncated) for slot, t in zip(child_slots, transitions2)}
    leaves = (_rollout_values(learner, search_env, child_slots, rec, terminal2, config,
                              rng or random.Random(seed), rollout_options)
              if leaf_mode == "rollout" else
              _leaf_values(learner, search_env, child_slots, rec, terminal2))
    child_score = {}
    for slot, transition in zip(child_slots, transitions2):
        score = reward(config, transition)
        if not terminal2[slot]:
            score += (config.gamma_per_tick ** transition.elapsed_ticks_total) * leaves[slot]
        child_score[slot] = score
    group_scores = []
    for group in range(len(root_rank)):
        base = group * children_per_root
        best = None
        for slot in range(base, min(base + children_per_root, count)):
            root_transition = transitions1[slot]
            score = reward(config, root_transition)
            if not terminal1[slot]:
                if slot not in child_score:
                    score += (config.gamma_per_tick ** root_transition.elapsed_ticks_total) * 0.0
                else:
                    score += (config.gamma_per_tick ** root_transition.elapsed_ticks_total) * child_score[slot]
            best = score if best is None else max(best, score)
        group_scores.append(best if best is not None else float("-inf"))
    best_group = int(np.argmax(group_scores))
    stats = {"decisions": 1, "nodes": count + len(child_slots),
             "prefix_steps": prefix_steps, "prefix_options": prefix_options,
             "seconds": time.perf_counter() - started,
             "root_width": len(root_rank), "leaf_width": children_per_root,
             "best_score": float(group_scores[best_group])}
    return root_rank[best_group][0], stats


def run(root, data, episodes, levels, difficulty, depth, width, every, min_progress,
        min_candidates, decision_budget, max_options, threads, device, seed,
        archive_root, manifest_name, leaf_mode="q", rollout_options=0,
        seed_start=None, seed_end=None, families=None):
    checkpoint, config, learner = load_snapshot(root, device, manifest_name)
    search_instances = max(1, width ** max(1, depth))
    torch.manual_seed(seed)
    rng = random.Random(seed)
    results = []
    totals = {"search_decisions": 0, "search_nodes": 0, "prefix_options": 0,
              "search_seconds": 0.0, "fallbacks": 0, "mismatches": 0}
    with CandidateOptionEnvironment(1, threads, data_dir=data,
                                    gamma_per_tick=config.gamma_per_tick,
                                    history_length=config.history_length) as real_env, \
         CandidateOptionEnvironment(search_instances, threads, data_dir=data,
                                    gamma_per_tick=config.gamma_per_tick,
                                    history_length=config.history_length) as search_env:
        for episode in range(episodes):
            level = int(levels[episode % len(levels)])
            first_seed = config.evaluation_seed_start if seed_start is None else int(seed_start)
            last_seed = config.evaluation_seed_end if seed_end is None else int(seed_end)
            game_seed = first_seed + episode % (last_seed - first_seed + 1)
            max_ticks = int(instance_max_ticks(config, [level])[0])
            real_env.reset(game_seed, level, difficulty, max_ticks)
            learner.ensure_lanes(1)
            learner.reset_lane(0)
            prefix, primitives, decisions = [], [], []
            rejected = set()
            options = 0
            search_due = 0
            episode_searches = 0
            transition = None
            state = visible_state(real_env.observation, 0)
            while int(real_env.observation.global_state[0, 4]) == 0 and options < max_options:
                state = visible_state(real_env.observation, 0)
                history = real_env.history(0)
                candidate_sets = real_env.candidates()
                candidates = candidate_sets[0]
                use_search = (depth > 0 and search_due >= every
                              and state.progress() >= min_progress
                              and len(candidates) >= min_candidates
                              and episode_searches < decision_budget)
                stats = None
                if use_search:
                    choice, stats = search_choice(
                        learner, real_env, prefix, candidates, config, game_seed, level,
                        difficulty, max_ticks, search_env, depth, width, device,
                        leaf_mode, rollout_options, rng, families)
                    if choice is not None:
                        episode_searches += 1
                        totals["search_decisions"] += 1
                        search_due = 0
                if stats is None:
                    if use_search:
                        totals["fallbacks"] += 1
                    choice = select(learner, [state], [history], [candidates], [0.], rng,
                                    True, rec=learner.lane_rows())[0]
                else:
                    totals["search_nodes"] += int(stats.get("nodes", 0))
                    totals["prefix_options"] += int(stats.get("prefix_options", 0))
                    totals["search_seconds"] += float(stats.get("seconds", 0.0))
                if choice is None:
                    break
                transition = real_env.execute([choice])[0]
                prefix.append(choice)
                options += 1
                search_due += 1
                primitives.extend(record.to_dict() for record in transition.primitive_actions)
                decisions.append(decision_record(
                    transition, history, transition_entry(
                        transition, history, real_env.history(0), 0, config).reward))
                if not (transition.terminated or transition.truncated):
                    learner.advance_lanes([0], [rec_event_for(transition)])
                if config.rejection_mask and transition.placement_rejected:
                    rejected.add(choice.key())
            state = visible_state(real_env.observation, 0)
            result = real_env.env.sim.results()[0]
            success = bool(result["success"])
            if success and transition is not None and archive_root is not None:
                nonce = f"plan-d{depth}-w{width}-e{every}"
                path = win_archive_path(archive_root, transition, options, nonce=nonce)
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                atomic_json(path, {
                    "level": transition.level, "difficulty": transition.difficulty,
                    "seed": transition.seed,
                    "completion_ticks": transition.end_observation.ticks,
                    "primitives": primitives, "win_schema": 2, "decisions": decisions,
                    "source": f"planmode depth={depth} width={width} every={every}"})
            results.append({"seed": int(result["seed"]), "level": level,
                            "victory": success, "progress": float(state.progress()),
                            "options": options, "ticks": int(result["ticks_executed"])})
    aggregate = {
        "episodes": episodes, "wins": sum(x["victory"] for x in results),
        "progress": sum(x["progress"] for x in results) / max(1, episodes),
        "mean_options": sum(x["options"] for x in results) / max(1, episodes),
        "mean_ticks": sum(x["ticks"] for x in results) / max(1, episodes),
        "checkpoint": checkpoint, "depth": depth, "width": width, "every": every,
        "levels": levels, "difficulty": difficulty, **totals, "results": results,
    }
    return aggregate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root")
    parser.add_argument("--data", default="../../original_files")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--manifest", default="latest.json")
    parser.add_argument("--episodes", type=int, default=8)
    parser.add_argument("--levels", default=None)
    parser.add_argument("--seed-start", type=int, default=None)
    parser.add_argument("--seed-end", type=int, default=None)
    parser.add_argument("--families", default=None,
                        help="comma-separated candidate families the search may choose")
    parser.add_argument("--difficulty", type=int, default=None, choices=(0, 1, 2))
    parser.add_argument("--depth", type=int, default=1)
    parser.add_argument("--width", type=int, default=4)
    parser.add_argument("--leaf", choices=("q", "rollout"), default="q")
    parser.add_argument("--rollout-options", type=int, default=64)
    parser.add_argument("--every", type=int, default=4)
    parser.add_argument("--min-progress", type=float, default=0.0)
    parser.add_argument("--min-candidates", type=int, default=8)
    parser.add_argument("--decision-budget", type=int, default=10000)
    parser.add_argument("--max-options", type=int, default=2000)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--archive", action="store_true")
    parser.add_argument("--archive-dir", default=None)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    checkpoint, config, _ = load_snapshot(args.root, args.device, args.manifest)
    levels = [int(x) for x in args.levels.split(",")] if args.levels else \
        [int(config.evaluation_levels[0])]
    difficulty = config.evaluation_difficulty if args.difficulty is None else args.difficulty
    archive_root = args.archive_dir if args.archive_dir else args.root
    if args.archive:
        Path(archive_root, "wins").mkdir(parents=True, exist_ok=True)
    report = run(args.root, args.data, args.episodes, levels, difficulty, args.depth,
                 args.width, args.every, args.min_progress, args.min_candidates,
                 args.decision_budget, args.max_options, args.threads, args.device,
                 args.seed, archive_root if args.archive else None, args.manifest,
                 args.leaf, args.rollout_options, args.seed_start, args.seed_end,
                 args.families.split(",") if args.families else None)
    report["snapshot"] = checkpoint
    rendered = json.dumps(report, indent=2, default=dict)
    if args.output:
        Path(args.output).write_text(rendered + "\n")
    print(rendered)


if __name__ == "__main__":
    main()
