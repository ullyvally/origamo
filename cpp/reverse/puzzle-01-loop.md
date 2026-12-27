# Puzzle 01 loop — ordinal 14 / SHOE.ITM

The chosen case is the statically reachable record-2 ordinal 14 binding. Its
common execution path is:

```text
FUN_1723_1214:
    DS:075a = 14
    filename = DS:0574[14] + ".itm"       // shoe.itm
    FUN_188f_0350(filename)               // 126 records
    FUN_1723_1180()
    if DS:7714 == 0:
        FUN_1000_0508(DS:0492[14])        // "buddha2"
    clear logical 640 x 400 surface
    FUN_1000_0466()
    FUN_1fde_03b6(DS:0760[14], 0)         // origam10.xmi
    FUN_12dc_09d4()
    cleanup
```

`FUN_12dc_09d4` polls `FUN_1a94_2501`, handles the proven mouse-state branches,
advances runtime objects with `FUN_12dc_0918`, invokes `FUN_12dc_01c4`, and
exits when `DS:84b0` becomes nonzero. Its `DS:84b0==1` branch performs
successful accounting. The precise SHOE-specific condition leading there is
still UNKNOWN.
