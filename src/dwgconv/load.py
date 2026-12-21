from pathlib import Path

from ezdxf import recover
from ezdxf.addons import odafc


def load(path):
    """Open a DXF (repairing damage with recover) or a DWG (converted by ODA File Converter)."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".dxf":
        doc, _auditor = recover.readfile(path)
        return doc
    if ext == ".dwg":
        if not odafc.is_installed():
            raise RuntimeError("DWG needs ODA File Converter (https://www.opendesign.com/guestfiles/oda_file_converter); it was not found")
        return odafc.readfile(path)
    raise ValueError(f"unsupported input: {path.name}")
