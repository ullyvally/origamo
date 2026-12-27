# Puzzle 01 validation — Task 9 status

## Statically proven

* `SHOE.ITM` loads and expands to exactly 126 records: 38 active, 88 inactive.
* All active static-record image indices resolve to twelve proven
  `OUTLINES.CEP` keys; dimensions and origins strictly decode.
* `TUNE.DAT` provides ordinal-14 BELT=0, SPEED=0, SPACING=80.
* The action table has 28 entries (seven outer by four inner), not the formerly
  documented 24 entries.
* Physical left selects/applies, physical right cycles the selected inner value
  modulo four, with press-edge latching.
* Escape asks Y/N; Y produces result -3 and N continues.
* Completion remains exactly all active records satisfying `+08 == +00+1`.

## Implemented, pending native/DOS validation

Task 10 adds the Win32/WGL source target and playable application. The exact
background color-key, overlapping draw-manager order, and DOS timer conversion
remain presentation/timing validation items rather than gameplay blockers.
MinGW and DOSBox are unavailable in this environment, so neither native Windows
compilation nor DOS comparison is claimed. `shoecheck`, `core_test`, and
`framecheck` retain portable validation of archives, state, spawning, kernel,
and initial software rendering.

## Task 10 Windows implementation status

The recovered kernel is now wired into `cpp/game/origamo_puzzle.exe`: original
archives feed the indexed software renderer, moving objects use the recovered
LCG and 49-entry pool, and Win32 mouse edges call the seven-by-four action
table. Portable validation renders the initial frame with all 38 active SHOE
records resolved. Native/DOS comparison remains pending. The implementation
uses configurable provisional presentation constants: color key 0 and 60
logical ticks/second (`--colorkey`, `--tick-hz`). These are not promoted to
recovered DOS constants.
