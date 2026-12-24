"""Exercise imposition, print/export, and signatures with synthetic data only."""
import os
import sys
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack

import pymupdf as fitz
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtPrintSupport import QPrinter, QPrintDialog
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox

import signatures
import print_layout as layout
from printing import PrintPreviewDialog
from signatures import Vault, SignatureDialog, clean, png


def use(combo, value):
    index = combo.findData(value)
    assert index >= 0
    combo.setCurrentIndex(index)


def run_410_tests(gui, win, folder):
    folder = Path(folder)
    nums = list(range(1, 9))
    expected = [(1,8), (7,2), (3,6), (5,4)]
    assert [s.pages for s in layout.booklet(nums, True)] == expected
    assert [s.pages for s in layout.booklet(nums, False)] == [s[::-1] for s in expected]
    for n in range(1, 110):
        for group in (0, 8, 16, 32):
            for right in (True, False):
                pages = list(range(n))
                out = list(layout.booklet(pages, right, group))
                assert len(out) == ((n+3)//4)*2
                assert sorted(i for side in out for i in side.pages if i is not None) == pages
                for a, b in zip(out[::2], out[1::2]):
                    assert a.sheet == b.sheet and a.section == b.section and not a.back and b.back
    assert layout.selected_indices(15, "1-5,8,12–15", "odd", True) == [14,12,4,2,0]
    for expr in ("0","5-1","9","1,,2","0-3","1.3"):
        try:
            layout.selected_indices(8, expr)
        except ValueError:
            continue
        raise AssertionError(expr)
    assert [layout.hebrew_number(n) for n in (1, 15, 16, 90, 101)] == ["א׳","ט״ו","ט״ז","צ׳","ק״א"]

    path = folder / "before.pdf"
    with fitz.open() as doc:
        for i in range(10):
            page = doc.new_page()
            page.insert_text((60,100), f"SOURCE_{i+1:02}", fontsize=20)
            page.draw_rect((50,125,100,185), fill=(.1,.3,.7))
            if i == 2:
                page.set_rotation(90)
        page = doc[0]
        page.add_rect_annot((35,35,160,130)).update()
        doc.save(path)
    original = path.read_bytes()
    win.load(path=str(path))
    gui.processEvents()
    d = PrintPreviewDialog(win, win.pdf, 0)
    d.show()
    gui.processEvents()
    use(d.mode, "book")
    d.right.setCurrentIndex(0)
    d.refresh()
    assert len(d.sides)==6 and not d.preview_error
    d.ranges.setText("1-8")
    d.refresh()
    assert len(d.sides)==4 and d.opts["landscape"]
    assert d.export_to(folder/"booklet.pdf")
    with fitz.open(folder/"booklet.pdf") as book:
        assert len(book)==4
        for i, side in enumerate(book):
            assert side.rect.width > side.rect.height
            text = side.get_text()
            for n in expected[i]:
                assert f"SOURCE_{n:02}" in text, (i, text)
        assert book[0].search_for("SOURCE_01")[0].x0 < book[0].rect.width/2 < book[0].search_for("SOURCE_08")[0].x0
    assert not d.export_to(folder/"cancelled.pdf", lambda i: i>=1)
    assert not (folder/"cancelled.pdf").exists()
    try:
        d.export_to(path)
    except ValueError:
        pass
    else:
        raise AssertionError("Source overwrite")
    assert path.read_bytes() == original
    use(d.turn, "back_rev")
    d.refresh()
    assert [s.pages for s in d.sides] == [(4,3),(6,1)]
    use(d.turn, "all")
    d.cover.setText("שער")
    d.watermark.setText("טיוטה")
    d.gray.setChecked(True)
    d.ink.setChecked(True)
    d.annotations.setChecked(False)
    use(d.numbers,"he")
    use(d.section,8)
    d.refresh()
    assert d.sides[0].pages == (-1,6) and d.sides[-1].section == 2
    assert d.export_to(folder/"sections.pdf")
    assert win.pdf.doc[0].first_annot is not None and win.pdf.doc[2].rotation == 90
    with patch.object(QInputDialog,"getText",return_value=("synthetic",True)), patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
        d.save_profile()
        use(d.mode,"poster")
        d.refresh()
        assert len(d.sides)==32 and not d.preview_error
        d.load_profile()
        assert d.mode.currentData()=="book" and d.section.currentData()==8
        d.delete_profile()
    d.printer.setOutputFormat(QPrinter.PdfFormat)
    d.printer.setOutputFileName(str(folder/"fold-proof.pdf"))
    with patch.object(QPrintDialog,"exec",return_value=QDialog.Accepted), patch.object(QMessageBox,"warning",side_effect=AssertionError):
        d.print_test()
    with fitz.open(folder/"fold-proof.pdf") as proof:
        assert len(proof)==2 and proof[0].get_images()
    use(d.mode,"multi")
    for n in (2,4,6,9,16):
        use(d.nup,n)
        d.refresh()
        assert len(d.sides)==(8+n-1)//n and not d.preview_error
    use(d.mode,"double")
    d.refresh()
    assert d.sides[0].pages==(0,0)
    use(d.mode,"normal")
    d.select_current()
    d.crop=(0.,0.,.47,.75)
    d.refresh()
    assert d.export_to(folder/"crop.pdf")
    with fitz.open(folder/"crop.pdf") as crop:
        assert len(crop)==1 and crop[0].get_images() and "SOURCE_01" not in crop[0].get_text()
    d.reject()
    print("Imposition tests passed: RTL/LTR, 1-109 pages, folded groups, native print-to-file, export, crop, rotation, profiles and manual backs.")

    sample = QImage(200,80,QImage.Format_ARGB32)
    sample.fill(Qt.white)
    for y in range(25,45):
        for x in range(45,160):
            sample.setPixelColor(x,y,QColor("blue"))
    image = clean(sample, True)
    assert image.width()==115 and image.height()==20
    data = png(image)
    with ExitStack() as stack:
        if sys.platform != "win32":
            # Substitute only the OS identity boundary on non-Windows test hosts.
            from cryptography.fernet import Fernet
            temp_key = Fernet(Fernet.generate_key())
            stack.enter_context(patch.object(signatures,"protect",temp_key.encrypt))
            stack.enter_context(patch.object(signatures,"unprotect",temp_key.decrypt))
        vault = Vault(folder)
        vault.unlock()
        vault.save({"test-stamp":data})
        assert data not in vault.path.read_bytes() and b"test-stamp" not in vault.path.read_bytes()
        second = Vault(folder)
        second.unlock()
        assert second.items == vault.items
        second.save(second.items, "test password")
        try:
            vault.save({})
        except OSError:
            pass
        else:
            raise AssertionError("Lost concurrent edits")
        third = Vault(folder)
        assert third.locked
        try:
            third.unlock("incorrect")
        except Exception:
            assert third.items is None
        else:
            raise AssertionError("Wrong password accepted")
        third.unlock("test password")
        assert third.items["test-stamp"]==data
        third.save(third.items, "")
        assert not third.locked
        s = SignatureDialog(win,win.pdf,2)
        s.vault = third
        s.show()
        gui.processEvents()
        center = s.pad.rect().center()
        QTest.mousePress(s.pad,Qt.LeftButton,Qt.NoModifier,center-QPoint(50,10))
        QTest.mouseMove(s.pad,center+QPoint(0,25))
        QTest.mouseRelease(s.pad,Qt.LeftButton,Qt.NoModifier,center+QPoint(50,0))
        assert s.apply_btn.isEnabled()
        s.change_color("#1234aa")
        with patch.object(QInputDialog,"getText",return_value=("example",True)):
            s.save()
        assert s.tabs.currentIndex()==1 and s.list.currentItem().text()=="example"
        s.angle.setValue(-12)
        s.with_date.setChecked(True)
        target = s.paper.page_rect().center().toPoint()
        QTest.mouseClick(s.paper,Qt.LeftButton,Qt.NoModifier,target)
        assert abs(s.paper.selection().center().y()-.5)<.02
        handle = s.paper.handle().center().toPoint()
        QTest.mousePress(s.paper,Qt.LeftButton,Qt.NoModifier,handle)
        QTest.mouseRelease(s.paper,Qt.LeftButton,Qt.NoModifier,handle+QPoint(40,10))
        assert s.scale.value()>27
        s.place()
        assert s.result()==QDialog.Accepted and win.pdf.doc[2].get_images()
        assert win.pdf.undo() and not win.pdf.doc[2].get_images()
        assert win.pdf.redo() and win.pdf.doc[2].get_images()
        assert path.read_bytes()==original
        win.pdf.modified=False
        print("Signature tests passed: draw, trim, recolor, save, rotate, date, placement, undo/redo, vault protection and concurrency. Windows DPAPI:",sys.platform=="win32")
