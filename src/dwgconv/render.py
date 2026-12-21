from ezdxf.addons.drawing import Frontend, RenderContext, layout, svg
from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration


def to_svg(doc):
    """Render the modelspace to an SVG string, page sized to the drawing."""
    backend = svg.SVGBackend()
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE)  # white also flips white lines to black
    Frontend(RenderContext(doc), backend, config=cfg).draw_layout(doc.modelspace())
    page = layout.Page(0, 0, layout.Units.mm, margins=layout.Margins.all(0))  # 0 = fit to content
    return backend.get_string(page)
