# SHOE input behavior

`FUN_12dc_09d4` uses the already established DOS mouse bits: bit 0 is physical
left and bit 1 physical right. A local latch permits only one action until both
buttons are released; held buttons do not repeat.

| state/input | exact behavior | evidence |
|---|---|---|
| no selected object + left press | hit-tests active moving objects at logical mouse coordinates via `FUN_12dc_05f0`; on a valid belt object, marks lifecycle `0x45`, copies its type to `DS:adaa`, copies its inner selector to `DS:9be6`, and selects its image; otherwise only feedback code 5 | `12dc:0a4x` |
| no selected object + right press | no branch; latch releases only after both buttons are up | `12dc:0a4x-0ac4` |
| selected object + right press | increments `DS:9be6`, wraps 4 to 0, replaces the selected four-frame image, feedback code 6 | `12dc:0a7x-0abe` |
| selected object + left press | calls `FUN_12dc_01c4` once to attempt the four-query action at the selected image/mouse-derived logical position | `12dc:0abx` |
| Escape (`0x1b`) | calls `FUN_1723_000c`; Y/y returns 1 and sets `DS:84b0=-3`; N/n returns 0 and gameplay continues | `12dc:0a34`, `1723:001f-0076` |

No keyboard action controls or reset command are present in this loop. The native
Escape and `WM_CLOSE` paths now both route through the recovered framebuffer
confirmation; only Y/y closes the standalone host.
