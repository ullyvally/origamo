# Font usage for the selected screen

The selected four-band title does **not** require a font. `FUN_16e5_0000`
performs four resource loads, image resolutions, draws, and frees; it has no call
to the recovered character renderer `FUN_16e0_000e` or glyph-width routine
`FUN_1d98_0046`. The captured title contains no text outside the CEP artwork.

`NTOPAZ11.FNP` and `DIAMON12.FNT` exist as original files, but their glyph
layout, spacing, alignment, and palette-index semantics were not necessary for
this screen and remain **UNKNOWN** in Task 4. No font implementation or guessed
text was added to `screenview`.

## Task 5 play-mode labels

The play-mode labels are not drawn through the font subsystem. They are embedded
images in `BUTTONS.CEP`: `basic`, `master`, `adventur`, and `random` decode to
144x32, while `new`, `play`, and `quit` decode to 80x32. `FUN_10af_0440`
resolves and places these image pointers directly. Confidence: confirmed.
