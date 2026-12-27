# Accepted action and canonical placement

`FUN_12dc_01c4` derives its query origin exactly as `mouse_x-(image_width>>1)`,
`mouse_y-(image_height>>1)`. It then evaluates the nonzero q0..q3 codes at
offsets `(0,0)`, `(32,0)`, `(0,32)`, `(32,32)`. `FUN_12dc_0002` scans runtime
records in array order and accepts the first active record whose anchor differs
by less than 16 on both axes and whose state/code predicate succeeds. A nearby
record that fails its predicate terminates that query; this is not a nearest-
record search.

After all required queries succeed, the DOS code creates one 18-byte draw
registration for the selected image. Its canonical coordinates are the first
matched record's cached draw x/y (`runtime +0c/+0e`) minus the selected image's
origin. Since the cached draw coordinate is the anchor minus the matched
OUTLINES origin, the port uses:

```
final_x = matched.anchor_x - outline.origin_x - selected.origin_x
final_y = matched.anchor_y - outline.origin_y - selected.origin_y
```

The mouse-centered origin is therefore validation-only. `placed_` remains as a
neutral collection of DOS-equivalent draw registrations, not independent
puzzle state. It stores the final top-left directly. The runtime `field_08`
mutations remain the authoritative completion state.
