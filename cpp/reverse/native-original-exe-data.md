# Native embedded original-executable data

`original_exe_data.cpp` is the single native source for immutable values that
were formerly read from `ORIGAMOU.EXE` at runtime.  This is a data-source
replacement, not a change to recovered game behavior.

The supplied executable was mechanically read using relocated DS file base
`0x175c0`.  The extraction covered:

- DS `0x0492`: 119 graphics-setup string pointers;
- DS `0x0574`: 119 ITM-basename string pointers;
- DS `0x0662`: 119 level-title string pointers;
- DS `0x0760`: 119 music-member string pointers;
- DS `0x1aa8`: 50 navigation records, each eight little-endian 16-bit fields;
- DS `0x1dc8`: 50 room-title string pointers.

The generated initializer was compared mechanically with the executable:
all 119 × 4 level strings, all 50 room-title strings, and all 50 × 8 navigation
words matched.  Values are reviewable ordinary string and structured numeric
C++ initializers, not an EXE image, extracted byte blob, or runtime-generated
resource.

Production code accesses these constants through bounded functions declared in
`original_exe_data.h`.  The original executable remains repository evidence but
is neither opened nor validated by the native game.
