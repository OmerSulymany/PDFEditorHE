"""Integration test only for a disposable GitHub Windows runner."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time


def hold_editor():
    # Running from the installed, isolated embedded runtime, with the old app intact.
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    import app
    import updates
    assert app.APP_VERSION == "4.1.0" and not updates.is_packaged()
    gui = QApplication([])
    win = app.setup_theme(gui)
    win.show()
    gui.processEvents()
    timer = QTimer()
    timer.timeout.connect(lambda: win.close() if Path("close-editor").exists() else None)
    timer.start(100)
    QTimer.singleShot(120000, win.close)
    Path("editor-ready").touch()
    sys.exit(gui.exec())


def test_upgrade():
    temp = Path(os.environ["RUNNER_TEMP"])
    previous = temp / 'PDFEditorHE_4.1.0.0_x64_Setup.exe'
    setup = Path('dist/PDFEditorHE_4.1.1.0_x64_Setup.exe').resolve(strict=True)
    target = temp / 'PDFEditorHE-test-install'
    state = temp / 'upgrade-test-state'
    state.mkdir()
    assert not target.exists()
    with previous.open('rb') as f:
        assert hashlib.file_digest(f, 'sha256').hexdigest() == '4638b41977423e475a635c97316544d6a4ca0734d83602a04247c86e0370fdba'
    subprocess.run([previous, '/S', f'/D={target}'], timeout=150, check=True)
    original = (target / 'app.py').read_bytes()
    env = dict(os.environ, APPDATA=str(state), QT_QPA_PLATFORM='offscreen')
    editor = subprocess.Popen([target / 'runtime/python.exe', Path(__file__).resolve(), '--hold'],
                              env=env, cwd=state)
    try:
        for _ in range(400):
            if (state / 'editor-ready').exists():
                break
            assert editor.poll() is None, 'Previous editor failed to start'
            time.sleep(.1)
        else:
            raise AssertionError('Timed out waiting for 4.1.0')
        # Legacy updates supply no PID. While the editor is open, setup must
        # refuse to touch even files that are not locked, such as app.py.
        args = [setup, '/S', f'/D={target}']
        blocked = subprocess.run(args, timeout=90)
        assert blocked.returncode == 32, f'Expected sharing violation, got {blocked.returncode}'
        assert editor.poll() is None and (target / 'app.py').read_bytes() == original
        print('4.1.0 lock tests passed: old editor alive, no partial update.', flush=True)
        installer = subprocess.Popen(args)
        time.sleep(2)
        assert installer.poll() is None and (target / 'app.py').read_bytes() == original
    finally:
        (state / 'close-editor').touch()
        assert editor.wait(timeout=30) == 0
    assert installer.wait(timeout=150) == 0
    assert (target / 'app.py').read_bytes() == Path('source/app.py').read_bytes()
    print('Windows in-place upgrade passed: 4.1.0 open, normal close, 4.1.1 installed.', flush=True)

    # Exercise the additional wait argument supplied by the new updater.
    waiting = subprocess.Popen([sys.executable, '-c',
                                'from pathlib import Path; import time\nwhile not Path("release").exists(): time.sleep(.1)'],
                               cwd=state)
    try:
        retry = subprocess.Popen([setup, '/S', f'/WAITPID={waiting.pid}', f'/D={target}'])
        time.sleep(2)
        assert retry.poll() is None
    finally:
        (state / 'release').touch()
        assert waiting.wait(timeout=30) == 0
    assert retry.wait(timeout=150) == 0
    print('New installer PID handoff test passed.', flush=True)


if __name__ == '__main__':
    if os.environ.get('GITHUB_ACTIONS') != 'true' or sys.platform != 'win32':
        raise SystemExit('Requires a disposable Windows CI runner')
    if '--hold' in sys.argv:
        hold_editor()
    else:
        test_upgrade()
