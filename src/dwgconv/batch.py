"""Conversion pipeline shared by the CLI and the GUI: find inputs, plan outputs, convert in parallel."""
import glob
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from .load import load
from .render import to_raster, to_svg, unmatched_patterns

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


def plan_jobs(paths, fmt, output=None, out_dir=None):
    """Pair each input with its output file; refuses two inputs that would write the same file."""
    jobs = [(src, output or (out_dir or src.parent) / (src.stem + "." + fmt)) for src in paths]
    outs = [o for _, o in jobs]
    if len(set(outs)) < len(outs):  # e.g. a.dwg + a.dxf, or same name in two subfolders with --out-dir
        raise ValueError("two inputs would write the same output file; convert them separately")
    return jobs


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


def run(jobs, fmt, workers, opts, cancelled=lambda: False):
    """Convert (src, out) pairs; yields (src, out, error) as each finishes.

    Once cancelled() is true no new file is started; files already running still finish, but are not yielded.
    """
    if workers == 1 or len(jobs) == 1:
        for src, out in jobs:
            if cancelled():
                return
            yield src, out, convert(src, fmt, out, opts)
        return
    # workers are recycled every 20 files so memory held by the renderer cannot pile up
    with ProcessPoolExecutor(workers, max_tasks_per_child=20) as pool:
        futures = {pool.submit(convert, src, fmt, out, opts): (src, out) for src, out in jobs}
        for fut in as_completed(futures):
            if cancelled():
                pool.shutdown(wait=False, cancel_futures=True)  # drops the queue; leaving the block waits for running files
                return
            src, out = futures[fut]
            try:
                yield src, out, fut.result()
            except Exception as e:  # a worker that died (e.g. out of memory)
                yield src, out, f"worker failed: {e}"
