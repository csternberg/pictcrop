"""Box crop: keep a rectangle given by pixel coordinates, remove the rest."""
from __future__ import annotations

import argparse
import re
from typing import List, Tuple

from .batch import add_common_arguments, run_from_args
from .core import Box, CropError, Strategy

DESCRIPTION = """\
Keep a rectangle of each image, given in pixel coordinates (origin = top-left
corner of the image as displayed, after EXIF rotation). The result keeps the
same format and is saved as <name>_cropped.<ext>.

Give the rectangle in ONE of three ways:
  --box L,T,R,B            left, top, right, bottom edges (right/bottom exclusive)
  --at X,Y --size W,H      top-left corner plus width and height (W may also be WxH)
  --dbox X,DX,Y,DY         same as --at X,Y --size DX,DY (x, width, y, height)

Examples:
  pictcrop box -C --box 100,50,900,650
  pictcrop box Hawaii2015*.jpg --at 100,50 --size 800x600 -o out
  pictcrop box -C --dbox 100,800,50,600        (identical to the previous line)
"""


def box_strategy(left: int, top: int, right: int, bottom: int, clamp: bool = False) -> Strategy:
    def strategy(width: int, height: int) -> Box:
        l, t, r, b = left, top, right, bottom
        if clamp:
            l, t, r, b = min(l, width), min(t, height), min(r, width), min(b, height)
        if r > width or b > height:
            raise CropError(
                f"box {left},{top},{right},{bottom} extends outside the {width}x{height} image "
                f"(use --clamp to cut it to the image)"
            )
        if r <= l or b <= t:
            raise CropError(
                f"box {left},{top},{right},{bottom} leaves nothing of the {width}x{height} image"
            )
        return (l, t, r, b)

    return strategy


def _numbers(text: str, count: int, name: str, parser: argparse.ArgumentParser) -> List[int]:
    parts = [p for p in re.split(r"[,\sxX]+", text.strip()) if p]
    if len(parts) != count or not all(p.isdigit() for p in parts):
        parser.error(f"{name} needs {count} non-negative whole numbers, got '{text}'")
    return [int(p) for p in parts]


def parse_rectangle(args, parser: argparse.ArgumentParser) -> Tuple[int, int, int, int]:
    if sum(bool(v) for v in (args.box, args.dbox, args.at or args.size)) > 1:
        parser.error("use only one of --box, --dbox, or --at together with --size")
    if args.box:
        left, top, right, bottom = _numbers(args.box, 4, "--box", parser)
    elif args.dbox:
        left, w, top, h = _numbers(args.dbox, 4, "--dbox", parser)
        right, bottom = left + w, top + h
    elif args.at and args.size:
        left, top = _numbers(args.at, 2, "--at", parser)
        w, h = _numbers(args.size, 2, "--size", parser)
        right, bottom = left + w, top + h
    else:
        parser.error("give the rectangle with --box L,T,R,B, --dbox X,DX,Y,DY or --at X,Y --size W,H")
    if right <= left or bottom <= top:
        parser.error("the rectangle is empty: right must exceed left and bottom must exceed top")
    return left, top, right, bottom


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pictcrop box", description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Option letters are case-insensitive (-C = -c).",
    )
    p.add_argument("-b", "--box", metavar="L,T,R,B", help="rectangle to keep, as edges")
    p.add_argument("--dbox", metavar="X,DX,Y,DY",
                   help="rectangle to keep as x, width, y, height (same as --at X,Y --size DX,DY)")
    p.add_argument("--at", metavar="X,Y", help="top-left corner of the rectangle to keep")
    p.add_argument("--size", metavar="W,H", help="width and height of the rectangle to keep")
    p.add_argument("--clamp", action="store_true",
                   help="cut the rectangle to each image instead of skipping images it doesn't fit")
    add_common_arguments(p)
    return p


def main(argv: List[str]) -> int:
    parser = build_parser()
    args = parser.parse_intermixed_args(argv)
    left, top, right, bottom = parse_rectangle(args, parser)
    return run_from_args(args, parser, box_strategy(left, top, right, bottom, args.clamp),
                         argv_text="box " + " ".join(argv))
