# `FUN_12dc_01c4`: complete post-query state path

This note completes the port of the accepted-action path. Addresses refer to
`ORIGAMOU.EXE.txt`, segment `12dc`.

## Compact results and touched groups

At `0467` the routine sets a count of two. At `046a..049d`, if both compact
query-result pointers are non-null and their runtime `field_02` values agree,
the count becomes one. Thus the following loop processes the first two
successful non-zero queries, once for a shared group or once for each distinct
group. The action table contains no more than two non-zero queries.

## Exact group-complete test

For each non-null compact result, `04aa..04fe` scans the runtime array in record
order. It ignores inactive (`field_0a == 0xffff`) records and other groups. A
group is complete iff every active record having the touched `field_02`
satisfies unsigned-word `field_08 - field_00 == 1`. Any mismatch branches past
the completion body.

## Completion body

For a complete group, `050e..0518` sets `DS:84b0=1`, `DS:9bb2=1` and calls
`FUN_188f_02ee(3)`. The scan at `0520..05a3` then:

* registers every active member of the completed group using the CRYSTAL.CEP
  pointer `DS:9bba[field_00]`; its draw origin is the runtime x/y less the
  image's embedded origin;
* clears `DS:84b0` if any active record outside that group does not satisfy
  `field_08 - field_00 == 1`.

Consequently `DS:84b0` is the global completion result, but this scan is entered
only after a touched group completes. The group path also adds 25 to `DS:9bce`.
It does not rewrite any runtime `field_08` value.

## Belt retirement

At `05c0..05db`, the routine calls `FUN_12dc_0190` at most ten times. That
helper (`0190..01c3`) scans the 49 moving records and returns the active
lifecycle-1 record at y=`0x158` having the least x strictly below `0x244`.
Each returned record receives lifecycle `0x45`; the loop stops early on null.
This is not a spacing or queue heuristic.

## State provenance and record 94

SHOE source record 94 is `(field_00=0, field_02=3, x/2=199, y/2=117,
field_0a=1)`; runtime expansion gives `(x,y)=(398,234)` and initializes
`field_08=0`. Within this puzzle kernel only initialization/reset and the basic
accepted-query mutation alter `field_08`. For an old zero value, the accepted
query code is stored; for a nonzero value, one is stored. Group processing
never resets it. Thus a value of three proves an earlier accepted code-3 query
selected record 94.

## Moving-image/action identity correction

`DS:2b16` supplies the pointer-table key order. Type 1 is deliberately
`2-c, 2-d, 2-a, 2-b`, not alphabetical. Both image lookup and `DS:185c` action
lookup use the same `(type * 4 + selector)` index. The previous Windows loader
alphabetized type 1, displaying `2-b` while applying the selector-1 action that
belongs to `2-d`; this upstream visual/action identity error explains why the
reported blue image did not have DOS's action identity. PURPLE retains its
separate `1,2,4,3` overwrite order.

## Remaining representation limitation

The milestone retains a port-side selected-image draw registration because the
original accepted branch registers that selected image before group processing.
Completed-group CRYSTAL registrations reproduce their recovered
coordinates but are visually idempotent with the persistent initial static
registrations. A future exact draw-manager lifetime port may replace the
container; it does not participate in legality or runtime `field_08` state.
