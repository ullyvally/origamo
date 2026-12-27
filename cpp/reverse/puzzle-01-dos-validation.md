# Manual DOS validation plan for SHOE

The static graph proves only: from initialized record 0, take the navigation
control corresponding to record field `+04` to reach record 2, then choose
ordinal 14 (`Shoe`) from its state-1 selector. The physical compass/control name
for `+04` is still UNKNOWN; do not substitute a guessed direction.

At the Shoe screen, record:

1. the background and border layers before the first moving object appears;
2. time until the first object, its visible frame, starting coordinate, and
   leftward step rate;
3. a left click on empty space (no state change except feedback);
4. a left click on the moving object, then four right-clicks, recording all
   five visible states including wrap;
5. one rejected placement and one accepted placement, including the exact
   mouse coordinates and visible `+08` transition;
6. Escape followed by N (must continue) and Escape followed by Y (must exit);
7. eventual failure behavior when the belt fills and completion presentation
   if achieved.

A debugger capture at `12dc:0918` immediately after `FUN_1f96_0042(7)` should
record RNG result and the four-word far pointer selected for each result 0–6.
This single capture series would resolve the remaining moving-image table gap.
No Windows-vs-DOS equivalence is claimed until at least three identical action
sequences are compared.

## Task 10 comparison controls

Build the debug Windows target and run with a fixed seed and action tracing:

```
origamo_puzzle_debug.exe ORIGINAL_FILES --seed 1 --trace-actions --tick-hz 60 --colorkey 0
```

Capture an initial logical frame with `--screenshot shoe.ppm`. Compare border,
Buddha transparency, all outline positions, first spawn type/position, belt
speed, selector frames, one rejected action, and one accepted mutation. Repeat
with `--colorkey N` or `--tick-hz N` to isolate the two explicitly provisional
presentation/timing parameters rather than changing puzzle rules.
