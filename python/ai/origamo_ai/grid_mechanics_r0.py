"""Stage R0 driver: collect, train and gate the GRAIL local-mechanics model.

Usage (from the repository root):

    set PYTHONPATH=python/ai
    python python/ai/grid_mechanics_r0.py --train-attempts 10000 --eval-attempts 2000

The driver only ever executes ordinary candidate options through the authentic
simulator.  It never asks the engine whether a placement is valid.
"""
from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from origamo_ai.candidate_options import (
    CandidateKind,
    CandidateOption,
    CandidateOptionEnvironment,
    OptionOutcome,
    enumerate_candidates,
    visible_state,
)
from origamo_ai.grid_mechanics import (
    DualPathCandidateSelector,
    GridBoardView,
    LocalMechanicsNet,
    PhysicalRejectionTracker,
    predict_afterstate_features,
    resolve_piece,
)
from origamo_ai.simulator import EpisodeStatus

TRAIN_LEVELS = (104, 6, 71)
EVAL_LEVELS = (102, 0, 40, 111)
PROHIBITED = {62, 79, 94}


def _placement_candidates(state, candidates):
    if state.selected_active:
        return [c for c in candidates if c.kind == CandidateKind.TRY_SELECTED]
    return [c for c in candidates if c.kind == CandidateKind.TRY]


def collect(levels, attempts, *, instances=32, seed=0, data_dir="original_files",
            library_path="cpp/simulator/origamo_sim_native.dll", max_options=120,
            verbose=True):
    """Collect executed placement transitions through the public simulator."""
    levels = tuple(int(v) for v in levels)
    if any(v in PROHIBITED for v in levels):
        raise ValueError("prohibited level in collection set")
    rng = np.random.default_rng(seed)
    env = CandidateOptionEnvironment(instances, data_dir=data_dir, library_path=library_path)
    tracker = PhysicalRejectionTracker(instances)
    lanes_level = np.array([levels[i % len(levels)] for i in range(instances)], dtype=np.int64)
    lanes_seed = rng.integers(1, 4_000_000_000, size=instances, dtype=np.int64)
    obs = env.reset(lanes_seed, lanes_level, np.zeros(instances, np.int64), 0)
    records = []
    option_counts = np.zeros(instances, dtype=np.int64)
    stuck = np.zeros(instances, dtype=np.int64)
    round_index = 0
    started = time.perf_counter()
    while len(records) < attempts and round_index < 2_000_000:
        round_index += 1
        resets = [i for i in range(instances)
                  if int(obs.global_state[i, 4]) != int(EpisodeStatus.IN_PROGRESS)
                  or option_counts[i] >= max_options]
        if resets:
            obs = env.reset_selected(
                np.asarray(resets, dtype=np.uint32),
                rng.integers(1, 4_000_000_000, size=len(resets), dtype=np.int64),
                np.array([levels[(round_index + i) % len(levels)] for i in resets], dtype=np.int64),
                np.zeros(len(resets), dtype=np.int64), 0,
            )
            for i in resets:
                tracker.reset(i)
                option_counts[i] = 0
                stuck[i] = 0

        actions = []
        active = []
        for i in range(instances):
            s = visible_state(obs, i)
            if s.status != EpisodeStatus.IN_PROGRESS or not s.targets:
                continue
            cands = enumerate_candidates(obs, i)
            if s.dump:
                actions.append(CandidateOption(CandidateKind.WAIT, duration=16))
            elif s.selected_active:
                if stuck[i] >= 2:
                    dump = next((c for c in cands if c.kind == CandidateKind.DUMP), None)
                    actions.append(dump or CandidateOption(CandidateKind.WAIT, duration=16))
                else:
                    target = s.targets[int(rng.integers(len(s.targets)))]
                    actions.append(CandidateOption(
                        CandidateKind.TRY_SELECTED, -1, int(rng.integers(4)),
                        int(target[0]), int(rng.integers(4))))
            elif s.conveyor and rng.random() < 0.92:
                piece = s.conveyor[int(rng.integers(len(s.conveyor)))]
                target = s.targets[int(rng.integers(len(s.targets)))]
                actions.append(CandidateOption(
                    CandidateKind.TRY, int(piece[0]), int(rng.integers(4)),
                    int(target[0]), int(rng.integers(4))))
            else:
                actions.append(CandidateOption(CandidateKind.WAIT, duration=16))
            active.append(i)

        if not active:
            continue
        transitions = env.execute(actions, np.asarray(active, dtype=np.uint32))
        for i, tr in zip(active, transitions):
            option_counts[i] += 1
            candidate = tr.candidate
            if (tr.placement_accepted or tr.placement_rejected) and not tr.aborted:
                start_view = GridBoardView(tr.start_observation)
                piece_type, orient = resolve_piece(tr.start_observation, candidate)
                key = start_view.physical_key(piece_type, orient, candidate.target_id, candidate.anchor)
                features = start_view.window_features([candidate.target_id], [candidate.anchor])
                rate = np.full((1, 4), tracker.rejection_rate(i, key), dtype=np.float32)
                end_view = GridBoardView(tr.end_observation)
                next_state = []
                for c, r in start_view.window(candidate.target_id, candidate.anchor):
                    inside = 0 <= c < end_view.dense_target.shape[1] and 0 <= r < end_view.dense_target.shape[0]
                    tid = int(end_view.dense_target[r, c]) if inside else -1
                    next_state.append(int(end_view.dense_state[r, c]) if tid >= 0 else 0)
                # Self-supervised code-table targets.  A changed empty cell
                # reveals the queried code directly; completing a half-filled
                # square reveals its complement.  Definite code-0 slots are
                # also labelled (missing cell, or empty/completed square left
                # unchanged).  Ambiguous slots stay masked.  No oracle is read.
                code_target = np.zeros(4, dtype=np.int64)
                code_mask = np.zeros(4, dtype=np.float32)
                if tr.placement_accepted:
                    for j in range(4):
                        exists = bool(features["exists"][0, j] > 0.5)
                        old = int(features["state"][0, j])
                        kind = int(features["kind"][0, j])
                        new = int(next_state[j])
                        if not exists:
                            code_target[j], code_mask[j] = 0, 1.0
                        elif old == 0 and new != 0:
                            code_target[j], code_mask[j] = new, 1.0
                        elif 2 <= old <= 5 and new == 1:
                            code_target[j], code_mask[j] = {2: 4, 3: 5, 4: 2, 5: 3}[old], 1.0
                        elif old == 0 and new == 0:
                            code_target[j], code_mask[j] = 0, 1.0
                        elif kind == 0 and old == 1 and new == 1:
                            code_target[j], code_mask[j] = 0, 1.0
                    if not code_mask.any():
                        code_mask[:] = 0.0
                records.append({
                    "piece_type": int(piece_type), "orient": int(orient),
                    "anchor": int(candidate.anchor),
                    "exists": features["exists"][0], "kind": features["kind"][0],
                    "state": features["state"][0], "dx": features["dx"][0],
                    "dy": features["dy"][0], "rejection_rate": rate[0],
                    "accepted": float(tr.placement_accepted),
                    "next_state": np.asarray(next_state, dtype=np.int64),
                    "code_target": code_target, "code_mask": code_mask,
                    "level": int(tr.level), "seed": int(tr.seed),
                })
                tracker.record(i, key, bool(tr.placement_rejected))
                stuck[i] = 0 if tr.placement_accepted else stuck[i] + 1
            obs = env.observation
        if verbose and round_index % 200 == 0:
            elapsed = time.perf_counter() - started
            print(f"  collected {len(records)}/{attempts} attempts "
                  f"({len(records)/max(elapsed,1e-9):.0f}/s)", flush=True)
    env.close()
    bundle = {k: np.stack([r[k] for r in records]) for k in
              ("piece_type", "orient", "anchor", "exists", "kind", "state", "dx", "dy",
               "rejection_rate", "accepted", "next_state", "code_target", "code_mask",
               "level", "seed")}
    if verbose:
        elapsed = time.perf_counter() - started
        print(f"collected {len(records)} transitions in {elapsed:.1f}s "
              f"({len(records)/max(elapsed,1e-9):.0f}/s), "
              f"accept={bundle['accepted'].mean():.3f}")
    return bundle


def key_consistency(bundle):
    """Fraction of physical keys with contradictory acceptance/next-state labels."""
    groups = defaultdict(set)
    next_groups = defaultdict(set)
    for i in range(len(bundle["accepted"])):
        key = (int(bundle["piece_type"][i]), int(bundle["orient"][i]), int(bundle["anchor"][i]),
               tuple(int(v) for v in bundle["kind"][i]), tuple(int(v) for v in bundle["state"][i]))
        groups[key].add(float(bundle["accepted"][i]))
        next_groups[key].add(tuple(int(v) for v in bundle["next_state"][i]))
    conflicts = sum(1 for v in groups.values() if len(v) > 1)
    state_conflicts = sum(1 for v in next_groups.values() if len(v) > 1)
    return {
        "keys": len(groups),
        "accept_conflicts": conflicts,
        "accept_conflict_rate": conflicts / max(len(groups), 1),
        "state_conflicts": state_conflicts,
        "state_conflict_rate": state_conflicts / max(len(groups), 1),
    }


def _tensors(bundle, device):
    def t(name, dtype=torch.float32):
        return torch.tensor(np.asarray(bundle[name]), dtype=dtype, device=device)
    out = {
        "piece_type": t("piece_type", torch.long),
        "orient": t("orient", torch.long),
        "anchor": t("anchor", torch.long),
        "exists": t("exists"),
        "kind": t("kind", torch.long),
        "state": t("state", torch.long),
        "dx": t("dx"),
        "dy": t("dy"),
        "rejection_rate": t("rejection_rate"),
        "accepted": t("accepted"),
        "next_state": t("next_state", torch.long),
    }
    if "code_target" in bundle:
        out["code_target"] = t("code_target", torch.long)
        out["code_mask"] = t("code_mask")
    else:
        n = len(bundle["accepted"])
        out["code_target"] = torch.zeros((n, 4), dtype=torch.long, device=device)
        out["code_mask"] = torch.zeros((n, 4), device=device)
    return out


def _forward(model, data, index):
    return model(
        data["piece_type"][index], data["orient"][index], data["anchor"][index],
        data["exists"][index], data["kind"][index], data["state"][index],
        data["dx"][index], data["dy"][index], data["rejection_rate"][index],
    )


def initialize_code_table(model, bundle, sharpness=6.0):
    """Identify the local query table from self-supervised transition labels.

    Every executed placement that changed an empty cell reveals the code that
    slot queried; completing a half-filled square reveals the complement.
    The labels are deterministic per ``(piece_type, orient, slot)``, so a
    smoothed majority vote is the table.  No ``kActionTable`` access.
    """
    counts = np.zeros((7, 4, 4, 6), dtype=np.float64)
    for i in range(len(bundle["accepted"])):
        pt, orient = int(bundle["piece_type"][i]), int(bundle["orient"][i])
        for j in range(4):
            if bundle["code_mask"][i, j] > 0.5:
                counts[pt, orient, j, int(bundle["code_target"][i, j])] += 1.0
    counts += 0.05
    probs = counts / counts.sum(axis=-1, keepdims=True)
    with torch.no_grad():
        model.code_table.copy_(torch.log(torch.as_tensor(probs, dtype=model.code_table.dtype,
                                                         device=model.code_table.device)) * sharpness)
    model.code_table.requires_grad_(False)
    identified = int((counts.sum(axis=-1) > 0.05 * 6).sum())
    return {"identified": identified, "entries": 7 * 4 * 4}


def train(train_bundle, *, epochs=120, batch_size=256, lr=1e-3, device="cpu",
          seed=0, code_weight=0.5, verbose=True):
    torch.manual_seed(seed)
    np.random.seed(seed)
    data = _tensors(train_bundle, device)
    n = len(data["accepted"])
    accepted = np.flatnonzero(np.asarray(train_bundle["accepted"]) > 0.5)
    rejected = np.flatnonzero(np.asarray(train_bundle["accepted"]) <= 0.5)
    model = LocalMechanicsNet().to(device)
    if model.variant == "factorized":
        initialize_code_table(model, train_bundle)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)

    def batch(indices):
        index = torch.tensor(indices, dtype=torch.long, device=device)
        return _forward(model, data, index)

    for epoch in range(epochs):
        model.train()
        half = batch_size // 2
        pos = accepted[np.random.randint(0, len(accepted), size=half)] if len(accepted) else accepted
        neg = rejected[np.random.randint(0, len(rejected), size=batch_size - len(pos))] if len(rejected) else rejected
        index = np.concatenate((pos, neg))
        prediction = batch(index)
        label_index = torch.tensor(index, dtype=torch.long, device=device)
        target = data["accepted"][label_index]
        bce = F.binary_cross_entropy_with_logits(prediction.acc_logit, target, reduction="none")
        p = torch.sigmoid(prediction.acc_logit)
        pt = torch.where(target > 0.5, p, 1 - p)
        focal = ((1 - pt) ** 2) * bce
        accept_loss = focal.mean()
        next_loss = F.cross_entropy(
            prediction.next_state_logits.reshape(-1, 6),
            data["next_state"][label_index].reshape(-1),
        )
        loss = accept_loss + 0.5 * next_loss
        if prediction.code_logits is not None and model.code_table.requires_grad:
            mask = data["code_mask"][label_index].reshape(-1)
            code_loss = F.cross_entropy(
                prediction.code_logits.reshape(-1, 6),
                data["code_target"][label_index].reshape(-1),
                reduction="none",
            )
            code_loss = (code_loss * mask).sum() / mask.sum().clamp_min(1.0)
            loss = loss + code_weight * code_loss
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
        optimizer.step()
        if verbose and (epoch + 1) % 20 == 0:
            print(f"  epoch {epoch+1}/{epochs} loss={loss.item():.4f} "
                  f"accept={accept_loss.item():.4f} state={next_loss.item():.4f}", flush=True)
    model.eval()
    return model, {"epochs": epochs, "samples": int(n)}


@torch.no_grad()
def evaluate(model, bundle, device="cpu", threshold=0.5):
    data = _tensors(bundle, device)
    n = len(data["accepted"])
    logits = []
    next_correct = 0
    next_correct_existing = 0
    existing_total = 0
    for start in range(0, n, 2048):
        index = torch.arange(start, min(start + 2048, n), device=device)
        prediction = _forward(model, data, index)
        logits.append(prediction.acc_logit.cpu())
        predicted = prediction.next_state_logits.argmax(-1)
        truth = data["next_state"][index]
        next_correct += int((predicted == truth).all(dim=1).sum())
        mask = data["exists"][index] > 0.5
        next_correct_existing += int(((predicted == truth) | ~mask).all(dim=1).sum())
        existing_total += int(mask.any(dim=1).sum())
    logits = torch.cat(logits)
    probs = torch.sigmoid(logits).numpy()
    truth = np.asarray(bundle["accepted"]) > 0.5
    predicted = probs >= threshold
    tp = int((predicted & truth).sum())
    fp = int((predicted & ~truth).sum())
    fn = int((~predicted & truth).sum())
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    return {
        "n": int(n),
        "accept_rate": float(truth.mean()),
        "accuracy": float((predicted == truth).mean()),
        "precision": float(precision),
        "recall": float(recall),
        "exact_2x2": float(next_correct / max(n, 1)),
        "exact_2x2_existing_only": float(next_correct_existing / max(n, 1)),
        "threshold": float(threshold),
    }


def _states_for(levels, data_dir, library_path, seed=0):
    """One fresh visible state per requested level."""
    out = {}
    env = CandidateOptionEnvironment(1, data_dir=data_dir, library_path=library_path)
    try:
        for level in levels:
            obs = env.reset(seed, int(level), 1)
            out[int(level)] = visible_state(obs, 0)
    finally:
        env.close()
    return out


@torch.no_grad()
def throughput(model, states, *, repeats=20, device="cpu"):
    selector = DualPathCandidateSelector(k_place=64, beta_unc=0.0)
    model.eval()
    result = {}
    for level, state in states.items():
        placements = _placement_candidates(state, enumerate_candidates(state))
        if not placements:
            continue
        view = GridBoardView(state)
        # warm-up
        model.forward_state(view, placements, device=device)
        started = time.perf_counter()
        for _ in range(repeats):
            view = GridBoardView(state)
            model.forward_state(view, placements, device=device)
        elapsed = time.perf_counter() - started
        result[level] = {
            "candidates": len(placements),
            "options_per_second": len(placements) * repeats / max(elapsed, 1e-9),
            "fewest_afterstate_ms": 1000 * elapsed / repeats,
        }
    return result


@torch.no_grad()
def v2_throughput(states, *, repeats=3):
    """Same-state scoring cost of the previous CandidateQNetwork (v2)."""
    from origamo_ai.ai007 import AI007Config, CandidateQNetwork
    model = CandidateQNetwork(AI007Config(architecture="candidate_double_dqn_v2"))
    model.eval()
    result = {}
    for level, state in states.items():
        candidates = _placement_candidates(state, enumerate_candidates(state))
        if not candidates:
            continue
        model.encode_states([state], [()])
        started = time.perf_counter()
        for _ in range(repeats):
            encoded = model.encode_states([state], [()])
            model.candidate_features(encoded, [state], [candidates])
        elapsed = time.perf_counter() - started
        result[level] = {
            "candidates": len(candidates),
            "options_per_second": len(candidates) * repeats / max(elapsed, 1e-9),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", default="original_files")
    parser.add_argument("--library-path", default="cpp/simulator/origamo_sim_native.dll")
    parser.add_argument("--train-attempts", type=int, default=10000)
    parser.add_argument("--eval-attempts", type=int, default=1000)
    parser.add_argument("--epochs", type=int, default=120)
    parser.add_argument("--instances", type=int, default=32)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", default="python/ai/models/_grail_r0")
    parser.add_argument("--skip-collect", action="store_true")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device={device}")

    train_path = out / "train.npz"
    eval_path = out / "eval.npz"
    if args.skip_collect and train_path.exists() and eval_path.exists():
        train_bundle = dict(np.load(train_path))
        eval_bundle = dict(np.load(eval_path))
    else:
        print(f"collecting {args.train_attempts} train transitions from {TRAIN_LEVELS} ...")
        train_bundle = collect(TRAIN_LEVELS, args.train_attempts, instances=args.instances,
                               seed=args.seed, data_dir=args.data_dir,
                               library_path=args.library_path)
        print(f"collecting evaluation transitions from unseen {EVAL_LEVELS} ...")
        eval_bundle = collect(EVAL_LEVELS, args.eval_attempts * len(EVAL_LEVELS),
                              instances=args.instances, seed=args.seed + 1,
                              data_dir=args.data_dir, library_path=args.library_path)
        np.savez_compressed(train_path, **train_bundle)
        np.savez_compressed(eval_path, **eval_bundle)

    train_consistency = key_consistency(train_bundle)
    eval_consistency = key_consistency(eval_bundle)
    print("key consistency (train):", json.dumps(train_consistency))
    print("key consistency (eval): ", json.dumps(eval_consistency))

    print("training LocalMechanicsNet ...")
    model, info = train(train_bundle, epochs=args.epochs, device=device, seed=args.seed)
    metrics = evaluate(model, eval_bundle, device=device)
    print("eval:", json.dumps(metrics, indent=2))
    torch.save({"model": model.state_dict(), "metrics": metrics, "info": info}, out / "mechanics.pt")

    print("throughput (GRAIL):")
    throughput_states = _states_for((104, 0), args.data_dir, args.library_path)
    grail = throughput(model, throughput_states, device=device)
    print(json.dumps(grail, indent=2))
    print("throughput (V2 baseline):")
    v2 = v2_throughput(throughput_states, repeats=2)
    print(json.dumps(v2, indent=2))
    ratios = {str(level): grail[level]["options_per_second"] / max(v2[level]["options_per_second"], 1e-9)
              for level in grail if level in v2}
    print("speedup:", json.dumps(ratios))

    gate = {
        "precision_ok": metrics["precision"] >= 0.98,
        "recall_ok": metrics["recall"] >= 0.98,
        "exact_2x2_ok": metrics["exact_2x2"] >= 0.98,
        "throughput_104_ok": grail.get(104, grail.get(list(grail)[0], {})).get("options_per_second", 0) >= 80,
        "throughput_0_ok": grail.get(0, {}).get("options_per_second", 0) >= 40,
    }
    print("G-R0:", json.dumps(gate))
    (out / "r0_report.json").write_text(json.dumps({
        "train_consistency": train_consistency,
        "eval_consistency": eval_consistency,
        "metrics": metrics,
        "grail_throughput": grail,
        "v2_throughput": v2,
        "speedup": ratios,
        "gate": gate,
    }, indent=2), encoding="utf-8")
    print("report:", out / "r0_report.json")


if __name__ == "__main__":
    main()
