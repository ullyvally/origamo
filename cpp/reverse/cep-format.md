# CEP resource format: verified facts and limits

## Container versus CEP payload

A `.CEP` directory member is not directly an image object. Every tested CEP member is first wrapped as a GL00 stored payload: a four-byte expanded-size prefix followed by a PKWARE DCL stream. All **397** members of `GL00_CEP.000` through `.015`, and the CEP members in `GL00_CTR.000`, `GL00_PSW.000`, and `GL00_PUZ.000`, decode successfully under that framing and produce exactly the prefixed length.

The expanded result is a named-image bundle consumed by `FUN_1f9b_0162`/`FUN_1f9b_02ea`, not a raw rectangular pixel plane.

## Representative resources from original files

Directory offsets are absolute offsets of the 20-byte directory record. Hex is the first 64 bytes of the **stored member**, including its four-byte expanded-size prefix.

| Member | Archive | Directory offset | Stored offset | Stored length | Expanded length | Stored first 64 bytes |
|---|---|---:|---:|---:|---:|---|
| `PUZ.CEP` | `GL00_PUZ.000` | 2 | 22 | 604 | 1,814 | `16070000000648480000200080182040fa60eb3dc00060006003c0c6ace403fffc45db07ebc0ad5cbb7afd02066b76bdf81b4140c102060d1c0078e020400001` |
| `CEL.CEP` | `GL00_PSW.000` | 2 | 22 | 1,320 | 11,796 | `142e00000006fc400100800080182040fa804cf930533ed0948ff5de332f615fb88a7dbdbf59134000d400a0315be580ac7f00fef9ed02400d00f19e5fff0230` |
| `PURPLE.CEP` (small stored member) | `GL00_CTR.000` | 2 | 22 | 121 | 1,465 | `b90500000006fc400000800080182040fa804cf930533ed0948ff5de3326605f30817d246b0b60137b5e00a09aad7240dc210087fc7a62774fb93f00eef6024c` |
| `TITLE0.CEP` | `GL00_CEP.012` | 162 | 107,736 | 6,750 | 12,230 | `c62f000000060ca11b00200080182040fa0000803d800490cd46f2c0a0f57c00df3a00ebfc02833b3cb7d4f503573f10b5a75fd1d69b869ed8036a3d668e002a` |
| `QQP3.CEP` (smallest in `GL00_CEP.*`) | `GL00_CEP.010` | 82 | 38,070 | 47 | 1,537 | `0106000000060ca11b00200080182040fa0000803d800490cd46f2c0607a00ff37fc02f87702f83d26a077c75fc03fadb0000000060ca11b00200080182040fa` |
| `DRAG42.CEP` (largest stored CEP member) | `GL00_CEP.003` | 82 | 90,582 | 36,803 | 51,173 | `e5c7000000060ca11b00200080182040fa0000803d800490cd46f2c0bc7f00f0012001a0e4074cf6f8f307a01e031122f6d9f3e74344bd7dfe4cb65b3ffede01` |

The repeated bytes `00 06` at stored offsets `+4,+5` are the DCL stream’s literal-mode/dictionary header consumed by `FUN_2306_0cac`; they are not CEP header fields.

## Expanded bundle layout

`FUN_1f9b_0162` and `FUN_1f9b_02ea` demonstrate the following expanded layout. The interpretation works for the representative files and for program lookup code.

| Expanded offset | Width | Interpretation | Evidence | Confidence |
|---:|---:|---|---|---|
| `+0` | 4 | bundle-level value | It precedes the count and is not referenced by `FUN_1f9b_0162/02ea`; values include `0003e886`, `00001224`, `0000507e`, `0000107e`. Meaning **UNKNOWN**. | unknown |
| `+4` | 2 | image/member count | Loaded by both lookup routines; controls scans and table sizes. `CEL.CEP` and `PURPLE.CEP` contain 4, while `PUZ.CEP` and `TITLE0.CEP` contain 1. | confirmed |
| `+6 + i*8` | 8 | space-padded image key | `FUN_1f9b_0162` copies exactly 8 bytes; `FUN_1f9b_02ea` compares a parsed/padded query against them. Real keys include `"1       "` through `"4       "`. | confirmed |
| `+6 + count*8 + i*4` | 4 | little-endian relative offset to image object | Both lookup routines read one far/32-bit quantity per entry and add `6 + count*12`; all representative offsets land on sensible image headers. | confirmed |
| `+6 + count*12 + relative_offset[i]` | variable | image object | Returned by `FUN_1f9b_02ea` and passed to raster/render routines. | confirmed |

`FUN_1f9b_0162` resolves a `|`-separated requested-name list into an output array of far pointers. `FUN_1f9b_02ea` resolves one requested name and returns one image pointer. A missing key formats “Unable to find CEL: %s” and invokes `FUN_16cc_007a`.

## Embedded image header

The embedded image begins at the location above. `CEL.CEP` proves four images at expanded offsets 54, 2601, 5655, and 8435; their dimensions are consistently 80 by 64. `PURPLE.CEP` proves four images at offsets 54, 409, 759, and 1114; all are 32 by 32. The coordinate pairs vary as a 2-by-2 placement grid.

| Image offset | Width | Proposed meaning | Function/address evidence | Confidence |
|---:|---:|---|---|---|
| `+0` | 2 | width in pixels | Read as `*image` by `FUN_1a94_070a`, `0a5e`, and sprite bounds in `FUN_18d0_03a6`; consistent across all four CEL/PURPLE images. | confirmed |
| `+2` | 2 | height in pixels | Read as `image[1]` by the same rendering/bounds routines. | confirmed |
| `+4` | 2 | bundle-specific image metadata | Values vary among CEL/PURPLE images, but a consuming instruction has not been established. | unknown |
| `+6` | 2 | bundle-specific image metadata | Values vary among CEL/PURPLE images, but a consuming instruction has not been established. | unknown |
| `+8` | 2 | x drawing offset | Added to destination x by `FUN_18d0_03a6`; `FUN_188f_0002` sets it to negative half-width for selected sprites. | confirmed |
| `+10` | 2 | y drawing offset | Added to destination y by `FUN_18d0_03a6`; `FUN_188f_0002` sets it to negative half-height. | confirmed |
| `+12..+17` | 6 | metadata/reserved | Zero in representatives; no meaning established. | unknown |
| `+18` | variable | encoded or raw pixel stream, depending on rendering path | All relevant renderer source pointers begin at image `+12h`. Stored object spans can be much smaller than `18 + width*height` (e.g. 640×100 `TITLE0` inside a 12,230-byte bundle), proving that not all streams are raw planes. | confirmed as stream start; encoding unknown |

## Pixel organization and render variants

There are at least two families of render paths:

* `FUN_1a94_0a5e` and `FUN_1a94_070a` consume source words from image `+18` while using width/height. These routines visibly copy/test color bytes and use global transparent-color byte DS:`10162` in some variants.
* `FUN_1a94_0c3d` (entered through wrappers such as `FUN_1a94_0c0e`) is a separate rendering body. Ghidra does not recover it cleanly enough to specify its stream grammar.

The exact association of bundle-level value `+0` with a render variant is **UNKNOWN**. There is no evidence sufficient to describe run markers, packet fields, row termination, or a universal stride. Therefore no CEP pixel decoder is specified here.

## Transparency

`FUN_1a94_25de` sets global byte DS:`10162`. `FUN_1a94_070a` skips destination writes when each source byte equals that value. This confirms color-key transparency for that raster path. It does **not** establish:

* that all CEP images use transparency;
* a fixed transparent palette index;
* that the key is stored in the CEP header;
* that `FUN_1a94_0c3d` uses the same rule.

All four are **UNKNOWN**.

## Palette relationship

CEP pixels are byte-valued indices when processed by `FUN_1a94_070a`; palette programming is separate through `FUN_1a94_26b3/26dd`. No palette block has been located inside the expanded CEP bundle, and none of the verified bundle/header fields is consumed as palette data. Whether any CEP variant embeds palette information is **UNKNOWN**.

## Loader-to-object construction

`FUN_16cc_0100` copies the requested `.CEP` name to a local buffer and calls `FUN_1d53_02d0`, returning the expanded bundle allocation unchanged. There is no observed conversion pass. `FUN_1f9b_0162/02ea` compute pointers into that allocation. Thus “construction” consists of DCL expansion plus pointer arithmetic; embedded image bytes remain owned by the bundle. `FUN_16cc_013c` frees the whole bundle, invalidating all embedded image pointers.

## Task 3 stream recovery

Assembly reconstruction of `FUN_1a94_0c3d` establishes the exact row-packet grammar documented in `cep-stream-format.md`: controls `00..7d` and `7f` introduce literal runs of `control+1`, controls `80..ff` introduce repeated runs of `257-control`, `7e` ends a row without consuming the next control, and final `7e 7f` terminates the image. Twelve detailed images across the six required resources, and a bulk pass over all 677 images in all 400 supplied CEP bundles, expand to exact width, height, and object boundaries.

This supersedes Task 2's statement that the CEP stream grammar was UNKNOWN for the `0c3d` family. All supplied CEP images use this RLE grammar. Raw formats used by `070a` and `0a5e` are established for image-compatible objects from other paths; odd-width handling remains UNKNOWN.
