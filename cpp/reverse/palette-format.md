# Palette resource format

## GL00 PAL members

`GL00_PAL.000` contains ten members: `B_JACK.PAL`, `CREDIT.PAL`, `CREDIT3.PAL`, `DEST4.PAL`, `EGYPT.PAL`, `ETITLE.PAL`, `GAME.PAL`, `HI.PAL`, `QQP.PAL`, and `SELSCRN.PAL`.

Every member has the confirmed compressed-resource framing and expands through `FUN_1d53_02d0`/PKWARE DCL to exactly **768 bytes**. Across all ten expanded payloads, every byte is in `0..63`.

## Expanded layout

| Offset | Size | Meaning | Evidence | Confidence |
|---:|---:|---|---|---|
| `index*3 + 0` | 1 | red DAC value | Passed in sequential triplets to VGA DAC writers; all values are six-bit. | confirmed |
| `index*3 + 1` | 1 | green DAC value | Same. | confirmed |
| `index*3 + 2` | 1 | blue DAC value | Same. | confirmed |
| total | 768 | 256 RGB entries | `FUN_1a94_26b3/26dd` write `count*3` bytes beginning at a palette index; every PAL expands to `256*3`. | confirmed |

`FUN_1a94_26b3` selects a VGA DAC start index using port `3c8h` and writes sequential bytes; `FUN_1a94_26dd` performs the same operation with display-status waits. VGA DAC values are not expanded to 8-bit by the DOS game.

For diagnostic PPM output, `cepview` maps each channel to `value*4`, yielding `0..252`. This mapping preserves the six-bit levels and is a tool output conversion, not an asserted hidden palette rule.

## Palette loading

Generic calls to `FUN_1d53_02d0` load the compressed 768-byte resource. Callers then pass some or all entries to `FUN_1a94_26b3/26dd`, including fade routines `FUN_1e83_0130/02c8`. Exact filename-bearing call sites are obscured by truncated data labels in the supplied export.

## Image association

Names suggest possible relationships (`ETITLE.PAL`, `QQP.PAL`, `SELSCRN.PAL`), but filename similarity is not executable proof. A definitive mapping from `TITLE0.CEP`, `QQP3.CEP`, `PUZ.CEP`, `CEL.CEP`, `PURPLE.CEP`, or `DRAG42.CEP` to a palette is **UNKNOWN**.

The diagnostic therefore requires an explicit palette archive/member argument. It makes no automatic association and prints an error unless the selected resource expands to exactly 768 bytes with all channels at most 63.

## Task 4 title association

`ETITLE.PAL` is now associated with the four-band title by runtime member-offset
evidence: the original process reads the member beginning at `GL00_PAL.000`
offset 3630, then reads `TITLE0.CEP` through `TITLE3.CEP` from
`GL00_CEP.012`, after which the title appears. This is **confirmed** and is no
longer an association inferred from names.

The stable captured title uses darker DAC output than a direct `channel*4`
diagnostic conversion. The responsible fade/intensity function and its exact
transform are **UNKNOWN**; this does not alter the confirmed 768-byte PAL layout.
