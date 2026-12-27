# Puzzle completion persistence

On `DS:84b0==1`, `FUN_12dc_09d4` computes elapsed seconds from the three gameplay
counters and updates the selected ten-byte global statistics slot at
`DS:966e + 10*DS:075a`: count, average, cumulative time, fastest time, and the
player index owning that fastest time. It updates the selected mode's score,
sets `DS:7736[mode*113+ordinal]` to 1, and refreshes `FUN_1000_01b8`.

`FUN_1723_0a1a` serializes the selected player's common state to the numbered
player file. Each mode contributes its eight leading state words followed by
113 completion words. The global cross-player names/statistics and high-score
entries are serialized separately by `FUN_1723_0874` into `SAVE.DAT`; see
`globals.md` for the recovered layouts.

Runtime ITM `+08` is reset by `FUN_1723_1180` on entry and is not directly
serialized as an ITM record. Persistence uses the derived completion/statistic
state described above.

The standalone native host currently mirrors these fields in its reusable
in-memory `GameplayState`; it intentionally does not rewrite the supplied
original SAVE/player files. Full save-file mutation and front-end player
selection remain outside this task.
