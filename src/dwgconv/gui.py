"""Desktop window: pick drawings, set the options, convert. Uses the same pipeline as the CLI."""
import os
import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from .batch import FORMATS, INPUT_EXTS, expand, plan_jobs, run

BACKGROUNDS = ("white", "black", "transparent")


def split(text):
    """'a, b' -> ['a', 'b']; empty -> None (same as the CLI's pattern lists)."""
    return [s.strip() for s in text.split(",") if s.strip()] or None


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("dwgconv")
        self.resize(900, 560)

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
        self.convert_btn.clicked.connect(self.convert)
        self.status = QLabel("Add some drawings to start.")
        self.status.setWordWrap(True)
        right = QVBoxLayout()
        for w in (output, content, where):
            right.addWidget(w)
        right.addStretch()
        right.addWidget(self.status)
        right.addWidget(self.convert_btn)

        root = QHBoxLayout(self)
        root.addLayout(left, 3)
        root.addLayout(right, 2)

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
            QMessageBox.warning(self, "dwgconv", str(e))
            return
        opts = {"width": self.width.value(), "dpi": None, "background": self.background.currentText(),
                "layout": self.layout_name.text().strip() or None,
                "layers": split(self.layers.text()), "hide_layers": split(self.hide.text())}
        self.convert_btn.setEnabled(False)
        errors = []
        done = 0
        # shortcut: runs on the UI thread and only pumps events between files, so a single huge
        # drawing freezes the window; step 15 moves this to a background thread with a progress bar.
        for src, out, err in run(todo, fmt, self.jobs.value(), opts):
            done += 1
            if err:
                errors.append(f"{src.name}: {err}")
            self.status.setText(f"Converted {done} of {len(todo)}…")
            QApplication.processEvents()
        self.convert_btn.setEnabled(True)
        self.status.setText(f"{done - len(errors)} converted, {len(errors)} failed.")
        if errors:
            QMessageBox.warning(self, "dwgconv", "\n".join(errors))


def main():
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
