# -*- coding: utf-8 -*-
"""
i18n.py - תרגום הממשק: עברית (מקור), English, Русский, العربية, 中文
הטקסט העברי הוא המפתח. שפה משתנה דרך תצוגה ← שפה (נכנסת לתוקף אחרי הפעלה מחדש).
"""
import os
import json

LANGS = {            # קוד: (שם מקומי, מימין לשמאל?, קובץ תרגום של Qt)
    "he": ("עברית", True, "qtbase_he"),
    "en": ("English", False, "qtbase_en"),
    "ru": ("Русский", False, "qtbase_ru"),
    "ar": ("العربية", True, "qtbase_ar"),
    "zh": ("中文 (简体)", False, "qtbase_zh_CN"),
}
_ORDER = ("en", "ru", "ar", "zh")      # סדר העמודות בטבלאות התרגום

_lang = "he"
_table = None


def _config_lang():
    path = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "PDFEditorHE", "config.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            v = json.load(f).get("language")
            if v in LANGS:
                return v
    except (OSError, ValueError):
        pass
    return "he"


def set_lang(code):
    global _lang
    _lang = code if code in LANGS else "he"


def lang():
    return _lang


def is_rtl(code=None):
    return LANGS[code or _lang][1]


def qt_translation_name(code=None):
    return LANGS[code or _lang][2]


def _load_table():
    global _table
    if _table is None:
        from i18n_table import TR
        from i18n_table_tools import TR as TR2
        _table = dict(TR)
        _table.update(TR2)
    return _table


def T(text, lang_code=None, **kw):
    """מתרגם טקסט עברי לשפה הנוכחית. ממלא {שדות} אם הועברו."""
    code = lang_code or _lang
    if code != "he":
        row = _load_table().get(text)
        if row:
            s = row[_ORDER.index(code)]
            if s:
                text = s
    return text.format(**kw) if kw else text


set_lang(_config_lang())
