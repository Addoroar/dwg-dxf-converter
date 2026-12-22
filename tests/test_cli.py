import pytest
from typer.testing import CliRunner

from dwgconv.cli import app


def main(args):
    """Run the CLI like a shell would; the result has .exit_code, .stdout and .stderr."""
    return CliRunner().invoke(app, args)


@pytest.mark.parametrize("fmt,magic", [("png", b"\x89PNG"), ("jpg", b"\xff\xd8"), ("svg", b"<?xml")])
def test_format_flag(sample_dxf, fmt, magic):
    assert main([str(sample_dxf), "-f", fmt]).exit_code == 0
    assert sample_dxf.with_suffix("." + fmt).read_bytes().startswith(magic)


def test_format_from_output_name(sample_dxf, tmp_path):
    out = tmp_path / "x.jpeg"
    assert main([str(sample_dxf), "-o", str(out)]).exit_code == 0
    assert out.read_bytes().startswith(b"\xff\xd8")


def test_bad_input_returns_error(tmp_path):
    r = main([str(tmp_path / "missing.dxf")])
    assert r.exit_code == 1 and "missing.dxf" in r.stderr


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
    assert main([str(folder), "-d", str(out)]).exit_code == 0
    assert sorted(f.name for f in out.iterdir()) == ["a.png", "b.png"]


def test_glob(sample_dxf, tmp_path):
    folder = _copies(sample_dxf, tmp_path, "a.dxf", "b.dxf", "c.dxf")
    assert main([str(folder / "[ab].dxf"), "-f", "svg"]).exit_code == 0
    assert sorted(f.name for f in folder.glob("*.svg")) == ["a.svg", "b.svg"]


def test_one_bad_file_does_not_stop_batch(sample_dxf, tmp_path):
    folder = _copies(sample_dxf, tmp_path, "good.dxf")
    r = main([str(folder / "good.dxf"), str(folder / "missing.dxf")])
    assert r.exit_code == 1 and "missing.dxf" in r.stderr
    assert (folder / "good.png").exists()


def test_same_output_name_is_refused(sample_dxf, tmp_path):
    folder = _copies(sample_dxf, tmp_path, "a.dxf", "sub/a.dxf")
    assert main([str(folder), "-d", str(tmp_path / "out")]).exit_code == 2


def test_output_flag_needs_single_input(sample_dxf, tmp_path):
    folder = _copies(sample_dxf, tmp_path, "a.dxf", "b.dxf")
    assert main([str(folder), "-o", str(tmp_path / "x.png")]).exit_code == 2


def test_parallel_batch_with_failure(sample_dxf, tmp_path):
    folder = _copies(sample_dxf, tmp_path, *[f"f{i}.dxf" for i in range(6)])
    (folder / "bad.dwg").write_text("garbage")
    r = main([str(folder), "-j", "3"])
    assert r.exit_code == 1 and "6 converted, 1 failed" in r.stderr
    assert len(list(folder.glob("*.png"))) == 6


def test_jobs_must_be_positive(sample_dxf):
    assert main([str(sample_dxf), "-j", "0"]).exit_code == 2


def test_options_reach_the_renderer(sample_dxf):
    from PIL import Image
    assert main([str(sample_dxf), "-w", "300", "-b", "transparent"]).exit_code == 0
    im = Image.open(sample_dxf.with_suffix(".png"))
    assert max(im.size) == 300 and im.mode == "RGBA"


@pytest.mark.parametrize("args", [["-f", "jpg", "-b", "transparent"], ["-w", "0"], ["-w", "100", "--dpi", "50"]])
def test_bad_option_combinations(sample_dxf, args):
    assert main([str(sample_dxf), *args]).exit_code == 2


def test_list_layouts(sheet_dxf):
    r = main([str(sheet_dxf), "--list-layouts"])
    out = r.stdout
    assert r.exit_code == 0 and "Model: 3 entities" in out and "Sheet: 2 entities  420x297 mm" in out
    assert not sheet_dxf.with_suffix(".png").exists()  # listing converts nothing


def test_layout_flag(sheet_dxf):
    from PIL import Image
    assert main([str(sheet_dxf), "-l", "Sheet", "-w", "420"]).exit_code == 0
    assert Image.open(sheet_dxf.with_suffix(".png")).size == (420, 297)


def test_list_layers(sample_dxf):
    r = main([str(sample_dxf), "--list-layers"])
    out = r.stdout
    assert r.exit_code == 0 and "WALLS: 1 entities" in out and "0: 2 entities" in out
    assert not sample_dxf.with_suffix(".png").exists()


def test_layer_flags_and_warning(sample_dxf):
    r = main([str(sample_dxf), "--hide-layers", "walls, ghost", "-f", "svg"])
    assert r.exit_code == 0 and "no layer matches 'ghost'" in r.stderr
    assert "#ff0000" not in sample_dxf.with_suffix(".svg").read_text()  # WALLS is red and hidden


def test_version_and_help():
    assert main(["--version"]).stdout.strip() == "0.1.0"
    r = main(["--help"])
    assert r.exit_code == 0 and "--hide-layers" in r.stdout


def test_monochrome_flag_removes_the_colours(sample_dxf):
    from PIL import Image

    def coloured(path):  # anti-aliased red lines are pink, so count anything that is not grey
        raw = Image.open(path).convert("RGB").tobytes()
        return sum(1 for i in range(0, len(raw), 3) if max(raw[i:i + 3]) - min(raw[i:i + 3]) > 40)

    out = sample_dxf.with_suffix(".png")
    assert main([str(sample_dxf), "-w", "300"]).exit_code == 0 and coloured(out) > 0
    assert main([str(sample_dxf), "-w", "300", "--monochrome"]).exit_code == 0 and coloured(out) == 0


def test_run_stops_when_cancelled(sample_dxf, tmp_path):
    from dwgconv.batch import run

    opts = {"width": 100, "dpi": None, "background": "white", "monochrome": False, "layout": None, "layers": None, "hide_layers": None}
    jobs = [(sample_dxf, tmp_path / f"o{i}.png") for i in range(6)]
    for workers in (1, 2):  # in-process and process pool
        seen = []
        for result in run(jobs, "png", workers, opts, cancelled=lambda: len(seen) >= 1):
            seen.append(result)
        assert len(seen) == 1 and seen[0][2] is None
