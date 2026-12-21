import argparse
import glob
import os
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import Counter
from pathlib import Path

from . import __version__
from .load import load
from .render import BACKGROUNDS, pick_layout, to_raster, to_svg, unmatched_patterns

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


def names(text):
    return [n.strip() for n in text.split(",") if n.strip()]


def convert(path, fmt, out, opts):
    """Convert one file; returns an error message or None (never raises, so a batch keeps going)."""
    try:
        doc = load(path)
        for pat in unmatched_patterns(doc, (opts["layers"] or []) + (opts["hide_layers"] or [])):
            print(f"dwgconv: {path}: warning: no layer matches {pat!r}", file=sys.stderr)
        if fmt == "svg":
            data = to_svg(doc, **{k: v for k, v in opts.items() if k not in ("width", "dpi")}).encode()
        else:
            data = to_raster(doc, fmt, **opts)
        out.write_bytes(data)
    except Exception as e:
        return str(e)


def run(jobs, fmt, workers, opts):
    """Convert (src, out) pairs; yields (src, out, error) as each finishes."""
    if workers == 1 or len(jobs) == 1:
        for src, out in jobs:
            yield src, out, convert(src, fmt, out, opts)
        return
    # workers are recycled every 20 files so memory held by the renderer cannot pile up
    with ProcessPoolExecutor(workers, max_tasks_per_child=20) as pool:
        futures = {pool.submit(convert, src, fmt, out, opts): (src, out) for src, out in jobs}
        for fut in as_completed(futures):
            src, out = futures[fut]
            try:
                yield src, out, fut.result()
            except Exception as e:  # a worker that died (e.g. out of memory)
                yield src, out, f"worker failed: {e}"


def show_info(paths, layouts, layers, layout_name):
    failed = 0
    for src in paths:
        try:
            doc = load(src)
            print(src)
            if layouts:
                for name in doc.layouts.names_in_taborder():
                    lay = doc.layouts.get(name)
                    size = "" if lay.is_modelspace else f"  {lay.dxf.paper_width:g}x{lay.dxf.paper_height:g} mm"
                    print(f"  {name}: {len(lay)} entities{size}")
            if layers:
                lay = pick_layout(doc, layout_name)
                used = Counter(e.dxf.layer for e in lay)
                print(f"  layers in {lay.name}:")
                for layer in doc.layers:
                    state = " (off)" if not layer.is_on() else " (frozen)" if layer.is_frozen() else ""
                    print(f"    {layer.dxf.name}: {used[layer.dxf.name]} entities{state}")
        except Exception as e:
            failed += 1
            print(f"dwgconv: {src}: {e}", file=sys.stderr)
    return 1 if failed else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="dwgconv", description="Convert DWG/DXF to PNG, JPG or SVG")
    p.add_argument("inputs", nargs="+", metavar="input", help="files, globs or folders (folders are searched recursively)")
    p.add_argument("-f", "--format", choices=FORMATS, help="output format (default: from -o, else png)")
    p.add_argument("-o", "--output", type=Path, help="output file (single input only)")
    p.add_argument("-d", "--out-dir", type=Path, help="output folder (default: next to each input)")
    size = p.add_mutually_exclusive_group()
    size.add_argument("-w", "--width", type=int, default=2000, help="PNG/JPG long side in pixels (default: %(default)s)")
    size.add_argument("--dpi", type=int, help="PNG/JPG resolution in dots per inch, instead of --width")
    p.add_argument("-b", "--background", choices=BACKGROUNDS, default="white", help="background (default: %(default)s; transparent needs png or svg)")
    p.add_argument("-l", "--layout", help="layout to export: a name, or 'paper' for the first paper layout with content (default: Model)")
    p.add_argument("--list-layouts", action="store_true", help="show each file's layouts and exit")
    p.add_argument("--layers", type=names, help="draw only these layers (comma separated, * and ? allowed, case-insensitive; also shows layers switched off in the file)")
    p.add_argument("--hide-layers", type=names, help="do not draw these layers (same pattern rules; applied after --layers)")
    p.add_argument("--list-layers", action="store_true", help="show each file's layers with entity counts and exit")
    p.add_argument("-j", "--jobs", type=int, default=min(4, os.cpu_count() or 1), help="files converted in parallel (default: %(default)s)")
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args(argv)

    paths = expand(a.inputs)
    if not paths:
        p.error("no .dwg or .dxf files found")
    if a.list_layouts or a.list_layers:
        return show_info(paths, a.list_layouts, a.list_layers, a.layout)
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

    if a.jobs < 1:
        p.error("--jobs must be at least 1")
    if a.width < 1 or (a.dpi is not None and a.dpi < 1):
        p.error("--width and --dpi must be at least 1")
    if fmt == "jpg" and a.background == "transparent":
        p.error("JPG cannot be transparent; use png or svg")
    opts = {"width": a.width, "dpi": a.dpi, "background": a.background, "layout": a.layout, "layers": a.layers, "hide_layers": a.hide_layers}
    failed = 0
    for src, out, err in run(jobs, fmt, a.jobs, opts):
        if err:
            failed += 1
            print(f"dwgconv: {src}: {err}", file=sys.stderr)
        else:
            print(out)
    if len(jobs) > 1:
        print(f"dwgconv: {len(jobs) - failed} converted, {failed} failed", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
