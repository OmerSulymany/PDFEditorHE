"""Visual signatures and stamps. Saved templates are protected by Windows DPAPI."""
import base64
import hashlib
import json
import os
from datetime import date
from pathlib import Path

import numpy as np
import pymupdf as fitz
from PySide6.QtCore import (Qt, QBuffer, QIODevice, QPointF, QRectF, QSaveFile,
                            QLockFile, QSize, Signal, QEvent)
from PySide6.QtGui import (QImage, QPixmap, QIcon, QPainter, QPen, QColor, QTransform,
                           QImageReader)
from PySide6.QtWidgets import (QDialog, QWidget, QHBoxLayout, QVBoxLayout, QFormLayout,
    QPushButton, QCheckBox, QLineEdit, QLabel, QMessageBox, QInputDialog, QFileDialog,
    QSpinBox, QColorDialog, QListWidget, QListWidgetItem, QTabWidget, QSizePolicy)
from page_canvas import Paper, page_image
from print_layout import tr


def protect(data):
    import win32crypt
    return win32crypt.CryptProtectData(data, "PDFEditorHE", None, None, None, 1)


def unprotect(data):
    import win32crypt
    return win32crypt.CryptUnprotectData(data, None, None, None, 1)[1]


def cipher(password, salt):
    from cryptography.fernet import Fernet
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf8"), salt, 600000, 32)
    return Fernet(base64.urlsafe_b64encode(key))


class Vault:
    def __init__(self, folder=None):
        root = Path(folder) if folder else Path(os.environ["LOCALAPPDATA"]) / "PDFEditorHE"
        self.path = root / "signatures.dat"
        self.original = self.path.read_bytes() if self.path.exists() else None
        self.items = None
        self.password = None

    @property
    def locked(self):
        return bool(self.original and self.original.startswith(b"SIG1P"))

    def unlock(self, password=""):
        if self.original is None:
            self.items = {}
        else:
            if self.original[:5] not in (b"SIG1P", b"SIG1W"):
                raise ValueError("Invalid signature library")
            data = unprotect(self.original[5:])
            if self.locked:
                data = cipher(password, data[:16]).decrypt(data[16:])
            self.items = {k: base64.b64decode(v, validate=True) for k, v in json.loads(data).items()}
        self.password = password if self.locked else ""

    def save(self, items, password=None):
        if self.items is None:
            raise ValueError("Locked")
        password = self.password if password is None else password
        raw = json.dumps({k: base64.b64encode(v).decode("ascii") for k, v in items.items()}).encode()
        if password:
            salt = os.urandom(16)
            raw = salt + cipher(password, salt).encrypt(raw)
        blob = (b"SIG1P" if password else b"SIG1W") + protect(raw)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.path)+".lock")
        if not lock.tryLock(500):
            raise OSError("Busy")
        try:
            if self.original != (self.path.read_bytes() if self.path.exists() else None):
                raise OSError("Library changed")
            target = QSaveFile(str(self.path))
            if not target.open(QIODevice.WriteOnly) or target.write(blob) != len(blob) or not target.commit():
                raise OSError("Write failed")
            self.original = blob
            self.items = dict(items)
            self.password = password
        finally:
            lock.unlock()


def png(image):
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    if image.isNull() or not image.save(buffer, "PNG"):
        raise ValueError("Empty image")
    return bytes(buffer.data())


def clean(image, remove_white=False, color=None):
    if image.isNull():
        return QImage()
    img = image.convertToFormat(QImage.Format_RGBA8888).copy()
    pixels = np.frombuffer(img.bits(), np.uint8).reshape(img.height(), img.width(), 4)
    if remove_white:
        brightness = pixels[:, :, :3].min(axis=2).astype(np.float32)
        pixels[:, :, 3] = pixels[:, :, 3] * np.clip((249-brightness)/85, 0, 1)
    if color:
        pixels[:, :, :3] = (color.red(), color.green(), color.blue())
    mask = pixels[:, :, 3] > 5
    rows, cols = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
    if not rows.size or not cols.size:
        return QImage()
    return img.copy(int(cols[0]), int(rows[0]), int(cols[-1]-cols[0]+1), int(rows[-1]-rows[0]+1))


def decorate(image, add_date, angle, color=None):
    if image.isNull():
        return QImage()
    if add_date:
        size = max(16, image.width()//15)
        result = QImage(max(image.width(), 8*size), image.height()+size*2, QImage.Format_ARGB32)
        result.fill(Qt.transparent)
        painter = QPainter(result)
        painter.drawImage((result.width()-image.width())//2, 0, image)
        font = painter.font()
        font.setPixelSize(size)
        painter.setFont(font)
        painter.setPen(color or QColor("#18202b"))
        painter.drawText(0, image.height(), result.width(), size*2, Qt.AlignCenter, date.today().strftime("%d/%m/%Y"))
        painter.end()
        image = result
    return image.transformed(QTransform().rotate(angle), Qt.SmoothTransformation) if angle else image


class InkPad(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(270, 128)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setCursor(Qt.CrossCursor)
        self.ink = QImage(1200, 600, QImage.Format_ARGB32_Premultiplied)
        self.ink.fill(Qt.transparent)
        self.last = None
        self.pen_width = 7
        self.has_ink = False
        self.imported = QImage()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.white)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if not self.imported.isNull():
            img = self.imported.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawImage((self.width()-img.width())//2, (self.height()-img.height())//2, img)
        else:
            p.drawImage(self.box(), self.ink)
        if not self.has_ink and self.imported.isNull():
            p.setPen(QColor("#68798b"))
            p.drawText(self.rect(), Qt.AlignCenter, tr("חתום כאן בעכבר או בעט", "Sign here with mouse or pen"))
        p.setPen(QColor("#bdc8d4"))
        p.drawRect(self.box().adjusted(0, 0, -1, -1) if self.imported.isNull() else QRectF(self.rect().adjusted(0,0,-1,-1)))

    def box(self):
        factor = min(self.width()/1200, self.height()/600)
        return QRectF((self.width()-1200*factor)/2, (self.height()-600*factor)/2, 1200*factor, 600*factor)

    def stroke(self, pt):
        self.imported = QImage()
        r = self.box()
        point = (pt-r.topLeft())*(1200/r.width())
        paint = QPainter(self.ink)
        paint.setRenderHint(QPainter.Antialiasing)
        paint.setPen(QPen(QColor("#14243d"), self.pen_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if self.last is None:
            paint.drawPoint(point)
        else:
            paint.drawLine(self.last, point)
        paint.end()
        self.last = point
        self.has_ink = True
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.box().contains(event.position()):
            self.stroke(event.position())

    def mouseMoveEvent(self, event):
        if self.last is not None:
            self.stroke(event.position())

    def mouseReleaseEvent(self, event):
        if self.last is not None:
            self.stroke(event.position())
            self.last = None
            self.changed.emit()

    def tabletEvent(self, event):
        if event.type() == QEvent.TabletRelease:
            self.mouseReleaseEvent(event)
        elif event.type() == QEvent.TabletPress or self.last is not None:
            self.stroke(event.position())
        event.accept()

    def clear(self):
        self.ink.fill(Qt.transparent)
        self.last = None
        self.has_ink = False
        self.imported = QImage()
        self.update()
        self.changed.emit()


class SignatureDialog(QDialog):
    def __init__(self, parent, pdf, index):
        super().__init__(parent)
        self.pdf, self.index = pdf, index
        self.vault = None
        self.raw, self.base = QImage(), QImage()
        self.color = None
        self.setWindowTitle(tr("חתימות וחותמות", "Signatures and stamps"))
        self.resize(935, 670)
        root = QVBoxLayout(self)
        layout = QHBoxLayout()
        root.addLayout(layout, 1)
        panel = QVBoxLayout()
        layout.addLayout(panel, 4)
        self.tabs = QTabWidget()
        panel.addWidget(self.tabs, 1)
        create, saved = QWidget(), QWidget()
        self.tabs.addTab(create, tr("חתימה חדשה", "New signature"))
        self.tabs.addTab(saved, tr("שמורות", "Saved"))
        builder = QVBoxLayout(create)
        self.pad = InkPad()
        self.pad.setMaximumHeight(208)
        self.pad.changed.connect(self.use_pad)
        builder.addWidget(self.pad, 1)
        controls = QHBoxLayout()
        builder.addLayout(controls)
        controls.addWidget(QLabel(tr("עובי עט", "Pen width")))
        width = QSpinBox()
        width.setRange(2, 24)
        width.setValue(7)
        width.valueChanged.connect(lambda v: setattr(self.pad, "pen_width", v))
        controls.addWidget(width)
        controls.addStretch()
        clear = QPushButton(tr("נקה", "Clear"))
        clear.clicked.connect(self.pad.clear)
        controls.addWidget(clear)
        load = QPushButton(tr("ייבא תמונת חתימה, חותמת או לוגו", "Import signature, stamp or logo"))
        load.clicked.connect(self.import_image)
        builder.addWidget(load)
        self.remove_white = QCheckBox(tr("הסר רקע לבן", "Remove white background"))
        self.remove_white.setChecked(True)
        self.remove_white.setEnabled(False)
        self.remove_white.toggled.connect(self.rebuild)
        builder.addWidget(self.remove_white)
        library = QVBoxLayout(saved)
        self.list = QListWidget()
        self.list.setIconSize(QSize(92, 44))
        self.list.currentItemChanged.connect(self.use_saved)
        library.addWidget(self.list)
        buttons = QHBoxLayout()
        library.addLayout(buttons)
        for caption, fn in ((tr("מחק", "Delete"), self.delete),
                            (tr("סיסמת מאגר", "Library password"), self.change_password)):
            btn = QPushButton(caption)
            btn.clicked.connect(fn)
            buttons.addWidget(btn)
        self.tabs.currentChanged.connect(self.tab_changed)
        form = QFormLayout()
        panel.addLayout(form)
        row = QHBoxLayout()
        for title, value in ((tr("מקורי", "Original"), None), (tr("כחול", "Blue"), "#1747a8"),
                             (tr("שחור", "Black"), "#000000"), (tr("אחר", "Other"), "custom")):
            btn = QPushButton(title)
            btn.clicked.connect(lambda checked=False, value=value: self.change_color(value))
            row.addWidget(btn)
        form.addRow(tr("צבע", "Color"), row)
        self.scale, self.angle = QSpinBox(), QSpinBox()
        self.scale.setRange(4, 98)
        self.scale.setSuffix("%")
        self.scale.setValue(27)
        self.scale.valueChanged.connect(self.resize_stamp)
        self.angle.setRange(-180, 180)
        self.angle.setSuffix("°")
        self.angle.valueChanged.connect(self.redraw)
        form.addRow(tr("רוחב מתוך העמוד", "Width on page"), self.scale)
        form.addRow(tr("סיבוב", "Rotation"), self.angle)
        self.with_date = QCheckBox(tr("הוסף את התאריך של היום", "Add today's date"))
        self.with_date.toggled.connect(self.redraw)
        panel.addWidget(self.with_date)
        self.save_btn = QPushButton(tr("שמור במאגר מוצפן לשימוש חוזר", "Save to encrypted library"))
        self.save_btn.clicked.connect(self.save)
        panel.addWidget(self.save_btn)
        instruction = QLabel(tr("לחץ בעמוד למיקום, גרור להזזה או משוך את הפינה לשינוי הגודל. התאריך מתווסף בהצבה בלבד.",
                               "Click on the page to place, drag to move, or pull the corner to resize. Dates are added on placement only."))
        instruction.setWordWrap(True)
        panel.addWidget(instruction)
        self.paper = Paper("stamp")
        self.paper.image = page_image(pdf.doc[index])
        self.paper.widthChanged.connect(self.scale.setValue)
        layout.addWidget(self.paper, 6)
        footer = QHBoxLayout()
        root.addLayout(footer)
        info = QLabel(tr("חתימה חזותית בלבד, ללא תעודה דיגיטלית", "Visual signature only, without a digital certificate"))
        info.setWordWrap(True)
        footer.addWidget(info, 1)
        cancel = QPushButton(tr("ביטול", "Cancel"))
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        self.apply_btn = QPushButton(tr("הוסף לעמוד ", "Insert on page ") + str(index+1))
        self.apply_btn.setObjectName("primaryLarge")
        self.apply_btn.clicked.connect(self.place)
        footer.addWidget(self.apply_btn)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.rebuild()

    def use_pad(self):
        self.raw = self.pad.ink if self.pad.has_ink else QImage()
        self.rebuild()

    def import_image(self):
        path, _ = QFileDialog.getOpenFileName(self, self.windowTitle(), "", "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and max(size.width(), size.height()) > 2200:
            reader.setScaledSize(size.scaled(2200, 2200, Qt.KeepAspectRatio))
        img = reader.read()
        if img.isNull():
            QMessageBox.warning(self, self.windowTitle(), tr("התמונה לא נטענה", "Could not load this image."))
            return
        self.pad.clear()
        self.raw = img
        self.pad.imported = img
        self.pad.update()
        self.rebuild()

    def change_color(self, value):
        if value == "custom":
            c = QColorDialog.getColor(self.color or QColor("#1645aa"), self)
            if not c.isValid():
                return
            self.color = c
        else:
            self.color = QColor(value) if value else None
        self.rebuild()

    def rebuild(self, *_):
        imported = not self.pad.imported.isNull() and self.tabs.currentIndex() == 0
        self.remove_white.setEnabled(imported)
        self.base = clean(self.raw, self.remove_white.isChecked() and imported, self.color)
        self.redraw()

    def redraw(self, *_):
        self.paper.stamp = decorate(self.base, self.with_date.isChecked(), self.angle.value(), self.color)
        self.paper.update()
        self.save_btn.setEnabled(not self.base.isNull())
        self.apply_btn.setEnabled(not self.base.isNull())

    def resize_stamp(self, n):
        self.paper.percentage = n
        self.paper.update()

    def place(self):
        if self.paper.stamp.isNull():
            return
        a = self.paper.selection()
        r = self.pdf.doc[self.index].rect
        box = fitz.Rect(a.left()*r.width, a.top()*r.height, a.right()*r.width, a.bottom()*r.height)
        try:
            self.pdf.insert_image(self.index, box, stream=png(self.paper.stamp))
        except Exception as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))
            return
        self.accept()

    def unlock(self):
        if self.vault is not None:
            return True
        try:
            lib = Vault()
            password = ""
            if lib.locked:
                password, ok = QInputDialog.getText(self, self.windowTitle(), tr("סיסמת המאגר", "Library password"), QLineEdit.Password)
                if not ok:
                    return False
            lib.unlock(password)
            self.vault = lib
            self.reload()
            return True
        except Exception:
            QMessageBox.warning(self, self.windowTitle(), tr("פתיחת המאגר נכשלה. בדוק את הסיסמה ואת חשבון Windows.", "Could not unlock. Check your password and Windows account."))
            return False

    def reload(self, selected=None):
        self.list.blockSignals(True)
        self.list.clear()
        for name, data in self.vault.items.items():
            thumb = QPixmap(92, 44)
            thumb.fill(Qt.white)
            p = QPainter(thumb)
            img = QImage.fromData(data).scaled(90, 42, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawImage((92-img.width())//2, (44-img.height())//2, img)
            p.end()
            entry = QListWidgetItem(QIcon(thumb), name, self.list)
            if name == selected:
                self.list.setCurrentItem(entry)
        self.list.blockSignals(False)

    def tab_changed(self, index):
        if index:
            self.draft = self.raw
            if not self.unlock():
                self.tabs.setCurrentIndex(0)
                return
            if self.list.count() and self.list.currentRow() < 0:
                self.list.setCurrentRow(0)
            self.use_saved(self.list.currentItem())
        else:
            self.raw = getattr(self, "draft", QImage())
            self.rebuild()

    def use_saved(self, item, *_):
        self.raw = QImage.fromData(self.vault.items[item.text()]) if item else QImage()
        self.color = None
        self.rebuild()

    def commit(self, items, password=None):
        try:
            self.vault.save(items, password)
            return True
        except Exception:
            QMessageBox.warning(self, self.windowTitle(), tr("לא ניתן לשמור. פתח מחדש את מאגר החתימות ובדוק את הרשאות החשבון.", "Unable to save. Reopen the signature library and check account access."))
            return False

    def save(self):
        if self.base.isNull() or not self.unlock():
            return
        name, ok = QInputDialog.getText(self, self.windowTitle(), tr("שם החתימה או החותמת", "Signature or stamp name"))
        name = name.strip()
        if not ok or not name:
            return
        items = dict(self.vault.items)
        if name in items and QMessageBox.question(self, self.windowTitle(), tr("להחליף את החתימה השמורה?", "Replace this saved signature?"), QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        items[name] = png(self.base)
        if self.commit(items):
            self.reload(name)
            self.tabs.setCurrentIndex(1)
            self.use_saved(self.list.currentItem())

    def delete(self):
        item = self.list.currentItem()
        if item and QMessageBox.question(self, self.windowTitle(), tr("למחוק את החתימה מהמאגר?", "Delete from library?"), QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            updated = dict(self.vault.items)
            del updated[item.text()]
            if self.commit(updated):
                self.reload()
                self.use_saved(None)

    def change_password(self):
        msg = tr("סיסמה חדשה. השאר ריק להסרת הסיסמה הנוספת. אין אפשרות לשחזר סיסמה שנשכחה.",
                 "New password. Leave blank to remove the additional password. Forgotten passwords cannot be recovered.")
        pw, ok = QInputDialog.getText(self, self.windowTitle(), msg, QLineEdit.Password)
        if not ok:
            return
        if pw:
            again, ok = QInputDialog.getText(self, self.windowTitle(), tr("אימות סיסמה", "Confirm password"), QLineEdit.Password)
            if not ok:
                return
            if pw != again:
                QMessageBox.warning(self, self.windowTitle(), tr("הסיסמאות אינן זהות", "Passwords do not match."))
                return
        if self.commit(self.vault.items, pw):
            QMessageBox.information(self, self.windowTitle(), tr("הגנת המאגר עודכנה", "Library protection updated."))
