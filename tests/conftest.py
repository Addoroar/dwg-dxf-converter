import ezdxf
import pytest


@pytest.fixture
def sample_dxf(tmp_path):
    doc = ezdxf.new()
    doc.layers.add("WALLS", color=1)
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (100, 0), (100, 60), (0, 60)], close=True, dxfattribs={"layer": "WALLS"})
    msp.add_circle((50, 30), 20)
    msp.add_text("Test Δοκιμή", height=5).set_placement((10, 10))
    path = tmp_path / "sample.dxf"
    doc.saveas(path)
    return path
