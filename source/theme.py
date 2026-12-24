# -*- coding: utf-8 -*-
"""
theme.py - עיצוב בהשראת macOS / Apple
* צבעי מערכת של Apple, פינות מעוגלות, צללים עדינים
* אייקונים קוויים דקים בסגנון SF Symbols (SVG מובנה)
* מצב בהיר / כהה / אוטומטי, גופן מתאים לכל שפה
"""
from PySide6.QtCore import Qt, QByteArray, QRectF
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont, QFontDatabase, QPalette, QGuiApplication
from PySide6.QtSvg import QSvgRenderer

LIGHT = {
    "name": "light",
    "window": "#F5F5F7", "toolbar": "#FBFBFD", "sidebar": "#EFEFF2", "surface": "#FFFFFF",
    "canvas": "#E8E8ED", "text": "#1D1D1F", "text2": "#6E6E73", "text3": "#AEAEB2",
    "separator": "#D2D2D7", "hover": "rgba(0,0,0,0.06)", "pressed": "rgba(0,0,0,0.10)",
    "accent": "#007AFF", "accent_hover": "#0A84FF", "accent_soft": "rgba(0,122,255,0.14)",
    "danger": "#FF3B30", "success": "#34C759", "shadow": QColor(0, 0, 0, 55), "icon": "#3A3A3C",
    "light_off": "#DCDCDC",
}
DARK = {
    "name": "dark",
    "window": "#1C1C1E", "toolbar": "#242426", "sidebar": "#1F1F21", "surface": "#2C2C2E",
    "canvas": "#141416", "text": "#F5F5F7", "text2": "#AEAEB2", "text3": "#636366",
    "separator": "#3A3A3C", "hover": "rgba(255,255,255,0.08)", "pressed": "rgba(255,255,255,0.14)",
    "accent": "#0A84FF", "accent_hover": "#409CFF", "accent_soft": "rgba(10,132,255,0.24)",
    "danger": "#FF453A", "success": "#30D158", "shadow": QColor(0, 0, 0, 160), "icon": "#E5E5EA",
    "light_off": "#4A4A4D",
}


def system_is_dark():
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return False


def resolve(appearance):
    if appearance == "dark":
        return DARK
    if appearance == "light":
        return LIGHT
    return DARK if system_is_dark() else LIGHT


def pick_font_family(lang="he"):
    fams = set(QFontDatabase.families())
    if lang == "zh":
        order = ("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Noto Sans SC",
                 "Source Han Sans SC", "SimHei")
    elif lang == "ar":
        order = ("Segoe UI Variable Text", "Segoe UI", "SF Arabic", "Noto Sans Arabic", "Tahoma", "DejaVu Sans", "Arial")
    else:
        order = ("SF Pro Text", "SF Pro Display", "Segoe UI Variable Text", "Segoe UI Variable Display",
                 "Segoe UI", "Inter", "Helvetica Neue", "Arial")
    for f in order:
        if f in fams:
            return f
    return QFont().defaultFamily()


_P = 'fill="none" stroke="{c}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"'
ICONS = {
    "signature": f'<path {_P} d="M3 18c3-2 9-10 7-14-2-4-6 8-4 12 1 3 4-2 5-3l1 3c2-4 4 0 8-3M3 21h18"/>',
    "print": f'<path {_P} d="M6 9V3h12v6M6 17H4V9h16v8h-2M6 14h12v7H6zM17 12h1"/>',
    "update": f'<path {_P} d="M20 11a8 8 0 1 0-2.3 6.6M20 5v6h-6M4 13a8 8 0 0 0 13.7 5.6"/>',
    "open": f'<path {_P} d="M3 7.5V18a1.5 1.5 0 0 0 1.5 1.5h15A1.5 1.5 0 0 0 21 18V9.5A1.5 1.5 0 0 0 19.5 8h-7.6l-1.8-2.3A1.5 1.5 0 0 0 8.9 5H4.5A1.5 1.5 0 0 0 3 6.5z"/>',
    "cloud": f'<path {_P} d="M7 18.5h10.5a4 4 0 0 0 .6-7.95A6 6 0 0 0 6.6 9.1 4.7 4.7 0 0 0 7 18.5z"/>',
    "save": f'<path {_P} d="M12 4v11"/><path {_P} d="m7.5 10.5 4.5 4.5 4.5-4.5"/><path {_P} d="M4.5 15.5v2.5a1.5 1.5 0 0 0 1.5 1.5h12a1.5 1.5 0 0 0 1.5-1.5v-2.5"/>',
    "word": f'<rect {_P} x="4.5" y="3" width="15" height="18" rx="2.5"/><path {_P} d="m8 9 1.6 6.5L12 10l2.4 5.5L16 9"/>',
    "undo": f'<path {_P} d="M9 14 4.5 9.5 9 5"/><path {_P} d="M4.5 9.5H15a4.5 4.5 0 0 1 0 9h-3"/>',
    "redo": f'<path {_P} d="m15 14 4.5-4.5L15 5"/><path {_P} d="M19.5 9.5H9a4.5 4.5 0 0 0 0 9h3"/>',
    "edit": f'<path {_P} d="M4 20h4.5L19.3 9.2a2 2 0 0 0 0-2.8l-1.7-1.7a2 2 0 0 0-2.8 0L4 15.5z"/><path {_P} d="m13.5 6 4.5 4.5"/>',
    "text": f'<path {_P} d="M5 6.5V5h14v1.5"/><path {_P} d="M12 5v14"/><path {_P} d="M9.5 19h5"/>',
    "highlight": f'<path {_P} d="m9 11-5 5v3.5h5l5-5"/><path {_P} d="m20 7.5-5.5 7.5-5.5-5.5L16.5 4a2.1 2.1 0 0 1 3 0l.5.5a2.1 2.1 0 0 1 0 3z"/>',
    "rect": f'<rect {_P} x="4" y="5.5" width="16" height="13" rx="3"/>',
    "erase": f'<path {_P} d="m7 21-3.3-3.3a1.5 1.5 0 0 1 0-2.1L14.4 5a1.5 1.5 0 0 1 2.1 0l4.3 4.3a1.5 1.5 0 0 1 0 2.1L11.2 21"/><path {_P} d="M21 21H7"/><path {_P} d="m8.5 11 6.5 6.5"/>',
    "note": f'<path {_P} d="M20 12.5V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h6.5z"/><path {_P} d="M20 12.5h-5.5a2 2 0 0 0-2 2V20"/>',
    "image": f'<rect {_P} x="3.5" y="4.5" width="17" height="15" rx="2.5"/><circle {_P} cx="9" cy="9.5" r="1.6"/><path {_P} d="m20.5 15-4.5-4.5-9 9"/>',
    "search": f'<circle {_P} cx="10.5" cy="10.5" r="6"/><path {_P} d="m20 20-5.2-5.2"/>',
    "zoom_in": f'<circle {_P} cx="10.5" cy="10.5" r="6"/><path {_P} d="m20 20-5.2-5.2M10.5 8v5M8 10.5h5"/>',
    "zoom_out": f'<circle {_P} cx="10.5" cy="10.5" r="6"/><path {_P} d="m20 20-5.2-5.2M8 10.5h5"/>',
    "sidebar": f'<rect {_P} x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path {_P} d="M14.5 4.5v15"/>',
    "bookmark_add": f'<path {_P} d="M6.5 4.5A1.5 1.5 0 0 1 8 3h8a1.5 1.5 0 0 1 1.5 1.5V21L12 17l-5.5 4z"/><path {_P} d="M12 7.5v5M9.5 10h5"/>',
    "child": f'<path {_P} d="M6 4v9a2 2 0 0 0 2 2h10"/><path {_P} d="m15 12 3 3-3 3"/>',
    "trash": f'<path {_P} d="M4.5 6.5h15"/><path {_P} d="M9.5 6.5V4.5h5v2"/><path {_P} d="M6.5 6.5 7.5 20h9l1-13.5"/>',
    "up": f'<path {_P} d="m6 14.5 6-6 6 6"/>',
    "down": f'<path {_P} d="m6 9.5 6 6 6-6"/>',
    "rename": f'<path {_P} d="M4 18h3.5l9-9a1.8 1.8 0 0 0-2.5-2.5l-9 9z"/><path {_P} d="M13 21h7"/>',
    "lock": f'<rect {_P} x="5" y="10.5" width="14" height="10" rx="2.5"/><path {_P} d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/><path {_P} d="M12 14.5v2"/>',
    "unlock": f'<rect {_P} x="5" y="10.5" width="14" height="10" rx="2.5"/><path {_P} d="M8 10.5V7.5a4 4 0 0 1 7.8-1.2"/><path {_P} d="M12 14.5v2"/>',
    "moon": f'<path {_P} d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10z"/>',
    "sun": f'<circle {_P} cx="12" cy="12" r="4"/><path {_P} d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4 6 18M18 6l1.4-1.4"/>',
    "hand": f'<path {_P} d="M8 13V6.5a1.5 1.5 0 0 1 3 0V11"/><path {_P} d="M11 10.5v-6a1.5 1.5 0 0 1 3 0v6"/><path {_P} d="M14 10.5V6a1.5 1.5 0 0 1 3 0v8a7 7 0 0 1-7 7h-.5a6 6 0 0 1-4.6-2.2L3 16.2a1.6 1.6 0 0 1 2.4-2.1L8 16.5"/>',
    "layout_single": f'<rect {_P} x="7" y="3.5" width="10" height="17" rx="1.8"/>',
    "layout_continuous": f'<rect {_P} x="7" y="2.5" width="10" height="8.5" rx="1.5"/><rect {_P} x="7" y="13" width="10" height="8.5" rx="1.5"/>',
    "layout_two": f'<rect {_P} x="2.5" y="5" width="8.5" height="14" rx="1.5"/><rect {_P} x="13" y="5" width="8.5" height="14" rx="1.5"/>',
    "layout_two_continuous": f'<rect {_P} x="3" y="2.5" width="8" height="8.5" rx="1.4"/><rect {_P} x="13" y="2.5" width="8" height="8.5" rx="1.4"/><rect {_P} x="3" y="13" width="8" height="8.5" rx="1.4"/><rect {_P} x="13" y="13" width="8" height="8.5" rx="1.4"/>',
    "fullscreen": f'<path {_P} d="M4 9V5.5A1.5 1.5 0 0 1 5.5 4H9M15 4h3.5A1.5 1.5 0 0 1 20 5.5V9M20 15v3.5a1.5 1.5 0 0 1-1.5 1.5H15M9 20H5.5A1.5 1.5 0 0 1 4 18.5V15"/>',
    "fullscreen_exit": f'<path {_P} d="M9 4v3.5A1.5 1.5 0 0 1 7.5 9H4M20 9h-3.5A1.5 1.5 0 0 1 15 7.5V4M15 20v-3.5a1.5 1.5 0 0 1 1.5-1.5H20M4 15h3.5A1.5 1.5 0 0 1 9 16.5V20"/>',
    # כלים מתקדמים
    "tools": f'<path {_P} d="M14.7 6.3a4 4 0 0 0-5.2 5.2L4 17v3h3l5.5-5.5a4 4 0 0 0 5.2-5.2l-2.5 2.5-2.3-.5-.5-2.3z"/>',
    "ruler": f'<path {_P} d="m3.5 15.5 12-12 5 5-12 12z"/><path {_P} d="m7.5 11.5 2 2M10 9l1.5 1.5M12.5 6.5l2 2"/>',
    "area": f'<path {_P} d="M5 18 4 8l7-4 9 5-3 10z"/><circle cx="5" cy="18" r="1.2" fill="{{c}}"/><circle cx="4" cy="8" r="1.2" fill="{{c}}"/><circle cx="11" cy="4" r="1.2" fill="{{c}}"/><circle cx="20" cy="9" r="1.2" fill="{{c}}"/><circle cx="17" cy="19" r="1.2" fill="{{c}}"/>',
    "qr": f'<rect {_P} x="3.5" y="3.5" width="6.5" height="6.5" rx="1"/><rect {_P} x="14" y="3.5" width="6.5" height="6.5" rx="1"/><rect {_P} x="3.5" y="14" width="6.5" height="6.5" rx="1"/><path {_P} d="M14 14h2.5v2.5H14zM18 18h2.5v2.5H18zM14 19.5v1M19.5 14h1"/>',
    "library": f'<rect {_P} x="4" y="4" width="4" height="16" rx="1"/><rect {_P} x="10" y="4" width="4" height="16" rx="1"/><path {_P} d="m16 5.2 3.8-1 3 15.4-3.8 1z"/>',
    "scan": f'<path {_P} d="M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16"/><path {_P} d="M3 12h18"/>',
}


def svg_icon(name, color, size=20, dpr=2.0):
    body = ICONS[name].replace("{c}", color)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'
    r = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = int(size * dpr)
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, px, px))
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def make_icon(name, t, color=None):
    ic = QIcon()
    ic.addPixmap(svg_icon(name, color or t["icon"]), QIcon.Normal, QIcon.Off)
    ic.addPixmap(svg_icon(name, t["accent"]), QIcon.Normal, QIcon.On)
    ic.addPixmap(svg_icon(name, t["text3"]), QIcon.Disabled, QIcon.Off)
    ic.addPixmap(svg_icon(name, t["text3"]), QIcon.Disabled, QIcon.On)
    return ic


def stylesheet(t, family, rtl=True):
    side = "right" if rtl else "left"
    return f"""
* {{ font-family: "{family}"; font-size: 13px; color: {t['text']}; outline: 0; }}
QMainWindow, QDialog {{ background: {t['window']}; }}
QToolTip {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['separator']}; border-radius: 6px; padding: 5px 8px; }}

QWidget#titleBar {{ background: {t['toolbar']}; }}
QLabel#titleText {{ color: {t['text']}; font-weight: 600; font-size: 13px; }}
QMenuBar {{ background: {t['toolbar']}; border: none; padding: 2px 6px; }}
QMenuBar::item {{ background: transparent; padding: 4px 10px; border-radius: 6px; }}
QMenuBar::item:selected {{ background: {t['hover']}; }}
QMenu {{ background: {t['surface']}; border: 1px solid {t['separator']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 6px 26px 6px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['accent']}; color: white; }}
QMenu::item:disabled {{ color: {t['text3']}; }}
QMenu::separator {{ height: 1px; background: {t['separator']}; margin: 5px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; }}

QToolBar#mainToolbar {{ background: {t['toolbar']}; border: none; border-bottom: 1px solid {t['separator']}; padding: 8px 12px; spacing: 4px; }}
QToolBar#mainToolbar::separator {{ width: 1px; background: {t['separator']}; margin: 6px 8px; }}
QToolBar QToolButton {{ background: transparent; border: none; border-radius: 8px; padding: 6px; min-width: 22px; min-height: 22px; }}
QToolBar QToolButton:hover {{ background: {t['hover']}; }}
QToolBar QToolButton:pressed {{ background: {t['pressed']}; }}
QToolBar QToolButton:checked {{ background: {t['accent_soft']}; }}
QToolBar QToolButton::menu-indicator {{ image: none; width: 0; }}
QFrame#segment {{ background: {t['hover']}; border-radius: 9px; padding: 2px; }}
QFrame#segment QToolButton {{ border-radius: 7px; padding: 5px 7px; }}
QFrame#segment QToolButton:checked {{ background: {t['surface']}; border: 1px solid {t['separator']}; }}

QLabel#muted {{ color: {t['text2']}; }}
QLabel#lockBadge {{ color: {t['text2']}; font-size: 12px; padding: 0 6px; }}
QLabel#toast {{ background: rgba(28,28,30,0.88); color: white; border-radius: 12px; padding: 9px 18px; font-size: 13px; }}
QLabel#measureBadge {{ background: {t['accent']}; color: white; border-radius: 8px; padding: 4px 10px; font-weight: 600; }}
QLabel#bigNumber {{ font-size: 22px; font-weight: 700; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {{
    background: {t['surface']}; border: 1px solid {t['separator']}; border-radius: 7px; padding: 5px 8px;
    selection-background-color: {t['accent']}; selection-color: white; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 2px solid {t['accent']}; padding: 4px 7px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['separator']}; border-radius: 8px;
    selection-background-color: {t['accent']}; selection-color: white; padding: 4px; }}
QToolBar QSpinBox, QToolBar QComboBox {{ background: {t['hover']}; border: none; min-height: 24px; }}

QPushButton {{ background: {t['surface']}; border: 1px solid {t['separator']}; border-radius: 7px; padding: 6px 16px; min-height: 18px; }}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:pressed {{ background: {t['pressed']}; }}
QPushButton:default, QPushButton#primary {{ background: {t['accent']}; color: white; border: none; font-weight: 600; }}
QPushButton:default:hover, QPushButton#primary:hover {{ background: {t['accent_hover']}; }}
QPushButton:disabled {{ color: {t['text3']}; }}
QPushButton#primaryLarge {{ background: {t['accent']}; color: white; border: none; font-weight: 600; font-size: 14px; border-radius: 10px; padding: 10px 26px; }}
QPushButton#primaryLarge:hover {{ background: {t['accent_hover']}; }}
QPushButton#ghost {{ background: transparent; border: none; color: {t['accent']}; }}
QPushButton#ghost:hover {{ background: {t['accent_soft']}; }}

QCheckBox, QRadioButton {{ spacing: 8px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {t['text3']}; background: {t['surface']}; }}
QCheckBox::indicator {{ border-radius: 4px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {t['accent']}; border: 1px solid {t['accent']}; }}
QGroupBox {{ background: {t['surface']}; border: 1px solid {t['separator']}; border-radius: 10px; margin-top: 22px; padding: 12px; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top {side}; padding: 0 4px; color: {t['text2']}; font-weight: 600; }}

QDockWidget {{ border: none; }}
QWidget#sidebar {{ background: {t['sidebar']}; border-{'left' if rtl else 'right'}: 1px solid {t['separator']}; }}
QFrame#sideSegment {{ background: {t['hover']}; border-radius: 8px; }}
QFrame#sideSegment QToolButton {{ border: none; border-radius: 6px; padding: 4px 10px; color: {t['text2']}; font-weight: 600; font-size: 12px; }}
QFrame#sideSegment QToolButton:checked {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['separator']}; }}
QListWidget#thumbs {{ background: transparent; border: none; padding: 4px; }}
QListWidget#thumbs::item {{ border-radius: 8px; padding: 6px; margin: 2px 6px; color: {t['text2']}; }}
QListWidget#thumbs::item:hover {{ background: {t['hover']}; }}
QListWidget#thumbs::item:selected {{ background: {t['accent_soft']}; color: {t['accent']}; }}
QTreeWidget#bookmarks {{ background: transparent; border: none; padding: 4px; }}
QTreeWidget#bookmarks::item {{ padding: 5px 4px; border-radius: 6px; }}
QTreeWidget#bookmarks::item:hover {{ background: {t['hover']}; }}
QTreeWidget#bookmarks::item:selected {{ background: {t['accent']}; color: white; }}
QLabel#emptyHint {{ color: {t['text3']}; font-size: 12px; padding: 18px 10px; }}
QFrame#bmBar QToolButton {{ border: none; border-radius: 6px; padding: 4px; }}
QFrame#bmBar QToolButton:hover {{ background: {t['hover']}; }}
QFrame#bmBar {{ border-top: 1px solid {t['separator']}; }}
QListWidget, QTreeWidget, QTableWidget {{ background: {t['surface']}; border: 1px solid {t['separator']}; border-radius: 8px; }}
QListWidget::item:selected, QTreeWidget::item:selected, QTableWidget::item:selected {{ background: {t['accent']}; color: white; }}
QTableWidget {{ gridline-color: transparent; }}
QTableWidget::item {{ padding: 4px; }}
QHeaderView::section {{ background: {t['sidebar']}; color: {t['text2']}; border: none; border-bottom: 1px solid {t['separator']}; padding: 6px; font-weight: 600; }}
QTabWidget::pane {{ border: 1px solid {t['separator']}; border-radius: 8px; background: {t['surface']}; }}
QTabBar::tab {{ padding: 6px 14px; border-radius: 6px; margin: 2px; }}
QTabBar::tab:selected {{ background: {t['accent']}; color: white; }}

QGraphicsView#canvas {{ background: {t['canvas']}; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {t['text3']}; border-radius: 3px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {t['text2']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QStatusBar {{ background: {t['toolbar']}; border-top: 1px solid {t['separator']}; color: {t['text2']}; font-size: 12px; padding: 2px 10px; }}
QStatusBar QLabel {{ color: {t['text2']}; font-size: 12px; }}
QStatusBar::item {{ border: none; }}
QProgressBar {{ background: {t['hover']}; border: none; border-radius: 3px; height: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 3px; }}

QWidget#welcome {{ background: {t['canvas']}; }}
QFrame#welcomeCard {{ background: {t['surface']}; border: 1px solid {t['separator']}; border-radius: 18px; }}
QLabel#welcomeTitle {{ font-size: 26px; font-weight: 700; }}
QLabel#welcomeSub {{ font-size: 14px; color: {t['text2']}; }}
QLabel#dropHint {{ color: {t['text3']}; font-size: 12px; border: 1.5px dashed {t['separator']}; border-radius: 12px; padding: 14px; }}
QLabel#dlgTitle {{ font-size: 15px; font-weight: 700; }}
QLabel#dlgHint {{ color: {t['text2']}; font-size: 12px; }}
QLabel#dlgError {{ color: {t['danger']}; font-size: 12px; }}
"""


def apply_palette(app, t):
    pal = app.palette()
    pal.setColor(QPalette.Window, QColor(t["window"]))
    pal.setColor(QPalette.Base, QColor(t["surface"]))
    pal.setColor(QPalette.AlternateBase, QColor(t["sidebar"]))
    pal.setColor(QPalette.Text, QColor(t["text"]))
    pal.setColor(QPalette.WindowText, QColor(t["text"]))
    pal.setColor(QPalette.ButtonText, QColor(t["text"]))
    pal.setColor(QPalette.Button, QColor(t["surface"]))
    pal.setColor(QPalette.Highlight, QColor(t["accent"]))
    pal.setColor(QPalette.HighlightedText, QColor("white"))
    pal.setColor(QPalette.PlaceholderText, QColor(t["text3"]))
    pal.setColor(QPalette.ToolTipBase, QColor(t["surface"]))
    pal.setColor(QPalette.ToolTipText, QColor(t["text"]))
    app.setPalette(pal)
