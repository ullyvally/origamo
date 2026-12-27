# screenview diagnostic

`screenview` reconstructs the original four-band title frame identified in the
DOS executable. It is a non-interactive analysis utility, not a game port.
Every pixel comes from `TITLE0.CEP` through `TITLE3.CEP`; the colors come from
`ETITLE.PAL`. The program validates each 640x100 band and emits a 640x400 PPM.

Build and run from this directory:

```sh
make
./screenview ../../../original_files title.ppm
```

The fixed member names, order, coordinates, image key, and palette are the
recovered title call sequence documented in `../../reverse/` rather than
fallbacks. A missing or malformed original resource is a fatal error.
