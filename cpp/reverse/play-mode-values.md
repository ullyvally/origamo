# Play-mode numeric values

The mapping is supported by code plus the bundle directory, not string order
alone. `FUN_10af_0440` resolves the ordered key table into consecutive far
pointers beginning at DS:`6b9a`; `FUN_10af_1446` selects pointer
`6b9a + 4 * DS:9b70`. It increments/wraps the index over exactly 0..3.

| value | visible label/key | additional evidence | confidence |
|---:|---|---|---|
| 0 | Basic (`basic`) | first resolved pointer; reset functions initialize `9b70=0`; downstream selects state buffer `76c6` | confirmed |
| 1 | Master (`master`) | second resolved pointer; downstream selects state buffer `7acc` | confirmed |
| 2 | Adventure (`adventur`) | third pointer; downstream selects `7720`; multiple branches uniquely apply adventure life/progression global `76ca` | confirmed |
| 3 | Random (`random`) | fourth pointer; menu's random-level entry forces `9b70=3`; downstream takes random-level path | confirmed |

The stored key is `adventur` because CEP keys are limited to eight bytes; this is
the displayed Adventure image, not a different invented label.

Task 5.1 runtime validation confirms that a physical left click applies the
same increment/wrap indexing: 0 -> 1 -> 2 -> 3 -> 0, with the labels shown in
the table above. Basic is the observed normal/reset initial selection.
