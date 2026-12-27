# Common gameplay sound events

`DS:0864` contains count 9 and `DS:0866` contains the filename-pointer table.
`FUN_188f_0002` loads nonempty entries and constructs DIGPAK sample handles.
`FUN_188f_02ee(id)` indexes the handle tables by `id*4`; `FUN_1fde_04ec` asks
the DIGPAK driver whether a sample is active, stops it when necessary, and then
starts the requested sample, giving single-voice replacement/retrigger
semantics.

## Placement sequence

Assembly in `FUN_12dc_01c4` proves that ordinary placement (that is, after the
separate successful-DUMP return) starts event 0 at `12dc:0246..024e` before any
of the action-table queries. The terminal branch starts a second event after
the queries: rejection calls event 0 again at `12dc:0390..039e`, while
acceptance calls event 1 at `12dc:03a2..03ae`. Thus the exact command sequences
are **`[0, 1]` for acceptance** and **`[0, 0]` for rejection**. Event 0 is not a
rejection-only call.

These calls are not mixed concurrently by the original common sound routine.
For each call, `FUN_1fde_04ec` checks the active-sample state through
`FUN_210a_023e`, calls `FUN_210a_02c3` to stop the active sample, then constructs
the 11000 Hz request and calls `FUN_210a_0257` to start the new one
(`1fde:04ec..0548`). Consequently the second command replaces the first. The
first sample can begin during the intervening placement-query work, but it is
not allowed to continue underneath the second sample.

The native host preserves both properties. `ShoeGame` invokes an optional sound
sink directly at each recovered call site while retaining its event history for
portable diagnostics. The Win32 host drains that history without replaying it.
`WindowsAudio` explicitly calls `PlaySound(NULL, NULL, 0)` before each
`SND_MEMORY | SND_ASYNC` start instead of relying on implicit replacement.

## Effective playback length

`FUN_188f_0002` starts its filename-table cursor at `DS:0866` and advances it
by two bytes per entry. At `188f:00a9` it compares that cursor with `DS:086e`.
For cursor values below `086e`—exactly entries 0 through 3—the `SHR`/`RCR` pair
at `00b0..00b7` shifts the stored 32-bit sample length right by one before the
handle is constructed. Entries 4 and later branch around the shift and retain
their full archive extent.

The native SND preparation applies that same rule: `NO_PLUNK.SND` is prepared
as 848 of 1696 raw bytes, `OKAY.SND` as 1446 of 2892, and `CRYSTAL.SND` as 4802
of 9604. Event 2 is the empty table entry. Events 4 and later remain full
length.

| id | member | proven call-site meaning |
|---:|---|---|
| 0 | `no_plunk.snd` | placement attempt; called again on rejected query |
| 1 | `okay.snd` | accepted action |
| 2 | empty | intentionally silent table entry |
| 3 | `crystal.snd` | completed group |
| 4 | `door.snd` | successful DUMP entry |
| 5 | `smgap.snd` | left click with no selectable belt object |
| 6 | `click3.snd` | selected-piece selector advance, including DUMP height normalization |
| 7 | `bounce.snd` | DUMP exit/requeue |
| 8 | `pickup.snd` | successful belt-piece selection |

Loss and whole-puzzle completion bypass this table: the result branches load and
play `strike.snd` and `alert.snd`, respectively. The port exposes these direct
samples as dispatcher ids 9 and 10 solely for its host backend.
