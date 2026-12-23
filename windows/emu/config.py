"""Settings, folders and default key bindings."""
from __future__ import annotations

import copy
import json
import os
import sys
import time

from . import brand, extensions

FROZEN = bool(getattr(sys, "frozen", False))
# program resources (cores, controllers, assets, licences) - read only
RES = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAM_DIR = os.path.dirname(sys.executable) if FROZEN else RES
BASE = brand.BASE or RES
PORTABLE = os.path.isfile(os.path.join(PROGRAM_DIR, "portable.txt"))


def _data_dir():
    """User data: test folder, portable folder next to the program, or the user profile."""
    d = os.environ.get("EMU_DATA_DIR")
    if d:
        return os.path.abspath(d)
    if PORTABLE:
        return os.path.join(PROGRAM_DIR, "UserData")
    return os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), brand.DATA_FOLDER)


DATA = _data_dir()
# covers = last picture of a game, artwork = images chosen by the user
DIRS = {k: os.path.join(DATA, k) for k in
        ("saves", "states", "screenshots", "system", "covers", "artwork", "cheats", "logs")}
for _d in DIRS.values():
    os.makedirs(_d, exist_ok=True)
CONFIG_PATH = os.path.join(DATA, "config.json")


class file_lock:
    """Lock between several windows of this program (also released by a crash).

    After `wait` seconds the block runs without the lock; `ok` tells which case applies.
    """

    def __init__(self, path, wait=2.0):
        self.path, self.wait, self.fh = path, wait, None

    @property
    def ok(self):
        return self.fh is not None

    def __enter__(self):
        end = time.monotonic() + self.wait
        try:
            import msvcrt
            self.fh = open(self.path, "a+b")
        except (ImportError, OSError):
            return self
        while True:
            try:
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
                return self
            except OSError:
                if time.monotonic() > end:
                    self.fh.close()
                    self.fh = None
                    return self
                time.sleep(0.01)

    def __exit__(self, *_exc):
        if self.fh:
            import msvcrt
            try:
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            self.fh.close()
            self.fh = None


GAME_BUTTONS = ["UP", "DOWN", "LEFT", "RIGHT", "A", "B", "X", "Y", "L", "R", "START", "SELECT"]
HOTKEYS = ["MENU", "FF_HOLD", "FF_TOGGLE", "FF_FASTER", "FF_SLOWER", "REWIND", "QSAVE", "QLOAD", "SLOT_PREV",
           "SLOT_NEXT", "SCREENSHOT", "FULLSCREEN", "PAUSE", "FRAME_ADVANCE", "LAYOUT", "SWAP", "MIC",
           "TURBO_A", "TURBO_B", "SLOWMO"]
# Texts are translated where they are shown: t(ACTION_NAMES[action])
ACTION_NAMES = {
    "UP": "D-pad up", "DOWN": "D-pad down", "LEFT": "D-pad left", "RIGHT": "D-pad right",
    "A": "A", "B": "B", "X": "X (NDS)", "Y": "Y (NDS)", "L": "L", "R": "R", "START": "Start", "SELECT": "Select",
    "MENU": "Open menu", "FF_HOLD": "Fast-forward (hold)", "FF_TOGGLE": "Fast-forward on/off",
    "FF_FASTER": "Speed up", "FF_SLOWER": "Slow down", "REWIND": "Rewind (hold)", "QSAVE": "Quick save",
    "QLOAD": "Quick load", "SLOT_PREV": "Previous slot", "SLOT_NEXT": "Next slot", "SCREENSHOT": "Screenshot",
    "FULLSCREEN": "Full screen", "PAUSE": "Pause", "FRAME_ADVANCE": "Single frame (while paused)",
    "LAYOUT": "NDS: screen layout", "SWAP": "NDS: swap screens", "MIC": "NDS: blow into the microphone",
    "TURBO_A": "Turbo A (hold)", "TURBO_B": "Turbo B (hold)", "SLOWMO": "Slow motion (hold)",
}

# Digits 1-9/0 = save to slot 1-10, Ctrl + digit = load (fixed, see app._slot_key)
KEYS_VERSION = 3
DEFAULT_KEYS = {
    "UP": ["w", "up"], "DOWN": ["s", "down"], "LEFT": ["a", "left"], "RIGHT": ["d", "right"],
    "A": ["return", "enter"], "B": ["backspace"], "X": ["space"], "Y": ["j"], "L": ["q"], "R": ["e"],
    "START": ["k"], "SELECT": ["left shift", "right shift"],
    "MENU": ["escape", "f1"], "FF_HOLD": ["tab"], "FF_TOGGLE": ["f"],
    "FF_FASTER": ["+", "[+]", "page up"], "FF_SLOWER": ["-", "[-]", "page down"],
    "REWIND": ["r"], "QSAVE": ["f5"], "QLOAD": ["f8"], "SLOT_PREV": ["f6"],
    "SLOT_NEXT": ["f7"], "SCREENSHOT": ["f12"], "FULLSCREEN": ["f11"], "PAUSE": ["p"],
    "FRAME_ADVANCE": ["o"], "LAYOUT": ["f3"], "SWAP": ["f4"], "MIC": ["m"],
    "TURBO_A": ["c"], "TURBO_B": ["v"], "SLOWMO": ["t"],
}
SLOTS = 10
# Fast-forward steps (0 = unlimited)
FF_STEPS = [2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16, 20, 0]
# Names are positions: a = bottom, b = right, x = left, y = top. Game A = bottom button, like "confirm" in menus.
DEFAULT_PAD = {
    "UP": ["dpup", "lefty-"], "DOWN": ["dpdown", "lefty+"],
    "LEFT": ["dpleft", "leftx-"], "RIGHT": ["dpright", "leftx+"],
    "A": ["a"], "B": ["b"], "X": ["y"], "Y": ["x"],
    "L": [], "R": [], "START": ["start"], "SELECT": ["back"],
    "MENU": ["guide"], "FF_HOLD": [], "REWIND": ["triggerleft"],
    "QSAVE": ["rightstick"], "QLOAD": ["leftstick"], "FF_TOGGLE": ["triggerright"],
    "FF_FASTER": ["rightshoulder"], "FF_SLOWER": ["leftshoulder"],
    "SLOT_PREV": [], "SLOT_NEXT": [],
    "SCREENSHOT": [], "FULLSCREEN": [], "PAUSE": [], "FRAME_ADVANCE": [], "LAYOUT": [],
    "SWAP": [], "MIC": [], "TURBO_A": [], "TURBO_B": [], "SLOWMO": [],
}

DEFAULTS = {
    "language": "auto",          # auto | de | en
    "ui_size": 1.0,
    "volume": 0.8,
    "filter": "sharp",           # sharp | soft | lcd
    "integer_scale": False,
    "fullscreen": False,
    "vsync": True,
    "ff_speed": 4,               # 0 = unlimited
    "slowmo_speed": 0.5,
    "rewind": True,
    "resume": True,              # save the exact moment when a game is closed
    "pause_on_focus_loss": False,
    "show_fps": False,
    "audio_latency": 64,
    "gb_colors": "auto",         # auto | original | sgb
    "color_correction": True,
    "keys": DEFAULT_KEYS,
    "pad": DEFAULT_PAD,
    "controller_deadzone": 0.4,
    "menu_confirm": "auto",      # auto | bottom | right: confirm button in menus
    "controller_mappings": {},   # GUID -> {bindings, neutral}; shared by all binding profiles
    "profiles": {},              # name -> {"keys": ..., "pad": ...}
    "profile": "Standard",       # active profile
    "core_options": {},
    "games": {},                 # stem -> playtime, last, slot, launches, favorite, artwork
    "extra_files": [],           # games opened from other folders
    "sort": "name",              # order of the library inside a group
    "window": [1280, 860],
    "maximized": False,
    "nds_layout": "top-bottom",
    "last_game": "",
}
OLD_VALUES = {"filter": {"scharf": "sharp", "weich": "soft"}}     # values of earlier versions


class Config(dict):
    def __init__(self):
        super().__init__(copy.deepcopy(DEFAULTS))
        for d in DIRS.values():
            os.makedirs(d, exist_ok=True)
        if os.path.isfile(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, encoding="utf-8-sig") as fh:
                    data = json.load(fh)
                self._disk = json.loads(json.dumps(data))
                for k, v in data.items():
                    if k in ("keys", "pad") and isinstance(v, dict):
                        self[k].update({a: list(b) for a, b in v.items() if a in self[k]})
                    elif k in DEFAULTS and not self._fits(DEFAULTS[k], v):
                        continue                         # damaged entry: keep the default
                    else:
                        self[k] = OLD_VALUES.get(k, {}).get(v, v) if isinstance(v, str) else v
                if data.get("keys_version", KEYS_VERSION) < KEYS_VERSION:      # new default keys: adopt once
                    self["keys"] = copy.deepcopy(DEFAULT_KEYS)
                    if "Standard" in self["profiles"]:
                        self["profiles"]["Standard"]["keys"] = copy.deepcopy(DEFAULT_KEYS)
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                print("config.json is damaged, using defaults:", exc)
                try:
                    os.replace(CONFIG_PATH, CONFIG_PATH + ".damaged")
                except OSError:
                    pass
        self["keys_version"] = KEYS_VERSION
        # Binding profiles: fill missing actions with the defaults
        profs = self["profiles"]
        if not profs:
            profs["Standard"] = {"keys": copy.deepcopy(self["keys"]), "pad": copy.deepcopy(self["pad"])}
        for name, prof in list(profs.items()):
            if not isinstance(prof, dict):
                prof = profs[name] = {}
            for store, dflt in (("keys", DEFAULT_KEYS), ("pad", DEFAULT_PAD)):
                cur = prof.get(store) if isinstance(prof.get(store), dict) else {}
                prof[store] = {a: list(cur.get(a, dflt[a])) for a in dflt}
        if self.get("profile") not in profs:
            self["profile"] = next(iter(profs))
        self.use_profile(self["profile"])
        self._seen = json.loads(json.dumps(self))

    @staticmethod
    def _fits(default, value):
        if isinstance(default, bool):
            return isinstance(value, bool)
        if isinstance(default, (int, float)):
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        return isinstance(value, type(default))

    def use_profile(self, name):
        """Activate a profile: afterwards keys/pad are the dicts of this profile (never reassign them)."""
        prof = self["profiles"][name]
        self["profile"] = name
        self["keys"] = prof["keys"]
        self["pad"] = prof["pad"]

    def game(self, stem):
        return self["games"].setdefault(stem, {"playtime": 0, "last": 0, "slot": 1, "launches": 0})

    def _merge(self):
        """Two windows open: adopt changes of the other window instead of overwriting them."""
        try:
            with open(CONFIG_PATH, encoding="utf-8-sig") as fh:
                disk = json.load(fh)
        except (OSError, ValueError):
            return
        if not isinstance(disk, dict) or disk == self._seen:
            return
        mine = json.loads(json.dumps(self))
        for k, v in disk.items():
            old = self._seen.get(k)
            if self._disk is not None and k in self._disk and v == self._disk[k]:
                continue                                 # not changed by the other window
            if k == "games" and isinstance(v, dict):
                for stem, g in v.items():
                    if mine.get("games", {}).get(stem) == (old or {}).get(stem):
                        cur = self["games"].setdefault(stem, {})
                        cur.clear()
                        cur.update(g)
            elif k not in ("keys", "pad", "profiles", "profile", "window") and v != old and mine.get(k) == old:
                self[k] = v
        if self._disk is not None and disk.get("profiles") == self._disk.get("profiles") \
                and disk.get("profile") == self._disk.get("profile"):
            return
        if mine.get("profiles") == self._seen.get("profiles") and mine.get("profile") == self._seen.get("profile") \
                and isinstance(disk.get("profiles"), dict) and disk.get("profile") in disk["profiles"]:
            self["profiles"] = disk["profiles"]
            self.use_profile(disk["profile"])

    def save(self):
        with file_lock(CONFIG_PATH + ".lock"):
            self._save()

    def _save(self):
        if self._seen is not None:
            self._merge()
        tmp = f"{CONFIG_PATH}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self, fh, indent=1, ensure_ascii=False)
        for i in range(20):
            try:
                os.replace(tmp, CONFIG_PATH)
                break
            except PermissionError:                      # another window is reading or writing
                if i == 19:
                    raise
                time.sleep(0.02)
        self._seen = json.loads(json.dumps(self))
        self._disk = self._seen

    _seen = None
    _disk = None


extensions.patch("config", globals())
