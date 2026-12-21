import argparse
import sys
from pathlib import Path

from . import __version__
from .load import load
from .render import to_raster, to_svg

FORMATS = ("png", "jpg", "svg")


def main(argv=None):
    p = argparse.ArgumentParser(prog="dwgconv", description="Convert DWG/DXF to PNG, JPG or SVG")
    p.add_argument("input", type=Path)
    p.add_argument("-f", "--format", choices=FORMATS, help="output format (default: from -o, else png)")
    p.add_argument("-o", "--output", type=Path, help="output file (default: next to the input)")
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args(argv)

    fmt = a.format or (a.output.suffix.lstrip(".").lower().replace("jpeg", "jpg") if a.output else "png")
    if fmt not in FORMATS:
        p.error(f"unsupported output format: {fmt}")
    out = a.output or a.input.with_suffix("." + fmt)

    try:
        doc = load(a.input)
        data = to_svg(doc).encode() if fmt == "svg" else to_raster(doc, fmt)
        out.write_bytes(data)
    except Exception as e:  # report one line, not a traceback
        print(f"dwgconv: {a.input}: {e}", file=sys.stderr)
        return 1
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
