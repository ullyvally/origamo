# Puzzle action table at DS:185c

## Exact index formula

`FUN_12dc_01c4` computes:

```text
byte_offset = ((DS:adaa * 4) + DS:9be6) * 8
entry = DS:185c + byte_offset
```

It then reads four consecutive words at entry offsets `+0,+2,+4,+6`. Therefore
the proven logical stride is **8 bytes / four words**. `FUN_12dc_09d4` wraps
`DS:9be6` after 3, proving a four-valued inner selector. The table contains 28
entries before the `Fatal Error: played list is full` string at `DS:193c`, proving seven outer values `0..6`; code assigns `DS:adaa` from a runtime object type and uses `-1` as “no
active selection.” The semantic names of both selectors remain UNKNOWN.

## Complete static table

| outer | inner | q0 `(x,y)` | q1 `(x+32,y)` | q2 `(x,y+32)` | q3 `(x+32,y+32)` |
|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 1 | 0 | 0 | 0 |
| 0 | 1 | 1 | 0 | 0 | 0 |
| 0 | 2 | 1 | 0 | 0 | 0 |
| 0 | 3 | 1 | 0 | 0 | 0 |
| 1 | 0 | 2 | 0 | 0 | 0 |
| 1 | 1 | 3 | 0 | 0 | 0 |
| 1 | 2 | 4 | 0 | 0 | 0 |
| 1 | 3 | 5 | 0 | 0 | 0 |
| 2 | 0 | 2 | 3 | 0 | 0 |
| 2 | 1 | 3 | 0 | 4 | 0 |
| 2 | 2 | 5 | 4 | 0 | 0 |
| 2 | 3 | 2 | 0 | 5 | 0 |
| 3 | 0 | 2 | 4 | 0 | 0 |
| 3 | 1 | 3 | 0 | 5 | 0 |
| 3 | 2 | 2 | 4 | 0 | 0 |
| 3 | 3 | 3 | 0 | 5 | 0 |
| 4 | 0 | 5 | 3 | 0 | 0 |
| 4 | 1 | 2 | 0 | 4 | 0 |
| 4 | 2 | 5 | 3 | 0 | 0 |
| 4 | 3 | 2 | 0 | 4 | 0 |
| 5 | 0 | 2 | 1 | 0 | 0 |
| 5 | 1 | 3 | 0 | 1 | 0 |
| 5 | 2 | 1 | 4 | 0 | 0 |
| 5 | 3 | 1 | 0 | 5 | 0 |
| 6 | 0 | 1 | 3 | 0 | 0 |
| 6 | 1 | 1 | 0 | 4 | 0 |
| 6 | 2 | 5 | 1 | 0 | 0 |
| 6 | 3 | 2 | 0 | 1 | 0 |

## Code meanings and mutation

A zero word suppresses that positional query. Each nonzero word is passed as
parameter 3 to `FUN_12dc_0002`. That search requires an active record within
16 logical pixels on both axes. For a record whose `+08` is zero, `+00==0` is
immediately acceptable; otherwise the code requires `query_code == +00+1`.
For a record with nonzero `+08`, code 2 requires `+08==4`, code 3 requires 5,
code 4 requires 2, and code 5 requires 3; `+08==1` rejects. Other codes reject.

If every nonzero query succeeds, `FUN_12dc_01c4` writes each matched record's
`+08`: zero becomes the corresponding query code, while nonzero becomes 1. It
then evaluates group relationships; one branch registers redraw objects and
can set `DS:84b0=1`. The numeric transition is confirmed, but naming codes
1–5 as directions, colors, or piece states would be unsupported.
