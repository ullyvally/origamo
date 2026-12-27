# Gameplay palette animation (`caseD_1`)

## Exact rotation

`caseD_1` at `1000:0000` returns without doing anything when `DS:9b76 != 0`.
Otherwise, for each unit of its positive parameter it:

1. saves palette-buffer bytes `0x2d..0x2f` (RGB entry 15);
2. copies 42 bytes backwards, `buffer[3..44]` to `buffer[6..47]`;
3. writes the saved triple to bytes `3..5`.

Thus VGA palette entries **1 through 15 rotate right by one entry per unit**.
Entry 0 and entries 16..255 remain fixed. After all rotations it calls
`FUN_1a94_26b3(0,16,palette)` to upload DAC entries 0..15. The memory palette
is mutated as well as the DAC.

The parameter is a rotation count, not a direction flag. `FUN_1000_05f8`
passes 4 when `DS:85e0==2`, 2 when it is 1, and 1 otherwise. No gameplay call
passes a negative count, and this routine contains no reverse rotation.

## Gameplay cadence

The main puzzle loop `FUN_12dc_09d4` calls, in order, the timer wait
`FUN_1f5b_030a(5,0)`, update `FUN_191d_00cc`, spawn/update
`FUN_12dc_0918`, and then `FUN_1000_05f8` (`12dc:0a0d..0a25`). When
`DS:9b30 != 0`, `FUN_1000_05f8` performs exactly one `caseD_1` call per puzzle
loop before draw-record refresh. The Windows fixed simulation tick represents
that loop and calls the rotation once per tick. Its real-time scale still
inherits the separately documented unresolved DOS timer conversion.

The host pauses simulation during Y/N confirmation and stops it on completion
or failure; palette animation follows those same gameplay-loop conditions.

## Affected resources

Strictly decoded resource inspection shows indices 1..15 in `BORDER2.CEP:1`
and `BORDER3.CEP:1`. Those fixed indexed bands contain the DUMP and lower-belt
surfaces, so changing only DAC colors produces their apparent motion. The
indexed framebuffer does not scroll and no alternate frame/key is selected.
`FUDGE.CEP:fudge` contains none of indices 1..15; it is the fixed right-edge
occluder, not the animated surface.

The DUMP and lower conveyor share the one global rotation. There is no reversed
palette call for DUMP. Any opposite apparent direction is encoded in the
spatial ordering of the fixed BORDER artwork, not by reversing the algorithm.
