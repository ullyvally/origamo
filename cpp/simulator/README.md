# Origamo headless simulator foundation

This directory contains a native C++11 CPU-only simulator foundation. It
creates no window, OpenGL context, audio device, video decoder, framebuffer, or
real-time timer.

## Architecture and ownership

`SimulationResources` loads all 113 original ITM templates, three difficulty
configurations per puzzle, and compact geometry/opacity for the 28 pieces. One
`shared_ptr<const SimulationResources>` can serve any number of worker threads.
It is immutable after construction and contains no cache or lock.

Each `SimulationInstance` owns a `PuzzleRuntime` plus replay/truncation metadata.
The runtime contains only records, 49 moving objects, selection, RNG, countdown,
queued piece, counters, and terminal flags. Separate instances run concurrently
without synchronization. The measured shared data is about 260,444 bytes and a
reset instance about 2,208 bytes. 10,000 instances therefore use approximately
22.08 MB plus allocator overhead, without graphics or framebuffers.

`cpp/game/puzzle_runtime.*` is the one authoritative mutable puzzle engine. It
implements initialization, RNG use, spawning, collision and transparent pickup,
movement, DUMP/reinsertion, placement, group retirement, and terminal rules.
Both `PuzzleGame` and `SimulationInstance` call this component. `PuzzleGame`
loads graphical assets, builds immutable collision geometry, translates runtime
transitions into sounds/draw registrations/dialogs, and renders; the simulator
ignores presentation events. No gameplay lifecycle is implemented in
`simulation.cpp`. `puzzle_core.*` remains the lower-level record/action logic.

The runtime owns no globals, caches, graphics, audio, or locks. Its definition
and geometry pointers refer to immutable data whose lifetime is owned by the
graphical game or shared simulator resources.

## Time, actions, observations, and replay

`act(action)` applies `NoOp`, `LeftClick(x,y)`, or `RightClick` at the current
tick. Same-tick actions retain order. `advance_ticks(n)` advances without
sleeping. `step(action)` applies an action then one tick and is the recommended
bounded training operation. Input therefore precedes conveyor processing.

`reset(level, seed, difficulty, max_ticks)` reuses allocations. A nonzero limit
yields `Truncated`, not an invented game loss. Successful `StepResult` values
define completion ticks; failed/truncated results do not.

`observe()` exposes visible targets/pieces, selection, DUMP count, ticks, and
terminal state, but not RNG, countdown, queued type, or inactive objects.
`debug_state()` exposes full state for testing only.

Replay recording is opt-in with `set_recording(true)`. Version 1 stores puzzle,
difficulty, seed, duration, and ordered tick-stamped actions. `play_replay()`
reproduces same-tick order and duration. Graphical playback is future work.

## Multithreaded batch API

`SimulationBatch` owns stable-ID `SimulationInstance` objects and a persistent
worker pool. The constructor accepts an explicit worker count or zero for
`std::thread::hardware_concurrency()` with a safe one-thread fallback. Workers
use deterministic static partitions and synchronize only at batch boundaries;
there is no gameplay lock and no synchronization inside `PuzzleRuntime` ticks.
Destruction stops and joins every worker before instances or resources are
released. Worker exceptions are captured and rethrown on the calling thread.
Batch calls are synchronous and must be submitted by one controlling thread;
concurrent calls on the same `SimulationBatch` object are not supported.

`reset_all()` accepts one `ResetConfig` per instance. `reset_selected()` resets
only the named stable IDs and leaves every other state untouched. `step_batch()`
is exactly one action followed by one tick per nonterminal instance, matching
`SimulationInstance::step()`. `advance_batch()` never advances completed,
failed, or truncated instances. `collect_results()` reports stable ID, puzzle,
seed, difficulty, status, actual ticks, terminal reason, A (success), and
optional B (completion ticks). B is defined only for completed puzzles.

`observe_batch()` writes into a caller-owned `BatchObservationBuffer`. Its flat
`targets` and `visible_pieces` arrays are indexed by offset/count entries, so
repeated calls reuse capacity instead of allocating two vectors per game. The
buffer contains only player-visible state; use `debug_state(id)` only for tests
and diagnostics. Do not retain pointers into a buffer across its next write.

Typical native usage is:

```cpp
auto resources = std::make_shared<origamo::SimulationResources>(data_root);
origamo::SimulationBatch batch(resources, 10000, 8);
batch.reset_all(configs);
batch.step_batch(actions);
batch.observe_batch(observations);
batch.collect_results(results);
```

## Build, tests, and benchmark

```sh
cd cpp/simulator
make                         # build tests and all tools; runs nothing heavy
make test                    # quick correctness suite
make benchmark               # build benchmark only
make stress-build            # build stress tool only
make tsan                     # optional correctness run under ThreadSanitizer
```

Linux uses the default `g++`. In an MSYS2 MinGW64 shell use
`make CXX=g++.exe`; the executables receive the usual `.exe` suffix from the
toolchain. Neither platform needs SDL, OpenGL, FFmpeg, JPEG, or audio libraries.

### Local benchmark and stress tools

The benchmark and stress utilities are intended for the user's machine. Codex
smoke tests should stay small. Examples:

```sh
./origamo_sim_benchmark --data ../../original_files \
  --instances 10000 --threads 8 --episodes 100000 --max-ticks 5000 \
  --workload action --logfile benchmark.log

./origamo_sim_stress --data ../../original_files \
  --instances 10000 --threads 8 --duration 600 --max-ticks 5000 \
  --workload action --logfile stress.log
```

Both also accept a final positional logfile. Defaults are `benchmark.log` and
`stress.log` in the current directory; every run truncates its log. Workloads
are deterministic `noop` or `action`. Configure `--level`, `--difficulty`, and
`--seed` as needed. Benchmark output counts actual executed ticks, not requested
tick limits. Benchmark timing includes batch submission and result collection,
but not agent-observation collection; the stress workload periodically validates
and includes compact observation collection. Each log records that distinction.
`make stress` is an explicit opt-in ten-second local check; `make` and
`make test` never run either utility.

Console output is concise. The `.log` file is JSONL schema version 1 with
`run_start`, initialization, periodic `progress`, per-worker summary, and final
`run_end` records. It includes UTC time, OS/CPU/compiler/Git metadata, effective
configuration, memory estimates/RSS where available, actual ticks, outcomes,
and throughput. Upload the complete `.log` file for later analysis. An
unwritable logfile aborts before resource loading; runtime exceptions attempt a
flushed failure `run_end`. Worker threads never write logs.

Known limitations: the tools currently provide deterministic `noop` and
synthetic `action` workloads, but not a replay workload. Original-game failures
are reported as `OriginalFailure` because the shared runtime currently exposes
one failure flag rather than a more detailed blocked-belt/DUMP-limit reason.
Peak resident memory is reported only on platforms with an implemented OS
query; unavailable measurements are recorded as zero rather than estimated.


Tests cover field-by-field state parity on levels 0, 14, 38, and 90 across
all difficulties, genuine pickup/rotation/accepted and rejected placement,
DUMP/reinsertion, natural blocked-belt and DUMP-limit failures, natural group
completion, and a complete legitimate victory. The versioned
`fixtures/level0_seed5.replay` contains the level-0 Easy seed-5 winning action
sequence (75 actions, completion tick 4903) and is replayed through both
`PuzzleGame` and `SimulationInstance`. Tests also cover 256
sequential-versus-eight-thread episodes and 10,000 instance allocation/reset.
`cpp/game/core_test` remains the broader playable-application regression suite.

Same-machine release measurements before and after shared-runtime extraction
(the benchmark counts ticks actually executed and excludes resource setup):

| workers | before ticks/s | after ticks/s |
|---:|---:|---:|
| 1 | 2.03 million | 2.09 million |
| 2 | 3.21 million | 3.41 million |
| 4 | 3.73 million | 3.75 million |
| 8 | 2.63 million | 3.87 million |

After extraction, setup was 83 ms, allocating 10,000 instances took 135 ms,
and 100,000 resets took 26 ms. Mutable instance accounting increased from
2,192 to 2,208 bytes due to the runtime wrapper. Results are
environment-specific, not guarantees.

## C ABI and Python interface

`make native` builds the presentation-free shared library
`liborigamo_sim_native.so` (Linux) or `origamo_sim_native.dll` (Windows).
`native_api.h` defines ABI version 4 using only opaque handles, fixed-width
packed records, pointers, capacities, and integer status codes. Compile-time
size checks protect every exported layout; exceptions are translated to a
thread-local error string. Resource handles and batch handles have independent
safe lifetimes because each batch retains shared immutable resources.

ABI 4 adds `origamo_generate_level` (the shared seeded level generator) and
`origamo_resources_create_generated`, which creates the 113 original levels
plus one generated level at ordinal `level_count()-1` (113).  Generated levels
use original CEP/XMI background and music selections.  Python exposes the same
algorithm as `origamo_ai.generate_level(...)` and
`Resources.create_generated(...)`:

```python
import origamo_ai as oa
level = oa.generate_level(123, 40, 4)          # seed, fill %, groups
resources = oa.Resources.create_generated("../../original_files", 123, 40, 4)
with oa.SimulatorBatch(1, resources=resources) as batch:
    batch.reset(113, 1)
```

The package in `python/ai` uses `ctypes.CDLL` (which releases the GIL during
native calls) and packed NumPy arrays. Bulk reset/action/result operations cross
the ABI once per batch. Observation calls use capacity-checked caller-owned
flat buffers and never expose C++ vector storage. Run the cross-language suite
with `python -m pytest python/ai/tests` after `python -m pip install -e python/ai`.
See `README-DETAILED-AI.md` for schemas, discovery rules, Windows/Linux setup,
buffer lifetime, examples, and limitations.

### Semantic learning ABI (versions 3/4)

ABI 2 adds stable board/moving-object IDs, difficulty, an explicit conveyor vs
DUMP area, and `origamo_batch_semantic_step`. Semantic PICK finds a real opaque
pixel that resolves through original overlap hit-testing to the requested pool
object. PLACE aligns one requested target/2x2 anchor and invokes the original
placement transition once. Per-instance WAIT durations execute inside the
persistent worker pool. No success oracle or alternate-placement search exists.
The raw mouse ABI remains available for replay and diagnostics.
ABI 3 adds selected-instance semantic stepping for variable-length options.
Only named lanes advance; the call performs no placement probe or validity
query and leaves the existing all-lane semantic call unchanged.  ABI 4 keeps
the semantic layout and adds the generated-level entry points described above.
