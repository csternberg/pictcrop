"""Command line entry point: dispatches to crop utilities.

``pictcrop [edge] ...`` is the edge crop. Future utilities (e.g. crop by
coordinates) register themselves in COMMANDS and reuse the shared batch layer.
"""
from __future__ import annotations

import re
import sys
from typing import List, Optional

from . import box, edge

COMMANDS = {"edge": edge.main, "box": box.main}
DEFAULT_COMMAND = "edge"

_SHORT = re.compile(r"^-([A-Za-z])(?=$|-?\d)")
_LONG = re.compile(r"^(--[A-Za-z-]+)(=.*)?$")


def normalize(argv: List[str]) -> List[str]:
    """Make option letters case-insensitive (-X -> -x, --Cropped -> --cropped)."""
    out = []
    for tok in argv:
        m = _LONG.match(tok)
        if m:
            tok = m.group(1).lower() + (m.group(2) or "")
        else:
            tok = _SHORT.sub(lambda mm: "-" + mm.group(1).lower(), tok)
        out.append(tok)
    return out


def main(argv: Optional[List[str]] = None) -> int:
    argv = normalize(list(sys.argv[1:] if argv is None else argv))
    command = DEFAULT_COMMAND
    if argv and argv[0].lower() in COMMANDS:
        command = argv.pop(0).lower()
    try:
        return COMMANDS[command](argv)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
