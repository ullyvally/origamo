# GL00 resource manager and PKWARE pipeline

## Scope and evidence standard

This document correlates the original `GL00_*` bytes with Ghidra functions in segments `1d53`, `1dac`, `1ed7`, `207c`, and `2306`. Names below are proposed only where control flow establishes the operation. DOS I/O wrappers retain their Ghidra names where their precise C-runtime identity is not necessary.

## Independently verified archive envelope

A fresh scan of all 27 `GL00_*` files found **569 directory members**. Every file satisfies all of these invariants:

| Offset | Width | Interpretation | Evidence | Confidence |
|---:|---:|---|---|---|
| `0` | 2 | little-endian member count | Values range from 1 to 118 and make the first member offset equal `2 + count*20` in every archive. | confirmed |
| `2 + i*20` | 12 | NUL-padded member name | All bytes following the first NUL are zero in every record; extracted names match executable literals such as `PUZ.CEP`. | confirmed |
| `+12` | 4 | stored member extent | Adjacent extents chain exactly: `offset[i] + extent[i] == offset[i+1]`; the final extent ends at EOF in every archive. | confirmed |
| `+16` | 4 | absolute file offset | First offset is exactly the end of the directory and all offsets are in bounds. | confirmed |

The directory contains no separate compression flag: 12 name bytes plus two 32-bit values consume all 20 bytes. Compression selection is therefore not encoded in a hidden byte inside this record.

## Discovery and in-memory table construction

### `FUN_1ed7_00c6` at `1ed7:00c6` — initialize glue index (confirmed)

Call site `1723:1013` calls this function. Its implementation:

1. Sets DS:`5516` to 1, selecting glue-backed file access in `FUN_1dac_*`/`FUN_1d53_02d0`.
2. Allocates `param_1 * 0x16` bytes with `FUN_1df2_03e8`; `0x16` is 22 bytes per in-memory member.
3. Calls `FUN_1dac_0092(DS:5518, DS:5524, 0)` to enumerate matching archive filenames. The literal at/near this data region is `gl00*.*`; exact association is supported by the surrounding glue diagnostics but the truncated listing does not expose a full data label.
4. Stores the resulting NUL-separated archive-name list at DS:`74e2:74e4`; DS:`5518` is its count. Zero archives lead to fatal/error display `FUN_16cc_007a(DS:552c)`, corresponding to “No glue files available.”
5. For each archive, copies its name into a 13-byte slot at DS:`74e6 + archive_index*0x0d`, opens it (`FUN_207c_0008`), reads its first word (`FUN_210a_1e54(..., 2)`), and adds that member count to DS:`768a`.
6. For every member, reads exactly `0x14` bytes using `FUN_207c_0060` into in-memory-record offset `+2`, writes the one-byte archive index at record offset `+0`, and advances by `0x16` bytes.
7. Errors if cumulative members exceed caller-supplied capacity `param_1`; closes each archive and frees the temporary name list.

The unused/padding byte at in-memory record `+1` is **UNKNOWN**. The on-disk 20 bytes map unchanged to in-memory `+2..+21`.

### Discovery implementation boundary

`FUN_1dac_0092` at `1dac:0092` wraps DOS find-first/find-next-like functions `FUN_210a_0985` and `FUN_210a_097a`, collecting NUL-terminated names in an allocated `0x1a00`-byte buffer. Parameter 3 controls an alternate multi-pattern mode; glue initialization passes zero. Exact DOS attribute masks and the identity of every embedded pattern are **UNKNOWN**. Archive order is the enumeration order returned by this wrapper; `FUN_1ed7_00c6` assigns that zero-based order to record byte `+0`.

## Lookup and filename comparison

### `FUN_1ed7_0060` at `1ed7:0060` — normalize member name (confirmed)

The function walks the supplied string, changes ASCII `a..z` to `A..Z` by subtracting `20h`, then appends NUL bytes until 12 positions have been filled. It performs no conversion outside ASCII lowercase and has no explicit length guard before the padding loop. Therefore lookups are ASCII case-insensitive for `a..z` versus `A..Z`, while other byte comparisons are exact.

### `FUN_1ed7_0342` at `1ed7:0342` — find member record (confirmed)

It linearly scans DS:`768a` records beginning at DS:`7686:7688`, stepping `0x16`, and compares query bytes with record `+2` for exactly 12 bytes via `FUN_1ed7_0002`. It returns the record far pointer or null.

All public glue accessors first copy the caller name (`FUN_210a_07a2`), normalize it with `FUN_1ed7_0060`, and call `FUN_1ed7_0342`. Missing members format one of the “Unable to find ... in any gl00 file” diagnostics and terminate through `FUN_16cc_007a`; no recoverable not-found return is exposed by these fatal wrappers.

## Archive selection, seek, and read

The 22-byte in-memory record is:

| Offset | Size | Interpretation | Evidence | Confidence |
|---:|---:|---|---|---|
| `+0` | 1 | archive index | Written by `FUN_1ed7_00c6`; multiplied by `0x0d` to select DS:`74e6` filename. | confirmed |
| `+1` | 1 | padding/unused | It separates the byte index from copied disk record. | unknown |
| `+2` | 12 | normalized member name | Compared byte-for-byte by `FUN_1ed7_0342`. | confirmed |
| `+14` | 4 | stored extent | Loaded from disk directory `+12`; used by `FUN_1ed7_03c6` allocation/read and copied to remaining-byte globals by `FUN_1ed7_054a`. | confirmed |
| `+18` | 4 | absolute member offset | Passed to seek wrapper `FUN_210a_1806` by `FUN_1ed7_03c6` and `054a`. | confirmed |

`FUN_1ed7_054a` opens archive name `DS:74e6 + index*13`, seeks to record `+18`, verifies the returned 32-bit position, initializes DS:`74de:74e0` from stored extent, and returns the open handle. `FUN_1ed7_077c` bounds each requested read to remaining bytes, calls `FUN_207c_0060`, reports the actual count, and subtracts it from DS:`74de:74e0`. `FUN_1ed7_0762` closes the handle.

`FUN_1ed7_03c6` is the raw stored-payload loader: it looks up, opens, seeks, allocates exactly record `+14`, reads that extent, closes, and returns the allocated far pointer. The caller owns it and releases it through `FUN_1df2_0794` (often a subsystem wrapper such as `FUN_16cc_013c`).

## Confirmed PKWARE decompression path

### Framing in real archive payloads

Of 569 members, 556 successfully decode when interpreted as:

```
uint32_le expanded_size
PKWARE DCL implode stream beginning with stream bytes 00 06 (for observed compressed members)
```

For all 556 successes, the decoder output length equals the four-byte prefix. This includes all 397 members in `GL00_CEP.000` through `.015`, plus `PUZ.CEP`, `CEL.CEP`, and `PURPLE.CEP`. This repeatable result establishes actual DCL use for CEP payloads; it is not inferred merely from the copyright string.

The 13 exceptions are all 12 `.SND` members in `GL00_SND.000`/`GL00_SAM.000`, plus `DOG.ITM`. Their first bytes are sample/record data rather than a plausible expanded-size plus `00 06`, and DCL decoding fails. Since the 20-byte directory has no flag, the executable must select raw versus decompressed access by call path/resource class; an additional discriminator is **UNKNOWN** and not present in the directory.

### `FUN_1d53_02d0` at `1d53:02d0` — load compressed resource (confirmed)

In glue mode (`DS:5516 != 0`) it:

1. Opens/seeks through `FUN_1ed7_054a`.
2. Calls `FUN_1ed7_077c` with destination DS:`71d6`; this consumes the leading four-byte expanded-size value into DS:`71d6:71d8`.
3. Allocates exactly that 32-bit expanded size with `FUN_1df2_03e8`, storing output cursor at DS:`71ce:71d0`.
4. Allocates `0x311e` bytes as PKWARE work memory.
5. Calls `FUN_2306_0d05` with work memory and callbacks at `1d53:011c` and `1d53:000c/006e` (Ghidra’s damaged prototype obscures the exact argument display).
6. Treats any nonzero decompressor return as an error, formats a diagnostic, and calls fatal handler `FUN_16cc_007a`.
7. Frees the `0x311e` work buffer, closes the archive handle, and returns the expanded allocation.

The caller owns the expanded allocation. `FUN_16cc_0100` is a CEP-facing wrapper and `FUN_16cc_013c` frees returned bundles.

### PKWARE callbacks and engine

| Address | Proposed role | Evidence | Confidence |
|---|---|---|---|
| `1d53:000c` | glue-stream input callback | Passed to the PKWARE expand wrapper in glue mode; its body is not emitted as a separate function, but the far address appears in the call arguments. Exact body **UNKNOWN**. | probable |
| `1d53:006e` | file/input callback | Calls read wrapper using handle DS:`7706` and returns actual count through local word. Used in standalone-file mode. | probable |
| `1d53:00a6` | memory input callback | Copies up to requested bytes from DS:`71ce`, stopping at DS:`71d6:71d8`, and advances 32-bit consumed position DS:`71d2:71d4`. | confirmed |
| `1d53:011c` | memory output callback | Copies requested output bytes to DS:`71ce`, advances the output pointer, and returns requested count. | confirmed |
| `2306:0cac` | PKWARE expand entry | Reads the first stream bytes via input callback, validates literal mode and dictionary bits, builds decode tables, expands literals/back-references, and returns codes `0..4`. | confirmed |
| `2306:0d05` | far-call wrapper for expand | Calls internal dispatcher `FUN_2306_0083(0cac,2306)`. | probable |
| `2306:0dff` | expansion loop | Emits literals below `100h`, copies back-references otherwise, flushes 4 KiB blocks through output callback. | confirmed |
| `2306:1070` | bit/input refill | Refills an `0x800`-byte input buffer through callback and consumes bits. | confirmed |

Observed return mapping from `FUN_2306_0cac`: `0` success; `1` invalid dictionary-bit count (not 4..6); `2` invalid literal encoding (not 0 or 1); `3` fewer than five header bytes; `4` decode terminated with code `306h`. Human-readable meanings beyond these code predicates are not embedded and remain **UNKNOWN**.

`FUN_1d53_018a` uses the other PKWARE entry (`FUN_2306_04c3`) with callbacks to compress/write a buffer, demonstrating that both compression and expansion implementations are linked. Its relationship to creating shipped archives is **UNKNOWN**.

## Ownership and shutdown

`FUN_1ed7_0822` disables glue mode and frees the global member table at DS:`7686:7688`; call site `1723:10ce` performs this teardown. The per-archive name list is freed at the end of initialization, while the 13-byte copied filenames remain in static DS storage. Expanded resources returned by `FUN_1d53_02d0` are caller-owned. Raw resources returned by `FUN_1ed7_03c6` are caller-owned. No reference counting is visible.

## Best-supported call graph

```text
1723:1013
  -> FUN_1ed7_00c6                       initialize
       -> FUN_1dac_0092                  enumerate gl00*.*
       -> FUN_207c_0008                  open each archive
       -> FUN_210a_1e54                  read count word
       -> FUN_207c_0060                  read each 20-byte directory record

compressed load:
caller -> FUN_1d53_02d0
          -> FUN_1ed7_054a               normalize/find/open/seek
             -> FUN_1ed7_0060
             -> FUN_1ed7_0342
          -> FUN_1ed7_077c               read 4-byte expanded size
          -> FUN_1df2_03e8               allocate output + work
          -> FUN_2306_0d05 / 2306:0cac   PKWARE expand
          -> FUN_1df2_0794               free work
          -> FUN_1ed7_0762               close

raw load:
caller -> FUN_1ed7_03c6
          -> normalize/find/open/seek
          -> FUN_1df2_03e8(stored extent)
          -> FUN_207c_0060
          -> close
```

## Unresolved

* Exact source-language signatures of the PKWARE entry/callback functions are **UNKNOWN** because Ghidra loses several far arguments.
* Why `DOG.ITM` alone among `.ITM` members is raw, and its exact consuming function, are **UNKNOWN**.
* Audio sample metadata (rate, channels, signedness) is **UNKNOWN**; byte distribution alone is insufficient.
* DOS find ordering and all file attribute masks are **UNKNOWN**.
