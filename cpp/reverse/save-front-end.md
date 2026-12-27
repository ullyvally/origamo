# SAVE.DAT front-end subset

## Callers and lifecycle

The displaced pointers in this function family resolve with `+046f`:

* `FUN_1723_06cc`: checks DS:`2974+046f=2de3` (`save.dat`) and reads
  DS:`297d+046f=2dec` (`save.dat`) through `FUN_1d53_02d0` during front-end
  initialization;
* `FUN_1723_0874`: serializes the same in-memory structures and writes
  DS:`29b5+046f=2e24` (`save.dat`) through `FUN_1d53_018a`;
* the allocation diagnostics resolve to DS:`2df5`/`2e04` (`name structure`) and
  DS:`2e13` (`save game buffer`).

The supplied `SAVE.DAT` begins with the same expanded-size + DCL framing used by
other compressed resources. Its expanded-size prefix is `0x624` (1572 bytes).

## Proven expanded layout used by the front end

| expanded offset | size | interpretation | evidence | confidence |
|---:|---:|---|---|---|
| `0` | 4 | unsigned 32-bit player count, copied to DS:`9650:9652` | first two words read/written by `FUN_1723_06cc`/`0874` | confirmed |
| `4` | `count * 19` | fixed-width player-name slots | loader copies exactly `13h` bytes per player into DS:`7ad0`; name lookup strides by 19 | confirmed |
| `4 + count*19` | `0x46a` (1130) | global front-end/save block copied to DS:`966e..9ad7` in 10-byte chunks | bounds and five-word copy loop | confirmed extent; individual fields unknown |
| next | 400 | four groups of twenty 5-byte entries: word, word, byte | nested loader loops: 4 × 20; destinations are score/player/flag arrays | confirmed shape; full semantics unknown |

For the supplied file, `1572 = 4 + 2*19 + 1130 + 400`; therefore that file
contains two 19-byte name slots. This arithmetic repeats the loader's exact
bounds and the file's expanded length.

## Front-end fields exposed by code

* DS:`7ad0:7ad2`: allocated name table (5700 bytes, enough for 300 19-byte
  slots); creation is permitted only while count <299.
* DS:`087e`: selected player index.
* DS:`76c6`, `7acc`, `7720`: Basic, Master, Adventure state-table pointers.

Task 6 establishes that DS:`9ade + 2*mode` and the complete gameplay record
tables are restored by a separately named player-specific file, not from this
shared `SAVE.DAT` block; see `save-gameplay.md`.

The individual fields inside the 1130-byte block and the full per-mode state
records are **UNKNOWN**. No checksum or version field is claimed.
