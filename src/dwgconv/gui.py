"""Desktop window: pick drawings, set the options, convert. Uses the same pipeline as the CLI."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QIcon, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGraphicsScene, QGraphicsView, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox, QProgressBar, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from .batch import FORMATS, INPUT_EXTS, expand, plan_jobs, run as run_batch
from .load import load
from .render import to_svg

BACKGROUNDS = ("white", "black", "transparent")
ZOOM_RANGE = (0.02, 200)  # view scale limits, so the wheel cannot lose the drawing


def split(text):
    """'a, b' -> ['a', 'b']; empty -> None (same as the CLI's pattern lists)."""
    return [s.strip() for s in text.split(",") if s.strip()] or None


class Preview(QGraphicsView):
    """Shows one SVG; wheel zooms under the mouse, drag pans, double-click fits the window."""

    def __init__(self):
        self.graphics = QGraphicsScene()
        super().__init__(self.graphics)
        self.graphics.setParent(self)  # the view does not own its scene; as a child, Qt deletes it after the view
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setBackgroundBrush(QColor("#d8d8d8"))
        self.fitted = True
        self.item = None
        self.renderer = None  # QGraphicsSvgItem does not own its renderer
        self.show_message("Select a drawing to preview it.")

    def show_message(self, text):
        self.graphics.clear()
        self.item = None
        self.resetTransform()
        note = self.graphics.addText(text)
        self.setSceneRect(note.sceneBoundingRect())

    def show_svg(self, svg):
        self.graphics.clear()
        self.renderer = QSvgRenderer(QByteArray(svg), self)  # parented: must outlive the item that shares it
        self.item = QGraphicsSvgItem()
        self.item.setSharedRenderer(self.renderer)
        self.graphics.addItem(self.item)
        self.setSceneRect(self.item.boundingRect())
        self.fit()

    def fit(self):
        self.fitted = True
        if self.item:
            self.fitInView(self.item, Qt.KeepAspectRatio)

    def zoom(self, factor):
        scale = self.transform().m11()
        factor = min(max(scale * factor, ZOOM_RANGE[0]), ZOOM_RANGE[1]) / scale
        self.fitted = False
        self.scale(factor, factor)

    def wheelEvent(self, event):
        if self.item:
            self.zoom(1.25 ** (event.angleDelta().y() / 120))

    def mouseDoubleClickEvent(self, event):
        self.fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fitted:
            self.fit()


class Signals(QObject):
    done = Signal(int, object, str)  # request id, svg bytes or None, error text


class PreviewJob(QRunnable):
    """Loads and renders one drawing off the UI thread."""

    # shortcut: the cached doc is not refreshed when the file changes on disk; reselect another file to reload.
    cache = (None, None)  # (path, doc): changing layers or background must not re-run ODA

    def __init__(self, serial, current, path, opts, signals):
        super().__init__()
        self.serial, self.current, self.path, self.opts, self.signals = serial, current, path, opts, signals

    def run(self):
        if self.serial != self.current():  # the user has already moved on
            return
        try:
            if PreviewJob.cache[0] != self.path:
                PreviewJob.cache = (self.path, load(self.path))
            self.signals.done.emit(self.serial, to_svg(PreviewJob.cache[1], **self.opts).encode(), "")
        except Exception as e:
            self.signals.done.emit(self.serial, None, str(e))


class ConvertSignals(QObject):
    progress = Signal(str, str)  # source file, error text ("" when it worked)
    done = Signal(str)  # "" or the reason the whole batch crashed


class ConvertJob(QRunnable):
    """Runs batch.run() off the UI thread; it is a generator, so each finished file is reported as it comes."""

    def __init__(self, todo, fmt, workers, opts, signals):
        super().__init__()
        self.setAutoDelete(False)  # the window reads .cancelled after the run
        self.args = (todo, fmt, workers, opts)
        self.signals = signals
        self.cancelled = False

    def run(self):
        crash = ""
        try:
            for src, _out, err in run_batch(*self.args, lambda: self.cancelled):
                self.signals.progress.emit(str(src), err or "")
        except Exception as e:
            crash = str(e) or type(e).__name__
        self.signals.done.emit(crash)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CAD drawings Converter")
        self.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.png"))))
        self.resize(1300, 640)

        self.files = QListWidget()
        self.files.setSelectionMode(QListWidget.ExtendedSelection)
        add = QPushButton("Add files…")
        add.clicked.connect(self.add_files)
        folder = QPushButton("Add folder…")
        folder.clicked.connect(self.add_folder)
        remove = QPushButton("Remove")
        remove.clicked.connect(self.remove_selected)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.files.clear)
        buttons = QHBoxLayout()
        for b in (add, folder, remove, clear):
            buttons.addWidget(b)
        left = QVBoxLayout()
        left.addWidget(QLabel("Drawings"))
        left.addWidget(self.files)
        left.addLayout(buttons)

        self.format = QComboBox()
        self.format.addItems(f.upper() for f in FORMATS)
        self.format.currentTextChanged.connect(self.sync_background)
        self.background = QComboBox()
        self.background.addItems(BACKGROUNDS)
        self.monochrome = QCheckBox("One colour (print style)")
        self.width = QSpinBox()
        self.width.setRange(1, 16000)
        self.width.setValue(2000)
        self.width.setSuffix(" px")
        self.layout_name = QLineEdit()
        self.layout_name.setPlaceholderText("Model (or a name, or 'paper')")
        self.layers = QLineEdit()
        self.layers.setPlaceholderText("show only, e.g. WALLS, DIM*")
        self.hide = QLineEdit()
        self.hide.setPlaceholderText("hide, e.g. Template")
        output = QGroupBox("Output")
        form = QFormLayout(output)
        form.addRow("Format", self.format)
        form.addRow("Long side", self.width)
        form.addRow("Background", self.background)
        form.addRow("", self.monochrome)
        content = QGroupBox("Content")
        form2 = QFormLayout(content)
        form2.addRow("Layout", self.layout_name)
        form2.addRow("Layers", self.layers)
        form2.addRow("Hide layers", self.hide)

        self.out_dir = QLineEdit()
        self.out_dir.setPlaceholderText("next to each drawing")
        pick = QPushButton("Choose…")
        pick.clicked.connect(self.choose_out_dir)
        dest = QHBoxLayout()
        dest.addWidget(self.out_dir)
        dest.addWidget(pick)
        self.jobs = QSpinBox()
        self.jobs.setRange(1, os.cpu_count() or 1)
        self.jobs.setValue(min(4, os.cpu_count() or 1))
        where = QGroupBox("Destination")
        form3 = QFormLayout(where)
        form3.addRow("Folder", dest)
        form3.addRow("Parallel files", self.jobs)

        self.convert_btn = QPushButton("Convert")
        self.convert_btn.setDefault(True)
        self.convert_btn.clicked.connect(self.toggle_convert)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status = QLabel("Add some drawings to start.")
        self.status.setWordWrap(True)
        right = QVBoxLayout()
        for w in (output, content, where):
            right.addWidget(w)
        right.addStretch()
        right.addWidget(self.status)
        right.addWidget(self.progress)
        right.addWidget(self.convert_btn)
        self.locked = [self.files, add, folder, remove, clear, output, content, where]  # frozen while converting
        self.convert_pool = QThreadPool()
        self.convert_pool.setMaxThreadCount(1)
        self.convert_signals = ConvertSignals()
        self.convert_signals.progress.connect(self.on_progress)
        self.convert_signals.done.connect(self.on_done)
        self.job = None  # the last job is kept after it ends: the pool thread may still be leaving it
        self.running = False

        self.preview = Preview()
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(1)  # one drawing at a time keeps memory flat
        self.serial = 0
        self.signals = Signals()
        self.signals.done.connect(self.preview_done)
        self.files.currentItemChanged.connect(self.refresh_preview)
        self.background.currentTextChanged.connect(self.refresh_preview)
        self.monochrome.toggled.connect(self.refresh_preview)
        for edit in (self.layout_name, self.layers, self.hide):
            edit.editingFinished.connect(self.refresh_preview)

        root = QHBoxLayout(self)
        root.addLayout(left, 2)
        root.addWidget(self.preview, 4)
        root.addLayout(right, 2)

    def options(self):
        return {"background": self.background.currentText(), "monochrome": self.monochrome.isChecked(),
                "layout": self.layout_name.text().strip() or None,
                "layers": split(self.layers.text()), "hide_layers": split(self.hide.text())}

    def refresh_preview(self, *_):
        item = self.files.currentItem()
        self.serial += 1
        if not item:
            self.preview.show_message("Select a drawing to preview it.")
            return
        self.preview.show_message("Rendering…")
        self.pool.start(PreviewJob(self.serial, lambda: self.serial, item.text(), self.options(), self.signals))

    def preview_done(self, serial, svg, error):
        if serial != self.serial:  # a newer request is on its way
            return
        self.preview.show_message(error) if error else self.preview.show_svg(svg)

    def sync_background(self, fmt):
        jpg = fmt == "JPG"  # JPG has no alpha channel
        if jpg and self.background.currentText() == "transparent":
            self.background.setCurrentText("white")
        self.background.model().item(2).setEnabled(not jpg)
        self.width.setEnabled(fmt != "SVG")  # SVG is resolution independent

    def add_paths(self, paths):
        have = {self.files.item(i).text() for i in range(self.files.count())}
        new = [str(p) for p in expand([str(p) for p in paths]) if str(p) not in have]
        self.files.addItems(new)
        if new and self.files.currentRow() < 0:
            self.files.setCurrentRow(0)  # previews the first drawing
        self.status.setText(f"{self.files.count()} drawing(s) in the list.")

    def add_files(self):
        names, _ = QFileDialog.getOpenFileNames(
            self, "Add drawings", "", "Drawings (" + " ".join("*" + e for e in sorted(INPUT_EXTS)) + ")")
        self.add_paths(names)

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Add folder")
        if folder:
            self.add_paths([folder])

    def remove_selected(self):
        for item in self.files.selectedItems():
            self.files.takeItem(self.files.row(item))

    def choose_out_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "Output folder")
        if folder:
            self.out_dir.setText(folder)

    def convert(self):
        paths = [Path(self.files.item(i).text()) for i in range(self.files.count())]
        if not paths:
            self.status.setText("Add some drawings first.")
            return
        fmt = self.format.currentText().lower()
        out_dir = Path(self.out_dir.text()) if self.out_dir.text().strip() else None
        try:
            todo = plan_jobs(paths, fmt, out_dir=out_dir)
            if out_dir:
                out_dir.mkdir(parents=True, exist_ok=True)
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, "CAD drawings Converter", str(e))
            return
        opts = {"width": self.width.value(), "dpi": None, **self.options()}
        self.errors, self.finished, self.total = [], 0, len(todo)
        self.progress.setRange(0, self.total)
        self.progress.setValue(0)
        self.set_busy(True)
        self.status.setText(f"Converting {self.total} file(s)…")
        self.convert_pool.waitForDone()  # the previous job has left the pool before it is replaced
        self.job = ConvertJob(todo, fmt, self.jobs.value(), opts, self.convert_signals)
        self.convert_pool.start(self.job)

    def toggle_convert(self):
        if not self.running:
            self.convert()
        else:  # the button reads "Cancel" while a batch runs
            self.job.cancelled = True
            self.convert_btn.setEnabled(False)
            self.convert_btn.setText("Cancelling…")
            self.status.setText("Cancelling: finishing the files already started…")

    def set_busy(self, busy):
        self.running = busy
        for w in self.locked:
            w.setEnabled(not busy)
        self.convert_btn.setEnabled(True)
        self.convert_btn.setText("Cancel" if busy else "Convert")

    def on_progress(self, src, error):
        self.finished += 1
        if error:
            self.errors.append(f"{Path(src).name}: {error}")
        self.progress.setValue(self.finished)
        if not self.job.cancelled:
            self.status.setText(f"Converted {self.finished} of {self.total}…")

    def on_done(self, crash):
        cancelled = self.job.cancelled
        self.set_busy(False)
        ok = self.finished - len(self.errors)
        if crash:
            self.status.setText(f"Stopped: {crash}")
        elif cancelled:
            self.status.setText(f"Cancelled after {self.finished} of {self.total}: {ok} converted, {len(self.errors)} failed.")
        else:
            self.status.setText(f"{ok} converted, {len(self.errors)} failed.")
        if self.errors or crash:
            QMessageBox.warning(self, "CAD drawings Converter", "\n".join(self.errors + ([crash] if crash else [])))

    def closeEvent(self, event):
        if self.running:
            self.job.cancelled = True
        self.convert_pool.waitForDone()  # no thread may still run when Qt shuts down
        self.pool.waitForDone()
        super().closeEvent(event)


def main():
    if os.name == "nt" and not getattr(sys, "frozen", False):
        # Started from Python, Windows would group the window under python.exe and hide our icon in the taskbar.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("dwgconv.gui")
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
