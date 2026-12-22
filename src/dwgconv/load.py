import os
import re
import tempfile
from pathlib import Path

import ezdxf
from ezdxf import recover
from ezdxf.addons import odafc
from ezdxf.lldxf.validator import dwg_version

from .region import explode_regions


def decode_byte_escapes(raw):
    """Turn \\U+00XX (XX >= 80) in DXF bytes back into the raw byte XX.

    Some ODA builds (seen on Windows, 25.12) write text of pre-2007 files as escapes holding the
    code-page byte (Greek "Α" in ANSI_1253 is \\U+00C1) instead of the byte itself, and ezdxf then
    shows the escape or decodes it as Latin-1. As raw bytes ezdxf decodes them with the file's code page.
    shortcut: a genuine Latin-1 escape such as \\U+00E9 in a non-Latin-1 file is changed too; rare, no fix planned.
    """
    return re.sub(rb"\\U\+00([89A-Fa-f][0-9A-Fa-f])", lambda m: bytes([int(m[1], 16)]), raw)


def read_dwg(path):
    """DWG -> DXF with ODA File Converter in a temp folder, then read with recover."""
    version = dwg_version(str(path))
    if version is None:
        raise ValueError("Unknown or unsupported DWG version.")
    with tempfile.TemporaryDirectory(prefix="dwgconv_") as tmp:
        out = Path(tmp) / "drawing.dxf"
        odafc.convert(path, out, version=version, audit=False)  # same version as the source, like odafc.readfile
        if version < "AC1021":  # R2007+ DXF is UTF-8 and needs no repair
            out.write_bytes(decode_byte_escapes(out.read_bytes()))
        return recover.readfile(out)[0]


def newest_oda(root):
    """Newest <root>/ODAFileConverter <version>/ODAFileConverter.exe, or None.

    ezdxf only looks in an unversioned folder, but the ODA installer puts the version in its name.
    """
    exes = Path(root).glob("ODAFileConverter*/ODAFileConverter.exe")
    return max(exes, key=lambda p: [int(n) for n in re.findall(r"\d+", p.parent.name)], default=None)


def load(path):
    """Open a DXF (repairing damage with recover) or a DWG (converted by ODA File Converter)."""
    doc = _read(path)
    explode_regions(doc, path)  # REGION shapes (ACIS) are not drawn by ezdxf, so turn them into lines and arcs
    return doc


def _read(path):
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".dxf":
        doc, _auditor = recover.readfile(path)
        return doc
    if ext == ".dwg":
        if os.name == "nt" and not odafc.is_installed():
            exe = newest_oda(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "ODA")
            if exe:
                ezdxf.options.set("odafc-addon", "win_exec_path", str(exe))
        if not odafc.is_installed():
            raise RuntimeError("DWG needs ODA File Converter (https://www.opendesign.com/guestfiles/oda_file_converter); it was not found")
        return read_dwg(path)
    raise ValueError(f"unsupported input: {path.name}")
