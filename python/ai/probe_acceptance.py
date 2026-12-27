"""Cheap learnability probe for AI007 placement acceptance.

Question it answers: *can anything in this pipeline predict whether a placement
is accepted, better than chance?*  It reuses the labelled attempts already
logged in a run's replay journal (state, candidate, placement_label, seed), so
it needs no simulator rollouts and no RL.  Three feature sets are compared:

  raw      - interpretable geometry only (kind, rotation, anchor, piece/target
             attributes).  If this is learnable the *task* is learnable from the
             inputs the game exposes.
  joined   - the exact 4*hidden vector the acceptance head receives from the
             (trained) encoder.  If this is learnable but raw is not, the
             encoder is adding value; if raw is learnable and joined is not, the
             representation is destroying the signal.
  head     - the run's own acceptance head logits (what training produced).

The report separates seed-holdout generalisation, per-level behaviour,
train-level vs held-out-level behaviour, within-state pairs, and the rank of the
executed action among every enumerated candidate.  The last metric is the only
one that uses all candidates at a state; unexecuted candidates have no label,
so it is a recall/rank diagnostic rather than a true precision oracle.
"""
import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from origamo_ai.acceptance_metrics import (auc, first_attempt_mask, per_level_metrics,
                                           precision_at_k, rank_metrics, within_state_metrics)
from origamo_ai.ai007 import AI007Config, CandidateQNetwork, ReplayJournal
from origamo_ai.candidate_options import enumerate_candidates


def raw_features(state, c):
    pieces = {r[0]: r for r in state.conveyor}
    targets = {r[0]: r for r in state.targets}
    piece = pieces.get(c.piece_id)
    pt, po, px, py = state.selected_type, state.selected_orientation, -1.0, -1.0
    if piece is not None:
        pt, po, px, py = piece[1], piece[2], piece[3], piece[4]
    t = targets.get(c.target_id)
    if t is not None:
        tk, ts, tg, tv, tx, ty = t[3], t[4], t[5], t[6], t[1], t[2]
    else:
        tk, ts, tg, tv, tx, ty = -1, -1, -1, -1, -1.0, -1.0
    return [int(c.kind), c.rotation_delta, c.anchor, c.duration / 64.0,
            pt / 7.0, po / 3.0, px / 640.0, py / 400.0,
            tk / 28.0, ts / 16.0, tg / 64.0, tv / 65535.0, tx / 640.0, ty / 400.0,
            float(state.selected_active), state.selected_type / 7.0, state.selected_orientation / 3.0]


def fit_probe(X, y, train_mask, test_mask, device, hidden=0, epochs=400, lr=3e-2, seed=0):
    torch.manual_seed(seed)
    Xt = torch.tensor(np.asarray(X, np.float32), device=device)
    yt = torch.tensor(y, dtype=torch.float32, device=device)
    train_mask = torch.as_tensor(train_mask, dtype=torch.bool, device=device)
    test_mask = torch.as_tensor(test_mask, dtype=torch.bool, device=device)
    mu = Xt[train_mask].mean(0)
    sig = Xt[train_mask].std(0).clamp_min(1e-6)
    Xn = (Xt - mu) / sig
    d = Xn.shape[1]
    net = torch.nn.Sequential(torch.nn.Linear(d, hidden), torch.nn.ReLU(), torch.nn.Linear(hidden, 1)) if hidden else torch.nn.Linear(d, 1)
    net = net.to(device)
    pos = float(yt[train_mask].sum())
    neg = float(train_mask.sum()) - pos
    opt = torch.optim.Adam(net.parameters(), lr=lr, weight_decay=1e-4)
    lossf = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(max(neg / max(pos, 1.0), 1.0), device=device))
    for _ in range(epochs):
        opt.zero_grad()
        loss = lossf(net(Xn[train_mask]).squeeze(1), yt[train_mask])
        loss.backward()
        opt.step()
    with torch.no_grad():
        pred = net(Xn[test_mask]).squeeze(1).cpu().numpy()
    return pred


def sample_entries(entries, count, seed=0):
    if count <= 0:
        return []
    positives = [entry for entry in entries if entry.placement_label == 1]
    negatives = [entry for entry in entries if entry.placement_label == 0]
    pool = positives + negatives
    if len(pool) <= count:
        return list(pool)
    rng = random.Random(seed)
    positive_take = min(len(positives), max(1, count // 4)) if positives else 0
    selected = rng.sample(positives, positive_take) if positive_take else []
    remaining = count - len(selected)
    selected += rng.sample(negatives, min(len(negatives), remaining))
    if len(selected) < count:
        selected_ids = {id(entry) for entry in selected}
        rest = [entry for entry in pool if id(entry) not in selected_ids]
        selected += rng.sample(rest, min(len(rest), count - len(selected)))
    return selected


def _rank_record(values, executed, label):
    chosen = values[executed]
    rank = 1.0 + float(np.sum(values > chosen)) + 0.5 * float(np.sum(values == chosen) - 1)
    return {"rank": rank, "count": len(values), "label": label}


def executed_candidate_rank(model, entries, device, samples=256, batch_size=16, seed=0):
    """Rank the executed action among every enumerated candidate at its state.

    Returns separate ranks for the acceptance head and for Q.  The latter is the
    ranking the deployed v3/v4 proposal starts from; the former measures whether
    the acceptance signal itself puts the executed action near the top.
    """
    chosen_entries = sample_entries(entries, samples, seed)
    acceptance_records = []
    q_records = []
    model.eval()
    with torch.no_grad():
        for start in range(0, len(chosen_entries), batch_size):
            chunk = chosen_entries[start:start + batch_size]
            states, histories, candidate_sets, executed_keys, labels = [], [], [], [], []
            for entry in chunk:
                candidates = enumerate_candidates(entry.state)
                if not candidates:
                    continue
                keys = [candidate.key() for candidate in candidates]
                key = entry.candidate.key()
                if key not in keys:
                    continue
                states.append(entry.state)
                histories.append(entry.history)
                candidate_sets.append(candidates)
                executed_keys.append(key)
                labels.append(int(entry.placement_label))
            if not states:
                continue
            encoded = model.encode_states(states, histories)
            q, acceptance, env_index = model.score_encoded(encoded, states, candidate_sets)
            if not len(q):
                continue
            q = q.detach().cpu().numpy()
            acceptance = acceptance.detach().cpu().numpy()
            env_index = env_index.detach().cpu().numpy()
            for local, key, label in zip(range(len(states)), executed_keys, labels):
                mask = env_index == local
                executed = candidate_sets[local].index(next(c for c in candidate_sets[local] if c.key() == key))
                acceptance_records.append(_rank_record(acceptance[mask], executed, label))
                q_records.append(_rank_record(q[mask], executed, label))
    return {"acceptance": rank_metrics(acceptance_records), "q": rank_metrics(q_records)}


def report_scores(scores, labels, mask):
    scores = np.asarray(scores)[mask]
    labels = np.asarray(labels)[mask]
    k = int(labels.sum())
    return {"rows": int(mask.sum()), "positives": k, "auc": _none(auc(scores, labels)),
            "precision_at_positives": _none(precision_at_k(scores, labels, k))}


def probe_reports(pred, labels, first_mask):
    labels = np.asarray(labels)
    all_mask = np.ones(len(labels), bool)
    return report_scores(pred, labels, all_mask), report_scores(pred, labels, first_mask)


def _none(value):
    return None if value is None or not np.isfinite(value) else float(value)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default="models/model_v3c", help="checkpoint directory")
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--rank-states", type=int, default=256, help="states used for full-candidate rank diagnostics (0 disables)")
    parser.add_argument("--rank-batch", type=int, default=16)
    parser.add_argument("--rank-seed", type=int, default=0)
    parser.add_argument("--json", help="write the complete report to this path")
    args = parser.parse_args(argv)

    root = Path(args.root)
    device = args.device
    cfg = AI007Config(**json.loads((root / "config.json").read_text())).validate()
    model = CandidateQNetwork(cfg).to(device)
    manifest = json.loads((root / "checkpoints/latest.json").read_text())
    payload = torch.load(root / "checkpoints/snapshots" / manifest["checkpoint"], map_location="cpu", weights_only=False)
    model.load_state_dict(payload["online"])
    model.eval()
    print(f"model={root}  checkpoint={manifest['checkpoint']}  options={payload['counters']['options']}  updates={payload['updates']}")
    print(f"architecture={cfg.architecture}  training_levels={cfg.training_levels}  rejection_history_features={cfg.rejection_history_features}")

    journal = ReplayJournal(root / "replay/replay.log", 1, create=False)
    entries = [e for e in journal.iter_entries() if e.placement_label >= 0]
    print(f"labelled placement attempts in journal: {len(entries)}")
    if not entries:
        raise SystemExit("no labelled placement attempts")

    pair_keys = [(e.seed, e.level, e.state, e.candidate.key()) for e in entries]
    first = first_attempt_mask(pair_keys)
    state_keys = [(e.seed, e.level, e.state) for e in entries]

    joined_rows, raw_rows, labels, seeds, head_scores, kinds, levels = [], [], [], [], [], [], []
    with torch.no_grad():
        for i in range(0, len(entries), 256):
            ch = entries[i:i + 256]
            states = [e.state for e in ch]
            histories = [e.history for e in ch]
            encoded = model.encode_states(states, histories)
            joined, _, _ = model.candidate_features(encoded, states, [[e.candidate] for e in ch])
            logits = model.acceptance_head(joined).squeeze(1)
            joined_rows.append(joined.cpu().numpy())
            head_scores.append(logits.cpu().numpy())
            for e in ch:
                raw_rows.append(raw_features(e.state, e.candidate))
                labels.append(int(e.placement_label))
                seeds.append(int(e.seed))
                levels.append(int(e.level))
                kinds.append(e.candidate.kind.name)
    Xj = np.concatenate(joined_rows, 0)
    Xr = np.asarray(raw_rows, np.float32)
    y = np.asarray(labels)
    seeds = np.asarray(seeds)
    levels = np.asarray(levels)
    head = np.concatenate(head_scores)
    first = np.asarray(first, bool)
    rows = [{"level": int(levels[i]), "seed": int(seeds[i]), "state_key": state_keys[i],
             "candidate_key": pair_keys[i][-1], "score": float(head[i]), "label": int(y[i]),
             "first": bool(first[i])} for i in range(len(entries))]

    unique = np.unique(seeds)
    rng = np.random.default_rng(0)
    rng.shuffle(unique)
    cut = max(1, int(len(unique) * 0.8))
    train_seeds = set(unique[:cut].tolist())
    train_mask = np.asarray([s in train_seeds for s in seeds], bool)
    test_mask = ~train_mask
    first_mask = first
    test_first = test_mask & first_mask
    train_first = train_mask & first_mask
    k = int(y[test_mask].sum())
    k_first = int(y[test_first].sum())
    print(f"seeds={len(unique)} train_rows={int(train_mask.sum())} test_rows={int(test_mask.sum())} "
          f"test_positives={k} base_rate={y.mean():.5f} test_base={y[test_mask].mean():.5f}")
    print(f"first attempts: train={int(train_first.sum())} test={int(test_first.sum())} test_positives={k_first}")

    pos_by_kind = {}
    for kind, label in zip(kinds, labels):
        pos_by_kind.setdefault(kind, [0, 0])
        pos_by_kind[kind][1] += 1
        if label:
            pos_by_kind[kind][0] += 1
    print("positives by family:", {k2: f"{v[0]}/{v[1]}" for k2, v in sorted(pos_by_kind.items())})

    report = {"model": str(root), "checkpoint": manifest["checkpoint"],
              "options": int(payload["counters"]["options"]), "updates": int(payload["updates"]),
              "architecture": cfg.architecture, "training_levels": list(cfg.training_levels),
              "rows": int(len(entries)), "first_attempts": int(first.sum()),
              "global": report_scores(head, y, test_mask),
              "global_first": report_scores(head, y, test_first)}

    print(f"\n{'feature set':<26}{'AUC':>8}{'P@k':>10}{'AUC(first)':>12}{'P@k(first)':>12}")
    head_row = (report_scores(head, y, test_mask), report_scores(head, y, test_first))
    print(f"{'heads own acceptance':<26}{_fmt(head_row[0]['auc']):>8}{_fmt(head_row[0]['precision_at_positives']):>10}"
          f"{_fmt(head_row[1]['auc']):>12}{_fmt(head_row[1]['precision_at_positives']):>12}")
    probes = {"global": {}, "first": {}}
    for name, X in (("raw geometry (linear)", Xr), ("joined encoder (linear)", Xj)):
        pred = fit_probe(X, y, train_mask, test_mask, device)
        scores, scores_first = probe_reports(pred, y[test_mask], test_first[test_mask])
        print(f"{name:<26}{_fmt(scores['auc']):>8}{_fmt(scores['precision_at_positives']):>10}"
              f"{_fmt(scores_first['auc']):>12}{_fmt(scores_first['precision_at_positives']):>12}")
        probes["global"][name] = scores
        probes["first"][name] = scores_first
    pred = fit_probe(Xj, y, train_mask, test_mask, device, hidden=256)
    scores, scores_first = probe_reports(pred, y[test_mask], test_first[test_mask])
    print(f"{'joined encoder (MLP-256)':<26}{_fmt(scores['auc']):>8}{_fmt(scores['precision_at_positives']):>10}"
          f"{_fmt(scores_first['auc']):>12}{_fmt(scores_first['precision_at_positives']):>12}")
    probes["global"]["joined encoder (MLP-256)"] = scores
    probes["first"]["joined encoder (MLP-256)"] = scores_first
    pred = fit_probe(Xr, y, train_mask, test_mask, device, hidden=64)
    scores, scores_first = probe_reports(pred, y[test_mask], test_first[test_mask])
    print(f"{'raw geometry (MLP-64)':<26}{_fmt(scores['auc']):>8}{_fmt(scores['precision_at_positives']):>10}"
          f"{_fmt(scores_first['auc']):>12}{_fmt(scores_first['precision_at_positives']):>12}")
    probes["global"]["raw geometry (MLP-64)"] = scores
    probes["first"]["raw geometry (MLP-64)"] = scores_first
    report["probes"] = probes

    report["per_level"] = per_level_metrics(rows)
    report["per_level_first"] = per_level_metrics([row for row in rows if row["first"]])
    print(f"\n{'level':>6}{'rows':>8}{'pos':>7}{'AUC':>9}{'P@pos':>9}{'AUC(first)':>12}{'P@pos(first)':>14}")
    for level, value in report["per_level"].items():
        first_value = report["per_level_first"].get(level, {})
        print(f"{level:>6}{value['rows']:>8}{value['positives']:>7}{_fmt(value['auc']):>9}{_fmt(value['precision_at_positives']):>9}"
              f"{_fmt(first_value.get('auc')):>12}{_fmt(first_value.get('precision_at_positives')):>14}")

    train_levels = set(cfg.training_levels)
    level_train = np.asarray([row["level"] in train_levels for row in rows], bool)
    level_heldout = ~level_train
    level_split = {"train_levels": sorted(train_levels), "held_out_levels": sorted(set(levels.tolist()) - train_levels),
                   "train": report_scores(head, y, level_train), "held_out": report_scores(head, y, level_heldout),
                   "probes": {}}
    print(f"\nlevel split: train={level_split['train']} held_out={level_split['held_out']}")
    if level_heldout.sum() and level_train.sum():
        for name, X in (("raw geometry (linear)", Xr), ("joined encoder (linear)", Xj)):
            if level_train.sum() < 2 or level_heldout.sum() < 2:
                continue
            pred = fit_probe(X, y, level_train, level_heldout, device)
            scores = report_scores(pred, y[level_heldout], np.ones(int(level_heldout.sum()), bool))
            level_split["probes"][name] = scores
            print(f"level-transfer {name:<26}{_fmt(scores['auc']):>8}{_fmt(scores['precision_at_positives']):>10}")
    else:
        print("no held-out-level rows in this replay journal")
    report["level_split"] = level_split

    within = within_state_metrics([row for row in rows if row["first"]])
    report["within_state"] = within
    print(f"\nwithin-state: {within}")

    if args.rank_states > 0:
        rank = executed_candidate_rank(model, entries, device, args.rank_states, args.rank_batch, args.rank_seed)
        report["executed_candidate_rank"] = rank
        print(f"executed-candidate rank (all enumerated candidates, sampled={args.rank_states}):")
        print(f"  acceptance head: {rank['acceptance']}")
        print(f"  Q / proposal base: {rank['q']}")
    else:
        report["executed_candidate_rank"] = None

    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"\nwrote {args.json}")


def _fmt(value):
    return "nan" if value is None else f"{value:.4f}"


if __name__ == "__main__":
    main()
