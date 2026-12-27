# Gameplay case 01: statically reachable ordinal 14

## Complete proved binding

```text
initialized record 0 at DS:1aa8
  -> graph link +04 = record 2
  -> record 2: +0e=1, +0a=14
  -> ordinal selector writes DS:075a=14
  -> DS:0574[14] = "shoe"
  -> generated SHOE.ITM
  -> DS:0662[14] = "Shoe"
  -> DS:0760[14] = "origam10.xmi"
  -> FUN_188f_0350
  -> 126 transformed runtime records at DS:85e6
  -> FUN_1000_0466 image binding
  -> FUN_12dc_09d4 interaction loop
```

`SHOE.ITM` is DCL-framed in `GL00_ITM.000`, stored at offset `0x44f3`, stored
length 462, expanded length 1514 (`2 + 126*12`). These facts are independently
validated by the archive directory and `itmdump`.

## Graphics and palette

For `DS:7714==0`, the overlapping setup-name window selects `buddha2` at
ordinal 14. `FUN_1000_0508` passes it into `FUN_16e5_03d0`, whose downstream
code constructs numbered CEP names. Original members `BUDDHA20.CEP`,
`BUDDHA21.CEP`, and `BUDDHA22.CEP` exist in `GL00_CEP.000`. The setup path
loads `game.pal` from `DS:2a41`. The `DS:7714!=0` alternative does not execute
that loader wrapper, so its graphics provenance remains UNKNOWN.

## Mechanics status

The common four-query action table, proximity tests, numeric state mutations, and success predicate are proven. Success requires every active record to satisfy `+08 == +00 + 1`. The visual meaning of SHOE record classes and the complete moving-object/animation initialization remain UNKNOWN. No gameplay rules are inferred from the display label.
