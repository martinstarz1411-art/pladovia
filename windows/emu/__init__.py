"""Emulator front end package.

An optional add-on directory (``addon/emu`` or the path in the environment
variable ``EMU_ADDON_DIR``) can extend this package with further modules.
Without it the application runs with empty hooks, see ``extensions.py``.
"""
import os as _os
import sys as _sys


def _addon_dir():
    root = getattr(_sys, "_MEIPASS", None) or _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    for base in (_os.environ.get("EMU_ADDON_DIR"), _os.path.join(root, "addon")):
        if base and _os.path.isdir(_os.path.join(base, "emu")):
            return _os.path.abspath(base)
    return None


ADDON_DIR = _addon_dir()
if ADDON_DIR:
    __path__.append(_os.path.join(ADDON_DIR, "emu"))
