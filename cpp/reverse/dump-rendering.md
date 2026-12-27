# DUMP rendering

The DUMP state machine and its drawing use the same 40-byte moving-object record
as the main belt. `FUN_12dc_00d6` writes logical x=`0x1e0` (480), y=`0x104`
(260), type at `+00`, selector at `+12`, selected image pointer at `+02/+04`,
and lifecycle 1 at `+14`.

`FUN_1000_05f8` registers every lifecycle-1 moving record identically. The draw
descriptor receives x=`object.x-image_header.origin_x`,
y=`object.y-image_header.origin_y`, and the current PIECES/PURPLE far pointer.
There is no panel-relative transform and no DUMP-specific clipping branch; the
normal 640x400 surface bounds apply.

The complete horizontal DUMP rail is **not** contained in `BORDER2.CEP:1` or
`BORDER3.CEP:1`. `FUN_1000_0508` first calls `FUN_16e5_03b6("border",1)` and
then `FUN_16e5_03d0(level_background,0x0e,0x0a)`. The former draws the four
opaque BORDER bands; the latter reaches `FUN_16e5_0238`, which draws the three
BUDDHA bands through keyed `FUN_1a94_0e3c` at y=0,100,200.

Immediately afterward, 1000:0532--0574 opens `PUZ.CEP`, extracts key `1`, and
draws its 192x24 image with `FUN_1a94_0e3c` at **(461,292)**. This image is the
missing horizontal rail and chamber-bottom transition. Its embedded origin is
(0,0), so final draw coordinates remain (461,292). The renderer's comparison
at 1a94:0f63 uses `CS:[0162]`; the executable image initializes that byte to
255. No playfield-only clip is installed: normal 640x400 destination clipping
cuts the 192-pixel image at the right screen edge.

The static order is therefore BORDER, BUDDHA, PUZ rail, then registered puzzle
objects. `FUDGE.CEP:fudge` is registered at (626,323) after the moving-record
loop and occludes only the far-right lower-belt edge; it does not supply the
DUMP rail or occlude the y=260 DUMP lane.

The Windows port already subtracted the embedded origin, but lacked evidence
tracing. `--trace-dump` now reports the exact logical coordinate, origin, final
draw coordinate, full-surface clip, and registration group. No screenshot-
derived coordinate correction was added. `framecheck --dump-static-stages`
records each BORDER/BUDDHA stage and the final static composition so the PUZ
contribution can be checked independently.
