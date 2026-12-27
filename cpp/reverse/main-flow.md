# Reconstructed main flow (analysis only)

## 1. DOS load and entry

The MZ header specifies header size `018dh` paragraphs, initial `SS:SP=20ab:1f40`, and entry `CS:IP=1c5f:0003`. Ghidra rebases the entry as `2c5f:0003`. Its recovered body writes `4b50h` to offset `005c`, stores relocation-derived words at `3000:29ec/29ee`, and returns.

**What follows:** **UNKNOWN.** No trustworthy call from this stub to a CRT startup or application `main` is recovered. The executable contains “MS Run-Time Library - Copyright (c) 1992, Microsoft Corp”, but that string alone cannot identify the startup function. `FUN_2465_000c` contains extensive runtime-looking code but has overlapping-instruction and invalid-control-flow warnings, so treating it as `main` would be fabrication.

## 2. Initialization supported independently

Ordering between these items is **UNKNOWN**, but their existence is supported:

1. **Video detection/setup:** `FUN_25c4_0003` uses BIOS INT `10h` and VGA sequencer/CRTC registers; `FUN_2420_0002` dispatches by detected adapter/mode. `FUN_1a94_2bb4` sets/restores a BIOS mode and specially handles mode `13h`.
2. **Timer installation:** `FUN_1a94_2284` saves the INT 8 vector and programs PIT channel 0; `FUN_1a94_22aa` installs handler `1a94:219c`.
3. **Resource discovery:** embedded `GLUETABLE`/`gl00*.*` strings and glue diagnostics support enumerating archives and constructing a lookup. Which routine and exact point are **UNKNOWN**.
4. **Graphics state:** a default surface at `5698:569a` is repeatedly selected with `FUN_1a94_258e`; palette buffers are read/written through VGA DAC helpers.
5. **Audio drivers:** embedded DIGPAK/MIDPAK names and `.SND`/`.XMI` members prove audio assets and driver selection. Initialization order and functions are **UNKNOWN**.

## 3. Front-end/menu flow

Executable strings establish these front-end states:

* a `CHOOSE PLAY MODE` screen with Basic, Master, Adventure, Random;
* Standard, Easy (25% score penalty), and Expert (25% score bonus);
* player-name entry and optional player creation;
* saved-game selection;
* random starting-level entry;
* high-score/statistics views.

The exact top-level loop function, transition order, defaults, and cancellation behavior are **UNKNOWN**. These strings are evidence of features, not enough evidence to invent a state machine.

## 4. Gameplay/navigation loop: `FUN_13c9_284a`

This is the best-supported application loop:

1. Set loop flags (`6d4e`, `843c`) and handle a mode-2 zero-counter early exit.
2. Interpret pending result `84b0`; update completion state in the selected 16-byte room record.
3. Fade/set display state (`FUN_1e83_008e`, `FUN_16cc_000c`), allocate/capture a graphics object (`FUN_16cc_009c`), restore current room (`FUN_13c9_2812`), and prepare it (`FUN_13c9_1880`).
4. If the room’s event field is `1` or `42h`, call `FUN_13c9_1fda`. Positive returns are stored at `1dc8` and `075a`; `0` and `-99` take other paths whose semantic result is **UNKNOWN**.
5. Enter nested input loops:
   * call `FUN_191d_000e` (periodic service, exact role UNKNOWN);
   * poll keyboard via `FUN_1a94_2501`;
   * derive direction/cursor selection via `FUN_13c9_00f8`;
   * poll mouse state through `FUN_1a94_2451` and bit 0 of `ada6`;
   * restore/redraw the cursor as mouse coordinates change;
   * scan `6d52` rectangular hotspots at `6d50`.
6. Resolve motion bits through the room record: bit `1 -> +4`, bit `2 -> +6`, bit `8 -> +0`, bit `4 -> +2`. On a nonzero destination, set the current room and call `FUN_13c9_03b8`.
7. After movement, inspect room field `+0e`: normal rooms save their id; `1`/`42h` dispatch through `FUN_13c9_1fda`; `-1` stops room-event processing; other nonzero values call `FUN_13c9_11ec`.
8. Escape code `1bh` leaves the loop, fades/restores display state, releases the saved graphics object via `FUN_16cc_00ae`, and returns a boolean-like result (or `99` on one special `0x10` path).

## 5. Level/puzzle loading

**Partially supported:** `FUN_13c9_1fda(room_id)` is the dispatch boundary entered for room types `1` and `42h`. Executable data contains internal puzzle identifiers and display titles; `GL00_ITM.000` contains named `.ITM` members, while `GL00_PUZ.000` contains only a `PUZ.CEP` image member.

**UNKNOWN:** which structure holds puzzle rules, how a level is decoded, board dimensions, legal moves, win detection, scoring formula, and exact meaning of the dispatcher’s return codes. In particular, the existence of `GL00_PUZ.000` does not prove it is a level database.

## 6. Rendering

The supported rendering chain is:

* select a target surface: `FUN_1a94_258e`;
* set clip bounds: `FUN_1a94_2802`;
* use raster/blit and pixel primitives in segment `1a94`;
* load/draw named `.CEP` resources through an unrecovered resource boundary;
* update VGA palette through `FUN_1a94_26b3/26dd` and fade routines such as `FUN_1e83_008e/02c8`;
* status counters are redrawn conditionally by `FUN_1000_007a`.

Exact frame composition order and `.CEP` decoding are **UNKNOWN**.

## 7. Input

Keyboard polling is attributable to `FUN_1a94_2501`; mouse position/state is attributable to globals `9b1c/9b1e`, flags `ada6`, and `FUN_1a94_2451`. Escape exits the confirmed room loop. All other key bindings and whether joystick support exists are **UNKNOWN**.

## 8. Sound

XMI/SND member literals and DIGPAK/MIDPAK driver names prove music and sampled-sound subsystems. A definitive start/stop/service call graph is **UNKNOWN**. No function is labeled as sound merely because it occurs in a loop.

## 9. Persistence and shutdown

`save.dat` literal references and saved-game/player UI strings prove persistence, but the open/read/write functions and serialization format are **UNKNOWN**. On exit from `FUN_13c9_284a`, display state is faded/restored and a captured surface is freed. Final audio shutdown, timer-vector restoration, video-mode restoration, and DOS process termination ordering are **UNKNOWN** from the recovered path, even though low-level helpers exist.

## Control-flow boundary for a future port

A faithful port cannot yet proceed from these notes to mechanics. The next evidence-only work should recover call boundaries around the glue loader, `FUN_13c9_1fda`, and the CRT/overlay region, then correlate actual reads with archive members. Until then, all undocumented gameplay behavior must remain **UNKNOWN**.

## Task 5 refinement: front-end menu

`FUN_1723_1214` calls `FUN_10af_1446`, retrying while it returns 99. A return of
1 retains the selected DS:`9b70` mode and continues; return 0 follows the
front-end cleanup/exit path. It then selects state storage explicitly for values
0, 1, and 2, while value 3 enters the random-level path. See
`front-end-state-flow.md`; the exact title-dismiss call remains UNKNOWN.

## Task 5.1 startup/front-end trace

`FUN_1723_1214` orders the three observed presentations as
`FUN_1979_00ae` (QQP), `FUN_1723_0ebe` (title), and `FUN_1937_000e`
(GAME DESIGNED BY), then enters `FUN_10af_1446`. The title wait has explicit
Escape/Enter/Space, mouse, and DS:`ada0 > 0833h` exits; the user-observed key
skip reaches the menu, but the mechanism dismissing the remaining presentation
is still UNKNOWN.

Within the menu, left-click mode increment, PLAY, NEW/name entry, existing-player
Yes/No reset confirmation, scoreboard, and mode-specific stored-state selection
are now traced in the dedicated Task 5.1 notes. Puzzle mechanics remain outside
this analysis.

## Task 6 gameplay dispatch refinement

After the front end selects a mode table, `FUN_13c9_284a` navigates its persistent
16-byte record graph. Link masks update the saved current-record index; record
`+0e` either performs no modal action, invokes the neighboring ordinal selector
`FUN_13c9_1fda`, bypasses dispatch for `-1`, or invokes the comparison dispatcher
`FUN_13c9_11ec`. The exact transition from those events into an actual puzzle
implementation remains UNKNOWN.

## Gameplay resource bridge recovered in Task 7

After `FUN_13c9_284a` selects `DS:075a`, `FUN_1723_1214` generates the member
name from `DS:0574[DS:075a] + ".itm"`, transforms the loaded records through
`FUN_188f_0350`, resolves record graphics through `FUN_1000_0466`, and calls
the common interactive loop `FUN_12dc_09d4`. Direct MZ mapping now recovers those table entries. Initialized graph record 2 binds ordinal 14 to `SHOE.ITM`, display `Shoe`, and `origam10.xmi`; see `initial-game-records.md`.
