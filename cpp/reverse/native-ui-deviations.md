# Intentional native UI deviations

This file documents native-port product choices. They are **not claims about
the DOS presentation**.

## Task 22 menu score and explicit HISCORE presentation

The Task 20 continuous lower-third ticker (including its scaled font and
40-pixel/second animation) was rejected and has been removed. ModeSelect keeps
a compact current-player/current-mode score label in the original bitmap font
and red palette index 31. For readability, the native label now has a solid
SELSCRN.PAL index-8 yellow background (RGB 252,252,0), placed at y=85 so the
original F1 icon at (468,22) remains unobstructed.

Global F2 is an intentional native command. It pauses the current front end,
navigation event, or puzzle object and displays a full-screen page made from
the original `HI.PAL`, `HISCORE0..3.CEP`, and `DIAMON12.FNT` presentation
resources. Escape or F2 resumes the same object; F1 and F2 modals never stack.
The DOS screen was coordinator-driven and excluded Random, whereas native F2
uses the current mode (Basic fallback before selection), permits the decoded
Random score, stable-sorts SAVE.DAT players descending, and overrides the
active player's entry with current memory/live puzzle score. It is never shown
automatically before PLAY.

The falling leaves and their `d1`..`d6` water splash are original visuals,
recovered from `GL00_CEP.008` member `LEAVES.CEP` and the
`FUN_10af_06d4`/`FUN_10af_0550` family. The native host restores those sprites,
13-record limit, spawn/motion and landing ranges, repeated-frame timing, and
palette-255 keyed drawing. `menu_leaves_enable` (default true) and `menu_leaves_speed`
(default 5, clamped 1..10, multiplier speed/5) are native configuration controls,
not original DOS controls. Both are persisted in `setting.ini`; leaves update
only on ModeSelect and freeze beneath either global modal. Disabling leaves
also suppresses splashes; the native speed multiplier applies to both phases.

## Task 20 name editor

The native editor accepts letters with typed case preserved, digits, and
spaces while retaining the original 17-character limit and 19-byte directory
record. `WM_CHAR` supplies printable text; Enter, Backspace, and Escape remain
explicit controls. Escape returns to PlayerSelect when opened there (including
an empty directory) and to the same selected player's ModeSelect when opened
with NEW. These are intentional usability improvements, not recovered DOS
input rules.

## Task 21 global audio settings

### Original visual evidence

DOS ModeSelect record `849e` draws `GL00_CEP.001:BUTTONS.CEP`, initial key `a`,
at `(468,22)`. The image is 64x54 with origin `(0,0)`; activation states are
keys `b` and `c`. The native menu restores the exact key-`a` asset and uses the
same palette-index-255 keyed blit convention as the other native BUTTONS
overlays, plus the original inclusive `x=472..528, y=22..74` hit rectangle. Because this occupies
the former custom score-label area, that native label moves down to y=85; the
original icon position is unchanged.

### Intentional native behavior

The restored icon and global F1 key open a custom Settings overlay. This modal
overlay is not DOS behavior. It snapshots the existing indexed framebuffer and
palette, owns all input while open, and causes the host loop to skip front-end,
navigation, event-animation, puzzle, and elapsed-time updates. Escape or F1
cancels the complete draft; ACCEPT atomically adopts all four fields, applies
them to a live `WindowsAudio`, safely writes `setting.ini`, and resumes the same
underlying object.

`setting.ini` defaults are music enabled/9 and sound enabled/9. Known keys are
`music_enable`, `music_volume`, `sound_enable`, `sound_volume`,
`menu_leaves_enable`, and `menu_leaves_speed`; malformed
known fields retain their current/default value, audio volumes clamp to 1..9, leaf
speed clamps to 1..10, and unrecognized/comment/blank lines survive rewriting. The file is loaded as
soon as the data root is known. `--no-music` and `--no-sound` subsequently
force-disable their channel for that process only and are never written back.

Both native gain curves are linear amplitude `volume / 9`. Music scales the
generated signed-16 PCM buffers with an atomic volume before waveOut submission.
SFX precompute nine private WAV variants by scaling unsigned-8 PCM around 128;
no system mixer setting is changed. Disabling music stops its stream and
re-enabling starts the current track; disabling sound stops current PlaySound
output and suppresses later effects.

## Task 25 full settings screen and F2 affordance

Task 25 replaces the temporary frozen-frame F1 panel with a native full-screen
640x400 indexed presentation. Its grayscale field is generated
programmatically while using `HI.PAL` as the color reference; the bitmap font,
pixel switches, nine-stop (internally 1..9) sliders, and beveled ACCEPT control
are all native UI and are not claimed as DOS screens or controls. Volume
numerals are intentionally absent. Escape/F1 still cancels the complete draft,
while ACCEPT applies and persists it atomically.

ModeSelect retains the original F1 bitmap and adds a programmatically drawn
64x54 silver/beveled F2 trophy at `(536,22)`. The trophy and its small F2 marker
are native; clicking its exact bounds requests the same global HISCORE modal as
the keyboard F2 path. The dynamic player/score strip is centered beneath the
combined `(468,22)` F1 and `(536,22)` F2 group.

Task 25 introduced `screen_scale` as a native persisted selection and, at that
time, deliberately deferred output scaling. Task 27 supersedes that temporary
1/2-only presentation as documented below.

## Task 26 F2 style correction

F2 remains a native extension and continues to draw its trophy and small `F2`
marker programmatically. Its frame now derives its visual language from the
actual `BUTTONS.CEP:a` F1 pixels under `SELSCRN.PAL`: palette index 176 is the
white top/left highlight, 239 is black for the bottom/right edge and trophy,
187..203 are the original grayscale ramp, and 152 is the original red marker
color. No new bitmap or original-resource modification was introduced. Only
this native icon's styling is derived from F1; the DOS game did not provide a
F2 HISCORE trophy control.

## Native presentation scaling

`screen_scale` is an implemented native presentation feature. Normal scales are
x1, x2, x3, x4, and x5. Task 35 adds the special exact rational scale x1.5
(`3/2`) only as a fallback when x2 does not fit but x1.5 does. Its client is
exactly 960x600. The indexed framebuffer, palette conversion buffer, and OpenGL texture all
remain exactly 640x400; only the physical non-resizable Win32 client and OpenGL
viewport change. Both texture filters remain `GL_NEAREST`, so x1.5 intentionally
has uneven one/two-pixel source-pixel widths rather than smoothing. There is no
CPU-expanded framebuffer or change to any original coordinate.

The process establishes DPI awareness before monitor queries and window
creation. At startup the host obtains the default primary monitor's
`MONITORINFO::rcWork`, runs the existing non-resizable window style through
`AdjustWindowRectEx` for each candidate. If x2 fits, the host offers the fitting
integer sequence x1..xN and omits x1.5. If x2 fails, x1.5 is offered only when
its adjusted outer window fits; otherwise only x1 is offered. x1 is mandatory
and x5 is the absolute product cap. `setting.ini` keeps integer IDs 1..5 and
uses the backward-compatible ID 15 for x1.5. A saved valid scale is restored exactly when available;
an unavailable saved scale falls to x1 (never the largest fitting value) and
that correction is atomically persisted.

F1 builds and centers its x1..xN button geometry from the session capability;
the same geometry performs hit testing. ACCEPT resizes and recenters the same
window without reconstructing the front end, navigation, Random prompt, puzzle,
or audio objects. Physical mouse coordinates are bounds-checked against the
scaled client once and converted centrally using exact rational integer math
(`physical * denominator / numerator`) before any original 640x400 UI/game
input handler receives them. Diagnostic screenshots remain the original
640x400 framebuffer.

## Task 28 native settings and F2 polish

The Settings screen remains intentional native UI. It now owns a dedicated
programmatic indexed palette: indices 0..223 form a dense light-to-dark gray
ramp, while reserved entries provide black, bevel grays, red/orange, and yellow
accents. Rows select that ramp directly instead of nearest-mapping through
sparse `HI.PAL`. All labels form one left-aligned column; switches, sliders,
and the generated x1..xN group share one control center. The same generated
scale-option geometry drives rendering and hit testing.

The F2 trophy remains a native extension. A subsequent pixel inspection of
`BUTTONS.CEP:a` corrected Task 28's mistaken assumption that all 64 canvas
columns were visible: the original F1 has non-transparent bounds `(0,0)`
through `(55,53)`, followed by eight transparent columns. F2 keeps its nominal
64x54 logical/click slot but programmatically paints the same 56x54 visible
extent, top/left highlight, silver interior, and bottom/right dark edge. Its
smaller trophy is centered in that visible frame, and its compact pixel F2
marker uses the original marker's relative lower-right placement and
SELSCRN.PAL indices 176/152 rather than the bitmap font. The score strip is
centered under the visible pair. This style relationship does not make F2 an
original DOS control.

## Native conveyor pickup disambiguation

The original DOS first-match moving-object hit test has a reproducible overlap
bug: an earlier coarse-hit belt record can be picked even when the pointer is
visibly on a later piece through a transparent part of the earlier sprite. The
native `PuzzleGame` corrects only this mouse-pick ambiguity. It first computes
the unchanged DOS candidate; when that candidate's actual rendered CEP pixel is
opaque it remains selected. Only when that pixel is transparent may a later
DOS-valid main-belt candidate with an opaque pixel at the same pointer position
win. If no such candidate exists, the DOS result is retained.

This does not alter conveyor collision/blocking, movement, placement rules,
action-table semantics, pool ordering, or `ShoeGame` as the hardcoded reference.
It is an intentional native usability fix for a confirmed original-game bug.
