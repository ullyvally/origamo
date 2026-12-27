# Original-file inventory and access evidence

## Rules used here

“Code reference” distinguishes a literal string in `ORIGAMOU.EXE` from a name that exists only on disk. Task 2 identifies `FUN_1ed7_00c6` as archive discovery/index construction, `FUN_207c_0008` as its archive-open wrapper, and `FUN_1ed7_054a`/`FUN_1ed7_03c6` as member-stream/raw-load paths. Literal-to-immediate-caller links remain **UNKNOWN** where the listing truncates data xrefs.

A direct binary examination establishes one shared container envelope for every `GL00_*` file:

1. little-endian `uint16` entry count at offset 0;
2. exactly `count` 20-byte directory records starting at offset 2;
3. record bytes `0..11`: NUL-padded member name (at most 12 bytes);
4. record bytes `12..15`: little-endian stored length;
5. record bytes `16..19`: little-endian data offset;
6. offsets point after the directory and stored extents stay within their file.

This structure is **confirmed observationally for the supplied files**. `ORIGAMOU.EXE` contains `GLUETABLE`, wildcard `gl00*.*`, loading/seek diagnostics, and the literal “PKWARE Data Compression Library(tm), Version 1.03”. Task 2 establishes that 556 of 569 payloads use a four-byte expanded-size prefix plus PKWARE DCL; all CEP payloads are in that set. The 12 SND members and `DOG.ITM` are raw. See `glue-loader.md`.

## Files addressed by the game or its glue loader

| Filename | Bytes | Code reference | Function that opens it | Observed read pattern / probable format |
|---|---:|---|---|---|
| `GL00_AD.000` | 2,750 | Not literal; matched by `gl00*.*`. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared glue envelope; 1 member, `MIDPAK.AD`. Payload format **UNKNOWN**. |
| `GL00_ADV.000` | 53,701 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 8 `.ADV` members. Probable middleware music-driver blobs based only on names and neighboring MIDPAK strings; internal format **UNKNOWN**. |
| `GL00_CEP.000` | 364,135 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 42 `.CEP` members. `.CEP` is treated as a drawable CEL-like resource by game/render routines, but complete header and pixel encoding are **UNKNOWN**. |
| `GL00_CEP.001` | 363,687 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 37 `.CEP` members. |
| `GL00_CEP.002` | 348,635 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 23 `.CEP` members. |
| `GL00_CEP.003` | 358,369 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 15 `.CEP` members. |
| `GL00_CEP.004` | 362,888 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 21 `.CEP` members. |
| `GL00_CEP.005` | 360,539 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 21 `.CEP` members. |
| `GL00_CEP.006` | 351,118 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 20 `.CEP` members. |
| `GL00_CEP.007` | 338,062 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 33 `.CEP` members. |
| `GL00_CEP.008` | 359,015 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 31 `.CEP` members. |
| `GL00_CEP.009` | 347,447 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 31 `.CEP` members. |
| `GL00_CEP.010` | 354,927 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 25 `.CEP` members. |
| `GL00_CEP.011` | 350,342 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 25 `.CEP` members. |
| `GL00_CEP.012` | 357,954 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 25 `.CEP` members; includes `TITLE*.CEP` members (established from directory, not assumed encoding). |
| `GL00_CEP.013` | 349,571 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 26 `.CEP` members. |
| `GL00_CEP.014` | 358,623 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 17 `.CEP` members. |
| `GL00_CEP.015` | 89,793 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 5 `.CEP` members: `VUL30/31/32`, `WIN`, `WISE`. |
| `GL00_COM.000` | 20,421 | Not literal; matched by wildcard; executable separately contains `DIGPAK.COM` and `MIDPAK.COM`. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 7 `.COM` members. Probable DOS/middleware driver images; exact loading/relocation is **UNKNOWN**. |
| `GL00_CTR.000` | 143 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; one 121-byte `PURPLE.CEP`. Payload format **UNKNOWN**. |
| `GL00_ITM.000` | 25,321 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 118 `.ITM` members. Names correspond to puzzle/item strings, but record semantics are **UNKNOWN**. |
| `GL00_PAL.000` | 7,264 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 10 `.PAL` members. VGA routines consume RGB triplets with six-bit values, but not every member is 768 stored bytes, so a universal palette payload layout is **UNKNOWN**. |
| `GL00_PSW.000` | 1,342 | Not literal; matched by wildcard. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; one `CEL.CEP` member of stored length 1,320. |
| `GL00_PUZ.000` | 626 | Not literal; matched by wildcard; executable contains member literal `puz.cep`. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; one `PUZ.CEP` member of stored length 604. It is a `.CEP` asset, not evidence of a level database. |
| `GL00_SAM.000` | 17,897 | Not literal; matched by wildcard; member literals include `bounce.snd`, `click3.snd`, `door.snd`, `pickup.snd`. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 7 `.SND` members. Audio sample encoding **UNKNOWN**. |
| `GL00_SND.000` | 18,882 | Not literal; matched by wildcard; member literals include `crystal.snd`, `no_plunk.snd`. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 5 `.SND` members. Audio sample encoding **UNKNOWN**. |
| `GL00_XMI.000` | 15,881 | Not literal; matched by wildcard; many `origam10/11/12.xmi` literals. | `FUN_207c_0008` during indexing; `FUN_1ed7_054a/03c6` for members | Shared envelope; 13 `.XMI` members. XMI is used by the music subsystem; exact payload dialect/parser is **UNKNOWN**. |
| `TUNE.DAT` | 5,616 | Literal `tune.dat` occurs eight times at executable file offsets `18da4,18db2,18dc1,18dd1,18de2,18df0,18dfe,18e0d`. | **UNKNOWN** | Standalone read pattern is not safely recovered. First bytes `af 34 00 00 00 06...`; format **UNKNOWN**. |
| `SAVE.DAT` | 603 | Literal `save.dat` at file offsets `19f34,19f3d,19f75`; UI strings discuss saved games, player creation, and clearing player data. | **UNKNOWN** | Read/write pattern and record format **UNKNOWN**. Do not substitute the current file length for a fixed format size. |
| `NTOPAZ11.FNP` | 1,728 | Literal `ntopaz11.fnp` at executable file offset `1a1f2`. | **UNKNOWN** | Probable font only from extension/name and neighboring text-rendering use; binary layout **UNKNOWN**. |
| `DIAMON12.FNT` | 1,897 | Literal `diamon12.fnt` at executable file offset `1a313`. | **UNKNOWN** | Probable font only from extension/name; binary layout **UNKNOWN**. |
| `DIGPAK.COM` | 1,962 | Uppercase literal repeated in executable glue/audio string area. | **UNKNOWN** audio middleware initialization | DOS COM-style driver is probable from filename and audio context; entry protocol/internal format **UNKNOWN**. |
| `MIDPAK.COM` | 4,880 | Uppercase literal repeated in executable glue/audio string area. | **UNKNOWN** audio middleware initialization | DOS COM-style music driver probable; exact API **UNKNOWN**. |
| `MIDPAK.ADV` | 4,860 | Literal `MIDPAK.ADV` adjacent to MIDPAK strings. | **UNKNOWN** | Probable music driver data; exact format **UNKNOWN**. |

## Files present but not proven to be game runtime resources

| Filename | Bytes | Code reference | Function that opens it | Observed pattern / probable format |
|---|---:|---|---|---|
| `ORIGAMOU.EXE` | 122,580 | This is the analyzed executable itself. | DOS loader, outside program | MZ header (`MZ`), header paragraphs `018dh`, entry `CS:IP=1c5f:0003`, initial `SS:SP=20ab:1f40`. Overlay/runtime structure beyond this is not fully recovered. |
| `SETUP.EXE` | 25,366 | No literal reference found in `ORIGAMOU.EXE`. | **UNKNOWN / none proven** | Separate MZ executable. It may configure the game, but behavior was not requested/decompiled here and is **UNKNOWN**. |
| `SBDETECT.COM` | 936 | No literal reference found in `ORIGAMOU.EXE`. | **UNKNOWN / none proven** | Starts with a near jump rather than MZ; likely DOS COM by extension, purpose beyond its name is **UNKNOWN**. |
| `GAME.DAT` | 8 | No case-insensitive literal found in `ORIGAMOU.EXE`. | **UNKNOWN / none proven** | Bytes are `00 00 00 00 00 00 04 00`; semantics **UNKNOWN**. |
| `0` | 518 | No filename literal found in `ORIGAMOU.EXE`. | **UNKNOWN / none proven** | Extensionless opaque binary; begins `2a 0d 00 00 00 06...`; format **UNKNOWN**. |
| `1` | 454 | No filename literal found in `ORIGAMOU.EXE`. | **UNKNOWN / none proven** | Extensionless opaque binary; begins `2a 0d 00 00 00 06...`; format **UNKNOWN**. |

## Archive read pattern: what is and is not established

The directory values show that the first payload begins at `2 + 20*count` in each archive (for example, offset 22 for one-entry archives and 842 for 42-entry `GL00_CEP.000`). Stored lengths exactly chain to subsequent offsets. The executable diagnostics explicitly distinguish “find” from “load” and mention seeking to a position in a `gl00` file. This supports: enumerate archives, inspect directories, seek to a member offset, and read its stored extent. Task 2 confirms the compressed-resource call contract in `FUN_1d53_02d0` and validates 556 payloads. The directory itself has no compression flag; raw versus expanded access is selected by loader call path/resource class. Exact call sites for the raw SND members and `DOG.ITM` remain **UNKNOWN**.

## Task 6 `.ITM` refinement

`GL00_ITM.000` has 118 members. All expanded payloads share a two-byte count
followed by exactly `count` 12-byte records. 117 members use DCL framing;
`DOG.ITM` is the sole raw exception and itself begins with count 26, satisfying
`2 + 26*12 = 314`. Complete offsets/sizes/counts are in `itm-format.md` and are
validated by `cpp/tools/itmdump`. The executable consumer that assigns semantics
to the six record words remains UNKNOWN.

## Static DS-derived level bindings

Raw MZ mapping now recovers all 119 ordinal basenames at `DS:0574`. They refer
to 116 unique members in `GL00_ITM.000`; duplicate mappings are `SNAKE.ITM`
(ordinals 17/64), `GULLS.ITM` (29/87), and `TEETH.ITM` (52/96). `DOG.ITM` and
`LEG.ITM` are present but unreferenced by this table. No generated filename is
missing. See `level-resource-table.md` for the complete mapping.
