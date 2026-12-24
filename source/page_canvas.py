"""Fit a printable page, select a source area or position a signature in view coordinates."""
import pymupdf as fitz
from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import QImage, QPainter, QPen, QColor
from PySide6.QtWidgets import QWidget


def page_image(page, max_pixels=1550, **kw):
    size = max(page.rect.width, page.rect.height)
    pix = page.get_pixmap(dpi=None, matrix=fitz.Matrix(max_pixels/size, max_pixels/size), alpha=False, **kw)
    return QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()


class Paper(QWidget):
    widthChanged = Signal(int)

    def __init__(self, mode="preview"):
        super().__init__()
        self.mode = mode
        self.image = QImage()
        self.stamp = QImage()
        self.center = QPointF(.5, .75)
        self.percentage = 27
        self.area = QRectF()
        self.start = None
        self.drag = ""
        self.setMinimumSize(210, 245)
        if mode != "preview":
            self.setMouseTracking(True)
            self.setCursor(Qt.CrossCursor)

    def page_rect(self):
        if self.image.isNull():
            return QRectF()
        size = self.image.size().scaled(max(1, self.width()-24), max(1, self.height()-24), Qt.KeepAspectRatio)
        return QRectF((self.width()-size.width())/2, (self.height()-size.height())/2, size.width(), size.height())

    def stamp_rect(self):
        p = self.page_rect()
        if self.stamp.isNull() or p.isEmpty():
            return QRectF()
        aspect = self.stamp.height()/self.stamp.width()
        w = min(p.width()*self.percentage/100, p.height()/aspect)
        h = w*aspect
        x = min(p.right()-w, max(p.left(), p.x()+self.center.x()*p.width()-w/2))
        y = min(p.bottom()-h, max(p.top(), p.y()+self.center.y()*p.height()-h/2))
        return QRectF(x, y, w, h)

    def relative(self, pt):
        p = self.page_rect()
        return QPointF(max(0., min(1., (pt.x()-p.x())/p.width())),
                       max(0., min(1., (pt.y()-p.y())/p.height())))

    def selection(self):
        if self.mode == "stamp":
            r = self.stamp_rect()
            return QRectF(self.relative(r.topLeft()), self.relative(r.bottomRight()))
        return self.area

    def handle(self):
        pt = self.stamp_rect().bottomRight()
        return QRectF(pt.x()-6, pt.y()-6, 12, 12)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#e4e8ef") if self.palette().window().color().lightness()>128 else QColor("#282d35"))
        if self.image.isNull():
            return
        r = self.page_rect()
        p.fillRect(r.translated(2, 3), QColor(0, 0, 0, 35))
        p.drawImage(r, self.image)
        p.setPen(QPen(QColor("#1474dc"), 1, Qt.DashLine))
        if self.mode == "stamp" and not self.stamp.isNull():
            target = self.stamp_rect()
            p.drawImage(target, self.stamp)
            p.drawRect(target)
            p.fillRect(self.handle(), QColor("#1474dc"))
        elif self.mode == "crop" and not self.area.isEmpty():
            a = self.area
            box = QRectF(r.x()+a.x()*r.width(), r.y()+a.y()*r.height(), a.width()*r.width(), a.height()*r.height())
            p.fillRect(box, QColor(0, 118, 238, 45))
            p.drawRect(box)

    def mousePressEvent(self, event):
        pt = event.position()
        if event.button() != Qt.LeftButton or self.image.isNull():
            return
        if self.mode == "crop" and self.page_rect().contains(pt):
            self.start = self.relative(pt)
            self.area = QRectF()
            self.drag = "crop"
        elif self.mode == "stamp" and not self.stamp.isNull():
            if self.handle().contains(pt):
                self.start = self.stamp_rect().topLeft()
                self.drag = "scale"
            elif self.page_rect().contains(pt):
                r = self.stamp_rect()
                self.start = pt - r.center() if r.contains(pt) else QPointF()
                self.drag = "move"
                self.center = self.relative(pt-self.start)
        self.update()

    def mouseMoveEvent(self, event):
        pt = event.position()
        if self.drag == "move":
            self.center = self.relative(pt-self.start)
        elif self.drag == "scale":
            w = max(.04, min(.98, (pt.x()-self.start.x())/self.page_rect().width()))
            self.percentage = round(w*100)
            self.widthChanged.emit(self.percentage)
            size = self.stamp_rect().size()
            self.center = self.relative(self.start+QPointF(size.width()/2, size.height()/2))
        elif self.drag == "crop":
            self.area = QRectF(self.start, self.relative(pt)).normalized()
        elif self.mode == "stamp" and not self.stamp.isNull():
            self.setCursor(Qt.SizeFDiagCursor if self.handle().contains(pt) else
                           Qt.SizeAllCursor if self.stamp_rect().contains(pt) else Qt.CrossCursor)
        self.update()

    def mouseReleaseEvent(self, event):
        if self.drag:
            self.mouseMoveEvent(event)
        self.drag = ""
