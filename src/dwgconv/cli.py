import argparse
import glob
import sys
from pathlib import Path

from . import __version__
from .load import load
from .render import to_raster, to_svg

FORMATS = ("png", "jpg", "svg")
INPUT_EXTS = {".dwg", ".dxf"}


def expand(patterns):
    """Turn files, globs and folders into a sorted list of unique DWG/DXF paths."""
    found = set()
    for pat in patterns:
        p = Path(pat)
        if p.is_dir():  # folders are scanned recursively
            found.update(f for f in p.rglob("*") if f.suffix.lower() in INPUT_EXTS)
        elif glob.has_magic(pat):  # Windows shells do not expand globs themselves
            found.update(Path(f) for f in glob.glob(pat, recursive=True) if Path(f).suffix.lower() in INPUT_EXTS)
        else:
            found.add(p)  # a plain path: a missing or unsupported file is reported per file
    return sorted(found)


def convert(path, fmt, out):
    doc = load(path)
    out.write_bytes(to_svg(doc).encode() if fmt == "svg" else to_raster(doc, fmt))


def main(argv=None):
    p = argparse.ArgumentParser(prog="dwgconv", description="Convert DWG/DXF to PNG, JPG or SVG")
    p.add_argument("inputs", nargs="+", metavar="input", help="files, globs or folders (folders are searched recursively)")
    p.add_argument("-f", "--format", choices=FORMATS, help="output format (default: from -o, else png)")
    p.add_argument("-o", "--output", type=Path, help="output file (single input only)")
    p.add_argument("-d", "--out-dir", type=Path, help="output folder (default: next to each input)")
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args(argv)

    paths = expand(a.inputs)
    if not paths:
        p.error("no .dwg or .dxf files found")
    if a.output and (len(paths) > 1 or a.out_dir):
        p.error("-o works with exactly one input and cannot be combined with --out-dir")

    fmt = a.format or (a.output.suffix.lstrip(".").lower().replace("jpeg", "jpg") if a.output else "png")
    if fmt not in FORMATS:
        p.error(f"unsupported output format: {fmt}")

    jobs = [(src, a.output or (a.out_dir or src.parent) / (src.stem + "." + fmt)) for src in paths]
    outs = [o for _, o in jobs]
    if len(set(outs)) < len(outs):  # e.g. a.dwg + a.dxf, or same name in two subfolders with --out-dir
        p.error("two inputs would write the same output file; convert them separately")
    if a.out_dir:
        a.out_dir.mkdir(parents=True, exist_ok=True)

    failed = 0
    for src, out in jobs:
        try:
            convert(src, fmt, out)
            print(out)
        except Exception as e:  # one bad file must not stop the batch
            failed += 1
            print(f"dwgconv: {src}: {e}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
