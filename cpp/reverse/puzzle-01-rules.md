# Puzzle 01 numeric action rules — SHOE.ITM

The executable proves the following data-level rules without requiring names
for the visual objects.

1. Select action-table entry `(DS:adaa * 4 + DS:9be6)` from `DS:185c`.
2. Query its four words in order at `(x,y)`, `(x+32,y)`, `(x,y+32)`, and
   `(x+32,y+32)`; a zero word means no record is required at that position.
3. Each nonzero code must find an active record within 16 pixels on both axes.
4. With target `+08==0`, `+00==0` accepts immediately; otherwise acceptance
   requires `code == +00+1`.
5. With target `+08!=0`, state 1 rejects; codes 2,3,4,5 respectively require
   states 4,5,2,3. Other combinations reject.
6. If any required query fails, no record mutation occurs.
7. On acceptance, each matched target with state zero receives its query code;
   each matched target with nonzero state receives 1.
8. Completion is reevaluated as documented in `puzzle-01-completion.md`.

These are the exact legality and mutation comparisons in `FUN_12dc_0002` and
`FUN_12dc_01c4`. `DS:adaa` comes from a runtime moving-object type and
`DS:9be6` is a four-state selector. Their visible SHOE meanings, how the moving
object is chosen/generated, and corresponding animation remain UNKNOWN.

## Task 9 moving-object connection

The selected outer action value is the moving object's type (`0..6`), not an
inferred shape name. Right click cycles its inner value modulo four. Left click
applies the corresponding one of 28 action entries. This corrects the earlier
24-entry/six-outer bound: raw bytes through `DS:193b` plus `random(7)` prove
seven outer groups.

## Accepted-action canonical placement

The tolerance coordinates are used only by `FUN_12dc_0002` validation. After
success, `FUN_12dc_01c4` takes the first matched runtime record's cached draw
coordinates (+0c/+0e in the 30-byte runtime record) and subtracts the selected
image origin (+08/+0a in its image header). These canonical coordinates are
registered with the draw manager. They do not retain the mouse displacement.
The port's `snap_placement` models this calculation and its regression test
applies the same valid action at two tolerated positions and requires identical
final coordinates.
