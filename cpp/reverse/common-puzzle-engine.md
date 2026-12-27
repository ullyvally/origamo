# Common puzzle engine and per-level inputs

## Confirmed common path

`FUN_1723_1214` selects an ordinal, appends `.itm` to the basename from
DS:`0574`, calls `FUN_188f_0350`, resets runtime field `+08` through
`FUN_1723_1180`, selects graphics through the DS:`0490`/`0492` window, calls
`FUN_1000_0466`, and finally enters `FUN_12dc_09d4`.  This proves that ITM
expansion, image binding, and the `12dc` gameplay loop are common rather than
SHOE dispatch code.

The common loop owns the seven moving-piece types/four selectors and DS:`185c`
action table, placement queries, group/global completion, the 49-object pool,
conveyor and DUMP, blocked-belt and 50-DUMP loss, common sound calls, timer,
score/statistics panel, modal results, and palette rotation.  The per-level
inputs observed before entering it are the ITM, setup graphics, music, TUNE
score/BELT/SPEED/SPACING, ordinal statistics, and difficulty.  No ordinal
branch was found in these mechanics.  Puzzle-specific image geometry and
placement topology come from CEP/ITM data.

## LevelDefinition sources

`LevelDefinition` reads, rather than duplicates, the executable tables:

- DS:`0574`: ITM basename; `.ITM` is appended.
- DS:`0662`: display title.
- DS:`0760`: XMI member.
- DS:`0492 + ordinal*2`: normal graphics-setup window.  DS:`0490` is the
  adjacent alternate window used when DS:`7714 != 0`; the condition is not
  exercised by the current Basic path.

A setup basename is uppercased and expanded as `<setup>0.CEP`,
`<setup>1.CEP`, and `<setup>2.CEP`.  Thus `buddha2` produces the three SHOE
members without an ordinal check.  CEP archive location is discovered from the
original numbered archives.

## TUNE.DAT

The parser consumes the original `SCORES`, `SPEED`, `SPACING`, and `BELT`
sections.  The shipped file has 113 complete entries, defining the common
resource-validation extent without an ordinal whitelist.  `BELT` creates that
many initial objects at `(14 + 70*i,344)`.  Base SPEED is adjusted +1 for
Expert or -1 for Easy, clamped to 0..2, then maps to movement/palette amounts
1, 2, or 4.  Base SPACING is halved for Expert or doubled for Easy and clamped
to 10..60 before use in the spawn countdown.  Raw ordinal-14 values are score
300, belt 0, speed 0, spacing 80; Standard runtime spacing is consequently 60.

## Implementations and exceptions

`ShoeGame` remains unchanged as the hardcoded ordinal-14 reference.  The new,
independent `PuzzleGame` consumes `LevelDefinition`, accepts arbitrary ITM
record counts, binds active records by `field_02*5+field_00`, and uses selected
ordinal state and music.  Pig (13), Shoe (14), and 'A' (15) all construct the
same class.

The existing Shoe reference retains its earlier hardcoded spacing 80, whereas
the assembly-backed generic preparation applies the common 10..60 clamp.  This
known reference discrepancy is documented rather than hidden by changing
`ShoeGame`.  `PuzzleGame` also has one explicit native input-only usability
exception: overlapping belt-piece pickup preserves the DOS first coarse
pool-order candidate unless the clicked rendered pixel of that candidate is
transparent, in which case a later DOS-valid candidate with an opaque clicked
pixel may be selected. The DOS conveyor collision/movement hit test itself is
unchanged; see `conveyor-mechanics.md`. The DS:`7714 != 0` alternate graphics
window and any ordinal above the 113 complete TUNE entries remain unsupported
until their entry conditions are recovered.
