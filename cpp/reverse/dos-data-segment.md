# DOS data-segment mapping

## MZ arithmetic

The original `ORIGAMOU.EXE` is 122,580 bytes. Its MZ words give `e_cparhdr =
0x018d`, hence header size `0x18d0` (6,352), and page fields `e_cp=0x00f0`,
`e_cblp=0x00d4`, hence executable size `(0xf0-1)*512+0xd4 = 122580`.
The load image is therefore `122580-6352 = 116228 = 0x1c604` bytes.

The load image contains exactly one NUL-terminated `.itm`, at image offset
`0x1872c`. Assembly `1723:141c` uses `DS:2a3c` as the suffix, so:

```text
DS image base = 0x1872c - 0x2a3c = 0x15cf0
DS file base  = 0x18d0 + 0x15cf0 = 0x175c0
file offset   = 0x175c0 + DS-relative offset
```

## Independent literal checks

| assembly/runtime offset | expected literal | file offset | bytes |
|---:|---|---:|---|
| `DS:2a26` | `theme.xmi` | `0x19fe6` | `74 68 65 6d 65 2e 78 6d 69 00` |
| `DS:2a3c` | `.itm` | `0x19ffc` | `2e 69 74 6d 00` |
| `DS:2a41` | `game.pal` | `0x1a001` | `67 61 6d 65 2e 70 61 6c 00` |

These literals are referenced in the established `FUN_1723_1214` setup path.
All three match. Confidence in the DS mapping is **confirmed**. This maps
initialized bytes in the load image; it does not make dynamically allocated or
mutated runtime state statically available.
