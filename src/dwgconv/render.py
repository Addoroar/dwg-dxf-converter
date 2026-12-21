import io

from ezdxf.addons.drawing import Frontend, RenderContext, layout, pymupdf, svg
from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration
from PIL import Image


def _draw(backend, doc):
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE)  # white also flips white lines to black
    Frontend(RenderContext(doc), backend, config=cfg).draw_layout(doc.modelspace())
    return layout.Page(0, 0, layout.Units.mm, margins=layout.Margins.all(0))  # 0 = fit to content


def to_svg(doc):
    """Render the modelspace to an SVG string, page sized to the drawing."""
    backend = svg.SVGBackend()
    return backend.get_string(_draw(backend, doc))


def to_raster(doc, fmt="png", dpi=96):
    """Render the modelspace to PNG or JPG bytes."""
    backend = pymupdf.PyMuPdfBackend()
    png = backend.get_pixmap_bytes(_draw(backend, doc), fmt="png", dpi=dpi)
    if fmt == "png":
        return png
    out = io.BytesIO()
    Image.open(io.BytesIO(png)).convert("RGB").save(out, "JPEG", quality=90)  # JPEG has no alpha
    return out.getvalue()
