# Origamo

Origamo is a native C++ port and reverse-engineering project for the original DOS
puzzle game. It uses the original game data, preserves the 640×400 indexed game
model, and ships native Windows and Linux hosts. A parallel research track (in
Python) trains an AI to learn the game from scratch through the authentic
headless simulator; the port's developer console can then watch the best
trained model play any level live. The research track runs autonomously
(agent-as-user; `README-DETAILED-AI.md` §2.10); ask for a manual inspection at
any point to pause it.

## Requirements and original data

The required original resources are not distributed with this repository.
Place your own copy in `original_files/` and pass that directory to the
executable when running from the source tree.

`original_files/enhance/` contains optional enhanced JPG/MP4 backgrounds and
Spanish/Russian localization resources. The game is fully playable without it.

## Build on Windows

The supported Windows environment is an MSYS2 MinGW64 shell. Install the MinGW
C++ toolchain, make/pkg-config, FFmpeg, libjpeg, libpng, and zlib development
packages. A typical MSYS2 setup uses packages such as:

```sh
pacman -S --needed make mingw-w64-x86_64-toolchain \
  mingw-w64-x86_64-pkgconf mingw-w64-x86_64-ffmpeg \
  mingw-w64-x86_64-libjpeg-turbo mingw-w64-x86_64-libpng \
  mingw-w64-x86_64-zlib
```

Build from the MinGW64 shell:

```sh
cd cpp/game
make -f Makefile.win
```

This produces `origamo_puzzle.exe`.

## Build on Linux

Required libraries are SDL2, OpenGL, FFmpeg (`libavformat`, `libavcodec`,
`libavutil`, `swscale`), libjpeg, libpng, and zlib. On Debian/Ubuntu:

```sh
sudo apt update
sudo apt install build-essential pkg-config libsdl2-dev libgl1-mesa-dev \
  libavformat-dev libavcodec-dev libavutil-dev libswscale-dev \
  libjpeg-dev libpng-dev zlib1g-dev
```

Build with:

```sh
cd cpp/game
make -f Makefile.linux
```

This produces `origamo_puzzle`.

## Run

From `cpp/game` in the source tree:

```sh
# Windows/MSYS2
./origamo_puzzle.exe ../../original_files

# Linux
./origamo_puzzle ../../original_files
```

Without an explicit data directory, the application looks for a `gamedata`
directory beside the executable.

## Level editor

A standalone cross-platform level editor lives in `cpp/level_editor/`. It loads
original in-game levels or the txt levels under `original_files/enhance/levels/`,
draws with the original sprite tiles, selects original CEP or enhanced JPG/PNG
backgrounds and original or enhanced music, and saves the new `name=value` txt
format to `original_files/enhance/levels/` without overwriting the loaded
source. **Create Level** generates a complete level from a seed, fill percent
and group count, using random original background/music selections. The game's
`custom_level.cpp` loads the new format from that directory.
Enhanced music is listed recursively from `original_files/enhance/music/`;
`.mid`/`.midi` selections play through the game's existing SBFM/OPL synth on
both platforms. Original game levels are read-only; use **Save As** to create a
copy under `enhance/`. The Fill tool changes the group of existing tiles without
adding or removing them. The editor is a separate build target from the game.

On Windows it additionally needs the MSYS2 `SDL2` package
(`mingw-w64-x86_64-SDL2`); Linux already needs SDL2 for the game. Build and run:

```sh
cd cpp/level_editor
make
./origamo_level_editor.exe ../../original_files   # Linux: ./origamo_level_editor
```

See `cpp/level_editor/README.md` for controls, the file format, and headless
load/save/screenshot modes.

## Tests

Portable core validation:

```sh
cd cpp/game
make core_test
./core_test
```

Running `make` builds the standard portable validation programs.

## Watching the AI play (optional)

Press F12 in-game for the developer console. With a trained model present under
`python/ai/models/` (and Python + NumPy/PyTorch installed, or on Windows where
the game auto-starts the bridge), you can let it play:

```text
list ai                                  # available models
goto You ai _grail_r11c                   # balanced gate-passing model
```

Details: `README-DETAILED-AI.md` (current model, current HBAC roadmap, replay commands)
and `README-DETAILED.md` (preview integration).

## Documentation

- `README.md` — this file: build and run (human-facing).
- `README-DETAILED.md` — engine/port technical reference: architecture,
  invariants, builds/tests, diagnostics, simulator, F12 AI preview (mostly
  C++; primary reference for engine work).
- `README-DETAILED-AI.md` — the AI learning stack in full: mission, binding
  rules, current state, complete stage history with measured verdicts,
  architecture, tools, forward plan. **Read this first for any AI work.**
- `cpp/reverse/` — focused reverse-engineering evidence per subsystem.
- `.tmp/` — archived superseded documents (history only, local, gitignored).
