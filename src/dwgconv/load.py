import os
import re
from pathlib import Path

import ezdxf
from ezdxf import recover
from ezdxf.addons import odafc


def newest_oda(root):
    """Newest <root>/ODAFileConverter <version>/ODAFileConverter.exe, or None.

    ezdxf only looks in an unversioned folder, but the ODA installer puts the version in its name.
    """
    exes = Path(root).glob("ODAFileConverter*/ODAFileConverter.exe")
    return max(exes, key=lambda p: [int(n) for n in re.findall(r"\d+", p.parent.name)], default=None)


def load(path):
    """Open a DXF (repairing damage with recover) or a DWG (converted by ODA File Converter)."""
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
        return odafc.readfile(path)
    raise ValueError(f"unsupported input: {path.name}")
