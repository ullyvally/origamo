# Origamo Level Editor

Standalone cross-platform (Windows/Linux) level editor for Origamo. It is a
separate executable from the game and reuses the game's original resource
loaders. It loads original in-game levels or the optional txt levels under
`original_files/enhance/levels/`, draws with the original outline sprites over
the original CEP backgrounds (or enhanced JPG/PNG backgrounds), and saves an
editor txt level without overwriting the loaded source.

## Build

Requirements are the same original data plus SDL2, libjpeg and libpng
development packages.

Windows (MSYS2 MinGW64):

```sh
pacman -S --needed make mingw-w64-x86_64-toolchain \
  mingw-w64-x86_64-pkgconf mingw-w64-x86_64-SDL2 \
  mingw-w64-x86_64-libjpeg-turbo mingw-w64-x86_64-libpng \
  mingw-w64-x86_64-zlib
cd cpp/level_editor
make
```

Linux (Debian/Ubuntu):

```sh
sudo apt install build-essential pkg-config libsdl2-dev \
  libjpeg-dev libpng-dev zlib1g-dev
cd cpp/level_editor
make
```

This produces `origamo_level_editor.exe` on Windows and
`origamo_level_editor` on Linux. The editor has its own Makefile; it is not
part of the `cpp/game` targets.

## Run

From `cpp/level_editor` in the source tree:

```sh
./origamo_level_editor.exe ../../original_files
# Linux
./origamo_level_editor ../../original_files
```

With no data-root argument the editor searches `gamedata` beside the
executable, then `original_files` in the source tree.

Useful non-GUI modes:

```sh
# list original levels, enhanced files, backgrounds and music
./origamo_level_editor.exe ../../original_files --list-levels

# convert/load a level and save the editor format without opening a window
./origamo_level_editor.exe ../../original_files \
  --load-original 14 --save ../../original_files/enhance/levels/shoe-edited.txt
./origamo_level_editor.exe ../../original_files \
  --load-file ../../original_files/enhance/levels/accessibility.txt \
  --save ../../original_files/enhance/levels/accessibility-edited.txt

# render one UI frame for inspection
./origamo_level_editor.exe ../../original_files --screenshot editor.png
```

## Controls

- **Left click** on the canvas: draw the selected tile.
- **Right click**: remove the tile under the cursor.
- **Fill tool** + left click/drag: recolor existing tiles under the cursor to
  the selected group. It never creates or removes cells; variant and position
  are unchanged.
- **Erase tool** + left click/drag: remove tiles.
- **Create Level** opens a generator menu: choose fill percent (5–85), group
  count (1–6) and seed.  The generated level uses the original background and
  music lists chosen at random from the data files.
- **D / 1** draw tool, **F / 3** fill tool, **E / 2** erase tool.
- **G** toggle the tile grid; **C** toggle group-colour overlay.
- **Ctrl+Z / Ctrl+Y** undo/redo tile edits.
- **Ctrl+S** save when the level has an enhanced save target; otherwise it
  opens Save As. **F1** help.
- In the name/path fields, **Left/Right/Home/End** move the caret and
  **Backspace/Delete** edit around it.
- Mouse wheel scrolls the level/background/music lists.

The sidebar selects:

- group 1-6 and tile variant 1-5 (the original `OUTLINES.CEP` set),
- original CEP background setup or enhanced background image,
- original XMI music or enhanced audio/MIDI file (when present; the
  `enhance/music` tree is scanned recursively),
- speed 0 (slow), 1 (normal), 2 (fast),
- score, belt and spacing values.

The canvas shows only the level scenery and puzzle cells. It deliberately does
not load or draw the game's `BORDER0..3` frame, right information panel, or
conveyor. The canvas grid is 32x32 logical pixels anchored at `14,10`, matching
the original game's cells and the existing generated custom levels.

## Level generation

**Create Level** builds a complete level from scratch instead of loading one.
The generator uses a seeded symmetric template library (heart, star, diamond,
arrow, letters, face, house, tree, key, wave, ring/frame and abstract shapes),
fits the chosen template to the requested fill percentage, partitions the
silhouette into contiguous colour groups, and chooses square or triangle tile
variants from local cell occupancy.  Music and background are selected at
random from the original data files.  The seed is shown in the dialog so a
generated result can be reproduced; **Save As** writes it like any other level.

## Saved format

Files are plain UTF-8/ASCII txt with one `name=value` field per line. Comments
start with `#`. The editor writes this format:

```text
# Origamo level editor file
format=origamo-level
version=1
name=Accessibility
source=enhanced:enhance/levels/accessibility.txt
background=original:buddha2
background_rect=14,9,448,288
music=original:ORIGAM4.XMI
score=1500
belt=0
speed=0
spacing=80
grid=32
grid_origin=14,10
# cells: group,variant,x,y (logical 640x400 pixels)
cell=0,0,206,10
cell=0,0,238,10
```

Fields:

- `name` — display title.
- `source` — provenance (`original:<ordinal>`, `enhanced:<path>`, `file:<name>`).
- `background` — `original:<CEP setup basename>`, `enhanced:<data-root-relative
  image path>`, or `none`.
- `background_rect` — target rectangle for the level scenery (logical pixels).
- `music` — `original:<XMI member>`, `enhanced:<data-root-relative audio path>`,
  or `none`.
- `score`, `belt`, `speed` (0..2), `spacing` (base TUNE value; the game
  clamps the effective runtime value to 10..60).
- `grid`, `grid_origin` — editor grid, default `32` and `14,10`.
- `cell=group,variant,x,y` — one target outline cell. `group` 0..5, `variant`
  0..4, `x`/`y` logical top-left of the outline.

The loader also accepts the older generator format
(`cell <group> <variant> <hx> <hy>`, with `background=<setup>` and
`music=<XMI>`); it converts on save. Unknown `name=value` fields are preserved.

`enhance/levels/` is the only directory the game scans for custom levels.
New levels save to `original_files/enhance/levels/<name>.txt`. Loading an
existing file from that directory saves to a sibling `<stem>-edited.txt` by
default, so the loaded source is not overwritten. Re-saving an existing
`*-edited.txt` updates that file. The game's `custom_level.cpp` loads both the
legacy generator format and this editor format from `enhance/levels/`.

Original game data and files outside `enhance/` are read-only. When an original
game level is opened, **Save** is disabled and **Save As** is the only save
action. Every save path is checked and must resolve inside the data root's
`enhance/` tree; otherwise the save is rejected. This applies to `--save` too.

## Scope of this first version

- Loads the playable original levels 0..112 and enhanced/editor txt levels.
  (The embedded table has six trailing placeholder entries with no ITM art.)
- Loads original sprite tiles, original CEP backgrounds, enhanced JPG/PNG
  backgrounds, and lists original/enhanced music. Music is saved as a
  selection; this version does not play audio.
- Enhanced music is listed recursively from `enhance/music` (plus the optional
  `enhance/audio`, `enhance/sound`, and `enhance/sounds` directories) so nested
  MIDI packs are selectable. The game plays `.mid`/`.midi` selections through
  its existing SBFM/OPL synthesizer on Windows and Linux; other listed audio
  formats are saved but play silently until an external decoder exists.
- Saves the editor txt format. The game's `custom_level.cpp` now loads it from
  `enhance/levels/`; explicit enhanced JPG/MP4 backgrounds are used by the
  runtime. `background=none` keeps the indexed CEP fallback for the game's
  base/foreground layers.
- MP4 backgrounds are listed but cannot be previewed without video decoding in
  the editor.
