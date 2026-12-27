# Completed-group rendering

## Resource provenance

`FUN_188f_0002` opens `CRYSTAL.CEP` (the literal at `DS:2afd`) and resolves the
key list at `DS:2b9e`, `0|1|2|3|4|#`, into the five-entry far-pointer table at
`DS:9bba`. The member is stored in `GL00_CEP.001`.

This table is distinct from `DS:7ad4`, the 30-entry `OUTLINES.CEP` table used
for initial static records. Earlier port notes and code incorrectly described
`DS:9bba` as an OUTLINES table.

## Completion descriptor

For every active member of the completed `field_02` group, `12dc:0536..059e`
constructs the standard 18-byte draw descriptor:

| descriptor field | recovered value |
| --- | --- |
| x | runtime `field_04` minus CRYSTAL image header `+08` origin |
| y | runtime `field_06` minus CRYSTAL image header `+0a` origin |
| image far pointer | `DS:9bba[field_00]` |
| registration | `FUN_18d0_03a6` |

The index is **only `field_00`**. It is not `field_02*5+field_00`, `field_08`,
or an OUTLINES completed offset. Keys 0 through 4 are therefore the proven
metal/crystal fill resources.

## Why the fill appears

The accepted moving-piece descriptor is registered at `12dc:03d1..0406`.
After mutations establish group completion, the CRYSTAL descriptors are
registered at `0522..0599`. Draw-manager insertion order consequently places
the crystal records after and over the colored accepted pieces. There is no
palette recoloring, guessed fill, or removal of the earlier descriptor in this
path. Registrations persist with the level draw manager.

The old Windows compositor was wrong in two independent ways: it resolved the
completion image as `OUTLINES[field_02*5+field_00]`, and it rendered all group
records before all placed pieces. The port now loads CRYSTAL keys 0..4 and
keeps accepted-piece and completion records in one chronological registration
list.

## Feedback call

`FUN_188f_02ee(3)` is audio-only. At `188f:02f2..031c`, when global audio enable
`DS:087c` is nonzero, it indexes two sound-handle tables with `3*4` and calls
`FUN_1fde_04ec`. It neither changes draw state nor the palette.
