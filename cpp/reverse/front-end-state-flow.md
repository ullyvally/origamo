# Front-end state flow (through Task 5.1)

```text
FUN_1723_1214
  -> FUN_1979_00ae: QQP PRESENTS (QQP*.CEP / QQP.PAL)
  -> FUN_1723_0ebe: Origamo title (TITLE*.CEP / ETITLE.PAL)
     -> title key observed to skip ahead; exact suppression mechanism UNKNOWN
  -> FUN_1937_000e: GAME DESIGNED BY (probable DEST4*.CEP / DEST4.PAL)
  -> FUN_10af_1446: interactive SELN front end
       MODE left click: DS:9b70 = (DS:9b70 + 1) mod 4
       PLAY -> return 1
          -> non-Random: FUN_19b8_000c HISCORE scoreboard
          -> FUN_1723_1214 chooses mode state pointer
          -> ordinary mode and DS:0860==0: FUN_13c9_284a stored-state selector
          -> resume/fresh continuation decision (partially UNKNOWN)
       NEW
          -> FUN_10af_0e7c combined player-name entry/lookup
          -> missing name: Create a new player? Y/N
          -> unchanged/existing selection: start-new-game? Y/N
             Yes -> reset calls + data-cleared message
             No -> reload buttons and continue same menu loop
       QUIT -> confirmation -> return 0 only on confirmed quit
       special return 99 -> caller invokes menu again
```

The initial presentation order and visible title skip are supplied runtime
evidence. Static title code recognizes translated Escape, Enter, Space, mouse,
or timer completion, but contains no direct menu jump; exact skip propagation
through the following presentation remains UNKNOWN.

After return 1, mode tables are selected as 0 -> `76c6`, 1 -> `7acc`, 2 ->
`7720`; mode 3 uses its separate random path. A return 0 executes the coordinator
cleanup path. Saved/resumed state can alter DS:`0860`, DS:`84b0`, DS:`75a`, and
the per-mode current index at `9ade + 2*mode`; not every fresh/resume condition
is semantically identified.

## Navigation return to parent (Task 20, ORIGINAL RECOVERED BEHAVIOR)

Assembly `1723:133f..134b` repeatedly calls `FUN_13c9_284a` only while its
return is 99. A zero result falls through to puzzle construction. A nonzero,
non-99 result remains in the coordinator's outer loop; because the loop-carried
menu flag is that result, `FUN_10af_1446` is invoked again for the same selected
player and mode. In `FUN_13c9_284a`, local return value starts as 1, a puzzle
choice changes it to 0, and the special key path changes it to 99. Confirmed
Escape exits the inner loop without changing the initialized 1, so Escape/Yes
returns **1 to the parent menu**, not an application-quit request.

Neither `FUN_1723_0a3a` nor `FUN_1723_0874` is called on this navigation-return
edge. State remains live in the coordinator. Both writers occur on the later
confirmed front-end quit path. The native coordinator now mirrors that split:
navigation return stores the live navigation object into the in-memory player
state and constructs ModeSelect from that same state; only front-end QUIT/Yes
saves and terminates.

## Task 23 Random starting level

Front-end event code 11h invokes `FUN_10af_0d06`. It accepts up to three spaces
or decimal digits, supports Backspace, and finishes on Enter. A value 1..113 is
stored one-based-minus-one in DS:9ba8, selects Random, and follows PLAY;
empty Enter silently cancels. The original editor has no Escape branch.
