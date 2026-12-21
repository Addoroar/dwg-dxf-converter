from pathlib import Path

from ezdxf import recover


def load(path):
    """Open a DXF file; recover() repairs damaged files instead of failing."""
    path = Path(path)
    if path.suffix.lower() != ".dxf":
        raise ValueError(f"unsupported input: {path.name}")
    doc, _auditor = recover.readfile(path)
    return doc
