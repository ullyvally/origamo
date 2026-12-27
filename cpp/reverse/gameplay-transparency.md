# Common gameplay transparency

## Recovered mechanism

`FUN_1a94_0e6b` is a color-keyed CEP packet renderer. In both literal and run
packets it compares each source palette byte with the renderer-library byte at
`1000:0162`; equal pixels advance the destination without writing. Thus the
mask is not an alpha plane and not inferred from RGB color.

The library setter is `FUN_1a94_25de`, which writes that byte. The gameplay
piece draw manager registers the resolved `PIECES.CEP`/`PURPLE.CEP` image and
uses this keyed family. Static `OUTLINES.CEP` registrations use the same common
keyed manager. Resource inspection provides an independent check: all final
PIECES groups used for types 1..6 carry index 255 in their exterior mask; the
PURPLE replacement group is fully painted and consequently has no 255 holes.
The recovered gameplay key is therefore palette index 255. It is an indexed
comparison before palette expansion.

The Windows renderer now uses 255 for OUTLINES, PIECES, PURPLE, LEDS and the
conveyor-edge image. A transparent byte leaves the existing indexed framebuffer
unchanged. The puzzle-background `FUN_1a94_0e6b` call remains independently
configurable with `--colorkey`, because its call-site key state has not yet been
proved to be identical to the gameplay draw-manager state.
