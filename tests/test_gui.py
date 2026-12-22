import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from dwgconv.gui import Window, split  # noqa: E402


@pytest.fixture
def win(monkeypatch):
    # offscreen because the dev VM has no display; scoped here since ODA (a Qt app) inherits the env
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    QApplication.instance() or QApplication([])
    return Window()


def test_split():
    assert split(" WALLS, dim* ,") == ["WALLS", "dim*"]
    assert split("  ") is None


def test_add_folder_lists_each_drawing_once(win, sample_dxf):
    win.add_paths([sample_dxf.parent])
    win.add_paths([sample_dxf])
    assert win.files.count() == 1


def test_convert_writes_next_to_input(win, sample_dxf):
    win.add_paths([sample_dxf])
    win.jobs.setValue(1)
    win.format.setCurrentText("SVG")
    win.convert()
    assert sample_dxf.with_suffix(".svg").exists()
    assert win.status.text() == "1 converted, 0 failed."


def test_convert_into_chosen_folder_with_width(win, sample_dxf, tmp_path):
    win.add_paths([sample_dxf])
    win.jobs.setValue(1)
    win.width.setValue(300)
    win.out_dir.setText(str(tmp_path / "out"))
    win.convert()
    from PIL import Image
    assert max(Image.open(tmp_path / "out" / "sample.png").size) == 300


def test_jpg_cannot_be_transparent(win):
    win.background.setCurrentText("transparent")
    win.format.setCurrentText("JPG")
    assert win.background.currentText() == "white"
    assert not win.background.model().item(2).isEnabled()
