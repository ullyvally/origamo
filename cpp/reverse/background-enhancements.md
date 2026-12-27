# Native background enhancement workflow

## Task 36A extractor

Task 36A provides a developer utility; it does not add video playback or alter
puzzle rendering. Run:

```text
origamo_tools.exe extract_backgrounds <folder>
```

`<folder>` is the native data root. The command creates
`enhance/backgrounds/source` and writes exactly `001.png` through `113.png`.
Names are human-facing and one-based: file `NNN` represents internal ordinal
`NNN - 1`.

Each file contains only the original level scenery from the three setup-selected
CEP background members. The members are placed in their original logical
positions at y=0, 100, and 200. Palette index 255 is transparent. Starting with
the raw coverage extent, the extractor repeatedly trims an outer row or column
whose level-background coverage is less than 10%. Trimming proceeds only from
the boundary, so sparse CEP fringe pixels do not enlarge the export while
detached scene details inside the retained rectangle remain untouched.

The level CEPs are also composited over the exact original `BORDER0..3` static
backing. The clean bounds come only from level-background coverage, but pixels
inside those bounds come from the flattened composite. Consequently transparent
holes reveal their original backing pixels instead of becoming black or alpha;
the exported picture is always opaque RGB. No scene pixel is interpolated,
resampled, or otherwise modified.

Colors come directly from `GAME.PAL`. RGB output is lossless and compressed at
level 9 through libpng and zlib. The universal `BORDER0..3` graphics are loaded
only as backing for transparent holes; they do not determine or enlarge the
crop. The whole frame/UI, score panel, conveyor, timer, pieces, outlines, and
dialogs are not included. A rerun also removes obsolete Task-36A `*-mask.png`
and `manifest.txt` files, but does not remove unrelated enhancement assets.

The utility uses native embedded level tables and requires neither
`ORIGAMOU.EXE`, saves, player files, nor `setting.ini`. The reserved future
runtime convention remains `enhance/backgrounds/NNN.mp4`; **MP4 playback is not
implemented by Task 36A.**

## Task 36B optional video backgrounds

For normal ordinal `N` in 0..112, the native host looks for
`enhance/backgrounds/NNN.mp4`, where `NNN` is the zero-padded value `N + 1`.
The lookup occurs in the common puzzle-launch path, so Basic, Master,
Adventure, Random, and developer-console launches share it. If the file is
absent—or opening, decoding, aspect validation, seeking, or texture setup
fails—the existing legacy puzzle presenter remains active without routing the
puzzle through the enhanced compositor.

`BackgroundVideo` uses the portable FFmpeg libraries libavformat, libavcodec,
libavutil, and libswscale; it contains no Microsoft media API. Video audio is
ignored. Decoded frames retain their native width and height and libswscale
performs pixel-format conversion to RGBA only. A bounded four-frame queue is
filled by a portable C++11 worker thread, playback follows PTS and real elapsed
time, and end-of-stream loops use a direct seek followed by decoder flushing.

The video must be within 1% (inclusive) of the shared Task-36A background
rectangle's aspect ratio. Presentation keeps game simulation and indexed
rendering at 640x400. OpenGL draws the original base with `GL_NEAREST`, samples
the native-resolution video directly into the shared logical rectangle with
`GL_LINEAR`, then alpha-blends the semantically covered original foreground
with `GL_NEAREST`. The video is never downscaled through the 640x400 texture.

`--trace-background` reports lookup decisions, rectangle and stream metadata,
aspect/decoder setup, decoded and newly presented frames, buffering, loops,
fallback reasons, OpenGL texture information, and clean shutdown. Without the
option these diagnostics are not emitted.

## Static high-resolution JPG backgrounds

The runtime enumerates the non-recursive `enhance/backgrounds` directory for
`NNN.jpg` and `NNN-*.jpg`, then `NNN.mp4` and `NNN-*.mp4` (extensions are
case-insensitive). Candidate paths are sorted before one is selected with a
dedicated background RNG that never consumes gameplay RNG state. Selection is
once per puzzle launch. JPG candidates have strict format priority: corrupt
JPGs are removed and retried before MP4 candidates are considered; unusable
MP4s are likewise retried before the unchanged DOS presenter is selected.

JPG files are decoded once at launch at their full source resolution with
libjpeg. The shared Task-36A `PuzzleBackground` rectangle remains the sole
source of target position, dimensions, and aspect ratio. A source wider than
that aspect is cropped equally from its left and right edges; a taller source
is cropped equally from its top and bottom edges. The largest centered
integer-pixel crop is sampled directly by OpenGL into the recovered rectangle,
without non-uniform stretching, letterboxing, or a 640x400 intermediate image.
The static texture uses `GL_LINEAR`, between the unchanged nearest-filtered
base and semantic foreground layers. JPEG support is statically linked into
the Windows game target, so it adds no JPEG runtime DLL.

`--trace-background` reports sorted candidate lists/counts, each random
selection and retry, JPG decode failures and MP4 fallback, full JPG dimensions,
centered source crop, recovered target rectangle, and the selected `jpg`,
`mp4`, or `legacy` source.
