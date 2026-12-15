"""Edge crop: remove pixels from the left/right (-x) and top/bottom (-y)."""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from .batch import add_common_arguments, run_from_args
from .core import Box, CropError, Strategy

DESCRIPTION = """\
Remove pixels from the edges of images (the result keeps the same format and
is saved as <name>_cropped.<ext>).

  -x n   n > 0 removes n pixels from the LEFT,  n < 0 removes |n| from the RIGHT
  -y n   n > 0 removes n pixels from the TOP,   n < 0 removes |n| from the BOTTOM

Each option may be given twice (once positive, once negative). All offsets are
measured from the original image, e.g. remove 100 px from every side:
  pictcrop -C -x 100 -x -100 -y 100 -y -100
"""


def edge_strategy(left: int, right: int, top: int, bottom: int) -> Strategy:
    def strategy(width: int, height: int) -> Box:
        new_w, new_h = width - left - right, height - top - bottom
        if new_w < 1 or new_h < 1:
            raise CropError(
                f"cropping left={left} right={right} top={top} bottom={bottom} from a "
                f"{width}x{height} image would leave {new_w}x{new_h} px"
            )
        return (left, top, width - right, height - bottom)

    return strategy


def _split(values: Optional[List[int]], option: str, parser: argparse.ArgumentParser):
    """Turn the repeated values of -x / -y into (positive, negative-as-positive)."""
    pos = [v for v in values or [] if v > 0]
    neg = [-v for v in values or [] if v < 0]
    if len(pos) > 1 or len(neg) > 1:
        parser.error(f"{option} may be given at most once positive and once negative")
    return (pos[0] if pos else 0), (neg[0] if neg else 0)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pictcrop", description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Option letters are case-insensitive (-X = -x, -C = -c). "
               "To keep a rectangle given by coordinates, see: pictcrop box -h",
    )
    p.add_argument("-x", action="append", type=int, metavar="N", help="left (+) / right (-) crop")
    p.add_argument("-y", action="append", type=int, metavar="N", help="top (+) / bottom (-) crop")
    add_common_arguments(p)
    return p


def main(argv: List[str]) -> int:
    parser = build_parser()
    args = parser.parse_intermixed_args(argv)
    left, right = _split(args.x, "-x", parser)
    top, bottom = _split(args.y, "-y", parser)
    if not (left or right or top or bottom):
        parser.error("nothing to crop: give -x and/or -y with a non-zero value")
    return run_from_args(args, parser, edge_strategy(left, right, top, bottom),
                         argv_text=" ".join(argv))
