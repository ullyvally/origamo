# Native developer console

**NATIVE FEATURE — not original DOS behavior.**

F12 opens the developer console only from the real `ModeSelect` main menu.
F12 and Escape close it. While open it captures keyboard and mouse input, so
F1/F2 and ordinary menu controls cannot act. The console is an indexed-framebuffer
overlay at `(48,30)`, exactly `544x340` logical pixels, and uses `NTOPAZ11.FNP`.
Its dark fill, frame, and text indices are selected by nearest-RGB lookup in
the active `SELSCRN.PAL`; the palette itself is never modified.
The right edge contains a visible scrollbar. PageUp/PageDown, the mouse wheel,
and clicks on the scrollbar move through retained output, including all 113
lines produced by `levels`.

Commands are `help`, `info`, `levels`, `goto <level name>`, and `view end`.
`levels` and case-insensitive exact `goto` matching resolve original titles
directly from the executable tables for ordinals 0..112.

`goto` is a non-persistent preview. It uses the selected player/mode and its
current difficulty (temporary Standard when Unset), but snapshots and restores
the directory and player state without outcome accounting or any save call.
Puzzle music and sound remain normal; front-end music is restored afterward.

`view end` directly reuses `FinalEnding` as a display-only main-menu overlay.
Its rectangle is converted with the ending's `EGYPT.PAL`, while all pixels
outside that rectangle retain the menu's `SELSCRN.PAL`. It runs at the normal
navigation-event cadence, uses `FINISH.XMI`, and returns to unchanged ModeSelect
on the existing ending keys or either mouse button without navigation or saves.
