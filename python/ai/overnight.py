"""Unattended multi-hour AI007 training driver (supervisor + isolated workers).

Why a supervisor
----------------
The native simulator has been observed to die hard (exit code 1, no traceback,
no Python exception) after several environment create/destroy cycles inside one
long-lived process.  A single-process 5 h driver therefore loses the whole run.
Here every unit of work runs in its own subprocess, so a crash costs at most one
slice and the supervisor resumes from the last checkpoint.  Because the worker
targets an absolute option count (`--until`) rather than "train N more", a crash
that already saved a checkpoint cannot double-count options on retry.

Stages
------
A  replicate the winning short recipe at fresh training seeds (win-rate spread)
B  one arm trained in chunks with epsilon decay matched to the *scaled* budget,
   evaluated at every chunk: does training keep improving once exploration is
   scheduled over the whole run instead of frozen at epsilon=0.05?
C  replicate the best budget found in B at further seeds, if time allows

Output under models/_overnight/: run.log, report.jsonl, report.json.
"""
import argparse
import contextlib
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path("models/_overnight")
LOG = ROOT / "run.log"
JSONL = ROOT / "report.jsonl"
SUMMARY = ROOT / "report.json"

DEFAULT_DATA = "../../original_files"
DEVICE = "cuda"
INSTANCES = 8
THREADS = 6
CHECKPOINT = 2500

B_CAP = 60000
B_CHUNK = 5000
B_EVAL = 48


# --------------------------------------------------------------------------- io
def keep_awake():
    """Prevent Windows from suspending the machine while the supervisor runs."""
    if os.name != "nt":
        return False
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
        return True
    except Exception:
        return False


def log(message):
    ROOT.mkdir(parents=True, exist_ok=True)
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def record(row):
    ROOT.mkdir(parents=True, exist_ok=True)
    with JSONL.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), **row}, default=str) + "\n")


def rows():
    if not JSONL.exists():
        return []
    return [json.loads(line) for line in JSONL.read_text(encoding="utf-8").splitlines() if line.strip()]


# ------------------------------------------------------------------ one-at-a-time
def process_alive(pid):
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                             capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return False
    return "python" in out.lower()


def acquire_lock():
    pidfile = ROOT / "supervisor.pid"
    if pidfile.exists():
        try:
            pid = int(pidfile.read_text().strip())
        except ValueError:
            pid = -1
        if pid > 0 and process_alive(pid):
            return None
    pidfile.write_text(str(os.getpid()), encoding="ascii")
    return pidfile


def release_lock(pidfile):
    try:
        pidfile.unlink()
    except OSError:
        pass


def resolve_deadline(hours, clock):
    if clock:
        target = time.strptime(clock, "%H:%M")
        now = time.localtime()
        deadline = time.mktime((now.tm_year, now.tm_mon, now.tm_mday,
                                target.tm_hour, target.tm_min, 0, 0, 0, -1))
        if deadline <= time.time():
            deadline += 86400
        return deadline
    return time.time() + hours * 3600 - 120


# ----------------------------------------------------------------------- config
def config(**overrides):
    from origamo_ai.ai007 import AI007Config
    cfg = AI007Config(
        architecture="candidate_double_dqn_v3",
        reward_mode="terminal_potential",
        warmup_options=250,
        extraction="softmax",
        extraction_temperature=0.1,
    )
    for key, value in overrides.items():
        setattr(cfg, key, value)
    return cfg.validate()


def fresh(path):
    path = Path(path)
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def checked_root(root):
    """A model directory must be a dedicated child of ROOT.

    A driver bug once passed an empty arm name, which made ``fresh()`` delete the
    management directory itself (logs, report, and every finished arm).  Refuse
    anything that is not a direct child.
    """
    if not root:
        raise SystemExit("--root is required")
    resolved = Path(root).resolve()
    management = ROOT.resolve()
    if resolved == management or resolved.parent != management:
        raise SystemExit(f"refusing model dir outside {management}: {resolved}")
    return resolved


def quietly(function, *args, **kwargs):
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
        return function(*args, **kwargs)


def acceptance(summary):
    attempts = summary.get("accepted", 0) + summary.get("rejected", 0)
    return summary.get("accepted", 0) / attempts if attempts else None


def verify(path):
    from origamo_ai.ai007_train import verify_wins
    try:
        report = verify_wins(path, globals()["DATA"], THREADS)
        return report.get("archives"), report.get("verified")
    except Exception as exc:  # verification must never kill the night
        return None, f"error: {exc}"


DATA = DEFAULT_DATA


# ----------------------------------------------------------------------- worker
def worker_a(args):
    from origamo_ai.ai007_train import initialize, run, evaluate
    path = fresh(checked_root(args.root))
    cfg = config(epsilon_decay_options=args.budget)
    initialize(path, cfg)
    summary = quietly(run, path, DATA, DEVICE, INSTANCES, THREADS, args.budget,
                      seed=args.seed, checkpoint_interval_options=CHECKPOINT)
    result = evaluate(path, DATA, DEVICE, args.episodes, THREADS)
    archived, verified = verify(path)
    row = {"stage": "A", "arm": Path(args.root).name, "seed": args.seed, "budget": args.budget,
           "options": args.budget, "episodes": args.episodes,
           "progress": result["average_progress"], "wins": result["victories"],
           "archived": archived, "verified": verified,
           "acceptance": acceptance(summary), "updates": summary.get("updates"),
           "options_per_second": summary.get("options_per_second")}
    record(row)
    log(f"A seed={args.seed} progress={row['progress']:.3f} wins={row['wins']} "
        f"verified={verified}/{archived} opts/s={row['options_per_second']}")
    return 0


def worker_b(args):
    from origamo_ai.ai007_train import restore, run, evaluate
    path = checked_root(args.root)
    _, _, _, counters = restore(path, DEVICE)
    current = int(counters["options"])
    s = None
    if args.until > current:
        s = quietly(run, path, DATA, DEVICE, INSTANCES, THREADS, args.until - current,
                    seed=args.seed, checkpoint_interval_options=args.checkpoint)
    result = evaluate(path, DATA, DEVICE, args.episodes, THREADS)
    archived, verified = verify(path)
    _, _, _, counters = restore(path, DEVICE)
    row = {"stage": "B", "arm": path.name, "seed": args.seed, "budget": args.cap,
           "options": int(counters["options"]), "episodes": args.episodes,
           "progress": result["average_progress"], "wins": result["victories"],
           "archived": archived, "verified": verified,
           "acceptance": acceptance(s) if s else None,
           "updates": (s or {}).get("updates"),
           "options_per_second": (s or {}).get("options_per_second")}
    record(row)
    log(f"B {path.name} options={row['options']} progress={row['progress']:.3f} "
        f"wins={row['wins']} verified={verified}/{archived} opts/s={row['options_per_second']}")
    return 0


def worker_init(args):
    from origamo_ai.ai007_train import initialize
    path = fresh(checked_root(args.root))
    decay = args.decay or args.budget
    initialize(path, config(epsilon_decay_options=decay, warmup_options=args.warmup))
    log(f"init {path.name} decay={decay} warmup={args.warmup}")
    return 0


def worker_c(args):
    from origamo_ai.ai007_train import initialize, run, evaluate
    path = fresh(checked_root(args.root))
    decay = args.decay or args.budget
    cfg = config(epsilon_decay_options=decay, warmup_options=args.warmup)
    initialize(path, cfg)
    summary = quietly(run, path, DATA, DEVICE, INSTANCES, THREADS, args.budget,
                      seed=args.seed, checkpoint_interval_options=CHECKPOINT)
    result = evaluate(path, DATA, DEVICE, args.episodes, THREADS)
    archived, verified = verify(path)
    row = {"stage": "C", "arm": Path(args.root).name, "seed": args.seed, "budget": args.budget,
           "options": args.budget, "episodes": args.episodes,
           "progress": result["average_progress"], "wins": result["victories"],
           "archived": archived, "verified": verified,
           "acceptance": acceptance(summary), "updates": summary.get("updates"),
           "options_per_second": summary.get("options_per_second")}
    record(row)
    log(f"C seed={args.seed} budget={args.budget} progress={row['progress']:.3f} "
        f"wins={row['wins']} verified={verified}/{archived}")
    return 0


# ------------------------------------------------------------------- supervisor
def spawn(args, extra, timeout):
    command = [sys.executable, str(Path(__file__).resolve()), "--data", args.data,
               "--device", args.device, "--instances", str(args.instances),
               "--threads", str(args.threads)] + extra
    try:
        done = subprocess.run(command, timeout=max(60, timeout), capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        log("worker timeout: " + " ".join(extra))
        return False
    if done.returncode != 0:
        log(f"worker failed rc={done.returncode}: {' '.join(extra)}\n"
            f"stdout tail: {done.stdout[-1500:]}\nstderr tail: {done.stderr[-3000:]}")
        return False
    return True


def supervise_a(args, deadline):
    done = {r["seed"] for r in rows() if r.get("stage") == "A"}
    for seed in args.a_seeds:
        if seed in done:
            log(f"A seed={seed} already recorded")
            continue
        if time.time() > deadline:
            log("A skipped: deadline reached")
            break
        spawn(args, ["--worker", "a", "--root", str(ROOT / f"A-seed{seed}"),
                     "--seed", str(seed), "--budget", "2500", "--episodes", "96"],
              deadline - time.time())


def supervise_b(args, deadline):
    history = [r for r in rows() if r.get("stage") == "B"]
    last = history[-1]["options"] if history else 0
    failures = 0
    while time.time() < deadline and last < B_CAP:
        target = min(last + B_CHUNK, B_CAP)
        remaining = deadline - time.time()
        if remaining < 900:
            log("B stopped: not enough time for another chunk")
            break
        ok = spawn(args, ["--worker", "b", "--root", str(ROOT / "B-scale"),
                          "--until", str(target), "--seed", "7", "--cap", str(B_CAP)],
                   remaining)
        if not ok:
            failures += 1
            if failures >= 3:
                log("B abandoned after 3 consecutive worker failures")
                break
            continue
        failures = 0
        history = [r for r in rows() if r.get("stage") == "B"]
        if not history:
            break
        last = history[-1]["options"]
        if len(history) >= 4:
            reference = max(r["progress"] for r in history[:-3])
            recent_wins = max(r["wins"] for r in history[-3:])
            if recent_wins == 0 and history[-1]["progress"] <= reference * 0.98:
                log("B early stop: progress flat for 3 points and no recent wins")
                break
    return [r for r in rows() if r.get("stage") == "B"]


def supervise_c(args, deadline):
    history = [r for r in rows() if r.get("stage") == "B"]
    if not history:
        log("C skipped: no stage B results")
        return
    best = max(history, key=lambda r: (r["wins"], r["progress"]))
    budget = int(best["options"])
    rates = [r["options_per_second"] for r in history if r.get("options_per_second")]
    rate = sum(rates) / len(rates) if rates else 11.0
    done = {r["seed"] for r in rows() if r.get("stage") == "C"}
    for seed in args.c_seeds:
        if seed in done:
            continue
        remaining = deadline - time.time()
        estimate = budget / max(rate, 1.0) + 900  # training + 96-episode eval
        if estimate > remaining:
            log(f"C skip seed={seed}: estimated {estimate / 60:.0f} min > remaining {remaining / 60:.0f} min")
            break
        spawn(args, ["--worker", "c", "--root", str(ROOT / f"C-{budget}-seed{seed}"),
                     "--seed", str(seed), "--budget", str(budget), "--episodes", "96",
                     "--decay", str(B_CAP), "--warmup", "1000"],
              remaining)


def summarize(started):
    payload = {"started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(started)),
               "elapsed_seconds": round(time.time() - started, 1), "rows": rows()}
    SUMMARY.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return payload


def main():
    global DATA, DEVICE, INSTANCES, THREADS
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=DEFAULT_DATA)
    parser.add_argument("--device", default=DEVICE)
    parser.add_argument("--instances", type=int, default=INSTANCES)
    parser.add_argument("--threads", type=int, default=THREADS)
    parser.add_argument("--hours", type=float, default=4.0)
    parser.add_argument("--deadline", default="")
    parser.add_argument("--stages", default="A,B,C")
    parser.add_argument("--seeds", default="11,22,33")
    parser.add_argument("--a-seeds", default="11,22,33")
    parser.add_argument("--c-seeds", default="55,66")
    parser.add_argument("--worker", choices=("a", "b", "c", "init"))
    parser.add_argument("--root", default="")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--budget", type=int, default=2500)
    parser.add_argument("--episodes", type=int, default=96)
    parser.add_argument("--until", type=int, default=0)
    parser.add_argument("--cap", type=int, default=B_CAP)
    parser.add_argument("--decay", type=int, default=0)
    parser.add_argument("--warmup", type=int, default=250)
    parser.add_argument("--checkpoint", type=int, default=CHECKPOINT)
    args = parser.parse_args()

    DATA, DEVICE, INSTANCES, THREADS = args.data, args.device, args.instances, args.threads
    ROOT.mkdir(parents=True, exist_ok=True)

    if args.worker == "a":
        return worker_a(args)
    if args.worker == "b":
        return worker_b(args)
    if args.worker == "c":
        return worker_c(args)
    if args.worker == "init":
        return worker_init(args)

    started = time.time()
    deadline = resolve_deadline(args.hours, args.deadline)
    lock = acquire_lock()
    if lock is None:
        print(f"{time.strftime('%H:%M:%S')} another supervisor is running; exiting")
        return 0
    try:
        awake = keep_awake()
        stages = {s.strip().upper() for s in args.stages.split(",") if s.strip()}
        log(f"supervisor start stages={sorted(stages)} pid={os.getpid()} "
            f"instances={INSTANCES} threads={THREADS} sleep_suppressed={awake} "
            f"deadline={time.strftime('%H:%M:%S', time.localtime(deadline))}")
        if time.time() >= deadline:
            log("deadline already passed; nothing to do")
            return 0
        if "A" in stages:
            supervise_a(args, deadline)
        history = []
        if "B" in stages:
            b_deadline = deadline - (10 * 60 if "C" in stages else 0)
            history = supervise_b(args, b_deadline)
        if "C" in stages:
            supervise_c(args, deadline)
        payload = summarize(started)
        log(f"done rows={len(payload['rows'])} elapsed={payload['elapsed_seconds'] / 3600:.2f}h")
    finally:
        release_lock(lock)
    return 0


if __name__ == "__main__":
    sys.exit(main())
