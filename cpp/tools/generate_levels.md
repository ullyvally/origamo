# generate_levels

Converts Primer Octicons SVG files into Origamo custom level txt files.

## Build

From `cpp/game`:

```sh
make generate_levels
```

## Run

```sh
./generate_levels <octicons-icons-dir> <output-levels-dir> [options] [icon ...]
```

`icon` may be a base name (`bookmark`) or an explicit drawing
(`bookmark-16.svg`).  With no icon arguments every SVG is converted.  Explicit
size names select that drawing instead of the default 24 px pairing.

Options:

- `--prefix TEXT` — prepend `TEXT` to output file names.
- `--preview-dir DIR` — write `<icon>-target.ppm` and `<icon>-quantized.ppm`
  masks so the quantization can be inspected.
- `--max-cols N` / `--max-rows N` — fit the drawing into a smaller cell grid
  while keeping it centred in the playfield.  This is useful for generating
  inner motifs (see below).

To generate a handful of levels into the game's custom-level directory:

```sh
./generate_levels ../../../octicons-main/icons \
  ../../original_files/enhance/levels --prefix icon- \
  bookmark archive bell accessibility check-circle heart-fill
```

## How it works

The level playfield is 14 x 9 cells of 32 x 32 logical pixels.  Each icon is
rasterized with NanoSVG at 32 samples per cell and fitted uniformly into that
grid.  For every cell the tool compares the target silhouette against the five
available outline shapes: a full square and the four right triangles (north-
west, north-east, south-west, south-east).

The best shape is chosen by silhouette error.  Flat horizontal/vertical edges
are deliberately snapped to whole cells, while genuinely diagonal ink uses
triangles; a small coverage floor keeps thin Octicons strokes from
disappearing.  The icon can also be shifted by a fraction of a cell to align
strokes with cell boundaries, which avoids the common two-cell-wide double
wall.  Connected components of the final cell set become colour groups.

Output uses the editor txt format (`format=origamo-level`, `grid=32`,
`grid_origin=14,10`, `cell=group,variant,x,y`).  The game also accepts the
legacy generator format.

## Nested production levels

A good production recipe is to combine a solid icon with a smaller outline
version of a related icon.  Generate the solid outer normally, then generate
the inner outline with `--max-cols 5 --max-rows 5`.  The smaller drawing is
centred in the playfield.  Merge the two cell sets, give the outer cells group
0 and the inner cells group 1, and delete outer cells that fall inside the
inner outline's enclosed hole.  The inner triangles then carve a shaped
negative space while the group-1 ring gives it a contrasting pattern.

The `heart`, `home`, `bookmark-heart`, `star`, `love-letters` and
`check-circle` levels in `original_files/enhance/levels/` were made with this
recipe.  `heart.txt` is the hand-finished reference example.
