# PLAY and saved-state continuation

## Confirmed control path

```text
left-click PLAY
  -> FUN_10af_1446 returns 1 with DS:9b70 retained
     -> for non-Random modes: FUN_19b8_000c scoreboard
  -> FUN_1723_1214
     -> select mode state table
        0: 76c6:76c8, 1: 7acc:7ace, 2: 7720:7722
     -> if mode 3 or DS:0860 != 0: skip saved-location selector
     -> otherwise: FUN_13c9_284a
     -> subsequent game-state construction
```

The runtime observation confirms that the tested saved Basic player proceeds
from the scoreboard to approximately the prior state/location.

## Resume evidence

For modes 0..2, current per-mode location/index is stored at
`DS:9ade + 2*mode` (Ghidra renders this as `mode*2 + -6522h`).
`FUN_13c9_284a` indexes the selected mode table using that value, displays the
corresponding selection/state view, and can set DS:`75a = returned_value - 1`
before returning success. `FUN_1723_1214` then uses DS:`75a` throughout the next
state setup. Task 6 corrects their persistence source: DS:`9ade` is restored by
the player-specific load in `FUN_1723_0c82`, not by the shared `SAVE.DAT` block.

## Fresh/no-resume behavior

The code does **not** support “PLAY always resumes”:

* Random (`9b70==3`) takes a separate level-selection path and does not call the
  scoreboard from the PLAY cleanup.
* DS:`0860 != 0` also bypasses `FUN_13c9_284a` and selects/retains a level through
  DS:`75a`/`9ba8`.
* For ordinary modes, `FUN_13c9_284a` examines the current record's field at
  `+0e`; values `0`, `1`, `42h`, `-1`, and other values take distinct paths.

The semantic meaning of every `+0e` value and the exact condition that turns a
player with no resumable progress into a fresh state remain **UNKNOWN**. The
proven statement is that PLAY continues through the mode-specific stored state
and may resume; it is not a universal resume command.

## SHOE result handoff (Task 14)

The puzzle return value at DS:`84b0` distinguishes success (`1`), ordinary
loss (`-1`), and confirmed quit (`-3`).  Only success enters the navigation
resume correction which turns the selected state-1 room into state `42h` and
updates the secondary/resume room.  Loss and quit return through cleanup
without that mutation; navigation re-enters at the prior secondary room.

## Parent-menu re-entry (Task 20)

`FUN_13c9_284a` result 0 means a neighboring puzzle was selected and setup
continues; 99 causes the immediate navigation-call retry at `1723:133f`; 1
returns to the enclosing `FUN_1723_1214` loop and re-enters
`FUN_10af_1446`. Escape/Yes retains the navigation function's initialized
result 1. The selected player, DS:`9b70` mode, and all in-memory mode/navigation
state remain owned by the coordinator. No player-file reload or save occurs on
this edge.

## Task 23 Random continuation

Random bypasses `FUN_13c9_284a`. On success the coordinator selects a fresh
`random(113)` ordinal; on loss (`84b0==-1`) it retains the current ordinal and
immediately retries; confirmed quit (`-3`) clears direct-play state and returns
to the mode menu. The attempt counter is transient, reset to 1 on menu entry
and success, and incremented after each loss.
