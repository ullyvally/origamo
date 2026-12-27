# SHOE music playback

## Member selection

The recovered level table at `DS:0760` maps ordinal 14 to
`origam10.xmi`. `FUN_1723_1214` indexes that table with `DS:075a`, pushes a
zero second argument, and calls `FUN_1fde_03b6` at `1723:1638..1648` immediately
before entering the puzzle loop. This independently agrees with the ordinal 14
SHOE binding in `level-resource-table.md`.

## Start, loop, and stop

`FUN_1fde_03b6` loads the selected archive member, constructs a MIDPAK sequence,
and marks it active. The gameplay caller then invokes `FUN_1fde_0442` when music
is enabled; that routine starts sequence zero. After `FUN_12dc_09d4` returns,
the common cleanup calls `FUN_1fde_0382` at `1723:1667`. The loss and completion
paths inside the puzzle loop also call `FUN_1fde_0382` before their result
sounds. That stop routine stops the active sequence and releases its loaded
member.

`ORIGAM10.XMI` contains one EVNT stream. Its controller 116 value 0 at tick 1
and controller 117 value 127 at tick 3456 are the XMIDI infinite-loop pair, so
the native scheduler repeats that interval. The first pass retains the tick-zero
setup and pickup notes; restarts resume at the loop marker. XMIDI delta units
are scheduled at 120 ticks per second, making the loop endpoint 28.8 seconds.

## Native scope

The portable parser handles the channel messages, meta/sysex extents, XMIDI
note durations, and loop controllers used by `ORIGAM10.XMI`. Note durations are
expanded into scheduled note-off messages. The SBFM path described in
`shoe-sbfm.md` converts those events to OPL writes and streams emulated FM PCM
through WinMM; playback stops on loss, completion, or quit. No converted or
replacement MIDI file is used.
