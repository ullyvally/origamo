# Resource-to-framebuffer call graph

## Generic CEP path (confirmed until renderer selection)

```text
literal/resource filename (for example "puz.cep")
  -> FUN_16cc_0100 @ 16cc:0100
       copies filename to local buffer
  -> FUN_1d53_02d0 @ 1d53:02d0
       -> FUN_1ed7_054a @ 1ed7:054a
            -> FUN_1ed7_0060             uppercase/pad to 12 bytes
            -> FUN_1ed7_0342             linear 12-byte lookup
            -> archive filename table DS:74e6 + archive_index*13
            -> FUN_210a_1cb2             open selected archive
            -> FUN_210a_1806             seek to record +18 offset
       -> FUN_1ed7_077c                   read four-byte expanded size
       -> FUN_1df2_03e8                   allocate expanded bundle
       -> FUN_2306_0d05 / 2306:0cac       PKWARE DCL expand
       -> expanded named-image bundle
  -> FUN_1f9b_0162 or FUN_1f9b_02ea
       locate 8-byte image key and compute embedded image pointer
  -> caller-selected rendering wrapper
       -> FUN_1a94_070a, FUN_1a94_0a5e, or FUN_1a94_0c3d family
  -> indexed pixels written to VGA/display or selected intermediate surface
```

The generic path does not itself select a renderer. That choice is made by the caller and may encode whether the image stream is raw or an alternate CEP encoding. Exact dispatch criterion is **UNKNOWN**.

## Literal `puz.cep`

The executable contains `puz.cep` in the play-mode/front-end string block; the directory contains uppercase `PUZ.CEP` in `GL00_PUZ.000`. Lowercase is normalized by `FUN_1ed7_0060`, so the lookup matches.

Best-supported graph:

```text
"puz.cep" data literal
  -> caller address UNKNOWN (listing truncates data xrefs)
  -> FUN_16cc_0100
  -> FUN_1d53_02d0
  -> GL00_PUZ.000 / PUZ.CEP at file offset 22
  -> PKWARE expansion to 1,814-byte bundle
  -> FUN_1f9b_02ea or FUN_1f9b_0162 (which one at this site is UNKNOWN)
  -> embedded image named "1       " (192 x 24 header dimensions)
  -> exact rendering wrapper UNKNOWN
  -> FUN_1a94 rendering family
  -> framebuffer/display
```

The 192×24 values are little-endian words at embedded image `+0/+2` after expansion, and renderer code consumes those positions as dimensions. They are properties of this image only, not global screen or puzzle dimensions.

## Representative proven call sites

### `FUN_188f_0282` (`188f:0282`)

```text
filename literals at DS:2c40/2c4c
  -> FUN_16cc_00c0 / FUN_16cc_0100        load expanded CEP bundle
  -> FUN_1f9b_02ea                         choose named embedded image
  -> store image pointer at DS:adac:adae
  -> FUN_2045_0172(width,height)            allocate intermediate surface
  -> later FUN_1a94_0a2f / 0e3c paths       draw/copy cursor image
```

The human-readable filename at those DS offsets is not resolved by the truncated listing, so it is **UNKNOWN** rather than guessed.

### `FUN_188f_0002` (`188f:0002`)

This routine repeatedly calls `FUN_16cc_0100` for literal names, stores bundle pointers, then calls `FUN_1f9b_0162` to resolve `|`-separated image-name lists into arrays such as DS:`8322`. It subsequently modifies each selected image’s drawing offsets `+8/+10` using width/height. `FUN_188f_01f6` frees the owning bundles with `FUN_16cc_013c`.

### Direct compressed resource users

Assembly call sites for `FUN_1d53_02d0` include `127b:016e`, `127b:0200`, `127b:028f`, `127b:0320`, `127b:03af`, `127b:044d`, `127b:04eb`, `127b:0589`, `16cc:012d`, `1723:06f4`, `1723:0cbe`, `188f:035f`, and several `1fde:*` sites. Not every loaded resource is CEP; `FUN_1d53_02d0` is the generic compressed-resource layer.

## Draw path and intermediate surfaces

`FUN_1a94_258e` is not a mandatory step for every direct-to-VGA CEP draw. It selects an allocated surface for pixel primitives. A supported surface path is:

```text
FUN_2045_0172(width,height)
  -> descriptor + row table + backing pixels
  -> FUN_1a94_258e
  -> FUN_1a94_2714 / 2740 / 2768 / 2795
```

A supported CEP draw path is:

```text
embedded image pointer
  -> image width/height and source at +18
  -> FUN_1a94_070a / 0a5e / 0c3d family
  -> direct VGA or selected destination
```

The exact function that interprets `TITLE0.CEP`’s encoded stream is **UNKNOWN**. It cannot be `FUN_1a94_261a`, which copies in the opposite direction (VGA to object), and it cannot be inferred solely from dimensions.

## Raw-resource path

The archive manager also offers:

```text
name -> FUN_1ed7_03c6 -> raw stored bytes -> caller -> free
```

This path is suitable for the 12 raw `.SND` payloads and raw `DOG.ITM`, but exact call sites tying each of those names to `FUN_1ed7_03c6` are **UNKNOWN**. No decompression should be inserted into that path without evidence.

## Ownership graph

```text
FUN_16cc_0100 / FUN_1d53_02d0 -> owning expanded bundle allocation
FUN_1f9b_0162 / 02ea          -> borrowed pointers inside bundle
FUN_16cc_013c                  -> frees entire bundle

FUN_2045_0172                  -> owning surface descriptor
FUN_2045_009e                  -> frees backing block, row table, descriptor
```

Using an embedded image pointer after freeing its bundle would be invalid; no independent per-image free exists in the recovered code.

## Remaining UNKNOWN links

* Data xrefs from many literal `.CEP` names to their immediate caller are absent from the listing export.
* Renderer selection and the complete `FUN_1a94_0c3d` encoded-stream grammar remain unrecovered.
* Whether every non-audio compressed resource is loaded through `FUN_1d53_02d0` is not proven.
* Palette resource selection relative to each CEP bundle is not linked by the recovered call graph.

## Task 3 resolved renderer node

For the twelve validated images in `PUZ.CEP`, `CEL.CEP`, `PURPLE.CEP`, `TITLE0.CEP`, `QQP3.CEP`, and `DRAG42.CEP`, the formerly UNKNOWN encoded-stream node is now:

```text
embedded image +18
  -> FUN_1a94_0c3d grammar
       literal packet / repeat packet / row marker / final marker
  -> width*height indexed pixels
```

Actual higher-level filename call sites still need correlation before asserting which wrapper (`0bee` offset-adjusted or `0c0e` explicit-coordinate) each game screen uses.

## Task 4: complete title-frame path

```text
base literal "title" (DS:2e42), mode argument 1
  -> FUN_16e5_0000 (16e5:0000)
     -> construct TITLE0.CEP, TITLE1.CEP, TITLE2.CEP, TITLE3.CEP
     -> for each: FUN_16cc_0100 -> FUN_1f9b_02ea (sole key "1")
     -> FUN_1a94_0c0e -> FUN_1a94_0c3d
        at (0,0), (0,100), (0,200), (0,300)
     -> FUN_16cc_013c after each draw
ETITLE.PAL stored offset 3630
  -> observed runtime member read immediately before TITLE*.CEP reads
  -> palette installation/fade call: UNKNOWN
  -> VGA DAC / captured title
```

The final static caller connecting DS:`2e36` and DS:`2e42` remains **UNKNOWN**;
the association is independently established by ordered runtime archive reads
and the native DOS frame comparison.

## Task 5: play-mode screen

```text
FUN_1723_1214
  -> FUN_10af_1446
     -> FUN_16cc_009c("selscrn.pal")
     -> FUN_16e5_0000("seln", 1)
        -> SELN0.CEP..SELN3.CEP / key "1" / y 0,100,200,300
     -> FUN_10af_0440
        -> FUN_16cc_0100("buttons.cep")
        -> FUN_1f9b_0162("basic|master|adventur|random|...")
        -> selected pointer = resolved[DS:9b70]
        -> FUN_18d0_03a6(draw records)
     -> FUN_1e83_02c8(palette fade/install)
     -> input loop -> return 0, 1, or 99
```

## Task 5.1 front-end branches

```text
FUN_1723_1214
  -> FUN_1979_00ae (QQP)
  -> FUN_1723_0ebe (TITLE; local key/mouse/timer wait)
  -> FUN_1937_000e (GAME DESIGNED BY)
  -> FUN_10af_1446
     -> PLAY return 1
        -> FUN_19b8_000c (non-Random HISCORE scoreboard)
        -> FUN_1723_1214 -> FUN_13c9_284a where applicable
     -> NEW
        -> FUN_10af_0e7c (name editor/lookup/create)
        -> unchanged player: Y/N reset prompt
     -> QUIT confirmation -> return 0
startup persistence:
  FUN_1723_06cc <- FUN_1d53_02d0("save.dat")
shutdown/update persistence:
  FUN_1723_0874 -> FUN_1d53_018a("save.dat", serialized buffer)
```

## Task 6 record/action path

```text
mode selection
 -> 9b68:9b6a = mode record table
 -> current = DS:[9ade + 2*mode]
 -> record = table + 16*current
 -> FUN_13c9_284a
    -> masks 8,4,1,2 read links +0,+2,+4,+6
    -> +0e == 1 or Adventure/42h: FUN_13c9_1fda(record index)
    -> +0e == -1 or 0: no general modal event dispatch
    -> other nonzero +0e: FUN_13c9_11ec(value)
       -> one of eight proven comparison branches (2,3,4,5,6,7,8,10)
 -> actual puzzle implementation / `.ITM` binding: UNKNOWN
```

## Confirmed gameplay ITM-to-render path (Task 7)

```text
DS:075a selected level ordinal
  -> FUN_1723_1214 @ 1723:13f4
  -> DS:0574[ordinal] base name + DS:2a3c ".itm"
  -> FUN_188f_0350 @ 188f:0350
  -> FUN_1d53_02d0 (GL00 lookup/read/DCL-or-raw result)
  -> DS:85e6, 30-byte runtime records; DS:9ba6 count
  -> FUN_1000_0466 @ 1000:0466
  -> DS:7ad4[(field_02*5)+field_00] far CEP image pointer
  -> FUN_18d0_03a6 draw registration
  -> FUN_12dc_09d4 common interactive loop
```

Raw-MZ recovery supplies all `DS:0574` entries, so the graph is now specialized for the statically reachable ordinal 14 / `SHOE.ITM` case. The dynamically populated `DS:7ad4` image-pointer slots still require consumer/resource tracing.
