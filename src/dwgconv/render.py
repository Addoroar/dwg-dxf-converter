import io

import pymupdf as fitz
from ezdxf.addons.drawing import Frontend, RenderContext, layout, pymupdf, svg
from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration
from PIL import Image

# white/black also recolour lines that would vanish on that ground; OFF leaves it transparent
BACKGROUNDS = {"white": BackgroundPolicy.WHITE, "black": BackgroundPolicy.BLACK, "transparent": BackgroundPolicy.OFF}
MAX_WIDTH = 16000  # a 16000 x 11000 RGB pixmap is already ~0.5 GB


def pick_layout(doc, name=None):
    """Model space by default; `paper` = first paper layout that has content; else a layout by name."""
    if name is None or name.lower() == "model":
        return doc.modelspace()
    if name.lower() == "paper":
        for n in doc.layouts.names_in_taborder():
            if n != "Model" and len(doc.layouts.get(n)):
                return doc.layouts.get(n)
        raise ValueError("no paper layout with content")
    names = doc.layouts.names_in_taborder()
    match = next((n for n in names if n.lower() == name.lower()), None)  # names are case-insensitive in CAD
    if match is None:
        raise ValueError(f"no layout named {name!r}; available: {', '.join(names)}")
    return doc.layouts.get(match)


def _draw(backend, doc, background, layout_name):
    lay = pick_layout(doc, layout_name)
    if len(lay) == 0:
        raise ValueError(f"layout {lay.name!r} is empty")
    cfg = Configuration(background_policy=BACKGROUNDS[background])
    Frontend(RenderContext(doc), backend, config=cfg).draw_layout(lay)
    if not backend.player().bbox().has_data:  # e.g. viewports that look at empty space
        raise ValueError(f"layout {lay.name!r} has nothing visible to draw")
    if lay.is_modelspace:
        return layout.Page(0, 0, layout.Units.mm, margins=layout.Margins.all(0))  # 0 = fit to content
    return layout.Page.from_dxf_layout(lay)  # the sheet size set in the drawing


def to_svg(doc, background="white", layout=None):
    """Render the modelspace to an SVG string, page sized to the drawing."""
    backend = svg.SVGBackend()
    return backend.get_string(_draw(backend, doc, background, layout))


def to_raster(doc, fmt="png", width=2000, dpi=None, background="white", layout=None):
    """Render the modelspace to PNG or JPG bytes.

    The long side is `width` pixels, unless `dpi` is given, which wins.
    """
    if fmt == "jpg" and background == "transparent":
        raise ValueError("JPG cannot be transparent; use png or svg")
    backend = pymupdf.PyMuPdfBackend()
    replay = backend.get_replay(_draw(backend, doc, background, layout))
    rect = replay.page.rect  # in points (1/72 inch)
    scale = dpi / 72 if dpi else width / max(rect.width, rect.height)
    long_side = max(rect.width, rect.height) * scale
    if not 1 <= long_side <= MAX_WIDTH:
        raise ValueError(f"output would be {long_side:.0f} px on the long side; allowed: 1 to {MAX_WIDTH}")
    pix = replay.page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=background == "transparent")
    png = pix.tobytes("png")
    if fmt == "png":
        return png
    out = io.BytesIO()
    Image.open(io.BytesIO(png)).convert("RGB").save(out, "JPEG", quality=90)  # JPEG has no alpha
    return out.getvalue()
