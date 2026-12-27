# Display layout

| property | value | evidence | confidence |
|---|---:|---|---|
| logical/visible width | 640 pixels | raster pitch `0x280` in `FUN_1a94_0c3d`; title image headers are 640 wide | confirmed |
| logical/visible height | 400 pixels | `FUN_18d0_00d4` creates/captures four 640x100 surfaces at y=0,100,200,300; title composer uses the same bands | confirmed |
| logical pitch | 640 bytes | `FUN_1a94_0c3d` advances destination rows by `0x280` | confirmed |
| pixel representation | one 8-bit palette index per logical pixel | renderer stores decoded bytes; PAL contains 256 RGB triplets | confirmed |
| coordinate unit | logical pixel | x is added as a byte displacement and y is multiplied by 640 in the render family | confirmed |
| DOS hardware mapping | banked SVGA path is present | `FUN_1a94_0c3d` contains bank-boundary handling; mode logic in `FUN_2037_0020` distinguishes modes `0x18`/`0x19` | probable for this run |
| diagnostic mapping | 1:1, 640x400 | hardware banking does not change final logical pixel placement | confirmed |

The diagnostic therefore keeps a flat 256,000-byte framebuffer. Reimplementing
VGA bank switching would reproduce an addressing mechanism, not different
pixels, and is intentionally omitted.
