# Embedded Windows x64 runtime / launcher build

The original v4.0 installer was constructed with NSIS 3.11. The Store candidate uses the same application launcher and embedded dependency payload, with the source files and application assets supplied in this repository.

1. Obtain the official CPython 3.12.8 Windows embeddable x64 distribution (https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip), extract into `runtime/`.
2. Download the wheels in `requirements-lock-win-x64.txt` for CPython 3.12, win_amd64 and install/extract them under `runtime/Lib/site-packages/`, preserving package and license metadata. For the wheel archive `.data` directories, do not include script entry points that are not used in the application.
3. Copy pywin32_system32/*.dll, the Qt wheel's MSVCP140*.DLL, CONCRT140.DLL and VCCORLIB140.DLL to runtime/ as needed for clean computer compatibility.
4. Set runtime/python312._pth to these lines:
```
python312.zip
.
..
Lib/site-packages
import site
```
5. Build the original launcher with NSIS from `Launcher.nsi`. Put PDFEditorHE.exe beside app.py, supporting .py files, icon.ico and runtime/.
6. Use the Windows SDK MakeAppx.exe with the final Partner Center package identity and the files from this repository (see scripts/Build-StorePackage.ps1), or the original installer and Store script.
7. Run Windows installation, cloud-cache and certification tests. The provided dependency lock and build recipe describe the embedded release; the original BUILD-EXE.cmd offers a separate PyInstaller build path.
