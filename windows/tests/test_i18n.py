"""Every text of the interface must exist in every language, with the same placeholders.

Usage: python tests/test_i18n.py            check
       python tests/test_i18n.py --missing  print the missing texts
"""
import ast
import glob
import importlib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def used_keys():
    keys = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "emu", "*.py"))):
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "t" and node.args:
                args = [node.args[0]]
                while args:                              # t("a" if x else "b") counts as both
                    a = args.pop()
                    if isinstance(a, ast.IfExp):
                        args += [a.body, a.orelse]
                    elif isinstance(a, ast.Constant) and isinstance(a.value, str):
                        keys.setdefault(a.value, os.path.basename(path))
    from emu import config, gamepads, hints, library, menus
    tables = [config.ACTION_NAMES.values(), gamepads.LABELS.values(), [n for _, n in gamepads.SETUP_STEPS],
              hints.HINTS.values(), [n for _, n in library.FILTERS + library.SORTS],
              [n for _, n in menus.NDS_LAYOUTS + menus.SWAPPED], menus.ONOFF.values(), menus.KEY_NAMES.values()]
    for label, names, _ in menus.CORE_OPTIONS.values():
        tables.append([label] + (list(names.values()) if isinstance(names, dict) else []))
    for table in tables:
        for k in table:
            keys.setdefault(k, "table")
    return keys


def main():
    import tempfile
    os.environ.setdefault("EMU_DATA_DIR", tempfile.mkdtemp(prefix="i18n_"))
    keys = used_keys()
    from emu import hints
    bad = 0
    for h in hints.HINTS:
        if h not in keys:
            print("tooltip without a menu entry:", h)
            bad += 1
    for path in glob.glob(os.path.join(ROOT, "emu", "lang", "??.py")):
        lang = os.path.basename(path)[:2]
        table = importlib.import_module(f"emu.lang.{lang}").TEXTS
        for k, where in keys.items():
            if k not in table:
                bad += 1
                print(repr(k) if "--missing" in sys.argv else f"{lang}: missing {k!r} ({where})")
            elif sorted(re.findall(r"\{\w*\}", k)) != sorted(re.findall(r"\{\w*\}", table[k])):
                bad += 1
                print(f"{lang}: different placeholders in {k!r}")
        for k in table:
            if k not in keys:
                bad += 1
                print(f"{lang}: unused {k!r}")
    print("texts:", len(keys), "problems:", bad)
    return bad


if __name__ == "__main__":
    sys.exit(bool(main()))
