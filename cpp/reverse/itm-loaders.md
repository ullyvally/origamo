# ITM load path

## Confirmed caller and generated name

`FUN_1723_1214` is the only confirmed `.ITM` load caller. At
`1723:13f4-144a` (listing lines 14518-14587), it indexes a near-pointer table
at `DS:0574` with `2 * DS:075a`, copies that NUL-terminated base name into a
500-byte stack buffer, appends the literal at `DS:2a3c`, and passes the buffer
to `FUN_188f_0350`. The executable data relocation maps that literal to
`DS:2eab`; direct executable-string inspection identifies it as `.itm`.
Consequently the requested member is exactly:

```text
name_table[DS:075a] + ".itm"
```

Raw-MZ recovery now maps `DS:0574` to 119 near pointers. The complete ordinal-to-ITM mapping is listed in `level-resource-table.md`; it includes the concrete ordinal 14 to `SHOE.ITM` binding.

## Loader

| address | Ghidra name | inputs/output | behavior | confidence |
|---|---|---|---|---|
| `188f:0350` | `FUN_188f_0350` | near filename pointer; no useful return | Calls `FUN_1d53_02d0`; reads the first word as count; expands 12-byte source records into 30-byte records at `DS:85e6`; stores count at `DS:9ba6`; frees the expanded allocation with `FUN_1df2_0794`. Listing `188f:0358-0412`. | confirmed |
| `1d53:02d0` | `FUN_1d53_02d0` | filename and local metadata pointer; far allocated result | Existing glue analysis proves GL00 lookup/read and the size-prefixed PKWARE DCL path used by 117 ITMs; raw `DOG.ITM` follows the already documented raw exception. | confirmed |

The caller does not retain the expanded DCL buffer. Ownership ends in
`FUN_188f_0350` at `188f:0407-0412`; the durable form is the fixed data-segment
array at `DS:85e6`.

## Call graph

```text
FUN_1723_1214 (1723:13f4)
  -> table DS:0574[DS:075a]
  -> append DS:2a3c ".itm"
  -> FUN_188f_0350
       -> FUN_1d53_02d0 (GL00 lookup/read/DCL expansion)
       -> 12-byte -> 30-byte transformation at DS:85e6
       -> FUN_1df2_0794 (free expanded source)
  -> FUN_1723_1180 (reset runtime field +08)
  -> FUN_1000_0466 (resolve image pointers and draw records)
  -> FUN_12dc_09d4 (interactive engine loop)
```

## Static table recovery correction

The earlier Ghidra-only analysis could not populate `DS:0574`; the raw MZ
mapping now does. It is exactly 119 pointers and maps all ordinals in
`level-resource-table.md`. Three duplicate basenames yield 116 distinct
referenced members; `DOG.ITM` and `LEG.ITM` are the only archive members not
referenced by this table.
