# pictcrop

Bulk image cropping. Output keeps the input format and is saved as `<name>_cropped.<ext>`.

## Install

```
pip install -e .            # adds the `pictcrop` command
pip install -e .[heif]      # optional: HEIC/HEIF support
```
Or run without installing: `set PYTHONPATH=src` then `python -m pictcrop ...`.

## Edge crop

```
pictcrop [MASK ...] [-C | -R] [-x N]... [-y N]... [-o DIR] [-w] [--cropped] [-n] [-v] [--log FILE]
```

| Option | Meaning |
|---|---|
| `-x N` | N > 0 removes N px from the **left**, N < 0 removes \|N\| px from the **right** |
| `-y N` | N > 0 removes N px from the **top**, N < 0 removes \|N\| px from the **bottom** |
| `-C` / `-R` | all images in the current folder / recursively (default mask `*.*`) |
| `MASK` | e.g. `Hawaii2015*.jpg` (case-insensitive; implies `-C` if no `-C`/`-R`) |
| `-o DIR` | write to DIR, mirroring sub-folders |
| `-w` | overwrite existing targets (default: an existing target gets `_001`, `_002`, ... added to the new name) |
| `--cropped` | also process files already ending in `_cropped` |
| `-n` | dry run |
| `-v` | line per file |

Options are case-insensitive (`-X` = `-x`). Each of `-x`/`-y` may be given once positive and
once negative; all offsets are measured from the original image.
Remove 100 px from every side: `pictcrop -C -x 100 -x -100 -y 100 -y -100`.

Behaviour notes:
- Crops that would leave an image of 0 px or less in either direction are skipped, shown on
  the console and written to `pictcrop_errors.log`; the rest of the batch continues.
- Invalid/corrupt/unwritable files are skipped and logged the same way. Exit code 1 if
  anything was skipped or failed, 2 for usage errors, 0 otherwise.
- EXIF rotation is applied first, so "top" means the top as displayed.
- JPEG/WebP are re-encoded at quality 95 (ICC profile, EXIF and DPI kept). Animated GIF/WebP/PNG
  and multi-page TIFF are cropped frame by frame.

## Box crop (crop by coordinates)

Keeps a rectangle and removes everything else. Coordinates are pixels, origin at the top-left
of the image as displayed (after EXIF rotation). The common options (`-C`, `-R`, mask, `-o`,
`-w`, `--cropped`, `-n`, `-v`, `--log`) work exactly as for the edge crop.

```
pictcrop box [MASK ...] [-C | -R] (--box L,T,R,B | --at X,Y --size W,H) [--clamp]
```

| Option | Meaning |
|---|---|
| `-b` / `--box L,T,R,B` | keep the rectangle between left/top (inclusive) and right/bottom (exclusive) |
| `--at X,Y --size W,H` | same, as top-left corner plus width and height (`WxH` also accepted) |
| `--dbox X,DX,Y,DY` | shorthand for `--at X,Y --size DX,DY` (x, width, y, height) |
| `--clamp` | cut the rectangle to each image instead of skipping images it doesn't fit |

Without `--clamp`, an image the rectangle extends outside of is skipped and logged.
Examples: `pictcrop box -C --box 100,50,900,650`, `pictcrop box Hawaii*.jpg --at 100,50 --size 800x600 -o out`.

![Box crop diagram](docs/box-crop-diagram.jpg)

## Adding a utility

`pictcrop.core.crop_file` takes a strategy `(width, height) -> (left, top, right, bottom)`;
`pictcrop.batch` handles discovery, naming, logging and progress. See `pictcrop/edge.py` or `pictcrop/box.py` for the
~50-line pattern, then register the new command in `pictcrop/cli.py`.
