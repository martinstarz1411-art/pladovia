"""A running game: core, battery save, save states, rewind, cheats.

Contains no graphics or window code and can therefore be used without a display.
"""
from __future__ import annotations

import collections
import ctypes as C
import hashlib
import json
import os
import shutil
import time
import zlib

from . import brand, extensions, roms
from .config import DIRS, RES
from .i18n import t
from .libretro import RETRO_MEMORY_RTC, Core, CoreError

STATE_MAGIC = b"RLUME1"
MAGICS = (STATE_MAGIC, b"PKEMU1")        # second entry: files of earlier versions (same layout)
_HEAD = len(STATE_MAGIC)
BACKUPS = 10


def _atomic_write(path, data: bytes):
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


class Session:
    def __init__(self, game: roms.Game, cfg, log=print):
        self.game = game
        self.cfg = cfg
        self.log = log
        self.core: Core | None = None
        self.fallback_used = False
        self.sram_path = os.path.join(DIRS["saves"], game.stem + ".srm")
        self.rtc_path = os.path.join(DIRS["saves"], game.stem + ".rtc")
        self._sram_hash = None
        self._sram_backup_done = False
        self._last_sram_check = 0.0
        self.rewind_buf = collections.deque()
        self.rewind_bytes = 0
        self.rewind_budget = 256 * 1024 * 1024
        self.rewind_interval = 3 if game.system != "nds" else 0
        self._rw_counter = 0
        self.frame_count = 0
        self.cheats = self._load_cheats()
        self.load_path = game.path       # an add-on may run a different file under the same identity
        self._audio_samples = 0
        self._audio_frames = 0
        self.effective_fps = None
        self.fps_corrected = False
        self.ext_init()

    # ------------------------------------------------------------ hooks for add-ons
    states_locked = False

    def ext_init(self):
        """End of __init__."""

    def ext_options(self, opts):
        """Change the core options before the core starts."""

    def ext_started(self):
        """Core and battery save are loaded."""

    def ext_frame(self):
        """After every emulated frame."""

    def ext_close(self):
        """Before the final save."""

    # ------------------------------------------------------------ start
    def options_for(self, system, core_name):
        opts = roms.default_options(system)
        if system in ("gb", "gbc", "gba"):
            gbc = self.cfg.get("gb_colors", "auto")
            opts["mgba_gb_model"] = "Autodetect"
            if gbc == "original":
                opts["mgba_gb_model"] = "DMG"
                opts["mgba_gb_colors"] = "DMG Green"
            elif gbc == "sgb":
                opts["mgba_gb_model"] = "SGB"
                opts["mgba_sgb_borders"] = "ON"
            opts["mgba_color_correction"] = "Auto" if self.cfg.get("color_correction") else "OFF"
        if system == "nds":
            opts["melonds_screen_layout1"] = self.cfg.get("nds_layout", "top-bottom")
        self.ext_options(opts)
        opts.update(self.cfg["core_options"].get(core_name, {}))
        return opts

    def start(self):
        errors = []
        for fallback in (False, True):
            path = roms.core_path(RES, self.game.system, fallback)
            if fallback and path == roms.core_path(RES, self.game.system, False):
                break
            core = None
            try:
                cname = os.path.basename(path).replace("_libretro.dll", "")
                core = Core(path, DIRS["system"], DIRS["saves"],
                            self.options_for(self.game.system, cname), log=self.log)
                core.short_name = cname
                core.load_game(self.load_path)
                self.core = core
                self.fallback_used = fallback
                break
            except (CoreError, OSError) as exc:
                errors.append(str(exc))
                if core is not None:
                    try:
                        core.close()
                    except Exception:
                        pass
        if self.core is None:
            raise CoreError("; ".join(errors) or t("No emulation core available"))
        self._load_sram()
        self.ext_started()
        if self.cheats:
            self.core.set_cheats(self.cheats)
        g = self.cfg.game(self.game.stem)
        g["launches"] = g.get("launches", 0) + 1
        g["last"] = time.time()

    # ------------------------------------------------------------ running
    def count_audio(self, n):
        """Measures the true frame rate through the amount of sound (some cores report it inaccurately)."""
        if self.effective_fps is not None:
            return
        self._audio_samples += n

    def after_frame(self, measure=True):
        self.frame_count += 1
        self.ext_frame()
        if measure and self.effective_fps is None:
            self._audio_frames += 1
            if self._audio_frames == 30:
                self._audio_samples = 0  # ignore the start-up phase
            if self._audio_frames == 150 and self._audio_samples > 0:
                self._audio_frames = 120
                spf = self._audio_samples / self._audio_frames
                eff = self.core.sample_rate / spf
                nominal = self.core.fps
                if abs(eff - nominal) / nominal > 0.004 and 20 < eff < 120:
                    self.effective_fps = eff
                    self.fps_corrected = True
                    self.log(f"Frame rate corrected: {nominal:.3f} -> {eff:.3f}")
                else:
                    self.effective_fps = nominal
        if self.rewind_interval and self.cfg.get("rewind"):
            self._rw_counter += 1
            if self._rw_counter >= self.rewind_interval:
                self._rw_counter = 0
                self._push_rewind()

    @property
    def fps(self):
        return self.effective_fps or self.core.fps

    # ------------------------------------------------------------ rewind
    def _push_rewind(self):
        st = self.core.serialize()
        if not st:
            self.rewind_interval = 0
            return
        c = zlib.compress(st, 1)
        self.rewind_buf.append(c)
        self.rewind_bytes += len(c)
        while self.rewind_bytes > self.rewind_budget and self.rewind_buf:
            self.rewind_bytes -= len(self.rewind_buf.popleft())

    def rewind_step(self) -> bool:
        if not self.rewind_buf:
            return False
        c = self.rewind_buf.pop()
        self.rewind_bytes -= len(c)
        self.core.unserialize(zlib.decompress(c))
        return True

    def rewind_seconds(self):
        if not self.rewind_interval:
            return 0
        return len(self.rewind_buf) * self.rewind_interval / self.fps

    def clear_rewind(self):
        self.rewind_buf.clear()
        self.rewind_bytes = 0

    # ------------------------------------------------------------ battery save
    def _load_sram(self):
        if os.path.isfile(self.sram_path):
            with open(self.sram_path, "rb") as fh:
                data = fh.read()
            if self.core.write_sram(data):
                self.log(f"Save file loaded: {os.path.basename(self.sram_path)}")
        cur = self.core.read_sram()
        self._sram_hash = hashlib.md5(cur, usedforsecurity=False).digest() if cur else None
        rtc = self.core.memory(RETRO_MEMORY_RTC)         # real-time clock, kept in a file of its own
        if rtc is not None and os.path.isfile(self.rtc_path):
            with open(self.rtc_path, "rb") as fh:
                data = fh.read()
            C.memmove(rtc, data, min(len(rtc), len(data)))

    def _save_rtc(self):
        rtc = self.core.memory(RETRO_MEMORY_RTC) if self.core else None
        if rtc is not None:
            _atomic_write(self.rtc_path, bytes(rtc))

    def _backup_sram(self):
        """Before the first change in a session: dated copy (at most 10 per game)."""
        bdir = os.path.join(DIRS["saves"], brand.BACKUP_FOLDER)
        os.makedirs(bdir, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        shutil.copy2(self.sram_path, os.path.join(bdir, f"{self.game.stem}_{stamp}.srm"))
        n = len(self.game.stem) + 1 + len(stamp) + 4     # exactly <stem>_<stamp>.srm, not other games
        olds = sorted(f for f in os.listdir(bdir) if f.startswith(self.game.stem + "_") and len(f) == n)
        for f in olds[:-BACKUPS]:
            try:
                os.remove(os.path.join(bdir, f))
            except OSError:
                pass

    def flush_sram(self, force=False):
        """Writes the battery save if it has changed. Returns True after writing."""
        if self.core is None:
            return False
        now = time.monotonic()
        if not force and now - self._last_sram_check < 1.5:
            return False
        self._last_sram_check = now
        cur = self.core.read_sram()
        if not cur:
            return False
        h = hashlib.md5(cur, usedforsecurity=False).digest()
        if h == self._sram_hash and os.path.isfile(self.sram_path):
            return False
        # never write empty memory (and never replace an existing save with it)
        if cur.count(0) == len(cur) or cur.count(0xFF) == len(cur):
            self._sram_hash = h
            return False
        if os.path.isfile(self.sram_path) and not self._sram_backup_done:
            try:
                self._backup_sram()
            except OSError as exc:
                self.log(f"Backup copy failed: {exc}")
            self._sram_backup_done = True
        _atomic_write(self.sram_path, cur)
        self._sram_hash = h
        self._save_rtc()
        return True

    # ------------------------------------------------------------ save states
    def state_path(self, slot):
        name = "auto" if slot == "auto" else f"slot{slot}"
        return os.path.join(DIRS["states"], f"{self.game.stem}.{name}.state")

    def save_state(self, slot, thumb_png: bytes | None = None) -> bool:
        st = self.core.serialize()
        if not st:
            return False
        meta = json.dumps({"time": time.time(), "core": self.core.short_name, "version": self.core.version,
                           "frames": self.frame_count}).encode()
        blob = STATE_MAGIC + len(meta).to_bytes(4, "little") + meta + zlib.compress(st, 3)
        path = self.state_path(slot)
        _atomic_write(path, blob)
        if thumb_png:
            _atomic_write(path + ".png", thumb_png)
        return True

    def load_state(self, slot) -> bool:
        info = read_state_meta(self.state_path(slot))
        if info is None:
            return False
        meta, data = info
        if meta.get("core") and meta["core"] != self.core.short_name:
            raise CoreError(t("This save state belongs to a different emulation core."))
        ok = self.core.unserialize(data)
        if ok:
            self.clear_rewind()
        return ok

    # ------------------------------------------------------------ cheats
    def _cheat_path(self):
        return os.path.join(DIRS["cheats"], self.game.stem + ".json")

    def _load_cheats(self):
        try:
            with open(self._cheat_path(), encoding="utf-8") as fh:
                d = json.load(fh)
            return [c for c in d if isinstance(c, dict)] if isinstance(d, list) else []
        except (OSError, ValueError):
            return []

    def save_cheats(self):
        _atomic_write(self._cheat_path(), json.dumps(self.cheats, indent=1, ensure_ascii=False).encode("utf-8"))
        if self.core:
            self.core.set_cheats(self.cheats)

    # ------------------------------------------------------------ end
    def close(self, playtime=0.0):
        try:
            self.ext_close()
            self.flush_sram(force=True)
            self._save_rtc()
        finally:
            g = self.cfg.game(self.game.stem)
            g["playtime"] = g.get("playtime", 0) + playtime
            if self.core:
                self.core.close()
                self.core = None


def read_state_meta(path):
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as fh:
        blob = fh.read()
    if not blob.startswith(MAGICS):
        return {}, blob
    n = int.from_bytes(blob[_HEAD:_HEAD + 4], "little")
    meta = json.loads(blob[_HEAD + 4:_HEAD + 4 + n].decode())
    return meta, zlib.decompress(blob[_HEAD + 4 + n:])


def state_time(path):
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096)
        if head.startswith(MAGICS):
            n = int.from_bytes(head[_HEAD:_HEAD + 4], "little")
            return json.loads(head[_HEAD + 4:_HEAD + 4 + n].decode()).get("time")
    except (OSError, ValueError):
        pass
    return os.path.getmtime(path)


Session = extensions.extend("Session", Session)
