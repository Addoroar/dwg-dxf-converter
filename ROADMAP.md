# Roadmap

Stack: Python + ezdxf (render) + PyMuPDF (PNG/JPG). DWG is read through ODA File Converter. Targets: Linux and Windows.

Each item is meant to be one small commit.

## Phase 0: Skeleton
- [x] Project layout, pyproject, .gitignore, roadmap

## Phase 1: Single DXF to SVG/PNG/JPG
- [x] Load DXF (tolerant of damaged files)
- [x] Render to SVG
- [x] Render to PNG and JPG
- [x] Minimal CLI: `dwgconv in.dxf -f png -o out.png`

## Phase 2: DWG and batch
- [x] DWG input via ODA File Converter, clear error if missing
- [x] Multiple inputs: files, globs, folders, `--out-dir`
- [x] Parallel batch, per-file errors, summary, exit code

## Phase 3: Render options
- [x] `--dpi` / `--width`, `--background`
- [x] `--layout`, `--list-layouts`
- [x] `--layers` / `--hide-layers`, `--list-layers`
- [x] `--monochrome` (print style: one colour, for white-on-white shapes and plotting); also a checkbox in the window
- [x] Draw ACIS REGION shapes (profile outlines) as lines and arcs; ezdxf skips them
- [x] Test and fix against real sample files (fonts and Greek text; see notes below)

## Phase 3.5: CLI cleanup (before the GUI)
- [x] Move the conversion pipeline out of cli.py into batch.py, so the GUI can reuse it
- [x] Switch the CLI from argparse to Typer (same flags and behaviour, easier to read)

## Phase 4: GUI (PySide6)
- [x] Window: add files/folder, choose format and options, convert (`dwgconv-gui`)
- [x] Preview pane with zoom and pan (SVG, rendered on a worker thread)
- [x] Background conversion with progress bar and Cancel

## Phase 5: Distribution
- [x] README (install, ODA setup, usage)
- [x] Windows exe build (PyInstaller, built and checked on Windows)

## Known limitations
- Bold and italic variants from `\f` font codes in MTEXT render in the regular weight (ezdxf matches the "Regular" style first).
- SHX fonts are approximated by ezdxf's built-in shapes; text in an unknown TrueType font falls back to DejaVu Sans and may be spaced a little unevenly.
- Paper layouts whose viewports show no model content (as in some exported DXF sheets) are reported as having nothing to draw.
- Other ACIS solids (3DSOLID, BODY, SURFACE) are still not drawn. A REGION edge that is a spline is drawn as a straight chord, with a warning.
