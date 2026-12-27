# Concrete puzzle-case selection

## Statically proved reachable candidate

The initialized 50-record graph at `DS:1aa8` supplies a binding without relying
on a suggestive filename:

1. initial record 0 has link `+04 = 2`;
2. record 2 has `+0e = 1` and `+0a = 14`;
3. established navigation code follows the nonzero link to record 2;
4. the state-1 ordinal selector uses record `+0a`, and selection writes
   `DS:075a`;
5. recovered table ordinal 14 is basename `shoe`, display label `Shoe`, member
   `SHOE.ITM`, and music `origam10.xmi`;
6. `FUN_1723_1214` appends `.itm`, loads it through `FUN_188f_0350`, resolves
   graphics, and enters `FUN_12dc_09d4`.

This is the selected Task 7/8 case. Its identity follows from graph fields and
parallel executable tables, not from interpreting the word “shoe.”

## Comparison candidates

Record 3 similarly binds its state-1 ordinal 80 to `LEFT.ITM` / display `Left`,
and record 5 binds ordinal 17 to `SNAKE.ITM` / display `Snake`. They are not
expanded here because one correct case is the task limit.

## Playable status

The resource identity blocker is resolved. The remaining blocker is narrower:
although the common numeric action table and mutation kernel are recovered,
the case-specific interpretation and the exact predicate producing
`DS:84b0=1` have not been proven. `puzzleview` is therefore still not created;
calling it playable would require inventing a success rule.
