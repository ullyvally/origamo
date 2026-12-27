# Render and click performance diagnostics

## Build modes

The Windows Makefile provides three game builds:

- `origamo_puzzle.exe`: normal optimized `-O2` GUI release;
- `origamo_puzzle_debug.exe`: console-friendly `-O0 -g` debug build;
- `origamo_puzzle_profile.exe`: console-friendly `-O2 -g` profiling build.

The reported hitch also occurs in the optimized release, so debug optimization
level is not assumed to be its cause. Use the profile build for measurements:

```text
origamo_puzzle_profile.exe ../../original_files --seed 1 --trace-performance
```

`--trace-performance` is independent of every other trace switch. It uses
`std::chrono::steady_clock`, retains bounded recent frame history, emits status
approximately once per second, and otherwise prints only completed clicks,
detected hitches, and the end-of-puzzle summary.

## Frame pipelines

The legacy pipeline is message pumping, gameplay update, `PuzzleGame::render`,
indexed-to-RGBA palette conversion, 640x400 texture upload, fixed-function
OpenGL quad drawing, `SwapBuffers`, then the existing 1 ms sleep. Diagnostics
separate rendering, palette conversion, texture upload, draw, and swap time;
the deliberate sleep is not charged to rendering.

The enhanced pipeline adds `BackgroundVideo::advance`, semantic base and
foreground layer generation, base/foreground palette conversion, base upload,
native-resolution video upload only when its serial changes, foreground upload,
three OpenGL draws, and `SwapBuffers`. Layer generation, both conversions,
video upload, and decoder-queue advance are reported separately.

A presented frame ends after `SwapBuffers`. The tracer reports instantaneous
FPS, an approximately one-second rolling FPS, session average FPS, worst frame,
and minimum instantaneous FPS. An absolute hitch is at least 20 ms. A relative
hitch is at least three times the median of the bounded recent frame window;
either detector produces a hitch line and the summary counts both policies.

## Click pipeline

A gameplay click is timed from entry to `WM_LBUTTONDOWN`, through physical to
logical conversion, `PuzzleGame::left_click`, mouse-state update, pickup or
placement lookup, old-state copying, action evaluation, post-action group work,
synchronous sound callbacks, WndProc return, and the first subsequent completed
presentation. That final duration is `click-to-present`.

Clicks are classified as pickup, accepted placement, rejected placement, dump,
dialog, or other. Accepted placements carry group/global completion flags.
Reports include dynamic-draw size/capacity before and after the action so an
intermittent vector reallocation can be correlated rather than guessed. Blit
count, examined source pixels, and aggregate blit time are recorded without
timing individual pixels. `WindowsAudio::play` records the synchronous stop and
start calls under the encompassing audio-play duration.

Hitches correlate with clicks beginning in the preceding 100 ms and include
accounted and approximate unaccounted time. The final summary provides click
category counts and maxima, action/post/sound/audio maxima, renderer averages
and maxima, `SwapBuffers`, enhanced layers, conversions, video upload, and
`BackgroundVideo::advance`.

## Diagnosis status

This environment cannot build or interact with the Windows GUI, so it cannot
produce honest release/debug/profile, sound/no-sound, music/no-music, or
MP4/no-MP4 measurements. No speculative optimization was applied.

Current classifications pending a user profile capture are:

- **CONFIRMED ROOT CAUSE:** none yet;
- **CONFIRMED CONTRIBUTOR:** none yet;
- **NOT SIGNIFICANT:** none yet;
- **UNRESOLVED:** synchronous `PlaySoundA`, action/post-action allocation,
  dynamic-draw growth, CPU rendering/conversion, OpenGL uploads,
  `SwapBuffers`, decoder mutex interaction, and OS scheduling.

Run the command above first, then repeat with `--no-sound`, `--no-music`, and
with the matching MP4 absent/present. Those controlled reports provide the
evidence needed before changing runtime behavior.
