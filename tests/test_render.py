import io

import pytest
from PIL import Image

from dwgconv.load import load
from dwgconv.render import to_raster, to_svg


def test_svg(sample_dxf):
    out = to_svg(load(sample_dxf))
    assert out.lstrip().startswith("<?xml") or "<svg" in out[:200]
    assert "<path" in out
    assert 'fill="#ffffff"' in out  # white background by default


def test_png_and_jpg(sample_dxf):
    doc = load(sample_dxf)
    assert to_raster(doc, "png").startswith(b"\x89PNG")
    assert to_raster(doc, "jpg").startswith(b"\xff\xd8")


def test_dpi_scales_size(sample_dxf):
    doc = load(sample_dxf)
    small = Image.open(io.BytesIO(to_raster(doc, "png", dpi=50)))
    big = Image.open(io.BytesIO(to_raster(doc, "png", dpi=100)))
    assert big.width == pytest.approx(small.width * 2, abs=2)
