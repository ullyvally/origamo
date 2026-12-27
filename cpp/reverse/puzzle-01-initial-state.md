# Exact SHOE starting-state boundary

## Statically established

* `SHOE.ITM` expands to 126 records; all become 30-byte runtime entries.
* `+04/+06` are doubled, all six source words copied, and active `+08` reset.
* 38 records are active (`+0a != ffff`); 88 are inactive.
* Active records use only `field_02=0..5` and `field_00` values 0 or 4.
* All 38 active images resolve through the exact `OUTLINES.CEP` map documented
  in `puzzle-01-image-map.md`.
* Ordinal-14 `TUNE.DAT` values are BELT=0, SPEED=0, SPACING=80.
* Consequently no moving objects are created by `FUN_12dc_08ae` initially.
* After the 200-call warm-up, spawn countdown is 5, selected outer state is
  `DS:adaa=-1`, and no action is latched.

## Remaining dynamic boundary

The first generated object's type is `random(7)`. The generator is the confirmed 32-bit LCG `state = state*0x343fd + 0x269ec3`, returning `(state>>16)&0x7fff`; startup seeds it by counting VGA input-status bit-3 retrace transitions. The algorithm is recovered, but an exact DOS seed is hardware/timing-dependent and cannot be reproduced from static assets alone. All seven four-frame image groups are now mapped; visual timing still requires DOS comparison.
