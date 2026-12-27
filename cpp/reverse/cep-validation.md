# CEP decoder validation against original assets

## Validation method

For each case below the diagnostic performed the same strict sequence:

1. locate the GL00 member with the executable’s ASCII-uppercase, 12-byte comparison rule;
2. read the stored extent from the archive directory;
3. consume its four-byte expanded-size prefix and expand the remaining PKWARE DCL stream;
4. resolve the space-padded eight-byte embedded image key;
5. decode packets according to `FUN_1a94_0c3d`;
6. require every row to produce exactly header width pixels;
7. require exactly header height rows, final `7e 7f`, no source overrun, and no trailing bytes in the embedded-image extent.

“Stream bytes” begins at embedded image `+18` and includes row markers and the final `7f`. “Decoded pixels” is `width*height`.

## Results

| Archive | Member | Key | Width × height | Decoded pixels | Stream bytes consumed | Literal packets | Repeat packets | Row markers | Result | Confidence |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---|
| `GL00_PUZ.000` | `PUZ.CEP` | `1` | 192×24 | 4,608 | 1,778 | 308 | 133 | 24 | exact termination, no trailing bytes | confirmed |
| `GL00_PSW.000` | `CEL.CEP` | `1` | 80×64 | 5,120 | 2,529 | 859 | 310 | 64 | exact | confirmed |
| `GL00_PSW.000` | `CEL.CEP` | `2` | 80×64 | 5,120 | 3,036 | 951 | 433 | 64 | exact | confirmed |
| `GL00_PSW.000` | `CEL.CEP` | `3` | 80×64 | 5,120 | 2,762 | 909 | 408 | 64 | exact | confirmed |
| `GL00_PSW.000` | `CEL.CEP` | `4` | 80×64 | 5,120 | 3,343 | 1,030 | 448 | 64 | exact | confirmed |
| `GL00_CTR.000` | `PURPLE.CEP` | `1` | 32×32 | 1,024 | 337 | 120 | 32 | 32 | exact | confirmed |
| `GL00_CTR.000` | `PURPLE.CEP` | `2` | 32×32 | 1,024 | 332 | 117 | 32 | 32 | exact | confirmed |
| `GL00_CTR.000` | `PURPLE.CEP` | `3` | 32×32 | 1,024 | 337 | 120 | 32 | 32 | exact | confirmed |
| `GL00_CTR.000` | `PURPLE.CEP` | `4` | 32×32 | 1,024 | 333 | 118 | 32 | 32 | exact | confirmed |
| `GL00_CEP.012` | `TITLE0.CEP` | `1` | 640×100 | 64,000 | 12,194 | 2,567 | 2,163 | 100 | exact | confirmed |
| `GL00_CEP.010` | `QQP3.CEP` | `1` | 640×100 | 64,000 | 1,501 | 100 | 600 | 100 | exact | confirmed |
| `GL00_CEP.003` | `DRAG42.CEP` | `1` | 640×100 | 64,000 | 51,137 | 10,663 | 2,039 | 100 | exact | confirmed |

Beyond these detailed cases, an automated strict pass decoded **all 677 embedded images in all 400 supplied CEP bundles** with zero failures. Every row matched its declared width, every image matched its declared height, and every decoder cursor ended exactly at the next object or bundle boundary.

All twelve detailed embedded-image cases use both packet forms except where packet counts themselves show otherwise, cover widths 32, 80, 192, and 640, cover heights 24, 32, 64, and 100, and end exactly at the next embedded-object boundary or bundle end. No impossible read, row overflow, early terminator, or trailing byte occurred.

## Diagnostic output validation

Using explicitly selected `GAME.PAL`, `cepview` generated PPM outputs of the expected raster sizes:

| Output case | PPM file bytes | Expected calculation |
|---|---:|---:|
| `PUZ.CEP/1` | 13,838 | PPM header + `4608*3` |
| each `CEL.CEP` image | 15,373 | PPM header + `5120*3` |
| each `PURPLE.CEP` image | 3,085 | PPM header + `1024*3` |
| each 640×100 image | 192,015 | PPM header + `64000*3` |

Different embedded images produced different SHA-256 outputs, providing a repeatable guard against accidentally producing a constant/fallback raster. Hashes are validation artifacts, not format fields.

## DOS comparison

An exact DOSBox screenshot comparison was not performed. The repository contains the executable and resources but no configured DOSBox runtime or captured reference frames, and automatic image-to-palette association remains UNKNOWN. Accordingly, this validation claims structural decoder correctness against assembly and bytes, not verified color or placement fidelity to a running DOS frame.

## Anomalies and limits

* No anomalies were observed in the twelve strict RLE cases.
* All supplied CEP images use RLE. The executable still contains separate raw opaque and raw transparent renderers for image-compatible objects obtained through other paths.
* The selected `GAME.PAL` was a diagnostic argument, not a proven association for these assets.
* Image drawing offsets `+8/+10` are intentionally not applied when writing an isolated image raster.
