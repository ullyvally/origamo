# Exact port of `FUN_12dc_01c4`

## Inputs and call site

The function has no stack parameters. `FUN_12dc_09d4` calls it directly at
`12dc:0c6e` on a latched physical-left edge while DS:adaa is not `0xffff`.
It consumes these globals:

- DS:9b1c / DS:9b1e: current logical mouse x/y;
- DS:adaa: selected moving type;
- DS:9be6: selected selector;
- DS:9b38/9b3a: selected image pointer.

There is no selected-object x/y argument and no embedded origin in the query
origin. At `12dc:0265-0283` it loads selected image header words `+00/+02`,
performs unsigned `SHR 1`, and calculates exactly:

```text
base_x = mouse_x - (image_width >> 1)
base_y = mouse_y - (image_height >> 1)
```

The previous C++ formula was correct; the resizable viewport conversion before
it was an independent source of validation uncertainty and is removed in the
1:1 build.

## Action lookup and queries

`12dc:0253-0263` computes
`DS:185c + ((selected_type * 4 + selector) * 8)`. The four words are queried in
q0, q1, q2, q3 order at `(base_x,base_y)`, `(base_x+32,base_y)`,
`(base_x,base_y+32)`, `(base_x+32,base_y+32)` (`12dc:0296-038d`). Zero words
are suppressed. Nonzero results are stored compactly, in query order, alongside
their query codes. Any null result clears the success flag; no mutation occurs.
The routine does not de-duplicate pointers, so the exact query results are used
even if data permits duplicate matches.

## Successful draw registration and mutation

The first successful q0 pointer is saved at local `-8` (`12dc:02bc`) and loaded
into SI at `12dc:03a2`. Every recovered action-table entry has nonzero q0.
`12dc:03c1-0406` allocates one 18-byte draw registration containing the selected
image pointer and:

```text
draw_x = first_q_result.runtime_0c - selected_image.origin_x
 draw_y = first_q_result.runtime_0e - selected_image.origin_y
```

Runtime `+0c/+0e` were initialized as the record anchor minus its OUTLINES image
origin. Consequently `matched.front()` is not a port assumption: it is the
original saved q0 result. The selected type is cleared at `12dc:0425`.

Only after all queries and draw registration succeed does `12dc:0436-0465`
mutate each compact result in order: zero `field_08` becomes its query code;
nonzero becomes one. The subsequent `12dc:0467-05e9` logic checks whether the
first two results share `field_02`, evaluates group/global completion, registers
completed group OUTLINES, and retires up to ten leftmost belt records on group
completion. The port retains the selected-image draw registration and runtime
mutations; group-completion presentation remains a separately documented gap.
