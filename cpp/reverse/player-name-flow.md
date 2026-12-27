# Player name entry and lookup

## Entry

The NEW hit/key branch in `FUN_10af_1446` temporarily removes the button bundle,
records the prior player index DS:`01f2`, and calls `FUN_10af_0e7c`
(`10af:0e7c`). Runtime confirms that this displays the first-and-last-name
prompt. The decompiler pointer `024c + 046f = 06bb` identifies the literal
`Please enter your first and last name`.

## Editor behavior

| behavior | evidence in `FUN_10af_0e7c` | confidence |
|---|---|---|
| one combined name string | single local buffer `local_2e`, not two fields | confirmed |
| accepted characters | ASCII `A`..`Z`, `a`..`z`, and space | explicit comparisons | confirmed |
| maximum entered length | 17 characters | append requires `local_4 < 11h` | confirmed |
| termination | Enter (`0dh`) writes NUL at current pointer | explicit loop exit/store | confirmed |
| Backspace | code `08h`; replaces current cell with space and moves back when length >0 | explicit branch | confirmed |
| Escape/cancel | no Escape exit in this editor loop | no such branch in recovered loop | confirmed for this loop |
| display | draws local text surface at `(230,195)` after editing | `FUN_1a94_0a2f(...,0e6h,0c3h)` | confirmed |

The working buffer is prefilled with 23 spaces and has an additional terminator,
but only 17 input characters are accepted. When creating a record, exactly 19
bytes are copied to the player-name table; bytes beyond the entered NUL retain
the initialized spaces. This is evidence about the in-memory name slot only,
not a claim about an independent disk record type.

## Lookup and creation

The function compares up to 19 characters against each existing entry in the
table at DS:`7ad0:7ad2`, using `FUN_10af_0cd8` to uppercase ASCII letters on both
sides. A match sets selected player index DS:`087e` and returns.

If no match exists and the count is below 299, it displays the literal at
DS:`0719`, `Name not found. Create a new player? (Y/N)`, and accepts only
`Y/y/N/n`. Yes copies 19 bytes into slot `count*19`, selects that index,
increments the 32-bit count at DS:`9650:9652`, calls `FUN_1723_0366(1)`, and
returns. No does not create a record; control remains within the name-selection
flow. If capacity is not available it displays the literal at DS:`06e1`.

`SAVE.DAT` is not written directly inside the editor. The updated in-memory
front-end structures are serialized later by `FUN_1723_0874`.
