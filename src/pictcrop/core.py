"""Core of pictcrop: crop one image file according to a *strategy*.

A strategy is any callable ``(width, height) -> (left, top, right, bottom)``
that returns an absolute crop box, or raises :class:`CropError` when the crop
is impossible for that image size. Everything else (EXIF rotation, format
preservation, safe writing) lives here, so new crop utilities only have to
supply a strategy.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Tuple

from PIL import Image
from PIL.JpegImagePlugin import get_sampling

try:  # optional HEIC/HEIF support
    import pillow_heif

    pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover - plugin not installed
    pass

# Local user files can legitimately be huge; don't refuse them as "bombs".
Image.MAX_IMAGE_PIXELS = None

Box = Tuple[int, int, int, int]
Strategy = Callable[[int, int], Box]


class CropError(Exception):
    """The requested crop cannot be applied to this image."""


@dataclass
class CropResult:
    size_before: Tuple[int, int]  # after EXIF rotation, i.e. as displayed
    size_after: Tuple[int, int]
    box: Box


_EXIF_ORIENTATION = 0x0112
_TRANSPOSE = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}
_MULTIFRAME_FORMATS = {"GIF", "WEBP", "PNG", "TIFF"}


def validate_box(box: Box, width: int, height: int) -> Box:
    left, top, right, bottom = box
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise CropError(
            f"crop box {box} is outside or empty for a {width}x{height} image"
        )
    return box


def crop_file(
    src: Path,
    dst: Path,
    strategy: Strategy,
    overwrite: bool = False,
    dry_run: bool = False,
) -> CropResult:
    """Crop ``src`` into ``dst`` keeping the image format.

    Raises FileExistsError, PermissionError, CropError,
    PIL.UnidentifiedImageError or OSError; the caller decides how to report.
    """
    src, dst = Path(src), Path(dst)
    if dst.exists():
        if not overwrite:
            raise FileExistsError(str(dst))
        if not os.access(dst, os.W_OK):
            raise PermissionError(f"target is write protected: {dst}")

    with Image.open(src) as img:
        fmt = img.format
        exif = img.getexif()
        try:
            orientation = int(exif.get(_EXIF_ORIENTATION, 1) or 1)
        except (TypeError, ValueError):
            orientation = 1
        width, height = img.size
        if orientation in (5, 6, 7, 8):
            width, height = height, width

        box = validate_box(strategy(width, height), width, height)
        result = CropResult((width, height), (box[2] - box[0], box[3] - box[1]), box)
        if dry_run:
            return result

        frames, durations = [], []
        n_frames = getattr(img, "n_frames", 1) if fmt in _MULTIFRAME_FORMATS else 1
        for i in range(n_frames):
            if n_frames > 1:
                img.seek(i)
                durations.append(img.info.get("duration"))
            frame = img.copy() if n_frames > 1 else img
            if orientation in _TRANSPOSE:
                frame = frame.transpose(_TRANSPOSE[orientation])
            frames.append(frame.crop(box))  # forces a full decode: catches corruption

        if orientation != 1 and _EXIF_ORIENTATION in exif:
            exif[_EXIF_ORIENTATION] = 1
        kwargs = _save_kwargs(img, fmt, exif, frames, durations)

    _write(frames, dst, fmt, kwargs)
    return result


def _save_kwargs(img, fmt, exif, frames, durations) -> dict:
    kwargs: dict = {}
    icc = img.info.get("icc_profile")
    dpi = img.info.get("dpi")
    if icc and fmt in ("JPEG", "PNG", "WEBP", "TIFF"):
        kwargs["icc_profile"] = icc
    if dpi and fmt in ("JPEG", "PNG", "TIFF", "BMP"):
        kwargs["dpi"] = dpi
    if len(exif) and fmt in ("JPEG", "PNG", "WEBP"):
        kwargs["exif"] = exif
    if fmt == "JPEG":
        kwargs["quality"] = 95
        sampling = get_sampling(img)
        if sampling != -1:
            kwargs["subsampling"] = sampling
    elif fmt == "WEBP":
        kwargs["quality"] = 95
    elif fmt == "TIFF" and img.info.get("compression"):
        kwargs["compression"] = img.info["compression"]
    if len(frames) > 1:
        kwargs["save_all"] = True
        kwargs["append_images"] = frames[1:]
        if any(d is not None for d in durations):
            kwargs["duration"] = [d or 0 for d in durations]
        if "loop" in img.info:
            kwargs["loop"] = img.info["loop"]
    return kwargs


def _write(frames, dst: Path, fmt: str, kwargs: dict) -> None:
    """Write to a temp file next to ``dst`` then move it into place."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".pictcrop-tmp")
    try:
        frames[0].save(tmp, format=fmt, **kwargs)
        os.replace(tmp, dst)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
