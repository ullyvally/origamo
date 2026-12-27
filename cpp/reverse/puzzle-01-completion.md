# Puzzle 01 completion — exact common predicate

After a successful positional query, `FUN_12dc_01c4` mutates every matched
record's `+08`: zero becomes that query's code; a prior nonzero value becomes
1. It then examines the `+02` group of each matched record.

For a group to be resolved, every active record (`+0a != ffff`) having that
same `+02` must satisfy:

```text
record[+08] - record[+00] == 1
```

When a touched group satisfies this relation, the function provisionally sets
`DS:84b0=1`, registers group redraw objects, and then scans **all** active
records. If any active record violates the same `+08 - +00 == 1` relation it
sets `DS:84b0` back to zero. Therefore the exact common success predicate is:

```text
all active ITM runtime records satisfy field_08 == field_00 + 1
```

`FUN_12dc_09d4` exits on the resulting `DS:84b0==1` and performs timing,
per-level statistics, mode-total updates, cleanup, sound, and completion
presentation. The predicate is **confirmed** from `12dc:04ba-05b7`. The visual
meaning of the numeric states for SHOE remains UNKNOWN, but it is no longer
necessary to guess the completion test itself.
