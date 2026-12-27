# Function catalogue (analysis only)

## Method and limits

Addresses are 16-bit Ghidra `segment:offset` addresses. Names are exactly those in the supplied export. “Caller” means a direct call visible in that export; indirect calls and paths lost by Ghidra are reported as **UNKNOWN**. The export contains serious warnings around `FUN_2465_000c` (overlapping instructions and unrecovered control flow), and `entry` is only a loader/overlay stub, so semantic names below are deliberately conservative.

## Game/application routines

| Address | Ghidra name | Proposed semantic name | Callers | Important callees | Evidence | Confidence |
|---|---|---|---|---|---|---|
| `1000:0000` | `caseD_1` | `cycle_palette_entries_by_three` | direct xrefs shown at `1000:061e`, `1a94:0621` | `FUN_1a94_26b3` | Rotates 45 bytes in groups of three and writes 16 DAC entries starting at index 0. | probable |
| `1000:007a` | `FUN_1000_007a` | `update_status_display` | UNKNOWN | `FUN_1a94_258e`, `FUN_18d0_03a6` | Compares cached/current values at `9bb4/9b32`, `9bb8/76b4`, `8442/8414`, selects digit objects from a four-byte table, and draws them at fixed coordinates. | probable |
| `1000:01b8` | `FUN_1000_01b8` | `show_score_summary` | UNKNOWN | graphics/text routines | Formats and draws the values mirrored by the status-display globals. Exact screen identity is UNKNOWN. | probable |
| `1000:0466` | `FUN_1000_0466` | `reset_round_state` | UNKNOWN | several `1000:*` helpers | Writes initial values to the same score/lives/round globals used above. | probable |
| `1000:0718` | `FUN_1000_0718` | `rect_effect_variant_1` | UNKNOWN | raster primitives in `1a94` | Five parameters include a rectangle and byte mode; performs clipped raster work. Exact visual effect is UNKNOWN. | unknown |
| `1000:0828` | `FUN_1000_0828` | `rect_effect_variant_2` | UNKNOWN | raster primitives in `1a94` | Same signature and closely parallel control flow as `1000:0718`. | unknown |
| `1000:0940` | `FUN_1000_0940` | `rect_effect_variant_3` | UNKNOWN | raster primitives in `1a94` | Same rectangle/mode signature. | unknown |
| `1000:09ca` | `FUN_1000_09ca` | `rect_effect_variant_4` | UNKNOWN | raster primitives in `1a94` | Same rectangle/mode signature. | unknown |
| `13c9:000a` | `FUN_13c9_000a` | `lookup_special_room_link` | `FUN_13c9_284a` | none | Scans pairs at DS:`1e40..1e9c`, returning the second word when the first equals the requested room id. | probable |
| `13c9:0034` | `FUN_13c9_0034` | `update_room_marker_palette` | `FUN_13c9_2812` (through `03b8`) and UNKNOWN | `FUN_1a94_26dd` | Chooses RGB triplets and writes individual VGA DAC entries based on records indexed by mode (`9b70`) and room. | probable |
| `13c9:03b8` | `FUN_13c9_03b8` | `enter_or_redraw_room` | `FUN_13c9_2812`, `FUN_13c9_284a` | `FUN_13c9_0034`, graphics/resource helpers | Central routine repeatedly invoked whenever the current 16-byte room record changes. | probable |
| `13c9:076e` | `FUN_13c9_076e` | `show_message_or_sequence` | game routines including `FUN_13c9_284a` | resource/render/audio helpers | Called with executable string offsets by navigation events; event text pointers and exact messages are catalogued in `navigation-progression-timing.md`. | unknown |
| `13c9:11ec` | `FUN_13c9_11ec` | `run_room_event` | `FUN_13c9_284a` | text/resource and animation helpers | Exact branches 2,3,4,5,6,7,8,10, their CEP resources, timing, random overlays, and messages are catalogued in `navigation-presentations.md`; most restore the synchronized room, while event 7 uses the redraw/stay flag | confirmed |
| `13c9:0aac` | `FUN_13c9_0aac` | run isolated room-49 WIN/BALL ending | `FUN_13c9_1880` | WIN/BALL resource loaders and blitters, Microsoft RNG, `FINISH.XMI`, save writers | Rebuilds a clipped 220x200 surface every wait-10 iteration, continuously cycles WIN entries, and repeatedly recycles eight simultaneous BALL records until accepted input. | confirmed |
| `13c9:1880` | `FUN_13c9_1880` | process outer-entry story room and unlock target gate | `FUN_13c9_284a` | story presentation/resource helpers | Called once per outer `284a` invocation, after `2812` restores/draws the synchronized room and before the chooser/inner loop. Eight source branches present a story scene and unconditionally write `1` to a target record's `+0e`; room 49 presents its own scene without a target write. | confirmed |
| `13c9:1fda` | `FUN_13c9_1fda` | `run_puzzle_for_room` | `FUN_13c9_284a` | puzzle/render/input helpers | Called only when room type is `1` or `0x42`; return values `0`, `-99`, and positive values receive distinct control-flow treatment. Meaning of each value is UNKNOWN. | probable |
| `13c9:2812` | `FUN_13c9_2812` | `restore_current_room` | `FUN_13c9_284a` | `FUN_13c9_03b8` | Copies saved room id from `76cc[mode]` into current room id and redraws it. Its declared arguments are a decompiler artefact. | confirmed |
| `13c9:284a` | `FUN_13c9_284a` | `room_navigation_game_loop` | `FUN_1723_1214` | `FUN_191d_000e`, `FUN_1a94_2501`, `FUN_13c9_00f8`, `FUN_13c9_03b8`, `FUN_13c9_11ec`, `FUN_13c9_1fda` | Polls input and traverses records. Return 0 launches a selected puzzle, 99 retries navigation, and 1 (including confirmed Escape) returns to the parent menu coordinator. | confirmed |

## Input, video, timing, memory, and resource support

| Address | Ghidra name | Proposed semantic name | Callers | Important callees | Evidence | Confidence |
|---|---|---|---|---|---|---|
| `16cc:000c` | `FUN_16cc_000c` | `set_or_restore_display_page` | `FUN_13c9_284a`, others | graphics helpers | Used around fade/setup and teardown; precise direction of parameter `0` is UNKNOWN. | unknown |
| `16cc:0078` | `FUN_16cc_0078` | `get_display_state` | `FUN_13c9_284a` | none | Return value is passed as high-byte state to a fade routine. | unknown |
| `16cc:009c` | `FUN_16cc_009c` | `allocate_or_capture_surface` | `FUN_13c9_284a` | memory/graphics helpers | Returns a far pointer stored at `9b26:9b28`, later freed by `16cc:00ae`. | probable |
| `16cc:00ae` | `FUN_16cc_00ae` | `free_surface` | `FUN_13c9_284a`, other screens | memory helper | Consumes the far pointer returned by `16cc:009c`. | probable |
| `191d:000e` | `FUN_191d_000e` | `service_audio_or_frame` | tight loops including `FUN_13c9_284a` | UNKNOWN | Called repeatedly before/after input polling rather than only on state transitions. Exact responsibility is UNKNOWN. | unknown |
| `1a94:2284` | `FUN_1a94_2284` | `program_pit_fast` | UNKNOWN | port I/O | Saves INT 8 vector and programs PIT channel 0 (`43h <- 36h`, two zero bytes to port `40h`). | confirmed |
| `1a94:22aa` | `FUN_1a94_22aa` | `install_timer_interrupt` | UNKNOWN | none | Saves interrupt-vector words at `0000:0020/22` and installs `1a94:219c`. | confirmed |
| `1a94:2451` | `FUN_1a94_2451` | `mouse_button_state` | `FUN_13c9_284a`, other UI loops | mouse/driver state | Return is masked to one byte and combined with mouse coordinate globals and click-edge flags. | probable |
| `1a94:2501` | `FUN_1a94_2501` | `poll_keyboard_code` | `FUN_13c9_284a`, other loops | DOS/BIOS input | Returned values are compared with `0x1b` (escape) and `0x10` in the room loop. | probable |
| `1a94:258e` | `FUN_1a94_258e` | `select_bitmap_surface` | many render routines | none | Copies dimensions, row table, pixel base, and clipping bounds from a far object into global raster state `58e0..58f0`. | confirmed |
| `1a94:261a` | `FUN_1a94_261a` | `blit_rect_to_surface` | render routines | memory copy | Computes destination as `y*320+x`, uses source dimensions/row addressing, and copies rows. | probable |
| `1a94:2683` | `FUN_1a94_2683` | `read_vga_palette` | UNKNOWN | VGA ports | Selects DAC read index on `3c7h`, waits on `3dah`, reads `count*3` bytes. | confirmed |
| `1a94:26b3` | `FUN_1a94_26b3` | `write_vga_palette` | `caseD_1`, others | VGA ports | Selects DAC write index on `3c8h` and writes `count*3` bytes. | confirmed |
| `1a94:26dd` | `FUN_1a94_26dd` | `write_vga_palette_vsync` | `FUN_13c9_0034`, others | VGA ports | Same DAC write operation with status waits on `3dah`. | confirmed |
| `1a94:2714` | `FUN_1a94_2714` | `get_pixel` | raster callers | none | Returns byte at selected surface row plus x. | confirmed |
| `1a94:2740` | `FUN_1a94_2740` | `put_pixel_clipped` | raster callers | none | Tests all four clip bounds then stores one pixel. | confirmed |
| `1a94:2768` | `FUN_1a94_2768` | `put_pixel_unclipped` | raster callers | none | Stores one byte without clipping. | confirmed |
| `1a94:2795` | `FUN_1a94_2795` | `xor_pixel_clipped` | raster callers | none | Clip-tests then XORs destination byte. | confirmed |
| `1a94:2802` | `FUN_1a94_2802` | `set_clip_rectangle` | graphics callers | none | Directly assigns four clipping globals. | confirmed |
| `1a94:2bb4` | `FUN_1a94_2bb4` | `bios_set_video_mode` | initialization/shutdown, exact callers UNKNOWN | INT `10h` | Calls BIOS video service and contains special handling for mode `13h`. | confirmed |
| `2045:0172` | `FUN_2045_0172` | `allocate_far_block` | `FUN_13c9_00f8`, many | allocator internals | Called with byte/word sizes and returns a far pointer subsequently treated as an image object. | probable |
| `2420:0002` | `FUN_2420_0002` | `dispatch_video_adapter_operation` | UNKNOWN | table indirect call, `FUN_25c4_0003` | Bounds mode index below `0x1e`, detects it for negative input, then dispatches through a table. | probable |
| `25c4:0003` | `FUN_25c4_0003` | `detect_video_mode_or_adapter` | `FUN_2420_0002` | BIOS INT `10h`, VGA ports | Queries BIOS, distinguishes mode `13h`, reads sequencer/CRTC registers, and maps modes through a six-byte table. | confirmed |
| `2465:000c` | `FUN_2465_000c` | **UNKNOWN (compiler/runtime body)** | UNKNOWN | many DOS interrupts | Ghidra merged a very large region and explicitly reports overlapping instructions and bad control flow; no safe semantic decomposition is possible from this export. | unknown |
| `2c5f:0003` | `entry` | `overlay_or_runtime_entry_stub` | DOS loader | none visible | MZ header gives entry `CS:IP=1c5f:0003`; Ghidra rebases it to `2c5f:0003`. Stub sets words at `005c`, `3000:29ec`, and `3000:29ee`, then returns. A direct call from this stub to a C `main` is not recovered. | confirmed |

## Explicitly unresolved

* The true C-level `main` and its callers/callees are **UNKNOWN**. The supplied decompilation does not recover a conventional CRT-to-main call.
* Glue/archive functions cannot be assigned safe individual names: their diagnostics exist in the executable, but the corresponding code is inside the badly recovered runtime region. Archive layout can nonetheless be established directly from every archive; see `files.md`.
* Direct callers for many far functions are incomplete because Ghidra lists indirect calls and overlay jumps without targets.

## Task 2: resource-pipeline functions

| Address | Ghidra name | Proposed semantic name | Callers | Important callees | Evidence | Confidence |
|---|---|---|---|---|---|---|
| `16cc:0100` | `FUN_16cc_0100` | `load_cep_bundle` | many UI/resource routines | `FUN_1d53_02d0` | Copies requested name to an 80-byte local buffer and returns the generic decompressed resource unchanged; paired with `16cc:013c`. | probable |
| `16cc:013c` | `FUN_16cc_013c` | `free_cep_bundle` | CEP-owning subsystems | `FUN_1df2_0794` | Frees the far allocation returned through `16cc:0100`. | confirmed |
| `1d53:02d0` | `FUN_1d53_02d0` | `load_and_expand_resource` | `16cc:0100`, `127b:*`, `1723:*`, `188f:035f`, `1fde:*` | `FUN_1ed7_054a`, `FUN_1ed7_077c`, `FUN_2306_0d05` | Reads four-byte expanded size, allocates output plus `311eh` work buffer, invokes PKWARE expansion, checks nonzero result, closes source, returns output. | confirmed |
| `1dac:0092` | `FUN_1dac_0092` | `enumerate_matching_files` | `FUN_1ed7_00c6` | `FUN_210a_0985`, `FUN_210a_097a` | Uses find-first/find-next-like calls and returns a NUL-separated allocated filename list plus count. | probable |
| `1ed7:0060` | `FUN_1ed7_0060` | `normalize_glue_member_name` | glue accessors | none | Uppercases ASCII `a..z` and NUL-pads to 12 bytes. | confirmed |
| `1ed7:00c6` | `FUN_1ed7_00c6` | `initialize_glue_index` | `1723:1013` | `FUN_1dac_0092`, `FUN_207c_0008`, `FUN_210a_1e54`, `FUN_207c_0060` | Allocates 22 bytes/member, enumerates archives, reads count plus every 20-byte directory record, and prefixes each memory record with archive index. | confirmed |
| `1ed7:0342` | `FUN_1ed7_0342` | `find_glue_member` | `1ed7:03c6/054a/0684/06e2` | `FUN_1ed7_0002` | Linear scan over DS:`768a` records, exact 12-byte comparison at record `+2`. | confirmed |
| `1ed7:03c6` | `FUN_1ed7_03c6` | `load_raw_glue_member` | `FUN_1dac_027a` in glue mode | lookup/open/seek/read/allocate wrappers | Allocates record stored extent and reads it without PKWARE expansion. | confirmed |
| `1ed7:054a` | `FUN_1ed7_054a` | `open_glue_member_stream` | `FUN_1d53_02d0` | normalize, lookup, DOS open/seek | Opens archive selected by record byte 0, seeks to record `+18`, installs remaining stored extent. | confirmed |
| `1ed7:077c` | `FUN_1ed7_077c` | `read_glue_member_stream` | `FUN_1d53_02d0`, PKWARE callback path | `FUN_207c_0060` | Bounds reads to remaining DS:`74de:74e0` and decrements it. | confirmed |
| `1ed7:0822` | `FUN_1ed7_0822` | `shutdown_glue_index` | `1723:10ce` | `FUN_1df2_0794` | Clears glue mode and frees DS:`7686:7688` member table. | confirmed |
| `1f9b:0162` | `FUN_1f9b_0162` | `resolve_cep_image_list` | resource setup routines | name parser/comparator | Resolves pipe-separated names against 8-byte bundle keys and outputs embedded-image far pointers. | confirmed |
| `1f9b:02ea` | `FUN_1f9b_02ea` | `resolve_cep_image` | many UI routines | name parser/comparator | Resolves one 8-byte key and returns bundle-base + `6 + count*12 + relative_offset`. | confirmed |
| `2045:0172` | `FUN_2045_0172` | `allocate_surface` | many graphics routines | allocator | Creates 20-byte descriptor, row-offset table, and backing pixels with image-compatible 18-byte header. | confirmed |
| `2045:009e` | `FUN_2045_009e` | `free_surface` | graphics routines | `FUN_1df2_0794` | Frees backing allocation, row table, then descriptor. | confirmed |
| `2306:0cac` | `FUN_2306_0cac` | `pkware_expand` | wrapper `FUN_2306_0d05` | `2306:0dff/0eca/1008/1070` | Validates DCL header, builds tables, expands literals/back-references, and returns `0..4`. | confirmed |
| `2306:0dff` | `FUN_2306_0dff` | `pkware_expand_stream` | `FUN_2306_0cac` | input/bit helpers, output callback | Emits literals/back-references and flushes 4 KiB output blocks. | confirmed |

## Task 3: renderer refinement

| Address | Ghidra name | Proposed semantic name | Callers | Important callees | Evidence | Confidence |
|---|---|---|---|---|---|---|
| `1a94:070a` | `FUN_1a94_070a` | `draw_raw_transparent_to_vga` | `1000:044a`, `18d0:*`, `19b8:*` | `FUN_13c9_2056` bank helper | Copies two raw source bytes at a time, comparing each with DS:`10162`; equal bytes suppress writes. | confirmed for even widths |
| `1a94:0a0f` | `FUN_1a94_0a0f` | `draw_raw_opaque_offset` | UNKNOWN | tail-jump `FUN_1a94_0a5e` | Adds image `+8/+10` to x/y. | confirmed |
| `1a94:0a2f` | `FUN_1a94_0a2f` | `draw_raw_opaque_at` | 21 assembly xrefs | tail-jump `FUN_1a94_0a5e` | Passes explicit x/y unchanged. | confirmed |
| `1a94:0a5e` | `FUN_1a94_0a5e` | `draw_raw_opaque_to_vga` | `0a0f`, `0a2f` | bank helper | Copies `width/2` words per row unconditionally. | confirmed for even widths |
| `1a94:0bee` | `FUN_1a94_0bee` | `draw_rle_opaque_offset` | eight `13c9:*` xrefs | tail-jump `FUN_1a94_0c3d` | Adds image `+8/+10` to x/y. | confirmed |
| `1a94:0c0e` | `FUN_1a94_0c0e` | `draw_rle_opaque_at` | eight `13c9/16e5:*` xrefs | tail-jump `FUN_1a94_0c3d` | Passes explicit x/y unchanged. | confirmed |
| `1a94:0c3d` | `FUN_1a94_0c3d` | `draw_packet_rle_opaque_to_vga` | `0bee`, `0c0e` | bank helper | Assembly `0d15..0e15` proves literal/repeat packets and `7e` row / `7e7f` final markers; twelve real images validate exactly. | confirmed |

## Task 4 additions: complete title composition

| Address | Ghidra name | Proposed semantic name | Callers | Callees | Evidence | Confidence |
|---|---|---|---|---|---|---|
| `16e5:0000` | `FUN_16e5_0000` | four-band full-screen composer | `FUN_16e5_03b6` and direct callers | `FUN_16cc_0100`, `FUN_1f9b_02ea`, `FUN_1a94_0a2f` or `FUN_1a94_0c0e`, `FUN_16cc_013c` | constructs four numbered CEP names and draws at `(0,0/100/200/300)`; `param_2=1` selects the packet renderer used by the title | confirmed |
| `16e5:03b6` | `FUN_16e5_03b6` | conditionally invoke four-band composer | multiple front-end callers | `FUN_16e5_0000` | calls only when global DS:`7714` is zero | confirmed behavior; global meaning unknown |
| `18d0:00d4` | `FUN_18d0_00d4` | capture four screen bands | **UNKNOWN** | surface allocation/capture routines | allocates four 640x100 objects and addresses y=0,100,200,300, independently confirming 640x400 layout | confirmed |

## Task 5 additions: play-mode menu

| Address | Ghidra name | Proposed semantic name | Callers | Callees | Evidence | Confidence |
|---|---|---|---|---|---|---|
| `10af:1446` | `FUN_10af_1446` | interactive front-end/play-mode menu | `FUN_1723_1214` | `FUN_10af_0440`, `FUN_16e5_0000`, input/render/fade/cleanup family | loads `seln` + `selscrn.pal`, indexes `basic/master/adventur/random` images by `9b70`, and returns 0/1/99 | confirmed |
| `10af:0440` | `FUN_10af_0440` | button-bundle loader/draw-record initializer | `FUN_10af_1446` | loader, resolver, dirty-rect draw | loads `buttons.cep`, resolves ordered keys, places mode/play/new/quit records | confirmed |
| `10af:041a` | `FUN_10af_041a` | front-menu button cleanup | `FUN_10af_1446` | `FUN_1df2_0794` | clears six draw image pointers and frees bundle | confirmed |
| `1723:1214` | `FUN_1723_1214` | front-end coordinator | higher startup flow | `FUN_10af_1446` and subsequent state functions | retries return 99 and selects state pointer from confirmed mode value | probable role, confirmed control flow |

## Task 5.1 front-end refinements

| Address | Ghidra name | Proposed semantic role | Evidence | Confidence |
|---|---|---|---|---|
| `1723:0ebe` | `FUN_1723_0ebe` | Origamo title presentation/wait | resolves ETITLE/title, four-band draw, fade, key/mouse/counter wait | confirmed |
| `1979:00ae` | `FUN_1979_00ae` | QQP presentation | first presentation call; QQP resource/palette pointer correlation; runtime order | confirmed role; pointer recovery probable |
| `1937:000e` | `FUN_1937_000e` | GAME DESIGNED BY presentation | third presentation call, elaborate CEP animation, runtime order; DEST4 correlation | confirmed role; resource association probable |
| `191d:000e` | `FUN_191d_000e` | update pointer coordinates and button state | mouse-present branch stores INT 33h BX at `ada6`; fallback maps controller bits | confirmed |
| `1a94:00c6` | `FUN_1a94_00c6` | query DOS mouse button/status BX | invokes INT 33h and returns BX | confirmed |
| `10af:0e7c` | `FUN_10af_0e7c` | player name entry/lookup/create flow | prompt, 17-character editor, 19-byte comparisons/copy, selected-player update | confirmed |
| `19b8:000c` | `FUN_19b8_000c` | HISCORE scoreboard presentation | HI.PAL/HISCORE correlation, formatted stored rows, direct PLAY call, runtime screen | confirmed |
| `1723:06cc` | `FUN_1723_06cc` | load SAVE.DAT front-end state | reads player count/names/global block/per-mode entries | confirmed |
| `1723:0874` | `FUN_1723_0874` | write SAVE.DAT front-end state | serializes matching structures through `FUN_1d53_018a` | confirmed |
| `13c9:284a` | `FUN_13c9_284a` | mode-specific stored-location/state selector | indexes mode state by `9ade+2*mode`, can assign `75a`, returns 0/1/99 | confirmed behavior; UI role probable |

## Task 6 gameplay/navigation corrections

| Address | Ghidra name | Proposed semantic role | Evidence | Confidence |
|---|---|---|---|---|
| `13c9:1fda` | `FUN_13c9_1fda` | neighboring ordinal/level selector, **not puzzle dispatcher** | reads record `+0a`, formats previous/current/next choices, returns selected offset ordinal; no indirect dispatch | confirmed |
| `13c9:284a` | `FUN_13c9_284a` | persistent record-graph navigation and modal-action loop | indexes 16-byte record, follows four link fields, branches on `+0e`, writes current index/`75a` | confirmed |
| `13c9:11ec` | `FUN_13c9_11ec` | record action/event comparison dispatcher | direct branches for values 2,3,4,5,6,7,8,10 | confirmed routing and restored presentations; see `navigation-presentations.md` |
| `1723:0c82` | `FUN_1723_0c82` | load player-specific gameplay state | constructs filename, reads current indices and mode data | confirmed |
| `1723:0a3a` | `FUN_1723_0a3a` | write player-specific gameplay state | serializes matching state to constructed filename | confirmed |

## Task 7 ITM/gameplay additions

| address | Ghidra name | proposed semantic name | callers | callees | evidence | confidence |
|---|---|---|---|---|---|---|
| `188f:0350` | `FUN_188f_0350` | expand ITM records into runtime objects | `FUN_1723_1214` at `1723:1445` | `FUN_1d53_02d0`, `FUN_1df2_0794` | Listing `188f:0358-0412`: count word, `0x0c` source stride, `0x1e` destination stride, shifts source `+04/+06`, copies six words to `DS:85e6`, frees source. | confirmed |
| `1000:0466` | `FUN_1000_0466` | resolve ITM runtime images and draw records | `FUN_1723_1214` at `1723:14de` | `FUN_18d0_03a6`, `FUN_12dc_08ae` | Listing `1000:0473-04df`: skips `+0a==-1`, indexes `DS:7ad4` by `(+02*5 + +00)`, stores far image pointer, applies image-origin offsets. | confirmed |
| `12dc:0002` | `FUN_12dc_0002` | search nearby active ITM runtime record | `FUN_12dc_01c4` | none identified | Iterates `DS:85e6` with 30-byte stride, tests `+0a`, absolute x/y difference `<16`, and category fields. | confirmed |
| `12dc:01c4` | `FUN_12dc_01c4` | common table-driven record action | `FUN_12dc_09d4` | `FUN_12dc_0002`, render/sound helpers | Queries up to four 32-pixel-separated positions, mutates record `+08`, and can set `DS:84b0=1`. | probable |
| `12dc:09d4` | `FUN_12dc_09d4` | common level interaction loop | `FUN_1723_1214` | input, update, action, rendering and completion helpers | Polls input and mouse bits until `DS:84b0!=0`; the `==1` path performs per-level accounting and completion presentation. | confirmed |

## Static-table recovery additions

| address | Ghidra name | proposed semantic name | evidence | confidence |
|---|---|---|---|---|
| `1723:0366` | `FUN_1723_0366` | initialize mode-owned navigation records | Copies `0x320` bytes from `DS:1aa8` in 16-byte records to the Basic/Master/Adventure far tables. | confirmed |
| `16e5:0238` | `FUN_16e5_0238` | load three numbered CEP bundles for a setup basename | Copies basename, appends `0` and `.cep`, then replaces the digit for subsequent loads; resource calls populate image data. | confirmed operation |
| `16e5:03d0` | `FUN_16e5_03d0` | guarded level-graphics setup wrapper | Calls `FUN_16e5_0238` only when `DS:7714==0`. | confirmed |

## Task 9 Shoe runtime additions

| address | proposed role | confirmed evidence |
|---|---|---|
| `12dc:05f0` | hit-test active 40-byte moving objects | image width/height bounds; action-code half test; 40-byte stride |
| `12dc:0730` | belt boundary/failure precheck | scans active objects at y=344 and compares x against 640 |
| `12dc:077c` | advance one moving object | subtracts `DS:9b6c` from x when collision tests allow; retires/fails at boundaries |
| `12dc:0860` | allocate/reuse moving-object slot | reuses lifecycle-zero slots, otherwise grows `DS:84d4`, errors beyond 49 |
| `12dc:08ae` | create initial belt objects | creates caller count at x=`14+70*i`, y=344, type `random(7)`, inner 0 |
| `12dc:0918` | update and timed spawn | updates active objects, decrements `DS:964e`, spawns at x=650/y=344 |
| `1f96:0008` | seed RNG from VGA retrace sampling | counts port `0x3da` bit-3 states and calls `FUN_210a_0908` |
| `210a:091a` | advance 32-bit LCG | multiplier `0x343fd`, increment `0x269ec3`, returns high word masked `0x7fff` |

## Task 23 mode functions

| function | refined role | confidence |
|---|---|---|
| `FUN_10af_0d06` | three-position Random starting-level numeric editor | confirmed |
| `FUN_127b_039a/0438` | select TUNE.DAT WINA/WINB success text | confirmed |
| `FUN_127b_04d6/0574` | select TUNE.DAT LOSEA/LOSEB failure text | confirmed |
| `FUN_1f96_0042` | advance original LCG and return value modulo argument | confirmed |
| `FUN_1723_0366(0)` | reset Adventure block and Adventure table only | confirmed |
| `FUN_12dc_09d4` | common accounting plus Master/Adventure/Random outcome branches | confirmed |
