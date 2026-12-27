"""Expert-iteration session driver for AI007 v5 (README-DETAILED-AI.md §5, Stages 3/4).

One session is a repeating loop of the expert-iteration idea:

  1. train a chunk of options against the authentic native simulator (RL replay),
  2. evaluate held-out episodes to completion — full episodes let the current
     policy actually WIN, and the v5 build archives every win with its decision
     log (win schema v2),
  3. supervised-retrain (``ai007_train.supervise``) on the pooled own-win archives,
     which injects the strategic signal the short training episodes never produced
     (measured at level 104: training episodes terminate almost never, so replay
     sees zero terminal/victory events).

The driver only sequences; every learning step goes through the same model dir,
checkpoints, telemetry and privacy boundary as the RL path. The win pool is built
exclusively from this session's own archives plus any ``--extra-wins`` model dirs
(their OWN self-generated wins) — never external demonstrations.

Status: ``<model-dir>/iterate_status.json`` + ``iterate_log.jsonl`` after each step.
Steering: create a file ``STOP-ITERATE`` in the model dir to stop at the next
boundary. Usage::

    python iterate.py --model-dir models\\_stage4\\v5a --data ..\\..\\original_files \
        --iterations 6 --options 1000 --eval-episodes 12 --supervise-updates 60 \
        --extra-wins models\\_stage3\\harvest-a4
"""
import argparse, contextlib, json, os, time
from pathlib import Path

from origamo_ai.ai007_train import append_jsonl, atomic_json, evaluate, load_config, run, supervise
from origamo_ai.expert_iteration import WinDataset, discover_win_archives


@contextlib.contextmanager
def quiet():
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
        yield


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--instances", type=int, default=8)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--iterations", type=int, default=6)
    ap.add_argument("--options", type=int, default=1000, help="simulator options per RL chunk")
    ap.add_argument("--eval-episodes", type=int, default=12, help="held-out full episodes per harvest")
    ap.add_argument("--supervise-updates", type=int, default=60)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--extra-wins", nargs="*", default=[],
                    help="other model dirs whose own archived wins seed the pool")
    ap.add_argument("--abandon-below", type=float, default=0.0,
                    help="abandon the session after N consecutive harvest evals below this progress; 0 disables")
    ap.add_argument("--abandon-consecutive", type=int, default=3)
    args = ap.parse_args()

    root = Path(args.model_dir)
    config = load_config(root)
    if config.architecture not in ("expert_iteration_v5", "candidate_recurrent_v6"):
        raise SystemExit(f"iterate.py requires an expert_iteration_v5 or candidate_recurrent_v6 model, got {config.architecture}")
    pool = [str(root)] + [str(entry) for entry in args.extra_wins]
    log = root / "iterate_log.jsonl"
    status = {"phase": "init", "model_dir": str(root), "iteration": 0}
    atomic_json(root / "iterate_status.json", status)
    low = 0
    for iteration in range(1, args.iterations + 1):
        if (root / "STOP-ITERATE").exists():
            status = {"phase": "stopped", "iteration": iteration - 1}
            break
        started = time.time()
        with quiet():
            training = run(root, args.data, args.device, args.instances, args.threads, args.options, seed=args.seed)
        append_jsonl(log, {"iteration": iteration, "phase": "train", "options": training["options"],
                           "updates": training["updates"], "episodes": training["episodes"],
                           "seconds": round(time.time() - started, 1)})
        started = time.time()
        with quiet():
            evaluation = evaluate(root, args.data, args.device, args.eval_episodes, args.threads)
        archives = discover_win_archives(pool)
        pool_decisions = 0
        if archives:
            try:
                pool_decisions = len(WinDataset(archives, config))
            except ValueError:
                pool_decisions = 0  # pool holds only legacy (no-decision) archives for now
        row = {"iteration": iteration, "phase": "harvest", "options": training["options"],
               "updates": training["updates"], "progress": evaluation["average_progress"],
               "wins": evaluation["victories"], "archived_wins": len(archives),
               "pool_decisions": pool_decisions, "seconds": round(time.time() - started, 1)}
        print(f"iter {iteration}: train opts={row['options']} updates={row['updates']} | harvest "
              f"progress={row['progress']:.3f} wins={row['wins']} | pool {row['archived_wins']} wins / "
              f"{row['pool_decisions']} decisions [{row['seconds']:.0f}s]", flush=True)
        if pool_decisions and args.supervise_updates > 0:
            started = time.time()
            with quiet():
                sup = supervise(root, pool, args.device, args.supervise_updates, args.batch, args.seed)
            row["supervised"] = {"policy_loss": sup["last"]["policy_loss"], "value_loss": sup["last"]["value_loss"],
                                 "chosen_logprob": sup["last"]["chosen_logprob_mean"], "learner_updates": sup["learner_updates"],
                                 "policy_loss_first": sup["first"]["policy_loss"]}
            row["seconds_supervised"] = round(time.time() - started, 1)
            print(f"iter {iteration}: supervised {args.supervise_updates} updates "
                  f"policy {sup['first']['policy_loss']:.3f}->{sup['last']['policy_loss']:.3f} "
                  f"logprob {sup['first']['chosen_logprob_mean']:.3f}->{sup['last']['chosen_logprob_mean']:.3f} "
                  f"[{row['seconds_supervised']:.0f}s]", flush=True)
        append_jsonl(log, row)
        status = dict(row, phase="idle")
        atomic_json(root / "iterate_status.json", status)
        low = low + 1 if args.abandon_below > 0 and row["progress"] < args.abandon_below else 0
        if low >= args.abandon_consecutive:
            status = dict(row, phase="abandoned")
            break
    status = dict(status, phase=status.get("phase", "done") if status.get("phase") in ("stopped", "abandoned") else "done")
    atomic_json(root / "iterate_status.json", status)
    print(f"session {status['phase']} at iteration {status.get('iteration')}", flush=True)


if __name__ == "__main__":
    main()
