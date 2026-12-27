# Play-mode mouse input (Task 5.1)

## Low-level mapping

`FUN_1723_1002` stores the mouse-driver availability result from
`FUN_19f8_0006` in DS:`048e`. When nonzero, `FUN_191d_000e` obtains coordinates
through `FUN_1a94_00aa`/`00b8` and calls `FUN_1a94_00c6`; the latter invokes DOS
interrupt `33h` and returns BX unchanged. For the mouse-position/status service,
BX is the button mask. `FUN_191d_000e` stores that mask directly in DS:`ada6`.

The runtime observations resolve the otherwise conventional bit names:

| value | interpretation | evidence | confidence |
|---:|---|---|---|
| DS:`048e` != 0 | mouse driver available; use INT 33h path | `FUN_1723_1002`, `FUN_191d_000e` | confirmed |
| DS:`ada6 & 1` | physical left mouse button down | INT 33h BX bit plus observed left-click activation and the branch reaching mode increment/PLAY | confirmed |
| DS:`ada6 & 2` | physical right mouse button down | remaining INT 33h BX bit; observed right-click PLAY does not reach activation | confirmed for button identity |

When no mouse is available, `FUN_191d_000e` maps bits `10h` and `20h` from
`FUN_1a94_2451` into DS:`ada6` values 1 and 2. `FUN_1a94_2451` itself first
combines six memory flags and otherwise samples joystick port `201h`; it is not
the hardware mouse query.

## Edge behavior in `FUN_10af_1446`

The menu initializes local latch `local_4=0`. An activation block is entered
only while a nonzero button state is present and that latch is zero; it then sets
`local_4=1`. At the bottom of the loop, a zero current state clears the latch.
Thus mouse actions occur once on the first sampled **down/press** state and are
rearmed after release. There is no hover-only state change: runtime observation
confirms that pointer movement without a press produces no visual change.

## Confirmed paths

* Left press (`ada6 & 1`) over the mode control reaches the increment/wrap block.
* Left press in PLAY's rectangle reaches the return-1 path.
* Right press over PLAY does not activate PLAY, as observed. The decompiled
  compound expression also gates the PLAY hit on the activating state, but is
  too damaged to assign every intermediate test independently.
* Task 26 resolves the reverse block as the upper-arrow rectangle and proves
  that either mouse button follows the coordinate-dependent direction; see below.
* No arrow-key mapping to either selection branch is proven.

## Task 26 spinner hit tests

Assembly `10af:182b..1846` gates the mode control on the inclusive rectangle
`x=30..162, y=68..98`. Within it, `10af:1857..187a` identifies the inclusive
upper-arrow rectangle `x=146..162, y=68..82`; either physical mouse button in
that rectangle reaches `10af:1889`, decrements the mode, and wraps Basic 0 to
Random 3. Every other point in the outer rectangle reaches `10af:18ac`,
increments, and wraps Random 3 to Basic 0. Therefore the lower arrow is the
`x=146..162, y=83..98` subset of the forward region, but the text/body portion
is also active; treating the body as inert would contradict the assembly.

DS:`ada6` is tested for nonzero in both coordinate branches, rather than only
bit 0. Consequently right click has the same coordinate-dependent spinner
effect as left click. It has no menu-wide "previous" meaning: outside the mode
rectangle it does not change mode, and over the lower arrow/body it increments.
The former native unconditional right-click decrement has been removed.
