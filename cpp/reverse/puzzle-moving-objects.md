# Common moving objects used by SHOE

## Forty-byte runtime layout

`FUN_12dc_08ae`, `0860`, `0918`, `077c`, `0730`, `05f0`, and `FUN_1000_05f8`
all step the array at `DS:7b4c` by `0x28`. `DS:84d4` is its high-water count;
`FUN_12dc_0860` reuses entries whose `+14` is zero and refuses to exceed 49.

| offset | operation proven by code | confidence |
|---:|---|---|
| `+00` | value from `random(7)`, range 0–6; selects one of seven four-frame groups and the action-table outer index | confirmed |
| `+02/+04` | far pointer to current `PIECES.CEP` image, indexed `(+00*4 + +12)` | confirmed |
| `+06` | logical x; initial belt objects use `14+70*i`, spawned objects use 650, active motion subtracts `DS:9b6c` | confirmed |
| `+08` | logical y; initialized/spawned as `0x158` (344) | confirmed |
| `+0a/+0c` | prior/target coordinate pair used by redraw interpolation | probable; exact distinction UNKNOWN |
| `+0e` | motion-side flag used by boundary/failure test | confirmed operation; meaning UNKNOWN |
| `+12` | inner selector, initialized zero and cycled modulo four by right click after selection | confirmed |
| `+14` | lifecycle: 0 free, 1 active, `0x45` transition/removal | confirmed |
| `+16/+18` | draw coordinates after subtracting current image origin | confirmed |
| `+1a/+1c` | far image pointer copied for draw registration | confirmed |
| `+1e..+27` | additional interpolation/working words | UNKNOWN |

## Initialization and generation

`TUNE.DAT` is DCL-framed. Its own expanded comments identify `BELT`, `SPEED`,
and `SPACING`. Ordinal 14 has BELT=0, SPEED=0, SPACING=80. Thus
`FUN_12dc_08ae(0)` creates no initial belt object. After 200 warm-up calls to
`FUN_12dc_0918`, `DS:964e` is set to 5. Each loop calls a five-unit delay before
`0918`; `0918` decrements the counter and spawns when it falls below 1.

A spawn obtains a free 40-byte entry, sets `(x,y)=(650,344)`, chooses
`type=random(7)`, inner selector 0, resolves `PIECES.CEP[type*4]`, derives the
next spacing interval from that image's width plus ordinal SPACING (with the
proved difficulty shifts), and marks lifecycle 1. `FUN_12dc_077c` moves it left
by the mode-derived `DS:9b6c` when collision queries permit. Fifty objects
leaving the belt or a belt-overlap condition set `DS:84b0=-1`.

`FUN_1f96_0042(7)` is exactly `FUN_210a_091a() % 7`. `FUN_210a_091a` advances a 32-bit LCG as `state=state*0x343fd+0x269ec3` and returns `(state>>16)&0x7fff`. `FUN_1f96_0008` seeds it from a count of VGA status-port `0x3da` bit-3 retrace states. The algorithm and seeding method are confirmed; the exact runtime seed is intentionally timing/hardware-dependent.

## Timing contract

Each `FUN_12dc_09d4` iteration calls `FUN_1f5b_030a(5,0)` before updates and
`FUN_1f5b_032c` afterward. `030a` arms target words `DS:569c/569e` and clears
counter `DS:5414/5416`; `032c` busy-waits until the counter reaches the target.
The nested INT 8 handlers increment this counter twice per 120.0022126 Hz PIT
interrupt. A target of five is therefore reached on the third interrupt, so a
gameplay iteration is exactly three PIT periods (about 25 ms, 40.0007375 Hz).
See `navigation-progression-timing.md` for the handler and BIOS-chain proof.

## Recovered DUMP lane

`FUN_12dc_00aa` permits insertion only when every active pool object is on the
main y=344 belt; because a dump object has y=260, this is the one-object
capacity test. `FUN_12dc_00d6` allocates a normal pool record at (480,260),
copies type and selector, then cycles the selector until its image height is at
most 32. The selected state is cleared.

`FUN_12dc_077c` distinguishes y!=344 and adds DS:9b6c to x. At x>=641 it frees
the pool entry and stores only its type in DS:9b74. `FUN_12dc_0918` consumes
DS:9b74 on the next normal countdown spawn at (650,344), forces selector zero,
and clears DS:9b74. Thus return preserves type, but not necessarily the selector
used in the dump lane; it is a deferred normal spawn, not a fabricated delay
queue.

## Delivery regression

The portable core test now advances the recovered transition end to end: it
enters the single occupied DUMP lane, reaches the x=641 exit, observes queued
type 6, advances to the next countdown spawn, and confirms a type-6 selector-0
object on the y=344 main belt. This guards the handoff between the two
conveyors, rather than testing only DUMP entry.

Task 10.2 removes the port's sprite-width overlap approximation. Main-belt
blocking now follows `FUN_12dc_077c` and `FUN_12dc_05f0` query-code dispatch as
detailed in `conveyor-mechanics.md`. Selection also uses `05f0`'s pool-order,
true-image-extent, q0/q1, and half-height conditions; it is no longer an
unqualified bounding-box selection.
