# Common 640x400 gameplay interface

## Information panel (`FUN_1000_01b8`)

`1000:01b8..0464` allocates a 142x124 surface, selects it, clears it to palette
index 0, selects foreground index `0x4f`, draws the rows below, and copies the
surface to `(486,100)`. All text starts at local x=8. `FUN_16e0_000e` advances
by the font's stored glyph width, so the coordinates are exact glyph positions.

| local y | exact content | source | condition |
|---:|---|---|---|
| 5 | current room/title string | `DS:9ade[mode]` indexes `DS:1dc8` | non-Random |
| 5 | `Level %d`, value `DS:075a + 1` | format at `DS:00c4` | Random replaces room title |
| 20 | selected level display name | `DS:0662[DS:075a]` | always |
| 35 | `Average: %d:%d:%d` | ordinal record `DS:966e + 10*ordinal`, average at `+2` | only when average is nonzero |
| 50 | `Top: %d:%d:%d` | same record, shortest time at `+6` | only when Top is nonzero |
| 65 | name of the player who set Top | player index at `+8`, then 19-byte `DS:7ad0` name | only when Top is nonzero |
| 80 | `Score: %d` | signed mode score `DS:85d8[mode]` | Basic, Master, Adventure |
| 80 | `No. Tries: %d` | `DS:adb2` | Random only |
| 95 | `Lives: %d` | `DS:76ca` | Adventure only |
| 110 | `Basic`, `Master`, `Adventure`, or `Random` | `DS:0042[mode]` | always |

Time conversion is integer `hours=seconds/3600`, `minutes=(seconds%3600)/60`,
`seconds=seconds%60`, printed without zero padding. Thus the supplied screenshot
means: **Dragon's Den** is the current Basic room/title, **Golf** is the selected
ordinal's level name, both **Average** and **Top** are 171 seconds, **ddx** is the
player who owns that fastest time, **1900** is the Basic-mode score, and
**Basic** is the selected play mode. `ddx` is not the current-player label by
definition; it happens to be the Top owner in that record.

## Bitmap font

Gameplay initialization (`188f:0282`) loads `NTOPAZ11.FNP`; the gameplay panel
and common `FUN_13c9_076e` dialogs use that active font. `DIAMON12.FNT` is loaded
temporarily by the separate high-score screen and is not used by these surfaces.

Both files are DCL-framed. Expanded `NTOPAZ11.FNP` has height 11 at header
`+0e`, proportional flag 1 at `+14`, and a 256-entry word offset table at
`+16`. A nonzero glyph offset points to a one-byte width followed by top-to-
bottom, MSB-first packed rows. Panel glyphs use palette index `0x4f`; dialog
glyphs use `0x20`. Space is width 5 and panel printable glyphs are width 8. No
extra inter-character spacing is added.

## Current native integration

The standalone host loads player 0 because the front-end player selector is not
yet integrated. It otherwise reads the player name/mode/score/difficulty/current
room from that player's numbered file, ordinal-14 statistics from `SAVE.DAT`,
titles from the executable tables, and the font from `NTOPAZ11.FNP`. Screenshot
strings are not embedded constants.

## Task 23 mode panel audit

`FUN_1000_01b8` confirms Basic/Master show the per-mode score, Adventure shows
that score plus DS:76ca lives, and Random substitutes transient DS:adb2 `No.
Tries` for the score line. Random's first line is `Level N`; ordinary modes use
the current room title. The common statistics and mode-name lines remain.
