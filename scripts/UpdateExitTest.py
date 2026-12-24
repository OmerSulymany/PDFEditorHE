"""Real Qt event loop, simulated responses, no network or installer execution."""
import hashlib
import io
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
import app
import updates

gui = QApplication([])
win = app.setup_theme(gui)
win.show()
win.pdf.new_blank()
win.pdf.modified = True
payload = b'MZ' + b'synthetic' * 4000
release = updates.Release('4.1.2', 'PDFEditorHE_4.1.2.0_x64_Setup.exe',
                          updates.RELEASES_URL + '/download/v4.1.2/PDFEditorHE_4.1.2.0_x64_Setup.exe',
                          hashlib.sha256(payload).hexdigest(), len(payload))
launches = []
restored = []


def pretend_shell(path, mode, *, arguments, cwd):
    path = Path(path)
    assert not win.isVisible() and gui.thread().loopLevel() == 0
    assert path.read_bytes() == payload and path.name == release.filename
    assert mode == 'open' and arguments == f'/WAITPID={os.getpid()}' and cwd == str(path.parent)
    launches.append(path)
    if len(launches) == 1:
        raise PermissionError('Simulated Windows cancellation')


def on_refusal(*_):
    restored.append(win.isVisible() and not win._restarting and win.pdf.modified)
    QTimer.singleShot(0, lambda: win._start_update_job(release))


with patch.object(updates, '_open', side_effect=lambda *_: io.BytesIO(payload)), \
     patch.object(updates, 'is_packaged', return_value=False), \
     patch.object(os, 'startfile', create=True, side_effect=pretend_shell) as shell:
    with patch.object(QMessageBox, 'question', side_effect=[QMessageBox.Yes, QMessageBox.Cancel]) as prompts:
        win._start_update_job(release)
        for _ in range(500):
            QTest.qWait(10)
            if win._update_job is None:
                break
        assert prompts.call_count == 2 and win.isVisible() and win.pdf.modified
        assert win._pending_update is None and not shell.called and not win._restarting

    bad = updates.download_installer(release)
    try:
        bad.write_bytes(payload[:-1] + b'!')
        with patch.object(updates, 'sys', SimpleNamespace(platform='win32')):
            try:
                updates.open_installer(release, bad)
            except updates.UpdateError as exc:
                assert 'changed' in str(exc)
            else:
                raise AssertionError('Changed installer accepted')
    finally:
        updates.discard_download(bad)
    assert not shell.called

    with patch.object(QMessageBox, 'question', side_effect=[QMessageBox.Yes, QMessageBox.Discard] * 2), \
         patch.object(QMessageBox, 'warning', side_effect=on_refusal), \
         patch.object(updates, 'sys', SimpleNamespace(platform='win32')):
        QTimer.singleShot(0, lambda: win._start_update_job(release))
        QTimer.singleShot(15000, lambda: gui.exit(99))
        assert app.run_editor(gui, win) == 0
    assert len(launches) == 2 and restored == [True] and not launches[0].exists()
    assert win._pending_update is None and not win.isVisible()
    updates.discard_download(launches[1])
print('Update exit tests passed: cancel save, recheck digest, Qt exit before launch, refusal and retry.')
