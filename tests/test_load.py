import pytest
from ezdxf.addons import odafc

from dwgconv.load import load, newest_oda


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


def test_newest_oda_picks_the_highest_version(tmp_path):
    for name in ("ODAFileConverter 9.0.0", "ODAFileConverter 25.12.0", "ODAFileConverter 25.2.0", "Other"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "ODAFileConverter.exe").touch()
    assert newest_oda(tmp_path).parent.name == "ODAFileConverter 25.12.0"
    assert newest_oda(tmp_path / "missing") is None
