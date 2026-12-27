# Record `+0e` state/action field

The field is persistent because the complete 16-byte records are copied through
the player-specific gameplay-state read/write path (`FUN_1723_0c82`/`0a3a`). It
is not part of the shared `SAVE.DAT` block and is not a single Boolean
“completed” flag: `FUN_13c9_284a` treats constants and general nonzero values as
distinct control classes.

| old value | event/function | new value | observable/code consequence | confidence |
|---:|---|---:|---|---|
| `0` | normal navigation-loop iteration | unchanged | secondary current index at `76cc+2*mode` is synchronized; no modal action is invoked | confirmed behavior; semantic label unknown |
| `1` | entry in `FUN_13c9_284a` | unchanged there | invokes `FUN_13c9_1fda(current_record)`; a valid nonzero/non-99 result sets DS:`75a=result-1` and returns success | confirmed |
| `42h` | success-resume entry, then normal loop | unchanged there | invokes `FUN_13c9_1fda` on every outer function entry; only the inner-loop dispatch restricts direct `42h` handling to Adventure | confirmed |
| `1` or `42h` | resume correction when DS:`84b0==1` | `42h` if any of the center ordinal and its two neighbors remains incomplete, otherwise `0` | preserves the remaining two/one choices immediately after success; all three complete removes the chooser | confirmed transition |
| `-1` | navigation action phase | unchanged | explicitly bypasses `FUN_13c9_11ec` and falls through without modal event | confirmed behavior; semantic label unknown |
| other nonzero, excluding disallowed `42h` case | navigation action phase | unchanged by caller | value is passed directly to `FUN_13c9_11ec`; after return another per-mode flag may trigger redraw/reset | confirmed dispatch role |

`FUN_13c9_11ec` contains explicit branches for values `2,3,4,5,6,7,8,10`;
their exact messages and restore/stay transitions are catalogued in
`navigation-progression-timing.md`.
Values 1 and `42h` are intercepted before it. A branch for value 9 was not found.
The action routines generally set other persistent table words; evidence does
not show them rewriting the current record's own `+0e` field. Accordingly these
numbers are not assigned invented puzzle or completion names.

## Static state examples

The 50 initialized records contain `+0e` values `0,1,2,3,4,5,6,7,8,10` exactly
matching the previously recovered branches. In particular record 2 has state
1 and ordinal `+0a=14`, giving the first concrete `SHOE.ITM` binding; record 0
links to record 2 through `+04`. See `initial-game-records.md`.
