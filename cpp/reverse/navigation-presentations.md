# Navigation and story presentations (Task 29)

This inventory is derived from the assembly of `FUN_13c9_076e`, `09d8`,
`0aac`, `0e02`, `0ef2`, `11ec`, and `1880`, plus the literal filename/key
lists in the executable and decoded shipped resources. Coordinates are logical
640x400 coordinates. CEP origins are applied by the normal keyed blitter and
palette index 255 is transparent.

`FUN_13c9_076e` creates a 210-pixel-wide dialog at `(220,150)`. Its height is
`15 * wrapped_line_count + 20 + DS:843c`; text begins at `(230,160)` and wraps
after 22 characters. `FUN_13c9_09d8` doubles its width/height arguments before
clearing with index `b4`. All `11ec`/`1880` animation loops poll Enter, Escape,
and both mouse edges on every iteration, so dismissal is allowed during—not
only after—the animation. None of these paths calls an SND/sample routine.

## `FUN_13c9_11ec` inventory

| event | CEP/archive | exact keys used | anchor / clear | wait | presentation |
|---:|---|---|---|---:|---|
| 2 | `GL00_PSW.000:CEL.CEP` | `1,3,2,4` | `(270,200)` / `(270,200,76,62)` | 100 | advances once and holds key 4 |
| 3 | `GL00_CEP.012:sydney.cep` | `1,2,3` | `(270,195)` / `(290,195,40,50)` | 20 | loops three frames |
| 4 | `GL00_CEP.013:tut.cep` | base `tut`; overlays `m1..m6`,`e1..e4` | base `(270,205)`; overlay CEP origins `(2,43)` and `(0,19)` | 10 | two original RNG tests (`%3==1`, `%10==3`) with a >2-iteration cooldown |
| 5 | `GL00_CEP.011:skullm.cep` | cycle `1x4,2x2,3x2,4x2,5x2,6x2,7x2,8x2,9x2`, repeated three times | `(270,205)` | 10 | after three full cycles, key 1 stays |
| 6 | `GL00_CEP.008:indian.cep` | `1,2,3,4,5` | `(270,193),(270,193),(270,190),(270,189),(268,189)` / `(270,187,96,64)` | 10; then 4 iterations | one pass, final frame stays |
| 7 | `GL00_CEP.007:haji.cep` | `1,2,1,2,1,2,3` | `(285,195)` / `(285,216,50,12)` | 25 | loops; sets the pre-existing stay/redraw flag and does not restore |
| 8 | `GL00_CEP.000:burial.cep` | initial `t1,t2`; six ranges `th1..th5`,`tm1..tm6`,`tn4..tn1`,`t2h5..t2h4`,`t2m1..t2m5`,`t2h4..t2h5` | `(270,195)` and `(330,195)` | 15 | six independent `%13==7` randomized tracks; the two long right tracks exclude one another |
| 10 | `GL00_CEP.007:future.cep` | `1..9,11` (key 12 is resolved but the `<10` loop never selects it) | `(270,205)` | 20 | loops ten frames |

Wait arguments use the same nested PIT service as event 6. A wait of 10 is
about 41.666 ms at the recovered 120.0022126 Hz interrupt rate; 15, 20, 25,
40, 50, and 100 are proportional (62.5, 83.33, 104.17, 166.66, 208.33,
and 416.66 ms). Event 6 additionally counts ten loop iterations before its
first transition and four thereafter.

## `FUN_13c9_1880` outer-entry inventory

Every target write occurs only after dismissal.

| source -> target | message | CEP/archive and keys | anchor | wait / behavior |
|---|---|---|---:|---|
| 7 -> 49 | `Congratulations!  The orb of time is yours.` | `GL00_CEP.000:afuture.cep`, `1..8` | `(270,210)` | 40; one pass, hold |
| 16 -> 11 | `Tut has risen.  Join us in a potlatch celebration.` | `GL00_CEP.000:apot.cep`, `1..5` | `(270,215)` | initial 50 then 30; random continuing frames |
| 43 -> 4 | `Thanks for the tea, dude.  You want my shades?` | `GL00_CEP.000:asydney.cep`, `1,2,2a,3,4,5,6,7,8,5,4,3,2a` | `(260,200)` | 50; key 1 remains the full base under the forward sequence and the final `2/2a` loop |
| 47 -> 7 | `You Haji's friend now!` | `GL00_CEP.000:ahaji.cep`, resolved `3,1,2` (frame 3 occupies two waits) | `(270,190)` | 40; one pass, hold |
| 22 -> 16 | `Can you resurrect the Great One?` | `GL00_CEP.000:atut.cep`, `1..9` | `(270,185)`; clear `(270,185,74,32)`, final height 68 | 40; one pass, hold |
| 4 -> 22 | `Hey, can I come with ya?` | `GL00_CEP.011:skullm.cep`, event-5 repeated list | `(270,205)` | 10; same helper as event 5 |
| 11 -> 47 | `Mine is yours friend.  Take some food with you.` | `GL00_CEP.000:burial.cep`, event-8 list | `(270,215),(330,215)` | 15; same randomized helper with y offset 20 |
| 46 -> 43 | `Could you bring this tea to Sydney?` | `GL00_CEP.000:aalice.cep`, `1,2,3` | `(270,190)` | 40; one pass, hold |
| 49 -> none | no dialog text inside the surface | `GL00_CEP.015:win.cep`, `1x5,2x3,3x3,2x3,5x2,6x2,5x2,8x3,9x3,10x3,12x2`; `GL00_CEP.000:ball.cep` | custom 220x200 surface at `(220,150)`; WIN anchor local `(50,105)` | 10; infinite until Enter, Space, Escape, or either mouse edge |

### Isolated room-49 ending (`FUN_13c9_0aac`)

The assembly establishes a dedicated loop, not an ordinary navigation frame
pattern. It allocates a 220x200 surface, fills it with index `b4`, retains a
one-pixel index-`20` border, and uses clipping `(1,1)..(218,198)`. Every wait-10
iteration clears the interior and draws WIN list entry 0, WIN list entry 5,
and the current entry. The counter displays entries 1..30 forever; current
entries 29 and 30 use local x=51, while all other WIN draws use local x=50.
The surface is therefore reconstructed rather than incrementally damaged.

The BALL loop has eight simultaneous records (`DI=2,4,...,16`). Their loaded
images are `white,yellow,green,orange,red,purple,blue,purple`; the final loaded
repeated `blue` pointer is not visited. At WIN entry 25, after that iteration's
drawing, the routine resets nine position words to 10 (the first is unused),
sets the batch active, and chooses `delta=random()%20`. Each active iteration
does the following for slots `i=1..8`, in order:

```
position[i] += delta - 2*i
x = position[i] - (random()%8) + 16
y = 65 - rise
rise += 6                    // once after all eight draws
```

The keyed renderer applies each BALL image's signed origin once. The next
entry-25 activation recycles the same batch after 30 draws, so the animation
has no natural endpoint. After the colored images, BALL key `win` is drawn at
local `(30,3)`, keeping the title intact. The completed offscreen surface is
then copied to screen `(220,150)`.

`FINISH.XMI` starts before resource loading and remains active through the
loop. Enter (`0d`), Space (`20`), and Escape (`1b`) terminate; unrelated keys
do not. Either mouse-edge bit is explicitly converted to Escape. Cleanup frees
the surface and CEPs and stops music, then calls `FUN_1723_0874`, mode reload
`FUN_1723_0538`, and `FUN_1723_0a3a`; `FUN_19a7_000e` follows. There is no SND
call and room 49 performs no target-record write.

Native policy after dismissal is deliberately different from DOS: the ending
always plays, but the host returns to ModeSelect and resets only the active
mode's navigation progression when all puzzle completion entries 0..112 are
nonzero. An incomplete active mode retains and saves its state and continues
by returning to its captured entry room (or evidence-backed room 44 for an old
save already synchronized at 49). Room 49 itself has no ordinary links. The
same anchor survives room 49's puzzle chooser and an unsuccessful puzzle
return, so cancelling cannot synchronize the terminal record. See
`play-mode-semantics.md`; this policy is not part
of the recovered `FUN_13c9_0aac` behavior.
Room 49 is never a native synchronization anchor; after its local chooser is
exhausted, repeated entry starts the dedicated ending directly while retaining
the traversable predecessor.

## RNG and remaining limits

The visual RNG is the recovered Microsoft LCG
`state = state*0x343fd + 0x269ec3`, result `(state>>16)&0x7fff`, followed by the
literal moduli above. The DOS seed comes from VGA-retrace timing and cannot be
reproduced identically on modern Windows; the native presentation shares the session seed used by the existing host (`--seed` remains reproducible), and deterministic tests start from 1. The branch/range behavior is exact. For room 49, the apparent two-argument RNG call in damaged decompiler output is resolved by assembly: the first pre-pushed word is the later y argument to the BALL renderer, while only literal 8 is passed to the RNG.

## Decoded resource geometry

| resource | decoded geometry and origins |
|---|---|
| `CEL.CEP` | all four keys 80x64, origin (0,0) |
| `future.cep` | all resolved keys 80x45, origin (0,0) |
| `sydney.cep` | key 1 112x91; keys 2/3 112x57; origins (0,0) |
| `haji.cep` | keys 1..3 48x50, origin (0,0) |
| `tut.cep` | `tut` 80x65 (0,0); `m1..m6` 80x21 (2,43); `e1..e4` 80x22 (0,19) |
| `skullm.cep` | keys 1..9 112x64, origin (0,0) |
| `indian.cep` | keys 1/2 80x57; keys 3..5 80x61; origin (0,0) |
| `burial.cep` | `t1` 48x64; `t2` 64x58; head groups 48x32 or 64x34; moving groups 32x15..29 with the shipped origins `(11,45)`, `(12,35)`, or `(14,30)` |
| `afuture.cep` | keys 1..8 80x45, origin (0,0) |
| `apot.cep` | keys 1..5 80x59, origin (0,0) |
| `asydney.cep` | key 1 112x64; other keys 96x31..34; origin (0,0) |
| `ahaji.cep` | keys 1..3 64x50, origin (0,0) |
| `atut.cep` | keys 1..8 96x66; key 9 80x66; origin (0,0) |
| `aalice.cep` | keys 1..3 64x62, origin (0,0) |
| `win.cep` | widths 96..192, heights 9..105; keys 2/3/5/6/8/9/10/12 carry the decoded nonzero origins used by the compositor |
| `ball.cep` | `win` 144x38 (0,0); color layers 64x90 with their shipped signed origins, including red (-4,26), white (9,9), and purple (139,10) |
