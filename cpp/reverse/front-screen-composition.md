# Four-band title composition

## Recovered composition

`FUN_16e5_0000` (`16e5:0000`) is the composition anchor. It copies the supplied
base, appends the `.cep`/numeric suffix strings at DS `28ee`, `28f0`/`28f5`,
then replaces the numeric character successively with `1`, `2`, and `3`.
Each iteration calls `FUN_16cc_0100`, resolves the bundle's default image through
`FUN_1f9b_02ea`, draws it, and frees the expanded bundle with
`FUN_16cc_013c`.

| sequence | caller | resource | embedded key | x | y | renderer | evidence | confidence |
|---:|---|---|---|---:|---:|---|---|---|
| 1 | `16e5:0000` | `TITLE0.CEP` | `1` | 0 | 0 | `FUN_1a94_0c0e` -> `FUN_1a94_0c3d` | first branch for `param_2=1`; real bundle has sole key `1`, 640x100 | confirmed |
| 2 | `16e5:0000` | `TITLE1.CEP` | `1` | 0 | 100 | same | literal coordinate 100; numeric byte replaced with `1` | confirmed |
| 3 | `16e5:0000` | `TITLE2.CEP` | `1` | 0 | 200 | same | literal coordinate 200; numeric byte replaced with `2` | confirmed |
| 4 | `16e5:0000` | `TITLE3.CEP` | `1` | 0 | 300 | same | literal coordinate 300; numeric byte replaced with `3` | confirmed |

The title base literal is at DS `2e42`; the four archive members occupy directory
records at `GL00_CEP.012` offsets `0xa2`, `0xb6`, `0xca`, and `0xde`, and stored
payload offsets `0x1a4d8`, `0x1bf36`, `0x1e6d1`, and `0x1fe3e`.

## Placement semantics

All four decoded headers say 640x100. Drawing at x=0 and the four consecutive
y positions covers exactly 640x400 without overlap. `FUN_1a94_0c0e` is the
explicit-coordinate wrapper for the packet renderer. The image header origin
fields are not added by this wrapper; these title images' recovered placement is
therefore exactly the coordinates above.

The packet renderer writes every decoded pixel, including palette index zero;
there is no transparent skip packet in this stream grammar. The bands are
opaque. Their non-overlap makes later layering unable to alter an earlier band,
although the executable call order remains 0,1,2,3.

No separate text or font call occurs in `FUN_16e5_0000`. Visual comparison shows
the complete visible title artwork comes from these four resources. A palette
fade/intensity operation occurs, but its precise call chain and timing remain
**UNKNOWN**.
