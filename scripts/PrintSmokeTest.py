"""Test print preview, generated PDF printing, donation and print-folder intake."""
import sys
from pathlib import Path
from unittest.mock import patch

import pymupdf
from PySide6.QtGui import QDesktopServices, QPageLayout
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QMessageBox
from printing import PrintPreviewDialog, draw_pages, selected_pages
import external_print
import updates


def run_print_tests(gui, win, temp):
    source = Path(temp) / 'printing-source.pdf'
    with pymupdf.open() as doc:
        for width, height in [(595, 842), (842, 595)]:
            doc.new_page(width=width, height=height).insert_text((72, 72), 'Print preview sample')
        doc.save(source)
    win.load(path=str(source))
    gui.processEvents()
    assert win.pdf.page_count == 2
    preview = PrintPreviewDialog(win, win.pdf, 0)
    preview.show()
    gui.processEvents()
    assert not preview.preview_error and not preview.preview.image.isNull()
    preview.next.click()
    gui.processEvents()
    assert preview.page.value() == 2 and not preview.preview_error
    preview.orientation.setCurrentIndex(1)
    preview.refresh()
    assert preview.opts["landscape"] and preview.preview.image.width() > preview.preview.image.height()
    assert not preview.preview_error
    preview.close()
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(QPrinter.PdfFormat)
    printer.setOutputFileName(str(Path(temp) / 'printed.pdf'))
    printer.setPrintRange(QPrinter.CurrentPage)
    assert selected_pages(printer, 2, 1) == [1]
    printer.setPrintRange(QPrinter.AllPages)
    draw_pages(win.pdf, printer, selected_pages(printer, 2, 0))
    with pymupdf.open(printer.outputFileName()) as result:
        assert len(result) == 2 and all(page.get_images() for page in result)

    win.showNormal()
    win.resize(1100, 760)
    gui.processEvents()
    assert win.resize_grip.isVisible()
    assert abs(win.resize_grip.geometry().right() - (win.width() - 2)) <= 1
    assert abs(win.resize_grip.geometry().bottom() - (win.height() - 2)) <= 1

    with patch.object(QDesktopServices, 'openUrl', return_value=True) as opened:
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.No):
            win.a_donate.trigger()
            assert not opened.called
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
            win.a_donate.trigger()
            assert opened.call_count == 1
            assert opened.call_args.args[0].toString() == 'https://paypal.me/Omerq1770'

    folder = Path(temp) / 'inbox'
    folder.mkdir()
    old = folder / 'old.pdf'
    old.write_bytes(source.read_bytes())
    with patch.object(external_print, 'inbox_path', return_value=folder), patch.object(updates, 'is_packaged', return_value=True):
        win._set_print_watch(True, persist=False)
        try:
            assert win.print_watch.isActive()
            new = folder / 'new.pdf'
            new.write_bytes(b'%PDF-1.7\nnot yet complete')
            win._scan_print_inbox()
            win._scan_print_inbox()
            assert not win._print_ready
            new.write_bytes(source.read_bytes())
            win._scan_print_inbox()
            assert not win._print_ready
            win._scan_print_inbox()
            assert win._print_ready == [str(new)]
            win._scan_print_inbox()
            assert win._print_ready == [str(new)] and old.exists() and new.exists()
            win.open_print_result()
            assert not win._print_ready and Path(win.pdf.path) == new
        finally:
            win._set_print_watch(False, persist=False)
    assert 'Add-Printer' in external_print.printer_script()
    assert 'Remove-Printer' in external_print.printer_script(True)
    assert 'Set-Printer' not in external_print.printer_script()
    print('Print tests passed: preview, pages, PDF output, resize grip, donation consent, print-folder readiness.')
