import io

import pymupdf as fitz
from ezdxf.addons.drawing import Frontend, RenderContext, layout, pymupdf, svg
from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration
from PIL import Image

# white/black also recolour lines that would vanish on that ground; OFF leaves it transparent
BACKGROUNDS = {"white": BackgroundPolicy.WHITE, "black": BackgroundPolicy.BLACK, "transparent": BackgroundPolicy.OFF}
MAX_WIDTH = 16000  # a 16000 x 11000 RGB pixmap is already ~0.5 GB


def _draw(backend, doc, background):
    cfg = Configuration(background_policy=BACKGROUNDS[background])
    Frontend(RenderContext(doc), backend, config=cfg).draw_layout(doc.modelspace())
    return layout.Page(0, 0, layout.Units.mm, margins=layout.Margins.all(0))  # 0 = fit to content


def to_svg(doc, background="white"):
    """Render the modelspace to an SVG string, page sized to the drawing."""
    backend = svg.SVGBackend()
    return backend.get_string(_draw(backend, doc, background))


def to_raster(doc, fmt="png", width=2000, dpi=None, background="white"):
    """Render the modelspace to PNG or JPG bytes.

    The long side is `width` pixels, unless `dpi` is given, which wins.
    """
    if fmt == "jpg" and background == "transparent":
        raise ValueError("JPG cannot be transparent; use png or svg")
    backend = pymupdf.PyMuPdfBackend()
    replay = backend.get_replay(_draw(backend, doc, background))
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
