# Common puzzle loss mechanics

There are exactly two `DS:84b0=-1` writes in the common moving-object path.

## Blocked belt/spawn condition

Every `FUN_12dc_077c` call begins by calling `FUN_12dc_0730`
(`12dc:0781..078a`). The helper scans all lifecycle-1 records at y=`0x158`:

* a record with motion flag `+0e==0` and x `<0x280` suppresses failure;
* a record with motion flag `+0e!=0` and x `>0x280` proposes failure.

The return is one exactly when the second condition exists and the first does
not. `077c` immediately writes `ffff` to `DS:84b0`. `FUN_1000_05f8` defines
`+0e`: it is one when current x/y equal the previously registered x/y and zero
when the record moved. This is the executable's belt-full condition, not an
object-count or pixel-coverage heuristic.

## Fifty DUMP exits

For a non-main-belt record, `077c` advances x by `DS:9b6c`. At x `>0x280`, it
increments `DS:0884`; if the new count is at least 50 (`CMP 0x32; JL`), it
writes `DS:84b0=ffff` (`12dc:0832..083d`). It then plays event 7, frees the
record, and queues its type for reinsertion. `DS:0884` is initialized to zero
on puzzle-loop entry. The literal loss text confirms this counter as dumped
pieces: "You've dumped 50 pieces."

## Exit behavior

The loop terminates when `DS:84b0` becomes nonzero. On -1 it stops music via
`FUN_1fde_0382`, clears the draw manager, plays `strike.snd` directly, subtracts
`DS:8436` from the mode score, optionally displays the 50-piece explanation,
updates the mode status panel, displays the mode-specific loss message, and
increments the loss counter. Adventure additionally decrements lives and may
change the result to -2. Cleanup/fade then follows the shared return path.
