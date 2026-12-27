# Game sources and developer targets

The current project overview and native build instructions are in
[`../../README.md`](../../README.md). Architecture, fidelity rules, diagnostics,
and the reverse-engineering evidence map are in
[`../../README-DETAILED.md`](../../README-DETAILED.md).

This directory contains the shared application/game implementation and both
native platform hosts:

- `win32_main.cpp`, `windows_audio.*`, `Makefile.win`
- `linux_main.cpp`, `linux_audio.*`, `Makefile.linux`
- `AppController` -> `GameSession` -> `PuzzleSession` shared runtime

Portable developer targets are defined in `Makefile`:

```sh
make core_test && ./core_test
make                         # standard portable validation binaries
make background_image_test
make background_video_test  # runtime requires a video path
```

Additional focused tools include `levelcheck`, `framecheck`, `shoecheck`,
`shoe_reference`, `origamo_tools`, and `make_translation_font`. Run a tool
without arguments or inspect its small source file for its current usage.
Do not commit generated executables, screenshots, extracted resources, or other
validation artifacts.

`origamo_tools.exe extract_tiles <png_file>` writes one transparent RGBA
contact sheet containing the 28 gameplay piece images, 30 group outlines, and
5 completed-group crystal images in three deterministic rows. The command uses
the same original CEP resources, palette, piece ordering, and purple-piece
override as `PuzzleGame`.

On Windows, `origamo_tools.exe sound_check [output_log]` runs an approximately
two-minute diagnostic against the production `WindowsAudio`/`PlaySoundA` path.
It exercises every original SND effect, repeated and alternating playback,
explicit stops, rapid switching, gameplay-like sequences, stress switching,
and idle restarts. Progress is printed to the console; detailed stop/start/total
latency distributions and slow-operation records go to `sound_check.log` by
default. The tool locates `gamedata` beside the executable, with source-tree
fallbacks for developer builds.
