# ITM consumers

## On-disk to runtime transformation

`FUN_188f_0350` (`188f:039c-03f6`) processes exactly `DS:9ba6` records. It
advances the source by `0x0c` and destination by `0x1e`. All six source words
are copied, but source words `+04` and `+06` are shifted left once before the
copy. The source allocation is then freed.

| disk offset | runtime offset | proven treatment | confidence |
|---:|---:|---|---|
| `+00` | `+00` | copied unchanged | confirmed |
| `+02` | `+02` | copied unchanged | confirmed |
| `+04` | `+04` | multiplied by two in-place, then copied | confirmed |
| `+06` | `+06` | multiplied by two in-place, then copied | confirmed |
| `+08` | `+08` | copied unchanged | confirmed |
| `+0a` | `+0a` | copied unchanged | confirmed |

## Runtime consumer table

| address | role demonstrated by code | relevant accesses | confidence |
|---|---|---|---|
| `1000:0466` | Resolve a visible record to an image and register a draw object. | Skips `+0a == -1`; computes `(word[1] * 5 + word[0]) * 4`; reads a far image pointer from `DS:7ad4`; stores it at runtime `+10/+12`; subtracts image header `+08/+0a` from runtime `+04/+06` into `+0c/+0e`; calls `FUN_18d0_03a6`. | confirmed |
| `12dc:0002` | Search records near a supplied `(x,y)` and apply a caller-supplied category/direction test. | Iterates 30-byte records; ignores `+0a == -1`; accepts absolute differences from runtime `+04/+06` below 16; branches on `+08`, `+00`, and parameter 3. | confirmed |
| `12dc:01c4` | Handle one interactive action against up to four neighboring 32-pixel sample positions. | Calls `FUN_12dc_0002` at `(x,y)`, `(x+32,y)`, `(x,y+32)`, `(x+32,y+32)` using values from `DS:185c`; mutates runtime `+08`; may set `DS:84b0=1`. | confirmed |
| `1723:10da` | Re-register/reset draw state. | For records with `+0a != -1`, clears resolved image pointer `+10/+12`, copies `+00/+02` into draw coordinates `+0c/+0e`, then calls `FUN_18d0_0172`. | confirmed |
| `1723:1180` | Reset a mutable per-record word. | Sets runtime `+08=0` for every record with `+0a != -1`. | confirmed |
| `12dc:09d4` | Common interactive loop after ITM and graphics setup. | Polls input; bit 0 of `DS:ada6` reaches `FUN_12dc_01c4`; completion state is `DS:84b0==1`; cleanup hides active record draw entries. | confirmed |

## Semantic limits

The arithmetic proves that disk `+04/+06` are half-scale coordinates used as
logical x/y anchors after doubling. Disk `+00/+02` jointly select one of a
five-wide image-pointer table. Disk `+0a == ffff` means that the record is
excluded from graphics/collision setup. Meanings for other `+0a` values and a
general semantic name for `+08` remain **UNKNOWN**. The code is shared by many
levels, so these facts do not by themselves identify any puzzle.
