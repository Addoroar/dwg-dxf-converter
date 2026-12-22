import os

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from dwgconv.gui import Window, split  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    # The application object must stay referenced: if Python drops it, PySide deletes it under live windows and a
    # later processEvents() segfaults on a stale timer. Offscreen because the dev VM has no display, and set only
    # while it is created, since ODA (a Qt program) fails when it inherits the variable.
    saved = os.environ.get("QT_QPA_PLATFORM")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance() or QApplication([])
    if saved is None:
        del os.environ["QT_QPA_PLATFORM"]
    else:
        os.environ["QT_QPA_PLATFORM"] = saved
    return app


@pytest.fixture
def win(qapp):
    window = Window()
    yield window
    window.close()  # waits for the worker threads, so none outlives its window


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


def settle(win):
    win.pool.waitForDone()
    QApplication.processEvents()  # delivers the worker's queued signal


def test_selecting_a_drawing_shows_it_in_the_preview(win, sample_dxf):
    win.add_paths([sample_dxf])
    settle(win)
    assert win.preview.item is not None
    rect = win.preview.sceneRect()
    assert rect.width() > rect.height()  # the sample is wider than tall


def test_preview_follows_the_options_and_reports_errors(win, sample_dxf):
    win.add_paths([sample_dxf])
    settle(win)
    win.layout_name.setText("nope")
    win.layout_name.editingFinished.emit()
    settle(win)
    assert win.preview.item is None
    assert "no layout named" in win.preview.graphics.items()[0].toPlainText()


def test_preview_clears_when_the_list_is_emptied(win, sample_dxf):
    win.add_paths([sample_dxf])
    settle(win)
    win.files.clear()
    settle(win)
    assert win.preview.item is None


def test_zoom_is_limited_and_double_click_refits(win, sample_dxf):
    win.add_paths([sample_dxf])
    settle(win)
    p = win.preview
    p.zoom(1e9)
    assert p.transform().m11() == pytest.approx(200) and not p.fitted
    p.zoom(1e-9)
    assert p.transform().m11() == pytest.approx(0.02)
    p.fit()
    assert p.fitted


def test_monochrome_checkbox_reaches_the_options(win):
    assert win.options()["monochrome"] is False
    win.monochrome.setChecked(True)
    assert win.options()["monochrome"] is True
