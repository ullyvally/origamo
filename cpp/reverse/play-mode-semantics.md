# Play-mode semantics (Task 23)

Confidence labels below mean **CONFIRMED** from the listed DOS code unless a
cell explicitly says otherwise. Native F1/F2 presentation is outside this
original-mechanics table.

| behavior | Basic (0) | Master (1) | Adventure (2) | Random (3) |
|---|---|---|---|---|
| launch path | `FUN_13c9_284a` navigation | same generic navigation | same generic navigation | coordinator selects ordinal directly; no navigation table |
| navigation | selected Basic 50-record table | selected Master table | selected Adventure table; mode checks add lives behavior | none |
| difficulty | per-mode first-use Standard/Easy/Expert | same | same | same first-use chooser and runtime adjustments |
| panel | Score + Basic | Score + Master | Score + Lives + Adventure | Level N + No. Tries + Random |
| success score | add difficulty-adjusted TUNE score | add adjusted score, then bonus below | add adjusted score | add adjusted score even though panel shows tries |
| failure score | subtract adjusted score | same | same, and decrement life | same |
| bonus | none | previous cumulative completion seconds, if signed value >0 | extra life rule below | none |
| lives | not read by mode mechanics | not read | decrement after ordinary loss; extra-life threshold after success | not read |
| tries | none | none | none | transient, starts 1; loss increments; success resets 1 |
| completion | selected mode's 113-word array | same | same | success also writes selected ordinal in Random array |
| after success | navigation outer re-entry | navigation outer re-entry | navigation outer re-entry and possible extra life | choose a fresh random ordinal and launch directly |
| after loss | navigation restores prior room | same | same if lives remain; zero returns menu/reset | retry identical ordinal directly |
| confirmed quit | navigation/menu, with no outcome accounting | same | same | return menu; no score/tries/completion mutation |
| reset | full NEW reset | full NEW reset | full NEW, or exhaustion reset described below | full NEW only; Adventure exhaustion preserves Random block |
| persistent fields | own block and navigation table | own block/table | own block/table plus file word 0 lives | own block only; tries/current random ordinal are transient |

## Mode-conditioned branch map

| condition / address | state | effect | confidence |
|---|---|---|---|
| `1723:135d..137f`, mode 3 or direct-play flag | `9ba8`, `075a`, RNG | forced ordinal or `random(113)`; clears one-shot forced value | CONFIRMED |
| `10af:172c..1784`, event 11h | numeric editor / `9ba8` | 1..113 becomes ordinal 0..112 and selects Random; empty Enter cancels | CONFIRMED |
| `12dc:0b4e..0d71`, all modes | score, statistics, completion | add adjusted score; update per-level stats; set per-mode completion | CONFIRMED |
| `12dc:0d12..0d64`, mode 1 | total seconds, score | bonus = new total - current elapsed = previous cumulative total; add only when signed bonus >0 | CONFIRMED |
| `12dc:0dd7..0e96`, loss/mode 2 | score, lives | subtract adjusted score; Adventure decrements life and changes result to -2 at zero | CONFIRMED |
| `13c9:295e..29a8`, successful Adventure return | Adventure score, `9b20`, lives | if score-threshold >750, floor score to 750 multiple and add one life | CONFIRMED |
| `10af:1630..1655`, lives zero | lives, Adventure state | set lives=3 and reset Adventure only | CONFIRMED |
| `12dc:0c49..0d0c`, Random success | tries, WINA/WINB | first/>10 heading, generated line, tries=1 | CONFIRMED |
| `12dc:0e20..0e78`, Random loss | tries, LOSEA/LOSEB | first/repeat heading, generated line, increment tries | CONFIRMED |

## Exact arithmetic

Difficulty operates before the common loop: Easy subtracts `score/4`, Expert
adds `score/4`, using signed integer division toward zero. Runtime speed is
base-1/base/base+1 clamped 0..2 and spacing is doubled/unchanged/halved then
clamped 10..60. This setup is outside the mode check and therefore applies to
all four modes.

Master's success bonus is not the displayed post-update average. The common
loop first adds elapsed seconds to the global level total, then subtracts the
current elapsed value, yielding the previous 16-bit cumulative total. It adds
that signed word only when greater than zero.

On player load, Adventure's transient reward floor is `(score/500)*500`.
After an award it becomes `(score/750)*750`. A reward requires the signed score
minus that floor to be strictly greater than 750. This odd 500/750 asymmetry is
preserved because both constants are explicit in assembly.

## Random details

`FUN_1f96_0042(0x71)` advances the Microsoft LCG (`state = state*0x343fd +
0x269ec3`) and returns `(state>>16 & 0x7fff) % 113`. Completed levels are not
excluded and can repeat. Loss retains `DS:075a`; success selects again; quit
clears direct-play state and returns to the menu. The numeric editor accepts
spaces/digits up to three positions plus Backspace, terminates only on Enter,
and has no Escape branch. Empty Enter is the silent cancel.

`FUN_127b_039a/0438/04d6/0574` load `TUNE.DAT` sections WINA, WINB, LOSEA,
and LOSEB. Each reads its declared line count and selects one with the same
LCG modulo count. WINA/LOSEA apply through try 10; WINB/LOSEB start at 11.
These helpers only construct text; state changes occur in `FUN_12dc_09d4`.

## Adventure lifecycle and reset

New-player/full reset initializes lives to 3 as part of the usable menu state.
Every Adventure loss subtracts score and then decrements lives. At zero the
result becomes -2, the coordinator returns to the menu, and the menu restores
lives=3 and invokes `FUN_1723_0366(0)`: only the Adventure mode block is
cleared to unused and the Adventure navigation table is restored; Basic,
Master, and Random remain intact. Lives are otherwise preserved through mode switches,
menu returns, file save, and reload.

## Persistent words +4/+6/+8

* +4 / DS:`7ac2`: **CONFIRMED** cached navigation map-band index 0..4. It is
  recomputed from room ranges by `FUN_13c9_03b8` and persisted.
* +6 / DS:`9be8`: **CONFIRMED** event-7 stay/redraw latch. Event 7 sets it;
  `FUN_13c9_284a` consumes and clears it rather than restoring the prior room.
* +8 / DS:`7728`: **UNKNOWN**. Focused executable xrefs find only initialize,
  player-file load, and player-file save. Native code preserves it unchanged.

## Statistics, independence, and end conditions

Every success updates the single SAVE.DAT per-level completion count, total,
average, fastest time, and fastest-player index before mode-specific messaging.
These global level statistics are distinct from each player's four scores and
completion arrays. Loss and confirmed quit do not update them. The audited
coordinator/common-loop functions contain no all-puzzles or score-threshold
mode ending. Adventure exhaustion is the only confirmed mode-level termination
boundary in this scope; any separate cinematic after broader story completion
remains **UNKNOWN**.

Selecting another mode changes only `DS:9b70`. Each mode's difficulty, score,
three auxiliary words, current/synchronized words, and completion array remain
independent. Basic/Master/Adventure also select separate copies of the same
initial 50-record table; navigation and `FUN_13c9_1880` operate generically on
the selected pointer, with only the explicit Adventure branches listed above.

## Native full-completion policy

**This is an intentional native policy, not recovered DOS behavior.** Room 49
and its complete WIN/BALL ending remain accessible regardless of how many
puzzles have been solved. The completion decision is made only after that
animation is dismissed and examines exactly the active mode's puzzle entries
0..112; compatibility entries 113..118 are ignored.

If any of those 113 entries is zero, the room-49 persistence boundary returns
directly to the traversable room from which room 49 was entered and saves that
corrected current/synchronized position. Room 49 has no ordinary directional
links. For older saves already carrying both positions as 49, the native port
uses room 44 as the fallback because `FUN_13c9_000a` proves the `44 -> 49`
special transition. This return anchor is also retained while room 49's puzzle
chooser is active: cancelling or returning unsuccessfully from that puzzle
restores the traversable anchor rather than synchronizing the terminal record.
Room 49 never becomes the native return anchor: its predecessor remains the
anchor through chooser use, puzzle launch/return, the ending, and repeated
entry. Once its local chooser candidates are exhausted, entering room 49
starts the final ending immediately even when global completion is below
113/113.
This is native policy, not recovered DOS behavior. If all 113 are nonzero,
only the active Basic, Master, or Adventure navigation state is restored from
the original 50-record template, its 113
completion flags and room words are reset, that reset is persisted, and the
host returns to ModeSelect. The active mode's score, difficulty, auxiliary
+4/+6/+8 words, lives, player identity, global statistics, and every other
mode remain unchanged. Random has no navigation table and is unaffected.

## Task 26 Random pre-launch prompt

For every direct-play iteration (`DS:0860 != 0`), coordinator
`FUN_1723_1214` formats DS:`2a4b`, exact text `Press enter to play %s`, with the
selected display-name pointer `DS:0662[DS:075a]` at `1723:1603..161b`. It then
calls the common `FUN_13c9_076e` presentation before loading
`DS:0760[DS:075a]` music and entering `FUN_12dc_09d4`. The common presentation
uses the active `NTOPAZ11.FNP`, wraps after 22 characters, draws a 210-pixel
wide index-`b4` panel with index-`20` one-pixel frame at `(220,150)`, and sizes
height as `15*line_count+20`.

The dialog loop accepts Enter, Escape, left click, or right click. Its boolean
return distinguishes affirmative versus other dismissal, but this coordinator
call discards that return, so every one of those inputs starts the already
selected ordinal. In particular, Escape is intentionally not cancellation,
matching supplied DOS runtime evidence.

The direct-play flag stays set across Random rounds. Before the common setup,
`DS:84b0 != -1` selects a new ordinal (forced `DS:9ba8` once, otherwise the
113-way LCG); `DS:84b0 == -1` retains `DS:075a` for loss retry. Thus the prompt
occurs for the initial random choice, an explicit starting-level choice, every
new post-success ordinal, and every same-ordinal post-loss retry. Confirmed quit
(`-3`) clears direct play before returning to the menu. The prompt itself does
not advance the RNG, and its dismissal does not select again.
