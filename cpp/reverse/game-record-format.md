# Sixteen-byte gameplay/navigation record

## Addressing and provenance

`FUN_1723_0366` copies records in 16-byte strides from the initialized template
area at DS:`1aa8` into three mode-owned tables (`76c6`, `7acc`, `7720`).
`FUN_1723_0c82` later restores player-specific mode data through a separately
constructed filename; the shared `SAVE.DAT` loader does not contain these tables.
Current record is addressed as `DS:9b68 + 16 * DS:[9ade + 2*mode]` in `FUN_13c9_284a`.

| offset | size | signed use | readers/writers | observed code values | interpretation | confidence |
|---:|---:|---|---|---|---|---|
| `+00` | 2 | compared to zero; otherwise used as unsigned/nonnegative table index | `FUN_13c9_284a` reads and writes current index from it | `0` sentinel or another record number | graph link selected by movement mask `08h`; compass direction UNKNOWN | confirmed link semantics |
| `+02` | 2 | same | same | `0` or record number | graph link selected by mask `04h`; direction UNKNOWN | confirmed link semantics |
| `+04` | 2 | same | same | `0` or record number | graph link selected by mask `01h`; direction UNKNOWN | confirmed link semantics |
| `+06` | 2 | same | same | `0` or record number | graph link selected by mask `02h`; direction UNKNOWN | confirmed link semantics |
| `+08` | 2 | UNKNOWN | copied/persisted; no isolated semantic use recovered | UNKNOWN | UNKNOWN | unknown |
| `+0a` | 2 | arithmetic `-1/+1`; used as an index | `FUN_13c9_1fda` reads it; format strings use adjacent ordinals | nonzero values required by neighboring-choice construction | level/state ordinal associated with this record | probable |
| `+0c` | 2 | UNKNOWN | copied/persisted; no isolated semantic use recovered | UNKNOWN | UNKNOWN | unknown |
| `+0e` | 2 | signed comparisons include `-1`; exact equality for `0`, `1`, `42h` | `FUN_13c9_284a`, resume fixup, `FUN_13c9_11ec` dispatch | `-1`, `0`, `1`, `2`..`8`, `0ah`, `42h`, others possible | navigation action/state selector; detailed table in `game-record-state.md` | confirmed role, partial meanings |

The four links are verified by state mutation, not visual orientation: after a
corresponding navigation bit is selected, the code copies that field into the
mode's saved current-record index and redraws the new record. Assigning north,
south,east,or west to offsets would be unsupported.

## Static template recovery

The DS mapping exposes `DS:1aa8`. `FUN_1723_0366` copies exactly `0x320` bytes
from it in 16-byte strides, proving 50 initialized records. The same template
is copied into the mode-owned Basic/Master tables when requested and always
into the Adventure table; it is not three consecutive mode-specific source
groups. Every raw record is listed in `initial-game-records.md`.
