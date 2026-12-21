import io

import ezdxf
import pytest
from PIL import Image

from dwgconv.load import load
from dwgconv.render import to_raster, to_svg, unmatched_patterns


def test_svg(sample_dxf):
    out = to_svg(load(sample_dxf))
    assert out.lstrip().startswith("<?xml") or "<svg" in out[:200]
    assert "<path" in out
    assert 'fill="#ffffff"' in out  # white background by default


def test_png_and_jpg(sample_dxf):
    doc = load(sample_dxf)
    assert to_raster(doc, "png").startswith(b"\x89PNG")
    assert to_raster(doc, "jpg").startswith(b"\xff\xd8")


def _img(data):
    return Image.open(io.BytesIO(data))


def test_width_sets_long_side(sample_dxf):
    im = _img(to_raster(load(sample_dxf), "png", width=500))
    assert max(im.size) == 500


def test_background_colours(sample_dxf):
    doc = load(sample_dxf)
    assert _img(to_raster(doc, "png", width=200, background="white")).getpixel((0, 0))[:3] != (0, 0, 0)
    assert _img(to_raster(doc, "png", width=200, background="black")).getpixel((5, 5))[:3] == (0, 0, 0)
    t = _img(to_raster(doc, "png", width=200, background="transparent"))
    assert t.mode == "RGBA" and t.getpixel((5, 5))[3] == 0  # empty corner is fully transparent
    assert 'fill-opacity="0.0"' in to_svg(doc, "transparent")


def test_rejects_jpg_transparent_and_huge_sizes(sample_dxf):
    doc = load(sample_dxf)
    with pytest.raises(ValueError):
        to_raster(doc, "jpg", background="transparent")
    with pytest.raises(ValueError):
        to_raster(doc, "png", width=100000)
    with pytest.raises(ValueError):
        to_raster(doc, "png", dpi=100000)


def test_dpi_scales_size(sample_dxf):
    doc = load(sample_dxf)
    small = Image.open(io.BytesIO(to_raster(doc, "png", dpi=50)))
    big = Image.open(io.BytesIO(to_raster(doc, "png", dpi=100)))
    assert big.width == pytest.approx(small.width * 2, abs=2)


def test_paper_layout(sheet_dxf):
    doc = load(sheet_dxf)
    im = _img(to_raster(doc, "png", width=840, layout="sheet"))  # name matching ignores case
    assert im.size == (840, 594)  # the 420 x 297 mm sheet, not the drawing's extents
    assert _img(to_raster(doc, "png", width=840, layout="paper")).size == (840, 594)  # skips Blank


def test_layout_errors(sheet_dxf):
    doc = load(sheet_dxf)
    with pytest.raises(ValueError, match="available: Model, Sheet|available: .*Sheet"):
        to_svg(doc, layout="nope")
    with pytest.raises(ValueError, match="empty"):
        to_svg(doc, layout="Blank")


def _pixels(doc, **kw):
    im = _img(to_raster(doc, "png", width=400, **kw)).convert("RGB")
    raw = im.tobytes()
    px = [tuple(raw[i:i + 3]) for i in range(0, len(raw), 3)]
    red = sum(1 for r, g, b in px if r > 200 and g < 80 and b < 80)  # WALLS layer is red
    dark = sum(1 for r, g, b in px if r < 60 and g < 60 and b < 60)  # circle and text on layer 0
    return red, dark


def test_layer_filters(sample_dxf):
    doc = load(sample_dxf)
    red, dark = _pixels(doc)
    assert red and dark
    assert _pixels(doc, hide_layers=["WALLS"])[0] == 0
    assert _pixels(doc, hide_layers=["wal*"])[0] == 0  # wildcard, any case
    r, d = _pixels(doc, layers=["walls"])
    assert r and d == 0  # only the red layer is left
    assert _pixels(doc, layers=["walls", "0"], hide_layers=["0"])[1] == 0  # hide wins over show


def test_unmatched_patterns(sample_dxf):
    assert unmatched_patterns(load(sample_dxf), ["WALLS", "nope", "x?"]) == ["nope", "x?"]


def test_small_drawing_keeps_aspect_and_is_not_cropped(tmp_path):
    # 43 x 8.8 units: PyMuPDF's whole-point page rounding used to crop ~4% off the height
    doc = ezdxf.new()
    doc.modelspace().add_lwpolyline([(0, 0), (43, 0), (43, 8.8), (0, 8.8)], close=True)
    im = _img(to_raster(doc, "png", width=1400)).convert("L")
    pad = 0.01 * 43
    assert im.width / im.height == pytest.approx((43 + 2 * pad) / (8.8 + 2 * pad), rel=0.005)
    edges = [im.getpixel((x, 0)) for x in range(im.width)] + [im.getpixel((x, im.height - 1)) for x in range(im.width)]
    edges += [im.getpixel((0, y)) for y in range(im.height)] + [im.getpixel((im.width - 1, y)) for y in range(im.height)]
    assert min(edges) > 200  # a margin of white all round, no stroke touches the border
