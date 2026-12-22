"""Native Windows printing with a bounded-memory, page-by-page preview."""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QImage, QPainter, QPageLayout, QPageSize
from PySide6.QtPrintSupport import (QPrinter, QPrintDialog, QPrintPreviewWidget,
                                   QAbstractPrintDialog, QPageSetupDialog)
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QLabel, QSpinBox,
                               QPushButton, QMessageBox, QComboBox, QFileDialog)
from i18n import T


def selected_pages(printer, count, current):
    mode = printer.printRange()
    if mode == QPrinter.CurrentPage:
        return [max(0, min(count - 1, current))]
    if mode == QPrinter.PageRange:
        start, end = printer.fromPage(), printer.toPage()
        try:
            ranges = printer.pageRanges()
            pages = [i-1 for i in range(1, count+1) if ranges.contains(i)]
        except (AttributeError, TypeError):
            pages = []
        if not pages:
            pages = list(range(max(1, start or 1)-1, min(count, end or count)))
    else:
        pages = list(range(count))
    if printer.pageOrder() == QPrinter.LastPageFirst:
        pages.reverse()
    return pages


def draw_pages(pdf, printer, pages, preview=False):
    """Fit and center each PDF page within the actual printable area."""
    if not pages:
        raise ValueError('No pages selected')
    painter = QPainter()
    if not painter.begin(printer):
        raise RuntimeError('Unable to start printing')
    try:
        for index, page in enumerate(pages):
            if index and not printer.newPage():
                raise RuntimeError('Unable to create print page')
            rect = QRectF(0, 0, printer.width(), printer.height())
            source = pdf.doc[page].rect
            if source.is_empty or rect.isEmpty():
                raise ValueError('Invalid page dimensions')
            fit = min(rect.width() / source.width, rect.height() / source.height)
            # Bound raster memory even for unusually sized engineering PDFs.
            dpi_scale = (120 if preview else 300) / 72
            pixel_scale = min(dpi_scale, max(0.1, fit), 5200 / max(source.width, source.height))
            pix = pdf.render_page(page, pixel_scale)
            image = QImage(pix.samples, pix.width, pix.height, pix.stride,
                           QImage.Format_RGB888).copy()
            w, h = source.width * fit, source.height * fit
            target = QRectF((rect.width()-w)/2, (rect.height()-h)/2, w, h)
            painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
            painter.drawImage(target, image)
    finally:
        painter.end()


class PrintPreviewDialog(QDialog):
    def __init__(self, parent, pdf, current):
        super().__init__(parent)
        self.pdf = pdf
        self.printer = QPrinter(QPrinter.HighResolution)
        self.printer.setDocName(pdf.display_name)
        self.printer.setFullPage(False)
        # Make preview available even if no physical printer is installed.
        if not self.printer.isValid():
            self.printer.setOutputFormat(QPrinter.PdfFormat)
        self.setWindowTitle(T('תצוגה מקדימה לפני הדפסה'))
        self.resize(850, 730)
        lay = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.prev = QPushButton(T('הקודם'))
        self.next = QPushButton(T('הבא'))
        self.page = QSpinBox()
        self.page.setRange(1, pdf.page_count)
        self.page.setValue(max(1, min(current+1, pdf.page_count)))
        self.page.setSuffix(' / ' + str(pdf.page_count))
        self.prev.clicked.connect(lambda: self.page.setValue(self.page.value()-1))
        self.next.clicked.connect(lambda: self.page.setValue(self.page.value()+1))
        bar.addWidget(self.prev)
        bar.addWidget(self.page)
        bar.addWidget(self.next)
        bar.addStretch(1)
        self.orientation = QComboBox()
        self.orientation.addItem(T('לאורך'), QPageLayout.Portrait)
        self.orientation.addItem(T('לרוחב'), QPageLayout.Landscape)
        self.orientation.setCurrentIndex(int(self.printer.pageLayout().orientation() == QPageLayout.Landscape))
        bar.addWidget(self.orientation)
        setup = QPushButton(T('הגדרת עמוד...'))
        setup.clicked.connect(self.page_setup)
        bar.addWidget(setup)
        lay.addLayout(bar)
        self.preview = QPrintPreviewWidget(self.printer, self)
        self.preview.setZoomMode(QPrintPreviewWidget.FitInView)
        self.preview.paintRequested.connect(self.paint_preview)
        self.preview_error = False
        lay.addWidget(self.preview, 1)
        self.note = QLabel(T('התצוגה מותאמת לשטח ההדפסה בעמוד.'))
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.print_button = QPushButton(T('הדפסה...'))
        self.print_button.setObjectName('primaryLarge')
        self.print_button.clicked.connect(self.do_print)
        close = QPushButton(T('סגור'))
        close.clicked.connect(self.reject)
        buttons.addWidget(self.print_button)
        buttons.addWidget(close)
        lay.addLayout(buttons)
        self.page.valueChanged.connect(self.refresh)
        self.orientation.currentIndexChanged.connect(self.set_orientation)
        self.refresh()

    def refresh(self, *_):
        self.prev.setEnabled(self.page.value() > 1)
        self.next.setEnabled(self.page.value() < self.pdf.page_count)
        self.preview.updatePreview()

    def set_orientation(self, *_):
        self.printer.setPageOrientation(self.orientation.currentData())
        self.refresh()

    def page_setup(self):
        if QPageSetupDialog(self.printer, self).exec() == QDialog.Accepted:
            self.orientation.blockSignals(True)
            self.orientation.setCurrentIndex(int(self.printer.pageLayout().orientation() == QPageLayout.Landscape))
            self.orientation.blockSignals(False)
            self.refresh()

    def paint_preview(self, printer):
        try:
            draw_pages(self.pdf, printer, [self.page.value()-1], preview=True)
            self.preview_error = False
            self.note.setText(T('התצוגה מותאמת לשטח ההדפסה בעמוד.'))
        except Exception:
            self.preview_error = True
            self.note.setText(T('לא ניתן ליצור תצוגה מקדימה.'))

    def do_print(self):
        dialog = QPrintDialog(self.printer, self)
        dialog.setMinMax(1, self.pdf.page_count)
        dialog.setOption(QAbstractPrintDialog.PrintPageRange, True)
        dialog.setOption(QAbstractPrintDialog.PrintCurrentPage, True)
        dialog.setPrintRange(QAbstractPrintDialog.AllPages)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            pages = selected_pages(self.printer, self.pdf.page_count, self.page.value()-1)
            draw_pages(self.pdf, self.printer, pages)
        except Exception:
            QMessageBox.warning(self, self.windowTitle(), T('ההדפסה נכשלה. בדוק את המדפסת או את הגדרות ההדפסה.'))
            return
        self.accept()

