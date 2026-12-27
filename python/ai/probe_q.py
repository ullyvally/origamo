"""Does Q discriminate between candidate actions, or is it effectively V(s)?

Cheap closed-loop probe (reuses trained checkpoints; no training).  For each
decision point it measures:

  within_state_std  - spread of Q across the available candidates in one state
  span              - max-min Q within one state
  state_mean_std    - spread of the *mean* Q across states
  q_vs_acceptance   - correlation between Q and the acceptance logit within a
                      state (do the two learned heads agree?)
  argmax_family     - which family the greedy choice lands on

If within_state_std << state_mean_std the network is essentially predicting
V(s); its greedy argmax over candidates is then arbitrary, which explains why
the greedy policy underperforms a family-uniform random policy.
"""
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from origamo_ai.ai007_diagnostics import _load_policy
from origamo_ai.candidate_options import CandidateOptionEnvironment, visible_state


def probe(root, data, device, fresh, episodes):
    config, learner = _load_policy(root, device, fresh)
    within, span, state_means, corr, n_cands = [], [], [], [], []
    argmax_kind = Counter()
    learner.online.eval()
    with torch.no_grad(), CandidateOptionEnvironment(1, 0, data_dir=data, gamma_per_tick=config.gamma_per_tick,
                                                     history_length=config.history_length) as env:
        for episode in range(episodes):
            seed = config.evaluation_seed_start + episode
            env.reset(seed, config.evaluation_levels[0], config.evaluation_difficulty, config.max_episode_ticks)
            while True:
                state = visible_state(env.observation, 0)
                if state.status != 0:
                    break
                candidates = env.candidates()[0]
                if not candidates:
                    break
                q, logits, _ = learner.online([state], [env.history(0)], [candidates])
                q = q.cpu().numpy()
                logits = logits.cpu().numpy()
                within.append(float(q.std()))
                span.append(float(q.max() - q.min()))
                state_means.append(float(q.mean()))
                n_cands.append(len(q))
                if len(q) > 1 and q.std() > 0 and logits.std() > 0:
                    corr.append(float(np.corrcoef(q, logits)[0, 1]))
                argmax_kind[candidates[int(q.argmax())].kind.name] += 1
                env.execute([candidates[int(q.argmax())]])
    return {
        "decisions": len(within),
        "candidates_per_decision": float(np.mean(n_cands)) if n_cands else 0.0,
        "within_state_std": float(np.mean(within)) if within else 0.0,
        "span": float(np.mean(span)) if span else 0.0,
        "state_mean_std": float(np.std(state_means)) if state_means else 0.0,
        "q_vs_acceptance": float(np.mean(corr)) if corr else None,
        "argmax_family": dict(argmax_kind.most_common()),
    }


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "models/model_v3c"
    data = sys.argv[2] if len(sys.argv) > 2 else "../../original_files"
    device = "cuda" if torch.cuda.is_available() else "cpu"
    episodes = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    for label, fresh in (("trained", False), ("fresh", True)):
        report = probe(root, data, device, fresh, episodes)
        print(f"{label:>8}: decisions={report['decisions']:>5} cands/decision={report['candidates_per_decision']:.1f} "
              f"within_std={report['within_state_std']:.4f} span={report['span']:.4f} "
              f"state_mean_std={report['state_mean_std']:.4f} "
              f"corr(Q,accept)={report['q_vs_acceptance'] if report['q_vs_acceptance'] is None else round(report['q_vs_acceptance'], 3)}")
        print(f"           greedy argmax families: {report['argmax_family']}")


if __name__ == "__main__":
    main()
