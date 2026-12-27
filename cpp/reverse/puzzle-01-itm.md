# Puzzle 01 ITM — SHOE.ITM

`SHOE.ITM` is the exact ordinal-14 member. It contains 126 six-word records and
uses DCL framing. The loader applies the common transformation below.

| offset | proven SHOE runtime effect | confidence |
|---:|---|---|
| `+00` | low component of image-table index `field_02*5+field_00`; tested by the action search | confirmed |
| `+02` | high component of that image-table index; compared when evaluating record groups | confirmed |
| `+04` | doubled to a logical x anchor | confirmed |
| `+06` | doubled to a logical y anchor | confirmed |
| `+08` | copied, reset to zero at entry, then mutated by the action kernel | confirmed operation; semantic name UNKNOWN |
| `+0a` | `ffff` excludes the record from image/action setup; other values remain UNKNOWN | confirmed sentinel |

The six fields are not assigned names such as piece, target, orientation, or
color because the consumer does not yet prove those meanings.
