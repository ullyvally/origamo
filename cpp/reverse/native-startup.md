# Native startup and fresh-install policy

**NATIVE FEATURE — not original DOS behavior.**  The Windows host provides the
following distribution conveniences; they are not claims about ORIGAMOU.EXE.

## Data-root selection

The normal distribution places `origamo_puzzle.exe` beside a `gamedata`
directory.  With no positional argument, the host obtains the running module's
absolute path with `GetModuleFileNameA` and selects `<exe-directory>\gamedata`.
This is independent of the process working directory.  Command-line options do
not count as a data-root argument.

One explicit positional `DATA` argument has absolute priority and owns every
root-relative file, including resources, `SAVE.DAT`, numbered player files, and
`setting.ini`.  An invalid explicit root is reported; the host never falls back
to the adjacent `gamedata`.  The host validates `TUNE.DAT` and `GL00_CEP.000`
and does not create the data directory or any original resource.

`ORIGAMOU.EXE` is not required by the native runtime.  Its immutable tables are
embedded as semantic C++ constants; the executable remains in the repository
only as reverse-engineering evidence.

## Missing `SAVE.DAT`

Only a missing `SAVE.DAT` is reconstructed.  The native empty directory has an
expanded 1,534-byte layout: a zero player count, 113 zeroed ten-byte statistics
records, and a zeroed 400-byte legacy score area.  It is immediately written
through the existing DCL save writer.  Existing malformed or inconsistent
files remain errors and are never replaced.  Orphan numbered files are not
scanned or imported.

To perform a full manual history reset, close the game and delete `SAVE.DAT`
and the numbered player files (`0`, `1`, ...).  The next launch creates an empty
directory and follows normal first-player creation.  `setting.ini` is
independent and may remain in place.
