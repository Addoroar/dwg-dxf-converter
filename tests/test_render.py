from dwgconv.load import load
from dwgconv.render import to_svg


def test_svg(sample_dxf):
    out = to_svg(load(sample_dxf))
    assert out.lstrip().startswith("<?xml") or "<svg" in out[:200]
    assert "<path" in out
    assert 'fill="#ffffff"' in out  # white background by default
