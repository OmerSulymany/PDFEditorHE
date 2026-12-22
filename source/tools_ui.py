# -*- coding: utf-8 -*-
"""
tools_ui.py - חלונות הכלים המתקדמים (QR, חילוץ, דחיסה, מדידה, השוואה, כפילויות,
תיקון, סריקה, תוכן עניינים, ספריית מסמכים).
"""
import os
import sys
import time
import datetime

import pymupdf as fitz
from PySide6.QtCore import Qt, QSize, QTimer, QUrl
from PySide6.QtGui import QPixmap, QImage, QIcon, QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QLineEdit, QPlainTextEdit, QComboBox,
    QSpinBox, QDoubleSpinBox, QCheckBox, QRadioButton, QButtonGroup, QPushButton, QDialogButtonBox, QStackedWidget,
    QWidget, QTabWidget, QListWidget, QListWidgetItem, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem,
    QHeaderView, QAbstractItemView, QFileDialog, QMessageBox, QColorDialog, QGroupBox, QSplitter,
    QCompleter, QMenu, QApplication)

from i18n import T
import i18n
import tools
import cloud
import theme


def _buttons(ok_text=None, cancel_text=None):
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText(ok_text or T("אישור"))
    bb.button(QDialogButtonBox.Ok).setDefault(True)
    bb.button(QDialogButtonBox.Cancel).setText(cancel_text or T("ביטול"))
    return bb


def _close_buttons():
    bb = QDialogButtonBox(QDialogButtonBox.Close)
    bb.button(QDialogButtonBox.Close).setText(T("סגור"))
    return bb


def _png_pixmap(data, max_side=None):
    img = QImage.fromData(data)
    pm = QPixmap.fromImage(img)
    if max_side:
        pm = pm.scaled(max_side, max_side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return pm


def _hint(text):
    l = QLabel(text)
    l.setObjectName("dlgHint")
    l.setWordWrap(True)
    return l


def _title(text):
    l = QLabel(text)
    l.setObjectName("dlgTitle")
    return l


def parse_pages(text, n):
    pages = []
    for part in text.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            pages += list(range(int(a) - 1, int(b)))
        else:
            pages.append(int(part) - 1)
    return sorted({p for p in pages if 0 <= p < n})


def show_in_folder(path):
    if sys.platform == "win32":
        import subprocess
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


def move_to_recycle_bin(path):
    """מעביר לסל המחזור ב-Windows; במערכות אחרות - מחיקה."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                            ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                            ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
            op = SHFILEOPSTRUCTW(None, 3, os.path.abspath(path) + "\0", None, 0x0040 | 0x0010 | 0x0004, False, None, None)
            if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0:
                return
        except Exception:
            pass
    os.remove(path)


# =====================================================================
# 1. QR Code
# =====================================================================
class QRDialog(QDialog):
    KINDS = [("text", "טקסט / קישור"), ("wifi", "רשת Wi-Fi"), ("vcard", "איש קשר (vCard)"),
             ("email", "דוא\"ל"), ("phone", "טלפון")]
    POSITIONS = [("br", "פינה תחתונה ימנית"), ("bl", "פינה תחתונה שמאלית"), ("tr", "פינה עליונה ימנית"),
                 ("tl", "פינה עליונה שמאלית"), ("center", "מרכז העמוד"), ("pick", "בחירת מיקום בגרירה על העמוד…")]

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(T("יצירת קוד QR"))
        self.setMinimumWidth(620)
        self.dark = QColor("#000000")
        root = QHBoxLayout(self)
        left = QVBoxLayout()
        form = QFormLayout()
        self.kind = QComboBox()
        for k, label in self.KINDS:
            self.kind.addItem(T(label), k)
        form.addRow(T("סוג:"), self.kind)
        left.addLayout(form)
        self.stack = QStackedWidget()
        self.f = {}

        def page(fields):
            w = QWidget()
            fl = QFormLayout(w)
            fl.setContentsMargins(0, 0, 0, 0)
            for key, label, ph in fields:
                if key == "text":
                    e = QPlainTextEdit()
                    e.setFixedHeight(80)
                    e.setPlaceholderText(ph)
                    e.textChanged.connect(self._update)
                elif key == "security":
                    e = QComboBox()
                    e.addItems(["WPA", "WEP", "nopass"])
                    e.currentIndexChanged.connect(self._update)
                else:
                    e = QLineEdit()
                    e.setPlaceholderText(ph)
                    e.textChanged.connect(self._update)
                self.f[key] = e
                fl.addRow(T(label), e)
            return w
        self.stack.addWidget(page([("text", "תוכן:", "https://…")]))
        self.stack.addWidget(page([("ssid", "שם הרשת:", ""), ("password", "סיסמה:", ""), ("security", "אבטחה:", "")]))
        self.stack.addWidget(page([("name", "שם:", ""), ("org", "ארגון:", ""), ("phone", "טלפון:", ""),
                                   ("email", "דוא\"ל:", "")]))
        self.stack.addWidget(page([("email2", "כתובת:", "name@example.com")]))
        self.stack.addWidget(page([("phone2", "מספר:", "+972-…")]))
        left.addWidget(self.stack)
        g = QGroupBox(T("מיקום במסמך"))
        gf = QFormLayout(g)
        self.size = QDoubleSpinBox()
        self.size.setRange(1.0, 15.0)
        self.size.setSingleStep(0.5)
        self.size.setValue(float(cloud.get_pref("qr_size_cm", 2.5)))
        self.size.setSuffix(" " + T("ס\"מ"))
        gf.addRow(T("גודל:"), self.size)
        self.pos = QComboBox()
        for k, label in self.POSITIONS:
            self.pos.addItem(T(label), k)
        gf.addRow(T("מיקום:"), self.pos)
        self.pages = QComboBox()
        self.pages.addItems([T("העמוד הנוכחי"), T("כל העמודים"), T("עמודים נבחרים…")])
        self.pages_edit = QLineEdit()
        self.pages_edit.setPlaceholderText("1-3,5")
        self.pages_edit.setVisible(False)
        self.pages.currentIndexChanged.connect(lambda i: self.pages_edit.setVisible(i == 2))
        gf.addRow(T("עמודים:"), self.pages)
        gf.addRow("", self.pages_edit)
        self.caption = QCheckBox(T("הצג את הטקסט מתחת לקוד"))
        gf.addRow("", self.caption)
        self.color_btn = QPushButton(T("צבע הקוד"))
        self.color_btn.clicked.connect(self._pick_color)
        gf.addRow("", self.color_btn)
        left.addWidget(g)
        root.addLayout(left, 3)
        right = QVBoxLayout()
        self.preview = QLabel()
        self.preview.setFixedSize(220, 220)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet("background:white; border-radius:12px; border:1px solid #D2D2D7;")
        right.addWidget(self.preview)
        self.info = _hint("")
        right.addWidget(self.info)
        save_img = QPushButton(T("שמור כתמונה…"))
        save_img.clicked.connect(self._save_png)
        right.addWidget(save_img)
        right.addStretch(1)
        bb = _buttons(T("הוסף למסמך"))
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        right.addWidget(bb)
        root.addLayout(right, 2)
        self.kind.currentIndexChanged.connect(lambda i: (self.stack.setCurrentIndex(i), self._update()))
        self.png = None
        self._update()

    def payload(self):
        k = self.kind.currentData()
        val = lambda key: self.f[key].toPlainText() if isinstance(self.f[key], QPlainTextEdit) else (
            self.f[key].currentText() if isinstance(self.f[key], QComboBox) else self.f[key].text())
        if k == "text":
            return tools.qr_payload("text", {"text": val("text")})
        if k == "wifi":
            return tools.qr_payload("wifi", {"ssid": val("ssid"), "password": val("password"), "security": val("security")})
        if k == "vcard":
            return tools.qr_payload("vcard", {"name": val("name"), "org": val("org"), "phone": val("phone"), "email": val("email")})
        if k == "email":
            return tools.qr_payload("email", {"email": val("email2")})
        return tools.qr_payload("phone", {"phone": val("phone2")})

    def _pick_color(self):
        c = QColorDialog.getColor(self.dark, self, T("צבע הקוד"))
        if c.isValid():
            self.dark = c
            self._update()

    def _update(self):
        data = self.payload().strip()
        if not data or data in ("mailto:", "tel:"):
            self.png = None
            self.preview.setText(T("הזינו תוכן כדי לראות תצוגה מקדימה"))
            self.preview.setWordWrap(True)
            self.info.setText("")
            return
        try:
            self.png = tools.make_qr_png(data, scale=12, dark=self.dark.name())
            self.preview.setPixmap(_png_pixmap(self.png, 200))
            self.info.setText(T("{n} תווים • ניתן לסריקה בכל טלפון", n=len(data)))
        except Exception as e:
            self.png = None
            self.preview.setText(str(e)[:120])

    def _save_png(self):
        if not self.png:
            return
        p, _ = QFileDialog.getSaveFileName(self, T("שמור כתמונה…"), "qr.png", "PNG (*.png)")
        if p:
            with open(p, "wb") as f:
                f.write(tools.make_qr_png(self.payload(), scale=20, dark=self.dark.name()))

    def _ok(self):
        if not self.png:
            return
        cloud.set_pref("qr_size_cm", self.size.value())
        self.accept()

    def result_params(self):
        n, cur = self.win.pdf.page_count, self.win.cur
        i = self.pages.currentIndex()
        pages = [cur] if i == 0 else list(range(n)) if i == 1 else parse_pages(self.pages_edit.text(), n)
        cap = ""
        if self.caption.isChecked():
            cap = self.payload().replace("mailto:", "").replace("tel:", "")
            cap = cap.splitlines()[0][:48] if self.kind.currentData() in ("text", "email", "phone") else ""
        return {"png": tools.make_qr_png(self.payload(), scale=16, dark=self.dark.name()),
                "size_pt": self.size.value() / 2.54 * 72, "position": self.pos.currentData(),
                "pages": pages or [cur], "caption": cap}


# =====================================================================
# 2. חילוץ תמונות וקישורים
# =====================================================================
class ExtractDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        doc = win.pdf.doc
        self.setWindowTitle(T("חילוץ תמונות וקישורים"))
        self.resize(820, 560)
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        # --- תמונות
        w = QWidget()
        v = QVBoxLayout(w)
        self.images = tools.list_images(doc)
        v.addWidget(_hint(T("נמצאו {n} תמונות במסמך (ללא כפילויות). סמנו תמונות לשמירה, או שמרו את כולן.", n=len(self.images))))
        self.img_list = QListWidget()
        self.img_list.setViewMode(QListWidget.IconMode)
        self.img_list.setIconSize(QSize(130, 130))
        self.img_list.setResizeMode(QListWidget.Adjust)
        self.img_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.img_list.setSpacing(8)
        self.img_list.setMovement(QListWidget.Static)
        for it in self.images[:400]:
            try:
                pm = _png_pixmap(tools.image_thumb_png(doc, it["xref"]), 130)
            except Exception:
                pm = QPixmap()
            li = QListWidgetItem(QIcon(pm), f"{T('עמוד {n}', n=it['page'] + 1)}\n{it['width']}×{it['height']}")
            li.setData(Qt.UserRole, it)
            self.img_list.addItem(li)
        self.img_list.itemDoubleClicked.connect(lambda li: self.win.goto_page(li.data(Qt.UserRole)["page"]))
        v.addWidget(self.img_list, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel(T("פורמט:")))
        self.fmt = QComboBox()
        self.fmt.addItem(T("מקורי (ללא המרה)"), "original")
        self.fmt.addItem("PNG", "png")
        self.fmt.addItem("JPG", "jpg")
        row.addWidget(self.fmt)
        row.addStretch(1)
        b1 = QPushButton(T("שמור נבחרות…"))
        b1.clicked.connect(lambda: self._save(True))
        b2 = QPushButton(T("שמור הכל…"))
        b2.setObjectName("primary")
        b2.clicked.connect(lambda: self._save(False))
        row.addWidget(b1)
        row.addWidget(b2)
        v.addLayout(row)
        tabs.addTab(w, T("תמונות ({n})", n=len(self.images)))
        # --- קישורים
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        self.links = tools.extract_links(doc)
        v2.addWidget(_hint(T("קישורים לחיצים וכתובות אינטרנט / דוא\"ל שמופיעים בטקסט. לחיצה כפולה מעבירה לעמוד.")))
        self.tbl = QTableWidget(len(self.links), 4)
        self.tbl.setHorizontalHeaderLabels([T("עמוד"), T("סוג"), T("יעד"), T("טקסט")])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        for r, l in enumerate(self.links):
            for c, val in enumerate((str(l["page"] + 1), l["type"], l["target"], l["text"])):
                self.tbl.setItem(r, c, QTableWidgetItem(val))
        self.tbl.resizeColumnsToContents()
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl.cellDoubleClicked.connect(lambda r, c: self.win.goto_page(self.links[r]["page"]))
        v2.addWidget(self.tbl, 1)
        row2 = QHBoxLayout()
        for text, slot in ((T("פתח קישור"), self._open_link), (T("העתק"), self._copy_links)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row2.addWidget(b)
        row2.addStretch(1)
        b3 = QPushButton(T("ייצוא ל-CSV (Excel)…"))
        b3.setObjectName("primary")
        b3.clicked.connect(self._export_csv)
        row2.addWidget(b3)
        v2.addLayout(row2)
        tabs.addTab(w2, T("קישורים ({n})", n=len(self.links)))
        bb = _close_buttons()
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _save(self, selected_only):
        items = [li.data(Qt.UserRole) for li in self.img_list.selectedItems()] if selected_only else self.images
        if not items:
            return
        d = QFileDialog.getExistingDirectory(self, T("בחר תיקייה לשמירת התמונות"))
        if not d:
            return
        doc = self.win.pdf.doc
        fmt = self.fmt.currentData()
        self.win.run_bg(tools.extract_images, lambda files: (
            QMessageBox.information(self, T("חילוץ תמונות וקישורים"), T("נשמרו {n} תמונות ✔", n=len(files))),
            show_in_folder(files[0]) if files else None), None, doc, d, items, fmt, busy_text=T("שומר תמונות…"))

    def _rows(self):
        rows = sorted({i.row() for i in self.tbl.selectedIndexes()})
        return rows or list(range(len(self.links)))

    def _open_link(self):
        rows = sorted({i.row() for i in self.tbl.selectedIndexes()})
        if rows:
            t = self.links[rows[0]]["target"]
            if t.startswith(("http", "mailto:")):
                QDesktopServices.openUrl(QUrl(t))
            else:
                self.win.goto_page(self.links[rows[0]]["page"])

    def _copy_links(self):
        QGuiApplication.clipboard().setText("\n".join(self.links[r]["target"] for r in self._rows()))
        self.win.status.showMessage(T("הועתק ✔"), 2500)

    def _export_csv(self):
        base = os.path.splitext(self.win.pdf.display_name)[0] + "_links.csv"
        p, _ = QFileDialog.getSaveFileName(self, T("ייצוא ל-CSV (Excel)…"), os.path.join(self.win._last_dir(), base), "CSV (*.csv)")
        if p:
            tools.links_to_csv(self.links, p)
            self.win.status.showMessage(T("יוצא ✔"), 3000)


# =====================================================================
# 3. דחיסה
# =====================================================================
class CompressDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.result = None
        self.setWindowTitle(T("דחיסת קובץ"))
        self.setMinimumWidth(500)
        lay = QVBoxLayout(self)
        self.src = win.pdf.plain_bytes()
        lay.addWidget(_title(T("גודל נוכחי: {s}", s=tools.human_size(len(self.src)))))
        g = QGroupBox(T("איכות"))
        gl = QVBoxLayout(g)
        self.grp = QButtonGroup(self)
        self.radios = {}
        for k, p in tools.COMPRESS_PRESETS.items():
            r = QRadioButton(T(p["label"]))
            self.grp.addButton(r)
            self.radios[k] = r
            gl.addWidget(r)
        self.r_custom = QRadioButton(T("מותאם אישית"))
        self.grp.addButton(self.r_custom)
        gl.addWidget(self.r_custom)
        row = QHBoxLayout()
        self.dpi = QSpinBox()
        self.dpi.setRange(50, 600)
        self.dpi.setValue(150)
        self.dpi.setSuffix(" DPI")
        self.q = QSpinBox()
        self.q.setRange(10, 100)
        self.q.setValue(70)
        self.q.setPrefix(T("איכות JPEG") + " ")
        row.addWidget(self.dpi)
        row.addWidget(self.q)
        gl.addLayout(row)
        self.radios["ebook"].setChecked(True)
        self.grp.buttonToggled.connect(lambda *_: self._sync())
        lay.addWidget(g)
        g2 = QGroupBox(T("אפשרויות נוספות"))
        g2l = QVBoxLayout(g2)
        self.gray = QCheckBox(T("המר תמונות לגווני אפור"))
        self.meta = QCheckBox(T("הסר מאפייני מסמך (מחבר, תוכנה וכו')"))
        self.annots = QCheckBox(T("הסר הערות וסימונים"))
        for c in (self.gray, self.meta, self.annots):
            g2l.addWidget(c)
        lay.addWidget(g2)
        self.res_lbl = QLabel("")
        self.res_lbl.setObjectName("bigNumber")
        self.res_lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.res_lbl)
        row2 = QHBoxLayout()
        self.b_run = QPushButton(T("דחוס"))
        self.b_run.setObjectName("primary")
        self.b_run.clicked.connect(self._run)
        self.b_apply = QPushButton(T("החל על המסמך"))
        self.b_apply.clicked.connect(self._apply)
        self.b_copy = QPushButton(T("שמור כעותק…"))
        self.b_copy.clicked.connect(self._save_copy)
        for b in (self.b_apply, self.b_copy):
            b.setEnabled(False)
        row2.addWidget(self.b_run)
        row2.addStretch(1)
        row2.addWidget(self.b_copy)
        row2.addWidget(self.b_apply)
        lay.addLayout(row2)
        bb = _close_buttons()
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._sync()

    def _sync(self):
        c = self.r_custom.isChecked()
        self.dpi.setEnabled(c)
        self.q.setEnabled(c)

    def _preset(self):
        for k, r in self.radios.items():
            if r.isChecked():
                return k
        return "custom"

    def _run(self):
        p = self._preset()
        kw = dict(gray=self.gray.isChecked(), strip_meta=self.meta.isChecked(), remove_annots=self.annots.isChecked())
        if p == "custom":
            kw.update(dpi=self.dpi.value(), quality=self.q.value())
            p = "ebook"
        self.win.run_bg(lambda: tools.compress_bytes(self.src, p, **kw), self._done, None,
                        busy_text=T("דוחס… (במסמכים גדולים זה עשוי לקחת זמן)"))

    def _done(self, res):
        self.result = res
        data, a, b = res
        pct = 100 - (b * 100 / a) if a else 0
        if b >= a:
            self.res_lbl.setText(T("הקובץ כבר דחוס – לא נמצא מה להקטין"))
        else:
            self.res_lbl.setText(f"{tools.human_size(a)}  →  {tools.human_size(b)}   (−{pct:.0f}%)")
        for b_ in (self.b_apply, self.b_copy):
            b_.setEnabled(b < a)

    def _apply(self):
        if self.result:
            self.win.pdf.replace_doc(fitz.open(stream=self.result[0], filetype="pdf"))
            self.win.refresh(all_thumbs=True)
            self.win.reload_bookmarks()
            self.win.status.showMessage(T("המסמך נדחס – שמרו כדי לעדכן את הקובץ (Ctrl+Z לביטול)"), 6000)
            self.accept()

    def _save_copy(self):
        if not self.result:
            return
        base = os.path.splitext(self.win.pdf.display_name)[0] + "_compressed.pdf"
        p, _ = QFileDialog.getSaveFileName(self, T("שמור כעותק…"), os.path.join(self.win._last_dir(), base), "PDF (*.pdf)")
        if p:
            with open(p, "wb") as f:
                f.write(self.result[0])
            self.win.status.showMessage(T("נשמר ✔"), 3000)


# =====================================================================
# 4. קנה מידה למדידות
# =====================================================================
class ScaleDialog(QDialog):
    COMMON = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000]

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.calibrate = False
        self.setWindowTitle(T("קנה מידה למדידות"))
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        lay.addWidget(_hint(T("קבעו את קנה המידה של השרטוט. כל המדידות יחושבו לפיו.")))
        sc = win.scale
        form = QFormLayout()
        row = QHBoxLayout()
        row.addWidget(QLabel("1 :"))
        self.ratio = QDoubleSpinBox()
        self.ratio.setRange(0.001, 1000000)
        self.ratio.setDecimals(2)
        self.ratio.setValue(sc.ratio)
        row.addWidget(self.ratio, 1)
        self.common = QComboBox()
        self.common.addItem(T("נפוצים…"))
        for c in self.COMMON:
            self.common.addItem(f"1:{c}", c)
        self.common.activated.connect(lambda i: i and self.ratio.setValue(self.common.itemData(i)))
        row.addWidget(self.common)
        form.addRow(T("קנה מידה:"), row)
        self.unit = QComboBox()
        for u, label in (("mm", "מילימטר (mm)"), ("cm", "סנטימטר (cm)"), ("m", "מטר (m)"), ("km", "קילומטר (km)"),
                         ("in", "אינץ' (in)"), ("ft", "רגל (ft)")):
            self.unit.addItem(T(label), u)
        self.unit.setCurrentIndex(self.unit.findData(sc.unit))
        form.addRow(T("יחידות:"), self.unit)
        lay.addLayout(form)
        cal = QPushButton(T("כיול לפי מידה ידועה בשרטוט…"))
        cal.clicked.connect(self._cal)
        lay.addWidget(cal)
        lay.addWidget(_hint(T("בכיול משרטטים קו על אורך ידוע (למשל קיר של 5 מ') ומזינים את האורך האמיתי.")))
        self.to_doc = QCheckBox(T("הוסף כל מדידה למסמך כהערה קבועה"))
        self.to_doc.setChecked(bool(cloud.get_pref("measure_to_doc", False)))
        lay.addWidget(self.to_doc)
        bb = _buttons()
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _cal(self):
        self.calibrate = True
        self.accept()

    def apply(self):
        self.win.scale = tools.Scale(self.ratio.value(), self.unit.currentData())
        cloud.set_pref("measure_scale", self.win.scale.to_dict())
        cloud.set_pref("measure_to_doc", self.to_doc.isChecked())


class CalibrateDialog(QDialog):
    def __init__(self, win, paper_pts):
        super().__init__(win)
        self.setWindowTitle(T("כיול קנה מידה"))
        lay = QVBoxLayout(self)
        lay.addWidget(_hint(T("הקו ששורטט באורך {mm} מ\"מ על הנייר. מה האורך שלו במציאות?",
                              mm=f"{paper_pts * tools.PT_TO_MM:.1f}")))
        row = QHBoxLayout()
        self.val = QDoubleSpinBox()
        self.val.setRange(0.0001, 1e9)
        self.val.setDecimals(3)
        self.val.setValue(1.0)
        self.unit = QComboBox()
        for u in ("mm", "cm", "m", "km", "in", "ft"):
            self.unit.addItem(u, u)
        self.unit.setCurrentIndex(self.unit.findData(win.scale.unit))
        row.addWidget(self.val, 1)
        row.addWidget(self.unit)
        lay.addLayout(row)
        bb = _buttons()
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.val.setFocus()
        self.val.selectAll()


# =====================================================================
# 5. השוואת גרסאות
# =====================================================================
class CompareDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.result = None
        self.report = None
        self.setWindowTitle(T("השוואת גרסאות"))
        self.resize(640, 520)
        lay = QVBoxLayout(self)
        lay.addWidget(_hint(T("השוואת המסמך הפתוח לגרסה אחרת שלו: טקסט שנוסף או הוסר, ושינויים חזותיים (תמונות, שרטוטים).")))
        row = QHBoxLayout()
        self.path = QLineEdit()
        self.path.setPlaceholderText(T("בחרו את הגרסה האחרת…"))
        b = QPushButton(T("עיון…"))
        b.clicked.connect(self._browse)
        row.addWidget(self.path, 1)
        row.addWidget(b)
        lay.addLayout(row)
        self.r_other_old = QRadioButton(T("הקובץ שנבחר הוא הגרסה הישנה (המקור)"))
        self.r_cur_old = QRadioButton(T("המסמך הפתוח הוא הגרסה הישנה (המקור)"))
        self.r_other_old.setChecked(True)
        lay.addWidget(self.r_other_old)
        lay.addWidget(self.r_cur_old)
        self.visual = QCheckBox(T("השוואה חזותית (תמונות ושרטוטים)"))
        self.visual.setChecked(True)
        lay.addWidget(self.visual)
        run = QPushButton(T("השווה"))
        run.setObjectName("primary")
        run.clicked.connect(self._run)
        lay.addWidget(run, 0, Qt.AlignLeft if i18n.is_rtl() else Qt.AlignRight)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self._goto)
        lay.addWidget(self.list, 1)
        row2 = QHBoxLayout()
        self.b_open = QPushButton(T("פתח דו\"ח השוואה בחלון חדש"))
        self.b_open.clicked.connect(self._open_report)
        self.b_save = QPushButton(T("שמור דו\"ח…"))
        self.b_save.clicked.connect(self._save_report)
        for b_ in (self.b_open, self.b_save):
            b_.setEnabled(False)
            row2.addWidget(b_)
        row2.addStretch(1)
        lay.addLayout(row2)
        bb = _close_buttons()
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _browse(self):
        p, _ = QFileDialog.getOpenFileName(self, T("בחרו את הגרסה האחרת…"), self.win._last_dir(), "PDF (*.pdf)")
        if p:
            self.path.setText(p)

    def _run(self):
        p = self.path.text().strip()
        if not os.path.isfile(p):
            return
        cur = fitz.open(stream=self.win.pdf.plain_bytes(), filetype="pdf")
        try:
            other = fitz.open(p)
            if other.needs_pass:
                raise RuntimeError(T("המסמך מוגן בסיסמה"))
        except Exception as e:
            QMessageBox.warning(self, T("השוואת גרסאות"), str(e))
            return
        a, b = (other, cur) if self.r_other_old.isChecked() else (cur, other)
        names = (os.path.basename(p), self.win.pdf.display_name) if self.r_other_old.isChecked() else \
            (self.win.pdf.display_name, os.path.basename(p))
        self._ab, self._names = (a, b), names
        visual = self.visual.isChecked()
        self.win.run_bg(lambda: tools.compare_docs(a, b, visual=visual), self._done, None, busy_text=T("משווה…"))

    def _done(self, res):
        self.result = res
        s = res["summary"]
        self.summary.setText(T("עמודים שהשתנו: {n}", n=s["changed_pages"]) + "   •   " +
                             T("שורות שנוספו: {n}", n=s["added_lines"]) + "   •   " +
                             T("שורות שהוסרו: {n}", n=s["removed_lines"]) +
                             ("" if s["pages_a"] == s["pages_b"] else "   •   " +
                              T("מספר עמודים: {a} → {b}", a=s["pages_a"], b=s["pages_b"])))
        self.list.clear()
        for pg in res["pages"]:
            if pg["status"] == "same":
                continue
            if pg["status"] == "added_page":
                txt = T("עמוד {n}: עמוד חדש", n=pg["page"] + 1)
            elif pg["status"] == "removed_page":
                txt = T("עמוד {n}: העמוד הוסר", n=pg["page"] + 1)
            else:
                txt = T("עמוד {n}: נוספו {a}, הוסרו {r}, שינוי חזותי {v}%", n=pg["page"] + 1, a=len(pg["added"]),
                        r=len(pg["removed"]), v=f"{pg['visual_pct']:.1f}")
                for t_, _ in pg["added"][:3]:
                    txt += "\n   + " + t_[:90]
                for t_, _ in pg["removed"][:3]:
                    txt += "\n   − " + t_[:90]
            li = QListWidgetItem(txt)
            li.setData(Qt.UserRole, pg["page"])
            self.list.addItem(li)
        if not self.list.count():
            self.list.addItem(T("לא נמצאו הבדלים – הגרסאות זהות ✔"))
        import tempfile
        self.report = os.path.join(tempfile.gettempdir(), f"compare_{int(time.time())}.pdf")
        tools.compare_report_pdf(self._ab[0], self._ab[1], res, self.report, *self._names)
        for b_ in (self.b_open, self.b_save):
            b_.setEnabled(s["changed_pages"] > 0)

    def _goto(self, li):
        p = li.data(Qt.UserRole)
        if p is not None and p < self.win.pdf.page_count:
            self.win.goto_page(p)

    def _open_report(self):
        if self.report:
            self.win.open_in_new_window(self.report)

    def _save_report(self):
        if not self.report:
            return
        p, _ = QFileDialog.getSaveFileName(self, T("שמור דו\"ח…"), T("דו\"ח השוואה") + ".pdf", "PDF (*.pdf)")
        if p:
            import shutil
            shutil.copy(self.report, p)


# =====================================================================
# 6. כפילויות
# =====================================================================
class DuplicatesDialog(QDialog):
    KIND = {"exact": "זהים לגמרי", "same_text": "אותו תוכן", "similar": "דומים מאוד ({p}%)"}

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(T("חיפוש כפילויות"))
        self.resize(700, 520)
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        # --- עמודים במסמך
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(_hint(T("עמודים זהים או כמעט זהים בתוך המסמך הפתוח (לפי טקסט ומראה).")))
        b = QPushButton(T("חפש עמודים כפולים"))
        b.setObjectName("primary")
        b.clicked.connect(self._find_pages)
        b.setEnabled(win.pdf.doc is not None)
        v.addWidget(b, 0, Qt.AlignLeft if i18n.is_rtl() else Qt.AlignRight)
        self.pages_tree = QTreeWidget()
        self.pages_tree.setHeaderHidden(True)
        self.pages_tree.itemDoubleClicked.connect(lambda it, c: it.data(0, Qt.UserRole) is not None and
                                                  self.win.goto_page(it.data(0, Qt.UserRole)))
        v.addWidget(self.pages_tree, 1)
        self.del_pages = QPushButton(T("מחק את העותקים (השאר את הראשון)"))
        self.del_pages.setEnabled(False)
        self.del_pages.clicked.connect(self._delete_pages)
        v.addWidget(self.del_pages, 0, Qt.AlignLeft if i18n.is_rtl() else Qt.AlignRight)
        tabs.addTab(w, T("עמודים במסמך"))
        # --- קבצים בתיקייה
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        v2.addWidget(_hint(T("מסמכי PDF כפולים בתיקייה: עותקים זהים, אותו תוכן בשמירה אחרת, או גרסאות דומות מאוד.")))
        row = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setText(win._last_dir())
        bb_ = QPushButton(T("עיון…"))
        bb_.clicked.connect(lambda: (lambda d: d and self.folder.setText(d))(
            QFileDialog.getExistingDirectory(self, T("בחירת תיקייה"), self.folder.text())))
        row.addWidget(self.folder, 1)
        row.addWidget(bb_)
        v2.addLayout(row)
        row2 = QHBoxLayout()
        self.recursive = QCheckBox(T("כולל תיקיות משנה"))
        self.recursive.setChecked(True)
        row2.addWidget(self.recursive)
        row2.addWidget(QLabel(T("סף דמיון:")))
        self.sim = QSpinBox()
        self.sim.setRange(50, 100)
        self.sim.setValue(85)
        self.sim.setSuffix("%")
        row2.addWidget(self.sim)
        row2.addStretch(1)
        b2 = QPushButton(T("חפש קבצים כפולים"))
        b2.setObjectName("primary")
        b2.clicked.connect(self._find_files)
        row2.addWidget(b2)
        v2.addLayout(row2)
        self.files_tree = QTreeWidget()
        self.files_tree.setHeaderLabels([T("קובץ"), T("גודל"), T("תיקייה")])
        self.files_tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.files_tree.itemDoubleClicked.connect(self._open_file)
        self.files_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.files_tree.customContextMenuRequested.connect(self._file_menu)
        v2.addWidget(self.files_tree, 1)
        tabs.addTab(w2, T("קבצים בתיקייה"))
        if win.pdf.doc is None:
            tabs.setCurrentIndex(1)
        bb = _close_buttons()
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _find_pages(self):
        doc = fitz.open(stream=self.win.pdf.plain_bytes(), filetype="pdf")
        self.win.run_bg(lambda: tools.duplicate_pages(doc), self._pages_done, None, busy_text=T("מחפש…"))

    def _pages_done(self, groups):
        self.groups = groups
        self.pages_tree.clear()
        if not groups:
            self.pages_tree.addTopLevelItem(QTreeWidgetItem([T("לא נמצאו עמודים כפולים ✔")]))
        for g in groups:
            top = QTreeWidgetItem([T("עמודים {p}", p=", ".join(str(x + 1) for x in g))])
            top.setData(0, Qt.UserRole, g[0])
            for x in g:
                ch = QTreeWidgetItem([T("עמוד {n}", n=x + 1)])
                ch.setData(0, Qt.UserRole, x)
                top.addChild(ch)
            self.pages_tree.addTopLevelItem(top)
        self.del_pages.setEnabled(bool(groups))

    def _delete_pages(self):
        dups = [x for g in self.groups for x in g[1:]]
        if not dups or QMessageBox.question(self, T("חיפוש כפילויות"),
                                            T("למחוק {n} עמודים כפולים? (Ctrl+Z לביטול)", n=len(dups))) != QMessageBox.Yes:
            return
        self.win.pdf.delete_pages(dups)
        self.win.refresh(all_thumbs=True)
        self.win.reload_bookmarks()
        self._pages_done([])

    def _find_files(self):
        folder = self.folder.text().strip()
        if not os.path.isdir(folder):
            return
        files = []
        for root, _, names in os.walk(folder):
            files += [os.path.join(root, n) for n in names if n.lower().endswith(".pdf")]
            if not self.recursive.isChecked():
                break
        sim = self.sim.value() / 100.0
        self.win.run_bg(lambda: (len(files), tools.duplicate_files(files, sim)), self._files_done, None,
                        busy_text=T("סורק {n} קבצים…", n=len(files)))

    def _files_done(self, res):
        n, groups = res
        self.files_tree.clear()
        if not groups:
            self.files_tree.addTopLevelItem(QTreeWidgetItem([T("נבדקו {n} קבצים – לא נמצאו כפילויות ✔", n=n)]))
        for g in groups:
            label = T(self.KIND[g["kind"]], p=f"{g['score'] * 100:.0f}") if g["kind"] == "similar" else T(self.KIND[g["kind"]])
            top = QTreeWidgetItem([f"{label} • {len(g['files'])}"])
            for f in g["files"]:
                try:
                    size = tools.human_size(os.path.getsize(f))
                except OSError:
                    size = ""
                ch = QTreeWidgetItem([os.path.basename(f), size, tools.ltr(os.path.dirname(f))])
                ch.setData(0, Qt.UserRole, f)
                ch.setToolTip(0, f)
                top.addChild(ch)
            self.files_tree.addTopLevelItem(top)
            top.setExpanded(True)

    def _open_file(self, it, col=0):
        f = it.data(0, Qt.UserRole)
        if f:
            self.win.open_in_new_window(f)

    def _file_menu(self, pos):
        it = self.files_tree.itemAt(pos)
        f = it.data(0, Qt.UserRole) if it else None
        if not f:
            return
        m = QMenu(self)
        m.addAction(T("פתח בחלון חדש"), lambda: self.win.open_in_new_window(f))
        m.addAction(T("הצג בתיקייה"), lambda: show_in_folder(f))
        m.addSeparator()
        m.addAction(T("העבר לסל המחזור"), lambda: self._delete_file(it, f))
        m.exec(self.files_tree.viewport().mapToGlobal(pos))

    def _delete_file(self, it, f):
        if QMessageBox.question(self, T("חיפוש כפילויות"), T("להעביר את \"{name}\" לסל המחזור?", name=os.path.basename(f))) != QMessageBox.Yes:
            return
        try:
            move_to_recycle_bin(f)
            it.parent().removeChild(it)
        except OSError as e:
            QMessageBox.warning(self, T("חיפוש כפילויות"), str(e))


# =====================================================================
# 7. תיקון
# =====================================================================
class RepairResultDialog(QDialog):
    def __init__(self, win, src, out, rep):
        super().__init__(win)
        self.setWindowTitle(T("תיקון קובץ PDF"))
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        ok = rep.get("ok")
        lay.addWidget(_title(T("הקובץ תוקן ✔") if ok else T("לא ניתן היה לתקן את הקובץ")))
        lines = [T("קובץ: {name}", name=os.path.basename(src))]
        if ok:
            lines.append(T("נשמר בשם: {name}", name=os.path.basename(out)))
        if ok:
            lines.append(T("שיטה: {m}", m=rep["method"]))
            lines.append(T("עמודים ששוחזרו: {a} מתוך {b}", a=rep["pages_out"], b=rep["pages_in"]))
            if rep["bad_pages"]:
                lines.append(T("עמודים פגומים שדולגו: {p}", p=", ".join(str(p + 1) for p in rep["bad_pages"][:30])))
        lines += ["• " + n for n in rep["notes"]]
        lay.addWidget(_hint("\n".join(lines)))
        row = QHBoxLayout()
        if ok:
            b1 = QPushButton(T("פתח את הקובץ המתוקן"))
            b1.setObjectName("primary")
            b1.clicked.connect(lambda: (self.accept(), win.load(path=out)))
            b2 = QPushButton(T("הצג בתיקייה"))
            b2.clicked.connect(lambda: show_in_folder(out))
            row.addWidget(b1)
            row.addWidget(b2)
        row.addStretch(1)
        lay.addLayout(row)
        bb = _close_buttons()
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)


# =====================================================================
# 8. סריקה
# =====================================================================
class ScanDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.files = []
        self.setWindowTitle(T("סריקה ממדפסת או מסורק"))
        self.resize(640, 560)
        lay = QVBoxLayout(self)
        self.devices = tools.scanners_available() if sys.platform == "win32" else None
        if sys.platform != "win32":
            lay.addWidget(_hint(T("סריקה ישירה זמינה ב-Windows בלבד. ניתן להוסיף תמונות סרוקות מקבצים.")))
        form = QFormLayout()
        self.dev = QComboBox()
        self.dev.addItem(T("בחירה בחלון הסריקה של Windows"), None)
        for did, name in (self.devices or []):
            self.dev.addItem(name, did)
        form.addRow(T("סורק:"), self.dev)
        self.dpi = QComboBox()
        for k, label in (("draft", "טיוטה (150 DPI)"), ("standard", "רגיל (200 DPI)"), ("high", "גבוה (300 DPI)")):
            self.dpi.addItem(T(label), tools.WIA_DPI[k])
        self.dpi.setCurrentIndex(1)
        form.addRow(T("רזולוציה:"), self.dpi)
        self.color = QComboBox()
        for k, label in (("color", "צבע"), ("gray", "גווני אפור"), ("bw", "שחור-לבן (טקסט)")):
            self.color.addItem(T(label), k)
        form.addRow(T("צבע:"), self.color)
        self.size = QComboBox()
        for k, label in (("auto", "לפי הסריקה"), ("a4", "A4"), ("letter", "Letter")):
            self.size.addItem(T(label), k)
        self.size.setCurrentIndex(1)
        form.addRow(T("גודל עמוד:"), self.size)
        lay.addLayout(form)
        row = QHBoxLayout()
        b_scan = QPushButton(T("סרוק עמוד"))
        b_scan.setObjectName("primary")
        b_scan.clicked.connect(self._scan)
        b_scan.setEnabled(sys.platform == "win32")
        b_files = QPushButton(T("הוסף תמונות מקבצים…"))
        b_files.clicked.connect(self._add_files)
        row.addWidget(b_scan)
        row.addWidget(b_files)
        row.addStretch(1)
        lay.addLayout(row)
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setIconSize(QSize(110, 150))
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setSpacing(8)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        lay.addWidget(_hint(T("גררו לשינוי הסדר • Delete להסרה")))
        lay.addWidget(self.list, 1)
        g = QHBoxLayout()
        self.r_new = QRadioButton(T("מסמך חדש"))
        self.r_append = QRadioButton(T("הוסף לסוף המסמך הפתוח"))
        self.r_new.setChecked(True)
        self.r_append.setEnabled(win.pdf.doc is not None)
        g.addWidget(self.r_new)
        g.addWidget(self.r_append)
        g.addStretch(1)
        lay.addLayout(g)
        bb = _buttons(T("צור PDF"))
        bb.accepted.connect(self._done)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Delete:
            for li in self.list.selectedItems():
                self.list.takeItem(self.list.row(li))
            return
        super().keyPressEvent(ev)

    def _add_item(self, path):
        pm = QPixmap(path)
        if pm.isNull():
            return
        li = QListWidgetItem(QIcon(pm.scaled(110, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)),
                             str(self.list.count() + 1))
        li.setData(Qt.UserRole, path)
        self.list.addItem(li)

    def _scan(self):
        did, dpi, color = self.dev.currentData(), self.dpi.currentData(), self.color.currentData()

        def done(path):
            if path:
                self._add_item(path)
                if QMessageBox.question(self, T("סריקה ממדפסת או מסורק"), T("לסרוק עמוד נוסף?")) == QMessageBox.Yes:
                    QTimer.singleShot(50, self._scan)

        self.win.run_bg(lambda: tools.wia_scan(did, dpi, color, show_ui=did is None), done,
                        lambda m: QMessageBox.warning(self, T("סריקה ממדפסת או מסורק"), m),
                        busy_text=T("ממתין לסורק…"))

    def _add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, T("הוסף תמונות מקבצים…"), self.win._last_dir(),
                                                T("תמונות") + " (*.png *.jpg *.jpeg *.tif *.tiff *.bmp)")
        for p in paths:
            self._add_item(p)

    def _done(self):
        paths = [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]
        if not paths:
            return
        doc = tools.images_to_pdf(paths, self.size.currentData(), self.dpi.currentData())
        if self.r_append.isChecked() and self.win.pdf.doc:
            self.win.pdf.merge(other_bytes=doc.tobytes())
            self.win.refresh(all_thumbs=True)
            self.win.goto_page(self.win.pdf.page_count - len(paths))
        else:
            self.win.load(data=doc.tobytes(garbage=3, deflate=True), name=T("סריקה") + time.strftime(" %Y-%m-%d %H-%M") + ".pdf")
            self.win.pdf.modified = True
            self.win._update_title()
        self.accept()


# =====================================================================
# 9. תוכן עניינים מקושר
# =====================================================================
class TocDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(T("יצירת תוכן עניינים מקושר"))
        self.resize(620, 560)
        lay = QVBoxLayout(self)
        lay.addWidget(_hint(T("נוצר עמוד \"תוכן עניינים\" בתחילת המסמך, וכל שורה בו היא קישור לחיץ לעמוד המתאים.")))
        self.bms = win.pdf.get_bookmarks()
        row = QHBoxLayout()
        self.r_bm = QRadioButton(T("לפי הסימניות ({n})", n=len(self.bms)))
        self.r_auto = QRadioButton(T("זיהוי כותרות אוטומטי"))
        (self.r_bm if self.bms else self.r_auto).setChecked(True)
        self.r_bm.setEnabled(bool(self.bms))
        row.addWidget(self.r_bm)
        row.addWidget(self.r_auto)
        row.addStretch(1)
        row.addWidget(QLabel(T("רמות:")))
        self.levels = QSpinBox()
        self.levels.setRange(1, 4)
        self.levels.setValue(2)
        row.addWidget(self.levels)
        lay.addLayout(row)
        form = QFormLayout()
        self.title = QLineEdit(T("תוכן עניינים"))
        form.addRow(T("כותרת:"), self.title)
        lay.addLayout(form)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([T("כותרת"), T("עמוד")])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        lay.addWidget(_hint(T("בטלו סימון של שורות מיותרות • לחיצה כפולה לעריכת כותרת")))
        lay.addWidget(self.tree, 1)
        self.make_bm = QCheckBox(T("צור גם סימניות לפי תוכן העניינים"))
        self.make_bm.setChecked(True)
        lay.addWidget(self.make_bm)
        bb = _buttons(T("צור תוכן עניינים"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._auto = None
        for w in (self.r_bm, self.r_auto):
            w.toggled.connect(self._fill)
        self.levels.valueChanged.connect(self._fill)
        self._fill()

    def _source(self):
        if self.r_bm.isChecked():
            return [b for b in self.bms if b["page"] >= 0]
        if self._auto is None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                self._auto = tools.detect_headings(self.win.pdf.doc)
            finally:
                QApplication.restoreOverrideCursor()
        return self._auto

    def _fill(self, *_):
        self.tree.clear()
        maxl = self.levels.value()
        for e in self._source():
            if e["level"] > maxl:
                continue
            it = QTreeWidgetItem(["    " * (e["level"] - 1) + e["title"], str(e["page"] + 1)])
            it.setData(0, Qt.UserRole, e)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            it.setCheckState(0, Qt.Checked)
            self.tree.addTopLevelItem(it)
        if not self.tree.topLevelItemCount():
            self.tree.addTopLevelItem(QTreeWidgetItem([T("לא נמצאו כותרות – נסו להוסיף סימניות")]))

    def entries(self):
        out = []
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            e = it.data(0, Qt.UserRole)
            if e and it.checkState(0) == Qt.Checked:
                out.append({**e, "title": it.text(0).strip()})
        return out


# =====================================================================
# 10. ספריית מסמכים
# =====================================================================
class LibraryWindow(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(T("ספריית מסמכים"))
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.resize(1100, 680)
        self.lib = tools.Library(os.path.join(cloud.APP_DIR, "library.db"))
        self.filter = {"kind": "all", "value": None}
        self.current = None
        root = QVBoxLayout(self)
        # סרגל עליון
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(T("חיפוש לפי שם, תגית, הערה או תוכן…"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda *_: self._timer.start(250))
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.reload)
        top.addWidget(self.search, 1)
        for text, slot, primary in ((T("הוסף קבצים…"), self._add_files, False), (T("הוסף תיקייה…"), self._add_folder, False),
                                    (T("הוסף את המסמך הפתוח"), self._add_current, True)):
            b = QPushButton(text)
            if primary:
                b.setObjectName("primary")
            b.clicked.connect(slot)
            top.addWidget(b)
        self.b_cur = top.itemAt(top.count() - 1).widget()
        self.b_cur.setEnabled(bool(win.pdf.doc and win.pdf.path))
        root.addLayout(top)
        split = QSplitter(Qt.Horizontal)
        root.addWidget(split, 1)
        # צד: קטגוריות ותגיות
        self.side = QTreeWidget()
        self.side.setHeaderHidden(True)
        self.side.setObjectName("bookmarks")
        self.side.itemClicked.connect(self._side_clicked)
        self.side.setMinimumWidth(190)
        split.addWidget(self.side)
        # טבלה
        self.tbl = QTableWidget(0, 7)
        self.tbl.setHorizontalHeaderLabels(["★", T("שם"), T("קטגוריה"), T("תגיות"), T("עמודים"), T("גודל"), T("עודכן")])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl.setSortingEnabled(True)
        hh = self.tbl.horizontalHeader()
        for c in range(7):
            hh.setSectionResizeMode(c, QHeaderView.Stretch if c == 1 else QHeaderView.ResizeToContents)
        self.tbl.itemSelectionChanged.connect(self._selected)
        self.tbl.cellDoubleClicked.connect(lambda r, c: self._open())
        self.tbl.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tbl.customContextMenuRequested.connect(self._menu)
        split.addWidget(self.tbl)
        # פרטים
        det = QWidget()
        dl = QVBoxLayout(det)
        self.thumb = QLabel()
        self.thumb.setFixedHeight(220)
        self.thumb.setAlignment(Qt.AlignCenter)
        dl.addWidget(self.thumb)
        form = QFormLayout()
        self.e_title = QLineEdit()
        self.e_cat = QComboBox()
        self.e_cat.setEditable(True)
        self.e_tags = QLineEdit()
        self.e_tags.setPlaceholderText(T("מופרדות בפסיק: חוזים, 2026, דחוף"))
        self.e_notes = QPlainTextEdit()
        self.e_notes.setFixedHeight(70)
        self.e_fav = QCheckBox(T("מועדף ★"))
        form.addRow(T("שם:"), self.e_title)
        form.addRow(T("קטגוריה:"), self.e_cat)
        form.addRow(T("תגיות:"), self.e_tags)
        form.addRow(T("הערות:"), self.e_notes)
        form.addRow("", self.e_fav)
        dl.addLayout(form)
        self.path_lbl = _hint("")
        dl.addWidget(self.path_lbl)
        row = QHBoxLayout()
        self.b_save = QPushButton(T("שמור"))
        self.b_save.setObjectName("primary")
        self.b_save.clicked.connect(self._save_meta)
        self.b_open = QPushButton(T("פתח"))
        self.b_open.clicked.connect(self._open)
        row.addWidget(self.b_open)
        row.addStretch(1)
        row.addWidget(self.b_save)
        dl.addLayout(row)
        dl.addStretch(1)
        det.setMinimumWidth(280)
        split.addWidget(det)
        split.setSizes([200, 600, 300])
        self.count_lbl = _hint("")
        root.addWidget(self.count_lbl)
        self._enable_details(False)
        self.reload()
        if self.tbl.rowCount():
            self.tbl.setCurrentCell(0, 1)

    def closeEvent(self, e):
        self.lib.close()
        super().closeEvent(e)

    def reject(self):
        self.lib.close()
        super().reject()

    # ---------- רשימות ----------
    def _fill_side(self):
        self.side.blockSignals(True)
        self.side.clear()

        def add(text, kind, value=None, parent=None):
            it = QTreeWidgetItem([text])
            it.setData(0, Qt.UserRole, (kind, value))
            (parent.addChild(it) if parent else self.side.addTopLevelItem(it))
            if self.filter == {"kind": kind, "value": value}:
                self.side.setCurrentItem(it)
            return it
        total = len(self.lib.query())
        add(T("כל המסמכים ({n})", n=total), "all")
        add(T("מועדפים"), "fav")
        add(T("קבצים חסרים"), "missing")
        cats = self.lib.categories()
        if cats:
            c = add(T("קטגוריות"), "none")
            for name, n in cats:
                add(f"{name} ({n})", "cat", name, c)
            c.setExpanded(True)
        tags = self.lib.all_tags()
        if tags:
            t = add(T("תגיות"), "none")
            for name, n in tags:
                add(f"# {name} ({n})", "tag", name, t)
            t.setExpanded(True)
        self.side.blockSignals(False)
        self.e_cat.clear()
        self.e_cat.addItem("")
        self.e_cat.addItems([c for c, _ in cats])
        comp = QCompleter([t for t, _ in tags], self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        self.e_tags.setCompleter(comp)

    def _side_clicked(self, it, col=0):
        kind, value = it.data(0, Qt.UserRole)
        if kind == "none":
            return
        self.filter = {"kind": kind, "value": value}
        self.reload(keep_side=True)

    def reload(self, keep_side=False):
        if not keep_side:
            self._fill_side()
        f = self.filter
        rows = self.lib.query(self.search.text().strip(), category=f["value"] if f["kind"] == "cat" else None,
                              tags=[f["value"]] if f["kind"] == "tag" else (), favorites=f["kind"] == "fav",
                              missing=f["kind"] == "missing")
        self.rows = rows
        self.tbl.setSortingEnabled(False)
        self.tbl.setRowCount(len(rows))
        for r, d in enumerate(rows):
            vals = ["★" if d["favorite"] else "", d["title"], d["category"], ", ".join(d["tags"]), str(d["pages"]),
                    tools.human_size(d["size"]), datetime.datetime.fromtimestamp(d["modified"] or 0).strftime("%Y-%m-%d")]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setData(Qt.UserRole, d["id"])
                if c == 4:
                    it.setData(Qt.DisplayRole, d["pages"])
                if not d["exists"]:
                    it.setForeground(QColor("#FF3B30"))
                    it.setToolTip(T("הקובץ לא נמצא במיקום השמור"))
                self.tbl.setItem(r, c, it)
        self.tbl.setSortingEnabled(True)
        self.count_lbl.setText(T("{n} מסמכים", n=len(rows)) + "   •   " + T("טיפ: לחיצה כפולה פותחת את המסמך"))

    def _selected_ids(self):
        return sorted({self.tbl.item(i.row(), 1).data(Qt.UserRole) for i in self.tbl.selectedIndexes()})

    def _row_by_id(self, i):
        return next((d for d in self.rows if d["id"] == i), None)

    def _enable_details(self, on):
        for w in (self.e_title, self.e_cat, self.e_tags, self.e_notes, self.e_fav, self.b_save, self.b_open):
            w.setEnabled(on)

    def _selected(self):
        ids = self._selected_ids()
        d = self._row_by_id(ids[0]) if len(ids) == 1 else None
        self.current = d
        self._enable_details(d is not None)
        if not d:
            self.thumb.clear()
            self.path_lbl.setText(T("נבחרו {n} מסמכים", n=len(ids)) if ids else "")
            return
        self.e_title.setText(d["title"])
        self.e_cat.setCurrentText(d["category"])
        self.e_tags.setText(", ".join(d["tags"]))
        self.e_notes.setPlainText(d["notes"])
        self.e_fav.setChecked(bool(d["favorite"]))
        self.path_lbl.setText(tools.ltr(d["path"]))
        self.thumb.clear()
        if d["exists"]:
            try:
                doc = fitz.open(d["path"])
                if not doc.needs_pass:
                    pix = doc[0].get_pixmap(matrix=fitz.Matrix(0.4, 0.4))
                    img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
                    self.thumb.setPixmap(QPixmap.fromImage(img).scaled(200, 210, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                else:
                    self.thumb.setPixmap(theme.svg_icon("lock", "#8E8E93", 48))
                doc.close()
            except Exception:
                pass

    # ---------- פעולות ----------
    def _add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, T("הוסף קבצים…"), self.win._last_dir(), "PDF (*.pdf)")
        cat = self.filter["value"] if self.filter["kind"] == "cat" else ""
        for p in paths:
            self.lib.add(p, cat)
        if paths:
            self.reload()

    def _add_folder(self):
        d = QFileDialog.getExistingDirectory(self, T("הוסף תיקייה…"), self.win._last_dir())
        if not d:
            return
        cat = os.path.basename(d)
        db = os.path.join(cloud.APP_DIR, "library.db")
        self.win.run_bg(lambda: tools.Library(db).add_folder(d, cat), lambda n: (
            self.reload(), self.win.status.showMessage(T("נוספו {n} מסמכים לספרייה", n=n), 4000)), None,
            busy_text=T("מוסיף מסמכים…"))

    def _add_current(self):
        if self.win.pdf.path:
            self.lib.add(self.win.pdf.path)
            self.reload()

    def _save_meta(self):
        d = self.current
        if not d:
            return
        self.lib.update(d["id"], title=self.e_title.text().strip() or d["title"], category=self.e_cat.currentText().strip(),
                        notes=self.e_notes.toPlainText(), favorite=int(self.e_fav.isChecked()))
        self.lib.set_tags(d["id"], self.e_tags.text().split(","))
        self.reload()
        self.win.status.showMessage(T("נשמר ✔"), 2500)

    def _open(self):
        d = self.current or (self._row_by_id(self._selected_ids()[0]) if self._selected_ids() else None)
        if d and d["exists"]:
            self.win.load(path=d["path"])
            self.win.raise_()

    def _menu(self, pos):
        ids = self._selected_ids()
        if not ids:
            return
        m = QMenu(self)
        if len(ids) == 1:
            d = self._row_by_id(ids[0])
            m.addAction(T("פתח"), self._open)
            m.addAction(T("הצג בתיקייה"), lambda: show_in_folder(d["path"]))
            m.addSeparator()
        cat_menu = m.addMenu(T("העבר לקטגוריה"))
        for c, _ in self.lib.categories():
            cat_menu.addAction(c, lambda c=c: self._bulk(ids, category=c))
        cat_menu.addAction(T("קטגוריה חדשה…"), lambda: self._bulk_new_cat(ids))
        m.addAction(T("הוסף תגית…"), lambda: self._bulk_tag(ids))
        m.addAction(T("סמן כמועדף"), lambda: self._bulk(ids, favorite=1))
        m.addSeparator()
        m.addAction(T("הסר מהספרייה (הקובץ לא יימחק)"), lambda: self._remove(ids))
        m.exec(self.tbl.viewport().mapToGlobal(pos))

    def _bulk(self, ids, **kw):
        for i in ids:
            self.lib.update(i, **kw)
        self.reload()

    def _bulk_new_cat(self, ids):
        from PySide6.QtWidgets import QInputDialog
        c, ok = QInputDialog.getText(self, T("קטגוריה חדשה…"), T("שם הקטגוריה:"))
        if ok and c.strip():
            self._bulk(ids, category=c.strip())

    def _bulk_tag(self, ids):
        from PySide6.QtWidgets import QInputDialog
        t, ok = QInputDialog.getText(self, T("הוסף תגית…"), T("תגית:"))
        if ok and t.strip():
            for i in ids:
                self.lib.set_tags(i, self.lib.tags_of(i) + [t.strip()])
            self.reload()

    def _remove(self, ids):
        for i in ids:
            self.lib.remove(i)
        self.reload()
