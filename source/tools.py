# -*- coding: utf-8 -*-
"""
tools.py - כלים מתקדמים (לוגיקה בלבד, ללא ממשק):
  1. QR Code - יצירה והטמעה
  2. חילוץ תמונות וקישורים
  3. דחיסה עם בחירת איכות
  4. מדידת מרחקים ושטחים לפי קנה מידה
  5. השוואת גרסאות (טקסט ותמונה)
  6. חיפוש כפילויות (עמודים ומסמכים)
  7. תיקון קבצים פגומים
  8. סריקה (WIA ב-Windows) והפיכה ל-PDF
  9. תוכן עניינים מקושר
 10. ספריית מסמכים עם תגיות וקטגוריות
"""
import os
import io
import re
import json
import math
import time
import hashlib
import difflib
import sqlite3
import tempfile

import pymupdf as fitz
from i18n import T
import pdf_core
from pdf_core import has_hebrew


# =====================================================================
# 1. QR Code
# =====================================================================
def make_qr_png(data, scale=10, dark="#000000", light="#FFFFFF", error="m", border=2):
    """מחזיר PNG (bytes) של QR Code. תומך בעברית (UTF-8)."""
    import segno
    qr = segno.make(data, error=error, micro=False)
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=scale, dark=dark, light=light, border=border)
    return buf.getvalue()


def qr_payload(kind, fields):
    """בונה את תוכן ה-QR לפי סוג: טקסט/קישור, Wi-Fi, איש קשר (vCard), דוא"ל, טלפון."""
    f = {k: (v or "").strip() for k, v in fields.items()}
    if kind == "wifi":
        esc = lambda s: re.sub(r'([\\;,:"])', r"\\\1", s)
        sec = f.get("security") or "WPA"
        return f"WIFI:T:{sec};S:{esc(f.get('ssid', ''))};P:{esc(f.get('password', ''))};;"
    if kind == "vcard":
        lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{f.get('name', '')}"]
        if f.get("org"):
            lines.append(f"ORG:{f['org']}")
        if f.get("phone"):
            lines.append(f"TEL:{f['phone']}")
        if f.get("email"):
            lines.append(f"EMAIL:{f['email']}")
        lines.append("END:VCARD")
        return "\n".join(lines)
    if kind == "email":
        return f"mailto:{f.get('email', '')}"
    if kind == "phone":
        return f"tel:{f.get('phone', '')}"
    return f.get("text", "")


def embed_qr(pdf, pages, png, size_pt, position, margin=24, caption=""):
    """מטמיע QR בעמודים שנבחרו. position: tl/tr/bl/br/center או (x, y) בנקודות תצוגה."""
    pdf.checkpoint()
    for pno in pages:
        page = pdf.doc[pno]
        W, H = page.rect.width, page.rect.height
        cap_h = 14 if caption else 0
        if isinstance(position, (tuple, list)):
            x, y = position
        else:
            x = margin if position in ("tl", "bl") else (W - size_pt - margin if position in ("tr", "br") else (W - size_pt) / 2)
            y = margin if position in ("tl", "tr") else (H - size_pt - margin - cap_h if position in ("bl", "br") else (H - size_pt) / 2)
        r = fitz.Rect(x, y, x + size_pt, y + size_pt)
        page.insert_image(pdf_core.to_pdf_rect(page, r), stream=png, keep_proportion=True, rotate=page.rotation)
        if caption:
            cr = fitz.Rect(x - 30, y + size_pt + 1, x + size_pt + 30, y + size_pt + 1 + cap_h)
            pdf_core.insert_html_text(page, pdf_core.to_pdf_rect(page, cr), caption, 7, "#333333",
                                      align="center", rotate=page.rotation)


# =====================================================================
# 2. חילוץ תמונות וקישורים
# =====================================================================
def list_images(doc, min_side=16):
    """רשימת התמונות במסמך (בלי כפילויות לפי xref)."""
    seen, out = set(), []
    for pno in range(doc.page_count):
        for img in doc.get_page_images(pno, full=True):
            xref = img[0]
            if xref in seen:
                continue
            w, h = img[2], img[3]
            if min(w, h) < min_side:
                continue
            seen.add(xref)
            out.append({"xref": xref, "page": pno, "width": w, "height": h, "ext": None})
    return out


def extract_images(doc, out_dir, items=None, fmt="original", progress=None):
    """שומר תמונות לתיקייה. fmt: original / png / jpg. מחזיר רשימת קבצים."""
    os.makedirs(out_dir, exist_ok=True)
    items = items if items is not None else list_images(doc)
    files = []
    for i, it in enumerate(items):
        if progress:
            progress(i / max(1, len(items)))
        xref = it["xref"]
        try:
            info = doc.extract_image(xref)
        except Exception:
            info = None
        base = f"page{it['page'] + 1:03d}_img{xref}"
        if info and fmt == "original" and info.get("ext") and not info.get("smask"):
            path = os.path.join(out_dir, f"{base}.{info['ext']}")
            with open(path, "wb") as f:
                f.write(info["image"])
        else:
            pix = fitz.Pixmap(doc, xref)
            if info and info.get("smask"):
                try:
                    pix = fitz.Pixmap(pix, fitz.Pixmap(doc, info["smask"]))
                except Exception:
                    pass
            if pix.colorspace and pix.colorspace.n not in (1, 3):
                pix = fitz.Pixmap(fitz.csRGB, pix)
            ext = "jpg" if fmt == "jpg" else "png"
            if ext == "jpg" and pix.alpha:
                pix = fitz.Pixmap(pix, 0)
            path = os.path.join(out_dir, f"{base}.{ext}")
            pix.save(path, jpg_quality=92) if ext == "jpg" else pix.save(path)
        files.append(path)
    return files


def image_thumb_png(doc, xref, max_side=140):
    pix = fitz.Pixmap(doc, xref)
    if pix.colorspace and pix.colorspace.n not in (1, 3):
        pix = fitz.Pixmap(fitz.csRGB, pix)
    if pix.alpha:
        pix = fitz.Pixmap(pix, 0)
    f = max(pix.width, pix.height) / max_side
    if f > 1:
        pix.shrink(max(0, int(math.log2(f))))
    return pix.tobytes("png")


URL_RE = re.compile(r"""(?:https?://|www\.)[^\s<>"'()\[\]{}]+|[\w.+-]+@[\w-]+\.[\w.-]+""", re.I)


def extract_links(doc):
    """קישורים מכל המסמך: קישורים לחיצים + כתובות שכתובות בטקסט. מחזיר רשימת מילונים."""
    out, seen = [], set()
    for pno in range(doc.page_count):
        page = doc[pno]
        for l in page.get_links():
            kind = l.get("kind")
            if kind == fitz.LINK_URI and l.get("uri"):
                target, typ = l["uri"], T("קישור אינטרנט")
            elif kind == fitz.LINK_GOTO:
                target, typ = T("עמוד {n}", n=l.get("page", 0) + 1), T("קישור פנימי")
            elif kind in (fitz.LINK_GOTOR, fitz.LINK_LAUNCH):
                target, typ = l.get("file") or "", T("קובץ חיצוני")
            else:
                continue
            r = fitz.Rect(l["from"])
            anchor = page.get_textbox(r).strip().replace("\n", " ")[:80]
            key = (pno, target, round(r.x0), round(r.y0))
            if key not in seen:
                seen.add(key)
                out.append({"page": pno, "type": typ, "target": target, "text": anchor})
        text = page.get_text()
        for m in URL_RE.finditer(text):
            u = m.group(0).rstrip(".,;:!?")
            if "@" in u and not u.lower().startswith(("http", "www")):
                target, typ = "mailto:" + u, T("דוא\"ל בטקסט")
            else:
                target, typ = (u if u.lower().startswith("http") else "http://" + u), T("כתובת בטקסט")
            if not any(o["page"] == pno and o["target"].rstrip("/") == target.rstrip("/") for o in out):
                out.append({"page": pno, "type": typ, "target": target, "text": u})
    return out


def links_to_csv(links, path):
    import csv
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([T("עמוד"), T("סוג"), T("יעד"), T("טקסט")])
        for l in links:
            w.writerow([l["page"] + 1, l["type"], l["target"], l["text"]])


# =====================================================================
# 3. דחיסה
# =====================================================================
COMPRESS_PRESETS = {
    "screen": {"dpi": 96, "quality": 55, "label": "קטן מאוד – למסך ולדוא\"ל (96 DPI)"},
    "ebook": {"dpi": 150, "quality": 70, "label": "מאוזן – מומלץ (150 DPI)"},
    "print": {"dpi": 220, "quality": 82, "label": "איכות הדפסה (220 DPI)"},
    "lossless": {"dpi": None, "quality": None, "label": "ללא פגיעה באיכות (ניקוי ואופטימיזציה בלבד)"},
}


def compress_bytes(src_bytes, preset="ebook", dpi=None, quality=None, gray=False,
                   strip_meta=False, remove_annots=False, subset_fonts=True):
    """מחזיר (bytes דחוסים, גודל מקורי, גודל חדש)."""
    doc = fitz.open(stream=src_bytes, filetype="pdf")
    p = COMPRESS_PRESETS.get(preset, COMPRESS_PRESETS["ebook"])
    dpi = dpi if dpi is not None else p["dpi"]
    quality = quality if quality is not None else p["quality"]
    if dpi:
        doc.rewrite_images(dpi_threshold=int(dpi * 1.3), dpi_target=int(dpi), quality=int(quality),
                           lossy=True, lossless=True, bitonal=True, color=True, gray=True, set_to_gray=gray)
    elif gray:
        doc.rewrite_images(set_to_gray=True, lossy=False)
    if subset_fonts:
        try:
            doc.subset_fonts()
        except Exception:
            pass
    if remove_annots:
        for page in doc:
            for a in list(page.annots() or []):
                page.delete_annot(a)
    if strip_meta:
        doc.set_metadata({})
        try:
            doc.del_xml_metadata()
        except Exception:
            pass
    out = doc.tobytes(garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, clean=True, use_objstms=1)
    doc.close()
    if len(out) >= len(src_bytes):     # לעולם לא להגדיל את הקובץ
        return src_bytes, len(src_bytes), len(src_bytes)
    return out, len(src_bytes), len(out)


def human_size(n):
    """גודל קובץ קריא. מסומן כטקסט משמאל-לימין כדי שיוצג נכון גם בממשק עברי/ערבי."""
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            s = f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
            return "\u200e" + s + "\u200e"
        n /= 1024.0


def ltr(s):
    """עוטף נתיב / כתובת כך שיוצגו משמאל לימין בממשק עברי."""
    return "\u200e" + s + "\u200e"


# =====================================================================
# 4. מדידות לפי קנה מידה
# =====================================================================
UNITS = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "km": 1e6, "in": 25.4, "ft": 304.8}
PT_TO_MM = 25.4 / 72.0


class Scale:
    """קנה מידה: real_per_paper_mm = כמה מ"מ במציאות שווה מ"מ אחד על הנייר."""

    def __init__(self, ratio=1.0, unit="m"):
        self.ratio = float(ratio)     # למשל 100 עבור 1:100
        self.unit = unit if unit in UNITS else "m"

    @classmethod
    def from_calibration(cls, paper_pts, real_value, unit):
        paper_mm = paper_pts * PT_TO_MM
        real_mm = real_value * UNITS[unit]
        return cls(real_mm / paper_mm if paper_mm else 1.0, unit)

    def length(self, pts):
        return pts * PT_TO_MM * self.ratio / UNITS[self.unit]

    def area(self, pts2):
        return pts2 * (PT_TO_MM ** 2) * (self.ratio ** 2) / (UNITS[self.unit] ** 2)

    def label(self):
        r = self.ratio
        return f"1:{r:.0f}" if abs(r - round(r)) < 0.01 else f"1:{r:.2f}"

    def to_dict(self):
        return {"ratio": self.ratio, "unit": self.unit}


def polyline_length(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def polygon_area(pts):
    s = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def fmt_num(v):
    if v >= 1000:
        return f"{v:,.1f}"
    if v >= 10:
        return f"{v:.2f}"
    return f"{v:.3f}"


def add_measure_annot(pdf, pno, pts_view, kind, label, color=(0.0, 0.48, 1.0)):
    """מוסיף את המדידה כהערה קבועה במסמך (קו / מצולע + תווית)."""
    pdf.checkpoint()
    page = pdf.doc[pno]
    pts = [pdf_core.to_pdf_point(page, x, y) for x, y in pts_view]
    if kind == "area":
        a = page.add_polygon_annot(pts)
        a.set_colors(stroke=color, fill=color)
        a.set_opacity(0.35)
    elif len(pts) == 2:
        a = page.add_line_annot(pts[0], pts[1])
        a.set_colors(stroke=color)
        a.set_line_ends(fitz.PDF_ANNOT_LE_OPEN_ARROW, fitz.PDF_ANNOT_LE_OPEN_ARROW)
    else:
        a = page.add_polyline_annot(pts)
        a.set_colors(stroke=color)
    a.set_border(width=1.5)
    a.set_info(content=label, title=T("מדידה"))
    a.update()
    # תווית קריאה ליד המדידה
    xs = [p[0] for p in pts_view]
    ys = [p[1] for p in pts_view]
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    if kind != "area" and len(pts_view) >= 2:
        cx, cy = (pts_view[-2][0] + pts_view[-1][0]) / 2, (pts_view[-2][1] + pts_view[-1][1]) / 2
    w = 7 * len(label) + 16
    box = fitz.Rect(cx - w / 2, cy - 9, cx + w / 2, cy + 9)
    pr = pdf_core.to_pdf_rect(page, box)
    ft = page.add_freetext_annot(pr, label, fontsize=9, text_color=(1, 1, 1), fill_color=color,
                                 rotate=page.rotation, align=fitz.TEXT_ALIGN_CENTER)
    ft.set_info(title=T("מדידה"))
    ft.update()


# =====================================================================
# 5. השוואת גרסאות
# =====================================================================
def _page_lines(page):
    return [(l["text"], l["rect"]) for l in pdf_core.visual_lines(page) if l["text"]]


def _img_diff(p1, p2, zoom=0.75):
    """אחוז הפיקסלים השונים + מלבנים של אזורים שהשתנו (ביחידות עמוד)."""
    import numpy as np
    a = p1.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY, alpha=False)
    b = p2.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY, alpha=False)
    w, h = min(a.width, b.width), min(a.height, b.height)
    A = np.frombuffer(a.samples, np.uint8).reshape(a.height, a.stride)[:h, :w].astype(np.int16)
    B = np.frombuffer(b.samples, np.uint8).reshape(b.height, b.stride)[:h, :w].astype(np.int16)
    diff = np.abs(A - B) > 40
    pct = float(diff.mean() * 100.0)
    rects = []
    cell = 12
    gh, gw = h // cell + 1, w // cell + 1
    grid = np.zeros((gh, gw), bool)
    ys, xs = np.nonzero(diff)
    grid[ys // cell, xs // cell] = True
    seen = np.zeros_like(grid)
    for gy in range(gh):
        for gx in range(gw):
            if grid[gy, gx] and not seen[gy, gx]:
                stack = [(gy, gx)]
                seen[gy, gx] = True
                y0 = y1 = gy
                x0 = x1 = gx
                while stack:
                    cy, cx = stack.pop()
                    y0, y1, x0, x1 = min(y0, cy), max(y1, cy), min(x0, cx), max(x1, cx)
                    for ny in range(cy - 1, cy + 2):
                        for nx in range(cx - 1, cx + 2):
                            if 0 <= ny < gh and 0 <= nx < gw and grid[ny, nx] and not seen[ny, nx]:
                                seen[ny, nx] = True
                                stack.append((ny, nx))
                rects.append(fitz.Rect(x0 * cell / zoom, y0 * cell / zoom, (x1 + 1) * cell / zoom, (y1 + 1) * cell / zoom))
    return pct, rects[:200]


def compare_docs(doc_a, doc_b, progress=None, visual=True):
    """
    משווה שני מסמכים עמוד מול עמוד.
    מחזיר: {"pages": [...], "summary": {...}}
    כל עמוד: {"page", "status", "added":[(text,rect)], "removed":[(text,rect)], "visual_pct", "visual_rects"}
    """
    n = max(doc_a.page_count, doc_b.page_count)
    pages, tot_add, tot_rem, changed = [], 0, 0, 0
    for i in range(n):
        if progress:
            progress(i / max(1, n))
        if i >= doc_a.page_count:
            pages.append({"page": i, "status": "added_page", "added": [], "removed": [], "visual_pct": 100.0, "visual_rects": []})
            changed += 1
            continue
        if i >= doc_b.page_count:
            pages.append({"page": i, "status": "removed_page", "added": [], "removed": [], "visual_pct": 100.0, "visual_rects": []})
            changed += 1
            continue
        la, lb = _page_lines(doc_a[i]), _page_lines(doc_b[i])
        sm = difflib.SequenceMatcher(a=[t for t, _ in la], b=[t for t, _ in lb], autojunk=False)
        added, removed = [], []
        for op, a0, a1, b0, b1 in sm.get_opcodes():
            if op in ("replace", "delete"):
                removed += la[a0:a1]
            if op in ("replace", "insert"):
                added += lb[b0:b1]
        pct, rects = (0.0, [])
        if visual:
            pct, rects = _img_diff(doc_a[i], doc_b[i])
        st = "same" if not added and not removed and pct < 0.05 else "changed"
        if st == "changed":
            changed += 1
        tot_add += len(added)
        tot_rem += len(removed)
        pages.append({"page": i, "status": st, "added": added, "removed": removed, "visual_pct": pct, "visual_rects": rects})
    return {"pages": pages, "summary": {"pages_a": doc_a.page_count, "pages_b": doc_b.page_count,
                                         "changed_pages": changed, "added_lines": tot_add, "removed_lines": tot_rem}}


def compare_report_pdf(doc_a, doc_b, result, out_path, name_a="A", name_b="B"):
    """דו"ח השוואה: כל עמוד שהשתנה - המקור והגרסה החדשה זה לצד זה, עם סימון שינויים."""
    rep = fitz.open()
    W, H = 842, 595        # A4 לרוחב
    s = result["summary"]
    cover = rep.new_page(width=W, height=H)
    txt = (T("דו\"ח השוואת גרסאות") + "\n\n" +
           T("מקור: {a}", a=name_a) + "\n" + T("גרסה חדשה: {b}", b=name_b) + "\n\n" +
           T("עמודים שהשתנו: {n}", n=s["changed_pages"]) + "\n" +
           T("שורות שנוספו: {n}", n=s["added_lines"]) + "\n" +
           T("שורות שהוסרו: {n}", n=s["removed_lines"]) + "\n\n" +
           T("ירוק = נוסף  •  אדום = הוסר  •  כתום = שינוי חזותי"))
    pdf_core.insert_html_text(cover, fitz.Rect(60, 60, W - 60, H - 60), txt, 16, "#1D1D1F")
    for pg in result["pages"]:
        if pg["status"] == "same":
            continue
        i = pg["page"]
        page = rep.new_page(width=W, height=H)
        pdf_core.insert_html_text(page, fitz.Rect(20, 8, W - 20, 28),
                                  T("עמוד {n}", n=i + 1) + "   •   " + T("מקור") + " ↔ " + T("גרסה חדשה"),
                                  11, "#6E6E73", align="center")
        boxes = (fitz.Rect(20, 32, W / 2 - 8, H - 16), fitz.Rect(W / 2 + 8, 32, W - 20, H - 16))
        # בממשק מימין לשמאל המקור בצד ימין
        order = [(doc_a, 0, "removed"), (doc_b, 1, "added")]
        rtl = pdf_core.has_hebrew(T("מקור"))
        for src, k, key in order:
            if i >= src.page_count:
                continue
            box = boxes[(1 - k) if rtl else k]
            sp = src[i]
            page.show_pdf_page(box, src, i, keep_proportion=True)
            sc = min(box.width / sp.rect.width, box.height / sp.rect.height)
            ox = box.x0 + (box.width - sp.rect.width * sc) / 2
            oy = box.y0 + (box.height - sp.rect.height * sc) / 2
            color = (0.2, 0.75, 0.35) if key == "added" else (1.0, 0.25, 0.2)
            for _, r in pg[key]:
                rr = fitz.Rect(ox + r.x0 * sc, oy + r.y0 * sc, ox + r.x1 * sc, oy + r.y1 * sc)
                a = page.add_rect_annot(rr + (-1, -1, 1, 1))
                a.set_colors(stroke=color, fill=color)
                a.set_opacity(0.3)
                a.update()
            if k == 1 and not pg["added"] and not pg["removed"]:
                for r in pg["visual_rects"]:
                    rr = fitz.Rect(ox + r.x0 * sc, oy + r.y0 * sc, ox + r.x1 * sc, oy + r.y1 * sc)
                    a = page.add_rect_annot(rr)
                    a.set_colors(stroke=(1, 0.55, 0))
                    a.set_border(width=1.2)
                    a.update()
            page.draw_rect(box, color=(0.8, 0.8, 0.82), width=0.6)
    rep.save(out_path, garbage=3, deflate=True)
    rep.close()


# =====================================================================
# 6. חיפוש כפילויות
# =====================================================================
def _norm_text(t):
    return re.sub(r"\s+", " ", t).strip().lower()


def page_fingerprint(page):
    """(hash טקסט, ahash ויזואלי 64 ביט)"""
    txt = _norm_text(page.get_text())
    th = hashlib.sha1(txt.encode("utf-8")).hexdigest() if len(txt) > 20 else None
    pix = page.get_pixmap(matrix=fitz.Matrix(0.25, 0.25), colorspace=fitz.csGRAY, alpha=False)
    import numpy as np
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].astype(np.float32)
    h, w = a.shape
    small = a[: h - h % 8, : w - w % 8].reshape(8, (h - h % 8) // 8, 8, (w - w % 8) // 8).mean(axis=(1, 3)) if h >= 8 and w >= 8 else a
    bits = (small > small.mean()).flatten()
    ah = 0
    for bit in bits[:64]:
        ah = (ah << 1) | int(bit)
    return th, ah, len(txt)


def hamming(a, b):
    return bin(a ^ b).count("1")


def duplicate_pages(doc, threshold=4, progress=None):
    """קבוצות של עמודים כפולים בתוך מסמך אחד. מחזיר [[p1, p2, ...], ...]"""
    fps = []
    for i in range(doc.page_count):
        if progress:
            progress(i / max(1, doc.page_count))
        fps.append(page_fingerprint(doc[i]))
    groups, used = [], set()
    for i in range(len(fps)):
        if i in used:
            continue
        g = [i]
        for j in range(i + 1, len(fps)):
            if j in used:
                continue
            ti, ai, li = fps[i]
            tj, aj, lj = fps[j]
            same_text = ti is not None and ti == tj
            same_look = hamming(ai, aj) <= threshold and (ti == tj or (li < 20 and lj < 20))
            if same_text or same_look:
                g.append(j)
                used.add(j)
        if len(g) > 1:
            used.add(i)
            groups.append(g)
    return groups


def file_fingerprint(path, max_pages=40):
    with open(path, "rb") as f:
        data = f.read()
    exact = hashlib.sha1(data).hexdigest()
    try:
        doc = fitz.open(stream=data, filetype="pdf")
        if doc.needs_pass:
            return {"path": path, "exact": exact, "text": None, "shingles": set(), "pages": 0, "size": len(data)}
        text = " ".join(doc[i].get_text() for i in range(min(doc.page_count, max_pages)))
        pages = doc.page_count
        doc.close()
    except Exception:
        return {"path": path, "exact": exact, "text": None, "shingles": set(), "pages": 0, "size": len(data)}
    words = _norm_text(text).split()
    sh = {" ".join(words[i:i + 5]) for i in range(max(0, len(words) - 4))}
    th = hashlib.sha1(" ".join(words).encode("utf-8")).hexdigest() if words else None
    return {"path": path, "exact": exact, "text": th, "shingles": sh, "pages": pages, "size": len(data)}


def duplicate_files(paths, similarity=0.85, progress=None):
    """כפילויות בין מסמכים: זהים לגמרי / אותו תוכן / דומים מאוד. מחזיר [{"kind", "files", "score"}]."""
    fps = []
    for i, p in enumerate(paths):
        if progress:
            progress(i / max(1, len(paths)))
        try:
            fps.append(file_fingerprint(p))
        except OSError:
            pass
    res, used = [], set()
    by_exact = {}
    for f in fps:
        by_exact.setdefault(f["exact"], []).append(f)
    for g in by_exact.values():
        if len(g) > 1:
            res.append({"kind": "exact", "files": [x["path"] for x in g], "score": 1.0})
            used.update(x["path"] for x in g)
    # נציג אחד מכל קבוצת "זהים" ממשיך להשוואת תוכן
    reps = {}
    for f in fps:
        reps.setdefault(f["exact"], f)
    rest = list(reps.values())
    by_text = {}
    for f in rest:
        if f["text"]:
            by_text.setdefault(f["text"], []).append(f)
    for g in by_text.values():
        if len(g) > 1:
            files = []
            for x in g:
                files += [y["path"] for y in by_exact[x["exact"]]]
            res.append({"kind": "same_text", "files": files, "score": 1.0})
            used.update(files)
            used.update(x["path"] for x in g)
    # דמיון: קבצים שלא שובצו + נציג אחד מכל קבוצה שכבר נמצאה
    by_path = {f["path"]: f for f in fps}
    group_reps, seen_rep = [], set()
    for g in res:
        if not any(p in seen_rep for p in g["files"]):
            group_reps.append(by_path[g["files"][0]])
        seen_rep.update(g["files"])
    pool = [f for f in rest if f["path"] not in used] + group_reps
    pool = [f for f in pool if f["shingles"]]
    reps_set = {id(f) for f in group_reps}
    for i in range(len(pool)):
        for j in range(i + 1, len(pool)):
            if id(pool[i]) in reps_set and id(pool[j]) in reps_set:
                continue
            a, b = pool[i]["shingles"], pool[j]["shingles"]
            inter = len(a & b)
            if not inter:
                continue
            score = inter / len(a | b)
            if score >= similarity:
                res.append({"kind": "similar", "files": [pool[i]["path"], pool[j]["path"]], "score": score})
    return res


# =====================================================================
# 7. תיקון קבצים פגומים
# =====================================================================
def repair_pdf(src_path, out_path):
    """
    מנסה לשחזר PDF פגום בשלבים:
      1. פתיחה עם שחזור אוטומטי של MuPDF ושמירה נקייה (בונה מחדש את טבלת ה-xref).
      2. אם הכותרת חסרה / יש זבל בתחילת הקובץ - חיתוך עד %PDF.
      3. העתקת כל עמוד שאפשר לקרוא למסמך חדש (מדלג על עמודים הרוסים).
      4. אם גם זה נכשל - רינדור כל עמוד קריא לתמונה.
    מחזיר דו"ח: {"ok", "method", "pages_in", "pages_out", "bad_pages", "notes"}
    """
    with open(src_path, "rb") as f:
        raw = f.read()
    rep = {"ok": False, "method": "", "pages_in": 0, "pages_out": 0, "bad_pages": [], "notes": [], "size_in": len(raw)}
    candidates = [raw]
    k = raw.find(b"%PDF")
    if k > 0:
        candidates.append(raw[k:])
        rep["notes"].append(T("הוסרו {n} בתים לא תקינים מתחילת הקובץ", n=k))
    elif k < 0:
        candidates.append(b"%PDF-1.7\n" + raw)
        rep["notes"].append(T("כותרת PDF חסרה – נוספה מחדש"))
    if b"%%EOF" not in raw[-2048:]:
        rep["notes"].append(T("סוף הקובץ חסר (ייתכן שההורדה נקטעה)"))
    doc = None
    for data in candidates:
        try:
            d = fitz.open(stream=data, filetype="pdf")
            if d.page_count > 0:
                doc = d
                break
        except Exception as e:  # noqa
            rep["notes"].append(f"{type(e).__name__}: {e}"[:160])
    if doc is None:
        rep["notes"].append(T("לא ניתן לקרוא אף עמוד מהקובץ"))
        return rep
    if doc.needs_pass:
        rep["notes"].append(T("הקובץ מוגן בסיסמה – פתחו אותו בתוכנה ושמרו מחדש"))
        return rep
    rep["pages_in"] = doc.page_count
    try:
        if getattr(doc, "is_repaired", False):
            rep["notes"].append(T("מבנה הקובץ (טבלת xref) נבנה מחדש"))
    except Exception:
        pass
    new = fitz.open()
    for i in range(doc.page_count):
        try:
            doc[i].get_text()          # בדיקת קריאות
            new.insert_pdf(doc, from_page=i, to_page=i)
        except Exception:
            rep["bad_pages"].append(i)
    rep["method"] = T("שחזור מבנה והעתקת עמודים")
    if new.page_count == 0:
        for i in range(doc.page_count):
            try:
                pix = doc[i].get_pixmap(dpi=150)
                p = new.new_page(width=pix.width * 72 / 150, height=pix.height * 72 / 150)
                p.insert_image(p.rect, pixmap=pix)
            except Exception:
                pass
        rep["method"] = T("שחזור כתמונות")
    if new.page_count == 0:
        rep["notes"].append(T("לא ניתן לקרוא אף עמוד מהקובץ"))
        return rep
    try:
        toc = doc.get_toc(simple=False)
        if toc:
            new.set_toc([t for t in toc if 0 < t[2] <= new.page_count])
    except Exception:
        pass
    try:
        new.set_metadata(doc.metadata or {})
    except Exception:
        pass
    new.save(out_path, garbage=4, deflate=True, clean=True)
    rep["pages_out"] = new.page_count
    rep["ok"] = True
    rep["size_out"] = os.path.getsize(out_path)
    new.close()
    doc.close()
    return rep


# =====================================================================
# 8. סריקה ממדפסת / סורק (Windows Image Acquisition)
# =====================================================================
WIA_DPI = {"draft": 150, "standard": 200, "high": 300}


def scanners_available():
    """רשימת סורקים מחוברים (Windows בלבד). מחזיר [(id, name)] או None אם WIA לא זמין."""
    try:
        import win32com.client
    except ImportError:
        return None
    try:
        mgr = win32com.client.Dispatch("WIA.DeviceManager")
        out = []
        for i in range(1, mgr.DeviceInfos.Count + 1):
            info = mgr.DeviceInfos.Item(i)
            if info.Type == 1:       # Scanner
                out.append((info.DeviceID, info.Properties("Name").Value))
        return out
    except Exception:
        return []


def _wia_scan_powershell(color="color"):
    """גיבוי כשאין pywin32: מפעיל את חלון הסריקה של Windows דרך PowerShell."""
    import subprocess
    path = os.path.join(tempfile.gettempdir(), f"pdfhe_scan_{int(time.time() * 1000)}.png")
    intent = {"color": 1, "gray": 2, "bw": 4}.get(color, 1)
    ps = ("$ErrorActionPreference='Stop';"
          "$d=New-Object -ComObject WIA.CommonDialog;"
          f"$i=$d.ShowAcquireImage(1,{intent},0,'{{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}}',$false,$true,$false);"
          f"if($i -eq $null){{exit 2}};$i.SaveFile('{path}')")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    r = subprocess.run(["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       capture_output=True, text=True, creationflags=flags)
    if r.returncode == 2 or not os.path.exists(path):
        if r.returncode not in (0, 2) and r.stderr.strip():
            raise RuntimeError(T("לא נמצא סורק מחובר") + "\n" + r.stderr.strip()[:300])
        return None
    return path


def wia_scan(device_id=None, dpi=200, color="color", show_ui=True):
    """סורק עמוד אחד. מחזיר נתיב לקובץ תמונה זמני, או None אם בוטל."""
    try:
        import win32com.client
    except ImportError:
        return _wia_scan_powershell(color)
    dlg = win32com.client.Dispatch("WIA.CommonDialog")
    if show_ui and not device_id:
        img = dlg.ShowAcquireImage(1, {"color": 1, "gray": 2, "bw": 4}.get(color, 1), 0,
                                   "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}", False, True, False)
    else:
        mgr = win32com.client.Dispatch("WIA.DeviceManager")
        dev = None
        for i in range(1, mgr.DeviceInfos.Count + 1):
            info = mgr.DeviceInfos.Item(i)
            if info.Type == 1 and (device_id is None or info.DeviceID == device_id):
                dev = info.Connect()
                break
        if dev is None:
            raise RuntimeError(T("לא נמצא סורק מחובר"))
        item = dev.Items(1)
        for pid, val in ((6147, dpi), (6148, dpi), (6146, {"color": 1, "gray": 2, "bw": 4}.get(color, 1))):
            try:
                item.Properties(str(pid)).Value = val
            except Exception:
                try:
                    for k in range(1, item.Properties.Count + 1):
                        if item.Properties.Item(k).PropertyID == pid:
                            item.Properties.Item(k).Value = val
                except Exception:
                    pass
        img = dlg.ShowTransfer(item, "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}", True)
    if img is None:
        return None
    path = os.path.join(tempfile.gettempdir(), f"pdfhe_scan_{int(time.time() * 1000)}.png")
    if os.path.exists(path):
        os.remove(path)
    img.SaveFile(path)
    return path


def images_to_pdf(image_paths, page_size="auto", dpi=200, auto_crop=False):
    """ממיר תמונות (סריקות / צילומים) למסמך PDF. page_size: auto / a4 / letter."""
    doc = fitz.open()
    sizes = {"a4": (595, 842), "letter": (612, 792)}
    for p in image_paths:
        img = fitz.open(p)
        rect = img[0].rect
        pdfbytes = img.convert_to_pdf()
        img.close()
        src = fitz.open("pdf", pdfbytes)
        if page_size in sizes:
            w, h = sizes[page_size]
            if rect.width > rect.height:
                w, h = h, w
            page = doc.new_page(width=w, height=h)
            page.show_pdf_page(page.rect + (12, 12, -12, -12), src, 0, keep_proportion=True)
        else:
            sc = 72.0 / dpi if max(rect.width, rect.height) > 2000 else 1.0
            page = doc.new_page(width=rect.width * sc, height=rect.height * sc)
            page.show_pdf_page(page.rect, src, 0)
        src.close()
    return doc


# =====================================================================
# 9. תוכן עניינים מקושר
# =====================================================================
def detect_headings(doc, max_levels=3, min_ratio=1.15, max_len=120):
    """
    מזהה כותרות לפי גודל גופן/הדגשה יחסית לטקסט הרגיל במסמך.
    מחזיר [{"level", "title", "page", "y"}] - מוכן לתוכן עניינים / סימניות.
    """
    sizes = {}
    lines = []
    for pno in range(doc.page_count):
        for l in pdf_core.visual_lines(doc[pno]):
            spans = l["spans"]
            text = l["text"]
            if not text:
                continue
            sz = round(max(s["size"] for s in spans), 1)
            bold = any(s["flags"] & 16 or "bold" in s["font"].lower() for s in spans)
            sizes[sz] = sizes.get(sz, 0) + len(text)
            lines.append((pno, l["rect"].y0, text, sz, bold))
    if not lines:
        return []
    body = max(sizes.items(), key=lambda kv: kv[1])[0]
    head_sizes = sorted({sz for (_, _, t, sz, b) in lines if sz >= body * min_ratio}, reverse=True)[:max_levels]
    if not head_sizes:      # אין גדלים שונים - נשתמש בשורות מודגשות קצרות
        head_sizes = []
    level_of = {sz: i + 1 for i, sz in enumerate(head_sizes)}
    out, last = [], None
    # כותרות שחוזרות כמעט בכל עמוד (כותרת עליונה/תחתונה) - מסוננות
    counts = {}
    for (_, _, t, sz, b) in lines:
        counts[t] = counts.get(t, 0) + 1
    repeat_limit = max(3, doc.page_count * 0.5)
    for (pno, y, t, sz, b) in lines:
        if len(t) > max_len or len(t) < 2 or counts[t] >= repeat_limit and doc.page_count > 2:
            continue
        if re.fullmatch(r"[\d\W]+", t):
            continue
        lvl = level_of.get(sz)
        if lvl is None and not head_sizes and b and len(t) < 70:
            lvl = 1
        if lvl is None:
            continue
        # איחוד כותרת שנשברה לשתי שורות
        if last and last["page"] == pno and last["level"] == lvl and abs(y - last["_y2"]) < sz * 1.6:
            last["title"] += " " + t
            last["_y2"] = y
            continue
        last = {"level": lvl, "title": t, "page": pno, "y": max(0.0, y - 4), "_y2": y}
        out.append(last)
    for o in out:
        o.pop("_y2", None)
    # רמות רציפות (1, 2, 3 בלי דילוג)
    prev = 0
    for o in out:
        o["level"] = max(1, min(o["level"], prev + 1))
        prev = o["level"]
    return out


def build_toc_pages(doc, entries, title=None, insert_at=0, add_bookmarks=True):
    """
    יוצר עמודי "תוכן עניינים" עם קישורים לחיצים, מכניס אותם למסמך ומעדכן את מספרי העמודים.
    entries: [{"level", "title", "page", "y"}] (מספרי עמוד לפני ההכנסה).
    מחזיר את מספר העמודים שנוספו.
    """
    title = title or T("תוכן עניינים")
    ref = doc[0].rect if doc.page_count else fitz.Rect(0, 0, 595, 842)
    W, H = ref.width, ref.height
    rtl = has_hebrew(title) or any(has_hebrew(e["title"]) for e in entries[:10])
    top, bottom, left, right = 90, H - 60, 60, W - 60
    line_h = {1: 22, 2: 19, 3: 17}
    per_page, y, n_pages = [], top, 1
    for e in entries:          # חישוב כמה עמודים צריך
        lh = line_h.get(e["level"], 17)
        if y + lh > bottom:
            n_pages += 1
            y = 60
        per_page.append(n_pages - 1)
        y += lh
    for k in range(n_pages):
        doc.new_page(pno=insert_at + k, width=W, height=H)
    shift = n_pages
    y = top
    pdf_core.insert_html_text(doc[insert_at], fitz.Rect(left, 40, right, 76), title, 22, "#1D1D1F", bold=True)
    cur = 0
    for e, pidx in zip(entries, per_page):
        if pidx != cur:
            cur = pidx
            y = 60
        page = doc[insert_at + pidx]
        lvl = e["level"]
        lh = line_h.get(lvl, 17)
        indent = (lvl - 1) * 18
        size = {1: 12.5, 2: 11, 3: 10}.get(lvl, 10)
        target = e["page"] + (shift if e["page"] >= insert_at else 0)
        num = str(target + 1)
        num_w = 34
        if rtl:
            text_rect = fitz.Rect(left + num_w, y, right - indent, y + lh)
            num_rect = fitz.Rect(left, y, left + num_w, y + lh)
        else:
            text_rect = fitz.Rect(left + indent, y, right - num_w, y + lh)
            num_rect = fitz.Rect(right - num_w, y, right, y + lh)
        pdf_core.insert_html_text(page, text_rect, e["title"], size, "#1D1D1F", bold=(lvl == 1))
        pdf_core.insert_html_text(page, num_rect, num, size, "#6E6E73", align="left" if rtl else "right")
        # קו מנוקד בין הכותרת למספר
        tw = min(text_rect.width - 10, size * 0.55 * len(e["title"]) + 6)
        if rtl:
            x0, x1 = num_rect.x1 + 4, text_rect.x1 - tw - 6
        else:
            x0, x1 = text_rect.x0 + tw + 6, num_rect.x0 - 4
        if x1 - x0 > 12:
            page.draw_line((x0, y + lh - 6), (x1, y + lh - 6), color=(0.75, 0.75, 0.78), width=0.6, dashes="[1 2.5] 0")
        dest = {"kind": fitz.LINK_GOTO, "page": target, "to": fitz.Point(0, e.get("y") or 0), "zoom": 0,
                "from": fitz.Rect(left, y, right, y + lh)}
        page.insert_link(dest)
        y += lh
    if add_bookmarks:
        items = [{"level": 1, "title": title, "page": insert_at, "y": None}]
        for e in entries:
            items.append({"level": e["level"], "title": e["title"],
                          "page": e["page"] + (shift if e["page"] >= insert_at else 0), "y": e.get("y")})
        doc.set_toc(pdf_core.bookmarks_to_toc(items, doc.page_count))
    return n_pages


# =====================================================================
# 10. ספריית מסמכים - תגיות וקטגוריות (SQLite מקומי)
# =====================================================================
class Library:
    def __init__(self, db_path):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db = sqlite3.connect(db_path)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS docs(
            id INTEGER PRIMARY KEY, path TEXT UNIQUE, title TEXT, category TEXT DEFAULT '',
            pages INTEGER DEFAULT 0, size INTEGER DEFAULT 0, added REAL, modified REAL,
            notes TEXT DEFAULT '', favorite INTEGER DEFAULT 0, text TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS tags(doc_id INTEGER REFERENCES docs(id) ON DELETE CASCADE, tag TEXT,
            PRIMARY KEY(doc_id, tag));
        CREATE INDEX IF NOT EXISTS ix_tag ON tags(tag);
        """)
        self.db.commit()

    def close(self):
        self.db.close()

    @staticmethod
    def _read_info(path):
        info = {"title": os.path.splitext(os.path.basename(path))[0], "pages": 0, "text": "",
                "size": os.path.getsize(path), "modified": os.path.getmtime(path)}
        try:
            d = fitz.open(path)
            if not d.needs_pass:
                info["pages"] = d.page_count
                t = (d.metadata or {}).get("title") or ""
                if t.strip() and len(t) < 120:
                    info["title"] = t.strip()
                info["text"] = " ".join(d[i].get_text() for i in range(min(d.page_count, 5)))[:20000]
            d.close()
        except Exception:
            pass
        return info

    def add(self, path, category="", tags=()):
        path = os.path.abspath(path)
        info = self._read_info(path)
        cur = self.db.execute("SELECT id FROM docs WHERE path=?", (path,)).fetchone()
        if cur:
            self.db.execute("UPDATE docs SET pages=?, size=?, modified=?, text=? WHERE id=?",
                            (info["pages"], info["size"], info["modified"], info["text"], cur[0]))
            doc_id = cur[0]
        else:
            c = self.db.execute("INSERT INTO docs(path,title,category,pages,size,added,modified,text) VALUES(?,?,?,?,?,?,?,?)",
                                (path, info["title"], category, info["pages"], info["size"], time.time(),
                                 info["modified"], info["text"]))
            doc_id = c.lastrowid
        for t in tags:
            t = t.strip()
            if t:
                self.db.execute("INSERT OR IGNORE INTO tags VALUES(?,?)", (doc_id, t))
        self.db.commit()
        return doc_id

    def add_folder(self, folder, category="", recursive=True, progress=None):
        files = []
        for root, _, names in os.walk(folder):
            files += [os.path.join(root, n) for n in names if n.lower().endswith(".pdf")]
            if not recursive:
                break
        for i, f in enumerate(files):
            if progress:
                progress(i / max(1, len(files)))
            try:
                self.add(f, category)
            except OSError:
                pass
        return len(files)

    def remove(self, doc_id):
        self.db.execute("DELETE FROM docs WHERE id=?", (doc_id,))
        self.db.commit()

    def update(self, doc_id, **fields):
        allowed = {k: v for k, v in fields.items() if k in ("title", "category", "notes", "favorite")}
        if allowed:
            sets = ", ".join(f"{k}=?" for k in allowed)
            self.db.execute(f"UPDATE docs SET {sets} WHERE id=?", (*allowed.values(), doc_id))
            self.db.commit()

    def set_tags(self, doc_id, tags):
        self.db.execute("DELETE FROM tags WHERE doc_id=?", (doc_id,))
        for t in {t.strip() for t in tags if t.strip()}:
            self.db.execute("INSERT INTO tags VALUES(?,?)", (doc_id, t))
        self.db.commit()

    def tags_of(self, doc_id):
        return [r[0] for r in self.db.execute("SELECT tag FROM tags WHERE doc_id=? ORDER BY tag", (doc_id,))]

    def all_tags(self):
        return self.db.execute("SELECT tag, COUNT(*) FROM tags GROUP BY tag ORDER BY tag").fetchall()

    def categories(self):
        return self.db.execute("SELECT category, COUNT(*) FROM docs WHERE category<>'' GROUP BY category ORDER BY category").fetchall()

    def query(self, text="", category=None, tags=(), favorites=False, missing=False):
        sql = "SELECT id,path,title,category,pages,size,added,modified,notes,favorite FROM docs WHERE 1=1"
        args = []
        if text:
            like = f"%{text}%"
            sql += " AND (title LIKE ? OR path LIKE ? OR notes LIKE ? OR text LIKE ? OR id IN (SELECT doc_id FROM tags WHERE tag LIKE ?))"
            args += [like] * 5
        if category:
            sql += " AND category=?"
            args.append(category)
        for t in tags:
            sql += " AND id IN (SELECT doc_id FROM tags WHERE tag=?)"
            args.append(t)
        if favorites:
            sql += " AND favorite=1"
        sql += " ORDER BY favorite DESC, modified DESC"
        cols = ("id", "path", "title", "category", "pages", "size", "added", "modified", "notes", "favorite")
        rows = [dict(zip(cols, r)) for r in self.db.execute(sql, args)]
        for r in rows:
            r["tags"] = self.tags_of(r["id"])
            r["exists"] = os.path.exists(r["path"])
        if missing:
            rows = [r for r in rows if not r["exists"]]
        return rows

    def export_json(self, path):
        data = self.query()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
