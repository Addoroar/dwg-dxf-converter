import pytest

from dwgconv.load import load


def test_load_dxf(sample_dxf):
    assert len(load(sample_dxf).modelspace()) == 3


def test_load_rejects_other_extension(tmp_path):
    with pytest.raises(ValueError):
        load(tmp_path / "x.png")
