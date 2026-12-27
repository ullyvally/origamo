# Palette filename associations

## Literal inventory

The executable/data evidence establishes the literals, but not by itself the
screen that consumes each one.

| PAL literal | executable file offset | mapped DS offset | recovered association | confidence |
|---|---:|---:|---|---|
| `B_JACK.PAL` | `0x19d??` | **UNKNOWN** | **UNKNOWN** | unknown |
| `CREDIT.PAL` | `0x1a228` | `30d7` | **UNKNOWN** | unknown |
| `CREDIT3.PAL` | `0x1a234` | `30e3` | **UNKNOWN** | unknown |
| `DEST4.PAL` | `0x1a2e4` | `3193` | **UNKNOWN** | unknown |
| `EGYPT.PAL` | `0x19e75` | `2d24` | passed directly to `FUN_1d53_02d0` by `FUN_19a7_000e` | confirmed load; screen context unknown |
| `ETITLE.PAL` | `0x19f87` | `2e36` | four-band title, as proved below | confirmed |
| `GAME.PAL` | `0x1a001` | `2eb0` | **UNKNOWN** | unknown |
| `HI.PAL` | `0x1a320` | `31cf` | **UNKNOWN** | unknown |
| `QQP.PAL` | `0x1a2cb` | `317a` | early QQP presentation is observed, but the exact call is **UNKNOWN** | probable |
| `SELSCRN.PAL` | `0x179bf` | `086e` | **UNKNOWN** | unknown |

`B_JACK.PAL`'s exact file/DS address is left **UNKNOWN** here rather than
reconstructed from ordering alone.

## Confirmed title association

`GL00_PAL.000` has `ETITLE.PAL` at stored offset 3630 and length 747.  In a
DOSBox `strace` of the unmodified game:

1. the PAL archive is opened;
2. a read ends at byte 3630 (the exact member boundary);
3. the next buffered read begins with the four-byte expanded size and DCL bytes
   at offset 3630;
4. the game then opens `GL00_CEP.012` and reads the stored extents containing
   `TITLE0.CEP` through `TITLE3.CEP`.

This is runtime file-offset evidence, not a name-based inference. The title
frame then appears. Therefore `ETITLE.PAL` is the proven title palette.

The installed palette is not static in the captured title frame: the stable DOS
capture has darker RGB values than direct `value*4` expansion (for example the
diagnostic background is `(12,12,12)`, while the capture is `(8,8,8)`). The
exact fade/intensity transform active at capture time is **UNKNOWN**. It must not
be folded into the PAL file format.

## Task 5: `SELSCRN.PAL`

Inside `FUN_10af_1446`, the decompiler pointer `03ff` plus the independently
repeatable local displacement `046f` resolves to DS:`086e`, literal
`selscrn.pal`. The same function resolves `03fa + 046f` to `seln`, calls the
four-band composer, and passes the palette object to the fade routine
`FUN_1e83_02c8`. The `SELN`/`SELSCRN.PAL` association is therefore confirmed by
control flow rather than filenames alone.

## Task 5.1 startup and scoreboard correlations

Within their function-local displaced-pointer groups, `FUN_1979_00ae` correlates
with `QQP.PAL`/`qqp`, `FUN_1723_0ebe` directly resolves `ETITLE.PAL`/`title`,
`FUN_1937_000e` correlates with `DEST4.PAL`/`dest4`, and `FUN_19b8_000c`
resolves `HI.PAL`/`hiscore`. Runtime order confirms the first three screen roles;
the observed PLAY scoreboard confirms the fourth. Confidence is confirmed for
ETITLE and HI, probable for the two pointer-damaged presentation pairs.
