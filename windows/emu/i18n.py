"""Translations. The English text is the key; ``lang/<code>.py`` holds a dict ``TEXTS``.

``t()`` returns a ``str`` that remembers its key, so that other tables (the
tooltips in ``hints.py``) can be looked up independently of the language.
"""
from __future__ import annotations

import importlib
import locale
import os

LANGUAGES = [("auto", "System"), ("de", "Deutsch"), ("en", "English")]
_lang = "en"
_table: dict = {}


class Text(str):
    key = ""


def system_language() -> str:
    """'de' for a German Windows user interface, otherwise 'en'."""
    try:
        import ctypes
        if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x07:
            return "de"
        return "en"
    except (AttributeError, ImportError, OSError):
        name = os.environ.get("LANG") or (locale.getlocale()[0] or "")
        return "de" if name.lower().startswith(("de", "german")) else "en"


def set_language(code: str):
    """'auto', 'de' or 'en'"""
    global _lang, _table
    _lang = system_language() if code not in ("de", "en") else code
    _table = {} if _lang == "en" else importlib.import_module(f".lang.{_lang}", __package__).TEXTS


def language() -> str:
    return _lang


def t(key: str, **values) -> Text:
    s = _table.get(key, key)
    if values:
        s = s.format(**values)
    out = Text(s)
    out.key = key
    return out


set_language("auto")
