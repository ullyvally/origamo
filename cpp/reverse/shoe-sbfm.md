# SHOE Sound Blaster FM path

## Driver and timbre evidence

The plain Sound Blaster archive member is `GL00_ADV.000:SBFM.ADV`. Its embedded
description is `Creative Labs Sound Blaster(TM) FM Sound`. The driver writes an
address byte and data byte directly to the configured FM I/O base (the code near
file offset `0x1172` reads the base stored at driver data offset `0x620`), and its
register tables address nine two-operator voices. It does not enable OPL3 new
mode, so this is the OPL2-compatible Sound Blaster FM path.

The instrument definitions are not inferred from General MIDI. `MIDPAK.AD` in
`GL00_AD.000` contains 256 six-byte directory records: program, bank, and a
32-bit patch offset. Each pointed-to 14-byte object holds a 12-byte Miles FM
patch: signed transposition, five operator-one registers, channel C0, and five
operator-two registers. Bank 0 supplies melodic programs and bank 127 supplies
MIDI-channel-10 percussion patches selected by note number. For example, Shoe's
program 77 resolves to the bytes at `MIDPAK.AD` offset `0xa38`; drum note 35
selects bank 127/program 35.

`SBFM.ADV` itself contains the 192-entry pitch table beginning at file offset
`0x130` and the 16-entry velocity curve beginning at `0x55a`. Driver code near
`0x1faf` indexes the latter after reducing velocity to four bits. The native
implementation locates and uses these exact tables rather than substituting
calculated tuning or guessed velocity response.

## Features exercised by ORIGAM10.XMI

The track selects melodic programs 77, 44, 30, 122, 43, 103, and 82. It uses
melodic channels 2--8 and percussion channel 9, with percussion notes 35, 40,
41, 45, 48, and 69. Its maximum simultaneous note count is nine, exactly the
number of OPL2 voices, so the driver's voice-stealing priority path is never
exercised. It contains no pitch bend, channel volume, expression, sustain, bank
select, or modulation events. Three terminal polyphonic-aftertouch events are
ignored, matching the recovered Miles AdLib/SBFM behavior.

The implemented path therefore covers the exercised program changes,
note-on/note-off handling, bank-127 percussion mapping, patch register writes,
velocity/operator-level scaling, pitch-table lookup, nine-voice allocation, and
the already recovered XMIDI timing and loop. Voice stealing and controllers not
present in this track remain intentionally unimplemented rather than
approximated.

## Emulator and output

OPL register writes are rendered by Nuked OPL3 1.8 in its default
OPL2-compatible mode. The unmodified upstream implementation (with only the C
source filename changed to `.cpp` for this build) and its LGPL-2.1-or-later
license are recorded under `cpp/game/third_party/nuked_opl3/`. Windows receives
stereo 16-bit PCM at 49,716 Hz through `waveOut`; `MIDI_MAPPER` is no longer
used. Hardware analog filtering and mixer gain can vary between Sound Blaster
revisions and are not modeled as a guessed post-processing stage.
