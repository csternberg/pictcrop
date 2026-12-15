# pictcrop – project notes

Bulk image cropping utility (Python 3.9+, Pillow). Output keeps the input format and is saved as `<name>_cropped.<ext>`.
User docs: `README.md`. This file records status, decisions and what to test next.

## Status (2026-12-16)

Built and working: core module, shared batch layer, edge-crop command, box-crop command (`pictcrop box`), 36 pytest tests (all pass), README with a box-crop diagram (`docs/box-crop-diagram.jpg`).

**Repository:** git repo on `main`, public at github.com/csternberg/pictcrop. Use `git status` / `git log` for what is committed and pushed; commit and push only when the user asks. No LICENSE file yet (without one, others have no right to reuse the code; ask the user which licence).

**Verified by the user:** installed with `pip install -e .`, pictcrop runs, and the live progress bar works.

**PATH (Windows, Python install manager):** after install, `pictcrop` may not be found by name because pip puts `pictcrop.exe` in a version-specific `Scripts` folder. Do not add that folder to PATH (it goes stale on a Python upgrade). `%LOCALAPPDATA%\Python\bin` is version-independent and already on the user's PATH; `py install --refresh` should create a `pictcrop` shortcut there (suggested, not yet confirmed). Fallback: `python -m pictcrop`.
- Editable install: code changes are live, and the refresh only updates shortcuts.
- Re-run `pip install -e .` after a Python upgrade (then `py install --refresh`), after moving or renaming the repo folder, or after changing `pyproject.toml` (dependencies, command names).

**Not yet done / not verified:**
- Not tested on real photo collections (EXIF-rotated phone photos, big batches), HEIC (needs `pip install pillow-heif`), or `pictcrop box` on real photos.
- No tests yet for: `--log`, explicit paths with a folder part and wildcards (`photos/*.jpg`), `-o` pointing outside cwd, the interactive progress renderer.

**Conventions:** this repo is public, so keep `CLAUDE.md`, README and code free of local paths, usernames and personal data. A private, git-ignored notes file may sit in this folder; never commit or push it. Commits end with the Co-Authored-By trailer given by the harness.

## Layout

- `src/pictcrop/core.py` – `crop_file(src, dst, strategy, overwrite, dry_run)`. A *strategy* is `(width, height) -> (left, top, right, bottom)` or raises `CropError`. Handles EXIF rotation, format preservation, multi-frame images, atomic write (temp file + `os.replace`).
- `src/pictcrop/batch.py` – discovery (masks, -C/-R), output naming, `Reporter` (progress, console, error log), run loop, common CLI args. `run_from_args(args, parser, strategy, argv_text)` is what every utility calls.
- `src/pictcrop/edge.py` – edge crop: builds the strategy from `-x`/`-y`.
- `src/pictcrop/box.py` – crop by coordinates: `--box L,T,R,B`, `--at X,Y --size W,H`, or `--dbox X,DX,Y,DY` (= x, width, y, height; user-requested shorthand for --at/--size), optional `--clamp`. Keeps the rectangle; coordinates are in displayed (EXIF-rotated) orientation, right/bottom exclusive. Rectangle outside the image = skipped and logged (like too-small edge crops) unless `--clamp`. Design choices were mine (user gave no syntax); not yet tried on real photos.
- `src/pictcrop/cli.py` – case-insensitive option normalisation, dispatch via `COMMANDS` (default command `edge`).
- `docs/box-crop-diagram.jpg` – diagram of the box-crop coordinates and the equivalent commands (generated once with Pillow; no generator script is kept in the repo).
- `tests/test_pictcrop.py` – pytest; run `python -m pytest -q` from the project root (pyproject sets `pythonpath=src`).

To add a utility: new module with its own parser + `add_common_arguments(p)` + a strategy, then register in `cli.COMMANDS`. Done so far: `edge` (default) and `box`. Other ideas: percentages, aspect-ratio/centre crop, auto-trim.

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

Suggested next steps: try both commands on real photos (dry run first), add a LICENSE, then consider more crop utilities (percentages, aspect ratio, centre crop, auto-trim).
