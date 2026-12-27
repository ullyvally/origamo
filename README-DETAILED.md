# Origamo Port — Detailed Technical Reference (engine / port)

**Audience: AI agents working on the C++ port, simulator, and game-side integration.**
This is the detailed, technical description of the project structure and rules — mostly the
native engine. The AI learning stack has its own reference: **`README-DETAILED-AI.md`**
(mission, binding rules, stage history/verdicts, architecture, tools); human-facing
build/run lives in `README.md`. Formerly `CODEX_HANDOFF.md` (archived at `.tmp/`).

## Project mission

Origamo is a faithful native C++ port and reverse-engineering project for the
original DOS puzzle game. The repository has native Windows and Linux hosts, but
both run the same shared application, navigation, puzzle, rendering, save, and
localization code.

The port reads the shipped game resources directly. Mechanics, timing, data
interpretation, presentation, and progression must be supported by the
original executable, original resources, or reproducible DOS runtime evidence.
Do not invent behavior because it seems plausible or adjust recovered behavior
merely to improve a screenshot. Record uncertainty and gather evidence instead.

## AI learning stack (summary — details in README-DETAILED-AI.md)

A Python 3.10+ research stack (`python/ai/`, package `origamo_ai`) learns to play
through the authentic headless simulator only: candidate-option Double DQN
architectures v1–v5, executed-outcome acceptance head, family-balanced proposal,
n-step SMDP replay with CRC journal, checkpointed lifecycle CLI, live-preview
bridge, and a stage-gated experiment process (Stages 0–6 executed, verdicts and
current champion documented there). It never modifies game rules; the engine
invariants below bind it too. Read `README-DETAILED-AI.md` §2 for binding rules
before touching AI code, and §10 for what the engine exposes (including the
deliberate absence of snapshot/restore APIs).

## Repository workflow

Work directly on `main` unless the user explicitly says otherwise:

1. `git fetch origin`
2. `git checkout main`
3. `git pull --ff-only origin main`
4. inspect the current source and relevant reverse notes
5. make the smallest evidence-backed change
6. run the relevant builds/tests and inspect the diff
7. **report the changed files; do not commit or push — the user commits manually**
   (agent commits are prohibited project-wide, see README-DETAILED-AI.md §2.2)

Never amend or force-push. Do not create or use a `work` branch unless explicitly
requested. The current source is authoritative for implementation status; this
document is an orientation map, not a substitute for reading it.

## Source-of-truth hierarchy

Use evidence in roughly this order:

1. `uncompiled/ORIGAMOU.EXE.txt` and bytes from the original executable
2. original resources under `original_files/`
3. reproducible observations from the DOS executable
4. focused evidence and conclusions under `cpp/reverse/`
5. `uncompiled/origamo_decompiled.c` for orientation only

The decompiler output can misidentify types, control flow, and calling
conventions. Prefer exact assembly, resource bytes, and repeatable runtime
observations. When behavior is not established, document the gap rather than
filling it with a guess.

## Repository map

- `cpp/game/` — shared application/game code, native hosts, build files, tests,
  and validation programs.
- `cpp/level_editor/` — standalone SDL2 level editor (own Makefile, separate
  from the game build). Loads original or `enhance/levels` txt levels, edits
  with original outline sprites/backgrounds, and saves the new
  `enhance/levels` name=value format. See its README for the format.
- `cpp/reverse/` — focused reverse-engineering notes and evidence. Start with
  `subsystems.md`, `main-flow.md`, or the note named for the area being changed.
- `cpp/tools/` — archive, CEP, font, and extraction/inspection utilities.
- `original_files/` — original executable and game data. Its `enhance/`
  subtree is optional port-specific content.
- `uncompiled/` — executable assembly listing, maps, decompiler output, and
  function-extraction helpers.
- `python/ai/` — AI research stack (see README-DETAILED-AI.md); `models/` inside
  it is local, gitignored training state.
- `.tmp/` — archived superseded documents; never the source of current truth.

Frequently relevant shared files:

- `app_controller.*`, `game_session.*`, `puzzle_session.*` — application flow
- `front_end.*`, `navigation.*`, `puzzle_game.*` — shared game states
- `persistent_state.*`, `app_settings.*` — save and settings persistence
- `indexed_frame*`, `enhanced_puzzle_renderer.*` — presentation
- `audio_backend.h`, `audio_resources.*`, `sbfm_music.*` — audio contract and
  original sound/music pipeline
- `original_exe_data.*` — reviewed executable-derived tables embedded for
  platform-neutral use
- `puzzle_runtime.*` — the single authoritative mutable gameplay engine (game +
  simulator), `puzzle_core.*` — placement/completion mechanics
- `ai_driver.*`, `ai_bridge*`, `win32_ai_dev_window.*` — F12 AI preview client

Platform files:

- Windows: `win32_main.cpp`, `windows_audio.*`, `Makefile.win`
- Linux: `linux_main.cpp`, `linux_audio.*`, `Makefile.linux`

## Current architecture

```text
                         shared

                     AppController
                           |
                      GameSession
                           |
                     PuzzleSession
                           |
                       PuzzleGame

              +------------+-------------+
              |                          |
       Windows host                  Linux host
       Win32 + WGL                   SDL2 + OpenGL
       WindowsAudio/WinMM            LinuxAudio/SDL PCM
              |                          |
              +------- AudioBackend ----+

       IndexedFrameRenderer / EnhancedPuzzleRenderer
       render into whichever host GL context is current
```

### `AppController`

Owns the application shell above normal gameplay: global F1 Settings, F2
HISCORE, F12 developer console (including AI preview), developer ending,
overlay input and indexed composition, settings persistence, and
platform-neutral title/resize/close requests. Hosts forward input and consume
requests; they must not reproduce these policies.

### `GameSession`

Owns front-end/player flow, mode selection, navigation, Random prelaunch and
continuation, puzzle launch/return, Adventure outcomes, persistence
transitions, music requests, normal input dispatch, and active indexed-frame
selection. It maintains the invariant that a normal presentation exists after
an update.

### `PuzzleSession`

Owns `PuzzleGame` lifetime, enhanced JPG/MP4 selection and retry, background
RNG, background decoding, the enhanced renderer, and performance tracing.
Enhancement RNG is separate from gameplay RNG.

### Native hosts

Hosts own only platform work: executable discovery, window/event services,
physical-to-logical pointer mapping, OpenGL context lifetime, buffer swap,
window title/size application, and the platform `AudioBackend`. Do not move
front-end, navigation, Random, puzzle, overlay, localization, or persistence
logic into a host.

`AudioBackend` deliberately separates `set_music()` from `start_music()`.
`IndexedFrameRenderer` and `EnhancedPuzzleRenderer` draw into the current
OpenGL compatibility context and never create windows or swap buffers. Destroy
all shared GL resources while that context is still current.

## Current application state

The native application starts in the recovered player/front-end flow, supports
player selection/name entry, Basic, Master, Adventure, and Random mode setup,
navigation and chooser input, data-driven puzzle launch, puzzle results and
return, Random prelaunch/continuation, and persistent player/navigation state.
The shared shell provides Settings, HISCORE, the developer console and direct
puzzle preview (including AI-driven play, below), developer/final ending
presentation, window titles, and close policy.

`PuzzleGame` is the common data-driven puzzle runtime. `ShoeGame` remains as a
reference/validation implementation and related standalone targets, not as the
application's only playable path. Navigation presentations and story gates are
data-driven from reviewed original metadata. Exact parity is still an ongoing
reverse-engineering effort; do not interpret "launches" as proof that every
level and rare presentation path has been exhaustively compared with DOS.

Useful focused background includes:

- front end: `cpp/reverse/front-end-state-flow.md`,
  `front-screen-composition.md`, `player-name-flow.md`
- navigation: `game-navigation-loop.md`, `navigation-presentations.md`,
  `navigation-progression-timing.md`
- puzzles: `common-puzzle-engine.md`, `puzzle-dispatch.md`,
  `gameplay-compositor.md`, `gameplay-dialogs.md`, `accepted-placement.md`,
  `puzzle-loss-mechanic.md`
- saves: `player-persistent-state.md`, `save-front-end.md`, `save-gameplay.md`

## Rendering model

Gameplay always uses a 640×400 logical indexed framebuffer with a separate
256-color palette. OpenGL is the presentation/composition layer, not the game
renderer. Mouse coordinates are converted back to 640×400 before shared input
handling.

Current filtering policy:

- 1× original indexed layers: `GL_NEAREST`
- 1.5× original indexed layers: `GL_LINEAR`
- 2× through 5× original indexed layers: `GL_NEAREST`
- enhanced JPG/MP4 texture: `GL_LINEAR`

The ordinary renderer converts indexed pixels through the active palette and
supports an alternate-palette rectangle for the ending. Enhanced puzzles
compose an original indexed base, a truecolor JPG/MP4 background in the
recovered rectangle, and an indexed alpha foreground. The host passes the
active scale ID to both renderers; do not infer filtering from window size.

Scaling and coordinate policy lives in `presentation_scale.*`. Settings expose
only scales that fit the display work area. Windows owns WGL/`SwapBuffers`;
Linux owns an SDL OpenGL compatibility context/`SDL_GL_SwapWindow`.

See `cpp/reverse/display-layout.md`, `gameplay-compositor.md`,
`background-enhancements.md`, and `render-performance.md` for detail.

## Optional `enhance/` tree

**`original_files/enhance/` is entirely optional.** Deleting it must leave a
fully functional original-English game. Never add an enhancement path to
`validate_data_root()` or let missing/corrupt enhancement data abort startup.

Optional content currently includes:

- enhanced puzzle JPG and MP4 backgrounds
- Spanish/Russian quest-story text
- Spanish/Russian Settings text and bitmap fonts

Each subsystem validates its optional input and falls back independently.
Original resources, gameplay, saves, RNG, and English behavior must not depend
on enhancement availability. MP4 audio is intentionally ignored.

## Localization

Canonical English quest and Settings strings are compiled in `quest_text.*`
and `menu_text.*` and use the original `NTOPAZ11.FNP`. Optional UTF-8 overlays
are in `enhance/translation/quests.txt` and `menu.txt`; shared code converts
them to documented one-byte bitmap-font mappings before wrapping/rendering.

Spanish uses `NTOPAZ11_ES.FNP`. Russian uses `NTOPAZ11_RU.FNP`, generated
offline from the vendored open-licensed Terminus 4.49.1 bitmap source while
preserving original ASCII glyphs. The saved selected language is retained even
when optional files are unavailable; effective display language then falls
back to English. See `original_files/enhance/translation/README.md`.

## Audio architecture

Both platforms use the same original audio sources and synthesis path:

```text
SND resources -> original U8 mono samples -> platform PCM output
XMI -> XmiSequence (120 Hz scheduling) -> SbfmSynth -> Nuked OPL -> stereo PCM
SMF MIDI (optional editor music) -> XmiSequence timeline -> same SbfmSynth path
```

Windows outputs through WinMM. Linux mixes one active resampled SFX voice with
music and outputs through plain SDL2 audio. A new SFX replaces the previous
SFX; music continues independently. Do not substitute OS MIDI, FluidSynth,
SoundFonts, or replacement WAV/OGG music. Optional `.mid`/`.midi` level music
keeps this rule: it is parsed as a Standard MIDI File, converted to the same
120 Hz event timeline, and rendered with the original MIDPAK patches. Text
loop markers (`loopstart`/`loopend`) are honored when present; otherwise the
whole track repeats like the XMI infinite-loop path. Linux audio-device
failure is nonfatal.

Note: `origamN.xmi` in the level table is the level's **music track**, not
puzzle art (music asset families are reused across levels by design; puzzle
structure identity must be judged by geometry, see README-DETAILED-AI.md §2.1).
See `cpp/reverse/audio-resources.md`, `front-end-music.md`,
`gameplay-sound-events.md`, `shoe-music.md`, and `shoe-sbfm.md`.

## Builds and tests

### Windows (MSYS2 MinGW64)

```sh
cd cpp/game
make -f Makefile.win
```

Produces `origamo_puzzle.exe`. Windows remains the primary behavioral
reference host and uses Win32, WGL, and WinMM.

### Linux

Requires a C++ compiler, make, pkg-config, SDL2, OpenGL development headers,
FFmpeg development libraries (`avformat`, `avcodec`, `avutil`, `swscale`),
libjpeg, libpng, zlib, and pthread support.

```sh
cd cpp/game
make -f Makefile.linux
```

Produces `origamo_puzzle` using SDL2 and an OpenGL compatibility context.

### Portable validation

```sh
cd cpp/game
make core_test
./core_test
```

`make` builds the standard portable validation targets. Useful focused targets
include `background_image_test`, `background_video_test` (requires a video
argument at runtime), `levelcheck`, `framecheck`, `shoecheck`, and
`shoe_reference`. Read each small program's usage before running it. Do not
commit generated executables, PPMs, or extracted assets.

`origamo_tools.exe sound_check [output_log]` is a Windows-only latency
diagnostic for the production `WindowsAudio`/`PlaySoundA` SFX path. It defaults
to `sound_check.log` and runs for approximately two minutes; see
`cpp/game/README.md` for its scenario summary.

### Level editor

`cpp/level_editor/` is a standalone SDL2 application with its own Makefile; it
does not add game build targets. It reuses `level_definition`,
`puzzle_background`, `puzzle_assets`, and the original CEP/palette loaders. The
editor grid is 32 logical pixels anchored at `(14,10)`, matching the original
ITM cells and the generated custom levels.  **Create Level** uses the shared
seeded generator (fill percent, group count, seed; original background/music
chosen at random) and leaves the result editable. It writes
`enhance/levels/<name>.txt` with `format=origamo-level`, name=value metadata,
and `cell=group,variant,x,y` records. Original game levels are read-only:
opening one disables **Save** and requires **Save As**, and every save path is
restricted to the data root's `enhance/` tree. When a file is loaded from
`enhance/levels`, the default save name appends `-edited` so the source is not
overwritten; `custom_level.cpp` loads both the legacy generator format and this
new format from that directory. The Fill tool recolors existing cells to the
selected group without adding or removing cells. Enhanced background selections feed the
existing JPG/MP4 background pipeline (with the CEP setup as an indexed
fallback). Enhanced music is listed recursively from `enhance/music`; the
runtime plays `.mid`/`.midi` selections through the shared SBFM/OPL path and
leaves other optional audio formats silent. Build with
`cd cpp/level_editor && make`; see that directory's
README for controls, headless load/save (`--save`), listing (`--list-levels`),
and screenshot (`--screenshot`) modes.

### Level generation

`cpp/game/level_generator.{h,cpp}` is the single deterministic generator used
by the level editor, the F12 developer console, and the simulator/Python API.
It has no level-file dependency: it produces a `GeneratedLevel` from
`(seed, fill_percent, groups)` over the same 14×9 cell playfield used by custom
levels: 32 px cells anchored at `(14,10)`.  Original background and music names
come from the compiled `OriginalLevelData` table.

The algorithm is template-driven rather than uniform random noise:

1. Clamp `fill_percent` to 5..85 and `groups` to 1..6.  The target cell count is
   `round(fill_percent/100 × 14 × 9)`, clamped to the playfield.
2. Pick three candidate templates from a fill-band-weighted library: heart,
   star, diamond, arrow, T/H/U/X, ring, frame, face, house, tree, key, wave,
   hourglass, abstract and blob.  High fill prefers solid templates
   (`face`/`house`/`tree`/`blob`/`heart`); low fill prefers thin/outline
   templates.
3. For each candidate, choose a symmetry mode (horizontal for most templates;
   vertical/both only where the template remains meaningful), render 24 random
   placements/scales at 8×8 samples per cell, mirror, and convert samples to
   cells at ≥50 % coverage.  Keep the candidate whose cell count is closest to
   the target.
4. Add/remove boundary cells to reach the exact target, preferring mirror pairs
   where the symmetry mode allows it.
5. Partition the cells into `groups` contiguous regions using either linear
   bands (horizontal, vertical or diagonal) or seeded Voronoi growth followed
   by majority smoothing.  The number of groups is clamped to the cell count,
   every requested group is made non-empty, and group labels are shuffled so
   colour assignment is not positional.
6. Choose the tile variant per occupied cell.  Interior cells use variant 0
   (full square).  A cell with exactly two adjacent missing orthogonal
   neighbours uses the triangle whose empty half faces that corner: variant 1
   empties the north-west half, 2 north-east, 3 south-east, 4 south-west.
   Other boundary cells remain full squares, matching how original levels use
   triangles mainly on diagonal corners.
7. Choose an original CEP background setup and original XMI member at random
   from the unique values in `OriginalLevelData`; generated levels never use
   enhanced assets.  Score is `max(200, round(cells×40/50)×50)`, speed is
   0..2, spacing is 40 or 80, and belt is 0.
8. Sort cells by group, then row, then column.  The output is deterministic:
   the same seed/fill/groups tuple always produces the same cells, background
   and music.

Consumers:

- **Editor:** **Create Level** opens a modal with fill percent (5–85), groups
  (1–6), a seed display and **New seed**.  **Create** makes the level editable;
  the normal **Save As** path writes it under `enhance/levels/`.
- **F12 console:** `goto random [fill] [groups]` generates a level, appends it
  to the in-memory custom-level catalog, and starts it.  Both arguments are
  optional and independently randomized.  The generated level is not written
  to disk; use the editor to save it if it should persist.  `levels` lists it
  with the next custom ordinal.
- **C ABI:** ABI 4 adds `origamo_generate_level` (pure seeded generation) and
  `origamo_resources_create_generated` (113 original levels plus one generated
  level at ordinal 113).  `origamo_resources_level_count` reports 114 for that
  resource set.
- **Python:** `origamo_ai.generate_level(seed, fill_percent, groups)` returns
  the cells, background, music and score; `Resources.create_generated(...)`
  builds a resource set whose generated level is ordinal
  `level_count()-1`.

AI stack tests: `python -m pytest python/ai/tests` (deselect the known Windows
file-lock flake; see README-DETAILED-AI.md §9).

## Important invariants

- Never invent mechanics or presentation behavior without original evidence.
- Keep application/game logic shared across Windows and Linux.
- Keep gameplay coordinates and indexed rendering at 640×400.
- Preserve gameplay RNG independence from enhancement/background RNG.
- Keep every resource under `enhance/` optional and failure-safe.
- Preserve original resources, XMI/SBFM/Nuked OPL music, and save formats.
- Preserve explicit `set_music()` versus `start_music()` semantics.
- Keep GL resource destruction before host context destruction.
- Do not fix one host by regressing the other.
- Prefer narrow changes, run relevant tests/builds, and inspect the final diff.
- Agents never commit; the user commits manually.
- The AI stack may not modify gameplay mechanics or export validity/snapshot
  APIs beyond the established C ABI (see below and README-DETAILED-AI.md).

## Known limitations and open work

- Fidelity validation is incomplete across the full level catalog and uncommon
  navigation/story/persistence paths. Use the focused reverse notes and gather
  DOS evidence before changing uncertain behavior.
- Windows is the longer-tested behavioral reference. Linux uses the same shared
  logic but has had less interactive coverage across desktop, GL driver, and
  audio-device combinations.
- Enhanced JPG/MP4 and translations are intentionally optional; deployments
  without them exercise only original rendering and English text.
- Developer diagnostics and standalone validation tools are engineering aids,
  not a polished public tool interface.
- Generated levels are algorithmic template silhouettes, not authored pictures.
  High fill (`>70 %`) becomes increasingly solid, and narrow shapes with many
  groups can be dominated by group bands; regenerate or edit them in the level
  editor when a specific look is required.

When an issue is specific, search `cpp/reverse/` by subsystem before starting
new reverse work. Keep new detailed findings there rather than expanding this
handoff into a research archive.

## Diagnostics

The shared parser in `app_options.*` is authoritative. Common options include:

- determinism/timing: `--seed`, `--tick-hz`
- gameplay traces: `--trace-actions`, `--trace-accept`, `--trace-state`,
  `--trace-loss`, `--watch-record`
- rendering: `--trace-palette`, `--freeze-palette`, `--trace-dump`,
  `--trace-background`, `--trace-performance`, `--colorkey`
- audio: `--trace-audio`, `--trace-music`, `--no-sound`, `--no-music`
- inspection: `--dump-state`, `--screenshot`
- AI preview: `--ai-python`, `--ai-device`, `--ai-models`, `--ai-bridge`,
  `--ai-host`, `--no-ai-bridge-autostart`

## Starting a new task

1. Synchronize `main` and confirm a clean tree.
2. Read this reference, then inspect the current source for the affected area;
   for anything AI-related read `README-DETAILED-AI.md` §1–§4 first.
3. Read the focused `cpp/reverse/` notes and original evidence.
4. Make the smallest correct cross-platform change.
5. Run the relevant portable tests and native build(s).
6. Inspect `git diff --check`, the diff, and generated-file status.
7. Report changed files and verification; the user commits manually.

## Headless simulator

`cpp/simulator/` contains the deterministic CPU-only simulator foundation.
`SimulationResources` is immutable and shared; each `SimulationInstance` owns
isolated compact mutable state, structured public/diagnostic observations,
tick-stamped replay, truncation, and concurrent execution without a global
lock. `cpp/game/puzzle_runtime.*` is the single authoritative mutable gameplay
engine for both `PuzzleGame` and the simulator: spawning, collision/pickup,
conveyor movement, rotation, placement, DUMP/reinsertion, group retirement, and
win/loss transitions live there. `PuzzleGame` only translates transitions to
presentation/audio/application outcomes. Build and test with
`make -C cpp/simulator` and `make -C cpp/simulator test`; the genuine winning
fixture is `cpp/simulator/fixtures/level0_seed5.replay` (engine-correctness
only — never a policy-training target). Read the simulator README before
changing puzzle lifecycle code. `SimulationBatch` adds stable-ID selective
reset, compact caller-owned observations, terminal A/B results, and a
persistent statically partitioned worker pool. `origamo_sim_benchmark` and
`origamo_sim_stress` provide console summaries plus JSONL logs for user-run
local measurement; normal build/test targets do not execute heavy workloads.
A generated level can be appended before sharing the resource set; the first
generated level uses ordinal 113.  Deliberate absence: there is **no state snapshot/restore export** — only
reset-from-seed plus action replay reconstruct a state (this bounds any
planning/search design on the Python side; see README-DETAILED-AI.md §8–§9).

## Python simulator bridge

`cpp/simulator/native_api.*` is the versioned stable C ABI over
`SimulationBatch`; it exports opaque resource/batch handles and packed,
fixed-width bulk records without exposing C++ types or exceptions.  ABI 4
adds the generated-level functions described above; the semantic action
layout from ABI 3 is unchanged. `python/ai/origamo_ai` is a thin Python 3.10+
ctypes/NumPy package. Build with
`make -C cpp/simulator native`, install with `python -m pip install -e python/ai`,
and test with `python -m pytest python/ai/tests`. Python owns and reuses
observation arrays, while all gameplay and worker parallelism remain in native
`PuzzleRuntime`/`SimulationBatch`. Read README-DETAILED-AI.md §8 (privacy
boundary) before changing ABI layouts, action timing, observation privacy, or
ownership.

## Developer console AI preview

The developer console can watch a trained checkpoint play any level without
giving the shipping game a build-time dependency on Python, a model, or a
library; on Windows it can launch the local Python bridge on demand. F12
commands:

```text
levels                  # list level ordinals and titles (0-based, AI-stack numbering)
list ai                 # model directories under the configured models root (any depth with config.json)
goto random [fill] [groups]  # generate and run a level; both parameters optional
goto <level> ai <name>  # start <level> with the named model playing
goto <level> ai <name> <seed> <difficulty>   # replay an archived win scenario
goto <level>            # unchanged: normal hands-off preview
```

`goto random` without arguments randomizes both fill and groups.  Its generated
level is appended in memory to the custom-level catalog; it is visible to
`levels` for the rest of the process but is not saved to disk.

`<level>` matches a title (case-insensitive) or the plain 0-based ordinal the
whole AI stack uses. `<name>` accepts an exact relative path, unique relative
suffix, or unique leaf name (e.g. `A4-v4-rejh-fix`). Seed+difficulty pin the
exact archived scenario (RNG state + level definition); the policy still
samples, so a live win is evidence and a live loss is not disproof.
`python wins.py --model-dir …` writes the exact commands per model into
`info/wins.txt`. The console supports Ctrl+V paste and 20-entry history
(`original_files/console.log`, safe to delete).

Mechanics: `AiDriver` (`cpp/game/ai_driver.*`) owns the tick state machine;
`AiBridgeClient` (`cpp/game/ai_bridge.*`) is a loopback TCP client to
`127.0.0.1:8752` (options `--ai-bridge/--ai-host/--ai-device/--ai-python/
--ai-models/--no-ai-bridge-autostart`). The game streams a snapshot of its own
visible `PuzzleRuntime` state each option; the Python bridge reconstructs the
learning observation/option history field-for-field (locked by
`tests/test_bridge.py`), scores candidates with the model's recorded selection
rule, and returns the option. All AI logic stays in Python; the game never
loads models or parses model files. Autostart (Windows): on connect failure the
game launches `python -m origamo_ai.bridge` with the models root, prefers an
interpreter already containing numpy+torch over MSYS2/Store aliases, retries
from the frame loop (30 s), shows `starting bridge`/`waiting for bridge`, and
kills a bridge it started at exit. Preview is inspection-only: the chosen
option replays through the normal `left_click`/`right_click` path, one
primitive per gameplay tick; nothing is counted or saved.

The separate plain technical window (Win32, `win32_ai_dev_window.*`; other
hosts fall back to the indexed HUD overlay) shows puzzle/difficulty, start and
live RNG seed, ticks, DUMP count, model name/parameters (bridge `READY`+`PARAM`
block), decision/primitive counters, last decision/outcome, and offers
pause/step/speed/Copy-info; a new window per preview, closed only by the
developer. Space pauses, `.` single-steps, `+`/`-` change wall-clock pace only
(the simulated tick sequence is untouched, so the policy sees its training
distribution).

## Archived-superseded documents

Earlier per-area handoff sections for the Python AI package (PPO tasks 5B–5D.1,
AI007 tasks 6–7, session/preview tool docs) were consolidated into
`README-DETAILED-AI.md`; original documents archived under `.tmp/` (historical
only — do not follow their recipes).
