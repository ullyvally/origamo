# CEP render function family

## Shared parameters and setup

The five far-call arguments recovered from wrappers/call sites are:

```text
(image_offset, image_segment, x, y)
```

(The apparent fifth values in some decompiler calls are segment-analysis artefacts.) The image begins with width/height and drawing offsets documented in `graphics-object.md`; source bytes begin at `image+18`. Offset-aware wrappers add signed words at image `+8/+10`; explicit-coordinate wrappers do not.

All three core functions return no value (`RETF` after restoring registers).

## `FUN_1a94_070a` — raw transparent VGA draw

| Property | Recovered behavior |
|---|---|
| Source | `width*height` raw indexed bytes at image `+18`; processed two pixels per source word. |
| Destination | Banked VGA/display memory, logical 640-byte pitch. |
| Coordinates | Explicit x/y; no automatic `+8/+10` adjustment in this entry. |
| Clipping | Vertical/bank-span limiting is present; horizontal clipping is not observed. |
| Transparency | Each byte equal to global color key DS:`10162` leaves destination unchanged; destination still advances. |
| Consumption | `width/2` words per row and `height` rows. Odd width is UNKNOWN. |
| Callers | Assembly xrefs include `1000:044a`, `18d0:*`, and `19b8:*`. |
| Confidence | confirmed for even-width raw images |

Pseudocode for the non-bank-transition body:

```text
src = image + 18
for each row:
    repeat width/2 times:
        a = *src++; if a != transparent_key: *dst = a; dst++
        b = *src++; if b != transparent_key: *dst = b; dst++
    dst += 640 - width
```

## `FUN_1a94_0a5e` — raw opaque VGA draw

| Property | Recovered behavior |
|---|---|
| Source | `width*height` raw indexed bytes at image `+18`; two bytes per source word. |
| Destination | Banked VGA/display memory, logical 640-byte pitch. |
| Coordinates | Supplied in AX/CX by wrapper. |
| Clipping | Bank/y-span paths; no horizontal clipping observed. |
| Transparency | None: both bytes are always stored. |
| Consumption | `width/2` words per row. Odd width is UNKNOWN. |
| Direct callers | `FUN_1a94_0a0f` and `FUN_1a94_0a2f`. |
| Confidence | confirmed for even widths |

`0a0f` adds image `+8/+10`; `0a2f` does not. Their assembly bodies are otherwise identical setup followed by a jump to `0a5e`.

## `FUN_1a94_0c3d` — packet-RLE opaque VGA draw

| Property | Recovered behavior |
|---|---|
| Source | Row packet stream at image `+18`; exact grammar in `cep-stream-format.md`. |
| Destination | Banked VGA/display memory, logical 640-byte pitch. |
| Coordinates | Supplied in AX/CX by wrapper. |
| Clipping | Leading rows can be consumed without visible output when the destination starts outside the current bank; bank/y-span paths are present. No horizontal clipping observed. |
| Transparency | None in packet loops; decoded bytes are written unconditionally. |
| Consumption | Variable; final `7e 7f` terminates. Each non-final row marker consumes only `7e`. |
| Direct callers | `FUN_1a94_0bee` and `FUN_1a94_0c0e`. |
| Confidence | confirmed |

Pseudocode for the core grammar (bank-switch details omitted):

```text
src = image + 18
for row in 0 .. height-1:
    produced = 0
    while produced < width:
        control = *src++
        if control < 0x7e or control == 0x7f:
            copy control+1 literal bytes
        else if control >= 0x80:
            count = 257-control
            value = *src++
            write value count times
        else:                         # control == 0x7e
            error for a width-driven diagnostic decoder
    assert *src++ == 0x7e
    if row == height-1: assert *src++ == 0x7f
```

The original assembly uses the marker itself to control rows rather than separately checking `produced==width`; validation shows both conditions coincide for every tested image.

`0bee` adds image `+8/+10`; `0c0e` does not.

## Relationship to `FUN_1a94_258e`

These renderers address banked display memory directly. `FUN_1a94_258e` instead installs a heap surface’s pixel base and row-offset table for `FUN_1a94_2714/2740/2768/2795`. It is not invoked inside any of these three render cores and is not part of CEP packet expansion.

## Unresolved edges

* Exact source-language prototypes and names are UNKNOWN.
* Odd-width raw traversal is UNKNOWN and intentionally rejected by no CEP diagnostic path because the diagnostic implements only the confirmed RLE family.
* The bank-switch helper’s hardware contract and clipping outside valid display coordinates are beyond the CEP grammar and remain UNKNOWN.

## Task 4 screen-level use

The title supplies `FUN_1a94_0c0e` with explicit coordinates `(0,0)`, `(0,100)`,
`(0,200)`, and `(0,300)`. Each resolved key `1` object is 640x100 and the
wrapper reaches packet renderer `FUN_1a94_0c3d`. Thus this family writes directly
into the logical 640-byte-pitch display, not an intermediate title surface.
Foreground-mask comparison with a native DOSBox capture has zero positional
differences across 256,000 pixels. Confidence: **confirmed**.
