# SHOE image-slot map

## Static item images (`DS:7ad4`)

`FUN_188f_0002` loads `OUTLINES.CEP` and calls `FUN_1f9b_0162` with destination
`DS:7ad4` and the literal key list:

```text
1-1 ... 1-5 | 2-1 ... 2-5 | ... | 6-1 ... 6-5 | #
```

This proves 30 consecutive far pointers and the exact formula used by
`FUN_1000_0466`: runtime index `field_02*5+field_00` resolves key
`(field_02+1)-(field_00+1)`. The slots are resolved CEP image pointers, not
image pixels copied into the table. `OUTLINES.CEP` is in `GL00_CEP.009`.

SHOE's 38 active records use only the following twelve slots:

| index | field_02 | field_00 | key | dimensions | origin | active records |
|---:|---:|---:|---|---|---|---:|
| 0 | 0 | 0 | `1-1` | 32x32 | 0,0 | 5 |
| 4 | 0 | 4 | `1-5` | 32x33 | 0,0 | 1 |
| 5 | 1 | 0 | `2-1` | 32x32 | 0,0 | 6 |
| 9 | 1 | 4 | `2-5` | 32x32 | 0,0 | 1 |
| 10 | 2 | 0 | `3-1` | 32x32 | 0,0 | 4 |
| 14 | 2 | 4 | `3-5` | 32x33 | 0,0 | 0 |
| 15 | 3 | 0 | `4-1` | 32x32 | 0,0 | 8 |
| 19 | 3 | 4 | `4-5` | 32x31 | 0,0 | 1 |
| 20 | 4 | 0 | `5-1` | 32x32 | 0,0 | 4 |
| 24 | 4 | 4 | `5-5` | 32x32 | 0,0 | 1 |
| 25 | 5 | 0 | `6-1` | 32x32 | 0,0 | 7 |
| 29 | 5 | 4 | `6-5` | 32x33 | 0,0 | 1 |

The unused `3-5` row is included because the formula maps the possible pair;
no active SHOE record uses it. Dimensions/origins were validated by strict CEP
decoding.

## Moving images and background

`FUN_188f_0002` loads `PIECES.CEP` with all 28 keys `1-a..7-d` into `DS:8322`, exactly seven groups of four. It then loads `PURPLE.CEP` keys `1|2|4|3` to the same base, replacing slots 0–3. Therefore final moving type 0 uses those four PURPLE images in that literal order; types 1–6 use `PIECES.CEP` keys `2-a..7-d`. This completely resolves the 28 moving-image slots.

The normal background path loads `BORDER0.CEP`–`BORDER3.CEP`, then
`BUDDHA20.CEP`–`BUDDHA22.CEP`. Their exact opaque/color-keyed layer interaction
requires finishing `FUN_1a94_0e6b`; it is not substituted with a guessed blend.

## Renderer boundary

`BORDER0..3` are drawn by the opaque packet-RLE wrapper
`FUN_1a94_0c0e`. `BUDDHA20..22` are drawn by `FUN_1a94_0e3c`, which reaches
`FUN_1a94_0e6b`; assembly shows packet-RLE output bytes equal to the global
color key are skipped. The key setter has no recovered caller, so whether its
value is guaranteed zero at this point is still UNKNOWN. Static outlines and
moving objects pass through the ordered draw-record subsystem; its exact
layering relative to the selected-image record still needs a complete trace.

All seven band images resolve key `1` with dimensions 640x100 and origin
`(0,0)`. Their y positions are code constants: border bands 0/100/200/300 and
Buddha bands 0/100/200. Thus geometry is fully proven; only the active global
color-key value and ordered draw-manager interaction remain unresolved.
