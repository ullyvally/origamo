# `FUN_13c9_284a` navigation/state-selection loop

## Inputs and implicit state

The function has no explicit parameters. It reads mode DS:`9b70`, the selected
mode table at DS:`9b68:9b6a`, and current-record index DS:`9ade+2*mode`. It
returns `0`, `1`, or `99`; on a successful `FUN_13c9_1fda` choice it also writes
DS:`75a = choice-1` and DS:`1dc8 = choice`.

## Evidence-based pseudocode

```text
set navigation UI flags
if mode==Adventure and adventure counter==0:
    update score/state bookkeeping; return 1
if resumed flag 84b0==1:
    repair current record +0e to 42h or 0 from three status words
clear 84b0
load navigation palette/background; draw current record
process current room through FUN_13c9_1880 (story presentation and gate write)

if current.+0e is 1 or 42h (outer entry, every mode):
    choice = FUN_13c9_1fda(current_index)
    if choice not 0 or 99:
        75a = choice-1; 1dc8 = choice; return 1
    redraw

loop:
    update pointer and keyboard state
    resolve pointer hotspot / navigation mask
    for mask bits 1,2,8,4:
        read link at +4,+6,+0,+2 respectively
        if nonzero: saved_current[mode] = link; redraw linked record
    inspect new current.+0e:
        1 or Adventure/42h -> FUN_13c9_1fda inside this invocation
        Basic/42h -> synchronize and continue; a later outer re-entry accepts it
        -1 -> no modal dispatch
        other nonzero -> FUN_13c9_11ec(value)
        0 -> synchronize secondary index
    Escape-confirm path may terminate
return 99 for the explicit retry key path, else Boolean local result
```

Caller-visible meanings are now confirmed: `0` is a selected puzzle and
continues into puzzle setup, `99` makes `FUN_1723_1214` retry `284a`, and `1`
returns to the parent front-end loop. Escape/Yes breaks the navigation loop
while the local result retains its initialized value 1. Escape/No clears the
Escape condition and continues in the same room.

## Important distinction

`FUN_13c9_1fda` is **not a puzzle dispatcher**. It formats and displays up to
three neighboring level/state choices around current record `+0a`, plus a fourth
conditional text choice, and returns the selected ordinal. This corrects the
prior “suspected dispatcher” premise using the recovered function body.

Hotspot generation (`FUN_13c9_00f8`) and the mapping from visible arrows to
mask bits are only partially recovered. The record-index mutation is confirmed;
compass directions and modern key names remain UNKNOWN.

## Outer-entry progression boundary (Task 19)

`FUN_13c9_284a` calls `FUN_13c9_2812(1)` at `13c9:2948`, then calls
`FUN_13c9_1880(DS:9ade[mode])` at `13c9:2952`. There is no call to `1880` in
the inner movement loop. `FUN_1723_1214` calls `284a` again after a puzzle
finishes (and retries it only for return 99), so the story processor runs on
initial navigation entry and puzzle-return re-entry, after the synchronized
room restore/return bookkeeping, but not after an ordinary link, chooser-zero
restore, blocked-event restore, or event-7 stay within the same invocation.

The native `NavigationGame` starts the matching data-driven presentation in its constructor after restoring `synchronized_record`, and in `puzzle_return()` after `apply_puzzle_return`; `move()` deliberately has no such call. It applies the persistent target write only when that presentation is dismissed, preserving the DOS ordering and outer-entry boundary. See `navigation-presentations.md`.

## Concrete initialized path

Raw DS recovery proves that template record 0 has link `+04=2`. Template
record 2 has `+0e=1`, `+0a=14`; the established state-1 ordinal chooser can
therefore set `DS:075a=14`. Parallel tables bind this to `SHOE.ITM`, display
`Shoe`, and `origam10.xmi`. This removes the former static ordinal/name blocker.

## Task 14 native navigation recovery

### Confirmed presentation

`FUN_13c9_03b8` selects four 640x100 CEP bands for each room range: `DRAGON0..3`
(records 0--8), `TOTEM0..3` (9--20), `EGYPT0..3` (21--32),
`INDIA0..3` (33--41), and `CASTLE0..3` (42--48).  The navigation entry
loads `EGYPT.PAL`.  `FUN_13c9_0034` changes each record's `+08` palette entry:
the current room is yellow, ordinary/state-42 rooms red, and action rooms black.
The 20-pixel status band uses NTOPAZ11 and displays player, `Room:`, `Mode:`,
and `Score:`.  Record zero is titled `Start`; empty title-table entries display
`Empty`.

`FUN_13c9_00f8` proves the physical controls.  NTOPAZ glyphs 4/1/2/3 are
up/down/left/right respectively.  Their screen x ranges and record fields are:

| direction | mask | record field | top-band inclusive x |
|---|---:|---:|---:|
| left | `08h` | `+00` | 326--339 |
| up | `01h` | `+04` | 341--354 |
| down | `02h` | `+06` | 356--369 |
| right | `04h` | `+02` | 371--384 |

The recovered map hotspot rectangles are encoded in the native navigation
module from the five DS tables at `1e9c`, `1efc`, `1f5c`, `1fb4`, and `1ffc`.
A zero link does not move.  The arrow color alternates between palette 180 and
32 and hover uses 31.  The exact DOS timer-to-wall-clock cadence remains
UNKNOWN; the native code preserves the two 50/100 logical thresholds.

### Confirmed chooser

`FUN_13c9_1fda` offers ordinals `record.+0a - 1`, `record.+0a`, and
`record.+0a + 1`, hiding completed entries.  It draws a 270x90 surface at
(190,150), or 270x120 when the completed-neighbor option
`OPTION TO CHOOSE ADJACENT ROOM` is present.  Background/frame colors are
180/32, selected text is 31, and the NTOPAZ11 font is used.  Up/down wrap and
skip unavailable rows; Enter or left click confirms, Escape or right click
cancels.  The fourth row returns zero.  Record 2 therefore offers ordinals
13/14/15 and its middle row selects ordinal 14 (`Shoe`). A confirmed puzzle
row returns its one-based display number (`ordinal+1`); `FUN_13c9_284a` stores
that value in DS:`1dc8` and subtracts one for DS:`075a`. Both Escape/right-click
and the fourth adjacent-room row return zero. The caller also recognizes `-99`,
but no reachable `FUN_13c9_1fda` return instruction producing it has been found;
its semantic source remains **UNKNOWN**.

### Current versus synchronized room (Task 18)

Assembly `13c9:2d4f..2d5d` synchronizes DS:`76cc` from DS:`9ade` only while the
current/source record has state zero. Link traversal then changes DS:`9ade`.
State-one destinations therefore remain provisional: their chooser runs while
DS:`76cc` still names the previous valid room. A zero chooser result reaches
`13c9:2f6f..2f85`; unequal words call `FUN_13c9_2812`, which copies `76cc` back
to `9ade`. This is the exact zero-solved retreat mechanism and prevents using a
fresh puzzle room as a transit point.

State `42h` is different. `13c9:2f8a..2f9b` copies the destination to `76cc`
before calling the chooser (Adventure in the inner loop; the same synchronized
state is used on the recovered outer re-entry path). Thus the identical chooser
zero result leaves a partially solved room as the valid traversal base. The
fourth row is shown only when at least one neighboring completion word is set;
there is no separate invented "adjacent" return code. The native chooser now
routes both cancel controls and that fourth row through one explicitly named
zero-result transition so future UI changes cannot bypass the surrounding
current-versus-synchronized comparison.

For ordinary state-zero movement, the destination is synchronized at
`13c9:300c..3016`. Event destinations are not synchronized. Restoring events
return to `2f6f`, compare the transient destination against the most recently
synchronized room, and call `FUN_13c9_2812` when they differ. Event 7 instead
sets DS:`9be8`; `2ff2..3007` clears that flag and redraws the destination, so it
retains its distinct stay behavior.

### ddx state and SHOE return

Player file `0` stores Basic saved current 47 and secondary/resume current 42.
`FUN_13c9_2812` copies the latter to the displayed current record on saved-game
entry.  That supplied progressed table has record 2 state `42h`; on outer re-entry it
offers whichever of its three individual ordinals remain incomplete (and
therefore does not restore an already completed SHOE). The Task-14 launcher
consequently uses the separate,
confirmed fresh initialization path `FUN_1723_0366` (the 50 records at
DS:`1aa8`) while retaining ddx's player, score, Basic mode, and Standard
difficulty; the saved-state loader remains separately represented and tested.

On a successful puzzle return (`DS:84b0 == 1`) the selected state-1 record is
changed to state `42h` and becomes the resume/current record.  Loss (`-1`) and
user exit (`-3`) do not apply that progression and return to the previous
resume record.  The native host now mirrors these three results and keeps an
unported ordinal in navigation without changing graph state.
