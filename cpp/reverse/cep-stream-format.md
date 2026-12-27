# CEP embedded-image stream format

## Recovered stream used by `FUN_1a94_0c3d`

The stream begins exactly at embedded image offset `+18`. It is row-oriented packet RLE. This is established directly by assembly `1a94:0d15..0e15` and independently validated against all images in six required resources.

### Grammar

For an image of header width `W` and height `H`:

```text
for row = 0 .. H-1:
    decode packets until exactly W pixels have been produced
    consume 0x7e
consume 0x7f                         # immediately following final 0x7e
```

The non-final row transition is only the byte `0x7e`. Assembly at `1a94:0d15` reads `0x7e`, **peeks** at the following byte without incrementing `SI`, and, unless it is `0x7f`, advances the destination to the next row and loops. Thus the byte following a non-final `0x7e` is the first control byte of the next row. The final terminator consumes `0x7e 0x7f`.

| Control pattern | Source bytes consumed | Destination effect | Assembly evidence | Confidence |
|---|---:|---|---|---|
| `00..7d`, followed by `control+1` bytes | `control+2` | Copy `control+1` literal indexed pixels. | `1a94:0d58..0d7e` increments `CL`, then loops loading a byte from DS:SI and storing to ES:DI. Main fast path `1a94:0df5..0dfe` uses `REP MOVSW/MOVSB`. | confirmed |
| `80..ff`, followed by one value byte | 2 | Write the value `257-control` times (2..129 pixels). | `1a94:0d27..0d56` executes `NEG CL; INC CL`, loads one byte, and loops stores. Main fast path `1a94:0dde..0df3` repeats the value with `REP STOSW/STOSB`. | confirmed |
| `7e`, next byte not `7f` | 1 | Finish current row; add destination pitch minus width; decrement remaining height. The next byte is not consumed by the marker. | `1a94:0d15..0d24`, `1a94:0d82..0dc3`. | confirmed |
| `7e 7f` | 2 | End image and return. | Branch to epilogue `1a94:0e15`. | confirmed |
| `7f` as a control | 128 literal bytes | `7f` is not reserved when encountered as the normal control byte; positive branch increments it to 128. | Signed `JGE` at `1a94:0d2a`; only a `7f` peeked after `7e` reaches termination. | confirmed |

No packet may cross a row boundary in any validated image. Every row expands to exactly `W`, exactly `H` row markers occur, and the final terminator coincides with the embedded object extent.

## Stream consumption by renderer families

### Encoded RLE family

`FUN_1a94_0c3d` consumes variable source bytes and produces `width*height` pixels. It writes all decoded values, including whatever palette index may elsewhere be used as transparent. No comparison with DS:`10162` occurs in the recovered RLE loop. Therefore this renderer is opaque.

Wrappers:

* `FUN_1a94_0bee`: adds image `+8/+10` drawing offsets to caller x/y, then jumps to `0c3d`.
* `FUN_1a94_0c0e`: uses caller x/y unchanged, then jumps to `0c3d`.

### Raw opaque family

`FUN_1a94_0a5e` does not parse controls. At `1a94:0b34..0b9d`, it reads `width/2` source words per row from image `+18`, writes both bytes, advances source by two, then adds `640-width` to the destination. It consumes exactly `width*height` bytes for even widths. Odd-width behavior is **UNKNOWN** because the routine uses `width >> 1` and all evidenced callers/assets for this family have not been exhaustively correlated.

Wrappers:

* `FUN_1a94_0a0f`: adds image drawing offsets `+8/+10`.
* `FUN_1a94_0a2f`: uses explicit caller x/y.

### Raw transparent family

`FUN_1a94_070a` has the same word-at-a-time raw traversal, but assembly `1a94:0817..0847` and `08b4..08cb` compares each low/high source byte with CS/DS:`10162` and suppresses the write on equality while still advancing destination. It consumes exactly `width*height` bytes for even widths. It has no paired offset-adding wrapper in the recovered symbol set; callers supply x/y explicitly.

## Destination and row transition

All three families initialize ES for VGA/display memory, compute destination from x plus a row-address table at CS:`5280`, use a logical pitch of `0x280` (640), and call `FUN_13c9_2056` when crossing a bank boundary. The bank tables at CS:`0900`/`534e` divide y across display banks. These routines do not operate through the row-table globals installed by `FUN_1a94_258e`.

Vertical handling near bank boundaries is duplicated into a slow path and a fast path; it is banking, not evidence of CEP row grammar. Horizontal clipping is not present in the recovered inner loops. Off-screen behavior is constrained by callers and is otherwise **UNKNOWN**.

## Format selection

Selection is by explicit wrapper/call site, not by a tested CEP header field:

| Requested behavior | Entry points | Source expectation |
|---|---|---|
| raw, opaque | `0a0f` / `0a2f` -> `0a5e` | exactly `width*height` raw bytes |
| packet RLE, opaque | `0bee` / `0c0e` -> `0c3d` | grammar above |
| raw, color-key transparent | `070a` | exactly `width*height` raw bytes |

Neither `0a5e` nor `0c3d` branches on bundle `+0` or image metadata. The same encoded bytes cannot be correctly passed to the raw family. A strict bulk validation of all 400 CEP bundles (677 embedded images) succeeds only under the RLE grammar, with exact row widths, heights, terminators, and object extents. Thus every supplied CEP image uses the `0c3d` storage grammar. The raw renderers operate image-compatible objects from other construction/capture paths; whether an external raw CEP variant existed is UNKNOWN.
