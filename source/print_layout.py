"""Page selection, physical sheet order and vector PDF imposition. Units are PDF points."""
import re
from dataclasses import dataclass
from contextlib import nullcontext
from itertools import islice

import pymupdf as fitz
from pdf_core import insert_html_text
import i18n

MM = 72 / 25.4
PAPERS = {"A4": (210, 297), "A3": (297, 420), "A5": (148, 210), "Letter": (215.9, 279.4)}


def tr(he, en):
    if i18n.lang() == "he":
        return he
    from i18n_table import PRINT_TR
    row = PRINT_TR.get(he)
    return row[("en", "ru", "ar", "zh").index(i18n.lang())] if row else en


def selected_indices(count, expr="", parity="all", reverse=False):
    if not expr.strip():
        numbers = list(range(1, count + 1))
    else:
        numbers = []
        for part in expr.replace("–", "-").replace("،", ",").split(","):
            match = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", part)
            if not match:
                raise ValueError(tr("טווח לא תקין. לדוגמה 1-5, 8, 12-15", "Use ranges such as 1-5, 8, 12-15."))
            first = int(match[1])
            last = int(match[2] or first)
            if not (1 <= first <= last <= count):
                raise ValueError(tr("טווח העמודים מחוץ למסמך", "Page range is outside the document."))
            if len(numbers) + last - first + 1 > 200000:
                raise ValueError(tr("נבחרו יותר מדי עמודים", "Too many pages selected."))
            numbers.extend(range(first, last+1))
    out = [n - 1 for n in numbers if parity == "all" or n % 2 == int(parity == "odd")]
    if not out:
        raise ValueError(tr("לא נבחרו עמודים", "No pages selected."))
    return out[::-1] if reverse else out


def hebrew_number(n):
    if n <= 0:
        return str(n)
    if n >= 1000:
        units = n % 1000
        return hebrew_number(n // 1000).rstrip("׳") + "׳" + (hebrew_number(units) if units else "")
    letters = "ת" * (n // 400)
    n %= 400
    letters += " קרש"[n // 100].strip()
    n %= 100
    if n in (15, 16):
        letters += "טו" if n == 15 else "טז"
    else:
        letters += " יכלמנסעפצ"[n // 10].strip() + " אבגדהוזחט"[n % 10].strip()
    return letters + "׳" if len(letters) == 1 else letters[:-1] + "״" + letters[-1]


@dataclass(frozen=True)
class Side:
    # In physical left-to-right order. None denotes an intentional blank, -1 a cover.
    pages: tuple
    cols: int = 1
    rows: int = 1
    section: int = 0
    sheet: int = 0
    back: bool = False
    tile: tuple = ()


def booklet(pages, right=True, section_size=0, cover=False):
    stream = ([-1] if cover else []) + list(pages)
    step = section_size or len(stream)
    if not step or step < 0 or (section_size and section_size % 4):
        raise ValueError("Invalid booklet group")
    for start in range(0, len(stream), step):
        group = stream[start:start + step]
        group.extend([None] * (-len(group) % 4))
        for sheet in range(len(group) // 4):
            a, b = 2*sheet, len(group) - 1 - 2*sheet
            for back, pair in enumerate(((group[a], group[b]), (group[b-1], group[a+1]))):
                yield Side(pair if right else pair[::-1], 2, 1, start//step+1, sheet+1, bool(back))


def plan(pages, o):
    mode = o["mode"]
    right = o.get("right", True)
    if mode == "book":
        result = list(booklet(pages, right, o.get("section", 0), bool(o.get("cover"))))
    elif mode == "poster":
        n = o["tiles"]
        result = [Side((p,), tile=(x, y, n)) for p in pages for y in range(n) for x in range(n)]
    elif mode == "double":
        result = [Side((p, p), 2, 1) for p in pages]
    elif mode == "multi":
        cols, rows = {2:(2,1), 4:(2,2), 6:(3,2), 9:(3,3), 16:(4,4)}[o["nup"]]
        if not o.get("landscape") and rows < cols:
            rows, cols = cols, rows
        result = []
        it = iter(pages)
        while block := list(islice(it, cols*rows)):
            block.extend([None] * (cols*rows - len(block)))
            if right:
                block = [p for i in range(0, len(block), cols) for p in block[i:i+cols][::-1]]
            result.append(Side(tuple(block), cols, rows))
    else:
        result = [Side((p,)) for p in pages]
    turn = o.get("turn", "all")
    if turn == "front":
        result = result[::2]
    elif turn in ("back", "back_rev"):
        result = result[1::2]
        if turn == "back_rev":
            result.reverse()
    if not result:
        raise ValueError(tr("אין צדדים להדפסה בבחירה זו", "No sides to print with this selection."))
    return result


def sheet_size(o):
    w, h = (n*MM for n in PAPERS[o["paper"]])
    return (h, w) if o["landscape"] else (w, h)


def _label(page, box, text, size, color="#2c3541", opacity=1):
    if text:
        if opacity < 1:
            import html
            from pdf_core import has_hebrew
            direction = "rtl" if has_hebrew(text) else "ltr"
            page.insert_htmlbox(box, f'<div dir="{direction}" style="text-align:center;font-size:{size}pt;color:{color}">{html.escape(text)}</div>',
                                opacity=opacity)
        else:
            insert_html_text(page, box, text, size=size, color=color, align="center")


def _source_copy(doc, index, annotations):
    # Never bake, change rotation, or recolor the user's live document.
    copy = fitz.open()
    copy.insert_pdf(doc, from_page=index, to_page=index, links=False, annots=annotations, widgets=True)
    copy.bake(annots=annotations, widgets=True)
    if copy[0].rotation:
        copy[0].remove_rotation()
    return copy


def _place(dest, box, doc, index, side, o):
    # Reuse original PDF resources for plain pages, especially long books.
    orig = doc[index]
    transform = (orig.rotation or orig.first_widget is not None or
                 (o["annotations"] and orig.first_annot is not None))
    ctx = _source_copy(doc, index, o["annotations"]) if transform else nullcontext(doc)
    number = 0 if transform else index
    with ctx as source:
        src = source[number].rect
        if o.get("crop"):
            x0, y0, x1, y1 = o["crop"]
            src = fitz.Rect(src.width*x0, src.height*y0, src.width*x1, src.height*y1)
        if side.tile:
            x, y, n = side.tile
            w, h = src.width/n, src.height/n
            src = fitz.Rect(src.x0+x*w, src.y0+y*h, src.x0+(x+1)*w, src.y0+(y+1)*h)
        fit = min(box.width / src.width, box.height / src.height)
        scale = fit if o["scale"] == "fit" or side.tile else (1 if o["scale"] == "actual" else o["percent"]/100)
        width, height = src.width * scale, src.height * scale
        target = fitz.Rect(box.x0+(box.width-width)/2, box.y0+(box.height-height)/2,
                           box.x0+(box.width+width)/2, box.y0+(box.height+height)/2)
        clipped = target & box
        clip = fitz.Rect(src.x0+(clipped.x0-target.x0)/scale, src.y0+(clipped.y0-target.y0)/scale,
                         src.x1-(target.x1-clipped.x1)/scale, src.y1-(target.y1-clipped.y1)/scale)
        if source[number].get_contents():
            if o.get("crop"):
                # A PDF clipping path alone leaves the rest of the original content
                # recoverable. Embed only pixels from the area the user selected.
                scale_px = min(300/72 * scale, 5200 / max(clip.width, clip.height))
                pix = source[number].get_pixmap(matrix=fitz.Matrix(scale_px, scale_px), clip=clip, alpha=False, annots=o["annotations"])
                dest.insert_image(clipped, pixmap=pix, keep_proportion=False)
            else:
                dest.show_pdf_page(clipped, source, number, clip=clip)
        return scale > fit + 1e-4


def compose(out, sources, side, o):
    """Append a single side. Return whether the requested scale clipped any artwork."""
    w, h = sheet_size(o)
    left, top, right, bottom = (v*MM for v in o["margins"])
    gap = o["gutter"]*MM if side.section else 0
    cells = fitz.Rect(left, top, w-right, h-bottom)
    if min(cells.width, cells.height) < 40:
        raise ValueError(tr("השוליים גדולים מדי", "Margins are too large."))
    # Keep the physical fold in the middle even for asymmetric outside margins.
    split = bool(side.section) or o["mode"] == "double"
    cw, ch = cells.width/side.cols, cells.height/side.rows
    if split and w/2 - max(left,right) - gap < 30:
        raise ValueError(tr("אין מספיק מקום בין השוליים לקיפול", "Insufficient room between margins and fold."))
    if min(cw-gap, ch) < 30:
        raise ValueError(tr("הקטן את השוליים או את מרווח הכריכה", "Reduce margins or binding space."))
    page = out.new_page(width=w, height=h)
    clipped = False
    for pos, index in enumerate(side.pages):
        if index is None:
            continue
        col, row = pos % side.cols, pos // side.cols
        x, y = left+cw*col, top+ch*row
        box = fitz.Rect(x+(gap if col else 0), y, x+cw-(0 if col else gap), y+ch)
        if split:
            box.x0, box.x1 = (w/2 + gap, w-right) if col else (left, w/2 - gap)
        if index == -1:
            _label(page, fitz.Rect(box.x0+5, box.y0+ch*.32, box.x1-5, box.y1-10),
                   o["cover"], min(32, cw*.095))
            continue
        if o["numbers"] != "none":
            label = hebrew_number(index+1) if o["numbers"] == "he" else str(index+1)
            foot = min(20, ch*.15)
            _label(page, fitz.Rect(box.x0, box.y1-foot, box.x1, box.y1), label, min(11, foot*.65))
            box.y1 -= foot
        doc, pno = sources[index]
        clipped |= _place(page, box, doc, pno, side, o)
        if o["watermark"]:
            _label(page, fitz.Rect(box.x0, box.y0+box.height*.43, box.x1, box.y1),
                   o["watermark"], min(42, box.width*.105), "#495d79", .25)
    if split and o.get("marks"):
        for y1, y2 in ((1,min(12,top)), (h-1, h-min(12,bottom))):
            page.draw_line((w/2,y1), (w/2,y2), width=.5, color=(.4,)*3)
    if side.tile and o.get("marks"):
        page.draw_rect(cells, color=(.5,)*3, width=.4, dashes="[3 3] 0")
    if o["ink"]:
        page.draw_rect(page.rect, color=None, fill=(1,1,1), fill_opacity=.22)
    if o["gray"]:
        page.recolor(components=1)
    return clipped


def test_sheet(right):
    doc = fitz.open()
    for n in range(1, 5):
        p = doc.new_page(width=420, height=595)
        p.draw_polyline([(180,95), (210,50), (240,95)], color=(.1,.35,.65), width=5)
        p.draw_line((210,50), (210,150), color=(.1,.35,.65), width=5)
        _label(p, fitz.Rect(20,170,400,235), tr("למעלה", "Top"), 26)
        _label(p, fitz.Rect(20,240,400,410), str(n), 110)
        _label(p, fitz.Rect(20,430,400,510), tr("כריכה מימין", "Right binding") if right else tr("כריכה משמאל", "Left binding"), 24)
    return doc
