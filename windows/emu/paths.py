"""Games folder and the native Windows dialogs for choosing folders and files."""
from __future__ import annotations

import ctypes as C
import json
import os
import uuid

from . import extensions
from .config import CONFIG_PATH, DATA

DEFAULT_ROM_DIR = os.path.join(DATA, "ROMs")


def read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


ROM_DIR = read_json(CONFIG_PATH).get("rom_dir") or DEFAULT_ROM_DIR
if ROM_DIR == DEFAULT_ROM_DIR:
    os.makedirs(ROM_DIR, exist_ok=True)


def set_rom_dir(cfg, path: str):
    """Change the games folder (settings and the modules using it)."""
    global ROM_DIR
    from . import roms
    ROM_DIR = roms.ROM_DIR = path
    cfg["rom_dir"] = path
    cfg.save()


# ---------------------------------------------------------------- Windows file dialog (IFileOpenDialog)
class _GUID(C.Structure):
    _fields_ = [("b", C.c_ubyte * 16)]

    def __init__(self, s):
        super().__init__((C.c_ubyte * 16)(*uuid.UUID(s).bytes_le))


class _FILTER(C.Structure):
    _fields_ = [("name", C.c_wchar_p), ("spec", C.c_wchar_p)]


def _call(obj, index, *args, types=()):
    """Call method `index` of a COM object; raises OSError on failure."""
    table = C.cast(C.cast(obj, C.POINTER(C.c_void_p))[0], C.POINTER(C.c_void_p))
    return C.WINFUNCTYPE(C.HRESULT, C.c_void_p, *types)(table[index])(obj, *args)


def _dialog(title, start, folders, filters=(), owner=None):
    ole, shell = C.OleDLL("ole32"), C.OleDLL("shell32")
    C.windll.ole32.CoInitializeEx(None, 2)
    dlg = C.c_void_p()
    ole.CoCreateInstance(C.byref(_GUID("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")), None, 1,
                         C.byref(_GUID("D57C7288-D4AD-4768-BE02-9D969532D960")), C.byref(dlg))
    try:
        opts = C.c_uint32()
        _call(dlg, 10, C.byref(opts), types=(C.c_void_p,))
        # existing items of the file system only; do not change the working directory
        _call(dlg, 9, opts.value | 0x8 | 0x40 | 0x800 | (0x20 if folders else 0x1000), types=(C.c_uint32,))
        _call(dlg, 17, title, types=(C.c_wchar_p,))
        if filters:
            arr = (_FILTER * len(filters))(*[_FILTER(str(a), b) for a, b in filters])
            _call(dlg, 4, len(filters), arr, types=(C.c_uint, C.c_void_p))
        if start and os.path.isdir(start):
            item = C.c_void_p()
            shell.SHCreateItemFromParsingName(C.c_wchar_p(os.path.abspath(start)), None,
                                              C.byref(_GUID("43826D1E-E718-42EE-BC55-A1E261C37BFE")), C.byref(item))
            _call(dlg, 12, item, types=(C.c_void_p,))
            _call(item, 2)
        try:
            _call(dlg, 3, owner, types=(C.c_void_p,))
        except OSError:
            return None                                  # cancelled
        item = C.c_void_p()
        _call(dlg, 20, C.byref(item), types=(C.c_void_p,))
        name = C.c_void_p()
        _call(item, 5, 0x80058000, C.byref(name), types=(C.c_uint32, C.c_void_p))
        path = C.wstring_at(name.value)
        C.windll.ole32.CoTaskMemFree(name)
        _call(item, 2)
        return path
    finally:
        _call(dlg, 2)


def choose_folder(title: str, start: str = "", owner=None) -> str | None:
    """Windows folder dialog; None if cancelled or not available."""
    try:
        path = _dialog(str(title), start, True, owner=owner)
    except (AttributeError, OSError):
        return None
    return os.path.normpath(path) if path else None


def choose_file(title: str, filters, start: str = "", owner=None) -> str | None:
    """Windows file dialog; filters = [(name, "*.png;*.jpg"), ...]"""
    try:
        path = _dialog(str(title), start, False, filters, owner)
    except (AttributeError, OSError):
        return None
    return os.path.normpath(path) if path else None


def open_folder(path: str):
    os.makedirs(path, exist_ok=True)
    os.startfile(path)


extensions.patch("paths", globals())
