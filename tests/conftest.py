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


@pytest.fixture
def sheet_dxf(sample_dxf, tmp_path):
    """sample.dxf plus a 420x297 mm paper layout with content and an empty one."""
    doc = ezdxf.readfile(sample_dxf)
    sheet = doc.layouts.new("Sheet")
    sheet.page_setup(size=(420, 297), margins=(0, 0, 0, 0), units="mm")
    sheet.add_line((10, 10), (410, 287))
    doc.layouts.new("Blank")
    path = tmp_path / "sheet.dxf"
    doc.saveas(path)
    return path
