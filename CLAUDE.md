# pictcrop – project notes

Bulk image cropping utility (Python 3.9+, Pillow). Output keeps the input format and is saved as `<name>_cropped.<ext>`.
User docs: `README.md`. This file records status, decisions and what to test next.

## Status (2026-12-15)

Built and working: core module, shared batch layer, edge-crop command, box-crop command (`pictcrop box`), 36 pytest tests (all pass), README.
**Not yet done / not verified:**
- Installed with `pip install -e .` by the user; Scripts folder was not on PATH (fix: add the Python `Scripts` folder to the user PATH, or use `python -m pictcrop`). User confirmed it runs and the progress bar works.
- Not a git repo (no `git init` yet; user hasn't asked).
- Not tested on real photo collections, HEIC (needs `pip install pillow-heif`), or very large batches.
- No tests yet for: `--log`, explicit paths/wildcards with a folder part (`photos/*.jpg`), `-o` pointing outside cwd, the interactive progress renderer.

## Layout

- `src/pictcrop/core.py` – `crop_file(src, dst, strategy, overwrite, dry_run)`. A *strategy* is `(width, height) -> (left, top, right, bottom)` or raises `CropError`. Handles EXIF rotation, format preservation, multi-frame images, atomic write (temp file + `os.replace`).
- `src/pictcrop/batch.py` – discovery (masks, -C/-R), output naming, `Reporter` (progress, console, error log), run loop, common CLI args. `run_from_args(args, parser, strategy, argv_text)` is what every utility calls.
- `src/pictcrop/edge.py` – edge crop: builds the strategy from `-x`/`-y`.
- `src/pictcrop/box.py` – crop by coordinates: `--box L,T,R,B`, `--at X,Y --size W,H`, or `--dbox X,DX,Y,DY` (= x, width, y, height; user-requested shorthand for --at/--size), optional `--clamp`. Keeps the rectangle; coordinates are in displayed (EXIF-rotated) orientation, right/bottom exclusive. Rectangle outside the image = skipped and logged (like too-small edge crops) unless `--clamp`. Design choices were mine (user gave no syntax); not yet tried on real photos.
- `src/pictcrop/cli.py` – case-insensitive option normalisation, dispatch via `COMMANDS` (default command `edge`).
- `tests/test_pictcrop.py` – pytest; run `python -m pytest -q` from the project root (pyproject sets `pythonpath=src`).

To add a utility (e.g. crop by coordinates): new module with its own parser + `add_common_arguments(p)` + a strategy, then register in `cli.COMMANDS`. Done so far: `edge` (default) and `box`. Other ideas: percentages, aspect-ratio/centre crop, auto-trim.

## Spec decisions (agreed with the user)

- `-x n`: n>0 removes n px from LEFT, n<0 removes |n| from RIGHT. `-y n`: n>0 TOP, n<0 BOTTOM. (User corrected my earlier reading; x is horizontal.) Options are case-insensitive (`-X` = `-x`).
- Each of -x/-y may be given once positive and once negative; all offsets measured from the ORIGINAL image. Two of the same sign is a usage error.
- Result of 0 px or less in either direction = error for that file. Decision: skip gracefully on the fly (no pre-flight abort), print to console AND write to the error log, continue.
- Invalid/corrupt/unwritable files, write-protected targets/folders: logged and skipped, never abort the batch.
- Existing target (changed 2026-12-15 at user request): the new file gets `_001`, `_002`, ... before the extension (e.g. `a_cropped_001.png`); not an error, not logged, exit code unaffected, summary line counts them. `-w` overwrites the plain name instead. Names are also reserved within a run (and in dry-run). `-o DIR` output folder (sub-folders mirrored; the out folder is excluded from scanning).
- `-C` current folder, `-R` recursive. Optional file mask positional arg (default `*.*`, case-insensitive; a mask alone implies `-C`).
- Files already ending `_cropped` are skipped unless `--cropped` (avoids `_cropped_cropped` on re-runs).
- EXIF orientation applied before cropping (so "top" = top as displayed); orientation tag reset to 1.
- Progress indicator required for large batches (count, percent, ETA on TTY; 10% steps otherwise).
- Extras agreed: `-n/--dry-run`, `-v/--verbose`, `--log FILE`; exit codes 0 ok, 1 something skipped/failed, 2 usage error, 130 interrupted.
- Error log: `./pictcrop_errors.log` (append, timestamped, run header with args). Not written in dry-run.

## Known limitations / considerations

- JPEG/WebP are re-encoded at quality 95 (JPEG keeps source chroma subsampling; ICC, EXIF, DPI kept). Lossy WebP/JPEG are not bit-exact; lossless WebP is saved lossy.
- Animated GIF/WebP/APNG and multi-page TIFF are cropped frame by frame (GIF re-quantised by Pillow).
- Only extensions in a curated image list (intersected with what Pillow has registered) are scanned; other files are ignored silently. A file with an image extension but bad content is logged. Camera RAW unsupported.
- `Image.MAX_IMAGE_PIXELS = None` (no decompression-bomb guard) since inputs are the user's own files.
- Explicit files from different folders with `-o` that map to the same output name get numbered suffixes.
- In PowerShell wildcards are passed through unexpanded and pictcrop matches them; in bash the shell expands first (also works).

## To resume / test

```powershell
cd <path to the pictcrop folder>
python -m pytest -q
pip install -e .
pictcrop -C -n -x 50 -y 50        # dry run on a folder of real photos first
pictcrop Hawaii2015*.jpg -x 100 -o out
```

Suggested next steps: try on real photos (check the TTY progress bar, EXIF-rotated phone photos, big batch speed), try `pictcrop box` on real photos, then consider more crop utilities and `git init`.
