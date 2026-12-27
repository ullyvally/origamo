# Gameplay persistence boundary

The 16-byte mode record tables are initialized by `FUN_1723_0366`, but they are
**not** inside the 1130-byte `SAVE.DAT` block documented previously. That block
ends at DS:`9ad7`; the four current-mode indices begin at DS:`9ade`.

`FUN_1723_0c82` constructs a player-specific filename via `FUN_210a_1c0e`, reads
it with `FUN_1d53_02d0`, and restores Adventure counter DS:`76ca`, current
indices beginning DS:`9ade`, and additional per-mode arrays/record data.
`FUN_1723_0a3a` performs the corresponding constructed-name write through
`FUN_1d53_018a`. The generated filename is the decimal selected-player index
(`0`, `1`, ...). See `player-persistent-state.md` for the expanded layout.

For the selected Basic case:

* DS:`9ade` is the current 16-byte record index;
* following a nonzero link at `+0/+2/+4/+6` writes the target to DS:`9ade`;
* the 16-byte record table at DS:`76c6:76c8` is part of the player-specific
  gameplay-state serialization path;
* record `+0e` is therefore persistent through that path, though its exact
  serialized offset depends on preceding player-state sections not yet fully
  measured.

This corrects the earlier provisional implication that DS:`9ade` came from the
front-end `SAVE.DAT` block. `SAVE.DAT` holds shared player/front-end metadata;
player-specific gameplay progress uses a separately named file.
