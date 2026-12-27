# Graphics objects and raster state

Two related layouts must not be conflated:

1. an **embedded CEP image**, whose bytes begin inside an expanded bundle; and
2. an **allocated surface descriptor**, created by `FUN_2045_0172` and selected by `FUN_1a94_258e`.

Some renderer functions accept embedded images directly. `FUN_1a94_258e` is principally anchored by allocated surfaces; there is no evidence that it decodes a CEP stream.

## Allocated surface descriptor (`FUN_2045_0172`)

`FUN_2045_0172(width,height)` allocates a 20-byte descriptor, a `height*2` row-offset array, and a `width*height + 20` backing block. It initializes the layout below. `FUN_2045_009e` frees backing block, row table, then descriptor.

| Descriptor offset | Size | Interpretation | Evidence | Confidence |
|---:|---:|---|---|---|
| `+0` | 4 | far pointer to backing allocation/header | Allocated by `FUN_2045_0172`; freed first by `FUN_2045_009e`. | confirmed |
| `+4` | 4 | far pointer to row-offset table | Separately allocated as `height*2`; filled with `0,width,2*width,...`; freed by `FUN_2045_009e`. | confirmed |
| `+8` | 2 | even-aligned row width/stride | Set to `(width+1)&fffe`; copied to raster DS:`58ec` by `FUN_1a94_258e`. | confirmed |
| `+10` | 2 | height | Set from height; copied to backing header `+2`. | confirmed |
| `+12` | 2 | clip top | Initialized zero; copied to DS:`58e4`. | confirmed |
| `+14` | 2 | clip bottom | Initialized to height; copied to DS:`58e6`. | confirmed |
| `+16` | 2 | clip left | Initialized zero; copied to DS:`58e0`. | confirmed |
| `+18` | 2 | clip right | Initialized to width; copied to DS:`58e2`. | confirmed |

`FUN_2045_00de` resizes/reinitializes an existing descriptor and rebuilds its row offsets. This corroborates rather than merely guesses the fields.

## Backing allocation reached through descriptor `+0`

| Backing offset | Size | Interpretation | Evidence | Confidence |
|---:|---:|---|---|---|
| `+0` | 2 | requested width | Written by constructor. | confirmed |
| `+2` | 2 | height | Written by constructor. | confirmed |
| `+4..+17` | 14 | zero-initialized image-compatible header fields | Constructor propagates zeros through `+4,+6,+8,+10,+12,+14,+16`. Individual meaning is not used by surface pixel addressing. | unknown |
| `+18` | `width*height` bytes | pixel storage | `FUN_1a94_258e` sets raster base to backing pointer `+12h`; row offsets address this storage. | confirmed |

## `FUN_1a94_258e` field installation

Given the descriptor pointer, the routine writes:

| Raster global | Source | Meaning | Confidence |
|---|---|---|---|
| DS:`58e4` | descriptor `+12` | clip top | confirmed |
| DS:`58e6` | descriptor `+14` | clip bottom | confirmed |
| DS:`58e0` | descriptor `+16` | clip left | confirmed |
| DS:`58e2` | descriptor `+18` | clip right | confirmed |
| DS:`58e8:58ea` | backing far pointer `+18` | pixel base | confirmed |
| DS:`58ee:58f0` | descriptor `+4` | row-offset table | confirmed |
| DS:`58ec` | descriptor `+8` | row stride | confirmed |

`FUN_1a94_2714`, `2740`, `2768`, and `2795` then address `pixel_base + row_offsets[y] + x`; the clipped variants test the four clip globals. They therefore operate on the currently selected intermediate surface, not directly on an encoded CEP member.

`FUN_1a94_2802` changes only the four raster clip globals. It does not modify the descriptor, allocate pixels, or decode resources.

## `FUN_1a94_261a`

This routine receives an image-compatible destination object, stores caller x/y into object offsets `+4/+6`, reads width/height at `+0/+2`, and copies bytes from VGA memory at `y*320+x` into destination `+18`. It is a screen-to-image capture operation for a contiguous object, not a CEP decoder. The fixed `0x140` source pitch is code evidence for this particular VGA path only; it must not be generalized into a CEP row stride.

## Embedded CEP image layout

Embedded images share width/height, coordinate offsets, and stream-at-`+18` conventions, allowing render routines to consume them. They do **not** necessarily have descriptor-owned backing/row-table pointers. Their layout is:

| Embedded offset | Size | Interpretation | Confidence |
|---:|---:|---|---|
| `+0` | 2 | width | confirmed |
| `+2` | 2 | height | confirmed |
| `+4..+7` | 4 | UNKNOWN bundle-specific metadata | unknown |
| `+8` | 2 | x drawing offset | confirmed |
| `+10` | 2 | y drawing offset | confirmed |
| `+12..+17` | 6 | UNKNOWN metadata | unknown |
| `+18` | variable | source stream for selected renderer | confirmed location; encoding unknown |

Because compressed/encoded image streams can be shorter than `width*height`, these embedded objects must not be passed to row-table pixel primitives without an intermediate decode/copy step. Whether any raw CEP variant is layout-compatible with a selected surface is **UNKNOWN**.

## Rendering responsibilities

| Function | Operates on | Supported role |
|---|---|---|
| `FUN_1a94_258e` | allocated surface descriptor | installs destination pixel/row/clip state |
| `FUN_1a94_261a` | image-compatible output object + VGA source | captures rectangular pixels into object `+18` |
| `FUN_1a94_2714` | selected surface globals | get indexed pixel |
| `FUN_1a94_2740` | selected surface globals | clipped indexed-pixel write |
| `FUN_1a94_2768` | selected surface globals | unclipped indexed-pixel write |
| `FUN_1a94_2795` | selected surface globals | clipped XOR pixel |
| `FUN_1a94_2802` | selected surface globals | change clipping rectangle |
| `FUN_1a94_070a` | embedded image source + VGA destination | transparent byte-tested draw path |
| `FUN_1a94_0a5e` | embedded image source + selected/display destination | copy/draw path; exact variant semantics UNKNOWN |
| `FUN_1a94_0c3d` | embedded image source + destination | alternate draw/decoding body; stream grammar UNKNOWN |

## Task 3 renderer distinction

Assembly confirms that `FUN_1a94_070a`, `0a5e`, and `0c3d` take embedded image objects directly and address their source at `+18`. They write banked display memory using a 640-byte logical pitch and do not use the selected-surface row table. `070a` is raw color-keyed, `0a5e` is raw opaque, and `0c3d` is packet-RLE opaque. See `render-functions.md` and `cep-stream-format.md`.
