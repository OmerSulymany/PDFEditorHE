"""Exercise real Qt mouse interaction on generated, non-sensitive PDFs."""
import os
from pathlib import Path
from unittest.mock import patch
import pymupdf as fitz
from PySide6.QtCore import Qt, QPoint, QPointF
from PySide6.QtGui import QDesktopServices
from PySide6.QtTest import QTest


def run_link_tests(gui, win, temp):
    path = Path(temp) / "links.pdf"
    doc = fitz.open()
    for p in range(3):
        doc.new_page(width=600, height=950)
    page = doc[0]
    page.insert_text((50, 100), "Internal chapter link", fontsize=16)
    page.insert_text((50, 150), "External website link", fontsize=16)
    page.insert_text((50, 200), "https://example.org/plain", fontsize=16)
    page.insert_text((50, 250), "Unsafe file link", fontsize=16)
    page.insert_link({"kind": fitz.LINK_GOTO, "from": fitz.Rect(48, 80, 240, 106),
                      "page": 2, "to": fitz.Point(60, 540)})
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(48, 130, 240, 156),
                      "uri": "https://example.com/annotated"})
    page.insert_link({"kind": fitz.LINK_LAUNCH, "from": fitz.Rect(48, 230, 240, 256),
                      "file": "untrusted.exe"})
    doc[2].insert_text((60, 540), "Target chapter", fontsize=20)
    doc.save(path)
    doc.close()

    win.load(path=str(path))
    win.set_layout_mode("continuous")
    win.set_zoom(1.5)
    win.set_mode("select")
    win.goto_page(0)
    gui.processEvents()
    view = win.view
    vp = view.viewport()

    def center_of(link):
        r = link["rect"]
        return view.mapFromScene(view._to_scene(0, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2))

    links = win._page_links(0)
    internal = next(x for x in links if x["kind"] == "page")
    external = next(x for x in links if x.get("url") == "https://example.com/annotated")
    plain = next(x for x in links if x.get("url") == "https://example.org/plain")
    blocked = next(x for x in links if x["kind"] == "blocked")
    assert internal["page"] == 2 and abs(internal["point"][1] - 540) < 1
    assert vp.rect().contains(center_of(internal))
    QTest.mouseMove(vp, center_of(internal))
    gui.processEvents()
    assert vp.cursor().shape() == Qt.PointingHandCursor
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, center_of(internal))
    gui.processEvents()
    assert win.cur == 2
    dest = view._to_scene(2, 60, 540)
    assert view._visible_rect().contains(dest), "chapter target must be visible"

    win.goto_page(0)
    gui.processEvents()
    with patch.object(QDesktopServices, "openUrl", return_value=True) as opened:
        for link in (external, plain):
            QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, center_of(link))
            gui.processEvents()
            assert opened.call_args.args[0].toString() == link["url"]
        assert opened.call_count == 2
        QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, center_of(blocked))
        assert opened.call_count == 2, "blocked local executable must never be launched"
        # Dragging from a link must scroll rather than open the browser.
        pt = center_of(external)
        QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, pt)
        QTest.mouseMove(vp, pt + QPoint(0, -55), 20)
        QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, pt + QPoint(0, -55))
        gui.processEvents()
        assert opened.call_count == 2

    # In the single-page layout, navigation must create the target page.
    win.set_layout_mode("single")
    win.goto_page(0)
    gui.processEvents()
    QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, center_of(internal))
    gui.processEvents()
    assert win.cur == 2 and 2 in view.places

    # Rotations: PyMuPDF returns rendered coordinates for annotations, not words.
    rotated = fitz.open(path)
    rotated[0].set_rotation(90)
    rotated[2].set_rotation(90)
    rotated_path = Path(temp) / "rotated-links.pdf"
    rotated.save(rotated_path)
    rotated.close()
    win.load(path=str(rotated_path))
    gui.processEvents()
    linked = next(x for x in win._page_links(0) if x["kind"] == "page")
    plain_rotated = next(x for x in win._page_links(0) if x.get("url") == "https://example.org/plain")
    assert abs(linked["rect"].x0 - (950 - 106)) < 1
    assert abs(linked["point"][1] - 60) < 1
    assert plain_rotated["rect"].height > plain_rotated["rect"].width
    assert win.pdf._safe_web_url("javascript:alert(1)") is None
    assert win.pdf._safe_web_url("file:///C:/Windows/notepad.exe") is None
    print("PDF link tests passed: real clicks, hover, internal destination, external/plain URL, blocked launch, drag, single-page layout and rotated links.")


if __name__ == "__main__":
    import tempfile
    from PySide6.QtWidgets import QApplication
    import app
    with tempfile.TemporaryDirectory() as temp:
        os.environ["APPDATA"] = temp
        gui = QApplication([])
        gui.setLayoutDirection(Qt.RightToLeft)
        win = app.setup_theme(gui)
        win.show()
        run_link_tests(gui, win, temp)
        win.close()
