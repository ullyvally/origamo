# Navigation progression, room events, and puzzle cadence

## Three-choice completion repair (confirmed)

On successful puzzle return (`DS:84b0 == 1`), `FUN_13c9_284a` obtains the
current record from `DS:9ade[mode]`, reads its center ordinal at `+0a`, and tests
three words at `DS:7734/7736/7738 + 2*(mode*113 + center)`. These are precisely
completion entries `center-1`, `center`, and `center+1`. The successful puzzle
itself was marked at `12dc:0d6b..0d77`.

If any of the three entries is zero, current record `+0e` becomes `42h`; only
when all three are nonzero does it become zero. The current record is then
copied from `DS:9ade[mode]` to synchronized/resume `DS:76cc[mode]`. State `42h`
is accepted by the chooser on the immediate success-resume path. Thus after
ordinal 14 alone, completion is `[13:0,14:1,15:0]`, the record remains `42h`,
and Pig and 'A' remain candidates. After all three it becomes an ordinary
state-zero room. State 1 is the original untouched/new chooser state.

The apparent Basic-mode exclusion at `13c9:2f13..2f43` is only the inner
navigation-loop dispatch. Choosing the adjacent-room option returns through
`FUN_13c9_1fda`; the surrounding navigation flow subsequently re-enters
`FUN_13c9_284a`, whose entry check at `13c9:29c2..29dd` accepts **both** `42h`
and `1` without a mode restriction. Consequently every valid re-entry to a
partially completed room invokes the chooser again. The native host keeps the
DOS outer and inner loops in one object, so its room-entry transition explicitly
models that outer re-entry check for state `42h`. Individual completion words
remain the sole filter; state zero after all three completions does not reopen
the chooser.

### Exhausted chooser normalization (native usability repair)

The recovered story routine writes state 1 unconditionally, including when a
target room's three completion words are already nonzero. No recovered DOS
branch has yet established how that unusual ordering is repaired. It can occur
in persistent native games (notably Long House, room 11/ordinals 52..54, and
Tut's Brain, room 22/ordinals 28..30) and otherwise produces an empty chooser.
On room entry, and immediately after a story unlock write, the native port
therefore normalizes only state 1/`42h` records with all three completion words
set back to state zero. Event/locked states are not changed. This is a deliberate
port usability correction, not a claim of confirmed DOS behavior.

## PIT and gameplay wait (confirmed)

The installed base timer programs PIT channel 0 in mode 3 (`43h <- 36h`) with
reload `26d7h` (9943), giving `1193182 / 9943 = 120.0022126 Hz`. Its handler at
`1a94:21e0` increments the 32-bit counter `DS:5416:5414`, acknowledges five of
six interrupts itself, and chains the saved BIOS INT 8 every sixth interrupt.
This yields a BIOS-chain cadence of `20.0003688 Hz`.

Origamo subsequently installs the wrapper at `1a94:219c`. It increments the
same counter and then chains to the saved `21e0` handler, which increments it a
second time. Therefore each physical PIT interrupt advances the wait counter by
two. `FUN_1f5b_030a(5,0)` stores target `0000:0005` in `DS:569e:569c` and clears
`DS:5416:5414`; `FUN_1f5b_032c` spins until the counter reaches it. Starting at
zero, targets observed are 2, 4, then 6, so one gameplay iteration waits exactly
three PIT interrupts: `3 * 9943 / 1193182 = 0.02499954 s`, or
`40.0007375` logical updates/second. Work performed before `032c` consumes this
budget; if work already exceeds it, `032c` returns without inserting catch-up
updates. The host now uses this rationally derived default while retaining
`--tick-hz` as an override.

The elapsed-time display remains based on independently accumulated real time.
SPEED preparation is unchanged: difficulty adjusts class by Expert +1/Easy -1,
clamps 0..2, and maps to 1/2/4 pixels per logical update. SPACING uses Expert
half/Easy double and clamps 10..60.

## `FUN_13c9_11ec` event dispatcher (confirmed)

| event | text pointer | exact message | return behavior |
|---:|---:|---|---|
| 2 | `25a6` | `You can not leave without the orb of time!` | restore synchronized room |
| 3 | `2481` | `The Mad Hatter's tea is AWESOME!` | restore synchronized room |
| 4 | `2522` | `You need a skull to house the Great One!` | restore synchronized room |
| 5 | `254b` | `You will be blinded if you enter!` | restore synchronized room |
| 6 | `256d` | `Bring us a spirit from the past.` | restore synchronized room |
| 7 | `24b6` | `You have no food for Haji.  Go away!` | sets per-mode redraw flag and remains |
| 8 | `245e` | `The spirits must grant you passage` | restore synchronized room |
| 10 | `23ff` | `Ask Haji for permission to enter the world of the future` | restore synchronized room |

The dispatcher does not test a separate prerequisite for event 6. The blocked
state is record 16's persistent `+0e == 6`; after its message returns, the
`DS:76cc != DS:9ade` comparison invokes `FUN_13c9_2812` and restores the prior
synchronized room. The prerequisite is represented by the original record
mutation: `FUN_13c9_1880(22)` writes 1 to record 16 `+0e` (`base + 010eh`).
That outer-entry story event is the recovered "spirit from the past" grant. Once
mutated, record 16 follows the state-1 chooser path instead of event 6. Other
confirmed mutations form the same reusable model; the complete table is below.

### `FUN_13c9_1880` story processing and writes (confirmed)

Assembly and decompiled-C extracts agree on nine recognized source values.
Eight branches run a source-specific presentation and then store the literal
word `1` through the active table pointer DS:`9b68:9b6a`; there is no mode,
completion-array, target-state, or other prerequisite test around any store.
The offsets are exactly `target * 16 + 0e`. Reprocessing a source therefore
harmlessly writes `1` again. No other persistent write or navigation-table
field write occurs in this function.

| source | target | store offset | initialized target `+0e` | before behavior | after behavior |
|---:|---:|---:|---:|---|---|
| 7 | 49 | `031eh` | 2 | event 2: orb-of-time message, restore | state-1 chooser centered on ordinal 107 |
| 16 | 11 | `00beh` | 8 | event 8: spirits-passage message, restore | state-1 chooser centered on ordinal 53 |
| 43 | 4 | `004eh` | 5 | event 5: blinded message, restore | state-1 chooser centered on ordinal 26 |
| 47 | 7 | `007eh` | 10 | event 10: Haji-permission message, restore | state-1 chooser centered on ordinal 59 |
| 22 | 16 | `010eh` | 6 | event 6: spirit-from-past message, restore | state-1 chooser centered on ordinal 56 |
| 4 | 22 | `016eh` | 4 | event 4: skull message, restore | state-1 chooser centered on ordinal 29 |
| 11 | 47 | `02feh` | 7 | event 7: food-for-Haji message, stay | state-1 chooser centered on ordinal 50 |
| 46 | 43 | `02beh` | 3 | event 3: Mad Hatter message, restore | state-1 chooser centered on ordinal 4 |

The `16 -> 11` store at `13c9:1ace` was absent from the earlier native helper
and is now restored. None of the prior seven mappings was removed or corrected,
and no further mapping exists in the function. Source 49 is the ninth branch: it calls `FUN_13c9_0aac(DS:27bc)`, runs the recovered WIN/BALL ending presentation and `FINISH.XMI`, and performs no progression-table write. See `navigation-presentations.md`.

`FUN_13c9_284a` invokes `1880` once, immediately after `FUN_13c9_2812(1)` and
before its initial state-1/42 chooser check. `FUN_1723_1214` re-enters `284a`
after puzzle gameplay returns. It is not invoked by ordinary movement, a
chooser-zero restore, a blocked event restore, or event 7's stay path inside
the long-lived inner loop. Within each matching `1880` branch, the actual store
is after the source presentation is dismissed.

The table pointer is selected for Basic, Master, or Adventure by
`FUN_1723_1214` before the call; `1880` uses that pointer generically and never
reads DS:`9b70`. The rules therefore apply identically to each of those three
separate persistent tables. Random bypasses `284a` and has no navigation table.

Record 49's initialized 16-byte record is
`{left=0,right=0,up=0,down=0,color=8,level=107,aux=0,state=2}` and its title is
`Last`. It is outside the five visible map ranges (0--48), has no ordinary
links, and must not gain a rendered marker. It is nevertheless reachable:
`FUN_13c9_000a` maps special transition `44 -> 49`. Once source 7 has changed
its state to 1, processing room 49 runs the source-49 presentation and the
subsequent `284a` state check opens its chooser. Thus it is a non-map story/
chooser record, not merely dead progression storage.

The special link does not bypass the destination's state. After the current
record becomes 49, `13c9:2f13..2f59` tests state 1/`42h` for chooser handling
and otherwise passes state 2 to `FUN_13c9_11ec`. With the stay latch clear,
`13c9:2f5c..2f85` then restores the synchronized predecessor. Event 7's Haji
message is intentionally different: it sets the stay latch and remains in room
47. Native room-49 handling must therefore honor event 2 until source 7 has
unlocked record 49.

The numbered file preserves only record 49 through `+0c`: the original writer
puts `+0e` two bytes beyond its logical 3370-byte buffer and excludes it from
file I/O, while the loader reads uninitialized rounded-allocation padding.
Native runtime state preserves an in-session mutation, but reload restores the
proven template state 2 rather than emulating undefined heap residue. Other
record state changes are preserved by
`store_navigation_state`/`save_player_state`; no parallel quest flags are
involved.

The comparison uses the live DS:`76cc`, not the auxiliary per-mode word at
DS:`9b3c`. The polling loop refreshes `76cc` from any state-zero source before
following its link, while the state-42 path synchronizes the partially solved
puzzle room. Consequently a blocked event restores the immediately preceding
valid room from the current session, even when the player file's other room
word still names an older location. The earlier native implementation updated
the wrong fields only after destination dispatch, which both left event rooms
navigable and restored stale disk state.

### Event 6 animation (confirmed)

The loader arguments resolve directly in the executable DS image:
`258e -> "indian.cep"`, `2599 -> ""`, and
`259a -> "1|2|3|4|5|#"`. `INDIAN.CEP` is in `GL00_CEP.008`; keys 1 and 2 are
80x57 and keys 3 through 5 are 80x61, all with zero CEP origins. The ordered
draw positions combine the fixed `(10eh,beh)` anchor with the initialized
coordinate arrays: `(270,193)`, `(270,193)`, `(270,190)`, `(270,189)`, and
`(268,189)`. Before each changed frame the original passes
`(270,187,48,32)` to `FUN_13c9_09d8`; that helper doubles both extent
arguments, allocates a 96x64 surface, fills it with palette index `b4h`, and
blits it at `(270,187)` before drawing the replacement frame.

Each event-loop iteration arms `FUN_1f5b_030a(10,0)`. With the recovered nested
INT-8 counter this is five physical PIT interrupts, or `24.0004425` iterations
per second. Frame 1 remains for the initial 10 iterations; each later transition
uses a four-iteration countdown. Thus the first transition occurs after about
416.66 ms, subsequent transitions after about 166.66 ms, and frame 5 remains
until Enter, Escape, or a mouse edge dismisses the event. The original call
reaches `FUN_1a94_0e3c`, while the recovered image data and native compositor
use palette index 255 as the transparent key for `INDIAN.CEP`.

All event-specific CEP animations, coordinates, wait arguments, and randomized branches are inventoried and restored in `navigation-presentations.md`.

## Navigation Escape (confirmed)

At `13c9:2d7a`, Escape calls `FUN_1723_000c`. The exact framebuffer prompt is
`Do you want to exit?`; only Y/y returns true and only N/n returns false. Mouse
input does not choose an answer. No restores the saved navigation view at the
same room and continues. Yes returns from the navigation loop to its caller.
The native host now has a front end, but navigation-to-front-end return remains
unimplemented; it terminates cleanly after Yes.
