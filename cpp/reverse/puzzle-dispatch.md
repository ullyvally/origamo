# Gameplay action dispatch

## Correction: `FUN_13c9_1fda`

`FUN_13c9_1fda(record_index)` is a modal neighboring-level/state selector, not a
puzzle dispatcher. It reads record `+0a`, constructs labels for the previous,
current, and next ordinals, excludes choices through the per-mode array at
DS:`7736`, and returns `record.+0a + selected_delta` or zero on cancel. There is
no indirect call, jump table, or `.ITM` reference in this function.

## Actual record-field dispatch

`FUN_13c9_284a` passes general nonzero record `+0e` values to
`FUN_13c9_11ec(value)`. This function is a comparison chain with eight proven
handled values, all implemented as internal branches rather than separate
function-pointer targets:

| value | branch/callee | resources/strings | supported classification | confidence |
|---:|---|---|---|---|
| 2 | internal animation | `CEL.CEP` keys `1,3,2,4` | orb-of-time gate presentation | confirmed/restored |
| 3 | internal three-frame branch | `sydney.cep` keys `1,2,3` | Mad Hatter tea presentation | confirmed/restored |
| 4 | internal randomized overlay branch | `tut.cep` base plus mouth/eye overlays | Great One skull presentation | confirmed/restored |
| 5 | `FUN_13c9_0e02` | `skullm.cep` repeated 1..9 sequence | blinded-entry presentation | confirmed/restored |
| 6 | internal five-stage animation | `indian.cep` keys `1..5` | spirit-from-past presentation | confirmed/restored |
| 7 | internal seven-frame branch | `haji.cep`; sets per-mode stay/redraw flag | food-for-Haji presentation | confirmed/restored |
| 8 | `FUN_13c9_0ef2(...,0)` | `burial.cep` two layered randomized figures | spirits-passage presentation | confirmed/restored |
| 10 | internal ten-frame branch | `future.cep` selected keys | future-world permission presentation | confirmed/restored |

No branch for 9 is recovered, and other values return without one of these
handlers. The number of proven record-action targets is therefore **eight**.
Calling these “puzzles” would exceed the evidence: they may include encounters,
messages, or transitions.

The actual dispatch from a playable puzzle identifier to puzzle implementation
is still UNKNOWN. No evidence connects `.ITM` member names to `+0e` values or to
this branch chain.


Task 29 keeps navigation event/story artwork in the data-driven presentation catalog documented by `navigation-presentations.md`; it does not change puzzle dispatch or level ordinals.
