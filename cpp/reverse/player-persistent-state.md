# Player, mode, and persistent state (Task 17)

Offsets are in expanded PKWARE-DCL payloads.  **PROVEN** facts below come from
the named executable routines; uncertain semantics remain explicitly UNKNOWN.

## `SAVE.DAT` (`FUN_1723_06cc` / `FUN_1723_0874`) — PROVEN

| offset | size | meaning |
|---:|---:|---|
| 0 | 4 | unsigned player count (`DS:9650:9652`) |
| 4 | count * 19 | fixed player-name records, in display order |
| `4+19*count` | 113 * 10 | level words: completion count, average seconds, accumulated seconds, fastest (`Top`) seconds, fastest-player index |
| following | 4 * 20 * 5 | four score lists; entries are player word, score word, flag byte (shape PROVEN; flag/ranking semantics PARTIALLY PROVEN) |

The writer length is `count*19 + 0x5fe`. `FUN_10af_0e7c` permits creation while
count < 299. Original names accept only A-Z/a-z/space, at most 17 characters, occupy 19
bytes, compare case-insensitively, and append in display order. No independent
delete path was found. Re-entering the selected name offers exact text
`Do you want to start a new game?`; Yes calls `FUN_1723_0366(1)`.

## Numbered player file (`FUN_1723_0c82` / `FUN_1723_0a3a`) — PROVEN

`FUN_210a_1c0e` formats the selected index as filename `0`, `1`, etc. Supplied
files expand to 3370 (`0xd2a`) bytes.

| offset | size | meaning |
|---:|---:|---|
| 0 | word | Adventure lives (`DS:76ca`) |
| `2+242*m` | 242 | mode block, Basic/Master/Adventure/Random |
| block +0 | signed word | difficulty: -1 unset, 0 Standard, 1 Easy, 2 Expert |
| block +2 | signed word | score |
| block +4/+6/+8 | words | `DS:7ac2` / `DS:9be8` / `DS:7728` (UNKNOWN semantics) |
| block +10 | word | transient/current navigation record (`DS:9ade`) |
| block +12 | word | `DS:9b3c` (persisted auxiliary room word; navigation-loop meaning UNKNOWN) |
| block +14 | word | synchronized valid traversal record (`DS:76cc`) |
| block +16 | 113 words | per-mode ordinal completion (`DS:7736`) |
| 970 | word | selected mode |
| 972 / 1772 / 2572 | 800 each nominally | Basic/Master/Adventure 50x16-byte navigation tables |

Random has no navigation table. The 3370-byte original extent contains only
798 bytes of the nominal final Adventure table. This is an original two-byte
packing defect, not a fourth field elsewhere in the layout:

* `FUN_1723_0a3a` requests `0xd2a` bytes from `FUN_1df2_03e8`. That allocator
  rounds the physical heap block to a 16-byte boundary (`0xd30`). The writer
  packs lives, four `8+113`-word mode blocks, selected mode, then three loops
  of 50 records x 8 words. It therefore writes 3372 logical bytes, placing
  Adventure record 49 `+0e` in allocator padding, but passes exactly `0xd2a`
  to the file writer. The last word is never in the numbered file.
* `FUN_1723_0c82` obtains the expanded file buffer from `FUN_1d53_02d0` and
  unpacks the same fields and three 50x8-word loops. It consequently reads the
  final word from the rounded allocation's padding, two bytes beyond the file
  payload. Neither the loader nor allocator initializes that padding. It then
  frees the buffer. The destination Adventure table had previously been fully
  initialized by `FUN_1723_0366`, but the overread overwrites its final state
  word, so the DOS result on file load is indeterminate heap residue rather
  than persisted state or a deliberate zero.

The template record 49 is
`{left=0,right=0,up=0,down=0,color=8,level=107,aux=0,state=2}`. It is a real
story room: entering source record 7 changes its state to 1, after which room
49 opens the ordinal-107 chooser. Thus its state matters during a session.
The safe native model retains that full runtime word separately: fresh/reset
tables take the proven template value 2, in-session stores retain mutations,
and file save writes only the 798 bytes that DOS actually persisted. Reload
again starts the nonpersistent word from the template instead of reproducing
the DOS undefined allocator-padding overread. No zero or extra file bytes are
manufactured. Supplied player 0 proves
lives=3, Basic selected, Standard, score 2500, current=47, resume=42; modes
1..3 have difficulty -1.

## Initialization and selection

**PROVEN:** `FUN_1723_0366(nonzero)` copies the initial table at DS:`1aa8` to
Basic/Master/Adventure; clears all four completion arrays and mapped mode
words; sets all difficulties=-1; and selects Basic. With zero it resets only the Adventure mode block and Adventure navigation table; Random is preserved. It does not itself set lives. `FUN_10af_1446` changes zero
lives to 3 before usable mode entry, clears Adventure state, and calls 0366(0).
Native initialization models the complete usable-new-player outcome (lives 3).

`FUN_10af_0e7c` renders the 210x100 list at (215,100), displays six names,
scrolls, accepts with Enter/left click and cancels with Escape/right click.
`FUN_10af_1446` orders modes Basic, Master, Adventure, Random and preserves
each mode block. Only a mode whose difficulty is -1 calls `FUN_10af_000a`.
That routine orders Standard, Easy, Expert, initially selects Standard, and
returns 0/1/2. Difficulty and progression are therefore per-mode.

The exact reverse-cycle physical control, the visible distinction between
Escape and Standard in the difficulty routine, and Random launch/resume remain
UNKNOWN.

## Resume, progression, and save timing

+10 is disk-restored into DS:`9ade`, but `FUN_13c9_284a` immediately calls
`FUN_13c9_2812`, copying +14/DS:`76cc` into it before the first displayed room.
+14 is the live synchronized traversal base used by chooser/event restoration.
It is refreshed from ordinary state-zero rooms before link traversal, from a
partially solved state-42 room before its chooser, and after successful puzzle
return. +12/DS:`9b3c` is loaded and saved beside these words but is not read by
the recovered navigation loop; its semantics remain **UNKNOWN** rather than
being treated as a restore target. Room `+0e` mutations and individual completions serialize
directly in the numbered file rather than being rebuilt from `SAVE.DAT`.

Puzzle return updates memory but has no direct file writer. **PROVEN:** the
overall `FUN_1723_1214` exit path writes the numbered file then `SAVE.DAT`.
NEW writes the prior player before selection and the selected/new player after
selection. After room 49's infinite WIN/BALL loop is dismissed,
`FUN_13c9_0aac` stops its music and then calls the player/directory writer
family. The recovered ordering is documented in `navigation-presentations.md`. The original coordinator
retains accumulated state in memory on confirmed navigation exit and commits
it on the later confirmed front-end quit, not on every movement or on the
navigation-to-menu edge.

`persistent_state.*` retains complete expanded byte arrays and patches mapped
fields only. Its uncoded-literal DCL output is accepted by the existing
original-format decoder, preserving unknown bytes through no-op and controlled
field writes. Player append inserts the original 19-byte slot before stats.

Still UNKNOWN: score-list re-ranking details (`FUN_1723_01a4`), four mode-word
semantics, Random UI/state launch, and explicit save-event presentation. The
native framebuffer player/mode/difficulty screens remain unimplemented; this
task does not claim invented visuals as original.

## Native player/mode/difficulty flow

The native host now begins at the player-management boundary requested for this
milestone; it intentionally does not reproduce the preceding logos/title.  The
player list uses the recovered 210x100 surface at `(215,100)`, six visible
19-byte names in stored order, and the original NTOPAZ font.  The combined name
editor retains the proven 17-character storage bound but intentionally accepts
mixed-case letters, digits, and spaces; Escape cancellation is also a native
UX extension. A case-insensitive existing-name match follows the
original existing-player new-game confirmation; a missing valid name follows
`Name not found. Create a new player? (Y/N)` and appends the original 19-byte
record.

The mode stage uses `SELN0..3.CEP`, `SELSCRN.PAL`, and the exact `BUTTONS.CEP`
keys/coordinates recovered in `play-mode-screen.md`. Left-click on the mode
image advances Basic -> Master -> Adventure -> Random -> Basic; right-click
uses the reverse branch. PLAY/NEW/QUIT use the proven rectangles and mnemonic
keys. Selecting a mode changes only the selected-mode word; its independent
242-byte block is retained.

A mode with difficulty `-1` enters the recovered 260x90 chooser at `(190,150)`.
The displayed order and returned values are Standard=0, Easy=1, Expert=2. The
native implementation supports its mouse rows, Enter, and the recovered
right-click/Escape result of zero. The precise original physical trigger for
keyboard forward/reverse selection remains UNKNOWN; arrow support is confined
to the native player/difficulty list controls and is not claimed as DOS proof.
Random's subsequent gameplay launcher remains UNKNOWN and is deliberately not
substituted with a navigation table.

Creation writes the appended SAVE.DAT name record and initialized numbered file
at the original NEW-player checkpoint. Accumulated mode/navigation/gameplay
state remains in memory while playing and across navigation-to-menu return. It
is written on confirmed front-end exit, matching the proven
`FUN_1723_1214` final writer boundary rather than saving every movement.
Unknown bytes continue to round-trip unchanged.

## Task 23 mode-state refinement

Random's score and 113 completion words are genuinely used and persisted, but
its current ordinal and DS:adb2 attempt count are transient coordinator state.
Adventure owns the otherwise single file lives word. On exhaustion the menu
sets lives to 3 and `FUN_1723_0366(0)` resets only the Adventure mode block
plus the Adventure navigation table; Basic, Master, and Random are preserved.

Focused xrefs resolve block +4/DS:7ac2 as the cached navigation map-band index
and +6/DS:9be8 as the event-7 stay/redraw latch. Block +8/DS:7728 remains
UNKNOWN: only initialization and player-file load/save xrefs were found.
