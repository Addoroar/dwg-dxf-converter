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


def _copies(sample_dxf, tmp_path, *names):
    folder = tmp_path / "in"
    for n in names:
        (folder / n).parent.mkdir(parents=True, exist_ok=True)
        (folder / n).write_bytes(sample_dxf.read_bytes())
    return folder


def test_folder_recursive_with_out_dir(sample_dxf, tmp_path):
    folder = _copies(sample_dxf, tmp_path, "a.dxf", "sub/b.DXF")
    (folder / "notes.txt").write_text("ignored")
    out = tmp_path / "out"
    assert main([str(folder), "-d", str(out)]) == 0
    assert sorted(f.name for f in out.iterdir()) == ["a.png", "b.png"]


def test_glob(sample_dxf, tmp_path):
    folder = _copies(sample_dxf, tmp_path, "a.dxf", "b.dxf", "c.dxf")
    assert main([str(folder / "[ab].dxf"), "-f", "svg"]) == 0
    assert sorted(f.name for f in folder.glob("*.svg")) == ["a.svg", "b.svg"]


def test_one_bad_file_does_not_stop_batch(sample_dxf, tmp_path, capsys):
    folder = _copies(sample_dxf, tmp_path, "good.dxf")
    assert main([str(folder / "good.dxf"), str(folder / "missing.dxf")]) == 1
    assert (folder / "good.png").exists()
    assert "missing.dxf" in capsys.readouterr().err


def test_same_output_name_is_refused(sample_dxf, tmp_path):
    folder = _copies(sample_dxf, tmp_path, "a.dxf", "sub/a.dxf")
    with pytest.raises(SystemExit):
        main([str(folder), "-d", str(tmp_path / "out")])


def test_output_flag_needs_single_input(sample_dxf, tmp_path):
    folder = _copies(sample_dxf, tmp_path, "a.dxf", "b.dxf")
    with pytest.raises(SystemExit):
        main([str(folder), "-o", str(tmp_path / "x.png")])


def test_parallel_batch_with_failure(sample_dxf, tmp_path, capsys):
    folder = _copies(sample_dxf, tmp_path, *[f"f{i}.dxf" for i in range(6)])
    (folder / "bad.dwg").write_text("garbage")
    assert main([str(folder), "-j", "3"]) == 1
    assert len(list(folder.glob("*.png"))) == 6
    assert "6 converted, 1 failed" in capsys.readouterr().err


def test_jobs_must_be_positive(sample_dxf):
    with pytest.raises(SystemExit):
        main([str(sample_dxf), "-j", "0"])


def test_options_reach_the_renderer(sample_dxf):
    from PIL import Image
    assert main([str(sample_dxf), "-w", "300", "-b", "transparent"]) == 0
    im = Image.open(sample_dxf.with_suffix(".png"))
    assert max(im.size) == 300 and im.mode == "RGBA"


@pytest.mark.parametrize("args", [["-f", "jpg", "-b", "transparent"], ["-w", "0"], ["-w", "100", "--dpi", "50"]])
def test_bad_option_combinations(sample_dxf, args):
    with pytest.raises(SystemExit):
        main([str(sample_dxf), *args])


def test_list_layouts(sheet_dxf, capsys):
    assert main([str(sheet_dxf), "--list-layouts"]) == 0
    out = capsys.readouterr().out
    assert "Model: 3 entities" in out and "Sheet: 2 entities  420x297 mm" in out
    assert not sheet_dxf.with_suffix(".png").exists()  # listing converts nothing


def test_layout_flag(sheet_dxf):
    from PIL import Image
    assert main([str(sheet_dxf), "-l", "Sheet", "-w", "420"]) == 0
    assert Image.open(sheet_dxf.with_suffix(".png")).size == (420, 297)


def test_list_layers(sample_dxf, capsys):
    assert main([str(sample_dxf), "--list-layers"]) == 0
    out = capsys.readouterr().out
    assert "WALLS: 1 entities" in out and "0: 2 entities" in out
    assert not sample_dxf.with_suffix(".png").exists()


def test_layer_flags_and_warning(sample_dxf, capsys):
    assert main([str(sample_dxf), "--hide-layers", "walls, ghost", "-f", "svg"]) == 0
    svg = sample_dxf.with_suffix(".svg").read_text()
    assert "#ff0000" not in svg  # WALLS is red and hidden
    assert "no layer matches 'ghost'" in capsys.readouterr().err
