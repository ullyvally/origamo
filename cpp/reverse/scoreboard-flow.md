# Scoreboard transition

`FUN_19b8_000c` (`19b8:000c`) is the scoreboard/presentation invoked from the
PLAY cleanup path when the selected mode is not Random. This identification is
supported by all of:

* `2d60 + 046f = DS:31cf`, literal `hi.pal`;
* `2d67 + 046f = DS:31d6`, base `hiscore`;
* `HISCORE0.CEP`..`HISCORE3.CEP` exist in `GL00_CEP.007`;
* the function draws multiple formatted rows from stored player/score arrays;
* runtime observes a scoreboard immediately after left-click PLAY.

The function composes the four-band HISCORE background, uses `HI.PAL`, creates a
220x25 text surface, formats stored names/scores into rows, fades in, waits for
keyboard/mouse/timer input, fades out, and frees its resources. Exact score
formulae are outside Task 5.1 and remain unexamined.

`FUN_10af_1446` calls this function during its return-1 cleanup only when
DS:`9b70 != 3`; consequently Random mode does **not** use this scoreboard path.
For Basic/Master/Adventure, the scoreboard is always called on this recovered
PLAY acceptance path before `FUN_1723_1214` processes the returned mode.

The next relevant function for ordinary modes is `FUN_13c9_284a`, reached from
`FUN_1723_1214`; it consults the selected mode's stored current location/state.
How the scoreboard wait is dismissed is broad (keyboard, mouse, or counter),
but exact accepted key names and time units are **UNKNOWN**.

## Task 22 layout recovery and native F2 use

A fresh C/assembly extraction of `FUN_19b8_000c` confirms that the presentation
loads `DIAMON12.FNT`, `HI.PAL`, and the `hiscore` four-band base. The four
`HISCORE0.CEP` through `HISCORE3.CEP` images are 640x100 bands and are composed
at y=0, 100, 200, and 300. The routine creates a 220x25 row surface and draws
20 entries in two columns: entries 0..9 at x=70 and entries 10..19 at x=370;
both columns start at y=158 and advance by 24 pixels. A name begins at row x=0
and its decimal score is placed at row x=160. Row colors select palette index
31 or 32 from a stored flag; the mode heading is centered at y=95 using the
mode string table and heading color 180. The original path excludes Random.

The native Task 22 F2 page deliberately adapts this recovered presentation:
it uses the same bands, palette, font, 20-row/two-column coordinates, but ranks
SAVE.DAT players by the selected/current mode's decoded signed score. Stable
sorting retains directory order for ties and the active player's in-memory
score replaces its disk value. Native F2 also permits the decoded Random score;
that is an extension, because the DOS coordinator skipped this screen for
Random. Global F2 invocation is not original behavior.
