"""Synthetic-only updater tests; no live network or executable launch."""
import hashlib
import io
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import updates


def run_update_tests(gui=None, win=None):
    data = b'MZ' + b'synthetic installer' * 3000
    asset = dict(name='PDFEditorHE_4.0.10.0_x64_Setup.exe', state='uploaded',
                 browser_download_url=updates.RELEASES_URL + '/download/v4.0.10/PDFEditorHE_4.0.10.0_x64_Setup.exe',
                 digest='sha256:' + hashlib.sha256(data).hexdigest(), size=len(data))
    metadata = dict(tag_name='v4.0.10', draft=False, prerelease=False, assets=[asset])
    release = updates.parse_release(metadata, '4.0.3')
    assert release.version == '4.0.10'
    assert updates.parse_release(metadata, '4.0.10') is None
    assert updates.parse_release(metadata, '4.1.0') is None
    for bad in [dict(metadata, prerelease=True), dict(metadata, draft=True), dict(metadata, tag_name='v4.0.10-beta'),
                dict(metadata, assets=[]), dict(metadata, assets=[dict(asset, digest=None)]),
                dict(metadata, assets=[dict(asset, browser_download_url='https://evil.example/install.exe')]),
                dict(metadata, assets=[dict(asset, state='new')]), dict(metadata, assets=[dict(asset, size=99999999999)])]:
        try:
            updates.parse_release(bad, '4.0.3')
        except updates.UpdateError:
            pass
        else:
            raise AssertionError('Rejected metadata was accepted')
    assert not updates._valid_https('http://github.com/example', {'github.com'})
    assert not updates._valid_https('https://github.com.evil.example/a', {'github.com'})
    assert not updates._valid_https('https://user@github.com/example', {'github.com'})
    with patch.object(updates, '_open', return_value=io.BytesIO(json.dumps(metadata).encode())):
        assert updates.check_for_update('4.0.3') == release
    with patch.object(updates, '_open', return_value=io.BytesIO(data)):
        progress = []
        result = updates.download_installer(release, progress=progress.append)
        try:
            assert result.read_bytes() == data and progress[-1] == 100
            if updates.sys.platform == 'win32':
                assert 'ZoneId=3' in Path(str(result) + ':Zone.Identifier').read_text()
        finally:
            updates.discard_download(result)
        assert not result.exists()
    for payload in (data[:-1], data + b'extra', data[:-1] + b'X'):
        with patch.object(updates, '_open', return_value=io.BytesIO(payload)):
            try:
                updates.download_installer(release)
            except updates.UpdateError:
                pass
            else:
                raise AssertionError('Corrupt installer accepted')
    with patch.object(updates, '_open', return_value=io.BytesIO(data)):
        try:
            updates.download_installer(release, cancelled=lambda: True)
        except updates.UpdateCancelled:
            pass
        else:
            raise AssertionError('Download cancellation ignored')
    if win is not None:
        import app
        from PySide6.QtWidgets import QMessageBox
        from PySide6.QtTest import QTest
        from PySide6.QtGui import QDesktopServices
        assert win.a_update in win.toolbar.actions()
        assert not win.a_update.icon().isNull()
        with patch.object(updates, 'is_packaged', return_value=True), \
             patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes), \
             patch.object(QDesktopServices, 'openUrl', return_value=True) as opened, \
             patch.object(updates, 'check_for_update') as check:
            win.a_update.trigger()
            assert opened.call_count == 1 and not check.called
        with patch.object(updates, 'is_packaged', return_value=False), \
             patch.object(updates, 'check_for_update', return_value=None) as check, \
             patch.object(QMessageBox, 'information') as info:
            win.a_update.trigger()
            for _ in range(200):
                gui.processEvents()
                if win._update_job is None:
                    break
                QTest.qWait(10)
            assert check.call_count == 1 and info.call_count == 1 and win.a_update.isEnabled()
            assert app.APP_VERSION == '4.1.1'
        if updates.sys.platform == 'win32':
            with patch.object(updates, 'is_packaged', return_value=False), \
                 patch.object(updates, 'check_for_update', return_value=release), \
                 patch.object(QMessageBox, 'question', return_value=QMessageBox.No) as confirm, \
                 patch.object(updates, 'download_installer') as download:
                win.a_update.trigger()
                for _ in range(200):
                    gui.processEvents()
                    if win._update_job is None:
                        break
                    QTest.qWait(10)
                assert confirm.call_count == 1 and not download.called
            # Confirm the verified installer is NOT executed when the user
            # cancels saving an edited document. No actual executable is opened.
            with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes), \
                 patch.object(win, 'maybe_save', return_value=False), \
                 patch.object(updates, 'discard_download') as cleanup, \
                 patch.object(app.os, 'startfile') as launch:
                with patch.object(updates, 'download_installer', return_value=Path('synthetic.exe')):
                    win._start_update_job(release)
                    for _ in range(200):
                        gui.processEvents()
                        if win._update_job is None:
                            break
                        QTest.qWait(10)
                assert cleanup.call_count == 1 and not launch.called and win._pending_update is None
    print('Updater tests passed: versions, bad metadata, origin, integrity, cancellation, UI and Store routing.')


if __name__ == '__main__':
    run_update_tests()
