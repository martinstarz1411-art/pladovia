"""Game library: find files, recognise the system, read icons (read only)."""
from __future__ import annotations

import os
import re
import struct

from . import extensions, paths
from .i18n import language

ROM_DIR = paths.ROM_DIR                  # changed by paths.set_rom_dir

SYSTEMS = {".gb": "gb", ".gbc": "gbc", ".gba": "gba", ".nds": "nds"}
SYSTEM_NAMES = {"gb": "GB", "gbc": "GBC", "gba": "GBA", "nds": "NDS"}
SYSTEM_ORDER = ["gb", "gbc", "gba", "nds"]
EXTERNAL = ()                            # systems that do not run in a bundled core
CORES = {"gb": "mgba", "gbc": "mgba", "gba": "mgba", "nds": "melondsds"}
FALLBACK = {}
MAX_DEPTH = 5


def core_path(base, system, fallback=False):
    name = (FALLBACK.get(system) if fallback else None) or CORES[system]
    return os.path.join(base, "cores", f"{name}_libretro.dll")


def default_options(system):
    """Sensible presets for each core (a core ignores unknown keys)."""
    if system in ("gb", "gbc", "gba"):
        return {
            "mgba_skip_bios": "ON",
            "mgba_use_bios": "OFF",
            "mgba_solar_sensor_level": "0",
            "mgba_sgb_borders": "OFF",
            "mgba_frameskip": "disabled",
            "mgba_idle_optimization": "Remove Known",
        }
    if system == "nds":
        return {
            "melonds_console_mode": "ds",
            "melonds_sysfile_mode": "builtin",
            "melonds_boot_mode": "direct",
            "melonds_render_mode": "software",
            "melonds_threaded_renderer": "enabled",
            "melonds_firmware_language": language(),
            "melonds_language": language(),
            "melonds_touch_mode": "touch",
            "melonds_number_of_screen_layouts": "1",
            "melonds_screen_layout1": "top-bottom",
            "melonds_mic_input": "blow",
            "melonds_mic_input_active": "hold",
            "melonds_show_cursor": "touching",
            "melonds_network_mode": "disabled",
            "melonds_firmware_wfc_dns": "default",
            "melonds_dsi_sdcard": "disabled",
            "melonds_homebrew_sdcard": "disabled",
            "melonds_show_unsupported_features": "disabled",
            "melonds_show_current_layout": "disabled",
        }
    return {}


def clean_title(stem: str) -> str:
    """File name without the usual tags: 'My Game (Europe) (Rev 1) [!]' -> 'My Game'."""
    s = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", stem)
    s = re.sub(r"[_\s]+", " ", s).strip(" -.")
    m = re.match(r"(.+), (The|Der|Die|Das|A)\b(.*)$", s)
    if m:
        s = f"{m[2]} {m[1]}{m[3]}"
    return s or stem


class Game:
    is_run = False                       # used by add-ons
    encrypted = False
    gen = 0

    def __init__(self, path):
        self.path = path
        self.filename = os.path.basename(path)
        self.stem, ext = os.path.splitext(self.filename)       # identity: name of saves, states, settings
        self.system = SYSTEMS.get(ext.lower(), "")
        self.size = os.path.getsize(path)
        self.name = clean_title(self.stem)
        self.describe()

    def describe(self):
        """For subclasses: set name and further attributes."""

    @property
    def system_name(self):
        return SYSTEM_NAMES.get(self.system, "?")

    # several files of the same game (languages, revisions) share one tile of the library
    @property
    def version_key(self):
        """Equal for all versions of a game; None = never share a tile."""
        return self.system, self.name.casefold()

    @property
    def group_name(self):
        """Name of the game without its version."""
        return self.name

    @property
    def version_name(self):
        """What distinguishes this version: the notes in brackets of the file name."""
        return ", ".join(x.strip() for x in re.findall(r"[\(\[]([^\)\]]*)[\)\]]", os.path.splitext(self.filename)[0]))

    @property
    def sort_key(self):
        return natural(self.name), self.filename.casefold()

    @property
    def icon(self):
        """(32x32x3 array, mask) of the icon stored in an NDS file, otherwise None."""
        if "_icon" not in self.__dict__:
            try:
                self._icon = read_nds_icon(self.path) if self.system == "nds" else None
            except (OSError, struct.error, IndexError):
                self._icon = None
        return self._icon


def natural(s: str):
    """Sort key: 'Part 10' after 'Part 9'."""
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", s.casefold()) if x]


def read_nds_icon(path):
    import numpy as np
    with open(path, "rb") as fh:
        fh.seek(0x68)
        off = struct.unpack("<I", fh.read(4))[0]
        if not off:
            return None
        fh.seek(off + 0x20)
        bitmap = fh.read(0x200)
        pal_raw = fh.read(0x20)
    if len(bitmap) < 0x200:
        return None
    pal = np.zeros((16, 3), np.uint8)
    for i in range(16):
        v = struct.unpack_from("<H", pal_raw, i * 2)[0]
        r, g, b = v & 31, (v >> 5) & 31, (v >> 10) & 31
        pal[i] = ((r << 3) | (r >> 2), (g << 3) | (g >> 2), (b << 3) | (b >> 2))
    # 4x4 tiles of 8x8 pixels, 4 bits per pixel
    raw = np.frombuffer(bitmap, np.uint8)
    px = np.empty(1024, np.uint8)
    px[0::2], px[1::2] = raw & 15, raw >> 4
    img = px.reshape(4, 4, 8, 8).transpose(0, 2, 1, 3).reshape(32, 32)
    return pal[img], img != 0


def is_game(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in SYSTEMS


def files(folder, depth=MAX_DEPTH):
    """Game files in a folder and its sub-folders."""
    try:
        entries = sorted(os.scandir(folder), key=lambda e: e.name.casefold())
    except OSError:
        return
    for e in entries:
        try:
            if e.is_file():
                if is_game(e.name):
                    yield e.path
            elif depth and e.is_dir() and not e.name.startswith((".", "$", "_")):
                yield from files(e.path, depth - 1)
        except OSError:
            continue


def load(paths_, taken=None):
    """Game objects; equal file names get a distinguishing stem, so that they never share a save file."""
    out, taken = [], set() if taken is None else taken
    for path in paths_:
        try:
            g = Game(path)
        except OSError:
            continue
        if g.stem.casefold() in taken:
            extra = os.path.splitext(g.filename)[1][1:].lower()
            folder = os.path.basename(os.path.dirname(path))
            for tag in (extra, folder, f"{folder} {extra}"):
                if f"{g.stem} [{tag}]".casefold() not in taken:
                    g.stem = f"{g.stem} [{tag}]"
                    break
            else:
                continue
        taken.add(g.stem.casefold())
        out.append(g)
    return out


def scan(rom_dir=None):
    """All games of the library, sorted by name."""
    return sorted(load(files(rom_dir or ROM_DIR)), key=lambda g: g.sort_key)


extensions.patch("roms", globals())
Game = extensions.extend("Game", Game)
