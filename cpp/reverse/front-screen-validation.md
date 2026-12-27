# Title-screen validation

## Runtime capture

The original `ORIGAMOU.EXE` (SHA-256
`c4c51e3a45cdea62b9a45692d6d9e3a411b4d787031130ed3ff8ce467f374f0a`) was run from the unchanged `original_files/`
directory in DOSBox 0.74-3 under Xvfb. DOSBox's native Ctrl-F5 capture produced
a 640x400 indexed PNG after the QQP presentation changed to the Origamo title.
Two captures five seconds apart were byte-identical, establishing a stable
comparison frame. The reference image is not committed.

## Structured comparison

The diagnostic output and DOS capture have:

- the same 640x400 dimensions;
- the same title lettering, figures, maze, gap, and black surrounding region;
- exactly the same foreground/background classification at all 256,000 pixel
  positions (118,903 foreground pixels in each; zero mask differences when each
  image's top-left background color is used);
- no missing text or overlay on the selected title frame.

The RGB images are not pixel-identical: ImageMagick reports 23,367 unequal
pixels when the diagnostic uses the documented direct six-bit `value*4`
conversion. The DOS frame is darker (background `(8,8,8)` versus `(12,12,12)`),
which indicates a runtime palette fade/intensity state. The precise transform is
**UNKNOWN**, so `screenview` deliberately outputs the unmodified proven palette
rather than inventing a fade formula. Consequently the composition and palette
member are confirmed, while exact captured-time RGB fidelity is not claimed.

## Limitations

The runtime file association was observed through host `open`/`lseek`/`read`
offsets. DOSBox's buffered reads expose member boundaries but not the DOS call
stack. The static call site that passes DS `2e36` (`ETITLE.PAL`) remains
unrecovered from the damaged Ghidra region.
