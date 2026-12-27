"""Level characterization probe: static geometry + reference-episode statistics.

Engineering measurement for experiment design (README-DETAILED-AI.md §5 Stage 1 method, and
any future level
onboarding) — **not** a learning result. It answers, for one level and difficulty:

* how many targets does the board have, and how many placements does each need
  (`state == kind + 1` marks a completed target, so `kind + 1` is the tile requirement);
* how large are conveyor/dump areas and how big the enumerated candidate sets get;
* what a family-balanced random policy achieves: natural accepted-placement rate,
  options per episode, ticks per option, progress, and terminal reasons under a tick cap;
* whether the configured episode horizon can physically contain a full solve.

Only visible observations and the authentic semantic environment are used; no validity
queries, no model, no training.

Usage (from ``python/ai``)::

    python probe_level.py --data ..\\..\\original_files --level 104 --difficulty 0 \
        --geometry-seeds 8 --episodes 16 --max-ticks 40000 --json info\\stage1_probe_104.json
"""
from __future__ import annotations
import argparse, json, random, statistics
from collections import Counter
from pathlib import Path

import numpy as np

from origamo_ai.candidate_options import (CandidateOptionEnvironment, enumerate_candidates,
                                          visible_state)
from origamo_ai.simulator import EpisodeStatus, TerminalReason


def pick_family_random(candidates, rng):
    """Uniform family, then uniform candidate inside it (the reference exploration rule)."""
    if not candidates:
        return None
    families = {}
    for candidate in candidates:
        families.setdefault(candidate.kind, []).append(candidate)
    kind = rng.choice(list(families))
    return rng.choice(families[kind])


def probe_geometry(data, level, difficulty, seeds, max_ticks):
    with CandidateOptionEnvironment(len(seeds), 0, data_dir=data) as env:
        env.reset(np.asarray(seeds, np.uint32), np.full(len(seeds), level, np.uint32),
                  difficulty, max_ticks)
        progress = env.env.progress(env.observation)
        rows = []
        for index in range(len(seeds)):
            state = visible_state(env.observation, index)
            kinds = Counter(int(row[3]) for row in state.targets)
            candidates = enumerate_candidates(state)
            families = Counter(candidate.kind.name for candidate in candidates)
            rows.append({
                "seed": int(seeds[index]),
                "targets": len(state.targets),
                "target_kinds": {str(kind): count for kind, count in sorted(kinds.items())},
                "placements_needed_for_solve": sum((kind + 1) * count for kind, count in kinds.items()),
                "belt_pieces": len(state.conveyor),
                "dump_pieces": len(state.dump),
                "candidates_initial": len(candidates),
                "candidate_families": dict(families),
                "progress_initial": float(progress[index]),
            })
        return rows


def probe_episodes(data, level, difficulty, first_seed, episodes, max_ticks, rng_seed=1):
    rng = random.Random(rng_seed)
    rows = []
    with CandidateOptionEnvironment(1, 0, data_dir=data) as env:
        for episode in range(episodes):
            seed = first_seed + episode
            env.reset(np.asarray([seed], np.uint32), np.asarray([level], np.uint32),
                      difficulty, max_ticks)
            options = accepted = rejected = 0
            progress_max = 0.0
            families = Counter()
            state = visible_state(env.observation, 0)
            while int(env.observation.global_state[0, 4]) == int(EpisodeStatus.IN_PROGRESS):
                candidates = env.candidates()[0]
                choice = pick_family_random(candidates, rng)
                if choice is None:
                    break
                families[choice.kind.name] += 1
                transition = env.execute([choice])[0]
                options += 1
                accepted += int(transition.placement_accepted)
                rejected += int(transition.placement_rejected)
                state = transition.end_observation
                progress = state.progress()
                progress_max = max(progress_max, progress)
            result = env.env.sim.results()[0]
            status = int(result["status"])
            reason = int(result["terminal_reason"])
            ticks = int(result["ticks_executed"])
            rows.append({
                "seed": int(result["seed"]),
                "status": EpisodeStatus(status).name,
                "terminal_reason": TerminalReason(reason).name if reason in tuple(int(x) for x in TerminalReason) else reason,
                "options": options,
                "ticks": ticks,
                "ticks_per_option": ticks / max(1, options),
                "accepted": accepted,
                "rejected": rejected,
                "acceptance_rate": accepted / max(1, accepted + rejected),
                "dumps_used": int(state.dump_count),
                "progress_final": float(state.progress()),
                "progress_max": float(progress_max),
                "families": dict(families),
            })
        return rows


def summarize(rows, key):
    values = [row[key] for row in rows if isinstance(row.get(key), (int, float))]
    if not values:
        return None
    return {"mean": statistics.fmean(values), "min": min(values), "max": max(values)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--level", type=int, required=True)
    parser.add_argument("--difficulty", type=int, default=0)
    parser.add_argument("--geometry-seeds", type=int, default=8)
    parser.add_argument("--episodes", type=int, default=16)
    parser.add_argument("--first-seed", type=int, default=1)
    parser.add_argument("--max-ticks", type=int, default=40000)
    parser.add_argument("--json", default=None, help="write full report to this path")
    args = parser.parse_args()

    geometry = probe_geometry(args.data, args.level, args.difficulty,
                              list(range(args.first_seed, args.first_seed + args.geometry_seeds)),
                              args.max_ticks)
    episodes = probe_episodes(args.data, args.level, args.difficulty, args.first_seed,
                              args.episodes, args.max_ticks)
    report = {
        "level": args.level,
        "difficulty": args.difficulty,
        "geometry_seeds": geometry,
        "episodes": episodes,
        "summary": {
            "targets": summarize(geometry, "targets"),
            "placements_needed_for_solve": summarize(geometry, "placements_needed_for_solve"),
            "candidates_initial": summarize(geometry, "candidates_initial"),
            "episode_options": summarize(episodes, "options"),
            "episode_ticks": summarize(episodes, "ticks"),
            "ticks_per_option": summarize(episodes, "ticks_per_option"),
            "acceptance_rate": summarize(episodes, "acceptance_rate"),
            "progress_max": summarize(episodes, "progress_max"),
        },
        "outcomes": dict(Counter(row["terminal_reason"] for row in episodes)),
    }
    rendered = json.dumps(report, indent=2, default=dict)
    if args.json:
        path = Path(args.json)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rendered + "\n")
        print(f"wrote {path}")
    print(rendered)


if __name__ == "__main__":
    main()
