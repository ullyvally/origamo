# Global-state catalogue (analysis only)

All offsets below are Ghidra data offsets (normally DS-relative). Types are inferred only where repeated access widths establish them. “UNKNOWN” is intentional where the exports do not support a meaning.

| Address | Width / shape | Proposed meaning | Evidence | Confidence |
|---|---:|---|---|---|
| `0048e` | word | graphics-enabled flag | `FUN_13c9_284a` guards background restore/draw calls with nonzero tests. | probable |
| `005c` | word | runtime/loader state | MZ `entry` writes `4b50h`; downstream meaning is UNKNOWN. | unknown |
| `075a` | word | selected puzzle/result index | Set to positive return from `FUN_13c9_1fda` minus one. | probable |
| `1dc8` | word | selected puzzle/result id | Set to the unmodified positive return from `FUN_13c9_1fda`. | probable |
| `1e40..1e9b` | 23 `(word,word)` pairs | special room-link table | Linear scan by `FUN_13c9_000a`. | confirmed |
| `5698:569a` | far pointer | default screen/surface | Repeatedly passed to `FUN_1a94_258e` before whole-screen fades/restores. | probable |
| `58e0,58e2,58e4,58e6` | four words | current clip left/right/top/bottom | Set by `FUN_1a94_2802`; tested by pixel functions. | confirmed |
| `58e8:58ea` | far pointer | current pixel base | Set from selected image object at `object+12h`; used in pixel address calculation. | confirmed |
| `58ec` | word | current stride or row metadata | Copied from object word 4 and used by blitters; exact unit is UNKNOWN. | probable |
| `58ee:58f0` | far pointer | current row-offset table | Indexed by `y*2` in get/put-pixel routines. | confirmed |
| `6d40` | word | current room range base | Subtracted from room ids while mapping clickable rectangles to exits. | probable |
| `6d42..6d4c` | RGB triplets / scratch | room-map marker colors | Initialized to `(63,63,63)` and `(0,0,0)` variants and passed to DAC writer. | confirmed |
| `6d4e` | word | room-loop state flag | Initialized to 1 at `FUN_13c9_284a`; further meaning UNKNOWN. | unknown |
| `6d50` | pointer | clickable-region array | Each entry is four words `(left,top,right,bottom)` in `FUN_13c9_284a`. | confirmed |
| `6d52` | word | clickable-region count | Bounds the eight-byte-entry scan. | confirmed |
| `6d54` | word/boolean | blinking phase | Alternates after timer `ada0` exceeds 50/100 in `FUN_13c9_00f8`. | probable |
| `6d56` | word/boolean | room-redrawn flag | Cleared each navigation iteration, set after click-triggered redraw, checked before restoring background. | probable |
| `6d68` | far pointer | **UNKNOWN resource object** | Used by game rendering; insufficient evidence to name. | unknown |
| `76b4` | word | two-digit counter | Split by 10 and drawn by `FUN_1000_007a`. Whether score, moves, or another counter is UNKNOWN. | confirmed only as counter |
| `76ca` | word | adventure-life/progression counter | Decremented in gameplay and tested specially for mode 2; exact user-facing label is not established. | probable |
| `76cc[]` | word per mode | saved/current safe room id | Restored into current room by `FUN_13c9_2812`; updated for normal rooms. | confirmed |
| `7708,770a` | words | previous mouse x/y | Compared to `9b1c/9b1e` and updated after cursor redraw. | confirmed |
| `7736...` | 3 × 113 words | per-mode ordinal completion table | success writes `[mode*113+ordinal]=1`; resume tests center-1/center/center+1 through addresses `7734/7736/7738`, clearing room `+0e` only when all three are complete | confirmed |
| `8414` | word | two-digit counter | Split into tens/ones by status display; meaning UNKNOWN. | confirmed only as counter |
| `843c` | word/boolean | gameplay transition flag | Initialized on entering `FUN_13c9_284a`, cleared in one resumed-adventure path. | unknown |
| `843e` | far pointer | cursor/background image | Blitted at current/previous mouse positions in navigation loop. | probable |
| `84b0` | signed word | pending game/room outcome | Compared with 1; elsewhere set to `fffeh`; exact enumeration UNKNOWN. | probable |
| `9b1c,9b1e` | words | mouse x/y | Range-tested for cursor direction zones and click rectangles. | confirmed |
| `9b20` | word | adventure progress baseline | Used with per-mode total and quotient/remainder by `0x2ee`; units UNKNOWN. | unknown |
| `9b26:9b28` | far pointer | saved display allocation | Obtained from `FUN_16cc_009c`, released at loop exit. | probable |
| `9b32` | word | one-digit counter | Used to index digit graphics in `FUN_1000_007a`; meaning UNKNOWN. | confirmed only as counter |
| `9b68:9b6a` | far pointer | room-record array | Current room id indexes records of exactly `0x10` bytes. | confirmed |
| `9b70` | word | play mode index | Strings contain Basic/Master/Adventure/Random; code indexes parallel state arrays with it and treats value 2 specially. Task 5 confirms the full numeric mapping; see the correction table below. | probable |
| `9b76` | word/boolean | suppress palette animation | `caseD_1` does nothing when nonzero. | probable |
| `9b78` | byte/boolean | end/abort flag | Set immediately before early successful return from navigation when adventure counter is zero. | unknown |
| `9bda:9bdc` | far pointer | palette buffer | Passed to DAC writers/fades throughout. | confirmed |
| `9bb4,9bb8` | words | cached displayed counters | Compared to `9b32` and `76b4`, then updated after rendering. | confirmed |
| `ada0` | word | blink/frame timer | Thresholded and reset by `FUN_13c9_00f8`. | probable |
| `ada6` | byte flags | mouse button/event flags | Bit 0 gates click handling. | probable |
| `adac,adae` | words | cursor image dimensions/offsets | Passed with mouse coordinates to cursor rectangle routine. Exact interpretation UNKNOWN. | unknown |
| `0000:0020/0022` | interrupt-vector words | original INT 8 vector | Saved by `FUN_1a94_22aa`/`2284` before installing custom timer handler. | confirmed |
| `3000:29ec/29ee` | words | runtime relocation values | Written by `entry`; semantic role UNKNOWN. | unknown |

## Important structural facts

* A room record is 16 bytes. Words `+0,+2,+4,+6` are followed for direction masks `8,4,1,2`; `+8` supplies a palette index; `+0a/+0c` participate in progression; `+0e` selects normal (`0`), puzzle (`1`/`42h`), terminal (`-1`), or another event. The *semantics of values other than these control-flow categories remain UNKNOWN*.
* No global has been renamed in the binary or source. These are documentation aliases only.

## Task 2: resource-manager state

| Address | Width / shape | Proposed meaning | Evidence | Confidence |
|---|---:|---|---|---|
| `5516` | word boolean | glue-mode enabled | Set by `FUN_1ed7_00c6`; selects glue branches in `FUN_1d53_02d0`/`FUN_1dac_*`; cleared by `FUN_1ed7_0822`. | confirmed |
| `5518` | word | discovered archive count | Filled by `FUN_1dac_0092`; bounds archive initialization loop. | confirmed |
| `71ce:71d0` | far pointer | PKWARE input/output cursor | Advanced by callbacks `1d53:00a6` and `1d53:011c`; initialized to expanded allocation for output. | confirmed |
| `71d2:71d4` | dword | memory-input consumed count | Incremented by `FUN_1d53_00a6`. | confirmed |
| `71d6:71d8` | dword | expanded size / callback bound | First four stored bytes are read here, then used as allocation size. | confirmed |
| `74de:74e0` | dword | remaining stored member bytes | Initialized from member record `+14`; bounded/decremented by `FUN_1ed7_077c`. | confirmed |
| `74e2:74e4` | far pointer | temporary enumerated archive-name list | Returned by `FUN_1dac_0092`, consumed and freed during glue initialization. | confirmed |
| `74e6` | `13 * archive_count` bytes | copied archive filename table | Selected by `archive_index*0x0d` in glue open routines. | confirmed |
| `7686:7688` | far pointer | 22-byte glue-member table | Allocated by `FUN_1ed7_00c6`, searched by `FUN_1ed7_0342`, freed by `FUN_1ed7_0822`. | confirmed |
| `768a` | word | total glue-member count | Sum of each archive count; bounds lookup. | confirmed |
| `7706` | word | standalone-file handle for PKWARE callback | Read by `FUN_1d53_006e`; glue mode uses the streaming accessor instead. | probable |

## Task 5 corrections/additions

| Address | Size | Interpretation | Evidence | Confidence |
|---|---:|---|---|---|
| `9b70` | word | selected mode: 0 Basic, 1 Master, 2 Adventure, 3 Random | indexes consecutive resolved `BUTTONS.CEP` images at `6b9a`; explicit modulo-four updates; downstream state-pointer branches and random/adventure special cases | confirmed |
| `6b9a`..`6bcf` | 14 far pointers | resolved `BUTTONS.CEP` image-key table | `FUN_10af_0440` resolves DS:`05d3` list and indexes first four with `9b70` | confirmed |
| `8444`..`84af` | six 18-byte draw records | mode and top-button overlay records | initialized and submitted by `FUN_10af_0440`; first record pointer changes on selection | confirmed |
| `ada6` | word/bit mask | input edge/button state used by menu | tested with `FUN_1a94_2451` bits in event loop | probable; precise bit meaning unknown |

## Task 5.1 front-end globals

| Address | Size | Interpretation | Evidence | Confidence |
|---|---:|---|---|---|
| `048e` | word | mouse-driver-present flag | result of `FUN_19f8_0006`; selects INT 33h path in `FUN_191d_000e` | confirmed |
| `ada6` | word | current activation/button mask; bit 0 left, bit 1 right | direct INT 33h BX store plus supplied left/right runtime behavior | confirmed |
| `9650:9652` | dword | player count | first SAVE.DAT dword; name-entry lookup/append bound | confirmed |
| `7ad0:7ad2` | far pointer | 19-byte-stride player-name table | SAVE loader and name entry/lookup | confirmed |
| `087e` | word | selected player index | name lookup/create and downstream score/state use | confirmed |
| `9ade + 2*mode` | four words | current per-mode stored location/index | SAVE-loaded block and `FUN_13c9_284a` table indexing | probable semantic, confirmed use |
| `75a` | word | selected level/state ordinal used after front-end | assigned from selector result minus one and consumed throughout next-state setup | probable |

## Task 6 gameplay globals

| Address | Size | Interpretation | Evidence | Confidence |
|---|---:|---|---|---|
| `9b68:9b6a` | far pointer | currently selected mode's 16-byte record table | assigned from `76c6`, `7acc`, or `7720`; indexed throughout `FUN_13c9_284a` | confirmed |
| `9ade`..`9ae5` | four words | current record index for each mode | indexed by `2*9b70`, changed from record links, restored by player-specific state load | confirmed |
| `76cc`.. | words | synchronized/resume record indices per mode | normal rooms synchronize it; blocked room events restore `9ade` from it; successful puzzle return updates it to the puzzle room | confirmed |
| `8436` | word | selected ordinal-associated numeric value | set by `FUN_13c9_1fda`, adjusted by difficulty selection | probable |

## Task 7 ITM runtime globals

| address | size | interpretation | evidence | confidence |
|---|---:|---|---|---|
| `DS:0574` | 238 bytes / 119 pointers | complete level-indexed basename table used to generate `<base>.itm` | code index plus raw-MZ mapping; see `level-resource-table.md` | confirmed |
| `DS:85e6` | `30 * DS:9ba6` bytes | transformed runtime records derived from the loaded ITM | `FUN_188f_0350` writes with `0x1e` stride; `FUN_1000_0466` and `FUN_12dc_*` consume | confirmed |
| `DS:9ba6` | 2 | loaded ITM record count | assigned from expanded payload word 0 at `188f:0374-0377` | confirmed |
| `DS:7ad4` | far-pointer table, extent UNKNOWN | image table indexed as `field_02*5+field_00` | `FUN_1000_0466`, listing `1000:0479-04c8` | confirmed role; contents UNKNOWN |
| `DS:84b0` | 2 | common interaction-loop exit/result state; `1` selects successful accounting | `FUN_12dc_01c4` writer; `FUN_12dc_09d4` loop and post-loop comparisons | confirmed operation; complete enum UNKNOWN |

## Task 13 gameplay panel/player state

| Address / file offset | Width | Meaning | Owners / access | Confidence |
|---|---:|---|---|---|
| `DS:087e` | word | selected player index | front-end selection; copied to Top-owner field | confirmed |
| `DS:7ad0:7ad2` | far pointer | array of 19-byte player names | `FUN_1723_06cc`, panel Top-name copy | confirmed |
| `DS:9b70` | word | mode 0 Basic, 1 Master, 2 Adventure, 3 Random | menu, player state, panel/accounting | confirmed |
| `DS:9c04 + 2*mode` | word | difficulty: -1 unset, 0 Standard, 1 Easy, 2 Expert | player block and score adjustment | confirmed |
| `DS:85d8 + 2*mode` | signed word | per-mode score | success/loss/Master bonus and panel | confirmed |
| `DS:9ade + 2*mode` | word | current room/title-table index | player block; indexes `DS:1dc8` | confirmed |
| `DS:76ca` | word | Adventure lives | player-file first word, panel, loss decrement | confirmed |
| `DS:adb2` | word | attempt number displayed by Random | reset success/increment loss | confirmed |
| `DS:966e + 10*ordinal +0` | word | completion count | global SAVE and success accounting | confirmed |
| same `+2` | word seconds | floor average completion time | recomputed as `total/count` | confirmed |
| same `+4` | word seconds | cumulative completion time | success and Master bonus source | confirmed |
| same `+6` | word seconds | Top/fastest completion | minimum nonzero elapsed time | confirmed |
| same `+8` | word | player index owning Top | resolves through name table | confirmed |

Expanded `SAVE.DAT` is: dword player count, `count*19` name bytes, 113 ten-byte
level-stat records, then four groups of twenty five-byte high-score entries.
Each numbered player file expands to 3370 bytes: lives at `+0`, four 242-byte
mode blocks beginning at `+2`, selected mode at `+970`, then three 50-record
room tables. Each mode block starts with eight words; the recovered panel fields
are difficulty at `+0`, score at `+2`, and current room/title index at `+10`,
followed by 113 completion words. Unneeded intervening meanings remain UNKNOWN.

## Task 23 mode globals

| global | recovered role | confidence |
|---|---|---|
| `DS:adb2` | transient Random attempt count; 1 initially, loss increments, success resets | confirmed |
| `DS:9ba8` | one-shot forced Random ordinal, or -1 for RNG selection | confirmed |
| `DS:0860` | direct/Random puzzle path active flag | confirmed |
| `DS:76ca` | Adventure-owned lives persisted at player offset 0 | confirmed |
| `DS:9b20` | transient Adventure extra-life score floor | confirmed |
| `DS:76d4` | transient score-minus-floor delta | confirmed |
| `DS:7ac2[mode]` | cached navigation map-band index | confirmed |
| `DS:9be8[mode]` | event-7 stay/redraw latch | confirmed |
| `DS:7728[mode]` | load/save/reset only; semantics UNKNOWN | unknown |
