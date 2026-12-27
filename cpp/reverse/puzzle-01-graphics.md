# Puzzle 01 graphics — ordinal 14

For the normal `DS:7714==0` branch, ordinal 14 selects setup basename
`buddha2`. `FUN_16e5_0238` constructs numbered `.cep` names; the matching
original members are `BUDDHA20.CEP`, `BUDDHA21.CEP`, and `BUDDHA22.CEP` in
`GL00_CEP.000`. The same setup loads `game.pal` (`DS:2a41`) through the
established palette loader.

`FUN_1000_0466` maps each active SHOE runtime record through
`DS:7ad4[(field_02*5)+field_00]`, applies the embedded CEP origin at `+08/+0a`,
and registers its draw object. ITM `+04/+06` supply doubled logical anchors.
This proves data-driven placement; no coordinates are guessed.

The exact embedded keys assigned to every `DS:7ad4` slot, layer ordering among
all 126 records, and the alternate `DS:7714!=0` presentation remain UNKNOWN.
