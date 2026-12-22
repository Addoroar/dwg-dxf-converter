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


def _count(png, pred):
    im = Image.open(io.BytesIO(png)).convert("RGB")
    return sum(n for n, rgb in im.getcolors(im.width * im.height) if pred(rgb))


def _white_square_doc():
    doc = ezdxf.new()
    msp = doc.modelspace()  # true-colour white is not swapped to black by ezdxf, so it vanishes on white
    msp.add_lwpolyline([(0, 0), (40, 0), (40, 40), (0, 40)], close=True, dxfattribs={"true_color": 0xFFFFFF, "lineweight": 50})
    msp.add_circle((20, 20), 5, dxfattribs={"color": 1, "lineweight": 50})
    return doc


def test_white_shapes_stay_visible_on_a_white_page():
    doc = _white_square_doc()
    dark = lambda rgb: max(rgb) < 60
    assert _count(to_raster(doc, width=300), dark) > 500  # the square is flipped to black, no option needed
    clear = Image.open(io.BytesIO(to_raster(doc, width=300, background="transparent"))).convert("RGBA")
    raw = clear.tobytes()
    assert not any(raw[i + 3] > 200 and max(raw[i:i + 3]) < 60 for i in range(0, len(raw), 4))  # no page colour to clash with, so untouched
    assert _count(to_raster(doc, width=300, monochrome=True), dark) > 500


def test_black_shapes_stay_visible_on_a_black_page():
    doc = ezdxf.new()
    doc.modelspace().add_lwpolyline([(0, 0), (40, 0), (40, 40), (0, 40)], close=True, dxfattribs={"true_color": 0x000000, "lineweight": 50})
    assert _count(to_raster(doc, width=300, background="black"), lambda rgb: min(rgb) > 200) > 500


def test_light_but_visible_colours_are_not_touched():
    doc = ezdxf.new()
    doc.modelspace().add_lwpolyline([(0, 0), (40, 0), (40, 40), (0, 40)], close=True, dxfattribs={"color": 2, "lineweight": 50})  # yellow
    png = to_raster(doc, width=300)
    assert _count(png, lambda rgb: rgb[2] < 120 and rgb[0] > 200) > 500  # still yellow
    assert _count(png, lambda rgb: max(rgb) < 60) == 0


def test_monochrome_is_white_on_a_black_page_and_has_no_colour():
    doc = _white_square_doc()
    png = to_raster(doc, width=300, background="black", monochrome=True)
    assert _count(png, lambda rgb: min(rgb) > 200) > 500
    assert _count(png, lambda rgb: max(rgb) - min(rgb) > 40) == 0  # the red circle is gone too


def test_monochrome_svg_has_no_red():
    assert "#ff0000" not in to_svg(_white_square_doc(), monochrome=True).lower()
    assert "#ff0000" in to_svg(_white_square_doc()).lower()


def test_white_fills_stay_white_so_masks_keep_working():
    doc = ezdxf.new()
    msp = doc.modelspace()
    msp.add_line((-10, 20), (50, 20), dxfattribs={"lineweight": 100})  # a black line ...
    hatch = msp.add_hatch()  # ... hidden in the middle by a white mask, a common CAD habit
    hatch.dxf.true_color = 0xFFFFFF
    hatch.paths.add_polyline_path([(10, 10), (30, 10), (30, 30), (10, 30)], is_closed=True)
    msp.add_circle((40, 38), 2, dxfattribs={"true_color": 0xFFFFFF, "lineweight": 50})  # a white outline: rescued
    im = Image.open(io.BytesIO(to_raster(doc, width=610))).convert("L")  # drawing is 60 x 30 plus 0.6 padding each side
    s = im.width / 61.2
    col = lambda x: int((x + 10 + 0.6) * s)
    dark_rows = lambda x, y0, y1: [y for y in range(int((40 - y1 + 0.6) * s), int((40 - y0 + 0.6) * s)) if im.getpixel((col(x), y)) < 60]
    assert dark_rows(0, 15, 25)  # the line outside the mask
    assert not dark_rows(20, 10, 30)  # the mask still hides it
    assert dark_rows(40, 30, 40)  # the white circle outline became visible
