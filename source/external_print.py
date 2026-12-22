"""Optional system PDF printer alias. No custom driver, services or default-printer changes."""
import base64
import os
import sys
from pathlib import Path
from PySide6.QtCore import QStandardPaths

PRINTER_NAME = 'PDFEditorHE'
DRIVER = 'Microsoft Print To PDF'
PORT = 'PORTPROMPT:'
COMMENT = 'PDFEditorHE optional virtual PDF queue (Microsoft Print to PDF)'


def inbox_path():
    base = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home() / 'Documents')
    return Path(base) / 'PDFEditorHE Prints'


def printer_script(remove=False):
    common = f'''$ErrorActionPreference = 'Stop'
$name = '{PRINTER_NAME}'
$driver = '{DRIVER}'
$port = '{PORT}'
$comment = '{COMMENT}'
try {{
  $existing = Get-Printer -Name $name -ErrorAction SilentlyContinue
  if ($existing -and ($existing.DriverName -ne $driver -or $existing.PortName -ne $port -or $existing.Comment -ne $comment)) {{ exit 3 }}
'''
    if remove:
        body = '  if ($existing) { Remove-Printer -Name $name -ErrorAction Stop }\n'
    else:
        body = '''  if (!$existing) {
    if (!(Get-PrinterDriver -Name $driver -ErrorAction SilentlyContinue)) { exit 2 }
    if (!(Get-PrinterPort -Name $port -ErrorAction SilentlyContinue)) { exit 2 }
    Add-Printer -Name $name -DriverName $driver -PortName $port -Comment $comment -ErrorAction Stop
  }
'''
    return common + body + '  exit 0\n} catch { exit 1 }\n'


def configure_printer(remove=False):
    """Explicit elevation only for an approved, named local queue."""
    if sys.platform != 'win32':
        return 2
    import win32api
    import win32con
    import win32event
    import win32process
    from win32com.shell import shell, shellcon
    script = base64.b64encode(printer_script(remove).encode('utf-16-le')).decode('ascii')
    # Invoke the existing system PowerShell, not anything from PATH or a download.
    exe = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
    try:
        info = shell.ShellExecuteEx(fMask=shellcon.SEE_MASK_NOCLOSEPROCESS,
                                    lpVerb='runas', lpFile=exe,
                                    lpParameters='-NoProfile -NonInteractive -EncodedCommand ' + script,
                                    nShow=win32con.SW_HIDE)
    except Exception as e:
        return 4 if getattr(e, 'winerror', None) == 1223 or (e.args and e.args[0] == 1223) else 1
    process = info.get('hProcess')
    if not process:
        return 1
    try:
        if win32event.WaitForSingleObject(process, 120000) != win32event.WAIT_OBJECT_0:
            return 5
        return int(win32process.GetExitCodeProcess(process))
    finally:
        win32api.CloseHandle(process)
