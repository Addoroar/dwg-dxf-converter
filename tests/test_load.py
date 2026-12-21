import pytest
from ezdxf.addons import odafc

from dwgconv.load import load


def test_load_dxf(sample_dxf):
    assert len(load(sample_dxf).modelspace()) == 3


def test_load_rejects_other_extension(tmp_path):
    with pytest.raises(ValueError):
        load(tmp_path / "x.png")


@pytest.mark.skipif(not odafc.is_installed(), reason="ODA File Converter not installed")
def test_load_dwg(sample_dxf, tmp_path):
    dwg = tmp_path / "sample.dwg"
    odafc.export_dwg(load(sample_dxf), dwg)
    assert len(load(dwg).modelspace()) == 3
