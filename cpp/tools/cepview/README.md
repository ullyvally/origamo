# cepview diagnostic

`cepview` is an analysis utility, not a game port. It extracts and expands one
original CEP bundle, resolves an internal image key, decodes the evidenced
`FUN_1a94_0c3d` packet stream, expands a caller-selected original palette, and
writes a binary PPM image. It stops on malformed packets instead of guessing.

Build:

```sh
make
```

Example (the palette is explicitly selected; automatic image/palette association
is not yet established):

```sh
./cepview ../../../original_files/GL00_CEP.012 TITLE0.CEP 1 \
  ../../../original_files/GL00_PAL.000 ETITLE.PAL title0.ppm
```

The PPM conversion maps each proven 0..63 VGA DAC channel to `value * 4`.
This preserves the original six-bit levels but does not claim that ETITLE.PAL is
the title image's automatically selected palette; that association is UNKNOWN.

The success line also reports the signed embedded-image origin recovered from
header offsets `+8/+10`, allowing image-slot tables to be validated without
modifying resource bytes.
