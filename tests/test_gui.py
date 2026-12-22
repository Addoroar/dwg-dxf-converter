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
    settle(win)
    assert sample_dxf.with_suffix(".svg").exists()
    assert win.status.text() == "1 converted, 0 failed."


def test_convert_into_chosen_folder_with_width(win, sample_dxf, tmp_path):
    win.add_paths([sample_dxf])
    win.jobs.setValue(1)
    win.width.setValue(300)
    win.out_dir.setText(str(tmp_path / "out"))
    win.convert()
    settle(win)
    from PIL import Image
    assert max(Image.open(tmp_path / "out" / "sample.png").size) == 300


def test_jpg_cannot_be_transparent(win):
    win.background.setCurrentText("transparent")
    win.format.setCurrentText("JPG")
    assert win.background.currentText() == "white"
    assert not win.background.model().item(2).isEnabled()


def settle(win):
    win.pool.waitForDone()
    win.convert_pool.waitForDone()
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


def test_progress_bar_fills_and_controls_come_back(win, sample_dxf, tmp_path):
    for i in range(3):
        (tmp_path / f"copy{i}.dxf").write_bytes(sample_dxf.read_bytes())
    win.add_paths([tmp_path])
    win.jobs.setValue(1)
    win.format.setCurrentText("SVG")
    win.convert()
    assert win.convert_btn.text() == "Cancel" and not win.files.isEnabled()  # frozen while it runs
    settle(win)
    assert win.progress.maximum() == win.progress.value() == 4
    assert win.status.text() == "4 converted, 0 failed."
    assert win.convert_btn.text() == "Convert" and win.files.isEnabled() and not win.running


def test_cancel_stops_the_batch_and_restores_the_window(win, sample_dxf, monkeypatch):
    import time

    def one_then_wait(todo, fmt, workers, opts, cancelled):
        yield todo[0][0], todo[0][1], None  # the first file finishes, then the job waits to be cancelled
        while not cancelled():
            time.sleep(0.01)

    monkeypatch.setattr("dwgconv.gui.run_batch", one_then_wait)
    win.add_paths([sample_dxf, sample_dxf.parent / "other.dxf"])
    win.convert()
    deadline = time.time() + 5
    while win.progress.value() < 1 and time.time() < deadline:
        QApplication.processEvents()
        time.sleep(0.01)
    assert win.progress.value() == 1
    win.convert_btn.click()  # Cancel
    assert win.convert_btn.text() == "Cancelling…" and not win.convert_btn.isEnabled()
    settle(win)
    assert win.status.text().startswith("Cancelled after 1 of 2")
    assert win.convert_btn.text() == "Convert" and win.convert_btn.isEnabled() and win.files.isEnabled()


def test_failed_files_are_listed_in_a_dialog(win, sample_dxf, monkeypatch):
    shown = []
    monkeypatch.setattr("dwgconv.gui.QMessageBox.warning", lambda parent, title, text: shown.append(text))
    broken = sample_dxf.parent / "broken.dwg"
    broken.write_bytes(b"not a drawing")
    win.add_paths([sample_dxf, broken])
    win.jobs.setValue(1)
    win.convert()
    settle(win)
    assert win.status.text() == "1 converted, 1 failed."
    assert len(shown) == 1 and shown[0].startswith("broken.dwg:")


def test_window_title(win):
    assert win.windowTitle() == "CAD drawings Converter"


def test_window_has_icon(win):
    assert not win.windowIcon().isNull()
