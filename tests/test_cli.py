import pytest

from dwgconv.cli import main


@pytest.mark.parametrize("fmt,magic", [("png", b"\x89PNG"), ("jpg", b"\xff\xd8"), ("svg", b"<?xml")])
def test_format_flag(sample_dxf, fmt, magic):
    assert main([str(sample_dxf), "-f", fmt]) == 0
    assert sample_dxf.with_suffix("." + fmt).read_bytes().startswith(magic)


def test_format_from_output_name(sample_dxf, tmp_path):
    out = tmp_path / "x.jpeg"
    assert main([str(sample_dxf), "-o", str(out)]) == 0
    assert out.read_bytes().startswith(b"\xff\xd8")


def test_bad_input_returns_error(tmp_path, capsys):
    assert main([str(tmp_path / "missing.dxf")]) == 1
    assert "missing.dxf" in capsys.readouterr().err
