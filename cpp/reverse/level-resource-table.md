# Level resource, display-name, and music tables

## Extents and indexing

`DS:0574` ends at `DS:0662`: `0xee / 2 = 119` near pointers, ordinals 0–118. `FUN_1723_1214` indexes it with `DS:075a` and appends `.itm`. `DS:0662` likewise has 119 valid parallel pointers through `DS:074f`; `FUN_1000_0508` indexes it using the same `DS:075a`, proving the parallel display-name relationship. `DS:0760` occupies the 256 bytes before the known global at `DS:0860`, giving 128 valid XMI pointers; only entries 0–118 have a matching known level ordinal. Entries 119–127 are valid strings but their use is UNKNOWN.

## Cardinalities and discrepancy

* ordinal entries: **119**
* case-insensitive unique basenames: **116**
* duplicate mappings: **{'snake': [17, 64], 'gulls': [29, 87], 'teeth': [52, 96]}**
* distinct referenced ITMs: **116**
* archive ITMs not referenced: **DOG.ITM, LEG.ITM**
* table references missing from archive: **none**

The 119-to-118 discrepancy is therefore exact: three duplicate ordinal mappings (`SNAKE`, `GULLS`, and `TEETH`) reduce 119 ordinals to 116 distinct referenced members, while `DOG.ITM` and `LEG.ITM` are the two unreferenced archive members (`116 + 2 = 118`).

## Complete parallel table

| ordinal | DS:0574 pointer | basename / ITM | exists | DS:0662 pointer | display name | DS:0760 pointer | XMI |
|---:|---:|---|---|---:|---|---:|---|
| 0 | `0b46` | `arrow` / `ARROW.ITM` | yes | `0e0b` | Arrow | `116c` | `origam5.xmi` |
| 1 | `0b4c` | `diamond` / `DIAMOND.ITM` | yes | `0e11` | Diamond | `1178` | `origam6.xmi` |
| 2 | `0b54` | `square` / `SQUARE.ITM` | yes | `0e19` | Crate | `1184` | `origam7.xmi` |
| 3 | `0b5b` | `square2` / `SQUARE2.ITM` | yes | `0e1f` | Painting | `1190` | `origam8.xmi` |
| 4 | `0b63` | `t` / `T.ITM` | yes | `0e28` | 'T' | `119c` | `origam9.xmi` |
| 5 | `0b65` | `wild1` / `WILD1.ITM` | yes | `0e2c` | Wild One | `11a8` | `origam10.xmi` |
| 6 | `0b6b` | `chicken` / `CHICKEN.ITM` | yes | `0e35` | Chicken | `11b5` | `origam4.xmi` |
| 7 | `0b73` | `cat` / `CAT.ITM` | yes | `0e3d` | Cat | `11c1` | `origam12.xmi` |
| 8 | `0b77` | `ufo` / `UFO.ITM` | yes | `0e41` | U.F.O. | `11ce` | `origam4.xmi` |
| 9 | `0b7b` | `mask` / `MASK.ITM` | yes | `0e48` | Mask | `11da` | `origam9.xmi` |
| 10 | `0b80` | `wrench` / `WRENCH.ITM` | yes | `0e4d` | Wrench | `11e6` | `origam8.xmi` |
| 11 | `0b87` | `happy` / `HAPPY.ITM` | yes | `0e54` | Happy | `11f2` | `origam7.xmi` |
| 12 | `0b8d` | `trees` / `TREES.ITM` | yes | `0e5a` | Trees | `11fe` | `origam5.xmi` |
| 13 | `0b93` | `pig` / `PIG.ITM` | yes | `0e60` | Pig | `120a` | `origam6.xmi` |
| 14 | `0b97` | `shoe` / `SHOE.ITM` | yes | `0e64` | Shoe | `1216` | `origam10.xmi` |
| 15 | `0b9c` | `a` / `A.ITM` | yes | `0e69` | 'A' | `1223` | `origam12.xmi` |
| 16 | `0b9e` | `bronto` / `BRONTO.ITM` | yes | `0e6d` | Brontosaurus | `1230` | `origam7.xmi` |
| 17 | `0ba5` | `snake` / `SNAKE.ITM` | yes | `0e7a` | Snake | `123c` | `origam5.xmi` |
| 18 | `0bab` | `question` / `QUESTION.ITM` | yes | `0e80` | Question | `1248` | `origam6.xmi` |
| 19 | `0bb4` | `transfrm` / `TRANSFRM.ITM` | yes | `0e89` | Transform | `1254` | `origam10.xmi` |
| 20 | `0bbd` | `jump` / `JUMP.ITM` | yes | `0e93` | Jump | `1261` | `origam12.xmi` |
| 21 | `0bc2` | `bricks` / `BRICKS.ITM` | yes | `0e98` | Bricks | `126e` | `origam4.xmi` |
| 22 | `0bc9` | `bug` / `BUG.ITM` | yes | `0e9f` | Bug | `127a` | `origam8.xmi` |
| 23 | `0bcd` | `yinyan` / `YINYAN.ITM` | yes | `0ea3` | Yin and Yan | `1286` | `origam9.xmi` |
| 24 | `0bd4` | `ninja` / `NINJA.ITM` | yes | `0eaf` | Ninja | `1292` | `origam12.xmi` |
| 25 | `0bda` | `crosword` / `CROSWORD.ITM` | yes | `0eb5` | Crossword | `129f` | `origam4.xmi` |
| 26 | `0be3` | `eye` / `EYE.ITM` | yes | `0ebf` | Eye | `12ab` | `origam5.xmi` |
| 27 | `0be7` | `fish` / `FISH.ITM` | yes | `0ec3` | Fish | `12b7` | `origam10.xmi` |
| 28 | `0bec` | `space` / `SPACE.ITM` | yes | `0ec8` | Space | `12c4` | `origam9.xmi` |
| 29 | `0bf2` | `gulls` / `GULLS.ITM` | yes | `0ece` | Gulls | `12d0` | `origam6.xmi` |
| 30 | `0bf8` | `rooster` / `ROOSTER.ITM` | yes | `0ed4` | Rooster | `12dc` | `origam7.xmi` |
| 31 | `0c00` | `fishes` / `FISHES.ITM` | yes | `0edc` | Fishes | `12e8` | `origam8.xmi` |
| 32 | `0c07` | `pork` / `PORK.ITM` | yes | `0ee3` | Porcupine | `12f4` | `origam12.xmi` |
| 33 | `0c0c` | `pyra` / `PYRA.ITM` | yes | `0eed` | Pyra | `1301` | `origam5.xmi` |
| 34 | `0c11` | `usflag` / `USFLAG.ITM` | yes | `0ef2` | Flag | `130d` | `origam8.xmi` |
| 35 | `0c18` | `dragon` / `DRAGON.ITM` | yes | `0ef7` | Dragon | `1319` | `origam10.xmi` |
| 36 | `0c1f` | `diams2` / `DIAMS2.ITM` | yes | `0efe` | Diamonds | `1326` | `origam6.xmi` |
| 37 | `0c26` | `snake2` / `SNAKE2.ITM` | yes | `0f07` | Serpent | `1332` | `origam9.xmi` |
| 38 | `0c2d` | `godseye` / `GODSEYE.ITM` | yes | `0f0f` | God's Eye | `133e` | `origam7.xmi` |
| 39 | `0c35` | `cat2` / `CAT2.ITM` | yes | `0f19` | Felix | `134a` | `origam4.xmi` |
| 40 | `0c3a` | `barn` / `BARN.ITM` | yes | `0f1f` | Barn | `1356` | `origam4.xmi` |
| 41 | `0c3f` | `puz1` / `PUZ1.ITM` | yes | `0f24` | Puzzle 1 | `1362` | `origam9.xmi` |
| 42 | `0c44` | `puz2` / `PUZ2.ITM` | yes | `0f2d` | Puzzle 2 | `136e` | `origam8.xmi` |
| 43 | `0c49` | `puz3` / `PUZ3.ITM` | yes | `0f36` | Puzzle 3 | `137a` | `origam7.xmi` |
| 44 | `0c4e` | `veryhard` / `VERYHARD.ITM` | yes | `0f3f` | Difficult | `1386` | `origam5.xmi` |
| 45 | `0c57` | `puz4` / `PUZ4.ITM` | yes | `0f49` | Puzzle 4 | `1392` | `origam6.xmi` |
| 46 | `0c5c` | `puz5` / `PUZ5.ITM` | yes | `0f52` | Puzzle 5 | `139e` | `origam10.xmi` |
| 47 | `0c61` | `puz6` / `PUZ6.ITM` | yes | `0f5b` | Puzzle 6 | `13ab` | `origam12.xmi` |
| 48 | `0c66` | `trident` / `TRIDENT.ITM` | yes | `0f64` | Trident | `13b8` | `origam5.xmi` |
| 49 | `0c6e` | `ship1` / `SHIP1.ITM` | yes | `0f6c` | Ship | `13c4` | `origam6.xmi` |
| 50 | `0c74` | `frame1` / `FRAME1.ITM` | yes | `0f71` | Framed | `13d0` | `origam7.xmi` |
| 51 | `0c7b` | `rubik` / `RUBIK.ITM` | yes | `0f78` | Rubik's Cube | `13dc` | `origam8.xmi` |
| 52 | `0c81` | `teeth` / `TEETH.ITM` | yes | `0f85` | Teeth | `13e8` | `origam9.xmi` |
| 53 | `0c87` | `teepees` / `TEEPEES.ITM` | yes | `0f8b` | Tee Pees | `13f4` | `origam10.xmi` |
| 54 | `0c8f` | `snow` / `SNOW.ITM` | yes | `0f94` | Snow | `1401` | `origam4.xmi` |
| 55 | `0c94` | `lines` / `LINES.ITM` | yes | `0f99` | Lines | `140d` | `origam12.xmi` |
| 56 | `0c9a` | `wom_sun` / `WOM_SUN.ITM` | yes | `0f9f` | Woman in Sun | `141a` | `origam4.xmi` |
| 57 | `0ca2` | `dsrtstrm` / `DSRTSTRM.ITM` | yes | `0fac` | Desert Storm | `1426` | `origam9.xmi` |
| 58 | `0cab` | `r` / `R.ITM` | yes | `0fb9` | 'R' | `1432` | `origam8.xmi` |
| 59 | `0cad` | `photos` / `PHOTOS.ITM` | yes | `0fbd` | Photos | `143e` | `origam7.xmi` |
| 60 | `0cb4` | `c` / `C.ITM` | yes | `0fc4` | 'C' | `144a` | `origam5.xmi` |
| 61 | `0cb6` | `spcman` / `SPCMAN.ITM` | yes | `0fc8` | Space Man | `1456` | `origam6.xmi` |
| 62 | `0cbd` | `WISE` / `WISE.ITM` | yes | `0fd2` | Wise Men | `1462` | `origam10.xmi` |
| 63 | `0cc2` | `TREE` / `TREE.ITM` | yes | `0fdb` | Forest | `146f` | `origam12.xmi` |
| 64 | `0cc7` | `SNAKE` / `SNAKE.ITM` | yes | `0fe2` | Snake | `147c` | `origam7.xmi` |
| 65 | `0ccd` | `GUN` / `GUN.ITM` | yes | `0fe8` | Gun | `1488` | `origam5.xmi` |
| 66 | `0cd1` | `PORT` / `PORT.ITM` | yes | `0fec` | Port | `1494` | `origam6.xmi` |
| 67 | `0cd6` | `PYRAMID` / `PYRAMID.ITM` | yes | `0ff1` | Pyramid | `14a0` | `origam10.xmi` |
| 68 | `0cde` | `BASIC` / `BASIC.ITM` | yes | `0ff9` | Basics | `14ad` | `origam12.xmi` |
| 69 | `0ce4` | `STORM` / `STORM.ITM` | yes | `1000` | Storm | `14ba` | `origam4.xmi` |
| 70 | `0cea` | `WELL` / `WELL.ITM` | yes | `1006` | Well | `14c6` | `origam8.xmi` |
| 71 | `0cef` | `EZ` / `EZ.ITM` | yes | `100b` | Very Easy | `14d2` | `origam9.xmi` |
| 72 | `0cf2` | `LEGS` / `LEGS.ITM` | yes | `1015` | Legs | `14de` | `origam12.xmi` |
| 73 | `0cf7` | `MOEBIUS` / `MOEBIUS.ITM` | yes | `101a` | Moebius | `14eb` | `origam4.xmi` |
| 74 | `0cff` | `GIRAF` / `GIRAF.ITM` | yes | `1022` | Giraffe | `14f7` | `origam5.xmi` |
| 75 | `0d05` | `UP` / `UP.ITM` | yes | `102a` | Up | `1503` | `origam10.xmi` |
| 76 | `0d08` | `GOLF` / `GOLF.ITM` | yes | `102d` | Golf | `1510` | `origam9.xmi` |
| 77 | `0d0d` | `SETI` / `SETI.ITM` | yes | `1032` | S.E.T.I. | `151c` | `origam6.xmi` |
| 78 | `0d12` | `PAC` / `PAC.ITM` | yes | `103b` | Pac Man | `1528` | `origam7.xmi` |
| 79 | `0d16` | `HEAVEN` / `HEAVEN.ITM` | yes | `1043` | Heaven | `1534` | `origam8.xmi` |
| 80 | `0d1d` | `LEFT` / `LEFT.ITM` | yes | `104a` | Left | `1540` | `origam12.xmi` |
| 81 | `0d22` | `RIGHT` / `RIGHT.ITM` | yes | `104f` | Right | `154d` | `origam5.xmi` |
| 82 | `0d28` | `PAIN` / `PAIN.ITM` | yes | `1055` | Pain | `1559` | `origam8.xmi` |
| 83 | `0d2d` | `FIRE` / `FIRE.ITM` | yes | `105a` | Fire | `1565` | `origam10.xmi` |
| 84 | `0d32` | `TADPOLE` / `TADPOLE.ITM` | yes | `105f` | Tadpole | `1572` | `origam6.xmi` |
| 85 | `0d3a` | `SERPENT` / `SERPENT.ITM` | yes | `1067` | Serpent | `157e` | `origam9.xmi` |
| 86 | `0d42` | `JACOB` / `JACOB.ITM` | yes | `106f` | Ladder | `158a` | `origam7.xmi` |
| 87 | `0d48` | `GULLS` / `GULLS.ITM` | yes | `1076` | Gulls | `1596` | `origam4.xmi` |
| 88 | `0d4e` | `ALIEN` / `ALIEN.ITM` | yes | `107c` | Alien | `15a2` | `origam4.xmi` |
| 89 | `0d54` | `SIDEWALK` / `SIDEWALK.ITM` | yes | `1082` | Sidewalk | `15ae` | `origam9.xmi` |
| 90 | `0d5d` | `SPRAY` / `SPRAY.ITM` | yes | `108b` | Spray | `15ba` | `origam8.xmi` |
| 91 | `0d63` | `SKIER` / `SKIER.ITM` | yes | `1091` | Skier | `15c6` | `origam7.xmi` |
| 92 | `0d69` | `BABEL` / `BABEL.ITM` | yes | `1097` | Babel | `15d2` | `origam5.xmi` |
| 93 | `0d6f` | `YORK` / `YORK.ITM` | yes | `109d` | Sky Line | `15de` | `origam6.xmi` |
| 94 | `0d74` | `CLICK` / `CLICK.ITM` | yes | `10a6` | Click | `15ea` | `origam10.xmi` |
| 95 | `0d7a` | `FRACTAL` / `FRACTAL.ITM` | yes | `10ac` | Fractal | `15f7` | `origam12.xmi` |
| 96 | `0d82` | `TEETH` / `TEETH.ITM` | yes | `10b4` | Teeth | `1604` | `origam7.xmi` |
| 97 | `0d88` | `PEACE` / `PEACE.ITM` | yes | `10ba` | Peace | `1610` | `origam5.xmi` |
| 98 | `0d8e` | `ORIGAMO` / `ORIGAMO.ITM` | yes | `10c0` | Origamo | `161c` | `origam6.xmi` |
| 99 | `0d96` | `PEGS` / `PEGS.ITM` | yes | `10c8` | Pegs | `1628` | `origam10.xmi` |
| 100 | `0d9b` | `OLYMPIC` / `OLYMPIC.ITM` | yes | `10cd` | Olympic | `1635` | `origam12.xmi` |
| 101 | `0da3` | `TRUE` / `TRUE.ITM` | yes | `10d5` | Truth | `1642` | `origam4.xmi` |
| 102 | `0da8` | `CURL` / `CURL.ITM` | yes | `10db` | Curling | `164e` | `origam8.xmi` |
| 103 | `0dad` | `APPLE` / `APPLE.ITM` | yes | `10e3` | Apple | `165a` | `origam9.xmi` |
| 104 | `0db3` | `YOU` / `YOU.ITM` | yes | `10e9` | You | `1666` | `origam12.xmi` |
| 105 | `0db7` | `TRIANGLE` / `TRIANGLE.ITM` | yes | `10ed` | Triangle | `1673` | `origam4.xmi` |
| 106 | `0dc0` | `STOP` / `STOP.ITM` | yes | `10f6` | Stop | `167f` | `origam5.xmi` |
| 107 | `0dc5` | `FALSE` / `FALSE.ITM` | yes | `10fb` | False | `168b` | `origam10.xmi` |
| 108 | `0dcb` | `VAN` / `VAN.ITM` | yes | `1101` | Mini Van | `1698` | `origam9.xmi` |
| 109 | `0dcf` | `SEVEN` / `SEVEN.ITM` | yes | `110a` | Seven | `16a4` | `origam6.xmi` |
| 110 | `0dd5` | `CIG` / `CIG.ITM` | yes | `1110` | Cigarette | `16b0` | `origam7.xmi` |
| 111 | `0dd9` | `DIZZY` / `DIZZY.ITM` | yes | `111a` | Dizzy | `16bc` | `origam8.xmi` |
| 112 | `0ddf` | `TILE` / `TILE.ITM` | yes | `1120` | Tile | `16c8` | `origam12.xmi` |
| 113 | `0de4` | `NOTE` / `NOTE.ITM` | yes | `1125` | Note | `16d5` | `origam5.xmi` |
| 114 | `0de9` | `STAIR` / `STAIR.ITM` | yes | `112a` | Stair | `16e1` | `origam8.xmi` |
| 115 | `0def` | `DESTINY` / `DESTINY.ITM` | yes | `1130` | Destiny | `16ed` | `origam10.xmi` |
| 116 | `0df7` | `PENCIL` / `PENCIL.ITM` | yes | `1138` | Pencil | `16fa` | `origam6.xmi` |
| 117 | `0dfe` | `JEWEL` / `JEWEL.ITM` | yes | `113f` | Jewel | `1706` | `origam9.xmi` |
| 118 | `0e04` | `NAMBUT` / `NAMBUT.ITM` | yes | `1145` | Nambut | `1712` | `origam7.xmi` |

## Additional music entries (no corresponding recovered level ordinal)

| index | pointer | XMI |
|---:|---:|---|
| 119 | `171e` | `origam4.xmi` |
| 120 | `172a` | `origam4.xmi` |
| 121 | `1736` | `origam9.xmi` |
| 122 | `1742` | `origam8.xmi` |
| 123 | `174e` | `origam7.xmi` |
| 124 | `175a` | `origam5.xmi` |
| 125 | `1766` | `origam6.xmi` |
| 126 | `1772` | `origam10.xmi` |
| 127 | `177f` | `origam12.xmi` |
