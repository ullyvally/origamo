# Front-screen target selection (Task 4)

## Evidence policy

A filename alone is not treated as a screen association.  DOS data offsets below
are obtained by subtracting the repeatable file-to-DS mapping `0x17151` from the
literal's file offset in `ORIGAMOU.EXE`; call evidence uses the Ghidra
segment:offset names. Runtime observations were made with the supplied executable
and unchanged `original_files/` under DOSBox 0.74-3.

## Candidates

| candidate | evidenced resources | palette evidence | render path / role | confidence |
|---|---|---|---|---|
| publisher presentation | runtime frame contains the QQP logo and `PRESENTS...`; `QQP.PAL` is at DS `317a` | the exact load call is not recovered | runtime establishes an early presentation screen, but its CEP composition is **UNKNOWN** | probable role; unknown composition |
| four-band title | `TITLE0.CEP`..`TITLE3.CEP` are consecutive members of `GL00_CEP.012`; the base literal `title` is at DS `2e42` | a traced execution reads the PAL archive directory only through byte 3629, then reads the member beginning at 3630 (`ETITLE.PAL`), immediately before opening `GL00_CEP.012` and reading the four title members | `FUN_16e5_0000` constructs `<base>.CEP0`/`1`/`2`/`3` (the source spelling becomes `TITLE0.CEP` etc. through the loader comparison) and calls `FUN_1a94_0c0e` at y=0,100,200,300 when its second argument is 1. Runtime frames show the composed Origamo title | **confirmed** |
| selection screen | `SELSCRN.PAL` is at DS `086e` | no filename-bearing CEP/PAL call chain was recovered in Task 4 | likely role from the literal only; composition **UNKNOWN** | unknown |
| credits | `CREDIT.PAL` DS `30d7`, `CREDIT3.PAL` DS `30e3` | exact associated CEP calls remain **UNKNOWN** | filename evidence only | unknown |

## Choice

The **four-band title** is selected.  Unlike the other candidates, it has all
three independent links needed for a non-speculative reconstruction:

1. the executable's generic four-band composer (`FUN_16e5_0000`);
2. a runtime file-I/O sequence proving that `ETITLE.PAL` is loaded immediately
   before the `TITLE*.CEP` members; and
3. a captured original 640x400 frame whose foreground mask is identical at all
   256,000 pixel positions to the diagnostic reconstruction.
