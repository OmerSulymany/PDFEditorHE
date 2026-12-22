# -*- coding: utf-8 -*-
"""
pdf_core.py - לוגיקת עריכת PDF (ללא ממשק גרפי)
עברית/ערבית (RTL), סימניות, נעילה בסיסמה (AES-256), הזזת טקסט, המרה ל-Word.
"""
import os
import re
import html
import math
from urllib.parse import urlsplit
import pymupdf as fitz
from i18n import T

try:
    fitz.TOOLS.set_aa_level(8)
    fitz.TOOLS.set_graphics_min_line_width(0.0)
except Exception:
    pass

RTL_RE = re.compile(r"[\u0590-\u05FF\u0600-\u06FF\u0750-\u077F\uFB1D-\uFDFF\uFE70-\uFEFF]")
WIN_FONTS_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
FONT_CANDIDATES = ["arial.ttf", "david.ttf", "segoeui.ttf", "tahoma.ttf", "calibri.ttf"]


def has_hebrew(text: str) -> bool:
    """True אם יש בטקסט עברית או ערבית (כתב מימין לשמאל)."""
    return bool(RTL_RE.search(text or ""))


def _font_setup():
    if os.path.isdir(WIN_FONTS_DIR):
        for f in FONT_CANDIDATES:
            if os.path.exists(os.path.join(WIN_FONTS_DIR, f)):
                archive = fitz.Archive(WIN_FONTS_DIR)
                css = "@font-face {font-family: hebfont; src: url(%s);}" % f
                bold = {"arial.ttf": "arialbd.ttf", "david.ttf": "davidbd.ttf", "segoeui.ttf": "segoeuib.ttf",
                        "tahoma.ttf": "tahomabd.ttf", "calibri.ttf": "calibrib.ttf"}.get(f)
                if bold and os.path.exists(os.path.join(WIN_FONTS_DIR, bold)):
                    css += " @font-face {font-family: hebfont; font-weight: bold; src: url(%s);}" % bold
                return archive, css
    return None, ""


_ARCHIVE, _FONT_CSS = _font_setup()


def _color_hex(color) -> str:
    if isinstance(color, int):
        return "#%06x" % color
    if isinstance(color, (tuple, list)) and len(color) >= 3:
        return "#%02x%02x%02x" % tuple(int(max(0, min(1, c)) * 255) for c in color[:3])
    return "#000000"


def to_pdf_rect(page, rect):
    r = fitz.Rect(rect) * page.derotation_matrix
    r.normalize()
    return r


def to_view_rect(page, rect):
    r = fitz.Rect(rect) * page.rotation_matrix
    r.normalize()
    return r


def to_pdf_point(page, x, y):
    return fitz.Point(x, y) * page.derotation_matrix


def _merge_hits(rects):
    """איחוד תוצאות חיפוש שמפוצלות לתווים בודדים (קורה בעברית)."""
    out = []
    for r in sorted((fitz.Rect(x) for x in rects), key=lambda r: (round(r.y0), r.x0)):
        for i, o in enumerate(out):
            v_overlap = min(o.y1, r.y1) - max(o.y0, r.y0)
            if v_overlap > 0.5 * min(o.height, r.height) and r.x0 <= o.x1 + 1.5 and r.x1 >= o.x0 - 1.5:
                out[i] = fitz.Rect(min(o.x0, r.x0), min(o.y0, r.y0), max(o.x1, r.x1), max(o.y1, r.y1))
                break
        else:
            out.append(r)
    return out


def insert_html_text(page, rect, text, size=12, color="#000000", bold=False, italic=False, align=None, rotate=0):
    """כתיבת טקסט (כולל עברית/ערבית) לתוך מלבן בקואורדינטות PDF."""
    rtl = has_hebrew(text)
    if align is None:
        align = "right" if rtl else "left"
    css_align = align   # ב-MuPDF כאשר dir="rtl" left/right מתהפכים
    if rtl and align in ("left", "right"):
        css_align = "left" if align == "right" else "right"
    style = [f"font-size:{size:.1f}pt", f"color:{color}", f"text-align:{css_align}",
             "margin:0", "padding:0", "line-height:1.15",
             "font-family:hebfont" if _FONT_CSS else "font-family:sans-serif"]
    if bold:
        style.append("font-weight:bold")
    if italic:
        style.append("font-style:italic")
    body = "<br>".join(html.escape(l) for l in text.split("\n"))
    content = f'<div dir="{"rtl" if rtl else "ltr"}" style="{";".join(style)}">{body}</div>'
    kwargs = {"css": _FONT_CSS} if _FONT_CSS else {}
    if _ARCHIVE is not None:
        kwargs["archive"] = _ARCHIVE
    return page.insert_htmlbox(fitz.Rect(rect), content, scale_low=0, rotate=rotate, **kwargs)


def visual_lines(page, flags=None):
    """
    שורות חזותיות שלמות בעמוד. MuPDF מפצל שורה עברית/מעורבת לכמה "שורות" לפי כיווניות -
    כאן הן מאוחדות בחזרה לשורה אחת בסדר הקריאה הנכון.
    מחזיר [{"rect", "text", "spans"}] (rect בקואורדינטות PDF).
    """
    flags = fitz.TEXT_PRESERVE_WHITESPACE if flags is None else flags
    frags = []
    for b in page.get_text("dict", flags=flags)["blocks"]:
        if b.get("type") != 0:
            continue
        for l in b["lines"]:
            spans = [s for s in l["spans"] if s["text"].strip()]
            if not spans:
                continue
            r = fitz.Rect()
            for s in spans:
                r |= fitz.Rect(s["bbox"])
            frags.append({"rect": r, "text": "".join(s["text"] for s in l["spans"]), "spans": spans,
                          "size": max(s["size"] for s in spans)})
    frags.sort(key=lambda f: (f["rect"].y0, f["rect"].x0))
    lines = []
    for f in frags:
        r = f["rect"]
        for ln in lines:
            lr = ln["rect"]
            ov = min(lr.y1, r.y1) - max(lr.y0, r.y0)
            gap = max(lr.x0 - r.x1, r.x0 - lr.x1)
            if ov > 0.6 * min(lr.height, r.height) and gap < 1.6 * max(f["size"], ln["size"]):
                ln["frags"].append(f)
                ln["rect"] = lr | r
                ln["size"] = max(ln["size"], f["size"])
                break
        else:
            lines.append({"rect": fitz.Rect(r), "frags": [f], "size": f["size"]})
    out = []
    for ln in lines:
        fr = ln["frags"]
        rtl = has_hebrew("".join(x["text"] for x in fr))
        fr.sort(key=lambda x: -x["rect"].x1 if rtl else x["rect"].x0)
        parts = []
        for k, x in enumerate(fr):
            if k:
                prev = fr[k - 1]
                gap = (prev["rect"].x0 - x["rect"].x1) if rtl else (x["rect"].x0 - prev["rect"].x1)
                if gap > 0.18 * ln["size"] and not parts[-1][-1:].isspace() and not x["text"][:1].isspace():
                    parts.append(" ")
            parts.append(x["text"])
        text = "".join(parts).replace("\u00a0", " ").replace("\u00ad", "-")
        text = re.sub(r"[ \t]+", " ", text).strip()
        spans = [s for x in fr for s in x["spans"]]
        out.append({"rect": ln["rect"], "text": text, "spans": spans})
    out.sort(key=lambda o: (round(o["rect"].y0, 1), o["rect"].x0))
    return out


class PdfDocument:
    MAX_UNDO = 30

    def __init__(self):
        self.doc = None
        self.path = None
        self.display_name = ""
        self.modified = False
        self.lock_pw = None
        self._pending = None
        self._undo = []
        self._redo = []

    def open(self, path=None, data: bytes = None, name: str = None):
        if data is None:
            with open(path, "rb") as f:
                data = f.read()
            self.path = path
            self.display_name = os.path.basename(path)
        else:
            self.path = None
            self.display_name = name or T("מסמך.pdf")
        doc = fitz.open(stream=data, filetype="pdf")
        self.lock_pw = None
        self._undo.clear()
        self._redo.clear()
        self.modified = False
        if doc.needs_pass:
            self._pending = doc
            self.doc = None
            raise PermissionError("password")
        if doc.is_encrypted:
            doc = fitz.open(stream=doc.tobytes(encryption=fitz.PDF_ENCRYPT_NONE), filetype="pdf")
        self.doc = doc

    def authenticate(self, password: str) -> bool:
        d = self._pending
        if d is None or not d.authenticate(password):
            return False
        plain = d.tobytes(encryption=fitz.PDF_ENCRYPT_NONE)
        d.close()
        self._pending = None
        self.doc = fitz.open(stream=plain, filetype="pdf")
        self.lock_pw = password
        return True

    def new_blank(self):
        self.doc = fitz.open()
        self.doc.new_page(width=595, height=842)
        self.path = None
        self.display_name = T("מסמך חדש.pdf")
        self.modified = True
        self.lock_pw = None
        self._undo.clear()
        self._redo.clear()

    def replace_doc(self, new_doc, checkpoint=True):
        """מחליף את המסמך כולו (לכלים כמו דחיסה / תוכן עניינים) - עם אפשרות ביטול."""
        if checkpoint:
            self.checkpoint()
        self.doc = new_doc
        self.modified = True

    @property
    def is_locked(self):
        return bool(self.lock_pw)

    def set_lock(self, password):
        self.lock_pw = password or None
        self.modified = True

    def remove_lock(self):
        self.lock_pw = None
        self.modified = True

    def _enc_kwargs(self):
        if self.lock_pw:
            return dict(encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw=self.lock_pw, user_pw=self.lock_pw)
        return dict(encryption=fitz.PDF_ENCRYPT_NONE)

    def save_bytes(self):
        return self.doc.tobytes(garbage=3, deflate=True, **self._enc_kwargs())

    def plain_bytes(self):
        return self.doc.tobytes()

    def save(self, path=None):
        path = path or self.path
        if not path:
            raise ValueError(T("לא נבחר נתיב לשמירה"))
        data = self.save_bytes()
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        self.path = path
        self.display_name = os.path.basename(path)
        self.modified = False

    @property
    def page_count(self):
        return self.doc.page_count if self.doc else 0

    def checkpoint(self):
        self._undo.append(self.doc.tobytes())
        if len(self._undo) > self.MAX_UNDO:
            self._undo.pop(0)
        self._redo.clear()
        self.modified = True

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self.doc.tobytes())
        self.doc = fitz.open(stream=self._undo.pop(), filetype="pdf")
        self.modified = True
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self.doc.tobytes())
        self.doc = fitz.open(stream=self._redo.pop(), filetype="pdf")
        self.modified = True
        return True

    # ---------- סימניות ----------
    def get_bookmarks(self):
        out = []
        try:
            toc = self.doc.get_toc(simple=False)
        except Exception:
            toc = self.doc.get_toc()
        for item in toc:
            lvl, title, page = item[0], item[1], item[2]
            dest = item[3] if len(item) > 3 else None
            y = None
            if isinstance(dest, dict) and dest.get("kind") == fitz.LINK_GOTO:
                to = dest.get("to")
                if to is not None:
                    y = float(to.y)
            out.append({"level": int(lvl), "title": (title or "").strip() or T("ללא שם"),
                        "page": int(page) - 1 if page and page > 0 else -1, "y": y})
        return out

    def set_bookmarks(self, items, checkpoint=True):
        if checkpoint:
            self.checkpoint()
        self.doc.set_toc(bookmarks_to_toc(items, self.page_count))
        self.modified = True

    def render_page(self, pno: int, zoom: float = 1.5):
        return self.doc[pno].get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False, annots=True)

    # ---------- interactive links ----------
    @staticmethod
    def _safe_web_url(value):
        """Only allow web links and mail composition; never launch local files or code."""
        if not isinstance(value, str):
            return None
        value = value.strip()
        if not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
            return None
        if value.lower().startswith("www."):
            value = "https://" + value
        try:
            parts = urlsplit(value)
            if parts.scheme.lower() in ("http", "https") and parts.hostname:
                return value
            if parts.scheme.lower() == "mailto" and parts.path:
                return value
        except ValueError:
            pass
        return None

    def links_on_page(self, pno):
        """Clickable rectangles in rendered-page coordinates, including rotation."""
        page = self.doc[pno]
        result = []
        try:
            annotations = page.get_links()
        except Exception:
            annotations = []
        for link in annotations:
            try:
                rect = fitz.Rect(link["from"])
                if rect.is_empty or not all(math.isfinite(v) for v in rect):
                    continue
                kind = link.get("kind")
                item = {"rect": rect, "kind": "blocked"}
                if kind == fitz.LINK_URI:
                    url = self._safe_web_url(link.get("uri"))
                    if url:
                        item.update(kind="web", url=url)
                elif kind == fitz.LINK_GOTO:
                    target = link.get("page", -1)
                    if isinstance(target, int) and 0 <= target < self.page_count:
                        # get_links() already applies the target page rotation.
                        point = link.get("to")
                        try:
                            point = (float(point.x), float(point.y))
                            if not all(math.isfinite(v) for v in point):
                                point = None
                        except (AttributeError, TypeError, ValueError):
                            point = None
                        item.update(kind="page", page=target, point=point)
                elif kind == fitz.LINK_NAMED:
                    name = link.get("nameddest") or link.get("name")
                    names = self.doc.resolve_names() if name else {}
                    dest = names.get(name, {})
                    target = dest.get("page", -1)
                    if 0 <= target < self.page_count:
                        point = None
                        if dest.get("to") is not None:
                            # resolve_names() returns PDF (bottom-left) coordinates.
                            pg = self.doc[target]
                            pt = fitz.Point(dest["to"]) * pg.transformation_matrix * pg.rotation_matrix
                            if math.isfinite(pt.x) and math.isfinite(pt.y):
                                point = (pt.x, pt.y)
                        item.update(kind="page", page=target, point=point)
                    elif name in ("FirstPage", "LastPage", "NextPage", "PrevPage"):
                        target = {"FirstPage": 0, "LastPage": self.page_count - 1,
                                  "NextPage": pno + 1, "PrevPage": pno - 1}[name]
                        if 0 <= target < self.page_count:
                            item.update(kind="page", page=target, point=None)
                # Preserve unsupported annotations so inferred URLs cannot bypass them.
                result.append(item)
            except (ValueError, TypeError, KeyError, AttributeError, RuntimeError):
                continue

        # Plain visible web addresses and email addresses without annotations.
        # Text extraction is in unrotated coordinates, unlike get_links().
        pattern = re.compile(r"""(?:https?://|www\.)[^\s<>"'()\[\]{}]+|[\w.+-]+@[\w-]+\.[\w.-]+""", re.I)
        try:
            words = page.get_text("words")
        except Exception:
            words = []
        for word in words:
            text = word[4]
            match = pattern.search(text)
            if not match:
                continue
            value = match.group(0).rstrip(".,;:!?")
            if not value.lower().startswith(("http://", "https://", "www.")):
                value = "mailto:" + value
            url = self._safe_web_url(value)
            if not url:
                continue
            rect = to_view_rect(page, fitz.Rect(word[:4]))
            if rect.is_empty or any(rect.intersects(item["rect"]) for item in result):
                continue
            result.append({"rect": rect, "kind": "web", "url": url})
        return result

    # ---------- טקסט ----------
    def spans_on_page(self, pno: int):
        page = self.doc[pno]
        result = []
        for ln in visual_lines(page):
            spans = ln["spans"]
            main = max(spans, key=lambda s: len(s["text"].strip()) * s["size"])
            rect = ln["rect"]
            result.append({
                "rect": rect, "drect": to_view_rect(page, rect), "text": ln["text"],
                "size": main["size"], "color": main["color"], "font": main["font"],
                "bold": bool(main["flags"] & 16) or "bold" in main["font"].lower(),
                "italic": bool(main["flags"] & 2),
            })
        return result

    def span_at(self, pno: int, x: float, y: float):
        p = fitz.Point(x, y)
        for s in self.spans_on_page(pno):
            if (s["drect"] + (-2, -2, 2, 2)).contains(p):
                return s
        return None

    def _insert_text_box(self, page, rect, text, size=12, color="#000000",
                         bold=False, italic=False, align=None, view_space=True):
        if view_space:
            prect, rot = to_pdf_rect(page, rect), page.rotation
        else:
            prect, rot = fitz.Rect(rect), 0
        return insert_html_text(page, prect, text, size, color, bold, italic, align, rot)

    def add_text(self, pno, x, y, text, size=12, color="#000000", bold=False, italic=False, width=None):
        self.checkpoint()
        page = self.doc[pno]
        lines = text.split("\n")
        h = size * 1.4 * len(lines) + 4
        w = width or max(60, min(page.rect.width - 10, size * 0.62 * max(len(l) for l in lines) + 12))
        rect = fitz.Rect(x - w, y, x, y + h) if has_hebrew(text) else fitz.Rect(x, y, x + w, y + h)
        rect &= page.rect
        self._insert_text_box(page, rect, text, size, color, bold, italic)

    @staticmethod
    def _erase_span(page, span):
        """מוחק שורת טקסט בלבד - בלי לפגוע בשורות הסמוכות (מלבן מוקטן אנכית)."""
        r = fitz.Rect(span["rect"])
        h = r.height
        page.add_redact_annot(fitz.Rect(r.x0, r.y0 + h * 0.18, r.x1, r.y1 - h * 0.18), fill=None)
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)

    def _write_span(self, page, span, text, rect, size=None, color=None, bold=None):
        if not text.strip():
            return
        size = size or span["size"]
        color = color or _color_hex(span["color"])
        bold = span["bold"] if bold is None else bold
        lines = text.split("\n")
        need_w = max(size * 0.62 * max(len(l) for l in lines) + 8, rect.width * 1.12)
        box = fitz.Rect(rect)
        mb = page.mediabox
        rtl_ctx = has_hebrew(span["text"]) or (not span["text"].strip() and has_hebrew(text))
        if need_w > box.width:
            if rtl_ctx:
                box.x0 = max(mb.x0, box.x1 - need_w)
            else:
                box.x1 = min(mb.x1, box.x0 + need_w)
        box.y1 = max(box.y1, box.y0 + size * 1.4 * len(lines) + 2)
        box.y0 -= 1
        self._insert_text_box(page, box, text, size, color, bold, span["italic"],
                              align="right" if rtl_ctx else "left", view_space=False)

    def replace_text(self, pno, span, new_text, size=None, color=None, bold=None):
        self.checkpoint()
        page = self.doc[pno]
        self._erase_span(page, span)
        self._write_span(page, span, new_text, fitz.Rect(span["rect"]), size, color, bold)

    def move_text(self, pno, span, dx, dy):
        self.checkpoint()
        page = self.doc[pno]
        target = to_pdf_rect(page, fitz.Rect(span["drect"]) + (dx, dy, dx, dy))
        self._erase_span(page, span)
        self._write_span(page, span, span["text"], target)

    def find_replace(self, find, replace, match_all_pages=True, current_page=0):
        self.checkpoint()
        count = 0
        pages = range(self.page_count) if match_all_pages else [current_page]
        for pno in pages:
            page = self.doc[pno]
            hits = _merge_hits(page.search_for(find))
            if not hits:
                continue
            spans = self.spans_on_page(pno)
            styles = []
            for r in hits:
                st = {"size": 11, "color": "#000000", "bold": False, "rtl": has_hebrew(find)}
                for s in spans:
                    if s["rect"].intersects(r):
                        st = {"size": s["size"], "color": _color_hex(s["color"]), "bold": s["bold"],
                              "rtl": has_hebrew(s["text"])}
                        break
                styles.append(st)
            for r in hits:
                page.add_redact_annot(r, fill=None)
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE)
            for r, st in zip(hits, styles):
                if replace:
                    box = fitz.Rect(r)
                    need_w = st["size"] * 0.62 * len(replace) + 6
                    if need_w > box.width:
                        if st["rtl"]:
                            box.x0 = box.x1 - need_w
                        else:
                            box.x1 = box.x0 + need_w
                    box.y1 = box.y0 + st["size"] * 1.4 + 2
                    self._insert_text_box(page, box, replace, st["size"], st["color"], st["bold"],
                                          align="right" if st["rtl"] else "left", view_space=False)
                count += 1
        if count == 0:
            self._undo.pop()
        return count

    def search(self, text):
        res = []
        for pno in range(self.page_count):
            page = self.doc[pno]
            for r in _merge_hits(page.search_for(text)):
                res.append((pno, to_view_rect(page, r)))
        return res

    def highlight(self, pno, rect):
        self.checkpoint()
        page = self.doc[pno]
        rect = to_pdf_rect(page, rect)
        words = [fitz.Rect(w[:4]) for w in page.get_text("words") if fitz.Rect(w[:4]).intersects(rect)]
        if words:
            page.add_highlight_annot(words)
        else:
            a = page.add_rect_annot(rect)
            a.set_colors(fill=(1, 1, 0))
            a.set_opacity(0.35)
            a.update()

    def add_rect(self, pno, rect, color=(1, 0, 0)):
        self.checkpoint()
        page = self.doc[pno]
        a = page.add_rect_annot(to_pdf_rect(page, rect))
        a.set_colors(stroke=color)
        a.set_border(width=1.5)
        a.update()

    def white_out(self, pno, rect):
        self.checkpoint()
        page = self.doc[pno]
        page.add_redact_annot(to_pdf_rect(page, rect), fill=(1, 1, 1))
        page.apply_redactions()

    def add_note(self, pno, x, y, text):
        self.checkpoint()
        page = self.doc[pno]
        page.add_text_annot(to_pdf_point(page, x, y), text)

    def insert_image(self, pno, rect, image_path=None, stream=None):
        self.checkpoint()
        page = self.doc[pno]
        page.insert_image(to_pdf_rect(page, rect), filename=image_path, stream=stream,
                          keep_proportion=True, rotate=page.rotation)

    def rotate_page(self, pno, deg=90):
        self.checkpoint()
        p = self.doc[pno]
        p.set_rotation((p.rotation + deg) % 360)

    def delete_page(self, pno):
        if self.page_count <= 1:
            raise ValueError(T("לא ניתן למחוק את העמוד היחיד במסמך"))
        self.checkpoint()
        self.doc.delete_page(pno)

    def delete_pages(self, pages):
        pages = sorted(set(pages))
        if len(pages) >= self.page_count:
            raise ValueError(T("לא ניתן למחוק את העמוד היחיד במסמך"))
        self.checkpoint()
        self.doc.delete_pages(pages)

    def insert_blank_page(self, after_pno):
        self.checkpoint()
        ref = self.doc[after_pno].rect if self.page_count else fitz.Rect(0, 0, 595, 842)
        self.doc.new_page(pno=after_pno + 1, width=ref.width, height=ref.height)

    def move_page(self, pno, to):
        self.checkpoint()
        self.doc.move_page(pno, to)

    def merge(self, other_path=None, other_bytes=None):
        self.checkpoint()
        other = fitz.open(other_path) if other_path else fitz.open(stream=other_bytes, filetype="pdf")
        self.doc.insert_pdf(other)
        other.close()

    def extract_pages(self, pages, out_path):
        new = fitz.open()
        for p in pages:
            new.insert_pdf(self.doc, from_page=p, to_page=p)
        new.save(out_path)
        new.close()

    def export_text(self, out_path):
        with open(out_path, "w", encoding="utf-8-sig") as f:
            for i, page in enumerate(self.doc):
                f.write("===== " + T("עמוד {n}", n=i + 1) + " =====\n")
                f.write(page.get_text("text", sort=True))
                f.write("\n")

    def export_images(self, out_dir, zoom=2.0):
        os.makedirs(out_dir, exist_ok=True)
        for i, page in enumerate(self.doc):
            page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).save(os.path.join(out_dir, f"page_{i + 1}.png"))


def bookmarks_to_toc(items, page_count):
    toc, prev = [], 0
    for b in items:
        lvl = max(1, min(int(b["level"]), prev + 1))
        prev = lvl
        page = int(b.get("page", -1))
        if page < 0 or page >= page_count:
            page = -1
        entry = [lvl, (b.get("title") or "").strip() or T("ללא שם"), page + 1 if page >= 0 else -1]
        if page >= 0 and b.get("y") is not None:
            entry.append({"kind": fitz.LINK_GOTO, "to": fitz.Point(0, float(b["y"])), "zoom": 0})
        toc.append(entry)
    return toc


# =====================================================================
# המרה ל-Word
# =====================================================================
class ConversionCancelled(Exception):
    pass


def _layout_child(pdf_path, out_docx, q):
    import sys
    import logging
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    state = {"phase": "parse"}

    class H(logging.Handler):
        def emit(self, rec):
            try:
                m = rec.getMessage()
                if "Parsing pages" in m:
                    state["phase"] = "parse"
                elif "Creating pages" in m:
                    state["phase"] = "create"
                g = re.search(r"\((\d+)/(\d+)\)\s*Page", m)
                if g:
                    q.put(("page", state["phase"], int(g.group(1)), int(g.group(2))))
            except Exception:
                pass

    root = logging.getLogger()
    root.addHandler(H())
    root.setLevel(logging.INFO)
    try:
        from pdf2docx import Converter
        cv = Converter(pdf_path)
        cv.convert(out_docx, multi_processing=False)
        cv.close()
        q.put(("done",))
    except Exception as e:  # noqa
        q.put(("error", f"{type(e).__name__}: {e}"))


def _check_writable(path):
    if os.path.exists(path):
        try:
            with open(path, "ab"):
                pass
        except PermissionError:
            raise PermissionError(T("הקובץ {name} פתוח כרגע ב-Word או בתוכנה אחרת.\nסגור אותו ונסה שוב, או בחר שם אחר.",
                                    name=os.path.basename(path)))
    else:
        d = os.path.dirname(os.path.abspath(path))
        if not os.access(d, os.W_OK):
            raise PermissionError(T("אין הרשאת כתיבה לתיקייה:\n{d}", d=d))


def _run_layout(pdf_path, out_docx, n_pages, progress, cancelled, time_limit, stall_limit):
    import time
    import queue as _queue
    import multiprocessing as mp
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    p = ctx.Process(target=_layout_child, args=(pdf_path, out_docx, q), daemon=True)
    p.start()
    t0 = last = time.monotonic()
    result = None
    try:
        while True:
            if cancelled():
                raise ConversionCancelled()
            try:
                msg = q.get(timeout=0.25)
            except _queue.Empty:
                msg = None
            now = time.monotonic()
            if msg:
                last = now
                if msg[0] == "page":
                    _, phase, i, n = msg
                    frac = (0.05 + 0.75 * i / n) if phase == "parse" else (0.80 + 0.17 * i / n)
                    key = "מנתח עמוד {i} מתוך {n}…" if phase == "parse" else "בונה עמוד {i} מתוך {n}…"
                    progress(frac, T(key, i=i, n=n))
                elif msg[0] == "done":
                    result = True
                    break
                elif msg[0] == "error":
                    raise RuntimeError(msg[1])
            elif not p.is_alive():
                try:
                    msg = q.get(timeout=1)
                    if msg and msg[0] == "done":
                        result = True
                        break
                except _queue.Empty:
                    pass
                raise RuntimeError(T("מנוע ההמרה נסגר באופן לא צפוי"))
            if time_limit and now - t0 > time_limit:
                result = False
                break
            if stall_limit and now - last > stall_limit:
                result = False
                break
    finally:
        if p.is_alive():
            p.terminate()
        p.join(5)
    return result


def _layout_sample_ok(src, tmpdir, cancelled):
    try:
        doc = fitz.open(src)
        best = max(range(doc.page_count), key=lambda i: len(doc[i].get_text()))
        if not has_hebrew(doc[best].get_text()):
            doc.close()
            return True
        one = fitz.open()
        one.insert_pdf(doc, from_page=best, to_page=best)
        sp, sd = os.path.join(tmpdir, "sample.pdf"), os.path.join(tmpdir, "sample.docx")
        one.save(sp)
        one.close()
        doc.close()
        ok = _run_layout(sp, sd, 1, lambda f, t: None, cancelled, 25, 20)
        return bool(ok) and _docx_text_ok(sp, sd)
    except ConversionCancelled:
        raise
    except Exception:
        return False


def convert_to_word(pdf_bytes: bytes, out_docx: str, mode: str = "auto", progress=None, cancelled=None):
    """mode: auto / layout / flow. מחזיר layout / flow / flow-timeout."""
    import tempfile
    import shutil
    progress = progress or (lambda f, t: None)
    cancelled = cancelled or (lambda: False)
    _check_writable(out_docx)
    tmpdir = tempfile.mkdtemp(prefix="pdfhe_")
    src = os.path.join(tmpdir, "in.pdf")
    tmp_docx = os.path.join(tmpdir, "out.docx")
    with open(src, "wb") as f:
        f.write(pdf_bytes)
    try:
        n = fitz.open(src).page_count
        method = "flow"
        if mode in ("auto", "layout"):
            progress(0.02, T("מכין את ההמרה…"))
            tl, stall = (45 + 4 * n, 40) if mode == "auto" else (None, None)
            ok = "try"
            if mode == "auto" and n > 1 and not _layout_sample_ok(src, tmpdir, cancelled):
                ok = None
            try:
                if ok == "try":
                    ok = _run_layout(src, tmp_docx, n, progress, cancelled, tl, stall)
            except ConversionCancelled:
                raise
            except Exception:
                if mode == "layout":
                    raise
                ok = False
            if ok:
                progress(0.97, T("מתקן כיווניות עברית…"))
                _fix_docx_rtl(tmp_docx)
                method = "layout" if (mode == "layout" or _docx_text_ok(src, tmp_docx)) else "flow"
            elif mode == "layout":
                raise RuntimeError(T("ההמרה נכשלה"))
            else:
                method = "flow" if ok is None else "flow-timeout"
        if method != "layout":
            _simple_docx(src, tmp_docx, progress, cancelled)
        progress(1.0, T("שומר…"))
        shutil.move(tmp_docx, out_docx)
        return method
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _docx_text_ok(pdf_path, docx_path, ratio=0.8):
    try:
        import docx
        src = fitz.open(pdf_path)
        pdf_words = []
        for p in src:
            pdf_words += [w[4] for w in p.get_text("words")]
        src.close()
        if not pdf_words:
            return True
        d = docx.Document(docx_path)
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                for cell in row.cells:
                    parts.append(cell.text)
        doc_words = set(re.findall(r"[\w\u0590-\u06FF'\"-]+", " ".join(parts)))
        clean = [re.sub(r"[^\w\u0590-\u06FF'\"-]", "", w) for w in pdf_words]
        clean = [w for w in clean if w]
        if not clean:
            return True
        return sum(1 for w in clean if w in doc_words) >= len(clean) * ratio
    except Exception:
        return True


def _set_par_rtl(paragraph):
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    pPr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1")
    pPr.insert(0, bidi)
    for run in paragraph.runs:
        rPr = run._r.get_or_add_rPr()
        rtl = OxmlElement("w:rtl")
        rtl.set(qn("w:val"), "1")
        rPr.append(rtl)


def _fix_docx_rtl(path):
    try:
        import docx
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        return
    d = docx.Document(path)
    paras = list(d.paragraphs)
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                paras.extend(cell.paragraphs)
    for p in paras:
        if has_hebrew(p.text):
            _set_par_rtl(p)
            if p.alignment in (None, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.RIGHT):
                p.alignment = None
    d.save(path)


def _simple_docx(pdf_path, out_docx, progress=None, cancelled=None):
    import docx
    from docx.shared import Pt
    from docx.oxml.ns import qn
    src = fitz.open(pdf_path)
    d = docx.Document()
    n = src.page_count
    for i, page in enumerate(src):
        if cancelled and cancelled():
            src.close()
            raise ConversionCancelled()
        if progress:
            progress(0.1 + 0.85 * i / max(1, n), T("ממיר עמוד {i} מתוך {n}…", i=i + 1, n=n))
        if i:
            d.add_page_break()
        for b in page.get_text("blocks", sort=True):
            if b[6] != 0:
                continue
            text = b[4].strip()
            if not text:
                continue
            p = d.add_paragraph(text.replace("\n", " "))
            for r in p.runs:
                r.font.size = Pt(11)
                r.font.name = "Arial"
                rpr = r._r.get_or_add_rPr()
                fonts = rpr.find(qn("w:rFonts"))
                if fonts is not None:
                    fonts.set(qn("w:cs"), "Arial")
                rpr.append(rpr.makeelement(qn("w:szCs"), {qn("w:val"): "22"}))
            if has_hebrew(text):
                _set_par_rtl(p)
    d.save(out_docx)
    src.close()
