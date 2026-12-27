# Audio resources

## SND

All twelve `.SND` archive members are headerless unsigned 8-bit mono PCM. The
format is established by the DIGPAK descriptor construction in
`FUN_1fde_04a6`: sample rate 11000, original resource pointer and byte length,
with no per-member header or loop metadata. Archive directory extents are the
sample lengths. Members are stored raw in `GL00_SND.000` and `GL00_SAM.000`.

The Windows backend constructs an in-memory RIFF/WAVE wrapper without altering
sample bytes and uses WinMM `PlaySound` with memory, asynchronous, single-voice
retrigger semantics. No WAV substitute is stored or loaded.

## XMI

The 13 `GL00_XMI.000` members are DCL-framed IFF XMIDI streams. The reusable
validator expands each member, validates nested FORM/CAT chunk extents, and
requires an EVNT chunk. SHOE requests exactly `origam10.xmi` before entering
the puzzle loop; `FUN_1fde_0382` stops/releases it on success, loss, or common
cleanup.

`FUN_1fde_03b6(name,0)` loads and submits the sequence. The nonzero second
parameter controls an additional MIDPAK state call; it is zero for level music.
The exact EVNT scheduler, controller-loop semantics, and native MIDI emission
remain unresolved. Consequently the port validates and traces `origam10.xmi`
but deliberately does not substitute, preconvert, or falsely play it. This is
an explicit incomplete part of Task 10.6.
