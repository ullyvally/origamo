# Subsystem map (analysis only)

## Glue/resource manager — probable

**Evidence:** executable strings `GLUETABLE`, `gl00*.*`, `Initializing`, `Loading: %s`, and errors for finding, loading, and seeking within `gl00` files; all 27 `GL00_*` files share the directory envelope documented in `files.md`. The executable also embeds PKWARE DCL 1.03 attribution.

**Supported behavior:** discover multiple glue archives; locate members by 12-byte names; seek to recorded offsets; load recorded extents; report failures. The responsible function is **UNKNOWN** because Ghidra merges/breaks the relevant runtime region. The payload decompression framing is also **UNKNOWN**.

## Raster/video — confirmed

The program uses indexed VGA-style rendering. `FUN_1a94_258e` installs a surface’s pixel base, row table and clip bounds. `FUN_1a94_2714`, `2740`, `2768`, and `2795` read, write, or XOR indexed pixels. `FUN_1a94_2683/26b3/26dd` access DAC ports `3c7h/3c8h/3c9h` for RGB triplets; values of `3fh` in application palette scratch confirm six-bit channel maxima. `FUN_25c4_0003` queries BIOS video and VGA registers, and `FUN_2420_0002` dispatches adapter-specific operations.

`.CEP` members are passed through image/resource and drawing paths, but their complete on-disk decoder is not safely separable. Screen size, every `.CEP` header field, transparency, and compression algorithm are therefore **UNKNOWN**.

## Input/UI — probable to confirmed

Mouse coordinates are globals `9b1c/9b1e`; bit 0 of `ada6` gates clicks. `FUN_13c9_00f8` maps cursor position into direction bits, while `FUN_13c9_284a` tests rectangular hotspots and follows room exits. `FUN_1a94_2451` supplies mouse-button state. `FUN_1a94_2501` supplies keyboard codes; `1bh` exits loops. UI strings prove screens for play-mode choice, player name entry, saved-game choice, level selection, score/lives display, and confirmations. The exact key mapping and widget library API remain **UNKNOWN**.

## Room/navigation and puzzle dispatch — confirmed/probable

`FUN_13c9_284a` is a room-navigation loop over 16-byte records. Four links select adjacent rooms. Field `+0e` selects normal traversal, puzzle-like dispatch via `FUN_13c9_1fda`, terminal `-1`, or event dispatch via `FUN_13c9_11ec`. Strings and member names demonstrate many named puzzles and story sequences. This does **not** establish a universal board rule or level encoding; those are **UNKNOWN**.

## Modes, players, scores, and persistence — probable

Strings explicitly list `Basic`, `Master`, `Adventure`, and `Random`, plus three standard difficulty choices, score, lives, tries, average/top times, player creation, and saved games. Mode global `9b70` selects parallel arrays; value 2 has adventure-only life/progression paths. `SAVE.DAT` is named by the executable. Record layout, checksums, maximum players, and exact score formula are **UNKNOWN**.

## Audio — probable

The resource set contains `.SND` samples and `.XMI` music. Executable strings name those members plus `DIGPAK.COM`, `MIDPAK.COM`, and `MIDPAK.ADV`; glue archives contain several driver alternatives. `FUN_191d_000e` is called as a periodic service in UI/game loops, but its audio role is not proven, so it remains unnamed. Device probing, mixing format, priorities, and timing are **UNKNOWN**.

## Timing — confirmed

The base timer programs PIT channel 0 mode 3 with divisor `26d7h`, producing
120.0022126 Hz, and chains BIOS timing every sixth interrupt. The later
`FUN_1a94_22aa` wrapper and the saved handler both increment
`DS:5416:5414`, so gameplay's wait target 5 completes after three physical PIT
interrupts: 40.0007375 updates/second. Timer-like global `ada0` drives
alternating cursor/UI phases in `FUN_13c9_00f8`.

## Fonts/text — probable

Two standalone filename literals (`ntopaz11.fnp`, `diamon12.fnt`) and many format strings support a text subsystem. Their glyph maps and metrics are **UNKNOWN**; extension-based interpretations are not promoted to confirmed formats.

## Memory/runtime/overlay layer — confirmed existence, unknown boundaries

The MZ entry stub writes relocation/runtime state and returns. The executable contains Microsoft 1992 run-time-library attribution. `FUN_2465_000c` is demonstrably a bad Ghidra amalgamation (overlap/bad-instruction warnings), while numerous indirect far calls suggest runtime/driver dispatch. A conventional source-level `main` cannot be identified from this export.

## Task 2 refinement: confirmed resource layers

The resource pipeline is now separable into four evidenced layers:

1. `FUN_1ed7_00c6/0342/054a/077c` discover archives, index 22-byte memory records, locate a normalized 12-byte name, and stream stored bytes.
2. `FUN_1d53_02d0` consumes a four-byte expanded-size prefix and invokes PKWARE expansion through `FUN_2306_0d05`/`2306:0cac`.
3. `FUN_16cc_0100` exposes expanded CEP bundles; `FUN_1f9b_0162/02ea` resolve 8-byte internal names to embedded image pointers.
4. `FUN_1a94_070a/0a5e/0c3d` families draw embedded images, while `FUN_1a94_258e` and pixel primitives operate on allocated intermediate surfaces.

All 397 `GL00_CEP.*` members and the three CEP members in `GL00_CTR/PSW/PUZ` validate as DCL-framed. The 12 `.SND` members and `DOG.ITM` are raw exceptions. Complete CEP stream packet grammar remains **UNKNOWN**.

## Task 3 refinement: CEP rendering and palettes

The `FUN_1a94_0c3d` stream grammar is now confirmed and implemented only in the diagnostic `cpp/tools/cepview`. Separate assembly paths establish `FUN_1a94_0a5e` as raw opaque and `FUN_1a94_070a` as raw color-keyed rendering. Selection is an explicit caller/wrapper choice, not a branch on proven CEP metadata.

A bulk strict pass confirms all 677 embedded images in all 400 supplied CEP bundles use the recovered RLE grammar with no overrun or trailing bytes. All ten `GL00_PAL.000` members expand to 768 RGB bytes in the six-bit range `0..63`, matching the `count*3` VGA DAC writers. Image-to-palette association remains UNKNOWN; the diagnostic requires the user to name a palette and writes PPM rather than implementing a game display loop.

## Task 4 front-end composition

The recovered front-end compositor `FUN_16e5_0000` assembles a full 640x400
frame from four independently loaded 640x100 CEP bands. For the title, runtime
archive offsets prove `ETITLE.PAL` is loaded before `TITLE0.CEP`..
`TITLE3.CEP`. `cpp/tools/screenview/` reproduces only this evidenced static
composition. The subsequent palette fade/intensity path remains **UNKNOWN**.

## Task 5 play-mode front end

`FUN_10af_1446` is the interactive `SELN` front-end state. It composes the
four-band 640x400 background, loads `SELSCRN.PAL`, overlays images from
`BUTTONS.CEP`, and updates DS:`9b70` modulo four. The options are original CEP
bitmaps, not reconstructed font text. Static input effects and hit rectangles
are documented in `play-mode-screen.md`; physical forward/reverse mouse-button
mapping remains UNKNOWN, so no interactive replacement was fabricated.

## Task 5.1 completed front-end paths

The presentation subsystem is now ordered QQP -> title -> GAME DESIGNED BY ->
SELN menu. The input subsystem's INT 33h status maps bit 0 to left and bit 1 to
right; the menu latches a press until release. The persistence subset comprises
a 32-bit player count, 19-byte name slots, a fixed 1130-byte block, and 400 bytes
of per-mode ranking/state entries. PLAY invokes HISCORE for non-Random modes and
then mode-specific stored-state selection. NEW uses a 17-character combined-name
editor and explicit Y/N creation/reset prompts. Unresolved gameplay mechanics
were not investigated.

## Task 6 navigation and gameplay-data boundary

Gameplay navigation uses persistent 16-byte graph records. Four word fields are
nonzero record links, `+0a` supplies an ordinal to a neighboring-choice dialog,
and `+0e` selects special modal behavior. `FUN_13c9_1fda` is now disproven as a
puzzle dispatcher; general `+0e` actions route through `FUN_13c9_11ec` for eight
confirmed numeric values. `.ITM` assets form count + 12-byte-record tables, but
their puzzle binding is still UNKNOWN. No puzzle rules or replacement gameplay
were implemented.

## ITM-driven common level engine (Task 7)

`FUN_1723_1214` generates a level-specific `.itm` name from `DS:075a`, loads
it through `FUN_188f_0350`, resolves per-record CEP images with
`FUN_1000_0466`, and enters `FUN_12dc_09d4`. This is now a confirmed common
gameplay resource/interaction subsystem, not a per-puzzle dispatcher. Its level-name, display-name, and music tables are now recovered. Record-field semantics and the case-specific completion predicate remain UNKNOWN.
