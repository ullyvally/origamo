# CHOOSE PLAY MODE screen (Task 5)

## Identification

The target is the early interactive menu implemented by
`FUN_10af_1446` (`10af:1446`). This is not based only on the visible string:

* inside this function the decompiler's displaced pointer `03fa` resolves, with
  the function-local DS correction `+046f`, to DS:`0869`, literal `seln`;
* the adjacent argument `03ff + 046f = 086e` resolves to `selscrn.pal`;
* `FUN_16e5_0000(...,1)` composes `SELN0.CEP` through `SELN3.CEP`;
* `FUN_10af_0440` loads `BUTTONS.CEP` (`0157 + 046f = 05c6`) and resolves the
  key list at DS:`05d3`, beginning `basic|master|adventur|random|...`;
* the function indexes the first four resolved images with DS:`9b70` and updates
  that global modulo four.

The repeated `+046f` result across unrelated literals is the evidence for the
badly recovered pointer displacement; it is not applied outside this function
family without a matching literal.

## Function family

| address | Ghidra name | proposed role | callers | callees | evidence | confidence |
|---|---|---|---|---|---|---|
| `10af:1446` | `FUN_10af_1446` | enter, animate, and dispatch the front-end menu | `FUN_1723_1214` | functions below; input `FUN_1a94_2451`/`2501`; cleanup/fade functions | loads palette/background, runs event loop, changes `9b70`, and returns 0/1/99 | confirmed |
| `10af:0440` | `FUN_10af_0440` | load button images and initialize menu draw records | `FUN_10af_1446` | `FUN_16cc_0100`, `FUN_1f9b_0162`, `FUN_18d0_03a6` | resolves the ordered `BUTTONS.CEP` key list and initializes records at `8444`..`84a4` | confirmed |
| `10af:041a` | `FUN_10af_041a` | remove draw records/free buttons | `FUN_10af_1446` | `FUN_1df2_0794` | zeros image pointers and releases bundle at `6b96:6b98` | confirmed |
| `10af:06d4` | `FUN_10af_06d4` | load animation image set | `FUN_10af_1446` | loader, resolver, drawable initialization | resolves a 13-entry resource list into `6bf0` and clears 13 records | probable; filename pointer remains UNKNOWN |
| `10af:0550` | `FUN_10af_0550` | update 13 decorative animation records | event loop | RNG and `FUN_18d0_03a6` | randomizes frame, position, velocity, and visibility | confirmed behavior; exact visual role unknown |
| `10af:0864` | `FUN_10af_0864` | advance decorative front-screen animations | event loop | RNG, `FUN_10af_0798` | chooses one of several resolved CEP animation sources | probable |
| `1a94:2451` | `FUN_1a94_2451` | input button-state query | menu loop | UNKNOWN | result bits 0 and 1 are tested beside mouse coordinates/button-edge global `ada6` | probable |
| `1a94:2501` | `FUN_1a94_2501` | keyboard/event-code query | menu loop | UNKNOWN | results are compared with `0e`, `0f`, `6e`, `70`, `71`, `1b`, `10`, `11` | confirmed query; several key meanings probable |

## Composition

The 640x400 opaque base is:

| sequence | caller | member/key | x | y | renderer | confidence |
|---:|---|---:|---:|---:|---|---|
| 1 | `FUN_16e5_0000` | `SELN0.CEP` / `1` | 0 | 0 | `FUN_1a94_0c0e` | confirmed |
| 2 | same | `SELN1.CEP` / `1` | 0 | 100 | same | confirmed |
| 3 | same | `SELN2.CEP` / `1` | 0 | 200 | same | confirmed |
| 4 | same | `SELN3.CEP` / `1` | 0 | 300 | same | confirmed |

All four real images decode to 640x100. `SELSCRN.PAL` is passed to
`FUN_16cc_009c`, then to `FUN_1e83_02c8` during the fade. Palette association:
**confirmed**.

`FUN_10af_0440` creates these overlay draw records:

| order | key/source | x | y | evidence | confidence |
|---:|---|---:|---:|---|---|
| 1 | one of `basic/master/adventur/random`, indexed by `9b70` | 30 | 69 | record `8444`; pointer `6b9a + 4*9b70` | confirmed |
| 2 | key `play` | 30 | 22 | record `8456`; pointer `6bb2` from ordered key table | confirmed |
| 3 | key `new` | 113 | 22 | record `8468`; pointer `6bae` | confirmed |
| 4 | key `quit` | 192 | 22 | record `847a`; pointer `6bb6` | confirmed |
| 5 | `BUTTONS.CEP` key `1` (then key `2`) | 548 | 22 | record `848c`; DS:`00d0` initializes to 11 | confirmed |
| 6 | `BUTTONS.CEP` key `a` (activation states `b`,`c`) | 468 | 22 | record `849e`; DS:`00ce` initializes to 8 | confirmed F1/tone control |

The mode labels are separate 144x32 CEP images, not font text. `play`, `new`,
and `quit` are separate 80x32 images. The selected mode is represented by
replacing record `8448:844a` with the selected image pointer and invalidating
record `8444`; the base screen supplies the rest of the presentation. Exact
transparency semantics are those of `FUN_18d0_03a6` and remain **UNKNOWN**.

Task 21 resource validation finds `BUTTONS.CEP` in `GL00_CEP.001`. Keys
`a`, `b`, `c`, `1`, and `2` are all 64x54 with origin `(0,0)`. Assembly
`10af:18e0..1905` gives the first control's inclusive hit rectangle
`x=472..528, y=22..74` and event code `0e`; its activation advances `a -> b ->
c -> a` and calls the original tone/music functions. The native port restores
the exact initial `a` image at `(468,22)` and retains that recovered hitbox,
but intentionally assigns it to the custom Settings overlay.

## Input and contract

| input/event | action | evidence | confidence |
|---|---|---|---|
| lower arrow or other mode-body click | increment `9b70`, wrap 3 -> 0 | `10af:182b..18b7` | confirmed |
| upper-arrow click | decrement `9b70`, wrap 0 -> 3 | `10af:1857..1895` | confirmed |
| event code `70h` | accept/play current mode | direct branch to return-1 cleanup | confirmed code; probable `P` mnemonic |
| mouse activation in x=32..98, y=22..54 | accept/play current mode | hit-test before `LAB_10af_1ba6` | confirmed |
| event code `6eh` | new-player path | direct comparison and associated x=114..180, y=22..54 hit-test | confirmed code; probable `N` mnemonic |
| mouse activation in x=114..180, y=22..54 | new-player path | explicit inequalities | confirmed |
| event `71h` or `1bh` | invokes quit confirmation; returns 0 only if confirmation returns 1 | direct comparison/call `FUN_1723_000c` | confirmed codes; probable `Q` and Escape |
| mouse activation in x=194..258, y=22..54 | same quit-confirmation path | explicit inequalities | confirmed |

Task 5.1 resolves DS:`ada6 & 1` as physical left-button down and confirms that
a left press over the mode control takes the forward increment path. DS:`ada6 &
2` is right-button down, and right-click PLAY does not activate it. The physical
trigger for the existing reverse block and any arrow-key synthesis remain
**UNKNOWN**.

On acceptance the function returns `1`; quit confirmation returns `0`; one
special caller retry condition uses return `99`. `FUN_1723_1214` immediately
uses the retained DS:`9b70` value to select the per-mode state pointer.

## Task 5.1 runtime correlation

The supplied original-runtime observations resolve the physical forward path:
left-button press (`DS:ada6 & 1`) on the mode control increments DS:`9b70` and
the existing compare/wrap changes 3 to 0. The resulting observed sequence is
Basic -> Master -> Adventure -> Random -> Basic. The function immediately
replaces `8448:844a` from `6b9a + 4*9b70` and calls `FUN_18d0_03a6(8444)` to
redraw the mode record.

The input is press-edge latched: local latch is set on the first down sample and
cleared only after a zero button sample. Mouse motion produces no visual hover
change, left-click PLAY reaches return 1, and right-click PLAY does nothing.
Task 26 subsequently resolves the reverse trigger as the upper arrow and proves
that either mouse button follows the same coordinate-dependent branches. No
keyboard selection mapping is proven. See `play-mode-input.md`.

## Task 22: confirmed original leaf animation

`FUN_10af_06d4` resolves literal `leaves.cep`; archive inspection locates
`LEAVES.CEP` in `GL00_CEP.008`. Its exact resolver list is
`1|2|3|4|5|d1|d1|d2|d2|d2|d2|d3|d3|d3|d4|d4|d4|d5|d5|d5|d6|d6|d6|#`.
Thus the table contains 23 references (11 unique CEP keys), while the update
routine owns exactly 13 animation records. Keys 1..5 decode as 16x8 origin
(0,0); d1/d2/d3 are 16x8 with origins (19,2), (18,2), (19,2); d4 is 32x10
origin (9,-1); and d5/d6 are 48x10 origin (0,0). Palette index 255 fills the
transparent area and the native keyed draw uses it.

Assembly and C agree on these `FUN_10af_0550` per-update rules: every inactive
record spawns on random(80)==7; an ordinary spawn starts at x=36..143 and
y=172..221, while one random(3) branch uses one of nine fixed right-side
coordinate pairs. Velocity is random(6)+1. Active leaves move down by velocity,
drift horizontally by -4..+5, and cycle keys 1..5. They are hidden beyond
x=35..605, y=380 for the ordinary group, or y=350 for the special group. A
water landing transition is described below.

### Task 28: recovered water landing

The landing transition is wholly inside the same `FUN_10af_0550` loop and the
same thirteen 30-byte records; it is not owned by a second animator. After a
state-1 leaf moves, assembly `10af:0590..05ac` changes its state to 2 exactly
when `182 < x < 362` and `336 < y < 374` (x=183..361, y=337..373). Both spawn
groups run this test. The later terminal tests still remove a record when
group 1 has y>380, group 2 has y>350, x<35, or x>605. Thus a side exit never
splashes, and a special leaf already beyond y=350 is removed even inside the
water rectangle.

State 2 no longer moves or wraps through 1..5. It holds x/y and advances the
same table index once per menu update. After any remaining falling entry at
collision, the literal splash tail is
`d1,d1,d2,d2,d2,d2,d3,d3,d3,d4,d4,d4,d5,d5,d5,d6,d6,d6`.
The repetitions are frame durations: 2, 4, 3, 3, 3, and 3 update ticks. An
index greater than 22 clears the record; the DOS code then submits it at hidden
x=1000, preventing a stale final image. Independent records may splash
concurrently.

The draw record receives unchanged logical x/y and the renderer applies the
decoded CEP origins directly: d1/d3 (19,2), d2 (18,2), d4 (9,-1), and d5/d6
(0,0). Palette index 255 remains transparent. `FUN_10af_0550` has RNG and draw
submission calls but no audio call, so no splash sound is proven or added. Its
sole caller at `10af:179b` is the interactive play-mode loop. The adjacent
`FUN_10af_0864` and its `FUN_10af_0798` helper were checked and are a separate
decorative state machine, not owners of these thirteen records.

Task 22 restores the confirmed falling leaves with 13 records and the original
sprites/ranges; Task 28 completes the state-2 splash. Its private deterministic PRNG is intentionally isolated from
puzzle randomness. A native fixed-time wrapper runs the recovered update step
at a 40 Hz baseline; `menu_leaves_speed=5` is 1.0x, and values 1..10 multiply
that cadence, including splash timing, by speed/5. Configurable speed is not DOS-original.

## Task 26 spinner resolution

The original 144x32 mode image at `(30,69)` is controlled by the slightly
larger inclusive DOS hit region `x=30..162, y=68..98`. Assembly
`10af:1857..1889` makes `x=146..162, y=68..82` the upper/decrement arrow and
wraps 0 to 3. The remainder of the outer region—including the lower arrow
`x=146..162, y=83..98` and the label body—uses `10af:18ac..18b7` to increment
and wrap 3 to 0. Both mouse buttons follow these coordinate branches. These
facts replace the earlier physical-trigger UNKNOWN; the supplied DOS runtime
observation independently confirms that the two visible arrows operate in
opposite directions.
