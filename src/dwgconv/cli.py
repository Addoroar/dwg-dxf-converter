import argparse

from . import __version__


def main(argv=None):
    p = argparse.ArgumentParser(prog="dwgconv", description="Convert DWG/DXF to PNG, JPG or SVG")
    p.add_argument("--version", action="version", version=__version__)
    p.parse_args(argv)
