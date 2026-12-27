# Exact port of `FUN_12dc_0002`

## Calling convention and record walk

The far cdecl function receives `(x, y, query_code)` and returns the near offset
of a 30-byte runtime record or zero. At `12dc:0009-0019` it clears DX/CX,
compares CX with DS:9ba6, saves zero as the default result, and starts SI/BX at
DS:85e6. `12dc:0044-004c` advances BX by `0x1e` and increments CX, so records
are visited strictly in increasing array order.

For each record:

1. `12dc:001e-0022`: skip when `+0a == 0xffff`.
2. `12dc:0024-0032`: compute signed 16-bit absolute `record.+04 - x`; skip when
   it is `>= 0x10`.
3. `12dc:0034-0042`: compute signed 16-bit absolute `record.+06 - y`; enter the
   state checks only when it is `< 0x10`.
4. Thus the window is exactly `abs(dx) < 16 && abs(dy) < 16`; ±15 succeeds and
   ±16 fails.

## State/code decision and terminal behavior

At the first record inside that window (`12dc:0054`), DX is restored to the
saved zero default. The branches are:

```text
if field_08 == 0:
    if field_00 == 0: return record
    if field_00 - query_code == -1: return record
    return null

if field_08 == 1: return null
if field_00 != 0: return null

switch query_code:
    2: if field_08 == 4 return record else return null
    3: if field_08 == 5 return record else return null
    4: if field_08 == 2 return record else return null
    5: if field_08 == 3 return record else return null
    default: return null
```

The successful pointer move is `BX -> DX` at `12dc:00a0`. Every failed
state/code branch targets the common return block at `12dc:00a2`; it does **not**
return to the record loop. Only inactive or geometrically out-of-window records
continue scanning. Therefore “near invalid then later near valid” is a terminal
rejection in the original, not a continuing search.

The C++ `query_item` now mirrors this control flow and its `--trace-accept`
output labels the first nearby mismatch `terminal-rejection` rather than
suggesting that a later candidate was searched.
