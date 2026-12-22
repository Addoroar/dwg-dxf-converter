# dwgconv

Converts DWG and DXF drawings to PNG, JPG or SVG. You can run it from the command line on one file or on a whole folder, or use the small window, which shows a preview of each drawing before you convert.

It is written in Python and draws with ezdxf and PyMuPDF. It does not use matplotlib, which keeps it quick and light on memory: a folder of six typical drawings converts in under four seconds.

## Install

You need Python 3.11 or newer. On Linux:

```
python3 -m venv .venv
source .venv/bin/activate
pip install ".[gui]"
```

On Windows, in PowerShell:

```
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install ".[gui]"
```

Leave out `[gui]` if you only want the command line. The window needs PySide6, which takes about 700 MB once installed. If you want to work on the code, use `pip install -e ".[gui,dev]"` instead.

DXF files work straight away. DWG files need one more program, described next.

## DWG files

DWG is a closed format, so dwgconv hands those files to the free ODA File Converter, which turns them into DXF first. Download it from https://www.opendesign.com/guestfiles/oda_file_converter. DWG files take a second or two longer than DXF files for that reason.

On Windows, run the installer and you are done. dwgconv looks in `C:\Program Files\ODA\` and uses the newest `ODAFileConverter` folder it finds there, so the version number in the folder name does not matter. If `ODAFileConverter` is on your PATH, that copy is used instead.

On Linux, install the `.deb` with `sudo apt install ./ODAFileConverter_*.deb`. ODA is a graphical program and opens a window while it works, unless xvfb is installed (`sudo apt install xvfb`), in which case dwgconv runs it out of sight. On a server with no display it will not run at all without xvfb.

## Fonts on Linux

Drawings usually ask for Arial or Times New Roman. If those are missing, dwgconv uses Liberation or DejaVu fonts instead, and Greek text comes out right. Install them if your system lacks them (`sudo apt install fonts-liberation fonts-dejavu`). On Windows nothing is substituted.

## Command line

```
dwgconv drawing.dwg                  # writes drawing.png next to it
dwgconv drawing.dxf -f svg           # SVG instead
dwgconv drawing.dwg -f jpg -o out.jpg
dwgconv drawings/ -d exports/        # every .dwg and .dxf below the folder
dwgconv "*.dxf" -f png -w 3000       # globs work, quote them
```

A folder is searched recursively. The output goes next to each input unless you give `-d`. If two inputs would write the same file, say `a.dwg` and `a.dxf`, nothing is converted and you are told why. A file that fails is reported and the others carry on; the exit code is 1 if anything failed. The paths of the written files go to stdout and the summary line goes to stderr, so the output is easy to pipe.

Size and look:

- `-w` / `--width` sets the long side of PNG and JPG in pixels (default 2000, at most 16000). `--dpi` sets the resolution instead.
- `-b` / `--background` is `white` (the default), `black` or `transparent`. Transparent works for PNG and SVG, not JPG.
- `--monochrome` draws everything in one colour, like a print: black on white, or white on black.

What to draw:

- `--list-layouts` and `--list-layers` show what is in each file and exit.
- `-l` / `--layout` picks a layout by name. `paper` means the first paper layout that has content. The default is the model space.
- `--layers` draws only those layers, `--hide-layers` leaves some out. Both take comma separated names, and `*` and `?` work as wildcards. `--hide-layers "Template,DIM*"` is a typical use.

`-j` sets how many files are converted at once (default 4 or the number of cores, whichever is lower). Each worker needs roughly 100 to 150 MB, so be careful with it on big drawings.

`dwgconv --help` has the full list.

## The window

```
dwgconv-gui
```

Add files or a folder on the left. Click a drawing to see it in the middle; the scroll wheel zooms, dragging pans, and a double click fits it to the window. The preview follows the options on the right, so it shows what the converted file will look like. Convert runs in the background with a progress bar, and the same button turns into Cancel while it works. Cancel lets the files already started finish.

## A few things worth knowing

- Colours that match the page are flipped so they stay visible: a white line on a white page is drawn black, a black one on a black page is drawn white. White fills and images are left alone, because CAD files often use a white fill to hide what lies under it. This does not apply to transparent backgrounds. `--monochrome` is the way to go if a drawing is mostly pale colours.
- Profile outlines are often stored as ACIS REGION entities, which most renderers skip. dwgconv rebuilds them from their edges and draws them as lines and arcs.
- Some versions of ODA (25.12 on Windows, for one) write Greek text as escape codes such as `\U+00C1` when they convert a DWG. dwgconv turns those back into the right letters.

## What it does not do yet

- 3DSOLID, BODY and SURFACE entities are not drawn. A spline edge on a REGION is drawn as a straight line, with a warning.
- Bold and italic text set with font codes inside MTEXT comes out in the regular weight.
- SHX fonts are approximated. Text in a TrueType font that is not installed falls back to DejaVu Sans and may be spaced a little unevenly.
- A paper layout whose viewports look at nothing is reported as having nothing to draw instead of producing an empty image.

## Development

```
pip install -e ".[gui,dev]"
pytest
```

The window tests run without a display. The test that builds a real DWG skips itself when ODA is not installed.

To build the Windows programs, run `packaging\build.ps1` in PowerShell with the venv active. It uses PyInstaller and leaves `dist\dwgconv\` holding `dwgconv.exe` (command line) and `dwgconv-gui.exe` (window). The folder is about 400 MB and needs no Python. ODA File Converter still has to be installed on the machine that converts DWG files.

The code is in `src/dwgconv/`: `load.py` reads DXF and DWG, `region.py` rebuilds REGION shapes, `render.py` draws to SVG, PNG and JPG, `batch.py` finds the inputs and converts them in parallel, `cli.py` and `gui.py` are the two front ends, and `fonts.py` holds the font stand-ins. `ROADMAP.md` lists what is done and what is planned.

## License

Copyright (C) 2026 Tilemachos Kostoulis

dwgconv is free software, released under the GNU Affero General Public License, version 3 or later. The full text is in `LICENSE`.

In practice: you can use it and change it, at work too. If you give the program to someone else, the Windows exe included, you have to give them the source as well, under the same license. PyMuPDF, which does the drawing, is under the same license. Its authors also sell a commercial license for people who need different terms.
