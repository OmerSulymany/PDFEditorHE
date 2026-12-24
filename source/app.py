# -*- coding: utf-8 -*-
"""
עורך PDF עברי - PDF Editor HE  (גרסה 4.0)
צפייה ועריכה של PDF, סימניות, נעילה בסיסמה, מצב כהה, פריסות עמודים, מסך מלא,
הזזת טקסט, המרה ל-Word, ענן, 5 שפות ממשק, כפתורי חלון בסגנון macOS,
וכלים מתקדמים: QR, חילוץ, דחיסה, מדידה, השוואה, כפילויות, תיקון, סריקה, תוכן עניינים, ספרייה.
"""
import os
import sys
import math
import time
import traceback
from collections import OrderedDict

import i18n
from i18n import T
import cloud
import pdf_core
from pdf_core import PdfDocument, has_hebrew
import theme
import tools
import tools_ui
import updates
import external_print

from PySide6.QtCore import (Qt, QRect, QRectF, QPointF, QPoint, Signal, Slot, QThread, QObject, QSize, QTimer,
                            QEvent, QProcess, QTranslator, QLibraryInfo, QLocale, QUrl, QLockFile)
from PySide6.QtGui import (QAction, QActionGroup, QImage, QPixmap, QColor, QPen, QBrush, QIcon, QKeySequence,
                           QPainter, QFont, QGuiApplication, QPolygonF, QDesktopServices)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsRectItem,
    QFileDialog, QMessageBox, QInputDialog, QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QPlainTextEdit, QSpinBox, QCheckBox, QPushButton, QColorDialog, QDialogButtonBox, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QDockWidget, QToolBar, QComboBox, QStatusBar, QMenu, QMenuBar, QRadioButton,
    QProgressDialog, QProgressBar, QAbstractItemView, QToolButton, QGroupBox, QStackedWidget, QWidget, QFrame,
    QSizePolicy, QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator, QHeaderView, QAbstractButton, QSizeGrip)

APP_NAME_KEY = "עורך PDF עברי"
APP_VERSION = "4.1.1"
GAP = 16
MARGIN = 32
PRINT_RECEIVED = "--print-received" in sys.argv
FRAME = 5      # עובי מסגרת השינוי-גודל בחלון בסגנון macOS


def app_name():
    return T(APP_NAME_KEY)


def resource_path(rel):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


# =====================================================================
# תמונות
# =====================================================================
def pix_to_qimage(pix):
    return QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()


def darken_qimage(img):
    try:
        import numpy as np
        img = img.convertToFormat(QImage.Format_RGB888)
        w, h, bpl = img.width(), img.height(), img.bytesPerLine()
        a = np.frombuffer(img.constBits(), np.uint8, count=bpl * h).reshape(h, bpl)[:, :w * 3]
        a = a.reshape(h, w, 3).astype(np.int32)
        y = (a[..., 0] * 77 + a[..., 1] * 150 + a[..., 2] * 29) >> 8
        out = np.clip(a + (255 - 2 * y)[..., None], 0, 255)
        out = np.ascontiguousarray((30 + out * 196 // 255).astype(np.uint8))
        return QImage(out.data, w, h, w * 3, QImage.Format_RGB888).copy()
    except Exception:
        img.invertPixels()
        return img


def pix_to_qpixmap(pix, dpr, dark=False):
    img = pix_to_qimage(pix)
    if dark:
        img = darken_qimage(img)
    pm = QPixmap.fromImage(img)
    pm.setDevicePixelRatio(dpr)
    return pm


# =====================================================================
# עבודה ברקע
# =====================================================================
class Worker(QObject):
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs

    def run(self):
        try:
            self.finished.emit(self.fn(*self.args, **self.kwargs))
        except Exception as e:  # noqa
            traceback.print_exc()
            self.failed.emit(str(e))


class _Bridge(QObject):
    def __init__(self, parent, on_done, on_fail, prog, th):
        super().__init__(parent)
        self.on_done, self.on_fail, self.prog, self.th = on_done, on_fail, prog, th

    @Slot(object)
    def done(self, res):
        self._finish()
        self.on_done(res)

    @Slot(str)
    def fail(self, msg):
        self._finish()
        self.on_fail(msg)

    def _finish(self):
        self.prog.close()
        self.th.quit()
        self.deleteLater()


def run_in_thread(parent, fn, on_done, on_fail, *args, busy_text=None, **kwargs):
    prog = QProgressDialog(busy_text or T("מעבד..."), None, 0, 0, parent)
    prog.setWindowTitle(app_name())
    prog.setWindowModality(Qt.WindowModal)
    prog.setMinimumDuration(0)
    prog.show()
    th = QThread(parent)
    w = Worker(fn, *args, **kwargs)
    w.moveToThread(th)
    th.started.connect(w.run)
    br = _Bridge(parent, on_done, on_fail, prog, th)
    w.finished.connect(br.done, Qt.QueuedConnection)
    w.failed.connect(br.fail, Qt.QueuedConnection)
    th.finished.connect(th.deleteLater)
    parent._workers = getattr(parent, "_workers", [])[-10:] + [(th, w)]
    th.start()


class UpdateJob(QThread):
    progressed = Signal(int)

    def __init__(self, release=None, parent=None):
        super().__init__(parent)
        self.release = release
        self.result = None
        self.error = False
        self.cancelled = False

    def run(self):
        try:
            if self.release is None:
                self.result = updates.check_for_update(APP_VERSION, self.isInterruptionRequested)
            else:
                self.result = updates.download_installer(self.release, self.isInterruptionRequested,
                                                         self.progressed.emit)
        except updates.UpdateCancelled:
            self.cancelled = True
        except Exception:
            # Do not show untrusted remote error text or download credentials.
            self.error = True


class ConvertJob(QThread):
    progressed = Signal(int, str)
    succeeded = Signal(str)
    failed = Signal(str)
    cancelled_sig = Signal()

    def __init__(self, data, path, mode, parent=None):
        super().__init__(parent)
        self.data, self.path, self.mode = data, path, mode
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            m = pdf_core.convert_to_word(self.data, self.path, self.mode,
                                         progress=lambda f, t: self.progressed.emit(int(f * 100), t),
                                         cancelled=lambda: self._cancel)
            self.succeeded.emit(m)
        except pdf_core.ConversionCancelled:
            self.cancelled_sig.emit()
        except Exception as e:  # noqa
            traceback.print_exc()
            self.failed.emit(str(e))


# =====================================================================
# כותרת חלון בסגנון macOS (כפתורי "רמזור")
# =====================================================================
class TrafficLight(QAbstractButton):
    COLORS = {"close": ("#FF5F57", "#E0443E", "#4D0000"),
              "min": ("#FEBC2E", "#DEA123", "#995700"),
              "max": ("#28C840", "#1AAB29", "#006500")}

    def __init__(self, kind, bar):
        super().__init__(bar)
        self.kind, self.bar = kind, bar
        self.setFixedSize(14, 14)
        self.setCursor(Qt.ArrowCursor)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fill, edge, sym = self.COLORS[self.kind]
        active = self.window().isActiveWindow() or self.bar.hover
        if not active:
            fill = edge = self.bar.t.get("light_off", "#DCDCDC")
        if self.isDown():
            fill = QColor(fill).darker(115).name()
        r = QRectF(1, 1, 12, 12)
        p.setPen(QPen(QColor(edge), 0.6))
        p.setBrush(QColor(fill))
        p.drawEllipse(r)
        if self.bar.hover:
            p.setPen(QPen(QColor(sym), 1.2, Qt.SolidLine, Qt.RoundCap))
            c = r.center()
            if self.kind == "close":
                p.drawLine(QPointF(c.x() - 2.6, c.y() - 2.6), QPointF(c.x() + 2.6, c.y() + 2.6))
                p.drawLine(QPointF(c.x() - 2.6, c.y() + 2.6), QPointF(c.x() + 2.6, c.y() - 2.6))
            elif self.kind == "min":
                p.drawLine(QPointF(c.x() - 3.2, c.y()), QPointF(c.x() + 3.2, c.y()))
            else:   # שני משולשים אלכסוניים - כמו ב-macOS
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(sym))
                p.drawPolygon(QPolygonF([QPointF(c.x() - 3, c.y() - 3), QPointF(c.x() + 1.2, c.y() - 3),
                                         QPointF(c.x() - 3, c.y() + 1.2)]))
                p.drawPolygon(QPolygonF([QPointF(c.x() + 3, c.y() + 3), QPointF(c.x() - 1.2, c.y() + 3),
                                         QPointF(c.x() + 3, c.y() - 1.2)]))
        p.end()


class MacTitleBar(QWidget):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.t = theme.LIGHT
        self.hover = False
        self.setObjectName("titleBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(34)
        self.setLayoutDirection(Qt.LeftToRight)      # ב-macOS הכפתורים תמיד בצד שמאל
        lay = QHBoxLayout(self)
        lay.setContentsMargins(13, 0, 13, 0)
        lay.setSpacing(0)
        self.group = QWidget(self)
        self.group.setMouseTracking(True)
        g = QHBoxLayout(self.group)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(8)
        self.btn_close = TrafficLight("close", self)
        self.btn_min = TrafficLight("min", self)
        self.btn_max = TrafficLight("max", self)
        for b in (self.btn_close, self.btn_min, self.btn_max):
            g.addWidget(b)
        self.btn_close.clicked.connect(win.close)
        self.btn_min.clicked.connect(win.showMinimized)
        self.btn_max.clicked.connect(win.toggle_maximized)
        self.group.installEventFilter(self)
        lay.addWidget(self.group)
        lay.addStretch(1)
        self.title = QLabel(self)
        self.title.setObjectName("titleText")
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_tooltips(self):
        self.btn_close.setToolTip(T("סגירה"))
        self.btn_min.setToolTip(T("מזעור"))
        self.btn_max.setToolTip(T("הגדלה / שחזור"))

    def set_title(self, text):
        self.title.setText(text)
        self._place_title()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_title()

    def _place_title(self):
        side = self.group.geometry().right() + 16
        self.title.setGeometry(side, 0, max(0, self.width() - 2 * side), self.height())

    def eventFilter(self, obj, ev):
        if obj is self.group and ev.type() in (QEvent.Enter, QEvent.Leave):
            self.hover = ev.type() == QEvent.Enter
            for b in (self.btn_close, self.btn_min, self.btn_max):
                b.update()
        return False

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.window().windowHandle():
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.win.toggle_maximized()


# =====================================================================
# דיאלוגים
# =====================================================================
def _dlg_buttons(ok_text=None, cancel_text=None):
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText(ok_text or T("אישור"))
    bb.button(QDialogButtonBox.Ok).setDefault(True)
    bb.button(QDialogButtonBox.Cancel).setText(cancel_text or T("ביטול"))
    return bb


class TextDialog(QDialog):
    def __init__(self, parent, title, text="", size=12, color="#000000", bold=False, italic=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        self.edit = QPlainTextEdit(text)
        self.edit.setFont(QFont("Arial", 12))
        self.edit.textChanged.connect(self._dir)
        lay.addWidget(self.edit)
        form = QFormLayout()
        self.size = QSpinBox()
        self.size.setRange(4, 200)
        self.size.setValue(int(round(size)))
        form.addRow(T("גודל גופן:"), self.size)
        self.color = QColor(color)
        self.color_btn = QPushButton()
        self.color_btn.clicked.connect(self._pick)
        self._paint_btn()
        form.addRow(T("צבע:"), self.color_btn)
        row = QHBoxLayout()
        self.bold = QCheckBox(T("מודגש"))
        self.bold.setChecked(bold)
        self.italic = QCheckBox(T("נטוי"))
        self.italic.setChecked(italic)
        row.addWidget(self.bold)
        row.addWidget(self.italic)
        row.addStretch()
        form.addRow(T("סגנון:"), row)
        lay.addLayout(form)
        bb = _dlg_buttons()
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._dir()
        self.edit.setFocus()
        self.edit.selectAll()

    def _dir(self):
        t = self.edit.toPlainText()
        rtl = has_hebrew(t) or (not t and i18n.is_rtl())
        opt = self.edit.document().defaultTextOption()
        opt.setTextDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        opt.setAlignment(Qt.AlignRight if rtl else Qt.AlignLeft)
        self.edit.document().setDefaultTextOption(opt)

    def _pick(self):
        c = QColorDialog.getColor(self.color, self, T("בחר צבע"))
        if c.isValid():
            self.color = c
            self._paint_btn()

    def _paint_btn(self):
        self.color_btn.setText(self.color.name())
        self.color_btn.setStyleSheet(
            f"background:{self.color.name()}; color:{'white' if self.color.lightness() < 128 else 'black'}")

    def values(self):
        return dict(text=self.edit.toPlainText(), size=self.size.value(), color=self.color.name(),
                    bold=self.bold.isChecked(), italic=self.italic.isChecked())


class PasswordDialog(QDialog):
    def __init__(self, parent, mode="set", title=None, message=None, t=None):
        super().__init__(parent)
        self.mode = mode
        default_title = T("נעילת המסמך בסיסמה") if mode == "set" else T("המסמך מוגן בסיסמה")
        self.setWindowTitle(title or default_title)
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(10)
        top = QHBoxLayout()
        ic = QLabel()
        if t:
            ic.setPixmap(theme.svg_icon("lock", t["accent"], 34))
        top.addWidget(ic, 0, Qt.AlignTop)
        tl = QVBoxLayout()
        head = QLabel(title or default_title)
        head.setObjectName("dlgTitle")
        tl.addWidget(head)
        hint = QLabel(message or (T("כל מי שיפתח את הקובץ יתבקש להזין את הסיסמה.\nההצפנה: AES-256.")
                                  if mode == "set" else T("הזן את הסיסמה כדי להמשיך.")))
        hint.setObjectName("dlgHint")
        hint.setWordWrap(True)
        tl.addWidget(hint)
        top.addLayout(tl, 1)
        lay.addLayout(top)
        lay.addSpacing(4)
        self.pw1 = QLineEdit()
        self.pw1.setEchoMode(QLineEdit.Password)
        self.pw1.setPlaceholderText(T("סיסמה"))
        lay.addWidget(self.pw1)
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        self.pw2.setPlaceholderText(T("אימות סיסמה"))
        lay.addWidget(self.pw2)
        self.pw2.setVisible(mode == "set")
        self.show_cb = QCheckBox(T("הצג סיסמה"))
        self.show_cb.toggled.connect(self._toggle_show)
        lay.addWidget(self.show_cb)
        self.err = QLabel("")
        self.err.setObjectName("dlgError")
        lay.addWidget(self.err)
        if mode == "set":
            warn = QLabel(T("חשוב: אם הסיסמה תישכח - לא ניתן יהיה לפתוח את הקובץ."))
            warn.setObjectName("dlgHint")
            warn.setWordWrap(True)
            lay.addWidget(warn)
        bb = _dlg_buttons(T("נעל") if mode == "set" else T("אישור"))
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.pw1.setFocus()

    def _toggle_show(self, on):
        m = QLineEdit.Normal if on else QLineEdit.Password
        self.pw1.setEchoMode(m)
        self.pw2.setEchoMode(m)

    def set_error(self, text):
        self.err.setText(text)
        self.pw1.selectAll()
        self.pw1.setFocus()

    def _ok(self):
        p = self.pw1.text()
        if not p:
            return self.set_error(T("יש להזין סיסמה"))
        if self.mode == "set":
            if len(p) < 4:
                return self.set_error(T("הסיסמה צריכה להכיל לפחות 4 תווים"))
            if p != self.pw2.text():
                return self.set_error(T("הסיסמאות אינן תואמות"))
        self.accept()

    def password(self):
        return self.pw1.text()


class FindReplaceDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle(T("חיפוש והחלפה"))
        self.results, self.idx = [], -1
        lay = QFormLayout(self)
        self.find = QLineEdit()
        self.repl = QLineEdit()
        lay.addRow(T("חפש:"), self.find)
        lay.addRow(T("החלף ב:"), self.repl)
        self.all_pages = QCheckBox(T("בכל העמודים"))
        self.all_pages.setChecked(True)
        lay.addRow("", self.all_pages)
        row = QHBoxLayout()
        for text, slot in ((T("חפש / הבא"), self.find_next), (T("החלף הכל"), self.replace_all), (T("סגור"), self.close)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        lay.addRow(row)
        self.info = QLabel("")
        lay.addRow(self.info)
        self.find.textChanged.connect(self._reset)

    def _reset(self):
        self.results, self.idx = [], -1

    def find_next(self):
        t = self.find.text()
        if not t or not self.win.pdf.doc:
            return
        if not self.results:
            self.results = self.win.pdf.search(t)
            self.idx = -1
        if not self.results:
            self.info.setText(T("לא נמצאו תוצאות"))
            self.win.view.clear_search_hits()
            return
        self.idx = (self.idx + 1) % len(self.results)
        pno, rect = self.results[self.idx]
        self.info.setText(T("תוצאה {i} מתוך {n}", i=self.idx + 1, n=len(self.results)))
        self.win.goto_page(pno)
        self.win.view.set_search_hits(pno, [r for p, r in self.results if p == pno], focus=rect)

    def replace_all(self):
        t = self.find.text()
        if not t or not self.win.pdf.doc:
            return
        n = self.win.pdf.find_replace(t, self.repl.text(), self.all_pages.isChecked(), self.win.cur)
        self._reset()
        self.info.setText(T("בוצעו {n} החלפות", n=n))
        self.win.refresh(all_thumbs=True)


class CloudBrowser(QDialog):
    def __init__(self, parent, client, pick_folder=False):
        super().__init__(parent)
        self.client = client
        self.pick_folder = pick_folder
        self.setWindowTitle("OneDrive / SharePoint - " + (client.user or ""))
        self.resize(620, 480)
        self.stack, self.selected = [], None
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.back_btn = QPushButton(T("חזרה"))
        self.back_btn.clicked.connect(self.go_back)
        self.loc = QComboBox()
        self.loc.addItems([T("הקבצים שלי"), T("משותף איתי"), T("אתרי SharePoint (במעקב)")])
        self.loc.currentIndexChanged.connect(self.load_root)
        self.search = QLineEdit()
        self.search.setPlaceholderText(T("חיפוש PDF ב-OneDrive..."))
        self.search.returnPressed.connect(self.do_search)
        top.addWidget(self.back_btn)
        top.addWidget(self.loc)
        top.addWidget(self.search)
        lay.addLayout(top)
        self.path_lbl = QLabel()
        lay.addWidget(self.path_lbl)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self.activate)
        lay.addWidget(self.list)
        bb = _dlg_buttons(T("שמור כאן") if pick_folder else T("פתח"))
        bb.accepted.connect(self.ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.load_root()

    def _fill(self, items):
        self.list.clear()
        for it in sorted(items, key=lambda i: (not i["is_folder"], i["name"].lower())):
            icon = "📁 " if it["is_folder"] else "📄 "
            extra = "" if it["is_folder"] else f"   ({it.get('size', 0) // 1024:,} KB, {it.get('modified', '')})"
            li = QListWidgetItem(icon + it["name"] + extra)
            li.setData(Qt.UserRole, it)
            self.list.addItem(li)
        self.path_lbl.setText(" / ".join(s[0] for s in self.stack) or self.loc.currentText())
        self.back_btn.setEnabled(bool(self.stack))

    def _call(self, fn, *a):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return fn(*a)
        except Exception as e:
            QMessageBox.warning(self, app_name(), str(e))
            return []
        finally:
            QApplication.restoreOverrideCursor()

    def load_root(self):
        self.stack = []
        i = self.loc.currentIndex()
        fn = self.client.list_children if i == 0 else self.client.shared_with_me if i == 1 else self.client.followed_sites_drives
        self._fill(self._call(fn))

    def open_folder(self, it):
        self.stack.append((it["name"], it.get("drive_id"), it.get("id")))
        self._fill(self._call(self.client.list_children, it.get("drive_id"), it.get("id")))

    def go_back(self):
        if not self.stack:
            return
        self.stack.pop()
        if not self.stack:
            self.load_root()
            return
        _, d, i = self.stack[-1]
        self._fill(self._call(self.client.list_children, d, i))

    def do_search(self):
        q = self.search.text().strip()
        if q:
            self.stack = [(T("חיפוש:") + " " + q, None, None)]
            self._fill(self._call(self.client.search, q))

    def activate(self, li):
        it = li.data(Qt.UserRole)
        if it["is_folder"]:
            self.open_folder(it)
        elif not self.pick_folder:
            self.selected = it
            self.accept()

    def ok(self):
        if self.pick_folder:
            if self.stack:
                _, d, i = self.stack[-1]
                self.selected = {"drive_id": d, "id": i}
            else:
                self.selected = {"drive_id": None, "id": None}
            self.accept()
            return
        li = self.list.currentItem()
        if li:
            self.activate(li)


class CloudSettingsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(T("הגדרות חיבור לענן (Microsoft 365)"))
        self.cfg = cloud.load_config()
        lay = QFormLayout(self)
        info = QLabel(T("לחיבור ישיר ל-OneDrive/SharePoint הארגוני יש לרשום אפליקציה ב-Entra ID (הוראות בקובץ README).\n"
                        "ללא הגדרה ניתן עדיין לפתוח מתיקיות OneDrive המסונכרנות במחשב ומקישורי שיתוף."))
        info.setWordWrap(True)
        lay.addRow(info)
        self.cid = QLineEdit(self.cfg.get("client_id", ""))
        self.cid.setPlaceholderText("xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx")
        self.tenant = QLineEdit(self.cfg.get("tenant", "organizations"))
        lay.addRow("Client ID:", self.cid)
        lay.addRow("Tenant ID:", self.tenant)
        bb = _dlg_buttons(T("שמור"))
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addRow(bb)

    def save(self):
        self.cfg = cloud.load_config()
        self.cfg["client_id"] = self.cid.text().strip()
        self.cfg["tenant"] = self.tenant.text().strip() or "organizations"
        cloud.save_config(self.cfg)
        self.accept()


class WordExportDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(T("המרה ל-Word"))
        lay = QVBoxLayout(self)
        g = QGroupBox(T("שיטת המרה"))
        gl = QVBoxLayout(g)
        self.r_auto = QRadioButton(T("אוטומטי (מומלץ) - שמירת פריסה, ובמקרה של בעיה בעברית מעבר לטקסט זורם"))
        self.r_layout = QRadioButton(T("שמירת פריסה מלאה - טבלאות, תמונות ומיקומים"))
        self.r_flow = QRadioButton(T("טקסט זורם מימין לשמאל - הכי נוח לעריכה בעברית"))
        self.r_auto.setChecked(True)
        for r in (self.r_auto, self.r_layout, self.r_flow):
            gl.addWidget(r)
        lay.addWidget(g)
        self.open_after = QCheckBox(T("פתח את הקובץ ב-Word בסיום"))
        self.open_after.setChecked(True)
        lay.addWidget(self.open_after)
        bb = _dlg_buttons(T("המר"))
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def mode(self):
        return "layout" if self.r_layout.isChecked() else "flow" if self.r_flow.isChecked() else "auto"


class Toast(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAlignment(Qt.AlignCenter)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_text(self, text, ms=1800, bottom=False):
        self.setText(text)
        self.adjustSize()
        p = self.parentWidget()
        x = (p.width() - self.width()) // 2
        y = p.height() - self.height() - 30 if bottom else 26
        self.move(max(0, x), max(0, y))
        self.raise_()
        self.show()
        self._timer.start(ms)


# =====================================================================
# תצוגת המסמך
# =====================================================================
MODES = {   # מפתח: טקסט עברי (מתורגם בזמן התצוגה)
    "select": "יד – גרירת הדף",
    "edit": "עריכה והזזה של טקסט",
    "text": "הוספת טקסט",
    "highlight": "הדגשה (מרקר)",
    "rect": "מלבן",
    "erase": "מחיקת אזור",
    "note": "הערה",
    "image": "הוספת תמונה",
    "measure_dist": "מדידת מרחק",
    "measure_area": "מדידת שטח",
}
EXTRA_MODES = {"qr": "מיקום קוד QR", "measure_cal": "כיול קנה מידה"}
MEASURE_MODES = ("measure_dist", "measure_area", "measure_cal")


def mode_label(m):
    return T(MODES.get(m) or EXTRA_MODES.get(m, ""))


WHEEL_MODES = {
    "scroll": "גלילה רגילה",
    "flip": "דפדוף – כל סיבוב גלגלת מעביר עמוד",
}
DRAG_MODES = {
    "pan": "גרירה מזיזה את הדף (כמו יד)",
    "swipe": "החלקה מדפדפת (כמו בטאבלט)",
}
LAYOUTS = {
    "single": ("עמוד בודד", "layout_single", "Ctrl+4"),
    "continuous": ("גלילה רציפה", "layout_continuous", "Ctrl+5"),
    "two": ("שני עמודים זה לצד זה", "layout_two", "Ctrl+6"),
    "two_continuous": ("שני עמודים – גלילה רציפה", "layout_two_continuous", "Ctrl+7"),
}


class PageView(QGraphicsView):
    clicked = Signal(int, float, float)
    area_selected = Signal(int, object)
    span_moved = Signal(int, object, float, float)
    zoom_at = Signal(float, QPointF)
    page_flip = Signal(int, bool)
    nav = Signal(str)
    visible_page_changed = Signal(int)
    measure_done = Signal(int, object, str)
    link_activated = Signal(object)

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("canvas")
        self.setFrameShape(QFrame.NoFrame)
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setScene(QGraphicsScene(self))
        self.setLayoutDirection(Qt.LeftToRight)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setRenderHint(QPainter.SmoothPixmapTransform, False)
        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self.shadow_color = QColor(0, 0, 0, 55)
        self.page_color = QColor("white")
        self.zoom = 1.5
        self.mode = "select"
        self.wheel_mode = "scroll"
        self.drag_mode = "pan"
        self.continuous = True
        self.pix_provider = None
        self.span_provider = None
        self.link_provider = None
        self._link_press = None
        self.places = {}
        self.page_items = {}
        self.overlay_items = {}
        self.hit_items = []
        self.hover_item = None
        self.band_item = None
        self.band_start = None
        self._pan_last = None
        self._space = False
        self._swipe = None
        self._drag = None
        self._wheel_acc = 0
        self._edge_acc = 0
        self._last_flip = 0.0
        self._render_scheduled = False
        self._last_visible = -1
        self.measure = None          # מדידה בתהליך: {"p", "pts", "items"}
        self.measures = []           # מדידות שהסתיימו: {"p", "pts", "kind", "label"}
        self.measure_items = []
        self.label_fn = None         # (kind, pts) -> טקסט
        self.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.horizontalScrollBar().valueChanged.connect(self._on_scroll)

    def reset(self):
        self.scene().clear()
        self.places, self.page_items, self.overlay_items, self.hit_items = {}, {}, {}, []
        self.hover_item = self.band_item = None
        self._drag = None
        self._link_press = None
        self.setToolTip("")
        self.measure = None
        self.measure_items = []

    def set_layout(self, rows, sizes, zoom, rtl, continuous):
        self.reset()
        self.zoom = zoom
        self.continuous = continuous
        sc = self.scene()
        row_ws = [sum(sizes[p][0] * zoom for p in r) + GAP * (len(r) - 1) for r in rows]
        maxw = max(row_ws) if row_ws else 0
        y = 0.0
        for r, rw in zip(rows, row_ws):
            rh = max(sizes[p][1] * zoom for p in r)
            x = (maxw - rw) / 2
            for p in (list(reversed(r)) if rtl else r):
                w, h = sizes[p][0] * zoom, sizes[p][1] * zoom
                rect = QRectF(x, y + (rh - h) / 2, w, h)
                self.places[p] = rect
                base = self.shadow_color
                for i, (grow, dy) in enumerate(((14, 6), (9, 4), (5, 2.5), (2, 1))):
                    c = QColor(base)
                    c.setAlpha(max(4, int(base.alpha() * (0.10 + 0.12 * i))))
                    sh = QGraphicsRectItem(rect.adjusted(-grow / 2, -grow / 2 + dy, grow / 2, grow / 2 + dy))
                    sh.setPen(QPen(Qt.NoPen))
                    sh.setBrush(QBrush(c))
                    sc.addItem(sh)
                bg = sc.addRect(rect, QPen(Qt.NoPen), QBrush(self.page_color))
                bg.setZValue(0.5)
                x += w + GAP
            y += rh + GAP
        total_h = max(0.0, y - GAP)
        r = QRectF(-MARGIN, -MARGIN, maxw + 2 * MARGIN, total_h + 2 * MARGIN)
        sc.setSceneRect(r)
        self.setSceneRect(r)
        self.set_mode(self.mode)
        self._render_visible()
        self.draw_measures()

    def _visible_rect(self):
        return self.mapToScene(self.viewport().rect()).boundingRect()

    def _on_scroll(self, *_):
        if not self._render_scheduled:
            self._render_scheduled = True
            QTimer.singleShot(0, self._render_visible)
        p = self.most_visible_page()
        if p is not None and p != self._last_visible:
            self._last_visible = p
            self.visible_page_changed.emit(p)

    def _render_visible(self):
        self._render_scheduled = False
        if not self.places or not self.pix_provider:
            return
        vis = self._visible_rect()
        near = vis.adjusted(0, -vis.height(), 0, vis.height())
        far = vis.adjusted(0, -4 * vis.height(), 0, 4 * vis.height())
        for p, rect in self.places.items():
            if rect.intersects(near) and p not in self.page_items:
                it = QGraphicsPixmapItem(self.pix_provider(p))
                it.setTransformationMode(Qt.FastTransformation)
                it.setPos(rect.topLeft())
                it.setZValue(1)
                self.scene().addItem(it)
                self.page_items[p] = it
                if self.mode == "edit":
                    self._add_frames(p)
            elif p in self.page_items and not rect.intersects(far):
                self.scene().removeItem(self.page_items.pop(p))
                for o in self.overlay_items.pop(p, []):
                    self.scene().removeItem(o)

    def most_visible_page(self):
        vis = self._visible_rect()
        best, area = None, 0
        for p, r in self.places.items():
            i = r.intersected(vis)
            a = i.width() * i.height()
            if a > area:
                best, area = p, a
        return best

    def hit(self, sp, tol=0.0):
        for p, r in self.places.items():
            if r.adjusted(-tol, -tol, tol, tol).contains(sp):
                return p, (sp.x() - r.x()) / self.zoom, (sp.y() - r.y()) / self.zoom
        return None

    def anchor_top(self):
        if not self.places:
            return None
        top = self.mapToScene(QPoint(0, 0)).y()
        cand = [(p, r) for p, r in self.places.items() if r.bottom() >= top]
        if not cand:
            cand = list(self.places.items())
        p, r = min(cand, key=lambda pr: (pr[1].top(), pr[1].left()))
        return p, (top - r.top()) / self.zoom

    def scroll_to(self, p, y_local=None, margin=16, x_local=None):
        r = self.places.get(p)
        if r is None:
            return
        target = r.top() + (y_local * self.zoom if y_local is not None else 0) - margin
        sb = self.verticalScrollBar()
        cur_top = self.mapToScene(QPoint(0, 0)).y()
        sb.setValue(sb.value() + round(target - cur_top))
        vis = self._visible_rect()
        if r.left() > vis.right() or r.right() < vis.left():
            self.centerOn(r.center().x(), self.mapToScene(self.viewport().rect().center()).y())
        if x_local is not None:
            target_x = r.left() + x_local * self.zoom
            vis = self._visible_rect()
            if not vis.left() <= target_x <= vis.right():
                hs = self.horizontalScrollBar()
                hs.setValue(hs.value() + round(target_x - vis.left() - margin))
        self._on_scroll()

    def _add_frames(self, p):
        if not self.span_provider or p not in self.places:
            return
        pen = QPen(QColor(0, 120, 215, 110), 1, Qt.DashLine)
        pen.setCosmetic(True)
        o = self.places[p].topLeft()
        items = []
        for s in self.span_provider(p):
            r = s["drect"]
            it = self.scene().addRect(QRectF(o.x() + r.x0 * self.zoom, o.y() + r.y0 * self.zoom,
                                             r.width * self.zoom, r.height * self.zoom), pen)
            it.setZValue(2)
            items.append(it)
        self.overlay_items[p] = items

    # ---------- מדידות ----------
    def _to_scene(self, p, x, y):
        o = self.places[p].topLeft()
        return QPointF(o.x() + x * self.zoom, o.y() + y * self.zoom)

    def _measure_graphics(self, p, pts, kind, label, temp=False):
        from PySide6.QtGui import QPainterPath
        from PySide6.QtWidgets import QGraphicsSimpleTextItem
        sc = self.scene()
        items = []
        color = QColor(255, 149, 0) if kind == "cal" or kind == "measure_cal" else QColor(0, 122, 255)
        pen = QPen(color, 2)
        pen.setCosmetic(True)
        if temp:
            pen.setStyle(Qt.DashLine)
        sp = [self._to_scene(p, x, y) for x, y in pts]
        if kind in ("area", "measure_area") and len(sp) >= 3:
            fill = QColor(color)
            fill.setAlpha(45)
            it = sc.addPolygon(QPolygonF(sp), pen, QBrush(fill))
        else:
            path = QPainterPath(sp[0])
            for q in sp[1:]:
                path.lineTo(q)
            it = sc.addPath(path, pen)
        it.setZValue(8)
        items.append(it)
        for q in sp:
            dot = sc.addEllipse(q.x() - 3, q.y() - 3, 6, 6, QPen(Qt.white, 1), QBrush(color))
            dot.setZValue(9)
            items.append(dot)
        if label:
            if kind in ("area", "measure_area") and len(sp) >= 3:
                anchor = QPointF(sum(q.x() for q in sp) / len(sp), sum(q.y() for q in sp) / len(sp))
            else:
                anchor = (sp[-2] + sp[-1]) / 2 if len(sp) >= 2 else sp[-1]
            txt = QGraphicsSimpleTextItem(label)
            f = QFont(self.font())
            f.setBold(True)
            f.setPointSizeF(10)
            txt.setFont(f)
            txt.setBrush(Qt.white)
            br = txt.boundingRect()
            bg = sc.addRect(QRectF(0, 0, br.width() + 14, br.height() + 6), QPen(Qt.NoPen), QBrush(color))
            bg.setPos(anchor.x() - (br.width() + 14) / 2, anchor.y() - br.height() - 12)
            bg.setZValue(10)
            txt.setParentItem(bg)
            txt.setPos(7, 3)
            items.append(bg)
        return items

    def draw_measures(self):
        for it in self.measure_items:
            try:
                self.scene().removeItem(it)
            except RuntimeError:
                pass
        self.measure_items = []
        for m in self.measures:
            if m["p"] in self.places:
                self.measure_items += self._measure_graphics(m["p"], m["pts"], m["kind"], m["label"])

    def _measure_temp(self, cursor=None):
        m = self.measure
        for it in m.get("items", []):
            try:
                self.scene().removeItem(it)
            except RuntimeError:
                pass
        pts = m["pts"] + ([cursor] if cursor else [])
        label = self.label_fn(self.mode, pts) if (self.label_fn and len(pts) >= 2) else ""
        m["items"] = self._measure_graphics(m["p"], pts, self.mode, label, temp=True) if pts else []

    def cancel_measure(self):
        if self.measure:
            for it in self.measure.get("items", []):
                try:
                    self.scene().removeItem(it)
                except RuntimeError:
                    pass
        self.measure = None

    def finish_measure(self):
        m = self.measure
        if not m:
            return
        need = 3 if self.mode == "measure_area" else 2
        pts = m["pts"]
        self.cancel_measure()
        if len(pts) >= need:
            self.measure_done.emit(m["p"], pts, self.mode)

    def _measure_click(self, sp, ev):
        h = self.hit(sp, tol=0)
        if not h:
            return
        p, x, y = h
        if ev.modifiers() & Qt.ShiftModifier and self.measure and self.measure["pts"]:
            lx, ly = self.measure["pts"][-1]          # Shift = קו אופקי / אנכי
            if abs(x - lx) > abs(y - ly):
                y = ly
            else:
                x = lx
        if self.measure and self.measure["p"] != p:
            self.cancel_measure()
        if not self.measure:
            self.measure = {"p": p, "pts": [], "items": []}
        self.measure["pts"].append((x, y))
        if self.mode in ("measure_dist", "measure_cal") and len(self.measure["pts"]) >= 2:
            self.finish_measure()
        else:
            self._measure_temp()

    def set_mode(self, mode):
        if mode != self.mode:
            self.cancel_measure()
        self.mode = mode
        self._link_press = None
        self.setToolTip("")
        pan = mode == "select" and (self.drag_mode == "pan" or self.continuous)
        self.setDragMode(QGraphicsView.ScrollHandDrag if pan else QGraphicsView.NoDrag)
        self._apply_cursor()
        for items in self.overlay_items.values():
            for o in items:
                self.scene().removeItem(o)
        self.overlay_items = {}
        if mode == "edit":
            for p in self.page_items:
                self._add_frames(p)

    def _apply_cursor(self, over_span=False):
        if self._space:
            self.viewport().setCursor(Qt.OpenHandCursor)
            return
        if self.mode == "edit" and over_span:
            self.viewport().setCursor(Qt.SizeAllCursor)
            return
        cursors = {"select": Qt.OpenHandCursor, "edit": Qt.IBeamCursor, "text": Qt.IBeamCursor,
                   "note": Qt.PointingHandCursor}
        self.viewport().setCursor(cursors.get(self.mode, Qt.CrossCursor))

    def clear_search_hits(self):
        for it in self.hit_items:
            try:
                self.scene().removeItem(it)
            except RuntimeError:
                pass
        self.hit_items = []

    def set_search_hits(self, p, rects, focus=None):
        self.clear_search_hits()
        if p not in self.places:
            return
        o = self.places[p].topLeft()
        for r in rects:
            it = self.scene().addRect(QRectF(o.x() + r.x0 * self.zoom, o.y() + r.y0 * self.zoom,
                                             r.width * self.zoom, r.height * self.zoom),
                                      QPen(Qt.NoPen), QBrush(QColor(255, 140, 0, 110)))
            it.setZValue(3)
            self.hit_items.append(it)
        if focus is not None:
            self.centerOn(QPointF(o.x() + focus.x0 * self.zoom, o.y() + focus.y0 * self.zoom))

    def flash_line(self, p, y_local, color):
        r = self.places.get(p)
        if r is None:
            return
        it = self.scene().addRect(QRectF(r.left(), r.top() + y_local * self.zoom - 2, r.width(), 26),
                                  QPen(Qt.NoPen), QBrush(color))
        it.setZValue(3)

        def _remove():
            try:
                if it.scene():
                    it.scene().removeItem(it)
            except RuntimeError:
                pass
        QTimer.singleShot(900, _remove)

    def _span_under(self, sp):
        h = self.hit(sp)
        if not h or not self.span_provider:
            return None
        p, x, y = h
        for s in self.span_provider(p):
            r = s["drect"]
            if r.x0 - 2 <= x <= r.x1 + 2 and r.y0 - 2 <= y <= r.y1 + 2:
                return p, s
        return None

    def _link_under(self, sp):
        hit = self.hit(sp)
        if hit is None or not self.link_provider:
            return None
        p, x, y = hit
        for link in self.link_provider(p):
            r = link["rect"]
            if r.x0 <= x <= r.x1 and r.y0 <= y <= r.y1:
                return p, link
        return None

    def _link_hover(self, sp):
        hit = self._link_under(sp)
        if not hit:
            self.setToolTip("")
            self._apply_cursor()
            return
        link = hit[1]
        self.viewport().setCursor(Qt.PointingHandCursor)
        # Display a localized hint without interpreting document-provided HTML.
        if link["kind"] == "page":
            hint = T("עבור לעמוד {n}", n=link["page"] + 1)
        elif link["kind"] == "web":
            hint = T("פתח קישור")
        else:
            hint = T("סוג קישור זה אינו נתמך מטעמי אבטחה")
        self.setToolTip(hint)

    def _start_pan(self, ev):
        self._pan_last = ev.position()
        self.viewport().setCursor(Qt.ClosedHandCursor)

    def _local(self, p, sp, clamp=True):
        r = self.places[p]
        x, y = (sp.x() - r.x()) / self.zoom, (sp.y() - r.y()) / self.zoom
        if clamp:
            x = max(0.0, min(x, r.width() / self.zoom))
            y = max(0.0, min(y, r.height() / self.zoom))
        return x, y

    def _next_dir(self):
        """הכיוון "קדימה" במקלדת ובהחלקה: בשפות מימין לשמאל - שמאלה, אחרת - ימינה."""
        return -1 if i18n.is_rtl() else 1

    def mousePressEvent(self, ev):
        self.setFocus()
        if ev.button() == Qt.MiddleButton or (ev.button() == Qt.LeftButton and self._space):
            self._start_pan(ev)
            return
        if ev.button() == Qt.RightButton and self.mode in MEASURE_MODES and self.measure:
            self.finish_measure()
            return
        if ev.button() != Qt.LeftButton or not self.places:
            return super().mousePressEvent(ev)
        sp = self.mapToScene(ev.position().toPoint())
        if self.mode == "select":
            link = self._link_under(sp)
            if link:
                self._link_press = {"hit": link, "start": QPointF(ev.position())}
                ev.accept()
                return
            if self.drag_mode == "swipe" and not self.continuous:
                self._swipe = {"start": ev.position(), "off": QPointF(0, 0)}
                self.viewport().setCursor(Qt.ClosedHandCursor)
                return
            return super().mousePressEvent(ev)
        if self.mode == "edit":
            hit = self._span_under(sp)
            if hit:
                self._drag = {"p": hit[0], "span": hit[1], "start": sp, "items": None, "delta": QPointF(0, 0)}
                return
            h = self.hit(sp)
            if h:
                self.clicked.emit(*h)
            return
        if self.mode in MEASURE_MODES:
            self._measure_click(sp, ev)
            return
        h = self.hit(sp)
        if not h:
            return
        p, x, y = h
        if self.mode in ("highlight", "rect", "erase", "image", "qr"):
            self.band_start = (p, x, y)
            colors = {"highlight": QColor(255, 230, 0, 90), "rect": QColor(255, 0, 0, 30),
                      "erase": QColor(255, 255, 255, 200), "image": QColor(0, 120, 215, 40),
                      "qr": QColor(0, 120, 215, 40)}
            self.band_item = self.scene().addRect(QRectF(), QPen(QColor(0, 120, 215), 1, Qt.DashLine),
                                                  QBrush(colors[self.mode]))
            self.band_item.setZValue(4)
        else:
            self.clicked.emit(p, x, y)

    def _begin_text_drag(self):
        d = self._drag
        p, s = d["p"], d["span"]
        it = self.page_items.get(p)
        if it is None:
            return False
        pm = it.pixmap()
        dpr = pm.devicePixelRatio()
        z = self.zoom
        r = s["drect"]
        src = QRect(int(r.x0 * z * dpr) - 3, int(r.y0 * z * dpr) - 3,
                    int(r.width * z * dpr) + 6, int(r.height * z * dpr) + 6)
        crop = pm.copy(src)
        crop.setDevicePixelRatio(dpr)
        o = self.places[p].topLeft()
        pc = self.page_color
        cover = self.scene().addRect(QRectF(o.x() + r.x0 * z - 1, o.y() + r.y0 * z - 1, r.width * z + 2, r.height * z + 2),
                                     QPen(Qt.NoPen), QBrush(QColor(pc.red(), pc.green(), pc.blue(), 235)))
        cover.setZValue(5)
        ghost = self.scene().addPixmap(crop)
        ghost.setPos(o.x() + src.x() / dpr, o.y() + src.y() / dpr)
        ghost.setOpacity(0.92)
        ghost.setZValue(6)
        pen = QPen(QColor(0, 122, 255), 1.5, Qt.DashLine)
        pen.setCosmetic(True)
        frame = self.scene().addRect(ghost.sceneBoundingRect(), pen)
        frame.setZValue(7)
        d["items"] = (cover, ghost, frame)
        d["ghost0"] = ghost.pos()
        d["frame0"] = frame.rect()
        if self.hover_item:
            self.scene().removeItem(self.hover_item)
            self.hover_item = None
        self.viewport().setCursor(Qt.ClosedHandCursor)
        return True

    def mouseMoveEvent(self, ev):
        if self.win.isFullScreen():
            self.win._fs_mouse(ev.position().y())
        if self._link_press is not None:
            press = self._link_press
            delta = ev.position() - press["start"]
            if abs(delta.x()) + abs(delta.y()) < QApplication.startDragDistance():
                return
            # Dragging from a hyperlink still pans or swipes; never launches the link.
            self._link_press = None
            if self.drag_mode == "swipe" and not self.continuous:
                self._swipe = {"start": press["start"], "off": QPointF(0, 0)}
            else:
                self._pan_last = press["start"]
            self.viewport().setCursor(Qt.ClosedHandCursor)
        if self._pan_last is not None:
            d = ev.position() - self._pan_last
            self._pan_last = ev.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y()))
            return
        if self._swipe is not None:
            d = ev.position() - self._swipe["start"]
            delta = d - self._swipe["off"]
            for it in self.scene().items():
                it.moveBy(delta.x(), delta.y() * 0.35)
            self._swipe["off"] = QPointF(d.x(), d.y())
            return
        sp = self.mapToScene(ev.position().toPoint())
        if self.measure and self.mode in MEASURE_MODES:
            h = self.hit(sp, tol=40)
            if h and h[0] == self.measure["p"]:
                x, y = self._local(h[0], sp)
                if ev.modifiers() & Qt.ShiftModifier and self.measure["pts"]:
                    lx, ly = self.measure["pts"][-1]
                    if abs(x - lx) > abs(y - ly):
                        y = ly
                    else:
                        x = lx
                self._measure_temp((x, y))
            return
        if self._drag is not None:
            d = self._drag
            delta = sp - d["start"]
            if d["items"] is None:
                if abs(delta.x()) + abs(delta.y()) < 4 or not self._begin_text_drag():
                    return
            place = self.places[d["p"]]
            r = d["span"]["drect"]
            z = self.zoom
            x0 = place.left() + r.x0 * z
            y0 = place.top() + r.y0 * z
            dx = max(place.left() - x0, min(delta.x(), place.right() - (x0 + r.width * z)))
            dy = max(place.top() - y0, min(delta.y(), place.bottom() - (y0 + r.height * z)))
            d["delta"] = QPointF(dx, dy)
            _, ghost, frame = d["items"]
            ghost.setPos(d["ghost0"] + QPointF(dx, dy))
            frame.setRect(d["frame0"].translated(dx, dy))
            return
        if self.band_item is not None and self.band_start:
            p, x0, y0 = self.band_start
            x, y = self._local(p, sp)
            o = self.places[p].topLeft()
            self.band_item.setRect(QRectF(QPointF(o.x() + min(x0, x) * self.zoom, o.y() + min(y0, y) * self.zoom),
                                          QPointF(o.x() + max(x0, x) * self.zoom, o.y() + max(y0, y) * self.zoom)))
            return
        if self.mode == "edit" and self.places:
            hit = self._span_under(sp)
            if self.hover_item:
                self.scene().removeItem(self.hover_item)
                self.hover_item = None
            if hit:
                p, s = hit
                r = s["drect"]
                o = self.places[p].topLeft()
                self.hover_item = self.scene().addRect(
                    QRectF(o.x() + r.x0 * self.zoom - 2, o.y() + r.y0 * self.zoom - 2,
                           r.width * self.zoom + 4, r.height * self.zoom + 4),
                    QPen(QColor(0, 120, 215), 2), QBrush(QColor(0, 120, 215, 35)))
                self.hover_item.setZValue(4)
                self.setToolTip(T("לחיצה – עריכה  •  גרירה – הזזה") + "\n" + s["text"][:60])
            else:
                self.setToolTip("")
            self._apply_cursor(over_span=bool(hit))
        super().mouseMoveEvent(ev)
        if self.mode == "select" and not self._space and not ev.buttons():
            self._link_hover(sp)

    def leaveEvent(self, ev):
        if self.mode == "select":
            self.setToolTip("")
            if not self._pan_last and not self._swipe:
                self._apply_cursor()
        super().leaveEvent(ev)

    def mouseReleaseEvent(self, ev):
        if self._link_press is not None and ev.button() == Qt.LeftButton:
            press, self._link_press = self._link_press, None
            delta = ev.position() - press["start"]
            hit = self._link_under(self.mapToScene(ev.position().toPoint()))
            if (abs(delta.x()) + abs(delta.y()) < QApplication.startDragDistance()
                    and hit is not None and hit == press["hit"]):
                self.link_activated.emit(hit[1])
            self._apply_cursor()
            ev.accept()
            return
        if self._pan_last is not None and ev.button() in (Qt.MiddleButton, Qt.LeftButton):
            self._pan_last = None
            self._apply_cursor()
            return
        if self._drag is not None:
            d, self._drag = self._drag, None
            self._apply_cursor()
            if d["items"] is None:
                h = self.hit(d["start"])
                if h:
                    self.clicked.emit(*h)
                return
            for it in d["items"]:
                self.scene().removeItem(it)
            dx, dy = d["delta"].x() / self.zoom, d["delta"].y() / self.zoom
            if abs(dx) + abs(dy) > 0.5:
                self.span_moved.emit(d["p"], d["span"], dx, dy)
            return
        if self._swipe is not None:
            off = self._swipe["off"]
            self._swipe = None
            self._apply_cursor()
            thr = max(70, self.viewport().width() * 0.12)
            d = 0
            if abs(off.x()) >= thr and abs(off.x()) > abs(off.y()):
                # בשפות מימין לשמאל החלקה ימינה = הבא; בשאר השפות החלקה שמאלה = הבא
                d = (1 if off.x() > 0 else -1) * (1 if i18n.is_rtl() else -1)
            elif abs(off.y()) >= thr:
                d = 1 if off.y() < 0 else -1
            if d:
                self.page_flip.emit(d, False)
            else:
                for it in self.scene().items():
                    it.moveBy(-off.x(), -off.y() * 0.35)
            return
        if self.band_item is not None and self.band_start:
            import pymupdf as fitz
            p, x0, y0 = self.band_start
            x, y = self._local(p, self.mapToScene(ev.position().toPoint()))
            self.scene().removeItem(self.band_item)
            self.band_item, self.band_start = None, None
            r = fitz.Rect(min(x0, x), min(y0, y), max(x0, x), max(y0, y))
            if r.width > 3 and r.height > 3:
                self.area_selected.emit(p, r)
            return
        super().mouseReleaseEvent(ev)

    # ---------- גלגלת: Ctrl + גלגלת = זום, בלי Ctrl = גלילה תמיד ----------
    def wheelEvent(self, ev):
        dy = ev.angleDelta().y()
        mods = ev.modifiers()
        if mods & Qt.ControlModifier:
            if dy:
                self.zoom_at.emit(1.15 ** (dy / 120.0), ev.position())
            ev.accept()
            return
        if mods & Qt.ShiftModifier or dy == 0:
            return super().wheelEvent(ev)
        if self.wheel_mode == "flip":
            self._wheel_acc += dy
            now = time.monotonic()
            if abs(self._wheel_acc) >= 120:
                if now - self._last_flip > 0.18:
                    self.page_flip.emit(-1 if self._wheel_acc > 0 else 1, False)
                    self._last_flip = now
                self._wheel_acc = 0
            ev.accept()
            return
        sb = self.verticalScrollBar()
        before = sb.value()
        super().wheelEvent(ev)
        if self.continuous:
            return
        if sb.value() == before:
            self._edge_acc += dy
            if abs(self._edge_acc) >= 240:
                if self._edge_acc < 0 and before >= sb.maximum():
                    self.page_flip.emit(+1, True)
                elif self._edge_acc > 0 and before <= sb.minimum():
                    self.page_flip.emit(-1, True)
                self._edge_acc = 0
        else:
            self._edge_acc = 0

    def mouseDoubleClickEvent(self, ev):
        if self.mode == "measure_area" and self.measure:
            pts = self.measure["pts"]
            if len(pts) >= 2 and math.dist(pts[-1], pts[-2]) < 0.5:   # הלחיצה הכפולה הוסיפה נקודה כפולה
                pts.pop()
            self.finish_measure()
            return
        super().mouseDoubleClickEvent(ev)

    def keyPressEvent(self, ev):
        k = ev.key()
        if self.mode in MEASURE_MODES and self.measure:
            if k in (Qt.Key_Return, Qt.Key_Enter):
                self.finish_measure()
                return
            if k == Qt.Key_Escape:
                self.cancel_measure()
                return
            if k == Qt.Key_Backspace and self.measure["pts"]:
                self.measure["pts"].pop()
                self._measure_temp() if self.measure["pts"] else self.cancel_measure()
                return
        if k == Qt.Key_Space and not ev.isAutoRepeat() and self.mode != "select":
            self._space = True
            self._apply_cursor()
            return
        if k in (Qt.Key_Left, Qt.Key_Right):
            forward = Qt.Key_Left if i18n.is_rtl() else Qt.Key_Right
            self.page_flip.emit(1 if k == forward else -1, False)
            return
        if k == Qt.Key_Home:
            self.nav.emit("first")
            return
        if k == Qt.Key_End:
            self.nav.emit("last")
            return
        super().keyPressEvent(ev)

    def keyReleaseEvent(self, ev):
        if ev.key() == Qt.Key_Space and not ev.isAutoRepeat() and self._space:
            self._space = False
            self._pan_last = None
            self._apply_cursor()
            return
        super().keyReleaseEvent(ev)


# =====================================================================
# סרגל צד: עמודים + סימניות
# =====================================================================
class BookmarkTree(QTreeWidget):
    reordered = Signal()

    def dropEvent(self, ev):
        super().dropEvent(ev)
        self.reordered.emit()


class BookmarkPanel(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self._loading = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.tree = BookmarkTree()
        self.tree.setObjectName("bookmarks")
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.setIndentation(14)
        self.tree.setFrameShape(QFrame.NoFrame)
        self.tree.setDragDropMode(QAbstractItemView.InternalMove)
        self.tree.setEditTriggers(QAbstractItemView.EditKeyPressed)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemClicked.connect(self._go)
        self.tree.itemActivated.connect(self._go)
        self.tree.itemChanged.connect(self._renamed)
        self.tree.reordered.connect(self.commit)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.empty = QLabel(T("אין סימניות במסמך.\nלחצו על + כדי להוסיף סימנייה\nלמיקום הנוכחי (Ctrl+D)."))
        self.empty.setObjectName("emptyHint")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        lay.addWidget(self.empty)
        lay.addWidget(self.tree, 1)
        bar = QFrame()
        bar.setObjectName("bmBar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(6, 4, 6, 4)
        bl.setSpacing(2)
        self.btns = {}
        for name, tip, slot in (("bookmark_add", T("הוסף סימנייה במיקום הנוכחי") + " (Ctrl+D)", self.add),
                                ("child", T("הוסף תת-סימנייה"), self.add_child),
                                ("rename", T("שנה שם") + " (F2)", self.rename),
                                ("up", T("הזז למעלה"), lambda: self.move(-1)),
                                ("down", T("הזז למטה"), lambda: self.move(1)),
                                ("trash", T("מחק סימנייה"), self.delete)):
            b = QToolButton()
            b.setToolTip(tip)
            b.setIconSize(QSize(16, 16))
            b.clicked.connect(slot)
            bl.addWidget(b)
            self.btns[name] = b
        bl.addStretch()
        lay.addWidget(bar)
        self._sync_empty()

    def apply_theme(self, t):
        for name, b in self.btns.items():
            b.setIcon(theme.make_icon(name, t))
        self._muted = QColor(t["text2"])
        it = QTreeWidgetItemIterator(self.tree)
        while it.value():
            it.value().setForeground(1, self._muted)
            it += 1

    def load(self, items):
        self._loading = True
        self.tree.clear()
        stack = []
        for b in items:
            lvl = b["level"]
            while stack and stack[-1][0] >= lvl:
                stack.pop()
            it = self._make_item(b)
            if stack:
                stack[-1][1].addChild(it)
            else:
                self.tree.addTopLevelItem(it)
            stack.append((lvl, it))
        self.tree.expandToDepth(0)
        self._loading = False
        self._sync_empty()

    def _make_item(self, b):
        it = QTreeWidgetItem([b["title"], str(b["page"] + 1) if b["page"] >= 0 else "↗"])
        it.setData(0, Qt.UserRole, {"page": b["page"], "y": b.get("y")})
        it.setFlags(it.flags() | Qt.ItemIsEditable | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled)
        it.setToolTip(0, b["title"])
        it.setTextAlignment(1, Qt.AlignLeft | Qt.AlignVCenter)
        it.setForeground(1, getattr(self, "_muted", QColor("#888")))
        return it

    def items(self):
        out = []

        def walk(item, depth):
            d = item.data(0, Qt.UserRole) or {"page": -1, "y": None}
            out.append({"level": depth, "title": item.text(0), "page": d["page"], "y": d.get("y")})
            for i in range(item.childCount()):
                walk(item.child(i), depth + 1)
        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i), 1)
        return out

    def commit(self):
        if self._loading or not self.win.pdf.doc:
            return
        try:
            self.win.pdf.set_bookmarks(self.items())
        except Exception as e:
            QMessageBox.warning(self, app_name(), T("שמירת הסימניות נכשלה:") + f"\n{e}")
        self._sync_empty()
        self.win._update_title()

    def _sync_empty(self):
        has = self.tree.topLevelItemCount() > 0
        self.empty.setVisible(not has)
        self.tree.setVisible(has)
        for n in ("child", "rename", "up", "down", "trash"):
            self.btns[n].setEnabled(has)

    def _go(self, item, col=0):
        d = item.data(0, Qt.UserRole) or {}
        if d.get("page", -1) >= 0:
            self.win.goto_bookmark(d["page"], d.get("y"))

    def _renamed(self, item, col):
        if not self._loading and col == 0:
            item.setToolTip(0, item.text(0))
            self.commit()

    def _new_item(self):
        if not self.win.pdf.doc:
            return None
        page, y, title = self.win.current_position_for_bookmark()
        self._loading = True
        it = self._make_item({"title": title, "page": page, "y": y})
        self._loading = False
        return it

    def add(self):
        it = self._new_item()
        if it is None:
            return
        self._loading = True
        cur = self.tree.currentItem()
        if cur is not None:
            parent = cur.parent()
            if parent:
                parent.insertChild(parent.indexOfChild(cur) + 1, it)
            else:
                self.tree.insertTopLevelItem(self.tree.indexOfTopLevelItem(cur) + 1, it)
        else:
            idx = self.tree.topLevelItemCount()
            page = it.data(0, Qt.UserRole)["page"]
            for i in range(self.tree.topLevelItemCount()):
                d = self.tree.topLevelItem(i).data(0, Qt.UserRole) or {}
                if d.get("page", -1) > page:
                    idx = i
                    break
            self.tree.insertTopLevelItem(idx, it)
        self._loading = False
        self._after_insert(it)

    def add_child(self):
        cur = self.tree.currentItem()
        if cur is None:
            return self.add()
        it = self._new_item()
        if it is None:
            return
        self._loading = True
        cur.addChild(it)
        cur.setExpanded(True)
        self._loading = False
        self._after_insert(it)

    def _after_insert(self, it):
        self.win.show_sidebar_tab(1)
        self.tree.setCurrentItem(it)
        self.commit()
        self.tree.scrollToItem(it)
        self.tree.editItem(it, 0)

    def rename(self):
        it = self.tree.currentItem()
        if it:
            self.tree.editItem(it, 0)

    def delete(self):
        it = self.tree.currentItem()
        if not it:
            return
        if it.childCount() and QMessageBox.question(
                self, app_name(), T("למחוק את \"{name}\" וכל תתי-הסימניות שלה?", name=it.text(0))) != QMessageBox.Yes:
            return
        parent = it.parent()
        (parent.removeChild(it) if parent else self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(it)))
        self.commit()

    def move(self, d):
        it = self.tree.currentItem()
        if not it:
            return
        parent = it.parent()
        if parent:
            i = parent.indexOfChild(it)
            j = i + d
            if 0 <= j < parent.childCount():
                self._loading = True
                parent.takeChild(i)
                parent.insertChild(j, it)
        else:
            i = self.tree.indexOfTopLevelItem(it)
            j = i + d
            if 0 <= j < self.tree.topLevelItemCount():
                self._loading = True
                self.tree.takeTopLevelItem(i)
                self.tree.insertTopLevelItem(j, it)
        if self._loading:
            self._loading = False
            self.tree.setCurrentItem(it)
            self.commit()

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        if it:
            self.tree.setCurrentItem(it)
        m = QMenu(self)
        m.addAction(T("הוסף סימנייה במיקום הנוכחי"), self.add)
        if it:
            m.addAction(T("הוסף תת-סימנייה"), self.add_child)
            m.addAction(T("עבור לסימנייה"), lambda: self._go(it))
            m.addAction(T("עדכן למיקום הנוכחי"), lambda: self._retarget(it))
            m.addSeparator()
            m.addAction(T("שנה שם"), self.rename)
            m.addAction(T("מחק"), self.delete)
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _retarget(self, it):
        page, y, _ = self.win.current_position_for_bookmark()
        self._loading = True
        it.setData(0, Qt.UserRole, {"page": page, "y": y})
        it.setText(1, str(page + 1))
        self._loading = False
        self.commit()


class Sidebar(QWidget):
    def __init__(self, win, thumbs, bookmarks):
        super().__init__()
        self.setObjectName("sidebar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 10, 8, 0)
        lay.setSpacing(6)
        seg = QFrame()
        seg.setObjectName("sideSegment")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(2, 2, 2, 2)
        sl.setSpacing(2)
        self.tabs = []
        self.stack = QStackedWidget()
        for i, (text, w) in enumerate(((T("עמודים"), thumbs), (T("סימניות"), bookmarks))):
            b = QToolButton()
            b.setText(text)
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            b.clicked.connect(lambda checked=False, k=i: self.set_tab(k))
            sl.addWidget(b)
            self.tabs.append(b)
            self.stack.addWidget(w)
        lay.addWidget(seg)
        lay.addWidget(self.stack, 1)
        self.set_tab(0)

    def set_tab(self, i):
        self.tabs[i].setChecked(True)
        self.stack.setCurrentIndex(i)


# =====================================================================
# חלון ראשי
# =====================================================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.pdf = PdfDocument()
        self.cur = 0
        self.graph = None
        self.cloud_item = None
        self.find_dlg = None
        self.t = theme.LIGHT
        self._apply_theme_fn = None
        self._screen_hooked = False
        self._zoom_pending = None
        self._pix_cache = OrderedDict()
        self._span_cache = {}
        self._link_cache = OrderedDict()
        self._fs = None
        self._fs_reveal = False
        self._restarting = False
        self._update_job = None
        self._update_prog = None
        self._pending_update = None
        self.dark_pages = bool(cloud.get_pref("dark_pages", False))
        self.layout_mode = cloud.get_pref("layout_mode", "continuous")
        if self.layout_mode not in LAYOUTS:
            self.layout_mode = "continuous"
        self.cover_alone = bool(cloud.get_pref("cover_alone", False))
        self.rtl_spread = bool(cloud.get_pref("rtl_spread", i18n.is_rtl()))
        self.mac_frame = cloud.get_pref("window_style", "windows") == "mac"
        sc = cloud.get_pref("measure_scale", {}) or {}
        self.scale = tools.Scale(sc.get("ratio", 1.0), sc.get("unit", "mm"))
        self.qr_pending = None
        self.library_win = None
        self.setWindowTitle(app_name())
        self.resize(1280, 860)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        ico = resource_path("icon.ico")
        if os.path.exists(ico):
            self.setWindowIcon(QIcon(ico))

        # שורת כותרת בסגנון macOS + סרגל תפריטים (בתוך אותו אזור עליון)
        self.titlebar = MacTitleBar(self)
        self.titlebar.set_tooltips()
        self.mbar = QMenuBar()
        self.top_area = QWidget()
        tl = QVBoxLayout(self.top_area)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        tl.addWidget(self.titlebar)
        tl.addWidget(self.mbar)
        self.setMenuWidget(self.top_area)

        self.view = PageView(self)
        wm = cloud.get_pref("wheel_mode", "scroll")
        self.view.wheel_mode = wm if wm in WHEEL_MODES else "scroll"     # מצב "זום בגלגלת" הוסר
        if wm != self.view.wheel_mode:
            cloud.set_pref("wheel_mode", self.view.wheel_mode)
        self.view.drag_mode = cloud.get_pref("drag_mode", "pan")
        self.view.pix_provider = self._page_pixmap
        self.view.span_provider = self._page_spans
        self.view.link_provider = self._page_links
        self.view.link_activated.connect(self.follow_link)
        self.view.clicked.connect(self.on_click)
        self.view.area_selected.connect(self.on_area)
        self.view.span_moved.connect(self.on_span_moved)
        self.view.zoom_at.connect(self.zoom_at)
        self.view.page_flip.connect(self.flip)
        self.view.visible_page_changed.connect(self._on_visible_page)
        self.view.nav.connect(lambda w: self.goto_page(0 if w == "first" else self.pdf.page_count - 1))
        self.view.measure_done.connect(self.on_measure_done)
        self.view.label_fn = self.measure_label
        self.toast = Toast(self.view)
        self.page_toast = Toast(self.view)
        self.stack = QStackedWidget()
        self.welcome = self._build_welcome()
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.view)
        self.setCentralWidget(self.stack)

        self.thumbs = QListWidget()
        self.thumbs.setObjectName("thumbs")
        self.thumbs.setViewMode(QListWidget.IconMode)
        self.thumbs.setFlow(QListWidget.TopToBottom)
        self.thumbs.setWrapping(False)
        self.thumbs.setIconSize(QSize(112, 150))
        self.thumbs.setFrameShape(QFrame.NoFrame)
        self.thumbs.setMovement(QListWidget.Snap)
        self.thumbs.setDragDropMode(QAbstractItemView.InternalMove)
        self.thumbs.setSpacing(6)
        self.thumbs.currentRowChanged.connect(lambda r: r >= 0 and r != self.cur and self.goto_page(r))
        self.thumbs.model().rowsMoved.connect(self.on_thumb_moved)
        self.thumbs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.thumbs.customContextMenuRequested.connect(self.thumb_menu)
        self.bookmarks = BookmarkPanel(self)
        self.sidebar = Sidebar(self, self.thumbs, self.bookmarks)
        dock = QDockWidget(T("סרגל צד"), self)
        dock.setTitleBarWidget(QWidget())
        dock.setWidget(self.sidebar)
        dock.setFeatures(QDockWidget.DockWidgetClosable)
        dock.setMinimumWidth(190)
        dock.setMaximumWidth(280)
        # בממשק מימין לשמאל Qt משקף את האזורים, כך ש-"Left" מופיע מימין
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)
        self.thumb_dock = dock

        self.status = QStatusBar()
        self.status.setSizeGripEnabled(False)
        self.setStatusBar(self.status)
        self.resize_grip = QSizeGrip(self)
        self.resize_grip.setLayoutDirection(Qt.LeftToRight)
        self.resize_grip.setFixedSize(18, 18)
        self.resize_grip.setToolTip(T("גרור את הפינה לשינוי גודל החלון"))
        self.resize_grip.setAccessibleName(T("שינוי גודל החלון"))
        self._position_resize_grip()
        self._print_seen = {}
        self._print_candidates = {}
        self._print_ready = []
        self._print_lock = QLockFile(os.path.join(cloud.APP_DIR, "print-inbox.lock"))
        self._print_lock.setStaleLockTime(0)
        self.print_watch = QTimer(self)
        self.print_watch.setInterval(2000)
        self.print_watch.timeout.connect(self._scan_print_inbox)
        self.print_inbox_button = QPushButton(T("פתח PDF שהודפס"))
        self.print_inbox_button.clicked.connect(self.open_print_result)
        self.print_inbox_button.hide()
        self.status.addWidget(self.print_inbox_button)
        if not PRINT_RECEIVED and cloud.get_pref("watch_print_inbox", False):
            self._set_print_watch(True, persist=False)
        self.page_lbl = QLabel()
        self.status.addWidget(self.page_lbl)

        self._build_actions()
        for a in self.findChildren(QAction):
            if not a.shortcut().isEmpty():
                self.addAction(a)
        self._update_title()
        self._update_enabled()
        self.thumb_dock.hide()
        self._apply_window_style(self.mac_frame, initial=True)

    # ---------------- מסך פתיחה ----------------
    def _build_welcome(self):
        w = QWidget()
        w.setObjectName("welcome")
        outer = QVBoxLayout(w)
        outer.addStretch(1)
        card = QFrame()
        card.setObjectName("welcomeCard")
        card.setFixedWidth(480)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(40, 36, 40, 32)
        lay.setSpacing(10)
        ico = QLabel()
        ico.setAlignment(Qt.AlignCenter)
        ip = resource_path("icon.ico")
        if os.path.exists(ip):
            ico.setPixmap(QIcon(ip).pixmap(QSize(96, 96)))
        lay.addWidget(ico)
        t = QLabel(app_name())
        t.setObjectName("welcomeTitle")
        t.setAlignment(Qt.AlignCenter)
        lay.addWidget(t)
        sub = QLabel(T("צפייה, עריכה והמרה של קבצי PDF – בעברית, בפשטות."))
        sub.setObjectName("welcomeSub")
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addSpacing(16)
        b = QPushButton(T("פתח קובץ PDF…"))
        b.setObjectName("primaryLarge")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(self.open_local)
        lay.addWidget(b, 0, Qt.AlignHCenter)
        row = QHBoxLayout()
        for text, slot in ((T("מקישור"), self.open_url), ("OneDrive / SharePoint", self.open_graph), (T("מסמך חדש"), self.new_doc)):
            g = QPushButton(text)
            g.setObjectName("ghost")
            g.setCursor(Qt.PointingHandCursor)
            g.clicked.connect(slot)
            row.addWidget(g)
        lay.addSpacing(4)
        lay.addLayout(row)
        lay.addSpacing(14)
        hint = QLabel(T("או גררו לכאן קובץ PDF"))
        hint.setObjectName("dropHint")
        hint.setAlignment(Qt.AlignCenter)
        lay.addWidget(hint)
        lang_row = QHBoxLayout()
        lang_row.addStretch(1)
        self.lang_combo = QComboBox()
        for code, (name, _rtl, _q) in i18n.LANGS.items():
            self.lang_combo.addItem(name, code)
        self.lang_combo.setCurrentIndex(list(i18n.LANGS).index(i18n.lang()))
        self.lang_combo.activated.connect(lambda i: self.set_language(self.lang_combo.itemData(i)))
        lang_row.addWidget(QLabel("🌐"))
        lang_row.addWidget(self.lang_combo)
        lang_row.addStretch(1)
        lay.addSpacing(6)
        lay.addLayout(lang_row)
        donate = QPushButton(T("תרומה באמצעות PayPal"))
        donate.setObjectName("ghost")
        donate.setCursor(Qt.PointingHandCursor)
        donate.clicked.connect(self.donate)
        lay.addWidget(donate, 0, Qt.AlignHCenter)
        h = QHBoxLayout()
        h.addStretch(1)
        h.addWidget(card)
        h.addStretch(1)
        outer.addLayout(h)
        outer.addStretch(2)
        return w

    # ---------------- ערכת נושא ----------------
    def apply_theme(self, t):
        self.t = t
        self.titlebar.t = t
        self.titlebar.update()
        for name, act in self._icon_actions:
            act.setIcon(theme.make_icon(name, t))
        self.cloud_btn.setIcon(theme.make_icon("cloud", t))
        self.tools_btn.setIcon(theme.make_icon("tools", t))
        self.scroll_btn.setIcon(theme.make_icon("hand", t))
        self.bookmarks.apply_theme(t)
        self.view.shadow_color = t["shadow"]
        self.view.setBackgroundBrush(QColor(t["canvas"]))
        self._update_lock_ui()
        self._update_appearance_ui()
        self._update_layout_ui()
        self._update_fs_ui()
        self.update()
        if self.pdf.doc:
            self.refresh(all_thumbs=True)

    def set_appearance(self, mode):
        cloud.set_pref("appearance", mode)
        if self._apply_theme_fn:
            self._apply_theme_fn()

    def toggle_dark(self):
        self.set_appearance("light" if self.t["name"] == "dark" else "dark")

    def set_dark_pages(self, on):
        self.dark_pages = bool(on)
        cloud.set_pref("dark_pages", self.dark_pages)
        if self.pdf.doc:
            self.refresh(all_thumbs=True)

    def _update_appearance_ui(self):
        dark = self.t["name"] == "dark"
        self.a_dark.setIcon(theme.make_icon("sun" if dark else "moon", self.t))
        self.a_dark.setToolTip(T("מצב בהיר") if dark else T("מצב כהה"))
        mode = cloud.get_pref("appearance", "auto")
        for k, a in self.appearance_actions.items():
            a.setChecked(k == mode)

    # ---------------- שפה ----------------
    def set_language(self, code):
        if code not in i18n.LANGS or code == i18n.lang():
            return
        cloud.set_pref("language", code)
        for k, a in self.lang_actions.items():
            a.setChecked(k == code)
        name = i18n.LANGS[code][0]
        msg = T("השפה תשתנה ל-{name} לאחר הפעלה מחדש של התוכנה.\nלהפעיל מחדש עכשיו?", lang_code=code, name=name)
        if QMessageBox.question(self, T(APP_NAME_KEY, lang_code=code), msg) == QMessageBox.Yes:
            self.restart_app()

    def restart_app(self):
        if not self.maybe_save():
            return
        args = []
        if getattr(sys, "frozen", False):
            exe = sys.executable
        else:
            exe = sys.executable
            args.append(os.path.abspath(sys.argv[0]))
        if self.pdf.doc and self.pdf.path and not self.pdf.modified:
            args.append(self.pdf.path)
        QProcess.startDetached(exe, args)
        self._restarting = True
        self.close()

    # ---------------- סגנון חלון: Windows / macOS ----------------
    def set_window_style(self, style):
        cloud.set_pref("window_style", style)
        for k, a in self.style_actions.items():
            a.setChecked(k == style)
        self._apply_window_style(style == "mac")

    def _apply_window_style(self, mac, initial=False):
        self.mac_frame = mac
        visible = self.isVisible()
        geo = self.geometry()
        if mac:
            self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowSystemMenuHint |
                                Qt.WindowMinMaxButtonsHint)
        else:
            self.setWindowFlags(Qt.Window)
        self.titlebar.setVisible(mac and not self.isFullScreen())
        self._update_frame_margins()
        if visible and not initial:
            self.setGeometry(geo)
            self.show()
            self._win11_corners(mac)

    def _update_frame_margins(self):
        m = FRAME if (self.mac_frame and not self.isMaximized() and not self.isFullScreen()) else 0
        self.setContentsMargins(m, m, m, m)
        self._position_resize_grip()

    def _position_resize_grip(self):
        grip = getattr(self, "resize_grip", None)
        if grip is not None:
            # Use the physical lower-right corner in every language, including RTL.
            grip.move(max(0, self.width()-grip.width()-1), max(0, self.height()-grip.height()-1))
            grip.setVisible(not self.isMaximized() and not self.isFullScreen())
            grip.raise_()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._position_resize_grip()


    def _win11_corners(self, round_):
        if sys.platform != "win32":
            return
        try:
            import ctypes
            pref = ctypes.c_int(2 if round_ else 0)      # DWMWCP_ROUND
            ctypes.windll.dwmapi.DwmSetWindowAttribute(int(self.winId()), 33, ctypes.byref(pref), 4)
        except Exception:
            pass

    def toggle_maximized(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:
            self._update_frame_margins()
            self.titlebar.setVisible(self.mac_frame and not self.isFullScreen())
        elif e.type() == QEvent.ActivationChange:
            self.titlebar.update()
            for b in (self.titlebar.btn_close, self.titlebar.btn_min, self.titlebar.btn_max):
                b.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.mac_frame and self.contentsMargins().left() > 0:
            p = QPainter(self)
            p.setPen(QPen(QColor(self.t["separator"]), 1))
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))
            p.end()

    def _edges_at(self, pos):
        if not self.mac_frame or self.isMaximized() or self.isFullScreen():
            return Qt.Edges()
        m, r = FRAME + 2, self.rect()
        e = Qt.Edges()
        if pos.x() <= m:
            e |= Qt.LeftEdge
        if pos.x() >= r.width() - m:
            e |= Qt.RightEdge
        if pos.y() <= m:
            e |= Qt.TopEdge
        if pos.y() >= r.height() - m:
            e |= Qt.BottomEdge
        return e

    def mouseMoveEvent(self, ev):
        e = self._edges_at(ev.position().toPoint())
        cursors = {Qt.LeftEdge: Qt.SizeHorCursor, Qt.RightEdge: Qt.SizeHorCursor,
                   Qt.TopEdge: Qt.SizeVerCursor, Qt.BottomEdge: Qt.SizeVerCursor,
                   Qt.TopEdge | Qt.LeftEdge: Qt.SizeFDiagCursor, Qt.BottomEdge | Qt.RightEdge: Qt.SizeFDiagCursor,
                   Qt.TopEdge | Qt.RightEdge: Qt.SizeBDiagCursor, Qt.BottomEdge | Qt.LeftEdge: Qt.SizeBDiagCursor}
        c = cursors.get(e)
        if c is not None:
            self.setCursor(c)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(ev)

    def mousePressEvent(self, ev):
        e = self._edges_at(ev.position().toPoint())
        if ev.button() == Qt.LeftButton and e and self.windowHandle():
            self.windowHandle().startSystemResize(e)
            return
        super().mousePressEvent(ev)

    # ---------------- High-DPI ----------------
    def _dpr(self):
        try:
            d = float(self.view.viewport().devicePixelRatioF())
        except Exception:
            d = 1.0
        return d if d > 0 else 1.0

    def showEvent(self, e):
        super().showEvent(e)
        if not self._screen_hooked and self.windowHandle() is not None:
            self.windowHandle().screenChanged.connect(lambda *_: QTimer.singleShot(50, lambda: self.refresh(all_thumbs=True)))
            self._screen_hooked = True
            self._win11_corners(self.mac_frame)

    # ---------------- תפריטים וסרגל כלים ----------------
    def _act(self, text, slot, shortcut=None, tip=None, checkable=False):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if tip:
            a.setStatusTip(tip)
            a.setToolTip(tip)
        a.setCheckable(checkable)
        a.triggered.connect(slot)
        return a

    def _build_actions(self):
        mb = self.mbar
        # ----- קובץ -----
        m = mb.addMenu(T("&קובץ"))
        self.a_open = self._act(T("פתח מהמחשב..."), self.open_local, "Ctrl+O")
        m.addAction(self.a_open)
        m.addAction(self._act(T("מסמך חדש (ריק)"), self.new_doc, "Ctrl+N"))
        cm = m.addMenu(T("פתח מהענן"))
        cm.addAction(self._act(T("OneDrive / SharePoint (חשבון ארגוני)..."), self.open_graph))
        cm.addAction(self._act(T("מקישור שיתוף (OneDrive / SharePoint / Google Drive / Dropbox)..."), self.open_url, "Ctrl+L"))
        self.cloud_folders_menu = cm.addMenu(T("תיקיות ענן מסונכרנות במחשב"))
        self.cloud_folders_menu.aboutToShow.connect(self._fill_cloud_folders)
        cm.addSeparator()
        cm.addAction(self._act(T("הגדרות חיבור לענן..."), self.cloud_settings))
        cm.addAction(self._act(T("התנתק מ-Microsoft 365"), self.graph_logout))
        m.addSeparator()
        self.a_save = self._act(T("שמור"), self.save, "Ctrl+S")
        self.a_saveas = self._act(T("שמור בשם..."), self.save_as, "Ctrl+Shift+S")
        self.a_save_cloud = self._act(T("שמור ל-OneDrive / SharePoint..."), self.save_to_graph)
        m.addActions([self.a_save, self.a_saveas, self.a_save_cloud])
        m.addSeparator()
        sec = m.addMenu(T("אבטחה"))
        self.a_lock = self._act(T("נעל בסיסמה..."), self.lock_doc)
        self.a_change_pw = self._act(T("שנה סיסמה..."), self.change_password)
        self.a_unlock = self._act(T("הסר נעילה..."), self.unlock_doc)
        sec.addActions([self.a_lock, self.a_change_pw, self.a_unlock])
        em = m.addMenu(T("ייצוא"))
        self.a_word = self._act(T("המרה ל-Word (.docx)..."), self.export_word, "Ctrl+Shift+W")
        em.addAction(self.a_word)
        em.addAction(self._act(T("טקסט (.txt)..."), self.export_txt))
        em.addAction(self._act(T("תמונות PNG (עמוד לכל קובץ)..."), self.export_images))
        em.addAction(self._act(T("חילוץ עמודים ל-PDF חדש..."), self.extract_pages))
        m.addSeparator()
        self.a_print = self._act(T("הדפסה..."), self.print_doc, "Ctrl+P")
        self.a_preview = self._act(T("תצוגה מקדימה לפני הדפסה"), self.print_doc, "Ctrl+Shift+P")
        m.addActions([self.a_print, self.a_preview])
        self.a_external_print = self._act(T("הדפסה מתוכנה אחרת..."), self.external_print_dialog)
        m.addAction(self.a_external_print)
        m.addSeparator()
        m.addAction(self._act(T("יציאה"), self.close, "Ctrl+Q"))

        # ----- עריכה -----
        e = mb.addMenu(T("&עריכה"))
        self.a_undo = self._act(T("בטל"), self.undo, "Ctrl+Z")
        self.a_redo = self._act(T("בצע שוב"), self.redo, "Ctrl+Y")
        e.addActions([self.a_undo, self.a_redo])
        e.addSeparator()
        self.a_find = self._act(T("חיפוש והחלפה..."), self.find_replace, "Ctrl+F")
        e.addAction(self.a_find)
        e.addSeparator()
        from print_layout import tr
        self.a_sign = self._act(tr("חתימות וחותמות...", "Signatures and stamps..."), self.add_signature, "Ctrl+Alt+S")
        e.addAction(self.a_sign)
        e.addSeparator()
        self.mode_actions = {}
        grp = QActionGroup(self)
        grp.setExclusive(True)
        for key, label in MODES.items():
            a = self._act(T(label), lambda checked=False, k=key: self.set_mode(k), checkable=True)
            grp.addAction(a)
            self.mode_actions[key] = a
            e.addAction(a)
        self.mode_actions["select"].setChecked(True)

        # ----- סימניות -----
        bm = mb.addMenu(T("&סימניות"))
        self.a_bm_add = self._act(T("הוסף סימנייה במיקום הנוכחי"), self.bookmarks.add, "Ctrl+D")
        self.a_bm_show = self._act(T("הצג סימניות"), lambda: self.show_sidebar_tab(1), "Ctrl+Shift+B")
        bm.addActions([self.a_bm_add, self.a_bm_show])

        # ----- עמודים -----
        p = mb.addMenu(T("ע&מודים"))
        self.a_rot = self._act(T("סובב עמוד ימינה"), lambda: self._page_op("rotate", 90), "Ctrl+R")
        self.a_rotl = self._act(T("סובב עמוד שמאלה"), lambda: self._page_op("rotate", -90), "Ctrl+Shift+R")
        self.a_del = self._act(T("מחק עמוד"), lambda: self._page_op("delete"))
        self.a_ins = self._act(T("הוסף עמוד ריק אחרי הנוכחי"), lambda: self._page_op("insert"))
        self.a_merge = self._act(T("צרף קובץ PDF בסוף המסמך..."), self.merge)
        p.addActions([self.a_rot, self.a_rotl, self.a_del, self.a_ins, self.a_merge])
        p.addSeparator()
        self.a_first = self._act(T("עמוד ראשון"), lambda: self.goto_page(0), "Ctrl+Home")
        self.a_last = self._act(T("עמוד אחרון"), lambda: self.goto_page(self.pdf.page_count - 1), "Ctrl+End")
        self.a_next = self._act(T("עמוד הבא"), lambda: self.flip(1, False), "PgDown")
        self.a_prev = self._act(T("עמוד קודם"), lambda: self.flip(-1, False), "PgUp")
        p.addActions([self.a_next, self.a_prev, self.a_first, self.a_last])

        # ----- כלים מתקדמים -----
        tm = mb.addMenu(T("&כלים"))
        self.tools_menu = tm
        self.a_qr = self._act(T("קוד QR…"), self.tool_qr, "Ctrl+Shift+Q")
        self.a_extract = self._act(T("חילוץ תמונות וקישורים…"), self.tool_extract)
        self.a_compress = self._act(T("דחיסת קובץ…"), self.tool_compress)
        tm.addActions([self.a_qr, self.a_extract, self.a_compress])
        mm = tm.addMenu(T("מדידה"))
        self.measure_menu = mm
        mm.addAction(self.mode_actions["measure_dist"])
        mm.addAction(self.mode_actions["measure_area"])
        mm.addSeparator()
        self.a_scale = self._act(T("קנה מידה…"), self.tool_scale)
        self.a_calib = self._act(T("כיול לפי מידה ידועה…"), lambda: self.set_mode("measure_cal"))
        self.a_copy_measure = self._act(T("העתק מדידה אחרונה"), self.copy_last_measure)
        self.a_bake = self._act(T("הוסף את המדידות למסמך"), self.bake_measures)
        self.a_clear_measure = self._act(T("נקה מדידות מהמסך"), self.clear_measures)
        mm.addActions([self.a_scale, self.a_calib])
        mm.addSeparator()
        mm.addActions([self.a_copy_measure, self.a_bake, self.a_clear_measure])
        tm.addSeparator()
        self.a_compare = self._act(T("השוואת גרסאות…"), self.tool_compare)
        self.a_dups = self._act(T("חיפוש כפילויות…"), self.tool_duplicates)
        self.a_repair = self._act(T("תיקון קובץ PDF פגום…"), self.tool_repair)
        tm.addActions([self.a_compare, self.a_dups, self.a_repair])
        tm.addSeparator()
        self.a_scan = self._act(T("סריקה ממדפסת או מסורק…"), self.tool_scan)
        self.a_toc = self._act(T("יצירת תוכן עניינים מקושר…"), self.tool_toc)
        tm.addActions([self.a_scan, self.a_toc])
        tm.addSeparator()
        self.a_library = self._act(T("ספריית מסמכים…"), self.tool_library, "Ctrl+Shift+L")
        self.a_add_lib = self._act(T("הוסף את המסמך לספרייה"), self.add_to_library)
        tm.addActions([self.a_library, self.a_add_lib])

        # ----- תצוגה -----
        v = mb.addMenu(T("&תצוגה"))
        self.a_fullscreen = self._act(T("מסך מלא"), self.toggle_fullscreen, "F11", checkable=True)
        v.addAction(self.a_fullscreen)
        v.addSeparator()
        self.layout_menu = v.addMenu(T("פריסת עמודים"))
        self.layout_actions = {}
        lg = QActionGroup(self)
        for k, (label, _icon, sc) in LAYOUTS.items():
            a = self._act(T(label), lambda checked=False, kk=k: self.set_layout_mode(kk), sc, checkable=True)
            lg.addAction(a)
            self.layout_menu.addAction(a)
            self.layout_actions[k] = a
        self.layout_menu.addSeparator()
        self.a_cover = self._act(T("עמוד שער בנפרד"), self.set_cover_alone, checkable=True)
        self.a_cover.setChecked(self.cover_alone)
        self.a_rtl = self._act(T("סדר עמודים מימין לשמאל (ספר עברי)"), self.set_rtl_spread, checkable=True)
        self.a_rtl.setChecked(self.rtl_spread)
        self.layout_menu.addActions([self.a_cover, self.a_rtl])
        v.addSeparator()
        self.a_zoom_in = self._act(T("הגדל"), lambda: self.set_zoom(self.view.zoom * 1.2), "Ctrl++")
        self.a_zoom_out = self._act(T("הקטן"), lambda: self.set_zoom(self.view.zoom / 1.2), "Ctrl+-")
        v.addActions([self.a_zoom_in, self.a_zoom_out])
        v.addAction(self._act(T("התאם לרוחב"), self.fit_width, "Ctrl+1"))
        v.addAction(self._act(T("עמוד שלם"), self.fit_page, "Ctrl+0"))
        v.addAction(self._act(T("גודל אמיתי (100%)"), lambda: self.set_zoom(96 / 72), "Ctrl+2"))
        v.addSeparator()
        am = v.addMenu(T("מראה"))
        self.appearance_actions = {}
        ag = QActionGroup(self)
        for k, label in (("auto", "אוטומטי (לפי Windows)"), ("light", "בהיר"), ("dark", "כהה")):
            a = self._act(T(label), lambda checked=False, kk=k: self.set_appearance(kk), checkable=True)
            ag.addAction(a)
            am.addAction(a)
            self.appearance_actions[k] = a
        self.a_dark = self._act(T("מצב כהה"), self.toggle_dark, "Ctrl+Shift+D")
        v.addAction(self.a_dark)
        self.a_dark_pages = self._act(T("עמודים כהים (קריאה לילית)"), self.set_dark_pages, "Ctrl+Shift+N", checkable=True)
        self.a_dark_pages.setChecked(self.dark_pages)
        v.addAction(self.a_dark_pages)
        # סגנון חלון
        sm = v.addMenu(T("כפתורי חלון"))
        self.style_actions = {}
        sg = QActionGroup(self)
        for k, label in (("windows", "Windows (רגיל)"), ("mac", "macOS (עיגולים צבעוניים)")):
            a = self._act(T(label), lambda checked=False, kk=k: self.set_window_style(kk), checkable=True)
            a.setChecked((k == "mac") == self.mac_frame)
            sg.addAction(a)
            sm.addAction(a)
            self.style_actions[k] = a
        # שפה
        lm = v.addMenu("🌐 " + T("שפה") + ("" if i18n.lang() == "en" else " / Language"))
        self.lang_actions = {}
        lgp = QActionGroup(self)
        for code, (name, _rtl, _q) in i18n.LANGS.items():
            a = self._act(name, lambda checked=False, c=code: self.set_language(c), checkable=True)
            a.setChecked(code == i18n.lang())
            lgp.addAction(a)
            lm.addAction(a)
            self.lang_actions[code] = a
        v.addSeparator()
        self.scroll_menu = v.addMenu(T("גלילה ודפדוף"))
        self._build_scroll_menu(self.scroll_menu)
        v.addSeparator()
        self.a_sidebar = self.thumb_dock.toggleViewAction()
        self.a_sidebar.setText(T("סרגל צד (עמודים / סימניות)"))
        self.a_sidebar.setShortcut(QKeySequence("Ctrl+B"))
        v.addAction(self.a_sidebar)

        h = mb.addMenu(T("&עזרה"))
        h.addAction(self._act(T("קיצורי גלילה, דפדוף ומסך מלא"), self.scroll_help))
        self.a_update = self._act(T("בדוק עדכונים"), self.check_updates)
        h.addAction(self.a_update)
        self.a_donate = self._act(T("תרומה באמצעות PayPal"), self.donate)
        h.addAction(self.a_donate)
        h.addAction(self._act(T("אודות"), self.about))

        # ---------- סרגל כלים ----------
        tb = QToolBar(T("כלים"))
        tb.setObjectName("mainToolbar")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.setIconSize(QSize(18, 18))
        tb.setToolButtonStyle(Qt.ToolButtonIconOnly)
        tb.toggleViewAction().setVisible(False)
        self.addToolBar(tb)
        self.toolbar = tb
        self._icon_actions = []

        def ia(name, act, tip):
            sc = act.shortcut().toString(QKeySequence.NativeText)
            act.setToolTip(f"{tip}  ({sc})" if sc else tip)
            self._icon_actions.append((name, act))
            return act

        tb.addAction(ia("sidebar", self.a_sidebar, T("עמודים וסימניות")))
        tb.addSeparator()
        tb.addAction(ia("open", self.a_open, T("פתח")))
        self.cloud_btn = QToolButton()
        self.cloud_btn.setToolTip(T("פתח מהענן"))
        self.cloud_btn.setPopupMode(QToolButton.InstantPopup)
        self.cloud_btn.setMenu(cm)
        tb.addWidget(self.cloud_btn)
        tb.addAction(ia("save", self.a_save, T("שמור")))
        tb.addAction(ia("print", self.a_preview, T("תצוגה מקדימה לפני הדפסה")))
        tb.addAction(ia("signature", self.a_sign, self.a_sign.text()))
        self.a_lock_tb = self._act(T("נעילה"), self.lock_clicked)
        tb.addAction(self.a_lock_tb)
        tb.addSeparator()
        tb.addAction(ia("undo", self.a_undo, T("בטל")))
        tb.addAction(ia("redo", self.a_redo, T("בצע שוב")))
        sp1 = QWidget()
        sp1.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(sp1)
        seg = QFrame()
        seg.setObjectName("segment")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(2, 2, 2, 2)
        sl.setSpacing(2)
        for key in ("select", "edit", "text", "highlight", "rect", "erase", "note", "image", "measure_dist", "measure_area"):
            act = self.mode_actions[key]
            icon = {"select": "hand", "measure_dist": "ruler", "measure_area": "area"}.get(key, key)
            ia(icon, act, T(MODES[key]))
            btn = QToolButton()
            btn.setDefaultAction(act)
            btn.setIconSize(QSize(18, 18))
            btn.setAutoRaise(True)
            sl.addWidget(btn)
        tb.addWidget(seg)
        sp2 = QWidget()
        sp2.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(sp2)
        tb.addAction(ia("bookmark_add", self.a_bm_add, T("הוסף סימנייה")))
        tb.addAction(ia("search", self.a_find, T("חיפוש והחלפה")))
        tb.addAction(ia("word", self.a_word, T("המרה ל-Word")))
        self.tools_btn = QToolButton()
        self.tools_btn.setToolTip(T("כלים מתקדמים"))
        self.tools_btn.setPopupMode(QToolButton.InstantPopup)
        self.tools_btn.setMenu(tm)
        tb.addWidget(self.tools_btn)
        self.layout_btn = QToolButton()
        self.layout_btn.setPopupMode(QToolButton.InstantPopup)
        self.layout_btn.setMenu(self.layout_menu)
        tb.addWidget(self.layout_btn)
        self.scroll_btn = QToolButton()
        self.scroll_btn.setToolTip(T("גלילה ודפדוף"))
        self.scroll_btn.setPopupMode(QToolButton.InstantPopup)
        self.scroll_btn.setMenu(self.scroll_menu)
        tb.addWidget(self.scroll_btn)
        tb.addAction(self.a_dark)
        tb.addAction(self.a_fullscreen)
        tb.addAction(ia("update", self.a_update, T("בדוק עדכונים")))
        update_btn = tb.widgetForAction(self.a_update)
        update_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        tb.addSeparator()
        tb.addAction(ia("zoom_out", self.a_zoom_out, T("הקטן")))
        self.zoom_box = QComboBox()
        self.zoom_box.setEditable(True)
        self.zoom_box.addItems(["50%", "75%", "100%", "125%", "150%", "200%", "300%", "400%"])
        self.zoom_box.setCurrentText("150%")
        self.zoom_box.setFixedWidth(76)
        self.zoom_box.setToolTip(T("זום (Ctrl + גלגלת)"))
        self.zoom_box.activated.connect(self._zoom_from_box)
        self.zoom_box.lineEdit().returnPressed.connect(self._zoom_from_box)
        self.zoom_box.lineEdit().setAlignment(Qt.AlignCenter)
        tb.addWidget(self.zoom_box)
        tb.addAction(ia("zoom_in", self.a_zoom_in, T("הגדל")))

        self.lock_icon = QLabel()
        self.lock_badge = QLabel("")
        self.lock_badge.setObjectName("lockBadge")
        self.status.addPermanentWidget(self.lock_icon)
        self.status.addPermanentWidget(self.lock_badge)
        self.page_box = QSpinBox()
        self.page_box.setMinimum(1)
        self.page_box.setFixedWidth(56)
        self.page_box.setAlignment(Qt.AlignCenter)
        self.page_box.valueChanged.connect(lambda v: self.goto_page(v - 1) if v - 1 != self.cur else None)
        self.page_total = QLabel("")
        self.page_total.setObjectName("muted")
        self.status.addPermanentWidget(QLabel(T("עמוד")))
        self.status.addPermanentWidget(self.page_box)
        self.status.addPermanentWidget(self.page_total)

    def _build_scroll_menu(self, menu):
        menu.addSection(T("גלגלת העכבר (Ctrl + גלגלת = זום)"))
        self.wheel_actions = {}
        g1 = QActionGroup(self)
        for k, label in WHEEL_MODES.items():
            a = self._act(T(label), lambda checked=False, kk=k: self.set_wheel_mode(kk), checkable=True)
            a.setChecked(self.view.wheel_mode == k)
            g1.addAction(a)
            menu.addAction(a)
            self.wheel_actions[k] = a
        menu.addSection(T("גרירה בעכבר (בכלי היד)"))
        self.drag_actions = {}
        g2 = QActionGroup(self)
        for k, label in DRAG_MODES.items():
            a = self._act(T(label), lambda checked=False, kk=k: self.set_drag_mode(kk), checkable=True)
            a.setChecked(self.view.drag_mode == k)
            g2.addAction(a)
            menu.addAction(a)
            self.drag_actions[k] = a
        menu.addSeparator()
        menu.addAction(self._act(T("קיצורי גלילה, דפדוף ומסך מלא"), self.scroll_help))

    def set_wheel_mode(self, k):
        self.view.wheel_mode = k
        cloud.set_pref("wheel_mode", k)
        for kk, a in self.wheel_actions.items():
            a.setChecked(kk == k)
        if k == "flip" and self.pdf.doc and not self._continuous():
            self.fit_page()
        self.status.showMessage(T("גלגלת:") + " " + T(WHEEL_MODES[k]), 4000)

    def set_drag_mode(self, k):
        self.view.drag_mode = k
        cloud.set_pref("drag_mode", k)
        for kk, a in self.drag_actions.items():
            a.setChecked(kk == k)
        self.set_mode("select")
        self.status.showMessage(T("גרירה:") + " " + T(DRAG_MODES[k]), 5000)

    def scroll_help(self):
        QMessageBox.information(self, T("קיצורי גלילה, דפדוף ומסך מלא"), T(
            "גלגלת העכבר: גלילה (או דפדוף, לפי ההגדרה)\n"
            "Ctrl + גלגלת: זום  •  Shift + גלגלת: גלילה לצדדים\n\n"
            "פריסת עמודים: עמוד בודד (Ctrl+4) • גלילה רציפה (Ctrl+5) • זה לצד זה (Ctrl+6) • זה לצד זה ברצף (Ctrl+7)\n\n"
            "מסך מלא: F11 • יציאה: Esc • הזיזו את העכבר לראש המסך כדי לראות את סרגל הכלים\n\n"
            "גרירה: בכלי היד – הזזת הדף או החלקה מדפדפת\n"
            "כפתור אמצעי + גרירה, או רווח + גרירה – הזזת הדף בכל כלי\n\n"
            "הזזת טקסט: בכלי 'עריכה והזזה של טקסט' – לחיצה עורכת, גרירה מזיזה (Ctrl+Z לביטול)\n\n"
            "מקלדת: PageDown – הבא • PageUp – הקודם • Home / End – ראשון / אחרון"))

    def _update_enabled(self):
        has = self.pdf.doc is not None
        for a in (self.a_save, self.a_saveas, self.a_save_cloud, self.a_word, self.a_print, self.a_preview, self.a_sign, self.a_undo,
                  self.a_redo, self.a_find, self.a_rot, self.a_rotl, self.a_del, self.a_ins, self.a_merge,
                  self.a_zoom_in, self.a_zoom_out, self.a_sidebar, self.a_bm_add, self.a_bm_show,
                  self.a_lock, self.a_lock_tb, self.a_first, self.a_last, self.a_next, self.a_prev,
                  self.a_qr, self.a_extract, self.a_compress, self.a_compare, self.a_toc, self.a_scale,
                  self.a_calib, self.a_copy_measure, self.a_bake, self.a_clear_measure):
            a.setEnabled(has)
        self.a_add_lib.setEnabled(has and bool(self.pdf.path))
        for a in self.mode_actions.values():
            a.setEnabled(has)
        self.zoom_box.setEnabled(has)
        self.page_box.setEnabled(has)
        self.stack.setCurrentWidget(self.view if has else self.welcome)
        if has and not getattr(self, "_dock_shown", False):
            self.thumb_dock.show()
            self._dock_shown = True
        self._update_lock_ui()

    def _update_title(self):
        if self.pdf.doc:
            star = " *" if self.pdf.modified else ""
            title = f"{self.pdf.display_name}{star} - {app_name()}"
        else:
            title = app_name()
        self.setWindowTitle(title)
        self.titlebar.set_title(title)

    # ---------------- פריסת עמודים ----------------
    def _continuous(self):
        return self.layout_mode in ("continuous", "two_continuous")

    def _rows(self, all_rows=False):
        n = self.pdf.page_count
        if self.layout_mode in ("single", "continuous"):
            rows = [[i] for i in range(n)]
        else:
            rows, i = [], 0
            if self.cover_alone and n > 0:
                rows.append([0])
                i = 1
            while i < n:
                rows.append(list(range(i, min(i + 2, n))))
                i += 2
        if all_rows or self._continuous():
            return rows
        return [next((r for r in rows if self.cur in r), rows[0] if rows else [])]

    def relayout(self, keep_anchor=True):
        if not self.pdf.doc:
            return
        anchor = self.view.anchor_top() if keep_anchor else None
        rows = self._rows()
        sizes = {}
        for r in rows:
            for p in r:
                pr = self.pdf.doc[p].rect
                sizes[p] = (pr.width, pr.height)
        two = self.layout_mode in ("two", "two_continuous")
        self.view.page_color = QColor(30, 30, 30) if self.dark_pages else QColor("white")
        self.view.set_layout(rows, sizes, self.view.zoom, self.rtl_spread and two, self._continuous())
        if anchor and anchor[0] in self.view.places:
            self.view.scroll_to(anchor[0], anchor[1], margin=0)
        elif self.cur in self.view.places:
            self.view.scroll_to(self.cur)
        self._update_page_ui()

    def set_layout_mode(self, k):
        if k not in LAYOUTS:
            return
        self.layout_mode = k
        cloud.set_pref("layout_mode", k)
        self._update_layout_ui()
        if not self.pdf.doc:
            return
        if k in ("two", "two_continuous"):
            self.fit_width(render=False)
        self.relayout(keep_anchor=False)
        self.view.scroll_to(self.cur)
        self.view.set_mode(self.view.mode)
        self.status.showMessage(T("פריסה:") + " " + T(LAYOUTS[k][0]), 3000)

    def set_cover_alone(self, on):
        self.cover_alone = bool(on)
        cloud.set_pref("cover_alone", self.cover_alone)
        if self.pdf.doc and self.layout_mode in ("two", "two_continuous"):
            self.relayout(keep_anchor=False)
            self.view.scroll_to(self.cur)

    def set_rtl_spread(self, on):
        self.rtl_spread = bool(on)
        cloud.set_pref("rtl_spread", self.rtl_spread)
        if self.pdf.doc and self.layout_mode in ("two", "two_continuous"):
            self.relayout()

    def _update_layout_ui(self):
        for k, a in self.layout_actions.items():
            a.setChecked(k == self.layout_mode)
        self.layout_btn.setIcon(theme.make_icon(LAYOUTS[self.layout_mode][1], self.t))
        self.layout_btn.setToolTip(T("פריסת עמודים") + ": " + T(LAYOUTS[self.layout_mode][0]))
        two = self.layout_mode in ("two", "two_continuous")
        self.a_cover.setEnabled(two)
        self.a_rtl.setEnabled(two)

    # ---------------- מסך מלא ----------------
    def toggle_fullscreen(self, *_):
        if self.isFullScreen():
            self._exit_fullscreen()
        else:
            self._enter_fullscreen()

    def _enter_fullscreen(self):
        self._fs = {"dock": self.thumb_dock.isVisible(), "max": self.isMaximized()}
        for w in (self.top_area, self.toolbar, self.status):
            w.hide()
        self.thumb_dock.hide()
        self._fs_reveal = False
        self.showFullScreen()
        self._update_frame_margins()
        self._update_fs_ui()
        QTimer.singleShot(200, lambda: self.toast.show_text(
            T("מסך מלא  •  Esc או F11 ליציאה  •  הזיזו את העכבר לראש המסך לסרגל הכלים"), 3000))

    def _exit_fullscreen(self):
        fs = self._fs or {}
        self.top_area.show()
        self.toolbar.show()
        self.status.show()
        if fs.get("dock", self.pdf.doc is not None):
            self.thumb_dock.show()
        if fs.get("max"):
            self.showMaximized()
        else:
            self.showNormal()
        self._fs = None
        self._fs_reveal = False
        self.toast.hide()
        self.titlebar.setVisible(self.mac_frame)
        self._update_frame_margins()
        self._update_fs_ui()

    def _update_fs_ui(self):
        fs = self.isFullScreen()
        self.a_fullscreen.setChecked(fs)
        self.a_fullscreen.setIcon(theme.make_icon("fullscreen_exit" if fs else "fullscreen", self.t))
        self.a_fullscreen.setToolTip(T("יציאה ממסך מלא (Esc)") if fs else T("מסך מלא (F11)"))

    def _fs_mouse(self, y):
        if y < 4 and not self.toolbar.isVisible():
            self.toolbar.show()
            self._fs_reveal = True
        elif self._fs_reveal and y > 90:
            self.toolbar.hide()
            self._fs_reveal = False

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape and self.isFullScreen():
            self._exit_fullscreen()
            return
        super().keyPressEvent(ev)

    # ---------------- נעילה ----------------
    def _update_lock_ui(self):
        locked = bool(self.pdf.doc) and self.pdf.is_locked
        if hasattr(self, "a_lock_tb"):
            self.a_lock_tb.setIcon(theme.make_icon("lock" if locked else "unlock", self.t,
                                                   self.t["accent"] if locked else None))
            self.a_lock_tb.setToolTip(T("המסמך נעול בסיסמה – לחץ לשינוי או להסרה") if locked else T("נעל את המסמך בסיסמה"))
            self.a_change_pw.setEnabled(locked)
            self.a_unlock.setEnabled(locked)
            self.a_lock.setEnabled(bool(self.pdf.doc) and not locked)
            self.lock_badge.setText(T("נעול בסיסמה") if locked else "")
            self.lock_icon.setPixmap(theme.svg_icon("lock", self.t["text2"], 14) if locked else QPixmap())
            self.lock_icon.setVisible(locked)

    def lock_clicked(self):
        if not self.pdf.doc:
            return
        if not self.pdf.is_locked:
            return self.lock_doc()
        m = QMenu(self)
        m.addAction(T("שנה סיסמה..."), self.change_password)
        m.addAction(T("הסר נעילה..."), self.unlock_doc)
        btn = self.toolbar.widgetForAction(self.a_lock_tb)
        m.exec(btn.mapToGlobal(QPoint(0, btn.height())) if btn else self.cursor().pos())

    def _ask_save_now(self, msg):
        if QMessageBox.question(self, app_name(), msg + "\n\n" + T("לשמור את הקובץ עכשיו?")) == QMessageBox.Yes:
            self.save()

    def lock_doc(self):
        if not self.pdf.doc:
            return
        dlg = PasswordDialog(self, "set", t=self.t)
        if dlg.exec():
            self.pdf.set_lock(dlg.password())
            self._update_lock_ui()
            self._update_title()
            self._ask_save_now(T("הנעילה תחול על הקובץ בשמירה."))

    def _verify_current(self, title):
        dlg = PasswordDialog(self, "enter", title=title, message=T("לאישור, הזן את הסיסמה הנוכחית של המסמך."), t=self.t)
        while dlg.exec():
            if dlg.password() == self.pdf.lock_pw:
                return True
            dlg.set_error(T("סיסמה שגויה"))
        return False

    def change_password(self):
        if not self.pdf.is_locked or not self._verify_current(T("שינוי סיסמה")):
            return
        dlg = PasswordDialog(self, "set", title=T("סיסמה חדשה"), t=self.t)
        if dlg.exec():
            self.pdf.set_lock(dlg.password())
            self._update_title()
            self._ask_save_now(T("הסיסמה החדשה תחול בשמירה."))

    def unlock_doc(self):
        if not self.pdf.is_locked or not self._verify_current(T("הסרת נעילה")):
            return
        self.pdf.remove_lock()
        self._update_lock_ui()
        self._update_title()
        self._ask_save_now(T("הנעילה הוסרה – הקובץ ייפתח בלי סיסמה לאחר השמירה."))

    # ---------------- טעינה ----------------
    def maybe_save(self):
        if self.pdf.doc and self.pdf.modified:
            r = QMessageBox.question(self, app_name(), T("יש שינויים שלא נשמרו. לשמור אותם?"),
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Save:
                return self.save()
            return r == QMessageBox.Discard
        return True

    def load(self, path=None, data=None, name=None, cloud_item=None):
        if not self.maybe_save():
            return
        try:
            self.pdf.open(path=path, data=data, name=name)
        except PermissionError:
            dlg = PasswordDialog(self, "enter", title=T("המסמך מוגן בסיסמה"),
                                 message=T("\"{name}\" נעול.\nהזן את הסיסמה כדי לפתוח אותו.", name=self.pdf.display_name),
                                 t=self.t)
            ok = False
            while dlg.exec():
                if self.pdf.authenticate(dlg.password()):
                    ok = True
                    break
                dlg.set_error(T("סיסמה שגויה, נסה שוב"))
            if not ok:
                self.pdf.doc = None
                self._update_enabled()
                return
        except Exception as e:
            QMessageBox.critical(self, app_name(), T("לא ניתן לפתוח את הקובץ:") + f"\n{e}")
            return
        self.cloud_item = cloud_item
        self.cur = 0
        self.view.measures = []
        self.view.reset()
        self._update_enabled()
        QApplication.processEvents()
        if self.view.wheel_mode == "flip" and not self._continuous():
            self.fit_page(render=False)
        else:
            self.fit_width(render=False)
        self.refresh(all_thumbs=True, keep_anchor=False)
        n = self.reload_bookmarks()
        if n:
            self.show_sidebar_tab(1)
            self.status.showMessage(T("נפתח: {name}  •  נמצאו {n} סימניות שהוגדרו בקובץ", name=self.pdf.display_name, n=n), 8000)
        else:
            self.show_sidebar_tab(0)
            self.status.showMessage(T("נפתח: {name}", name=self.pdf.display_name), 5000)

    def new_doc(self):
        if not self.maybe_save():
            return
        self.pdf.new_blank()
        self.cloud_item = None
        self.cur = 0
        self.view.reset()
        self._update_enabled()
        self.refresh(all_thumbs=True, keep_anchor=False)
        self.reload_bookmarks()

    def open_local(self):
        path, _ = QFileDialog.getOpenFileName(self, T("פתח קובץ PDF"), self._last_dir(), T("קבצי PDF") + " (*.pdf)")
        if path:
            self._remember_dir(path)
            self.load(path=path)

    def _last_dir(self):
        return cloud.get_pref("last_dir", os.path.join(os.path.expanduser("~"), "Documents"))

    def _remember_dir(self, path):
        cloud.set_pref("last_dir", os.path.dirname(path))

    def _fill_cloud_folders(self):
        m = self.cloud_folders_menu
        m.clear()
        folders = cloud.detect_cloud_folders()
        if not folders:
            a = m.addAction(T("לא נמצאו תיקיות ענן מסונכרנות"))
            a.setEnabled(False)
            return
        for name, path in folders.items():
            m.addAction(name, lambda p=path: self._open_from_folder(p))

    def _open_from_folder(self, folder):
        path, _ = QFileDialog.getOpenFileName(self, T("פתח PDF מהענן"), folder, T("קבצי PDF") + " (*.pdf)")
        if path:
            self.load(path=path)

    def open_url(self):
        url, ok = QInputDialog.getText(self, T("פתיחה מקישור"),
                                       T("הדבק קישור שיתוף לקובץ PDF\n(OneDrive / SharePoint / Google Drive / Dropbox / קישור ישיר):"))
        if not ok or not url.strip():
            return
        run_in_thread(self, cloud.download_from_url, lambda res: self.load(data=res[0], name=res[1]),
                      lambda msg: QMessageBox.warning(self, app_name(), T("ההורדה נכשלה") + f":\n{msg}"),
                      url.strip(), busy_text=T("מוריד את הקובץ..."))

    def _graph_client(self):
        if self.graph and self.graph.token:
            return self.graph
        cfg = cloud.load_config()
        if not cfg.get("client_id"):
            r = QMessageBox.question(self, app_name(), T(
                "החיבור הישיר ל-OneDrive/SharePoint דורש הגדרת Client ID (פעם אחת).\nלפתוח את ההגדרות עכשיו?\n\n"
                "טיפ: ניתן גם לפתוח קבצים מתיקיית OneDrive המסונכרנת במחשב או מקישור שיתוף."))
            if r == QMessageBox.Yes:
                self.cloud_settings()
            cfg = cloud.load_config()
            if not cfg.get("client_id"):
                return None
        try:
            self.graph = cloud.GraphClient(cfg["client_id"], cfg.get("tenant", "organizations"))
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                user = self.graph.login()
            finally:
                QApplication.restoreOverrideCursor()
            self.status.showMessage(T("מחובר כ-{user}", user=user), 5000)
            return self.graph
        except Exception as e:
            QMessageBox.warning(self, app_name(), T("ההתחברות נכשלה") + f":\n{e}")
            self.graph = None
            return None

    def open_graph(self):
        g = self._graph_client()
        if not g:
            return
        dlg = CloudBrowser(self, g)
        if dlg.exec() and dlg.selected:
            it = dlg.selected
            run_in_thread(self, g.download, lambda data: self.load(data=data, name=it["name"], cloud_item=it),
                          lambda msg: QMessageBox.warning(self, app_name(), msg), it,
                          busy_text=T("מוריד את {name}...", name=it["name"]))

    def save_to_graph(self):
        if not self.pdf.doc:
            return
        g = self._graph_client()
        if not g:
            return
        data = self.pdf.save_bytes()
        item = self.cloud_item
        if item:
            r = QMessageBox.question(self, app_name(), T("לשמור בחזרה על הקובץ המקורי '{name}' בענן?\n(לא = בחירת מיקום ושם חדשים)",
                                                         name=item["name"]))
            if r == QMessageBox.Yes:
                self._run_upload(lambda: g.replace_content(data, item))
                return
        dlg = CloudBrowser(self, g, pick_folder=True)
        if not dlg.exec():
            return
        name, ok = QInputDialog.getText(self, app_name(), T("שם הקובץ:"), text=self.pdf.display_name)
        if not ok or not name.strip():
            return
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        sel = dlg.selected
        self._run_upload(lambda: g.upload(data, name, sel.get("drive_id"), sel.get("id")))

    def _run_upload(self, fn):
        def done(url):
            self.pdf.modified = False
            self._update_title()
            QMessageBox.information(self, app_name(), T("הקובץ נשמר בענן ✔") + f"\n{url or ''}")
        run_in_thread(self, fn, done, lambda m: QMessageBox.warning(self, app_name(), m), busy_text=T("מעלה לענן..."))

    def cloud_settings(self):
        CloudSettingsDialog(self).exec()
        self.graph = None

    def graph_logout(self):
        try:
            cfg = cloud.load_config()
            if cfg.get("client_id"):
                cloud.GraphClient(cfg["client_id"], cfg.get("tenant", "organizations")).logout()
        except Exception:
            pass
        self.graph = None
        self.status.showMessage(T("התנתקת מ-Microsoft 365"), 4000)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if p.lower().endswith(".pdf"):
                self.load(path=p)
                break

    # ---------------- שמירה ----------------
    def _saved_msg(self):
        return T("נשמר ✔") + ("  •  " + T("הקובץ נעול בסיסמה") if self.pdf.is_locked else "")

    def save(self):
        if not self.pdf.doc:
            return False
        if not self.pdf.path:
            return self.save_as()
        try:
            self.pdf.save()
        except Exception as e:
            QMessageBox.critical(self, app_name(), T("השמירה נכשלה") + f":\n{e}\n\n" +
                                 T("נסה 'שמור בשם' (ייתכן שהקובץ פתוח בתוכנה אחרת)."))
            return False
        self._update_title()
        self.status.showMessage(self._saved_msg(), 4000)
        return True

    def save_as(self):
        if not self.pdf.doc:
            return False
        start = os.path.join(self._last_dir(), self.pdf.display_name)
        path, _ = QFileDialog.getSaveFileName(self, T("שמור בשם"), start, T("קבצי PDF") + " (*.pdf)")
        if not path:
            return False
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            self.pdf.save(path)
        except Exception as e:
            QMessageBox.critical(self, app_name(), T("השמירה נכשלה") + f":\n{e}")
            return False
        self._remember_dir(path)
        self._update_title()
        self.status.showMessage(self._saved_msg(), 4000)
        return True

    # ---------------- ייצוא ----------------
    def export_word(self):
        if not self.pdf.doc:
            return
        dlg = WordExportDialog(self)
        if not dlg.exec():
            return
        base = os.path.splitext(self.pdf.display_name)[0] + ".docx"
        path, _ = QFileDialog.getSaveFileName(self, T("שמירה כמסמך Word"), os.path.join(self._last_dir(), base),
                                              T("מסמך Word") + " (*.docx)")
        if not path:
            return
        if not path.lower().endswith(".docx"):
            path += ".docx"
        data = self.pdf.plain_bytes()
        self._conv = {"path": path, "mode": dlg.mode(), "open": dlg.open_after.isChecked()}
        prog = QProgressDialog(T("מכין את ההמרה…"), T("ביטול"), 0, 100, self)
        prog.setWindowTitle(T("המרה ל-Word"))
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setFixedHeight(6)
        prog.setBar(bar)
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(0)
        prog.setMinimumWidth(380)
        prog.setAutoClose(False)
        prog.setAutoReset(False)
        prog.setValue(0)
        self._conv_prog = prog
        job = ConvertJob(data, path, dlg.mode(), self)
        self._conv_job = job
        job.progressed.connect(self._conv_progress)
        job.succeeded.connect(self._conv_done)
        job.failed.connect(self._conv_failed)
        job.cancelled_sig.connect(self._conv_cancelled)
        job.finished.connect(job.deleteLater)
        prog.canceled.connect(self._conv_cancel_clicked)
        prog.show()
        job.start()

    def _conv_progress(self, pct, text):
        p = getattr(self, "_conv_prog", None)
        if p:
            p.setValue(max(p.value(), min(pct, 99)))
            p.setLabelText(text)

    def _conv_cancel_clicked(self):
        job = getattr(self, "_conv_job", None)
        if job:
            job.cancel()
            self._conv_prog.setLabelText(T("מבטל…"))
            self._conv_prog.show()

    def _conv_close(self):
        p = getattr(self, "_conv_prog", None)
        if p:
            try:
                p.canceled.disconnect(self._conv_cancel_clicked)
            except (RuntimeError, TypeError):
                pass
            p.close()
            p.deleteLater()
        self._conv_prog = None
        self._conv_job = None

    def _conv_done(self, method):
        self._conv_close()
        c = self._conv
        msg = T("ההמרה הושלמה ✔")
        if method == "flow" and c["mode"] == "auto":
            msg += "\n" + T("(בוצעה כטקסט זורם כדי לשמור על העברית)")
        elif method == "flow-timeout":
            msg += "\n" + T("(שמירת הפריסה לקחה יותר מדי זמן – בוצעה המרה מהירה כטקסט זורם)")
        self.status.showMessage(msg.replace("\n", " "), 8000)
        if c["open"] and hasattr(os, "startfile"):
            try:
                os.startfile(c["path"])
                return
            except OSError:
                pass
        QMessageBox.information(self, app_name(), msg + f"\n{c['path']}")

    def _conv_failed(self, m):
        self._conv_close()
        QMessageBox.critical(self, app_name(), T("ההמרה נכשלה") + f":\n{m}\n\n" +
                             T("טיפ: נסה שוב עם האפשרות \"טקסט זורם מימין לשמאל\"."))

    def _conv_cancelled(self):
        self._conv_close()
        self.status.showMessage(T("ההמרה בוטלה"), 4000)

    def export_txt(self):
        if not self.pdf.doc:
            return
        path, _ = QFileDialog.getSaveFileName(self, T("ייצוא טקסט"), os.path.splitext(self.pdf.display_name)[0] + ".txt",
                                              T("טקסט") + " (*.txt)")
        if path:
            self.pdf.export_text(path)
            self.status.showMessage(T("יוצא ✔"), 3000)

    def export_images(self):
        if not self.pdf.doc:
            return
        d = QFileDialog.getExistingDirectory(self, T("בחר תיקייה לשמירת התמונות"))
        if d:
            self.pdf.export_images(d)
            self.status.showMessage(T("יוצא ✔"), 3000)

    def extract_pages(self):
        if not self.pdf.doc:
            return
        txt, ok = QInputDialog.getText(self, T("חילוץ עמודים"),
                                       T("אילו עמודים? (לדוגמה: 1-3,5)  סה\"כ {n} עמודים", n=self.pdf.page_count))
        if not ok or not txt.strip():
            return
        pages = []
        try:
            for part in txt.replace(" ", "").split(","):
                if "-" in part:
                    a, b = part.split("-")
                    pages += list(range(int(a) - 1, int(b)))
                else:
                    pages.append(int(part) - 1)
            pages = [p for p in pages if 0 <= p < self.pdf.page_count]
        except ValueError:
            QMessageBox.warning(self, app_name(), T("טווח עמודים לא תקין"))
            return
        if not pages:
            return
        path, _ = QFileDialog.getSaveFileName(self, T("שמור עמודים"), T("עמודים") + ".pdf", "PDF (*.pdf)")
        if path:
            self.pdf.extract_pages(pages, path)
            self.status.showMessage(T("נשמר ✔"), 3000)

    def add_signature(self):
        if not self.pdf.doc:
            return
        from signatures import SignatureDialog
        index = self.cur
        dialog = SignatureDialog(self, self.pdf, index)
        try:
            if dialog.exec() == QDialog.Accepted:
                self.refresh(changed=[index])
                self.set_mode("select")
        finally:
            dialog.deleteLater()

    def print_doc(self):
        if not self.pdf.doc:
            return
        try:
            from printing import PrintPreviewDialog
            dlg = PrintPreviewDialog(self, self.pdf, self.cur)
            try:
                dlg.exec()
            finally:
                dlg.deleteLater()
        except ImportError:
            QMessageBox.warning(self, app_name(), T("רכיב ההדפסה אינו זמין"))
        except Exception:
            QMessageBox.warning(self, app_name(), T("לא ניתן ליצור תצוגה מקדימה."))

    def donate(self):
        if QMessageBox.question(self, T("תרומה באמצעות PayPal"), T(
                "התרומה למפתח היא וולונטרית ואינה פותחת תכונות נוספות. כל התכונות זמינות בחינם.\nMicrosoft אינה נותנת חסות לתרומה.\n\nלפתוח את PayPal בדפדפן?"),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl("https://paypal.me/Omerq1770"))

    def external_print_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(T("הדפסה מתוכנה אחרת..."))
        dlg.setMinimumWidth(480)
        layout = QVBoxLayout(dlg)
        label = QLabel(T("1. פתח את המסמך בתוכנה אחרת (Word, דפדפן ועוד).\n2. לחץ Ctrl+P ובחר PDFEditorHE (אם הותקנה) או Microsoft Print to PDF.\n3. שמור את קובץ ה-PDF בתיקייה שלהלן, ואז פתח אותו כאן."))
        label.setWordWrap(True)
        layout.addWidget(label)
        path = QLineEdit(str(external_print.inbox_path()))
        path.setReadOnly(True)
        path.setLayoutDirection(Qt.LeftToRight)
        layout.addWidget(path)
        row = QHBoxLayout()
        folder = QPushButton(T("פתח תיקיית הדפסות"))
        folder.clicked.connect(self.open_print_folder)
        row.addWidget(folder)
        opened = QPushButton(T("פתח PDF שהודפס"))
        opened.clicked.connect(lambda: self.open_print_result(choose=True))
        row.addWidget(opened)
        layout.addLayout(row)
        watch = QCheckBox(T("הצג הודעה כשנוסף PDF חדש לתיקייה (רק כשהתוכנה פתוחה)") if updates.is_packaged() else T("פתח PDF חדש אוטומטית מהתיקייה (רק כשהתוכנה פתוחה)"))
        watch.setObjectName("printInboxWatch")
        watch.setChecked(self.print_watch.isActive())
        watch.toggled.connect(self._set_print_watch)
        layout.addWidget(watch)
        if sys.platform == "win32" and not updates.is_packaged():
            description = QLabel(T("מדפסת PDFEditorHE היא תור הדפסה אופציונלי המבוסס על Microsoft Print to PDF. ההתקנה דורשת הרשאת מנהל ואינה משנה את ברירת המחדל."))
            description.setWordWrap(True)
            layout.addWidget(description)
            row = QHBoxLayout()
            add = QPushButton(T("התקן מדפסת PDFEditorHE"))
            add.clicked.connect(lambda: self._configure_external_printer(dlg, False))
            remove = QPushButton(T("הסר מדפסת PDFEditorHE"))
            remove.clicked.connect(lambda: self._configure_external_printer(dlg, True))
            row.addWidget(add)
            row.addWidget(remove)
            layout.addLayout(row)
        else:
            note = QLabel(T("בגרסת החנות השתמש ב-Microsoft Print to PDF המובנית ב-Windows."))
            note.setWordWrap(True)
            layout.addWidget(note)
        close = QPushButton(T("סגור"))
        close.clicked.connect(dlg.accept)
        layout.addWidget(close, 0, Qt.AlignHCenter)
        dlg.exec()

    def _configure_external_printer(self, dialog, remove):
        text = T("להסיר את תור ההדפסה PDFEditorHE בלבד?") if remove else T("להוסיף את מדפסת PDFEditorHE באמצעות הדרייבר המובנה של Microsoft ולהפעיל קבלה מתיקיית ההדפסות? Windows יבקש הרשאת מנהל.")
        if QMessageBox.question(dialog, app_name(), text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        def done(code):
            if code == 0:
                if not remove:
                    self._set_print_watch(True)
                    check = dialog.findChild(QCheckBox, "printInboxWatch")
                    if check is not None:
                        check.blockSignals(True)
                        check.setChecked(self.print_watch.isActive())
                        check.blockSignals(False)
                QMessageBox.information(dialog, app_name(), T("פעולת המדפסת הושלמה בהצלחה."))
            elif code == 2:
                QMessageBox.warning(dialog, app_name(), T("Microsoft Print to PDF אינה זמינה. הפעל אותה בתכונות Windows ונסה שוב."))
            elif code == 3:
                QMessageBox.warning(dialog, app_name(), T("כבר קיימת מדפסת אחרת בשם PDFEditorHE. לא בוצע בה שינוי."))
            elif code != 4:
                QMessageBox.warning(dialog, app_name(), T("לא ניתן להשלים את פעולת המדפסת. בדוק את ההרשאות ושירות ההדפסה."))
        run_in_thread(dialog, external_print.configure_printer, done,
                      lambda _: done(1), remove, busy_text=T("מגדיר מדפסת..."))

    def open_print_folder(self):
        try:
            folder = external_print.inbox_path()
            folder.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        except OSError:
            QMessageBox.warning(self, app_name(), T("לא ניתן לפתוח את תיקיית ההדפסות."))

    def _print_snapshot(self):
        result = {}
        try:
            for p in external_print.inbox_path().iterdir():
                if p.suffix.lower() != ".pdf" or p.is_symlink() or not p.is_file():
                    continue
                try:
                    st = p.stat()
                    result[str(p)] = (st.st_size, st.st_mtime_ns)
                except OSError:
                    pass
        except OSError:
            pass
        return result

    def _set_print_watch(self, enabled, persist=True):
        if enabled:
            try:
                external_print.inbox_path().mkdir(parents=True, exist_ok=True)
                if not self._print_lock.isLocked() and not self._print_lock.tryLock(0):
                    # Another PDFEditorHE window owns the active receiver.
                    return
                self._print_seen = self._print_snapshot()
                self._print_candidates = {}
                self.print_watch.start()
            except OSError:
                enabled = False
        if not enabled:
            self.print_watch.stop()
            if self._print_lock.isLocked():
                self._print_lock.unlock()
        if persist:
            cloud.set_pref("watch_print_inbox", bool(enabled))

    def _scan_print_inbox(self):
        snapshot = self._print_snapshot()
        for path, state in snapshot.items():
            if self._print_seen.get(path) == state or state[0] < 16:
                continue
            if self._print_candidates.get(path) != state:
                self._print_candidates[path] = state
                continue
            try:
                with open(path, "rb") as stream:
                    if stream.read(5) != b"%PDF-":
                        continue
                    stream.seek(max(0, state[0] - 2048))
                    if b"%%EOF" not in stream.read():
                        continue
            except OSError:
                continue
            self._print_seen[path] = state
            self._print_candidates.pop(path, None)
            if path not in self._print_ready:
                self._print_ready.append(path)
            self.print_inbox_button.show()
            self.status.showMessage(T("קובץ PDF חדש התקבל מתיקיית ההדפסות."), 6000)
        self._print_seen = {p: st for p, st in self._print_seen.items() if p in snapshot}
        self._print_candidates = {p: st for p, st in self._print_candidates.items() if p in snapshot}
        self._print_ready = [p for p in self._print_ready if p in snapshot]
        self.print_inbox_button.setVisible(bool(self._print_ready))
        # The user opted in. Launch a fresh viewer so no open edits are replaced.
        # Store edition uses the in-app receipt instead of starting an unpackaged process.
        if self._print_ready and not updates.is_packaged() and sys.platform == "win32" and not QApplication.activeModalWidget():
            path = self._print_ready[0]
            args = ["--print-received", path]
            if not getattr(sys, "frozen", False):
                args.insert(0, os.path.abspath(__file__))
            started, _pid = QProcess.startDetached(sys.executable, args)
            if started:
                self._print_ready.pop(0)
                self.print_inbox_button.setVisible(bool(self._print_ready))

    def open_print_result(self, _checked=False, choose=False):
        path = self._print_ready[0] if self._print_ready and not choose else None
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, T("פתח PDF שהודפס"), str(external_print.inbox_path()), "PDF (*.pdf)")
        if path:
            self.load(path=path)
            if self.pdf.path and os.path.normcase(os.path.abspath(self.pdf.path)) == os.path.normcase(os.path.abspath(path)):
                self._print_ready = [p for p in self._print_ready if p != path]
                self.print_inbox_button.setVisible(bool(self._print_ready))

    # ---------------- רינדור ----------------
    def _page_pixmap(self, p):
        key = (round(self.view.zoom, 4), self._dpr(), self.dark_pages)
        c = self._pix_cache.get(p)
        if c and c[0] == key:
            self._pix_cache.move_to_end(p)
            return c[1]
        pm = pix_to_qpixmap(self.pdf.render_page(p, self.view.zoom * key[1]), key[1], self.dark_pages)
        self._pix_cache[p] = (key, pm)
        while len(self._pix_cache) > 40:
            self._pix_cache.popitem(last=False)
        return pm

    def _page_spans(self, p):
        s = self._span_cache.get(p)
        if s is None:
            s = self.pdf.spans_on_page(p)
            self._span_cache[p] = s
        return s

    def _page_links(self, p):
        # Only compute links for pages the user actually points at.
        key = (id(self.pdf.doc), p)
        if key not in self._link_cache:
            self._link_cache[key] = self.pdf.links_on_page(p)
            while len(self._link_cache) > 40:
                self._link_cache.popitem(last=False)
        else:
            self._link_cache.move_to_end(key)
        return self._link_cache[key]

    def refresh(self, all_thumbs=False, changed=None, keep_anchor=True):
        if not self.pdf.doc:
            return
        self.cur = max(0, min(self.cur, self.pdf.page_count - 1))
        self._pix_cache.clear()
        self._span_cache.clear()
        self._link_cache.clear()
        self.relayout(keep_anchor=keep_anchor)
        if all_thumbs or self.thumbs.count() != self.pdf.page_count:
            self._build_thumbs()
        else:
            for p in (changed or [self.cur]):
                self._update_thumb(p)
        self._update_title()

    def _update_page_ui(self):
        if not self.pdf.doc:
            return
        self.page_box.blockSignals(True)
        self.page_box.setMaximum(self.pdf.page_count)
        self.page_box.setValue(self.cur + 1)
        self.page_box.blockSignals(False)
        self.page_total.setText(T("מתוך {n}", n=self.pdf.page_count))
        self.page_lbl.setText(mode_label(self.view.mode))
        self.thumbs.blockSignals(True)
        self.thumbs.setCurrentRow(self.cur)
        self.thumbs.blockSignals(False)

    def _on_visible_page(self, p):
        if self._continuous() and p != self.cur:
            self.cur = p
            self._update_page_ui()
            if self.isFullScreen():
                self.page_toast.show_text(f"{p + 1} / {self.pdf.page_count}", 1200, bottom=True)

    def _thumb_icon(self, i):
        pg = self.pdf.doc[i]
        dpr = self._dpr()
        z = 160 / max(pg.rect.width, pg.rect.height)
        pm = pix_to_qpixmap(self.pdf.render_page(i, z * dpr), dpr, self.dark_pages)
        ic = QIcon()
        ic.addPixmap(pm, QIcon.Normal)
        ic.addPixmap(pm, QIcon.Selected)
        return ic

    def _build_thumbs(self):
        self.thumbs.blockSignals(True)
        self.thumbs.clear()
        n = self.pdf.page_count
        for i in range(n):
            it = QListWidgetItem(self._thumb_icon(i) if i < 60 else QIcon(), str(i + 1))
            it.setTextAlignment(Qt.AlignHCenter)
            self.thumbs.addItem(it)
        self.thumbs.setCurrentRow(self.cur)
        self.thumbs.blockSignals(False)
        if n > 60:
            self._lazy_i = 60
            QTimer.singleShot(50, self._lazy_thumbs)

    def _lazy_thumbs(self):
        n = min(self.pdf.page_count, self.thumbs.count())
        end = min(self._lazy_i + 10, n)
        for i in range(self._lazy_i, end):
            self.thumbs.item(i).setIcon(self._thumb_icon(i))
        self._lazy_i = end
        if end < n:
            QTimer.singleShot(30, self._lazy_thumbs)

    def _update_thumb(self, i):
        if 0 <= i < self.thumbs.count():
            self.thumbs.item(i).setIcon(self._thumb_icon(i))

    # ---------------- ניווט ----------------
    def goto_page(self, i):
        if not self.pdf.doc or not (0 <= i < self.pdf.page_count):
            return
        self.cur = i
        if not self._continuous() and i not in self.view.places:
            self.relayout(keep_anchor=False)
        self.view.scroll_to(i)
        self._update_page_ui()
        if self.isFullScreen() and not self._continuous():
            self.page_toast.show_text(f"{i + 1} / {self.pdf.page_count}", 1200, bottom=True)

    def follow_link(self, link):
        if link["kind"] == "page":
            p = link["page"]
            if not self.pdf.doc or not (0 <= p < self.pdf.page_count):
                return
            self.goto_page(p)
            point = link.get("point")
            if point is not None:
                rect = self.pdf.doc[p].rect
                x = max(0.0, min(point[0], rect.width))
                y = max(0.0, min(point[1], rect.height))
                self.view.scroll_to(p, y, margin=12, x_local=x)
                self.cur = p
                self._update_page_ui()
            return
        if link["kind"] == "web":
            value = self.pdf._safe_web_url(link.get("url"))
            url = QUrl(value or "", QUrl.StrictMode)
            if value and url.isValid() and QDesktopServices.openUrl(url):
                return
            self.status.showMessage(T("לא ניתן לפתוח את הקישור"), 5000)
            return
        self.status.showMessage(T("סוג קישור זה אינו נתמך מטעמי אבטחה"), 5000)

    def flip(self, d, from_edge=False):
        if not self.pdf.doc:
            return
        rows = self._rows(all_rows=True)
        idx = next((k for k, r in enumerate(rows) if self.cur in r), 0)
        t = idx + d
        if 0 <= t < len(rows):
            self.goto_page(rows[t][0])
            if from_edge and d < 0 and not self._continuous():
                sb = self.view.verticalScrollBar()
                sb.setValue(sb.maximum())

    # ---------------- סימניות ----------------
    def reload_bookmarks(self):
        items = self.pdf.get_bookmarks() if self.pdf.doc else []
        self.bookmarks.load(items)
        return len(items)

    def show_sidebar_tab(self, i):
        self.thumb_dock.show()
        self.sidebar.set_tab(i)

    def goto_bookmark(self, page, y):
        self.goto_page(page)
        if y is not None:
            import pymupdf as fitz
            pg = self.pdf.doc[page]
            yv = (fitz.Point(0, y) * pg.rotation_matrix).y if pg.rotation in (0, 180) else 0
            yv = max(0.0, min(yv, pg.rect.height))
            self.view.scroll_to(page, yv, margin=12)
            self.view.flash_line(page, yv, QColor(0, 122, 255, 45))

    def current_position_for_bookmark(self):
        anchor = self.view.anchor_top() or (self.cur, 0.0)
        page, top = anchor
        pg = self.pdf.doc[page]
        top = max(0.0, min(top, pg.rect.height))
        view_h = self.view.viewport().height() / self.view.zoom
        cands = [s for s in self.pdf.spans_on_page(page)
                 if top - 2 <= s["drect"].y0 <= top + view_h * 0.6 and len(s["text"].strip()) > 1]
        title = ""
        if cands:
            best = max(cands, key=lambda s: (round(s["size"], 1), -s["drect"].y0))
            if self.pdf.page_count > 1:
                other = self.pdf.spans_on_page(page + 1 if page + 1 < self.pdf.page_count else page - 1)
                repeats = {o["text"] for o in other}
                fresh = [s for s in cands if s["text"] not in repeats]
                if fresh:
                    best = max(fresh, key=lambda s: (round(s["size"], 1), -s["drect"].y0))
            title = best["text"].strip()
        if len(title) > 60:
            title = title[:57] + "…"
        y = pdf_core.to_pdf_point(pg, 0, top).y if pg.rotation in (0, 180) else 0
        return page, (y if top > 1 else None), title or T("עמוד {n}", n=page + 1)

    # ---------------- זום ----------------
    def set_zoom(self, z):
        z = max(0.25, min(8.0, z))
        self.view.zoom = z
        self.zoom_box.setCurrentText(f"{int(round(z * 100))}%")
        self._pix_cache.clear()
        self.relayout(keep_anchor=True)

    def zoom_at(self, factor, pos):
        if not self.pdf.doc:
            return
        if self._zoom_pending is None:
            self._zoom_pending = [1.0, pos]
            QTimer.singleShot(35, self._apply_zoom_pending)
        self._zoom_pending[0] *= factor
        self._zoom_pending[1] = pos

    def _apply_zoom_pending(self):
        factor, pos = self._zoom_pending
        self._zoom_pending = None
        h = self.view.hit(self.view.mapToScene(pos.toPoint()), tol=GAP)
        self.set_zoom(self.view.zoom * factor)
        if h and h[0] in self.view.places:
            p, x, y = h
            r = self.view.places[p]
            cur = self.view.mapFromScene(QPointF(r.x() + x * self.view.zoom, r.y() + y * self.view.zoom))
            hb, vb = self.view.horizontalScrollBar(), self.view.verticalScrollBar()
            hb.setValue(hb.value() + int(cur.x() - pos.x()))
            vb.setValue(vb.value() + int(cur.y() - pos.y()))

    def _zoom_from_box(self, *_):
        t = self.zoom_box.currentText().replace("%", "").strip()
        try:
            self.set_zoom(float(t) / 100)
        except ValueError:
            pass

    def _fit_zoom(self, whole_page):
        row = next((r for r in self._rows(all_rows=True) if self.cur in r), [self.cur])
        w = sum(self.pdf.doc[p].rect.width for p in row)
        h = max(self.pdf.doc[p].rect.height for p in row)
        vp = self.view.viewport()
        z = (vp.width() - 2 * MARGIN - 12 - GAP * (len(row) - 1)) / w
        if whole_page:
            z = min(z, (vp.height() - 2 * MARGIN) / h)
        return max(0.25, min(8.0, z))

    def fit_width(self, render=True):
        if not self.pdf.doc:
            return
        z = self._fit_zoom(False)
        if render:
            self.set_zoom(z)
        else:
            self.view.zoom = z
            self.zoom_box.setCurrentText(f"{int(z * 100)}%")

    def fit_page(self, render=True):
        if not self.pdf.doc:
            return
        z = self._fit_zoom(True)
        if render:
            self.set_zoom(z)
            self.view.scroll_to(self.cur)
        else:
            self.view.zoom = z
            self.zoom_box.setCurrentText(f"{int(z * 100)}%")

    def set_mode(self, mode):
        if mode in self.mode_actions:
            self.mode_actions[mode].setChecked(True)
        else:
            for a in self.mode_actions.values():
                a.setChecked(False)
        self.view.set_mode(mode)
        hints = {
            "select": "גרירה מזיזה את הדף" if self.view.drag_mode == "pan" else "החליקו כדי לדפדף",
            "edit": "לחיצה על טקסט – עריכה  •  גרירת טקסט – הזזה למקום אחר",
            "text": "לחצו במקום שבו תרצו להוסיף טקסט",
            "highlight": "סמנו אזור עם העכבר כדי להדגיש",
            "rect": "סמנו אזור כדי לצייר מלבן",
            "erase": "סמנו אזור למחיקה מוחלטת של התוכן שבו",
            "note": "לחצו במקום שבו תרצו להוסיף הערה",
            "image": "סמנו אזור שבו תמוקם התמונה",
            "measure_dist": "לחצו על נקודת ההתחלה ועל נקודת הסיום • Shift = קו ישר",
            "measure_area": "לחצו על פינות השטח • לחיצה כפולה, Enter או לחצן ימני לסיום",
            "measure_cal": "שרטטו קו על אורך ידוע בשרטוט (שתי לחיצות)",
            "qr": "סמנו בגרירה את המקום לקוד ה-QR",
        }
        msg = T(hints[mode])
        if mode in ("measure_dist", "measure_area"):
            msg += "   •   " + T("קנה מידה: {s} ({u})", s=self.scale.label(), u=self.scale.unit)
        self.status.showMessage(msg + "   •   " + T("רווח+גרירה או כפתור אמצעי = הזזת הדף"))
        if self.pdf.doc:
            self.page_lbl.setText(mode_label(mode))

    # ---------------- עריכה ----------------
    def _safe(self, fn, *a, **kw):
        try:
            fn(*a, **kw)
        except Exception as e:
            traceback.print_exc()
            QMessageBox.warning(self, app_name(), T("הפעולה נכשלה:") + f"\n{e}")
            return False
        return True

    def on_click(self, pno, x, y):
        self.cur = pno
        self._update_page_ui()
        m = self.view.mode
        if m == "edit":
            span = self.pdf.span_at(pno, x, y)
            if not span:
                self.status.showMessage(T("לא נמצא טקסט במיקום הזה. נסו ללחוץ על מסגרת מקווקוות."), 4000)
                return
            dlg = TextDialog(self, T("עריכת טקסט קיים"), span["text"], span["size"],
                             pdf_core._color_hex(span["color"]), span["bold"], span["italic"])
            if dlg.exec():
                v = dlg.values()
                if self._safe(self.pdf.replace_text, pno, span, v["text"], v["size"], v["color"], v["bold"]):
                    self.refresh(changed=[pno])
        elif m == "text":
            dlg = TextDialog(self, T("הוספת טקסט"))
            if dlg.exec():
                v = dlg.values()
                if v["text"].strip() and self._safe(self.pdf.add_text, pno, x, y, v["text"], v["size"],
                                                    v["color"], v["bold"], v["italic"]):
                    self.refresh(changed=[pno])
        elif m == "note":
            t, ok = QInputDialog.getMultiLineText(self, T("הערה"), T("תוכן ההערה:"))
            if ok and t.strip() and self._safe(self.pdf.add_note, pno, x, y, t):
                self.refresh(changed=[pno])

    def on_span_moved(self, pno, span, dx, dy):
        self.cur = pno
        if self._safe(self.pdf.move_text, pno, span, dx, dy):
            self.refresh(changed=[pno])
            self.status.showMessage(T("הטקסט הוזז  •  Ctrl+Z לביטול"), 4000)

    def on_area(self, pno, rect):
        self.cur = pno
        m = self.view.mode
        ok = False
        if m == "highlight":
            ok = self._safe(self.pdf.highlight, pno, rect)
        elif m == "rect":
            c = QColorDialog.getColor(QColor("red"), self, T("צבע המלבן"))
            if c.isValid():
                ok = self._safe(self.pdf.add_rect, pno, rect, (c.redF(), c.greenF(), c.blueF()))
        elif m == "erase":
            if QMessageBox.question(self, app_name(), T("למחוק לצמיתות את כל התוכן באזור שסומן?")) == QMessageBox.Yes:
                ok = self._safe(self.pdf.white_out, pno, rect)
        elif m == "image":
            path, _ = QFileDialog.getOpenFileName(self, T("בחר תמונה"), "", T("תמונות") + " (*.png *.jpg *.jpeg *.bmp *.gif)")
            if path:
                ok = self._safe(self.pdf.insert_image, pno, rect, path)
        elif m == "qr" and self.qr_pending:
            q = self.qr_pending
            side = max(rect.width, rect.height, 24)
            ok = self._safe(tools.embed_qr, self.pdf, [pno], q["png"], side, (rect.x0, rect.y0), caption=q["caption"])
            self.qr_pending = None
            self.set_mode("select")
        if ok:
            self.refresh(changed=[pno])

    def undo(self):
        if self.pdf.doc and self.pdf.undo():
            self.refresh(all_thumbs=True)
            self.reload_bookmarks()

    def redo(self):
        if self.pdf.doc and self.pdf.redo():
            self.refresh(all_thumbs=True)
            self.reload_bookmarks()

    def find_replace(self):
        if not self.find_dlg:
            self.find_dlg = FindReplaceDialog(self)
        self.find_dlg.show()
        self.find_dlg.raise_()
        self.find_dlg.find.setFocus()

    def _page_op(self, op, arg=None, pno=None):
        if not self.pdf.doc:
            return
        pno = self.cur if pno is None else pno
        if op == "rotate":
            ok = self._safe(self.pdf.rotate_page, pno, arg)
        elif op == "delete":
            if QMessageBox.question(self, app_name(), T("למחוק את עמוד {n}?", n=pno + 1)) != QMessageBox.Yes:
                return
            ok = self._safe(self.pdf.delete_page, pno)
        elif op == "insert":
            ok = self._safe(self.pdf.insert_blank_page, pno)
            if ok:
                self.cur = pno + 1
        else:
            return
        if ok:
            self.refresh(all_thumbs=True)
            self.reload_bookmarks()

    def merge(self):
        paths, _ = QFileDialog.getOpenFileNames(self, T("בחר קבצי PDF לצירוף"), self._last_dir(), "PDF (*.pdf)")
        for p in paths:
            if not self._safe(self.pdf.merge, p):
                break
        if paths:
            self.refresh(all_thumbs=True)
            self.reload_bookmarks()

    def thumb_menu(self, pos):
        it = self.thumbs.itemAt(pos)
        if not it:
            return
        row = self.thumbs.row(it)
        m = QMenu(self)
        m.addAction(T("סובב ימינה"), lambda: self._page_op("rotate", 90, row))
        m.addAction(T("סובב שמאלה"), lambda: self._page_op("rotate", -90, row))
        m.addAction(T("הוסף עמוד ריק אחרי"), lambda: self._page_op("insert", None, row))
        m.addAction(T("מחק עמוד"), lambda: self._page_op("delete", None, row))
        m.addSeparator()
        m.addAction(T("הוסף סימנייה לעמוד זה"), lambda: (self.goto_page(row), self.bookmarks.add()))
        m.exec(self.thumbs.mapToGlobal(pos))

    def on_thumb_moved(self, parent, start, end, dest, row):
        if start == row or start + 1 == row:
            return
        to = row if row < self.pdf.page_count else -1
        if self._safe(self.pdf.move_page, start, to):
            self.cur = row if row < start else row - 1
            QTimer.singleShot(0, lambda: (self.refresh(all_thumbs=True), self.reload_bookmarks()))

    # =================================================================
    # כלים מתקדמים
    # =================================================================
    def run_bg(self, fn, on_done, on_fail=None, *args, busy_text=None):
        run_in_thread(self, fn, on_done,
                      on_fail or (lambda m: QMessageBox.warning(self, app_name(), T("הפעולה נכשלה:") + f"\n{m}")),
                      *args, busy_text=busy_text)

    def open_in_new_window(self, path):
        args = [] if getattr(sys, "frozen", False) else [os.path.abspath(sys.argv[0])]
        QProcess.startDetached(sys.executable, args + [path])

    # ----- QR -----
    def tool_qr(self):
        if not self.pdf.doc:
            return
        dlg = tools_ui.QRDialog(self)
        if not dlg.exec():
            return
        q = dlg.result_params()
        if q["position"] == "pick":
            self.qr_pending = q
            self.set_mode("qr")
            return
        if self._safe(tools.embed_qr, self.pdf, q["pages"], q["png"], q["size_pt"], q["position"], caption=q["caption"]):
            self.refresh(changed=q["pages"])
            self.status.showMessage(T("קוד ה-QR נוסף ל-{n} עמודים  •  Ctrl+Z לביטול", n=len(q["pages"])), 5000)

    # ----- חילוץ / דחיסה -----
    def tool_extract(self):
        if self.pdf.doc:
            tools_ui.ExtractDialog(self).exec()

    def tool_compress(self):
        if self.pdf.doc:
            tools_ui.CompressDialog(self).exec()

    # ----- מדידה -----
    def measure_label(self, kind, pts):
        sc = self.scale
        if kind == "measure_cal":
            return f"{tools.polyline_length(pts) * tools.PT_TO_MM:.1f} mm"
        if kind == "measure_area":
            if len(pts) < 3:
                return f"{tools.fmt_num(sc.length(tools.polyline_length(pts)))} {sc.unit}"
            return f"{tools.fmt_num(sc.area(tools.polygon_area(pts)))} {sc.unit}²"
        return f"{tools.fmt_num(sc.length(tools.polyline_length(pts)))} {sc.unit}"

    def on_measure_done(self, p, pts, kind):
        if kind == "measure_cal":
            length = tools.polyline_length(pts)
            dlg = tools_ui.CalibrateDialog(self, length)
            if dlg.exec() and length > 0:
                self.scale = tools.Scale.from_calibration(length, dlg.val.value(), dlg.unit.currentData())
                cloud.set_pref("measure_scale", self.scale.to_dict())
                self.toast.show_text(T("קנה המידה עודכן: {s}", s=self.scale.label()), 2500)
            self.set_mode("measure_dist")
            return
        label = self.measure_label(kind, pts)
        if kind == "measure_area":
            perim = tools.polyline_length(pts + [pts[0]])
            extra = "   •   " + T("היקף: {v}", v=f"{tools.fmt_num(self.scale.length(perim))} {self.scale.unit}")
        else:
            extra = ""
        m = {"p": p, "pts": pts, "kind": "area" if kind == "measure_area" else "dist", "label": label}
        self.view.measures.append(m)
        self.view.draw_measures()
        QGuiApplication.clipboard().setText(label)
        self.toast.show_text("📏 " + label + extra + "   •   " + T("הועתק ✔"), 2600)
        self.status.showMessage(label + extra + "   •   " + T("קנה מידה: {s} ({u})", s=self.scale.label(), u=self.scale.unit), 8000)
        if cloud.get_pref("measure_to_doc", False):
            self._bake([m])

    def tool_scale(self):
        dlg = tools_ui.ScaleDialog(self)
        if dlg.exec():
            dlg.apply()
            if dlg.calibrate:
                self.set_mode("measure_cal")
            else:
                for m in self.view.measures:
                    m["label"] = self.measure_label("measure_area" if m["kind"] == "area" else "measure_dist", m["pts"])
                self.view.draw_measures()
                self.status.showMessage(T("קנה מידה: {s} ({u})", s=self.scale.label(), u=self.scale.unit), 4000)

    def copy_last_measure(self):
        if self.view.measures:
            QGuiApplication.clipboard().setText(self.view.measures[-1]["label"])
            self.status.showMessage(T("הועתק ✔"), 2500)

    def _bake(self, ms):
        for m in ms:
            if not self._safe(tools.add_measure_annot, self.pdf, m["p"], m["pts"], m["kind"], m["label"]):
                return False
        self.refresh(changed=list({m["p"] for m in ms}))
        return True

    def bake_measures(self):
        ms = list(self.view.measures)
        if ms and self._bake(ms):
            self.view.measures = []
            self.view.draw_measures()
            self.status.showMessage(T("{n} מדידות נוספו למסמך כהערות", n=len(ms)), 4000)

    def clear_measures(self):
        self.view.measures = []
        self.view.cancel_measure()
        self.view.draw_measures()

    # ----- השוואה / כפילויות / תיקון -----
    def tool_compare(self):
        if self.pdf.doc:
            tools_ui.CompareDialog(self).exec()

    def tool_duplicates(self):
        tools_ui.DuplicatesDialog(self).exec()

    def tool_repair(self):
        src, _ = QFileDialog.getOpenFileName(self, T("בחרו קובץ PDF פגום"), self._last_dir(), "PDF (*.pdf);;" + T("כל הקבצים") + " (*)")
        if not src:
            return
        base, _ext = os.path.splitext(src)
        out = base + "_" + T("מתוקן") + ".pdf"
        self.run_bg(tools.repair_pdf, lambda rep: tools_ui.RepairResultDialog(self, src, out, rep).exec(), None,
                    src, out, busy_text=T("מתקן את הקובץ…"))

    # ----- סריקה / תוכן עניינים / ספרייה -----
    def tool_scan(self):
        tools_ui.ScanDialog(self).exec()

    def tool_toc(self):
        if not self.pdf.doc:
            return
        dlg = tools_ui.TocDialog(self)
        if not dlg.exec():
            return
        entries = dlg.entries()
        if not entries:
            return
        doc = fitz_module().open(stream=self.pdf.plain_bytes(), filetype="pdf")
        try:
            n = tools.build_toc_pages(doc, entries, dlg.title.text().strip() or None, 0, dlg.make_bm.isChecked())
        except Exception as e:
            QMessageBox.warning(self, app_name(), T("הפעולה נכשלה:") + f"\n{e}")
            return
        self.pdf.replace_doc(doc)
        self.cur = 0
        self.refresh(all_thumbs=True, keep_anchor=False)
        self.reload_bookmarks()
        self.goto_page(0)
        self.status.showMessage(T("נוסף תוכן עניינים ({n} עמודים) עם {k} קישורים  •  Ctrl+Z לביטול", n=n, k=len(entries)), 6000)

    def tool_library(self):
        if self.library_win is None or not self.library_win.isVisible():
            self.library_win = tools_ui.LibraryWindow(self)
        self.library_win.show()
        self.library_win.raise_()
        self.library_win.activateWindow()

    def add_to_library(self):
        if self.pdf.doc and self.pdf.path:
            lib = tools.Library(os.path.join(cloud.APP_DIR, "library.db"))
            lib.add(self.pdf.path)
            lib.close()
            self.status.showMessage(T("המסמך נוסף לספרייה ✔"), 3000)
            if self.library_win and self.library_win.isVisible():
                self.library_win.reload()

    def check_updates(self):
        if self._update_job is not None:
            return
        if updates.is_packaged():
            if QMessageBox.question(self, T("בדוק עדכונים"), T(
                    "גרסה זו מותקנת דרך Microsoft Store. לפתוח את החנות כדי לבדוק עדכונים?"),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                QDesktopServices.openUrl(QUrl(updates.STORE_URL))
            return
        self._start_update_job()

    def _start_update_job(self, release=None):
        if self._update_job is not None:
            return
        downloading = release is not None
        msg = T("מוריד עדכון מ-GitHub…") if downloading else T("בודק עדכונים ב-GitHub…")
        prog = QProgressDialog(msg, T("ביטול"), 0, 100 if downloading else 0, self)
        prog.setWindowTitle(T("בדוק עדכונים"))
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(0)
        prog.setAutoClose(False)
        prog.setAutoReset(False)
        if downloading:
            prog.setValue(0)
        job = UpdateJob(release, self)
        self._update_job, self._update_prog = job, prog
        self.a_update.setEnabled(False)
        prog.canceled.connect(job.requestInterruption)
        job.progressed.connect(prog.setValue)
        job.finished.connect(self._finish_update_job)
        prog.show()
        job.start()

    @Slot()
    def _finish_update_job(self):
        job, prog = self._update_job, self._update_prog
        if job is None:
            return
        self._update_job = self._update_prog = None
        cancelled = job.cancelled or job.isInterruptionRequested() or prog.wasCanceled()
        prog.blockSignals(True)
        prog.close()
        prog.deleteLater()
        self.a_update.setEnabled(True)
        release, result, error = job.release, job.result, job.error
        job.deleteLater()
        if cancelled:
            if release is not None and result:
                updates.discard_download(result)
            return
        title = T("בדוק עדכונים")
        if error:
            if QMessageBox.question(self, title, T(
                    "לא ניתן לבדוק או להוריד את העדכון באופן בטוח. בדוק את החיבור לרשת. לפתוח את דף הגרסאות ב-GitHub?"),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                QDesktopServices.openUrl(QUrl(updates.RELEASES_URL))
            return
        if release is None:
            if result is None:
                QMessageBox.information(self, title, T("התוכנה מעודכנת לגרסה {v}.", v=APP_VERSION))
                return
            if sys.platform != "win32":
                QDesktopServices.openUrl(QUrl(updates.RELEASES_URL))
                return
            if QMessageBox.question(self, title, T(
                    "גרסה מותקנת: {old}\nגרסה חדשה: {new}\nגודל: {mb} MB\n\nלהוריד את קובץ ההתקנה מ-GitHub?",
                    old=APP_VERSION, new=result.version, mb=round(result.size / 1024**2)),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                self._start_update_job(result)
            return
        # An unsigned update must never be run silently. Leave Windows security
        # prompts intact; obtain explicit consent and respect unsaved documents.
        if QMessageBox.question(self, title, T(
                "גרסה {v} הורדה ואומתה מול SHA-256 של GitHub. קובץ ההתקנה עשוי להיות ללא חתימה דיגיטלית.\n\nלסגור את התוכנה ולהפעיל את אשף ההתקנה?", v=release.version),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes or not self.maybe_save():
            updates.discard_download(result)
            return
        # Never replace an installation underneath an active conversion or import.
        if any(thread is not job and thread.isRunning() for thread in self.findChildren(QThread)):
            updates.discard_download(result)
            QMessageBox.information(self, title, T("המתן לסיום הפעולה הפעילה ובדוק שוב אם יש עדכון."))
            return

        # The UI owns the save prompt. Hand off only after a successful close
        # and after the entire Qt event loop has returned, including modeless tools.
        self._restarting = True
        if not self.close():
            self._restarting = False
            updates.discard_download(result)
            return
        self._pending_update = (release, result)
        QApplication.instance().exit(0)

    def about(self):
        QMessageBox.about(self, app_name(), f"<b>{app_name()}</b> {APP_VERSION}<br><br>" + T(
            "צפייה ועריכה של קבצי PDF עם תמיכה מלאה בעברית, סימניות, נעילה בסיסמה, מצב כהה, "
            "פריסות עמודים, מסך מלא, המרה ל-Word וייבוא מהענן.") + "<br>" + T(
            "כלים מתקדמים: QR, חילוץ, דחיסה, מדידה, השוואת גרסאות, כפילויות, תיקון, סריקה, תוכן עניינים וספריית מסמכים.")
            + "<br><br>PyMuPDF • pdf2docx • segno • Qt")

    def closeEvent(self, e):
        if self._update_job is not None:
            self._update_job.requestInterruption()
            e.ignore()
            return
        if self._restarting or self.maybe_save():
            self.print_watch.stop()
            if self._print_lock.isLocked():
                self._print_lock.unlock()
            e.accept()
        else:
            e.ignore()


# =====================================================================
def fitz_module():
    import pymupdf
    return pymupdf


def setup_theme(app):
    family = theme.pick_font_family(i18n.lang())
    f = QFont(family, 10)
    f.setHintingPreference(QFont.PreferNoHinting)
    f.setStyleStrategy(QFont.PreferAntialias)
    app.setFont(f)
    w = MainWindow()

    def apply():
        t = theme.resolve(cloud.get_pref("appearance", "auto"))
        theme.apply_palette(app, t)
        app.setStyleSheet(theme.stylesheet(t, family, i18n.is_rtl()))
        w.apply_theme(t)

    w._apply_theme_fn = apply
    apply()
    try:
        QGuiApplication.styleHints().colorSchemeChanged.connect(
            lambda *_: cloud.get_pref("appearance", "auto") == "auto" and apply())
    except Exception:
        pass
    return w


def install_qt_translations(app):
    """תרגום הכפתורים הסטנדרטיים של Qt (כן / לא / ביטול / שמור...)."""
    tr = QTranslator(app)
    path = QLibraryInfo.path(QLibraryInfo.TranslationsPath)
    if tr.load(i18n.qt_translation_name(), path):
        app.installTranslator(tr)
    app._qt_tr = tr
    QLocale.setDefault(QLocale({"he": "he_IL", "en": "en_US", "ru": "ru_RU", "ar": "ar", "zh": "zh_CN"}[i18n.lang()]))


def _fix_std_streams():
    if sys.stdout is None or sys.stderr is None:
        try:
            log = open(os.path.join(cloud.APP_DIR, "app.log"), "a", encoding="utf-8", buffering=1)
        except OSError:
            log = open(os.devnull, "w", encoding="utf-8")
        if sys.stdout is None:
            sys.stdout = log
        if sys.stderr is None:
            sys.stderr = log


def run_editor(gui, window):
    while True:
        code = gui.exec()
        pending, window._pending_update = window._pending_update, None
        if not pending:
            return code
        release, path = pending
        try:
            updates.open_installer(release, path)
        except (OSError, updates.UpdateError):
            # If Windows refuses the launch, restore this same editor session.
            updates.discard_download(path)
            window._restarting = False
            window.show()
            if not PRINT_RECEIVED and cloud.get_pref("watch_print_inbox", False):
                window._set_print_watch(True, persist=False)
            QMessageBox.warning(window, T("בדוק עדכונים"), T("לא ניתן להפעיל את קובץ ההתקנה. ניתן להוריד אותו מדף הגרסאות ב-GitHub."))
            continue
        return code


def main():
    import multiprocessing
    multiprocessing.freeze_support()
    _fix_std_streams()
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PDFEditorHE.1")
        except Exception:
            pass
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(app_name())
    app.setLayoutDirection(Qt.RightToLeft if i18n.is_rtl() else Qt.LeftToRight)
    install_qt_translations(app)
    app.setStyle("Fusion")
    w = setup_theme(app)
    w.show()
    paths = [arg for arg in sys.argv[1:] if arg != "--print-received"]
    if paths and os.path.isfile(paths[0]):
        QTimer.singleShot(100, lambda: w.load(path=paths[0]))
    sys.exit(run_editor(app, w))


if __name__ == "__main__":
    main()
