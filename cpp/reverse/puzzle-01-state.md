# Puzzle 01 runtime state

`SHOE.ITM` supplies 126 records. The common loader expands these into the fixed array at `DS:85e6`, with count 126 at `DS:9ba6` and 30-byte stride.

| runtime offset | size | operation | confidence |
|---:|---:|---|---|
| `+00..+0a` | 12 | transformed ITM words (see `puzzle-01-itm.md`) | confirmed |
| `+0c` | 2 | draw x computed as scaled `+04` minus embedded-image origin `+08` | confirmed |
| `+0e` | 2 | draw y computed as scaled `+06` minus embedded-image origin `+0a` | confirmed |
| `+10/+12` | 4 | far pointer to resolved embedded CEP image | confirmed |
| `+14..+1d` | 10 | working fields used by later engine paths; complete layout UNKNOWN | unknown |

Initialization is deterministic at this layer: the ITM records are copied,
coordinates doubled, mutable `+08` reset, then images resolved. Later code also creates moving 40-byte runtime objects through `FUN_12dc_08ae` and `FUN_12dc_0918`. Their exact initial sequence depends on random calls and difficulty values; the full SHOE starting timeline remains **UNKNOWN**.

## Task 9 ordinal-specific values

Expanded `TUNE.DAT` documents ordinal 14 as BELT=0, SPEED=0, SPACING=80.
Therefore the initial call to `FUN_12dc_08ae` creates zero 40-byte moving
objects. SHOE has 38 active static records and 88 sentinel-inactive records.
The first dynamic spawn occurs only after the 200 update warm-up and countdown
5; its type depends on unresolved RNG state. See `puzzle-moving-objects.md`.
