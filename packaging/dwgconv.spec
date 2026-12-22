# Build with: pyinstaller packaging/dwgconv.spec  (see packaging/build.ps1)
# Produces dist/dwgconv/ holding dwgconv.exe (console) and dwgconv-gui.exe (window).
import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hidden = collect_submodules("ezdxf.addons.drawing") + collect_submodules("ezdxf.acis")
datas = collect_data_files("ezdxf") + [(os.path.join(SPECPATH, "..", "src", "dwgconv", "icon.png"), "dwgconv")]

def analysis(script):
    return Analysis([os.path.join(SPECPATH, script)], pathex=[os.path.join(SPECPATH, "..", "src")], hiddenimports=hidden, datas=datas,
                    excludes=["tkinter", "matplotlib"])

cli = analysis("cli_entry.py")
gui = analysis("gui_entry.py")
MERGE((cli, "dwgconv", "dwgconv"), (gui, "dwgconv-gui", "dwgconv-gui"))

ICON = os.path.join(SPECPATH, "dwgconv.ico")

def exe(a, name, console):
    return EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=name, console=console, icon=ICON)

cli_exe = exe(cli, "dwgconv", True)
gui_exe = exe(gui, "dwgconv-gui", False)
COLLECT(cli_exe, cli.binaries, cli.datas, gui_exe, gui.binaries, gui.datas, name="dwgconv")
