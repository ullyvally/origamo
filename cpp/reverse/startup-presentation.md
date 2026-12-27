# Startup presentation chain (Task 5.1)

## Observed order and static correlation

The user-supplied runtime observation establishes this order:

```text
QQP PRESENTS
  -> ORIGAMO title
  -> GAME DESIGNED BY
  -> interactive front end
```

The matching call sequence is in `FUN_1723_1214` (`1723:1214`):

| order | function | proven resource correlation | wait/input evidence | confidence |
|---:|---|---|---|---|
| 1 | `FUN_1979_00ae` (`1979:00ae`) | its consistently displaced filename arguments resolve to `qqp.pal` (DS:`317a`) and base `qqp` (DS:`3183`); `QQP0.CEP`..`QQP3.CEP` exist in `GL00_CEP.010` | loop polls `FUN_1a94_2501` and `FUN_1a94_00c6`; exits for key codes `20h`/`0dh`, either mouse bit, or DS:`ada0 > 0833h` | confirmed screen role by call order + runtime; exact pointer recovery probable |
| 2 | `FUN_1723_0ebe` (`1723:0ebe`) | `29c7 + 046f = 2e36` (`etitle.pal`); `29d3 + 046f = 2e42` (`title`); calls four-band composer | polls keyboard and mouse until `1bh`, `0dh`, `20h`, any nonzero mouse result, or DS:`ada0 > 0833h` | confirmed |
| 3 | `FUN_1937_000e` (`1937:000e`) | remaining startup presentation; displaced arguments correlate with `dest4.pal`/`dest4`; `DEST40.CEP`..`DEST43.CEP` exist in `GL00_CEP.002` | animation loop polls key/mouse and exits with fade/cleanup | probable static resource association; confirmed runtime role by order |
| 4 | `FUN_10af_1446` | `seln` + `selscrn.pal` | interactive front end | confirmed |

All three presentation routines use `FUN_1e83_02c8` for fades. DS:`ada0` is the
counter tested by the waits, but its increment source and time unit are
**UNKNOWN**; no seconds value is inferred from `0833h`.

## Title skip

Runtime evidence says a key during the Origamo title skips ahead to the
interactive front end. Static code proves that `FUN_1723_0ebe` recognizes only
translated key values `1bh`, `0dh`, and `20h` in its local wait; it does not
contain a direct call/jump to `FUN_10af_1446`. `FUN_1723_1214` still has a
subsequent call to `FUN_1937_000e`.

Therefore the externally visible result is **confirmed**, but the mechanism that
also suppresses or immediately dismisses the subsequent presentation is
**UNKNOWN**. The title routine itself returns to its caller; no skip-global write
was recovered there. It would be incorrect to claim that any arbitrary key sets
a flag or directly jumps to the menu.
