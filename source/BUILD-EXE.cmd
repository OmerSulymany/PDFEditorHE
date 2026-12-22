@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title PDF Editor HE - One-click EXE builder
set "PYVER=3.12.8"
set "PYDIR=%~dp0_buildpython"
set "PY=%PYDIR%\python.exe"
set "LOG=%~dp0build.log"
echo ================================================== > "%LOG%"
echo.
echo  ==================================================
echo    PDF Editor HE 4.0  -  building PDFEditorHE.exe
echo    Takes about 5-10 minutes the first time.
echo  ==================================================
echo.
if exist "%PY%" goto :havepy
echo [1/4] Downloading Python %PYVER% - private copy for the build only...
set "PYINST=%TEMP%\python-%PYVER%-amd64.exe"
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol='Tls12'; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/%PYVER%/python-%PYVER%-amd64.exe' -OutFile '%PYINST%'" >>"%LOG%" 2>&1
if not exist "%PYINST%" curl.exe -L -o "%PYINST%" "https://www.python.org/ftp/python/%PYVER%/python-%PYVER%-amd64.exe" >>"%LOG%" 2>&1
if not exist "%PYINST%" (
  echo [X] Could not download Python. Check the internet connection or proxy.
  goto :err
)
echo       Installing Python into "%PYDIR%" ...
"%PYINST%" /quiet InstallAllUsers=0 TargetDir="%PYDIR%" Include_launcher=0 PrependPath=0 Shortcuts=0 Include_test=0 Include_doc=0 Include_tcltk=0 AssociateFiles=0 >>"%LOG%" 2>&1
if not exist "%PY%" (
  echo [X] Python installation failed. See build.log
  goto :err
)
:havepy
echo [1/4] Python ready.
echo [2/4] Installing libraries - PyMuPDF, Qt, pdf2docx, segno, pywin32, PyInstaller...
"%PY%" -m pip install --disable-pip-version-check --upgrade pip >>"%LOG%" 2>&1
"%PY%" -m pip install --disable-pip-version-check --upgrade -r requirements.txt pyinstaller >>"%LOG%" 2>&1
if errorlevel 1 (
  echo       Retrying with trusted hosts - corporate proxy or SSL inspection...
  "%PY%" -m pip install --disable-pip-version-check --upgrade --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt pyinstaller >>"%LOG%" 2>&1
  if errorlevel 1 (
    echo [X] Library installation failed. See build.log
    goto :err
  )
)
echo [3/4] Compiling EXE...
"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name PDFEditorHE --icon icon.ico --add-data "icon.ico;." ^
  --collect-all pymupdf --collect-all pdf2docx --collect-all segno ^
  --hidden-import docx --hidden-import msal --hidden-import PySide6.QtSvg ^
  --hidden-import i18n_table --hidden-import i18n_table_tools --hidden-import tools --hidden-import tools_ui ^
  --hidden-import win32com.client --hidden-import pythoncom --hidden-import pywintypes ^
  --exclude-module tkinter --exclude-module matplotlib --exclude-module IPython ^
  app.py >>"%LOG%" 2>&1
if not exist "dist\PDFEditorHE.exe" (
  echo [X] Compilation failed. See build.log
  goto :err
)
copy /y "dist\PDFEditorHE.exe" "%~dp0PDFEditorHE.exe" >nul
echo [4/4] Done!
echo.
echo    READY:  %~dp0PDFEditorHE.exe
echo.
explorer /select,"%~dp0PDFEditorHE.exe"
pause
exit /b 0
:err
echo.
echo  Full details are in: %LOG%
start "" notepad "%LOG%"
pause
exit /b 1
