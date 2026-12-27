"""DAgger-style supervised placement policy (no TD, no Q) - triage variant.

Diagnosis this targets: the executed-outcome acceptance head scores AUC ~0.98
*offline* yet its greedy policy is worse than random *closed loop* (covariate
shift), and it loops on an already-rejected candidate.  Here the acceptance head
IS the policy:

  * collect attempts by acting on the current head (epsilon-random early,
    epsilon-greedy later) with an already-rejected-key mask to break the loop
  * add the new on-policy (state, history, candidate, label) tuples to a growing
    dataset and refit the head by BCE
  * evaluate the greedy head on held-out seeds after every iteration

If completion climbs above the family-random reference the formulation is
viable; if it stays near zero, supervised placement learning is the wrong
instrument here.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from origamo_ai.ai007 import AI007Config, CandidateQNetwork
from origamo_ai.candidate_options import CandidateKind, CandidateOptionEnvironment, visible_state


def build_config(overrides):
    cfg = AI007Config(reward_mode="terminal_potential")
    for key, value in overrides.items():
        setattr(cfg, key, value)
    return cfg.validate()


def running(env):
    return int(env.observation.global_state[0, 4]) == 0


def decide(model, env, rng, epsilon, rejection_mask, collect, rejected):
    """One step. Returns (sample, transition) where sample carries the observed label."""
    state = visible_state(env.observation, 0)
    candidates = env.candidates()[0]
    if not candidates:
        return None, None
    history = env.history(0)
    with torch.no_grad():
        _, logits, _ = model([state], [history], [candidates])
    logits = logits.cpu().numpy()
    placements = [i for i, c in enumerate(candidates)
                  if c.kind in (CandidateKind.TRY, CandidateKind.TRY_SELECTED)
                  and (not rejection_mask or c.key() not in rejected)]
    if placements and rng.random() >= epsilon:
        index = max(placements, key=lambda i: logits[i])
    else:
        allowed = [i for i, c in enumerate(candidates) if not rejection_mask or c.key() not in rejected]
        index = rng.choice(allowed or list(range(len(candidates))))
    choice = candidates[index]
    transition = env.execute([choice])[0]
    if transition.placement_rejected:
        rejected.add(choice.key())
    sample = None
    if collect and choice.kind in (CandidateKind.TRY, CandidateKind.TRY_SELECTED):
        label = 1 if transition.placement_accepted else 0
        sample = (state, history, choice, label)
    return sample, transition


def rollout(model, config, env, episodes, rng, epsilon, rejection_mask, collect, data):
    progress = []
    for episode in range(episodes):
        seed = config.evaluation_seed_start + episode % (config.evaluation_seed_end - config.evaluation_seed_start + 1)
        env.reset(seed, config.evaluation_levels[0], config.evaluation_difficulty, config.max_episode_ticks)
        rejected = set()
        while running(env):
            sample, transition = decide(model, env, rng, epsilon, rejection_mask, collect, rejected)
            if transition is None:
                break
            if sample is not None:
                data.append(sample)
        progress.append(float(env.env.progress(env.observation)[0]))
    return float(np.mean(progress)), len(data)


def fit(model, data, device, steps, batch, seed, lr=1e-3):
    if not data:
        return None
    labels = np.asarray([d[3] for d in data], np.float32)
    positives = float(labels.sum())
    pos_weight = torch.tensor(max((len(labels) - positives) / max(positives, 1.0), 1.0), device=device)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    lossf = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    rng = np.random.default_rng(seed)
    model.train()
    losses = []
    for _ in range(steps):
        index = rng.integers(0, len(data), size=min(batch, len(data)))
        chosen = [data[i] for i in index]
        states = [c[0] for c in chosen]
        histories = [c[1] for c in chosen]
        candidates = [c[2] for c in chosen]
        target = torch.tensor([c[3] for c in chosen], dtype=torch.float32, device=device)
        encoded = model.encode_states(states, histories)
        joined, _, _ = model.candidate_features(encoded, states, [[c] for c in candidates])
        logits = model.acceptance_head(joined).squeeze(1)
        loss = lossf(logits, target)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.detach()))
    model.eval()
    return float(np.mean(losses))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--iterations", type=int, default=6)
    ap.add_argument("--collect-episodes", type=int, default=4)
    ap.add_argument("--eval-episodes", type=int, default=10)
    ap.add_argument("--steps", type=int, default=300)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--config", default=None, help="JSON config overrides")
    args = ap.parse_args()

    overrides = json.loads(args.config) if args.config else {}
    config = build_config(overrides)
    torch.manual_seed(0)
    model = CandidateQNetwork(config).to(args.device)
    model.eval()
    rng = __import__("random").Random(0)

    with CandidateOptionEnvironment(1, 0, data_dir=args.data, gamma_per_tick=config.gamma_per_tick,
                                    history_length=config.history_length) as env:
        data = []
        print(f"{'iter':>4} {'eps':>5} {'loss':>9} {'samples':>8} {'pos':>5} {'progress':>9} {'seconds':>8}", flush=True)
        for iteration in range(args.iterations):
            started = time.time()
            epsilon = 1.0 if iteration == 0 else 0.5
            _, _ = rollout(model, config, env, args.collect_episodes, rng, epsilon, True, True, data)
            loss = fit(model, data, args.device, args.steps, args.batch, seed=iteration)
            progress, _ = rollout(model, config, env, args.eval_episodes, rng, 0.0, True, False, data)
            positives = sum(d[3] for d in data)
            print(f"{iteration:>4} {epsilon:>5.2f} {loss if loss is None else round(loss, 5):>9} "
                  f"{len(data):>8} {positives:>5} {progress:>9.3f} {time.time() - started:>8.0f}", flush=True)


if __name__ == "__main__":
    main()
