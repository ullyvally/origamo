# Gameplay score, difficulty, and completion statistics

`TUNE.DAT` is a PKWARE-DCL framed text resource. Its `SCORES` section contains
one value for each ordinal. Selection copies the selected ordinal's value to
`DS:8436`. `DS:9c04[mode]` is difficulty: 0 Standard leaves the value unchanged,
1 Easy subtracts one quarter, and 2 Expert adds one quarter. The signed division
sequence rounds toward zero. Ordinal 14 (SHOE) has base value **300**.

On success, the signed 16-bit mode total at `DS:85d8[mode]` receives
`+DS:8436`. On loss, `12dc:0dd7..0de0` subtracts the same value. No clamp occurs,
so a negative score is possible. The exact non-Random loss format is:

`You lost!  %d points will be deducted from your score!`

## Completion statistics

The ten-byte record at `DS:966e + 10*ordinal` is updated at
`12dc:0b01..0b4a`. Elapsed seconds are added to field `+4`; completion count `+0`
is incremented; average `+2` becomes integer `total/count`. Top `+6` is replaced
when zero or when elapsed time is smaller, and `+8` receives the selected player
index. Top therefore means fastest completion, not highest score.

In Master mode only, `12dc:0d27..0d5e` adds a bonus equal to
`new_total-elapsed`—the previous cumulative completion time—when that signed
value is positive, despite its message saying "beating the average time". This
possibly surprising executable behavior is preserved rather than corrected.

`DS:adb2` resets to 1 on success and increments after loss; only Random displays
it. Adventure decrements `DS:76ca` after loss and reports either
`You lose one life!` or `You are out of lives!`. Completion is recorded at
`DS:7736[mode*113+ordinal] = 1`.

## Task 23 mode audit

`FUN_12dc_09d4` applies the difficulty-adjusted TUNE value to every mode:
success adds it and ordinary loss subtracts it. Random therefore has a real
persistent score despite displaying tries. Master additionally adds the signed
previous cumulative completion-time word when it is positive; see
`play-mode-semantics.md` for the exact sequence. Adventure's extra-life
threshold is checked only on successful navigation re-entry.
