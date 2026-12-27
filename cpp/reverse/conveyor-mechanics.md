# Common conveyor mechanics

This document separates literal executable behavior from the former Task-10
geometry heuristic.

## Main belt

The moving pool is an array of 40-byte records and grows to at most 49 entries.
`FUN_12dc_0918` decrements DS:964e. At zero it obtains a free record, sets
`x=0x28a` (650), `y=0x158` (344), selector zero, and chooses either the queued
DS:9b74 type or `rng()%7`. Its next countdown is the selected image width,
right-shifted by difficulty where applicable, plus TUNE.DAT SPACING. For SHOE,
SPACING is 80 and no width shift applies. These are executable/data values, not
visual estimates.

`FUN_12dc_077c` stops a main-belt record below x=15. Otherwise it reads q0 from
`DS:185c[type][selector]` and performs the same `FUN_12dc_05f0` point queries as
the DOS code: codes 1/3/4 query `(x-1,y)` then `(x-1,y+30)`; code 2 queries only
the latter; code 5 queries only the former. `05f0` scans pool order, uses the
hit image's true width/height, chooses q0/q1 at `hit.x+32`, and applies its
code-specific upper/lower-half rule. Only when these queries find no blocker is
DS:9b6c subtracted from x. The port no longer substitutes sprite-width overlap.

After movement, `FUN_1000_05f8` compares x/y with the previous registered x/y,
sets the motion-side flag, and refreshes the cached coordinates. `FUN_12dc_0730`
uses that flag to detect a stationary object beyond x=640 when no moving object
has entered the visible belt. The port models this failure predicate.

## Native mouse-pick disambiguation

The DOS moving-object hit test is deliberately coarse: it scans pool order and
returns the first record whose image bounds and DS:`185c` action-code test
match. It does not inspect the transparent/opaque sprite pixel under the mouse.
The supplied DOS runtime reproduces the resulting usability bug: in the
overlapping brown-piece / small-blue-triangle case, the earlier brown record can
be selected even when the visible mouse pixel belongs to the blue triangle.

The native port keeps `hit_moving()` and its pool-order/action-table semantics
unchanged for conveyor blocking, movement, and the initial DOS pickup candidate.
Only left-button **pickup** adds a conservative disambiguation: if that original
candidate has an opaque rendered pixel at the exact click, it still wins. If its
pixel is transparent, the port scans later candidates that also pass the
original DOS non-strict hit predicate and selects the first main-belt candidate
whose actual rendered pixel is opaque. If none qualifies, the original DOS
candidate is retained. Pixel lookup uses the CEP image origin and the active
transparent color key, exactly matching moving-piece rendering.

This is an intentional native usability correction, not recovered DOS behavior;
placement, collision, conveyor movement, action tables, and object ordering are
unchanged.

## DUMP path

The entry rectangle, start and exit are immediate constants in
`FUN_12dc_01c4`, `00d6`, and `077c`: `x>0x1df`, `0xa9<y<0x146`; start
`(0x1e0,0x104)`; advance right by DS:9b6c; exit at x>=0x281. `FUN_12dc_00aa`
requires every active pool object to be at y=0x158, creating one-DUMP-object
capacity. Selection first marks the belt record 0x45/free; `00d6` allocates a
pool record and copies type/selector, cycling selector until image height<=32.
Exit frees that record and writes only type to DS:9b74. The next normal spawn
consumes that type at `(0x28a,0x158)` with selector zero. Pool identity is not
preserved; the original logical type is.
