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


def test_byte_escapes_become_greek_in_a_cp1253_file(tmp_path):
    import ezdxf
    from dwgconv.load import decode_byte_escapes

    doc = ezdxf.new("R2004")
    doc.modelspace().add_mtext("{\\fArial|b0|i0|c161|p34;XX}")
    doc.modelspace().add_text("XX")
    path = tmp_path / "esc.dxf"
    doc.saveas(path, encoding="cp1253")
    esc = "".join("\\U+%04X" % b for b in "Ανοχές".encode("cp1253"))  # what Windows ODA wrote
    raw = path.read_bytes().replace(b"ANSI_1252", b"ANSI_1253")  # saveas() always declares 1252
    path.write_bytes(decode_byte_escapes(raw.replace(b"XX", esc.encode())))
    texts = [e.dxf.text if e.dxftype() == "TEXT" else e.text for e in load(path).modelspace()]
    assert texts == ["{\\fArial|b0|i0|c161|p34;Ανοχές}", "Ανοχές"]


def test_real_unicode_escapes_are_left_alone():
    from dwgconv.load import decode_byte_escapes
    assert decode_byte_escapes(rb"\U+039A \U+00C1 \U+0041 \U+007E") == b"\\U+039A \xc1 \\U+0041 \\U+007E"
