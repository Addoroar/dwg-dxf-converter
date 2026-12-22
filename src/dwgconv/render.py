import io
from fnmatch import fnmatchcase

import pymupdf as fitz
from ezdxf.addons.drawing import Frontend, RenderContext, layout, pymupdf, svg
from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
from PIL import Image

from .fonts import fall_back_to_sans, register_substitutes

# white/black also recolour lines that would vanish on that ground; OFF leaves it transparent
BACKGROUNDS = {"white": BackgroundPolicy.WHITE, "black": BackgroundPolicy.BLACK, "transparent": BackgroundPolicy.OFF}
register_substitutes()
fall_back_to_sans()
PAD = 0.01  # padding around model space, as a share of the long side, so edge strokes are not cut in half
MAX_WIDTH = 16000  # a 16000 x 11000 RGB pixmap is already ~0.5 GB


def _matches(name, patterns):
    return any(fnmatchcase(name.lower(), p.lower()) for p in patterns)  # case-insensitive, * and ? allowed


def unmatched_patterns(doc, patterns):
    """Patterns that match no layer of this drawing (so the caller can warn)."""
    names = [layer.dxf.name for layer in doc.layers]
    return [p for p in patterns or () if not any(_matches(n, [p]) for n in names)]


def _layer_filter(show, hide):
    """Layer override: `show` forces matching layers on and all others off; `hide` then switches layers off."""
    def override(layers):
        for lp in layers:
            if show:
                lp.is_visible = _matches(lp.layer, show)
            if hide and _matches(lp.layer, hide):
                lp.is_visible = False
    return override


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


CONTRAST_MIN = 1.05  # WCAG contrast ratio under which a colour counts as invisible on the page
FILLS = {"HATCH", "SOLID", "TRACE", "3DFACE", "MESH", "WIPEOUT", "MPOLYGON", "IMAGE"}  # white fills are often masks


def _luminance(colour):
    """Relative luminance (0 black .. 1 white) of '#RRGGBB[AA]'."""
    lin = [(c / 255 / 12.92 if c <= 10.2 else ((c / 255 + 0.055) / 1.055) ** 2.4) for c in (int(colour[i:i + 2], 16) for i in (1, 3, 5))]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _keep_visible(background):
    """Property override: ezdxf only swaps colour 7, so white (ACI 255, true colour) vanishes on a white page."""
    page, flipped = ("#ffffff", "#000000") if background == "white" else ("#000000", "#ffffff")

    def fix(entity, props):
        if entity.dxftype() in FILLS:  # a white fill hides what is under it on purpose, so it must stay white
            return
        hi, lo = sorted((_luminance(props.color), _luminance(page)), reverse=True)
        if (hi + 0.05) / (lo + 0.05) < CONTRAST_MIN:
            props.color = flipped + props.color[7:]  # keep the alpha channel
    return fix


def _draw(backend, doc, background, layout_name, show, hide, monochrome):
    """Draw into `backend`; returns the page and its exact size in mm."""
    lay = pick_layout(doc, layout_name)
    if len(lay) == 0:
        raise ValueError(f"layout {lay.name!r} is empty")
    # monochrome is print style: one colour that contrasts with the page (black, white on a black page)
    colour = ColorPolicy.WHITE if background == "black" else ColorPolicy.BLACK
    cfg = Configuration(background_policy=BACKGROUNDS[background], color_policy=colour if monochrome else ColorPolicy.COLOR)
    ctx = RenderContext(doc)
    if show or hide:
        ctx.set_layer_properties_override(_layer_filter(show, hide))
    frontend = Frontend(ctx, backend, config=cfg)
    if background != "transparent" and not monochrome:  # a transparent page has no known colour to clash with
        frontend.push_property_override_function(_keep_visible(background))
    frontend.draw_layout(lay)
    if not backend.player().bbox().has_data:  # e.g. viewports that look at empty space
        raise ValueError(f"layout {lay.name!r} has nothing visible to draw")
    if not lay.is_modelspace:
        page = layout.Page.from_dxf_layout(lay)  # the sheet size set in the drawing
        return page, (page.width_in_mm, page.height_in_mm)
    size = backend.player().bbox().size
    pad = PAD * max(size.x, size.y)
    page = layout.Page(0, 0, layout.Units.mm, margins=layout.Margins.all(pad))  # 0 = fit to content
    return page, (size.x + 2 * pad, size.y + 2 * pad)  # 1 drawing unit = 1 mm


def to_svg(doc, background="white", layout=None, layers=None, hide_layers=None, monochrome=False):
    """Render the modelspace to an SVG string, page sized to the drawing."""
    backend = svg.SVGBackend()
    page, _ = _draw(backend, doc, background, layout, layers, hide_layers, monochrome)
    return backend.get_string(page)


def to_raster(doc, fmt="png", width=2000, dpi=None, background="white", layout=None, layers=None, hide_layers=None,
              monochrome=False):
    """Render the modelspace to PNG or JPG bytes.

    The long side is `width` pixels, unless `dpi` is given, which wins.
    `layers` (show only these) and `hide_layers` are lists of layer-name patterns.
    """
    if fmt == "jpg" and background == "transparent":
        raise ValueError("JPG cannot be transparent; use png or svg")
    backend = pymupdf.PyMuPdfBackend()
    page, (w_mm, h_mm) = _draw(backend, doc, background, layout, layers, hide_layers, monochrome)
    replay = backend.get_replay(page)
    # PyMuPDF rounds the page to whole points, which crops small drawings (43 mm wide = 122 pt, 24.9 pt high -> 24)
    replay.page.set_mediabox(fitz.Rect(0, 0, w_mm / 25.4 * 72, h_mm / 25.4 * 72))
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
