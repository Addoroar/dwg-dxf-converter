# Run from the project folder in PowerShell, with the venv active:
#   packaging\build.ps1
pip install -e ".[gui,build]"
pyinstaller packaging/dwgconv.spec --noconfirm --clean
Write-Host "Done: dist\dwgconv\dwgconv.exe and dist\dwgconv\dwgconv-gui.exe"
