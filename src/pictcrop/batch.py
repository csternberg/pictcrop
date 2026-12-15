"""Batch layer shared by every pictcrop utility.

Handles file discovery (masks, -C/-R), output naming, the error log, the
progress indicator and the run loop. A utility only supplies a strategy.
"""
from __future__ import annotations

import argparse
import fnmatch
import glob
import os
import shutil
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional

from PIL import Image, UnidentifiedImageError

from .core import CropError, Strategy, crop_file

SUFFIX = "_cropped"
DEFAULT_LOG = "pictcrop_errors.log"

_CANDIDATE_EXTS = {
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".apng", ".gif", ".bmp", ".dib",
    ".tif", ".tiff", ".webp", ".ico", ".ppm", ".pgm", ".pbm", ".pnm", ".tga",
    ".jp2", ".j2k", ".jpx", ".pcx", ".sgi", ".rgb", ".bw", ".icns", ".dds",
    ".heic", ".heif", ".avif",
}


def image_extensions() -> set:
    Image.init()
    return _CANDIDATE_EXTS & set(Image.registered_extensions())


# ---------------------------------------------------------------- arguments

def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("masks", nargs="*", metavar="MASK",
                        help="file mask(s), e.g. 'Hawaii2015*.jpg' (default *.* with -C/-R); "
                             "may also be file paths or paths with wildcards")
    parser.add_argument("-c", "--current", action="store_true",
                        help="process all valid image files in the current folder (-C)")
    parser.add_argument("-r", "--recursive", action="store_true",
                        help="like -C but also all sub-folders (-R)")
    parser.add_argument("-o", "--out", metavar="DIR",
                        help="write results to DIR (sub-folder structure is mirrored)")
    parser.add_argument("-w", "--overwrite", action="store_true",
                        help="overwrite existing target files (default: add _001, _002, ... to the name)")
    parser.add_argument("--cropped", action="store_true",
                        help=f"also process files that already end in {SUFFIX}")
    parser.add_argument("-n", "--dry-run", action="store_true",
                        help="show what would happen without writing anything")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="print a line for every file")
    parser.add_argument("--log", metavar="FILE", default=DEFAULT_LOG,
                        help=f"error log file (default ./{DEFAULT_LOG})")


# ---------------------------------------------------------------- discovery

def _wanted(path: Path, exts: set, include_cropped: bool, check_ext: bool = True) -> bool:
    if check_ext and path.suffix.lower() not in exts:
        return False
    if not include_cropped and path.stem.lower().endswith(SUFFIX):
        return False
    return True


def discover(
    root: Path,
    masks: Iterable[str],
    recursive: bool,
    include_cropped: bool,
    exclude_dirs: Iterable[Path] = (),
) -> List[Path]:
    exts = image_extensions()
    excluded = {Path(os.path.normcase(os.path.abspath(d))) for d in exclude_dirs}
    found: dict = {}

    def add(p: Path) -> None:
        found.setdefault(os.path.normcase(os.path.abspath(p)), p)

    plain, pathy = [], []
    for m in masks or ["*.*"]:
        (pathy if (os.sep in m or "/" in m or (os.altsep and os.altsep in m)) else plain).append(m)

    if plain:
        pats = [m.lower() for m in plain]
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(
                d for d in dirnames
                if Path(os.path.normcase(os.path.abspath(os.path.join(dirpath, d)))) not in excluded
            )
            for name in sorted(filenames):
                low = name.lower()
                if any(fnmatch.fnmatchcase(low, p) for p in pats):
                    p = Path(dirpath) / name
                    if _wanted(p, exts, include_cropped):
                        add(p)
            if not recursive:
                break

    for m in pathy:
        explicit = not glob.has_magic(m)
        for hit in sorted(glob.glob(m, recursive=recursive)):
            p = Path(hit)
            if p.is_file() and _wanted(p, exts, include_cropped, check_ext=not explicit):
                add(p)

    return sorted(found.values(), key=lambda p: os.path.normcase(str(p)))


def destination(src: Path, root: Path, out_dir: Optional[Path]) -> Path:
    name = f"{src.stem}{SUFFIX}{src.suffix}"
    if out_dir is None:
        return src.with_name(name)
    try:
        rel = Path(os.path.abspath(src)).relative_to(os.path.abspath(root)).parent
    except ValueError:  # file outside the working folder
        rel = Path()
    return out_dir / rel / name


def unique_destination(dst: Path, reserved: set) -> Path:
    """Return dst, or dst with _001, _002, ... added before the extension, so
    that it neither exists on disk nor was already chosen earlier in this run."""
    def key(p: Path) -> str:
        return os.path.normcase(os.path.abspath(p))

    candidate, n = dst, 0
    while candidate.exists() or key(candidate) in reserved:
        n += 1
        candidate = dst.with_name(f"{dst.stem}_{n:03d}{dst.suffix}")
    reserved.add(key(candidate))
    return candidate


# ---------------------------------------------------------------- reporting

@dataclass
class Summary:
    cropped: int = 0
    exists: int = 0
    renamed: int = 0
    too_small: int = 0
    errors: int = 0
    elapsed: float = 0.0
    log_path: Optional[Path] = None
    problems: List[str] = field(default_factory=list)

    @property
    def problem_count(self) -> int:
        return self.exists + self.too_small + self.errors


class Reporter:
    """Console progress, console messages and the error log in one place."""

    def __init__(self, total: int, log_path: Path, verbose=False, dry_run=False,
                 out=None, err=None, argv_text: str = ""):
        self.total, self.done = total, 0
        self.log_path, self.verbose, self.dry_run = Path(log_path), verbose, dry_run
        self.out, self.err = out or sys.stdout, err or sys.stderr
        self.argv_text = argv_text
        self.tty = bool(getattr(self.err, "isatty", lambda: False)())
        self.t0 = time.monotonic()
        self._last_draw = 0.0
        self._line_live = False
        self._next_pct = 10
        self._log_started = False
        self._log_failed = False
        self.summary = Summary(log_path=self.log_path)

    # -- progress
    def _clear(self) -> None:
        if self._line_live:
            width = shutil.get_terminal_size((80, 20)).columns - 1
            self.err.write("\r" + " " * width + "\r")
            self._line_live = False

    def advance(self, name: str) -> None:
        self.done += 1
        pct = 100.0 * self.done / self.total if self.total else 100.0
        if self.tty:
            now = time.monotonic()
            if now - self._last_draw < 0.1 and self.done < self.total:
                return
            self._last_draw = now
            elapsed = now - self.t0
            eta = elapsed / self.done * (self.total - self.done)
            width = shutil.get_terminal_size((80, 20)).columns - 1
            head = f"[{self.done:>{len(str(self.total))}}/{self.total}] {pct:5.1f}% ETA {int(eta // 60):02d}:{int(eta % 60):02d} "
            room = max(width - len(head), 0)
            if len(name) > room:
                name = ("…" + name[-(room - 1):]) if room > 1 else ""
            self.err.write("\r" + (head + name)[:width].ljust(width))
            self.err.flush()
            self._line_live = True
        elif pct >= self._next_pct or self.done == self.total:
            self.err.write(f"Progress: {int(pct)}% ({self.done}/{self.total})\n")
            self.err.flush()
            while self._next_pct <= pct:
                self._next_pct += 10

    def finish(self) -> None:
        self._clear()

    # -- messages
    def ok(self, src: Path, dst: Path, before, after) -> None:
        self.summary.cropped += 1
        if self.verbose or self.dry_run:
            self._clear()
            verb = "would crop" if self.dry_run else "cropped"
            print(f"{verb}: {src} -> {dst}  {before[0]}x{before[1]} -> {after[0]}x{after[1]}",
                  file=self.out)

    def problem(self, kind: str, src: Path, message: str) -> None:
        if kind == "exists":
            self.summary.exists += 1
        elif kind == "too_small":
            self.summary.too_small += 1
        else:
            self.summary.errors += 1
        label = {"exists": "SKIP", "too_small": "SKIP", "error": "ERROR"}[kind]
        text = f"{label}: {src}: {message}"
        self.summary.problems.append(text)
        self._clear()
        print(text, file=self.err)
        self._log(f"{label:<5} {src}: {message}")

    def _log(self, line: str) -> None:
        if self.dry_run or self._log_failed:
            return
        try:
            with open(self.log_path, "a", encoding="utf-8") as fh:
                if not self._log_started:
                    fh.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} pictcrop {self.argv_text}\n")
                    self._log_started = True
                fh.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {line}\n")
        except OSError as exc:
            self._log_failed = True
            print(f"WARNING: cannot write error log {self.log_path}: {exc}", file=self.err)


# ---------------------------------------------------------------- run loop

def process_all(files: List[Path], root: Path, strategy: Strategy, out_dir: Optional[Path],
                overwrite: bool, reporter: Reporter) -> None:
    reserved: set = set()
    for src in files:
        dst = destination(src, root, out_dir)
        if not overwrite:
            wanted = dst
            dst = unique_destination(dst, reserved)
            if dst != wanted:
                reporter.summary.renamed += 1
        try:
            res = crop_file(src, dst, strategy, overwrite=overwrite, dry_run=reporter.dry_run)
            reporter.ok(src, dst, res.size_before, res.size_after)
        except FileExistsError:  # created by someone else after we checked
            reporter.problem("exists", src, f"target appeared meanwhile, use -w to overwrite: {dst}")
        except CropError as exc:
            reporter.problem("too_small", src, str(exc))
        except PermissionError as exc:
            reporter.problem("error", src, f"permission denied / write protected: {exc}")
        except UnidentifiedImageError:
            reporter.problem("error", src, "not a valid image (content is not a recognised image format)")
        except Exception as exc:  # corrupt/truncated files, unwritable formats, ...
            reporter.problem("error", src, f"{type(exc).__name__}: {exc}")
        reporter.advance(str(src))


def run_from_args(args: argparse.Namespace, parser: argparse.ArgumentParser,
                  strategy: Strategy, argv_text: str = "") -> int:
    if not (args.current or args.recursive or args.masks):
        parser.error("nothing to process: give -C (current folder), -R (recursive) or a file mask")
    root = Path.cwd()
    out_dir = Path(args.out) if args.out else None
    files = discover(root, args.masks, args.recursive, args.cropped,
                     exclude_dirs=[out_dir] if out_dir else [])
    if not files:
        print("No matching image files found.")
        return 0

    reporter = Reporter(len(files), Path(args.log), verbose=args.verbose,
                        dry_run=args.dry_run, argv_text=argv_text)
    t0 = time.monotonic()
    try:
        process_all(files, root, strategy, out_dir, args.overwrite, reporter)
    finally:
        reporter.finish()
    s = reporter.summary
    s.elapsed = time.monotonic() - t0

    verb = "would be cropped" if args.dry_run else "cropped"
    parts = [f"{s.cropped} {verb}"]
    if s.renamed:
        parts.append(f"{s.renamed} saved with a _001-style suffix because the target existed")
    if s.exists:
        parts.append(f"{s.exists} skipped (target exists)")
    if s.too_small:
        parts.append(f"{s.too_small} skipped (crop too large)")
    if s.errors:
        parts.append(f"{s.errors} failed")
    print(f"Done in {s.elapsed:.1f}s: " + ", ".join(parts) + ".")
    if s.problem_count and not args.dry_run:
        print(f"Details in {Path(args.log).resolve()}")
    return 1 if s.problem_count else 0
