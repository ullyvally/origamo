# GL00_ITM resource format

## Container inventory result

`GL00_ITM.000` contains 118 members. 117 use the established four-byte expanded
size plus PKWARE DCL stream. `DOG.ITM` is stored raw. Every expanded payload,
including raw `DOG.ITM`, validates the same envelope:

```text
+00  uint16_le count
+02  count records, exactly 12 bytes each
```

All member extents satisfy `expanded_size == 2 + 12*count`. Field semantics remain UNKNOWN.

## Complete member inventory

| member | stored offset | stored size | expanded size | records | storage | code reference |
|---|---:|---:|---:|---:|---|---|
| `A.ITM` | `0x93a` | 454 | 1514 | 126 | DCL | UNKNOWN |
| `ALIEN.ITM` | `0xb00` | 156 | 422 | 35 | DCL | UNKNOWN |
| `APPLE.ITM` | `0xb9c` | 133 | 362 | 30 | DCL | UNKNOWN |
| `ARROW.ITM` | `0xc21` | 176 | 458 | 38 | DCL | UNKNOWN |
| `BABEL.ITM` | `0xcd1` | 181 | 506 | 42 | DCL | UNKNOWN |
| `BARN.ITM` | `0xd86` | 202 | 650 | 54 | DCL | UNKNOWN |
| `BASIC.ITM` | `0xe50` | 262 | 734 | 61 | DCL | UNKNOWN |
| `BRICKS.ITM` | `0xf56` | 462 | 1514 | 126 | DCL | UNKNOWN |
| `BRONTO.ITM` | `0x1124` | 462 | 1514 | 126 | DCL | UNKNOWN |
| `BUG.ITM` | `0x12f2` | 201 | 566 | 47 | DCL | UNKNOWN |
| `C.ITM` | `0x13bb` | 129 | 338 | 28 | DCL | UNKNOWN |
| `CAT.ITM` | `0x143c` | 134 | 362 | 30 | DCL | UNKNOWN |
| `CAT2.ITM` | `0x14c2` | 175 | 506 | 42 | DCL | UNKNOWN |
| `CHICKEN.ITM` | `0x1571` | 126 | 362 | 30 | DCL | UNKNOWN |
| `CIG.ITM` | `0x15ef` | 125 | 410 | 34 | DCL | UNKNOWN |
| `CLICK.ITM` | `0x166c` | 276 | 902 | 75 | DCL | UNKNOWN |
| `CROSWORD.ITM` | `0x1780` | 201 | 626 | 52 | DCL | UNKNOWN |
| `CURL.ITM` | `0x1849` | 128 | 362 | 30 | DCL | UNKNOWN |
| `DESTINY.ITM` | `0x18c9` | 125 | 362 | 30 | DCL | UNKNOWN |
| `DIAMOND.ITM` | `0x1946` | 125 | 290 | 24 | DCL | UNKNOWN |
| `DIAMS2.ITM` | `0x19c3` | 194 | 482 | 40 | DCL | UNKNOWN |
| `DIZZY.ITM` | `0x1a85` | 419 | 1514 | 126 | DCL | UNKNOWN |
| `DOG.ITM` | `0x1c28` | 314 | 314 | 26 | raw | UNKNOWN |
| `DRAGON.ITM` | `0x1d62` | 123 | 314 | 26 | DCL | UNKNOWN |
| `DSRTSTRM.ITM` | `0x1ddd` | 178 | 506 | 42 | DCL | UNKNOWN |
| `EYE.ITM` | `0x1e8f` | 153 | 422 | 35 | DCL | UNKNOWN |
| `EZ.ITM` | `0x1f28` | 157 | 434 | 36 | DCL | UNKNOWN |
| `FALSE.ITM` | `0x1fc5` | 144 | 362 | 30 | DCL | UNKNOWN |
| `FIRE.ITM` | `0x2055` | 187 | 566 | 47 | DCL | UNKNOWN |
| `FISH.ITM` | `0x2110` | 222 | 698 | 58 | DCL | UNKNOWN |
| `FISHES.ITM` | `0x21ee` | 209 | 554 | 46 | DCL | UNKNOWN |
| `FRACTAL.ITM` | `0x22bf` | 291 | 902 | 75 | DCL | UNKNOWN |
| `FRAME1.ITM` | `0x23e2` | 231 | 578 | 48 | DCL | UNKNOWN |
| `GIRAF.ITM` | `0x24c9` | 172 | 470 | 39 | DCL | UNKNOWN |
| `GODSEYE.ITM` | `0x2575` | 149 | 458 | 38 | DCL | UNKNOWN |
| `GOLF.ITM` | `0x260a` | 177 | 470 | 39 | DCL | UNKNOWN |
| `GULLS.ITM` | `0x26bb` | 185 | 458 | 38 | DCL | UNKNOWN |
| `GUN.ITM` | `0x2774` | 113 | 362 | 30 | DCL | UNKNOWN |
| `HAPPY.ITM` | `0x27e5` | 196 | 578 | 48 | DCL | UNKNOWN |
| `HEAVEN.ITM` | `0x28a9` | 190 | 542 | 45 | DCL | UNKNOWN |
| `JACOB.ITM` | `0x2967` | 184 | 566 | 47 | DCL | UNKNOWN |
| `JEWEL.ITM` | `0x2a1f` | 210 | 674 | 56 | DCL | UNKNOWN |
| `JUMP.ITM` | `0x2af1` | 116 | 314 | 26 | DCL | UNKNOWN |
| `LEFT.ITM` | `0x2b65` | 181 | 542 | 45 | DCL | UNKNOWN |
| `LEG.ITM` | `0x2c1a` | 152 | 458 | 38 | DCL | UNKNOWN |
| `LEGS.ITM` | `0x2cb2` | 162 | 446 | 37 | DCL | UNKNOWN |
| `LINES.ITM` | `0x2d54` | 284 | 758 | 63 | DCL | UNKNOWN |
| `MASK.ITM` | `0x2e70` | 160 | 410 | 34 | DCL | UNKNOWN |
| `MOEBIUS.ITM` | `0x2f10` | 169 | 446 | 37 | DCL | UNKNOWN |
| `NAMBUT.ITM` | `0x2fb9` | 149 | 362 | 30 | DCL | UNKNOWN |
| `NINJA.ITM` | `0x304e` | 196 | 530 | 44 | DCL | UNKNOWN |
| `NOTE.ITM` | `0x3112` | 449 | 1514 | 126 | DCL | UNKNOWN |
| `OLYMPIC.ITM` | `0x32d3` | 136 | 362 | 30 | DCL | UNKNOWN |
| `ORIGAMO.ITM` | `0x335b` | 129 | 362 | 30 | DCL | UNKNOWN |
| `PAC.ITM` | `0x33dc` | 180 | 542 | 45 | DCL | UNKNOWN |
| `PAIN.ITM` | `0x3490` | 208 | 542 | 45 | DCL | UNKNOWN |
| `PEACE.ITM` | `0x3560` | 127 | 362 | 30 | DCL | UNKNOWN |
| `PEGS.ITM` | `0x35df` | 119 | 362 | 30 | DCL | UNKNOWN |
| `PENCIL.ITM` | `0x3656` | 182 | 650 | 54 | DCL | UNKNOWN |
| `PHOTOS.ITM` | `0x370c` | 267 | 734 | 61 | DCL | UNKNOWN |
| `PIG.ITM` | `0x3817` | 139 | 386 | 32 | DCL | UNKNOWN |
| `PORK.ITM` | `0x38a2` | 185 | 578 | 48 | DCL | UNKNOWN |
| `PORT.ITM` | `0x395b` | 225 | 650 | 54 | DCL | UNKNOWN |
| `PUZ1.ITM` | `0x3a3c` | 115 | 314 | 26 | DCL | UNKNOWN |
| `PUZ2.ITM` | `0x3aaf` | 148 | 386 | 32 | DCL | UNKNOWN |
| `PUZ3.ITM` | `0x3b43` | 222 | 590 | 49 | DCL | UNKNOWN |
| `PUZ4.ITM` | `0x3c21` | 250 | 722 | 60 | DCL | UNKNOWN |
| `PUZ5.ITM` | `0x3d1b` | 163 | 434 | 36 | DCL | UNKNOWN |
| `PUZ6.ITM` | `0x3dbe` | 124 | 242 | 20 | DCL | UNKNOWN |
| `PYRA.ITM` | `0x3e3a` | 255 | 818 | 68 | DCL | UNKNOWN |
| `PYRAMID.ITM` | `0x3f39` | 251 | 734 | 61 | DCL | UNKNOWN |
| `QUESTION.ITM` | `0x4034` | 115 | 266 | 22 | DCL | UNKNOWN |
| `R.ITM` | `0x40a7` | 128 | 350 | 29 | DCL | UNKNOWN |
| `RIGHT.ITM` | `0x4127` | 181 | 542 | 45 | DCL | UNKNOWN |
| `ROOSTER.ITM` | `0x41dc` | 131 | 362 | 30 | DCL | UNKNOWN |
| `RUBIK.ITM` | `0x425f` | 136 | 362 | 30 | DCL | UNKNOWN |
| `SERPENT.ITM` | `0x42e7` | 212 | 566 | 47 | DCL | UNKNOWN |
| `SETI.ITM` | `0x43bb` | 183 | 470 | 39 | DCL | UNKNOWN |
| `SEVEN.ITM` | `0x4472` | 129 | 362 | 30 | DCL | UNKNOWN |
| `SHIP1.ITM` | `0x44f3` | 199 | 542 | 45 | DCL | UNKNOWN |
| `SHOE.ITM` | `0x45ba` | 462 | 1514 | 126 | DCL | UNKNOWN |
| `SIDEWALK.ITM` | `0x4788` | 165 | 506 | 42 | DCL | UNKNOWN |
| `SKIER.ITM` | `0x482d` | 189 | 506 | 42 | DCL | UNKNOWN |
| `SNAKE.ITM` | `0x48ea` | 156 | 422 | 35 | DCL | UNKNOWN |
| `SNAKE2.ITM` | `0x4986` | 154 | 386 | 32 | DCL | UNKNOWN |
| `SNOW.ITM` | `0x4a20` | 138 | 314 | 26 | DCL | UNKNOWN |
| `SPACE.ITM` | `0x4aaa` | 161 | 470 | 39 | DCL | UNKNOWN |
| `SPCMAN.ITM` | `0x4b4b` | 191 | 506 | 42 | DCL | UNKNOWN |
| `SPRAY.ITM` | `0x4c0a` | 175 | 506 | 42 | DCL | UNKNOWN |
| `SQUARE.ITM` | `0x4cb9` | 118 | 362 | 30 | DCL | UNKNOWN |
| `SQUARE2.ITM` | `0x4d2f` | 194 | 590 | 49 | DCL | UNKNOWN |
| `STAIR.ITM` | `0x4df1` | 421 | 1514 | 126 | DCL | UNKNOWN |
| `STOP.ITM` | `0x4f96` | 133 | 362 | 30 | DCL | UNKNOWN |
| `STORM.ITM` | `0x501b` | 252 | 734 | 61 | DCL | UNKNOWN |
| `T.ITM` | `0x5117` | 119 | 362 | 30 | DCL | UNKNOWN |
| `TADPOLE.ITM` | `0x518e` | 197 | 566 | 47 | DCL | UNKNOWN |
| `TEEPEES.ITM` | `0x5253` | 196 | 518 | 43 | DCL | UNKNOWN |
| `TEETH.ITM` | `0x5317` | 236 | 770 | 64 | DCL | UNKNOWN |
| `TILE.ITM` | `0x5403` | 444 | 1514 | 126 | DCL | UNKNOWN |
| `TRANSFRM.ITM` | `0x55bf` | 193 | 518 | 43 | DCL | UNKNOWN |
| `TREE.ITM` | `0x5680` | 130 | 362 | 30 | DCL | UNKNOWN |
| `TREES.ITM` | `0x5702` | 197 | 602 | 50 | DCL | UNKNOWN |
| `TRIANGLE.ITM` | `0x57c7` | 127 | 362 | 30 | DCL | UNKNOWN |
| `TRIDENT.ITM` | `0x5846` | 113 | 314 | 26 | DCL | UNKNOWN |
| `TRUE.ITM` | `0x58b7` | 145 | 362 | 30 | DCL | UNKNOWN |
| `UFO.ITM` | `0x5948` | 163 | 410 | 34 | DCL | UNKNOWN |
| `UP.ITM` | `0x59eb` | 183 | 542 | 45 | DCL | UNKNOWN |
| `USFLAG.ITM` | `0x5aa2` | 234 | 770 | 64 | DCL | UNKNOWN |
| `VAN.ITM` | `0x5b8c` | 122 | 362 | 30 | DCL | UNKNOWN |
| `VERYHARD.ITM` | `0x5c06` | 350 | 1010 | 84 | DCL | UNKNOWN |
| `WELL.ITM` | `0x5d64` | 137 | 434 | 36 | DCL | UNKNOWN |
| `WILD1.ITM` | `0x5ded` | 214 | 626 | 52 | DCL | UNKNOWN |
| `WISE.ITM` | `0x5ec3` | 126 | 362 | 30 | DCL | UNKNOWN |
| `WOM_SUN.ITM` | `0x5f41` | 112 | 242 | 20 | DCL | UNKNOWN |
| `WRENCH.ITM` | `0x5fb1` | 259 | 698 | 58 | DCL | UNKNOWN |
| `YINYAN.ITM` | `0x60b4` | 192 | 626 | 52 | DCL | UNKNOWN |
| `YORK.ITM` | `0x6174` | 262 | 902 | 75 | DCL | UNKNOWN |
| `YOU.ITM` | `0x627a` | 111 | 362 | 30 | DCL | UNKNOWN |

## Twelve-byte record

| offset | size | interpretation | evidence | confidence |
|---:|---:|---|---|---|
| `00` | 2 | `field_00` | invariant structural extraction only | unknown |
| `02` | 2 | `field_02` | same | unknown |
| `04` | 2 | `field_04` | same | unknown |
| `06` | 2 | `field_06` | same | unknown |
| `08` | 2 | `field_08` | same | unknown |
| `0a` | 2 | `field_0a` | same | unknown |

Across real assets, repeated values alone are not used to name fields. Task 7
located the executable-side transformation in `FUN_188f_0350`: it copies each
12-byte record into a 30-byte runtime record at `DS:85e6`, doubles words `+04`
and `+06`, and records the count at `DS:9ba6`. `FUN_1000_0466` then proves that
`+00/+02` jointly index a five-wide image table, `+04/+06` are scaled image
anchors, and `+0a == ffff` excludes a record from setup. See
`itm-loaders.md` and `itm-consumers.md`. Other semantics remain UNKNOWN, so
`cpp/tools/itmdump` continues to print neutral field names.
