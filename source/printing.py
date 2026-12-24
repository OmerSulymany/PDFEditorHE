"""Native Windows printing with a bounded-memory, page-by-page preview."""
from PySide6.QtCore import Qt, QRectF, QTimer, QSignalBlocker
from PySide6.QtGui import QImage, QPainter, QPageLayout, QPageSize
from PySide6.QtPrintSupport import (QPrinter, QPrintDialog,
                                   QAbstractPrintDialog)
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QLabel, QSpinBox,
                               QPushButton, QMessageBox, QComboBox, QFileDialog)
from i18n import T


from pathlib import Path
import os
import tempfile
import pymupdf as fitz
import cloud
import i18n
from PySide6.QtWidgets import (QApplication, QTabWidget, QFormLayout, QCheckBox,
    QLineEdit, QInputDialog, QWidget, QScrollArea, QProgressDialog, QSizePolicy)
from page_canvas import Paper, page_image
from print_layout import (tr, compose, plan, selected_indices, PAPERS, test_sheet)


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


def draw_pages(pdf, printer, pages, preview=False, build=None, progress=None):
    """Render one imposed side at a time. Fit the whole paper, including user margins."""
    if not pages:
        raise ValueError("No pages selected")
    painter = QPainter()
    if not painter.begin(printer):
        raise RuntimeError("Unable to start printing")
    try:
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        for index, page in enumerate(pages):
            if progress and progress(index):
                printer.abort()
                return False
            if index and not printer.newPage():
                raise RuntimeError("Unable to create print page")
            with fitz.open() as doc:
                if build:
                    build(doc, page)
                    source = doc[0]
                else:
                    source = pdf.doc[page]
                paper = source.rect
                scale = min(printer.width()/paper.width, printer.height()/paper.height)
                w, h = paper.width*scale, paper.height*scale
                limit = round(min(5400, max(paper.width, paper.height)*min(scale, (120 if preview else 300)/72)))
                image = page_image(source, max(1, limit))
                target = QRectF((printer.width()-w)/2, (printer.height()-h)/2, w, h)
                painter.drawImage(target, image)
    except Exception:
        printer.abort()
        raise
    finally:
        if painter.isActive():
            painter.end()
    return True


def button(label, callback):
    b = QPushButton(label)
    b.setAutoDefault(False)
    b.clicked.connect(callback)
    return b


def row(*widgets):
    line = QHBoxLayout()
    line.setSpacing(7)
    for w in widgets:
        line.addWidget(w)
    return line


class Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(self.palette().text().color())
        x = 13 if self.isRightToLeft() else self.width()-13
        y = self.height()//2
        painter.drawLine(x-4,y-2,x,y+2)
        painter.drawLine(x,y+2,x+4,y-2)


def combo(items):
    c = Choice()
    for label, value in items:
        c.addItem(label, value)
    c.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return c


def spin(a, b, value, suffix=""):
    s = QSpinBox()
    s.setRange(a, b)
    s.setValue(value)
    s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    return s


def hint(label):
    h = QLabel(label)
    h.setWordWrap(True)
    h.setTextFormat(Qt.PlainText)
    return h


class PrintPreviewDialog(QDialog):
    def __init__(self, parent, pdf, current):
        super().__init__(parent)
        self.pdf, self.current = pdf, current
        self.extras = []
        self.crop = None
        self.sides = []
        self.preview_error = True
        self.printer = QPrinter(QPrinter.HighResolution)
        self.printer.setDocName(pdf.display_name)
        self.setWindowTitle(tr("הדפסה וייצוא", "Print and export"))
        self.resize(1060, 725)
        root = QVBoxLayout(self)
        body = QHBoxLayout()
        root.addLayout(body, 1)
        self.tabs = QTabWidget()
        self.tabs.setMinimumWidth(350)
        self.tabs.setMaximumWidth(455)
        body.addWidget(self.tabs, 4)
        main = self.tab(tr("הדפסה", "Print"))
        design = self.tab(tr("פריסה", "Layout"))
        extra = self.tab(tr("אפשרויות", "Options"))
        self.mode = combo([(tr("עמוד רגיל", "Single page"), "normal"), (tr("חוברת", "Booklet"), "book"),
                           (tr("מספר עמודים בדף", "Multiple pages per sheet"), "multi"),
                           (tr("שני עותקים לחיתוך", "Two identical copies"), "double"),
                           (tr("פוסטר", "Poster"), "poster")])
        main.addRow(tr("מצב", "Mode"), self.mode)
        self.paper = combo([(name, name) for name in PAPERS])
        main.addRow(tr("נייר", "Paper"), self.paper)
        self.orientation = combo([(T("לאורך"), QPageLayout.Portrait), (T("לרוחב"), QPageLayout.Landscape)])
        main.addRow(tr("כיוון", "Orientation"), self.orientation)
        self.ranges = QLineEdit()
        self.ranges.setMaxLength(1500)
        self.ranges.setPlaceholderText(tr("הכול  /  1-5, 8, 12-15", "All  /  1-5, 8, 12-15"))
        self.ranges.setLayoutDirection(Qt.LeftToRight)
        main.addRow(tr("עמודי מקור", "Source pages"), self.ranges)
        self.current_btn = button(tr("עמוד נוכחי", "Current page"), self.select_current)
        self.area_btn = button(tr("בחר אזור", "Select area"), self.select_area)
        main.addRow(row(self.current_btn, self.area_btn))
        self.parity = combo([(tr("הכול", "All"), "all"), (tr("אי־זוגיים", "Odd"), "odd"), (tr("זוגיים", "Even"), "even")])
        self.reverse = QCheckBox(tr("סדר הפוך", "Reverse"))
        main.addRow(tr("סינון", "Filter"), row(self.parity, self.reverse))
        self.right = combo([(tr("מימין", "Right"), True), (tr("משמאל", "Left"), False)])
        self.right.setCurrentIndex(0 if i18n.is_rtl() else 1)
        self.section = combo([(tr("חוברת אחת", "One booklet"), 0)] +
                             [(str(n) + tr(" עמודים", " pages"), n) for n in (8,16,32)])
        self.gutter = spin(0, 45, 4, " mm")
        self.nup = combo([(str(n), n) for n in (2,4,6,9,16)])
        self.tiles = combo([(f"{n} × {n}", n) for n in (2,3,4,5)])
        for label, widget in [(tr("כריכה / סדר", "Binding / order"), self.right),
                              (tr("קונטרסים", "Sections"), self.section), (tr("מרווח פנימי", "Gutter"), self.gutter),
                              (tr("עמודים בדף", "Pages per side"), self.nup), (tr("גיליונות", "Tiles"), self.tiles)]:
            main.addRow(label, widget)
        self.turn = combo([(tr("כל הצדדים", "All sides"), "all"),
                           (tr("ידני · חזיתות", "Manual · fronts"), "front"),
                           (tr("ידני · גב", "Manual · backs"), "back"),
                           (tr("ידני · גב בסדר הפוך", "Manual · reversed backs"), "back_rev")])
        main.addRow(tr("סבב", "Pass"), self.turn)
        self.duplex = combo([(tr("חד־צדדי", "Off"), "off"), (tr("היפוך בקצה הקצר", "Short edge"), "short"),
                             (tr("היפוך בקצה הארוך", "Long edge"), "long")])
        main.addRow(tr("דו־צדדי", "Duplex"), self.duplex)
        self.copies = spin(1, 999, 1)
        main.addRow(tr("עותקים", "Copies"), self.copies)
        self.duplex_note = hint("")
        self.duplex_note.setObjectName("muted")
        main.addRow(self.duplex_note)
        self.main_form = main

        self.scale = combo([(tr("התאם לשטח", "Fit"), "fit"), (tr("גודל מקורי", "Actual size"), "actual"),
                            (tr("אחוז מותאם", "Custom"), "custom")])
        self.percent = spin(10, 600, 100, "%")
        design.addRow(tr("קנה מידה", "Scaling"), self.scale)
        design.addRow(tr("אחוז", "Percent"), self.percent)
        self.margins = [spin(0, 100, 8, " mm") for _ in range(4)]
        for label, control in zip((tr("שמאל", "Left"), tr("למעלה", "Top"), tr("ימין", "Right"), tr("למטה", "Bottom")), self.margins):
            design.addRow(label, control)
        self.numbers = combo([(tr("ללא", "None"), "none"), ("1, 2, 3", "digits"), ("א׳, ב׳, ג׳", "he")])
        design.addRow(tr("מספור", "Page numbers"), self.numbers)
        self.cover = QLineEdit()
        self.cover.setMaxLength(170)
        self.cover.setPlaceholderText(tr("הוסף עמוד שער לחוברת", "Optional booklet title"))
        design.addRow(tr("שער", "Cover"), self.cover)
        self.watermark = QLineEdit()
        self.watermark.setMaxLength(120)
        self.watermark.setPlaceholderText(tr("למשל, טיוטה", "For example, Draft"))
        design.addRow(tr("סימן מים", "Watermark"), self.watermark)
        self.marks = QCheckBox(tr("סימני קיפול או חיתוך", "Fold or trim marks"))
        self.marks.setChecked(True)
        design.addRow(self.marks)
        self.gray = QCheckBox(tr("גווני אפור", "Grayscale"))
        self.ink = QCheckBox(tr("חיסכון בדיו באמצעות הבהרה", "Lighten to save ink"))
        self.annotations = QCheckBox(tr("כלול הערות וסימונים", "Include annotations"))
        self.annotations.setChecked(True)
        for c in (self.gray, self.ink, self.annotations):
            extra.addRow(c)
        extra.addRow(hint(tr("המסמך הפתוח ראשון. קובצי PDF נוספים יצורפו להדפסה לפי הסדר, עם מספור רציף.", "The open document comes first. Additional PDFs follow in sequence with continuous numbering.")))
        self.files_label = hint("")
        extra.addRow(self.files_label)
        extra.addRow(row(button(tr("הוסף PDF", "Add PDFs"), self.add_files), button(tr("נקה תוספות", "Clear extras"), self.clear_files)))
        self.profiles = Choice()
        self.profiles.setMinimumContentsLength(12)
        self.profiles.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.profiles.addItems(list(cloud.get_pref("print_profiles", {})))
        extra.addRow(tr("פרופילים", "Profiles"), self.profiles)
        extra.addRow(row(button(tr("שמור", "Save"), self.save_profile), button(tr("טען", "Load"), self.load_profile),
                         button(tr("מחק", "Delete"), self.delete_profile)))
        extra.addRow(hint(tr("פרופיל שומר הגדרות פריסה והדפסה בלבד. שמות קבצים, טקסט וטווחים אינם נשמרים.", "Profiles exclude filenames, custom text and page ranges.")))
        self.profile_keys = ("mode","paper","orientation","parity","reverse","right","section","gutter","nup","tiles","turn",
                             "duplex","scale","percent","numbers","marks","gray","ink","annotations")
        view = QVBoxLayout()
        body.addLayout(view, 6)
        self.preview = Paper()
        view.addWidget(self.preview, 1)
        self.page = spin(1, pdf.page_count, current+1)
        self.page.setLayoutDirection(Qt.LeftToRight)
        self.prev = button(T("הקודם"), lambda: self.page.stepDown())
        self.next = button(T("הבא"), lambda: self.page.stepUp())
        view.addLayout(row(self.prev, self.page, self.next))
        self.note = hint("")
        self.note.setMinimumHeight(50)
        view.addWidget(self.note)
        self.test_button = button(tr("דף ניסיון לקיפול", "Test fold"), self.print_test)
        self.export_btn = button(tr("ייצא ל־PDF", "Export PDF"), self.export_pdf)
        self.print_button = button(T("הדפסה..."), self.do_print)
        self.print_button.setObjectName("primaryLarge")
        footer = QHBoxLayout()
        root.addLayout(footer)
        footer.addWidget(button(T("סגור"), self.reject))
        footer.addStretch(1)
        for b in (self.test_button, self.export_btn, self.print_button):
            footer.addWidget(b)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        self.mode.currentIndexChanged.connect(self.switch_mode)
        self.ranges.textChanged.connect(lambda *_: self.page.setValue(1))
        self.parity.currentIndexChanged.connect(lambda *_: self.page.setValue(1))
        self.ranges.textEdited.connect(self.clear_crop)
        for ctrl in self.tabs.findChildren(QWidget):
            if isinstance(ctrl, QComboBox) and ctrl != self.profiles:
                ctrl.currentIndexChanged.connect(self.schedule)
            elif isinstance(ctrl, QSpinBox):
                ctrl.valueChanged.connect(self.schedule)
            elif isinstance(ctrl, QCheckBox):
                ctrl.toggled.connect(self.schedule)
            elif isinstance(ctrl, QLineEdit) and not isinstance(ctrl.parent(), QSpinBox):
                ctrl.textChanged.connect(self.schedule)
        self.page.valueChanged.connect(self.refresh)
        self.refresh()

    def tab(self, name):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.NoFrame)
        box = QWidget()
        area.setWidget(box)
        self.tabs.addTab(area, name)
        form = QFormLayout(box)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setVerticalSpacing(10)
        return form

    def switch_mode(self, *_):
        mode = self.mode.currentData()
        self.orientation.setCurrentIndex(int(mode in ("book", "multi", "double")))
        self.duplex.setCurrentIndex(int(mode == "book"))
        self.turn.setCurrentIndex(0)
        self.scale.setCurrentIndex(0)
        self.page.setValue(1)

    def schedule(self, *_):
        self.timer.start(160)

    def update_controls(self):
        mode = self.mode.currentData()
        book = mode == "book"
        if book or mode == "double":
            self.orientation.setCurrentIndex(1)
        self.orientation.setEnabled(mode not in ("book", "double"))
        self.main_form.setRowVisible(self.right, book or mode == "multi")
        self.main_form.setRowVisible(self.section, book)
        self.main_form.setRowVisible(self.gutter, book)
        self.main_form.setRowVisible(self.nup, mode == "multi")
        self.main_form.setRowVisible(self.tiles, mode == "poster")
        self.cover.setEnabled(book)
        self.marks.setEnabled(book or mode in ("poster", "double"))
        self.scale.setEnabled(mode != "poster")
        self.percent.setEnabled(self.scale.currentData() == "custom" and mode != "poster")
        self.duplex.setEnabled(self.turn.currentData() == "all")
        self.test_button.setVisible(book)
        if self.turn.currentData() != "all":
            self.duplex_note.setText(tr("הדפס חזיתות, החזר את הדפים לפי כיוון ההזנה ובחר בסבב הגב המתאים למדפסת. השאר דו־צדדי כבוי במדפסת.", "Print fronts first. Reload as needed, select the matching backs pass and leave printer duplex off."))
        elif book:
            self.duplex_note.setText(tr("לחוברת לרוחב מומלץ היפוך בקצה הקצר. בדוק בדף ניסיון ואמת את ההגדרה בחלון המדפסת.", "Use short-edge duplex for landscape booklets. Confirm printer settings and test one sheet."))
        else:
            self.duplex_note.clear()
        self.files_label.setText("\n".join(Path(name).name for name, _ in self.extras))

    def options(self):
        return dict(mode=self.mode.currentData(), paper=self.paper.currentData(), landscape=self.orientation.currentIndex()==1,
                    margins=[s.value() for s in self.margins], right=self.right.currentData(), nup=self.nup.currentData(),
                    tiles=self.tiles.currentData(), section=self.section.currentData(), gutter=self.gutter.value(),
                    numbers=self.numbers.currentData(), reverse=self.reverse.isChecked(), parity=self.parity.currentData(),
                    turn=self.turn.currentData(), scale=self.scale.currentData(), percent=self.percent.value(),
                    cover=self.cover.text().strip() if self.mode.currentData()=="book" else "",
                    watermark=self.watermark.text().strip(), annotations=self.annotations.isChecked(),
                    ink=self.ink.isChecked(), gray=self.gray.isChecked(), marks=self.marks.isChecked(), crop=self.crop)

    def refresh(self, *_):
        self.timer.stop()
        self.update_controls()
        self.preview_error = True
        try:
            self.opts = self.options()
            self.sources = [(doc, i) for doc in [self.pdf.doc]+[d for _, d in self.extras] for i in range(len(doc))]
            indices = selected_indices(len(self.sources), self.ranges.text(), self.opts["parity"], self.opts["reverse"])
            self.sides = plan(indices, self.opts)
            n = len(self.sides)
            with QSignalBlocker(self.page):
                self.page.setRange(1, n)
                self.page.setSuffix(f" / {n}")
            self.prev.setEnabled(self.page.value() > 1)
            self.next.setEnabled(self.page.value() < n)
            side = self.sides[self.page.value()-1]
            with fitz.open() as output:
                clipped = compose(output, self.sources, side, self.opts)
                self.preview.image = page_image(output[0], 1440)
            labels = [tr("ריק", "Blank") if p is None else tr("שער", "Cover") if p == -1 else str(p+1) for p in side.pages]
            if side.section:
                info = tr("קונטרס ", "Section ") + str(side.section) + tr(" · גיליון ", " · Sheet ") + str(side.sheet)
                info += tr(" · גב", " · Back") if side.back else tr(" · חזית", " · Front")
                info += "\n" + tr("שמאל ", "Left ") + labels[0] + tr("    |    ימין ", "    |    Right ") + labels[1]
            elif side.tile:
                x, y, _ = side.tile
                info = tr("עמוד ", "Page ")+labels[0]+tr(" · שורה ", " · Row ")+str(y+1)+tr(" · טור ", " · Column ")+str(x+1)
            else:
                info = tr("עמודי מקור ", "Source pages ") + " · ".join(labels)
            sheets = (n+1)//2 if self.duplex.isEnabled() and self.duplex.currentIndex() else n
            info += tr("    |    דפים להדפסה ", "    |    Sheets ")+str(sheets*self.copies.value())
            if clipped:
                info += "\n" + tr("חלק מהתוכן נחתך בקנה המידה הנבחר", "Some content is clipped at this scale.")
            self.note.setText(info)
            self.preview_error = False
        except Exception as exc:
            self.preview.image = QImage()
            self.note.setText(str(exc) or T("לא ניתן ליצור תצוגה מקדימה."))
        self.preview.update()
        self.print_button.setEnabled(not self.preview_error)
        self.export_btn.setEnabled(not self.preview_error)
        self.test_button.setEnabled(not self.preview_error)

    def clear_crop(self, *_):
        self.crop = None
        self.area_btn.setText(tr("בחר אזור", "Select area"))

    def select_current(self):
        self.clear_crop()
        self.ranges.setText(str(self.current+1))
        self.parity.setCurrentIndex(0)
        self.page.setValue(1)
        self.refresh()

    def select_area(self):
        if self.crop:
            self.clear_crop()
            self.refresh()
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("סמן אזור להדפסה בעמוד הנוכחי", "Drag over the current page to select an area"))
        dialog.resize(740, 670)
        layout = QVBoxLayout(dialog)
        canvas = Paper("crop")
        canvas.image = page_image(self.pdf.doc[self.current], annots=self.annotations.isChecked())
        layout.addWidget(canvas, 1)
        def accept():
            if canvas.area.width() < .003 or canvas.area.height() < .003:
                QMessageBox.information(dialog, dialog.windowTitle(), tr("סמן מלבן בגרירה", "Drag a rectangle."))
                return
            dialog.accept()
        layout.addLayout(row(button(tr("אישור", "Use selection"), accept), button(tr("ביטול", "Cancel"), dialog.reject)))
        if dialog.exec():
            self.select_current()
            a = canvas.selection()
            self.crop = (a.left(), a.top(), a.right(), a.bottom())
            self.area_btn.setText(tr("בטל אזור", "Clear area"))
            self.refresh()

    def add_files(self):
        names, _ = QFileDialog.getOpenFileNames(self, tr("הוסף קובצי PDF", "Add PDFs"), "", "PDF (*.pdf)")
        for path in names:
            try:
                doc = fitz.open(path)
                if doc.needs_pass or not doc.is_pdf or not len(doc):
                    doc.close()
                    raise ValueError()
                self.extras.append((path, doc))
            except Exception:
                QMessageBox.warning(self, self.windowTitle(), tr("לא ניתן לצרף קובץ פגום או נעול", "Could not add invalid or locked file") + "\n" + Path(path).name)
        if names:
            self.clear_crop()
            self.ranges.clear()
            self.parity.setCurrentIndex(0)
            self.refresh()

    def clear_files(self):
        for _, doc in self.extras:
            doc.close()
        self.extras.clear()
        self.ranges.clear()
        self.clear_crop()
        self.refresh()

    def done(self, result):
        self.timer.stop()
        for _, doc in self.extras:
            doc.close()
        self.extras.clear()
        super().done(result)

    def save_profile(self):
        name, ok = QInputDialog.getText(self, self.windowTitle(), tr("שם הפרופיל", "Profile name"))
        name = name.strip()
        if not ok or not name:
            return
        profiles = cloud.get_pref("print_profiles", {})
        if name in profiles and QMessageBox.question(self, self.windowTitle(), tr("להחליף פרופיל?", "Replace profile?")) != QMessageBox.Yes:
            return
        state = {"margins": [s.value() for s in self.margins]}
        for key in self.profile_keys:
            c = getattr(self, key)
            state[key] = c.currentIndex() if isinstance(c, QComboBox) else c.isChecked() if isinstance(c, QCheckBox) else c.value()
        profiles[name] = state
        try:
            cloud.set_pref("print_profiles", profiles)
            self.profiles.clear()
            self.profiles.addItems(list(profiles))
            self.profiles.setCurrentText(name)
        except OSError as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))

    def load_profile(self):
        state = cloud.get_pref("print_profiles", {}).get(self.profiles.currentText())
        if not state:
            return
        for key in self.profile_keys:
            if key not in state:
                continue
            c = getattr(self, key)
            if isinstance(c, QComboBox):
                if 0 <= state[key] < c.count():
                    c.setCurrentIndex(state[key])
            elif isinstance(c, QCheckBox):
                c.setChecked(bool(state[key]))
            else:
                c.setValue(state[key])
        for c, value in zip(self.margins, state["margins"]):
            c.setValue(value)
        self.refresh()

    def delete_profile(self):
        name = self.profiles.currentText()
        if name and QMessageBox.question(self, self.windowTitle(), tr("למחוק פרופיל?", "Delete profile?")) == QMessageBox.Yes:
            profiles = cloud.get_pref("print_profiles", {})
            profiles.pop(name, None)
            try:
                cloud.set_pref("print_profiles", profiles)
                self.profiles.removeItem(self.profiles.currentIndex())
            except OSError as exc:
                QMessageBox.warning(self, self.windowTitle(), str(exc))

    def progress_dialog(self, n):
        progress = QProgressDialog(tr("מכין עמודים…", "Preparing pages…"), tr("ביטול", "Cancel"), 0, n, self)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(300)
        progress.setAutoClose(False)
        return progress

    def export_to(self, path, progress=None):
        # Compose in a private temporary file and commit only when all sides are complete.
        dest = Path(path).resolve()
        originals = [p for p in [self.pdf.path]+[name for name, _ in self.extras] if p]
        if any(dest == Path(p).resolve() or (dest.exists() and Path(p).exists() and os.path.samefile(dest, p)) for p in originals):
            raise ValueError(tr("בחר שם אחר כדי לשמור על המקור", "Choose a different name to protect the original."))
        with fitz.open() as result:
            for i, side in enumerate(self.sides):
                if progress and progress(i):
                    return False
                compose(result, self.sources, side, self.opts)
            if progress and progress(len(self.sides)):
                return False
            fd, tmp = tempfile.mkstemp(dir=dest.parent, suffix=".pdf")
            os.close(fd)
            try:
                result.save(tmp, garbage=3, deflate=True, **self.pdf._enc_kwargs())
                os.replace(tmp, dest)
            finally:
                Path(tmp).unlink(missing_ok=True)
        return True

    def export_pdf(self):
        self.refresh()
        if self.preview_error:
            return
        name = Path(self.pdf.display_name).stem + "-print.pdf"
        path, _ = QFileDialog.getSaveFileName(self, self.export_btn.text(), name, "PDF (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
            if os.path.exists(path) and QMessageBox.question(self, self.windowTitle(), tr("להחליף את הקובץ?", "Replace file?")) != QMessageBox.Yes:
                return
        progress = self.progress_dialog(len(self.sides)+1)
        def check(i):
            progress.setValue(i)
            QApplication.processEvents()
            return progress.wasCanceled()
        try:
            if self.export_to(path, check):
                self.note.setText(tr("נשמר בהצלחה", "Saved") + "\n" + path)
        except Exception as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))
        finally:
            progress.close()

    def print_test(self):
        self.refresh()
        if self.preview_error:
            return
        options = dict(self.opts, mode="book", landscape=True, cover="", section=0, numbers="none",
                       crop=None, watermark="", scale="fit", marks=True, ink=False)
        with test_sheet(options["right"]) as sample:
            self.print_job([(sample,i) for i in range(4)], plan(list(range(4)), options), options, True)

    def do_print(self):
        self.refresh()
        if not self.preview_error and self.print_job(self.sources, self.sides, self.opts):
            if self.opts["turn"] == "front":
                self.note.setText(tr("החזיתות נשלחו. החזר את הנייר ובחר בסבב הגב המתאים.", "Fronts sent. Reload paper and select a backs pass."))
            else:
                self.accept()

    def print_job(self, sources, sides, opts, test=False):
        printer = self.printer
        printer.setPageSize(QPageSize(getattr(QPageSize, opts["paper"])))
        printer.setPageOrientation(QPageLayout.Landscape if opts["landscape"] else QPageLayout.Portrait)
        printer.setFullPage(True)
        printer.setCopyCount(1 if test else self.copies.value())
        printer.setCollateCopies(True)
        printer.setColorMode(QPrinter.GrayScale if opts["gray"] else QPrinter.Color)
        requested = self.duplex.currentData() if opts["turn"] == "all" else "off"
        printer.setDuplex({"off":QPrinter.DuplexNone, "short":QPrinter.DuplexShortSide,
                           "long":QPrinter.DuplexLongSide}[requested])
        printer.setPageOrder(QPrinter.FirstPageFirst)
        dialog = QPrintDialog(printer, self)
        dialog.setMinMax(1, len(sides))
        dialog.setOption(QAbstractPrintDialog.PrintPageRange, True)
        dialog.setOption(QAbstractPrintDialog.PrintCurrentPage, True)
        dialog.setPrintRange(QAbstractPrintDialog.AllPages)
        if dialog.exec() != QDialog.Accepted:
            return False
        printer.setFullPage(True)
        if printer.outputFileName():
            path = Path(printer.outputFileName()).resolve()
            if any(path == Path(p).resolve() for p in [self.pdf.path]+[n for n,_ in self.extras] if p):
                QMessageBox.warning(self, self.windowTitle(), tr("בחר שם קובץ שונה מהמקור", "Choose a different output filename."))
                return False
        indices = selected_pages(printer, len(sides), 0 if test else self.page.value()-1)
        if not indices:
            return False
        if (opts["mode"] == "book" and requested != "off" and printer.duplex() == QPrinter.DuplexNone
                and printer.outputFormat() == QPrinter.NativeFormat):
            if QMessageBox.question(self, self.windowTitle(),
                    tr("המדפסת לא אישרה הדפסה דו־צדדית. להמשיך בכל זאת? אפשר לבטל ולבחור בסבבים ידניים.",
                       "Duplex was not confirmed. Continue anyway? Cancel to use manual passes."),
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return False
        progress = self.progress_dialog(len(indices))
        def check(i):
            progress.setValue(i)
            QApplication.processEvents()
            return progress.wasCanceled()
        try:
            return draw_pages(self.pdf, printer, indices, build=lambda out, i: compose(out, sources, sides[i], opts), progress=check)
        except Exception as exc:
            QMessageBox.warning(self, self.windowTitle(), T("ההדפסה נכשלה. בדוק את המדפסת או את הגדרות ההדפסה.") + "\n" + str(exc))
            return False
        finally:
            progress.close()
