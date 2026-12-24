"""Smoke test for the embedded Windows release. Uses only generated sample data."""
import os
import tempfile
import sys
from pathlib import Path

import pymupdf, segno, pdf2docx, msal, docx, numpy, cv2
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
import win32crypt
import app
import tools
import cloud
sys.path.insert(0, str(Path(__file__).resolve().parent))
from LinkSmokeTest import run_link_tests
from UpdateSmokeTest import run_update_tests
from PrintSmokeTest import run_print_tests
from Edition410Test import run_410_tests

# Actual Windows DPAPI round trip, with synthetic data.
data = b"PDFEditorHE synthetic token test"
encrypted = win32crypt.CryptProtectData(data, "PDFEditorHE smoke test", None, None, None, 1)
assert encrypted != data and data not in encrypted
_, decrypted = win32crypt.CryptUnprotectData(encrypted, None, None, None, 1)
assert decrypted == data

with tempfile.TemporaryDirectory() as temp:
    path = Path(temp) / "test.pdf"
    document = pymupdf.open()
    document.new_page().insert_text((72,72), "PDFEditorHE synthetic sample")
    document.save(path)
    document.close()
    # Confirm the trimmed python-docx package still loads its canonical
    # template and pdf2docx converts a generated PDF into a valid DOCX.
    assert docx.Document().paragraphs is not None
    converted = Path(temp) / "test.docx"
    converter = pdf2docx.Converter(str(path))
    try:
        converter.convert(str(converted), start=0, end=1)
    finally:
        converter.close()
    assert "PDFEditorHE synthetic sample" in "\n".join(p.text for p in docx.Document(str(converted)).paragraphs)
    assert tools.make_qr_png("https://example.com").startswith(b"\x89PNG")
    compressed, original_size, new_size = tools.compress_bytes(path.read_bytes())
    assert compressed.startswith(b"%PDF") and new_size <= original_size
    gui = QApplication([])
    gui.setLayoutDirection(Qt.RightToLeft)
    app.install_qt_translations(gui)
    gui.setStyle("Fusion")
    win = app.setup_theme(gui)
    win.show()
    win.load(path=str(path))
    gui.processEvents()
    assert win.pdf.page_count == 1
    run_link_tests(gui, win, temp)
    run_update_tests(gui, win)
    run_print_tests(gui, win, temp)
    run_410_tests(gui, win, temp)
    win.close()
print("Windows smoke test passed: runtime imports, PDF viewer, PDF-to-Word, QR, compression and DPAPI.")
