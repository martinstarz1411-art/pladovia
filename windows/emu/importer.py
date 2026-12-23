"""Copies user data of an earlier version into the current data folder. The source is only read."""
from __future__ import annotations

import filecmp
import json
import os
import shutil
import time

from . import brand
from .config import DEFAULT_KEYS, DEFAULT_PAD, DATA, DIRS

FOLDERS = ("saves", "states", "cheats", "covers", "artwork", "screenshots", "system")


def data_root(folder):
    """The folder itself or its data sub-folder, or None if it holds no known data."""
    for sub in ("", "UserData", "data"):
        p = os.path.join(folder, sub) if sub else folder
        if any(os.path.isdir(os.path.join(p, d)) for d in ("saves", "states")):
            return p
    return None


def copy_file(src, dst, stats):
    """Copies new files; replaces an older file only after making a backup copy of it."""
    if os.path.isfile(dst):
        if filecmp.cmp(src, dst, shallow=False) or os.path.getmtime(dst) >= os.path.getmtime(src):
            stats["kept"] += 1
            return False
        bdir = os.path.join(DIRS["saves"], brand.BACKUP_FOLDER, "import")
        os.makedirs(bdir, exist_ok=True)
        shutil.copy2(dst, os.path.join(bdir, f"{time.strftime('%Y%m%d_%H%M%S')}_{os.path.basename(dst)}"))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".tmp"
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)
    stats["copied"] += 1
    return True


def copy_tree(src, dst, stats, skip=()):
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in skip]
        rel = os.path.relpath(root, src)
        for f in files:
            if f.endswith((".tmp", ".lock")):
                continue
            try:
                copy_file(os.path.join(root, f), os.path.normpath(os.path.join(dst, rel, f)), stats)
            except OSError:
                stats["failed"] += 1


def merge_games(cfg, games):
    n = 0
    for stem, old in games.items():
        if not isinstance(old, dict):
            continue
        cur = cfg.game(stem)
        for k, v in old.items():
            if k in ("playtime", "last", "launches") and isinstance(v, (int, float)):
                cur[k] = max(cur.get(k) or 0, v)
            else:
                cur.setdefault(k, v)
        n += 1
    return n


def run(folder, cfg):
    """Returns the numbers {copied, kept, failed, games}; None if nothing usable was found."""
    src = data_root(folder)
    if src is None or os.path.normcase(os.path.realpath(src)) == os.path.normcase(os.path.realpath(DATA)):
        return None
    stats = {"copied": 0, "kept": 0, "failed": 0, "games": 0}
    for name in FOLDERS:
        p = os.path.join(src, name)
        if os.path.isdir(p):
            copy_tree(p, DIRS[name], stats)
    try:
        with open(os.path.join(src, "config.json"), encoding="utf-8-sig") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = {}
    if isinstance(old, dict):
        stats["games"] = merge_games(cfg, old.get("games") or {})
        # key bindings: add sets that do not exist yet; an unchanged default set is replaced
        for name, prof in (old.get("profiles") or {}).items():
            if not isinstance(prof, dict):
                continue
            new = {k: {a: list(prof.get(k, {}).get(a, d[a])) for a in d}
                   for k, d in (("keys", DEFAULT_KEYS), ("pad", DEFAULT_PAD))}
            cur = cfg["profiles"].get(name)
            if cur is None:
                cfg["profiles"][name] = new
            elif cur["keys"] == DEFAULT_KEYS and cur["pad"] == DEFAULT_PAD:
                for k in ("keys", "pad"):
                    cur[k].clear()
                    cur[k].update(new[k])
        for guid, m in (old.get("controller_mappings") or {}).items():
            cfg["controller_mappings"].setdefault(guid, m)
    cfg.save()
    stats["source"], stats["config"] = src, old
    return stats
