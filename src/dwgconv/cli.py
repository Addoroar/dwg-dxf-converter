import os
import sys
from collections import Counter
from enum import Enum
from pathlib import Path
from typing import Annotated, Optional

import typer

from . import __version__
from .batch import FORMATS, expand, plan_jobs, run
from .load import load
from .render import BACKGROUNDS, pick_layout

Format = Enum("Format", {f: f for f in FORMATS}, type=str)
Background = Enum("Background", {b: b for b in BACKGROUNDS}, type=str)

app = typer.Typer(add_completion=False, context_settings={"help_option_names": ["-h", "--help"]})


def names(text):
    return [n.strip() for n in text.split(",") if n.strip()] if text else None


def version(show: bool):
    if show:
        typer.echo(__version__)
        raise typer.Exit()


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


@app.command(help="Convert DWG/DXF drawings to PNG, JPG or SVG.")
def main(
    inputs: Annotated[list[str], typer.Argument(metavar="INPUT", help="Files, globs or folders (folders are searched recursively).")],
    format: Annotated[Optional[Format], typer.Option("--format", "-f", help="Output format (default: from -o, else png).", rich_help_panel="Output")] = None,
    output: Annotated[Optional[Path], typer.Option("--output", "-o", help="Output file (single input only).", rich_help_panel="Output", metavar="FILE")] = None,
    out_dir: Annotated[Optional[Path], typer.Option("--out-dir", "-d", help="Output folder (default: next to each input).", rich_help_panel="Output", metavar="DIR")] = None,
    width: Annotated[Optional[int], typer.Option("--width", "-w", min=1, help="PNG/JPG long side in pixels (default: 2000).", rich_help_panel="Output", metavar="PIXELS")] = None,
    dpi: Annotated[Optional[int], typer.Option("--dpi", min=1, help="PNG/JPG resolution in dots per inch, instead of --width.", rich_help_panel="Output", metavar="DPI")] = None,
    background: Annotated[Background, typer.Option("--background", "-b", help="Background (transparent needs png or svg).", rich_help_panel="Output")] = Background.white,
    monochrome: Annotated[bool, typer.Option("--monochrome", help="Draw everything in one colour, like a print (black, or white on a black background).", rich_help_panel="Output")] = False,
    layout: Annotated[Optional[str], typer.Option("--layout", "-l", help="Layout to export: a name, or 'paper' for the first paper layout with content (default: Model).", rich_help_panel="Layouts and layers", metavar="NAME")] = None,
    list_layouts: Annotated[bool, typer.Option("--list-layouts", help="Show each file's layouts and exit.", rich_help_panel="Information")] = False,
    layers: Annotated[Optional[str], typer.Option("--layers", help="Draw only these layers (comma separated, * and ? allowed, case-insensitive; also shows layers switched off in the file).", rich_help_panel="Layouts and layers", metavar="NAMES")] = None,
    hide_layers: Annotated[Optional[str], typer.Option("--hide-layers", help="Do not draw these layers (same pattern rules; applied after --layers).", rich_help_panel="Layouts and layers", metavar="NAMES")] = None,
    list_layers: Annotated[bool, typer.Option("--list-layers", help="Show each file's layers with entity counts and exit.", rich_help_panel="Information")] = False,
    jobs: Annotated[int, typer.Option("--jobs", "-j", min=1, help="Files converted in parallel.", rich_help_panel="Performance", metavar="N")] = min(4, os.cpu_count() or 1),
    _version: Annotated[bool, typer.Option("--version", callback=version, is_eager=True, help="Show the version and exit.")] = False,
):
    paths = expand(inputs)
    if not paths:
        raise typer.BadParameter("no .dwg or .dxf files found", param_hint="INPUT")
    if list_layouts or list_layers:
        raise typer.Exit(show_info(paths, list_layouts, list_layers, layout))
    if output and (len(paths) > 1 or out_dir):
        raise typer.BadParameter("-o works with exactly one input and cannot be combined with --out-dir")
    if width and dpi:
        raise typer.BadParameter("--width and --dpi cannot be used together")

    fmt = format.value if format else (output.suffix.lstrip(".").lower().replace("jpeg", "jpg") if output else "png")
    if fmt not in FORMATS:
        raise typer.BadParameter(f"unsupported output format: {fmt}")
    if fmt == "jpg" and background.value == "transparent":
        raise typer.BadParameter("JPG cannot be transparent; use png or svg")
    try:
        todo = plan_jobs(paths, fmt, output, out_dir)
    except ValueError as e:
        raise typer.BadParameter(str(e))
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)

    opts = {"width": width or 2000, "dpi": dpi, "background": background.value, "monochrome": monochrome, "layout": layout,
            "layers": names(layers), "hide_layers": names(hide_layers)}
    failed = 0
    for src, out, err in run(todo, fmt, jobs, opts):
        if err:
            failed += 1
            typer.echo(f"dwgconv: {src}: {err}", err=True)
        else:
            typer.echo(out)
    if len(todo) > 1:
        typer.echo(f"dwgconv: {len(todo) - failed} converted, {failed} failed", err=True)
    raise typer.Exit(1 if failed else 0)


if __name__ == "__main__":
    app()
