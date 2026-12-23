"""Window, game loop, input and drawing of the running game."""
from __future__ import annotations

import copy
import datetime as dt
import io
import os
import sys
import time
import traceback

os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ["SDL_RENDER_SCALE_QUALITY"] = "1"
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "0")

import numpy as np
import pygame
from pygame._sdl2 import controller as sdl_ctrl
from pygame._sdl2.video import Renderer, Texture, Window

from . import brand, extensions, i18n, roms, ui
from .audio import AudioOut
from .config import DIRS, FF_STEPS, GAME_BUTTONS, HOTKEYS, RES, SLOTS, Config, file_lock
from .gamepads import Gamepads, configure_sdl
from .gfx import Canvas, font_for
from .i18n import t
from .library import Library
from .libretro import JOY, frame_rgb
from .menus import NDS_LAYOUTS, SWAPPED, Menus
from .session import Session, state_time
from .timing import FastForwardClock
from .ui import MenuStack

SWAP = {"top-bottom": "bottom-top", "bottom-top": "top-bottom", "left-right": "right-left",
        "right-left": "left-right", "largescreen-top": "largescreen-bottom",
        "largescreen-bottom": "largescreen-top", "hybrid-top": "hybrid-bottom",
        "hybrid-bottom": "hybrid-top", "top": "bottom", "bottom": "top"}
# option of a core that selects the layout -> translation of our values (None = the same values)
LAYOUT_OPTIONS = {"melonds_screen_layout1": None}
LOG_PATH = os.path.join(DIRS["logs"], "emulator.log")
LOG_LIMIT = 2_000_000


def log(msg):
    line = f"{dt.datetime.now():%H:%M:%S} {msg}"
    try:
        print(line)
    except (OSError, ValueError, AttributeError):
        pass
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def fmt_time(sec):
    sec = int(sec or 0)
    h, m = sec // 3600, (sec // 60) % 60
    return t("{h} h {m} min", h=h, m=f"{m:02d}") if h else t("{m} min", m=m)


def fmt_date(ts):
    if not ts:
        return t("never")
    return dt.datetime.fromtimestamp(ts).strftime(t("%Y-%m-%d %H:%M"))


def surf_from_rgb(arr):
    arr = np.ascontiguousarray(arr)
    return pygame.image.frombuffer(arr.tobytes(), (arr.shape[1], arr.shape[0]), "RGB")


def png_bytes(surf):
    b = io.BytesIO()
    pygame.image.save(surf, b, "x.png")
    return b.getvalue()


class BaseApp(Library, Menus):
    fmt_time, fmt_date = staticmethod(fmt_time), staticmethod(fmt_date)
    log = staticmethod(log)

    # ================================================================ hooks for add-ons
    def ext_init(self):
        """End of __init__, before a game from the command line is started."""

    def ext_poll(self):
        """Once per main loop."""

    def ext_busy(self):
        """True while an add-on shows its own screen; the game is stopped then."""
        return False

    def ext_draw(self):
        """Draw the own screen of the add-on (only if ext_busy())."""

    def ext_overlay(self):
        """Draw over the running game."""

    def ext_start(self, game, resume):
        """Before a game starts; returns the game, or None to cancel the start."""
        return game

    def ext_prepare(self, session):
        """The session exists, but has not been started yet."""

    def ext_started(self, session):
        """The core is running, saved states are not loaded yet."""

    def ext_running(self, session):
        """The start is complete."""

    def ext_stop(self):
        """Before a game is closed."""

    def ext_joypad(self, joy):
        """Change the buttons of this frame; None = do not run a frame."""
        return joy

    def ext_frames(self):
        """After a group of emulated frames."""

    def ext_states_blocked(self):
        """True forbids saving and loading states."""
        return False

    def ext_ask_quit(self):
        """True keeps the program open (for example to ask first)."""
        return False

    def ext_shutdown(self):
        pass

    def ext_keydown(self, ev):
        """True if the add-on has handled the key (only if ext_busy())."""
        return False

    def ext_click(self, pos, button):
        pass

    def ext_pad(self, pressed):
        pass

    def ext_pad_elsewhere(self):
        """True while the controller belongs to another program."""
        return False

    # ================================================================ start
    def __init__(self, autostart: str | None = None, hidden=False):
        self.cfg = Config()
        i18n.set_language(self.cfg.get("language", "auto"))
        configure_sdl()
        pygame.init()
        sdl_ctrl.init()
        w, h = self._window_size()
        self.win = Window(brand.NAME, size=(w, h), resizable=True, hidden=True)
        self.win.minimum_size = (640, 480)
        self.hidden = hidden
        self.shown = False
        self.size = tuple(self.win.size)
        self.thumbs, self._text_cache = {}, {}
        self.renderer = self.canvas = None
        self._make_renderer()
        self._set_icon()
        self.audio = AudioOut(self.cfg["volume"], self.cfg.get("audio_latency", 64))
        if self.audio.error:
            log(f"Audio not available: {self.audio.error}")
        self.menus = MenuStack()
        self.session: Session | None = None
        self.save_lock = None
        self.osd = []                    # (text, end)
        self.lib_init()
        self.sel = 0
        self.games = self.scan_games()
        for i, g in enumerate(self.games):
            if g.stem == self.cfg.get("last_game"):
                self.sel = i
        self.gamepads = Gamepads(self.cfg, self.message)
        self.controllers = self.gamepads.devices
        self.pad_setup = None
        self._pad_chord = False
        self._pad_blocked = set()
        self._pad_wait_neutral = False
        self._open_controllers()
        self.running = True
        self.paused = False
        self.ff_toggle = False
        self.next_t = time.perf_counter()
        self.ff_clock = FastForwardClock()
        self.display_hz = 60
        self._ff_display_div = 1
        self._frame_cost = 0.001
        self.frame_tex = self.frame_tex_key = None
        self.lcd_tex = self.lcd_key = None
        self.ui_dirty = True
        self.last_draw = time.perf_counter()
        self.prev_pad = set()
        self.keys_down = set()
        self.nav_repeat = (None, 0.0)
        self.mouse_down = False
        self.mouse_pos = (-1, -1)
        self.last_mouse_move = time.monotonic()
        self.game_rect = pygame.Rect(0, 0, 1, 1)
        self.play_start = None
        self.fps_counter = [0, time.perf_counter(), 0.0]
        self.turbo_phase = 0
        self.focus = True
        self.loop_times = []
        self.vsync_locked = False
        self.vsync_div = 1
        self.vsync_count = 0
        self._update_repeat()
        self.ext_init()
        self._render()
        self._show()
        if autostart:
            self.open_path(autostart)

    def _window_size(self):
        """Saved size, limited to the screen."""
        w, h = self.cfg.get("window", [1280, 860])[:2]
        try:
            sizes = pygame.display.get_desktop_sizes()
            mw, mh = max(s[0] for s in sizes), max(s[1] for s in sizes)
        except (pygame.error, ValueError):
            mw, mh = 1920, 1080
        return max(640, min(int(w), mw)), max(480, min(int(h), mh - 60))

    def _show(self):
        if self.hidden or self.shown:
            return
        self.shown = True
        self.win.show()
        if self.cfg.get("maximized"):
            self.win.maximize()
        if self.cfg.get("fullscreen"):
            self.win.set_fullscreen(True)
        self.win.focus()

    def open_path(self, path):
        """Start a game file, also one outside the library. A part of a file name works as well."""
        if os.path.isfile(path) and roms.is_game(path):
            path = os.path.abspath(path)
            same = os.path.normcase(os.path.realpath(path))
            game = next((g for g in self.games if os.path.normcase(os.path.realpath(g.path)) == same), None)
            if game is None:
                extra = self.cfg.setdefault("extra_files", [])
                if path not in extra:
                    extra.append(path)
                self.rescan()
                game = next((g for g in self.games if g.path == path), None)
        else:
            game = next((g for g in self.games if path.lower() in g.filename.lower()), None)
        if game is None:
            self.message(t("This file is not a supported game: {name}", name=os.path.basename(path)), 6)
            return
        self.sel = self.games.index(game)
        self.lib_changed()
        self.start_game(game, resume=True)

    def _make_renderer(self):
        self.frame_tex = self.frame_tex_key = self.lcd_tex = self.lcd_key = None
        self._text_cache.clear()
        self.thumbs.clear()
        self._preview_tex = None
        self.canvas = None
        self.renderer = None             # release the old one first
        self.renderer = Renderer(self.win, accelerated=1, vsync=bool(self.cfg.get("vsync", True)))
        self.canvas = Canvas(self.renderer)
        self.ui_dirty = True

    def _set_icon(self):
        try:
            self.win.set_icon(pygame.image.load(os.path.join(RES, "assets", "icon-256.png")))
        except (pygame.error, OSError):
            pass

    def _open_controllers(self):
        self.gamepads.scan()

    # ================================================================ helpers
    def message(self, msg, secs=2.5):
        log("OSD: " + str(msg))
        now = time.monotonic()
        self.osd = [(m, e) for m, e in self.osd if e > now][-3:]
        self.osd.append((str(msg), now + secs))
        self.ui_dirty = True

    @property
    def scale(self):
        """Size of the interface: grows with the window, but slower than the window itself."""
        W, H = self.size
        k = min(W / 1280, H / 800)
        k = 1 + (k - 1) * .72 if k > 1 else max(.8, k)
        return k * float(self.cfg.get("ui_size", 1.0) or 1.0)

    def set_cfg(self, key, value):
        self.cfg[key] = value
        self.ui_dirty = True
        if key == "volume":
            self.audio.volume = value
        elif key == "fullscreen":
            if value:
                self.win.set_fullscreen(True)
            else:
                self.win.set_windowed()
        elif key == "vsync":
            self._make_renderer()
            self._update_vsync_lock()
        elif key == "audio_latency":
            self.audio.close()
            self.audio = AudioOut(self.cfg["volume"], value)
            if self.session:
                self.audio.set_input_rate(self.session.core.sample_rate)
        elif key == "rewind" and not value and self.session:
            self.session.clear_rewind()
        self.cfg.save()

    def _update_repeat(self):
        """Key repeat for lists, not for the game."""
        if self.menus.open or self.session is None:
            pygame.key.set_repeat(280, 45)
        else:
            pygame.key.set_repeat(0)

    def after_dialog(self):
        """After a Windows dialog: forget keys and clicks that were meant for it."""
        self.keys_down.clear()
        self.next_t = time.perf_counter()
        self.ui_dirty = True

    @staticmethod
    def clipboard():
        try:
            return (pygame.scrap.get_text() or "").replace("\r", "").replace("\0", "")
        except (pygame.error, AttributeError, UnicodeError):
            return ""

    # ================================================================ game
    @staticmethod
    def second_game(game):
        """The same game with a save file of its own."""
        g = copy.copy(game)
        g.stem += " [2]"
        g.name += " · 2"
        return g

    def _lock_save(self, game):
        lock = file_lock(os.path.join(DIRS["logs"], game.stem + ".lock"), wait=0)
        lock.__enter__()
        return lock if lock.ok else None

    def free_save(self, game):
        """Two windows must never write the same save file: the second one gets its own."""
        self._unlock_save()
        self.save_lock = self._lock_save(game)
        if self.save_lock:
            return game
        second = self.second_game(game)
        self.save_lock = None if game.stem.endswith(" [2]") else self._lock_save(second)
        if self.save_lock is None:
            self.message(t("{name} is already running in another window", name=game.name), 6)
            return None
        self.message(t("Already running in another window – a second save file is used here"), 7)
        return second

    def _unlock_save(self):
        lock, self.save_lock = self.save_lock, None
        if lock:
            lock.__exit__()
            try:
                os.remove(lock.path)
            except OSError:
                pass

    def start_game(self, game, resume=False):
        game = self.ext_start(game, resume)
        if game is None:
            return
        self.menus.clear()
        self.stop_game()
        chosen, game = game, self.free_save(game)
        if game is None:
            return
        if game is not chosen:
            resume = os.path.isfile(self._auto_path(game))
        self.message(t("Starting {name} …", name=game.name), 1.2)
        self._render()
        s = None
        try:
            s = Session(game, self.cfg, log=log)
            self.ext_prepare(s)
            s.start()
            self.ext_started(s)
        except Exception as exc:
            log(traceback.format_exc())
            if s is not None and s.core is not None:
                s.core.close()
            self._unlock_save()
            self._update_repeat()
            self.message(t("The game could not be started: {error}", error=exc), 8)
            return
        self.session = s
        if chosen in self.games:
            self.sel = self.games.index(chosen)
        core = s.core
        self.audio.set_input_rate(core.sample_rate)
        core.audio_sink = self._audio_sink
        if s.fallback_used:
            self.message(t("Note: a replacement core is used"), 4)
        if resume and os.path.isfile(s.state_path("auto")):
            try:
                if s.load_state("auto"):
                    self.message(t("Resumed where you left off"))
            except Exception as exc:
                self.message(t("Could not resume: {error}", error=exc), 4)
        self.cfg["last_game"] = game.stem
        self.cfg.save()
        self.paused = False
        self.ff_toggle = False
        self.ff_clock.reset()
        self._ff_display_div = 1
        self._frame_cost = 0.001
        self.next_t = time.perf_counter()
        self.play_start = time.monotonic()
        self.frame_tex = None
        self.loop_times = []
        if self.search_focus:
            self.focus_search(False)
        self._update_vsync_lock()
        self._update_repeat()
        self.win.title = f"{game.name} – {brand.NAME}"
        self.ext_running(s)
        log(f"started: {game.filename} with {core.name} {core.version}, "
            f"{core.fps:.3f} fps, {core.sample_rate:.0f} Hz")

    def _update_vsync_lock(self):
        self.vsync_locked = False
        try:
            idx = getattr(self.win, "display_index", 0)
            rates = pygame.display.get_desktop_refresh_rates()
            hz = rates[idx] if rates and 0 <= idx < len(rates) else 0
        except (pygame.error, AttributeError):
            hz = 0
        self.display_hz = hz if 30 <= hz <= 500 else 60
        if not (self.session and self.cfg.get("vsync")):
            return
        fps = self.session.fps
        self.vsync_div = 1
        self.vsync_count = 0
        self.loop_times = []
        if hz:
            n = max(1, round(hz / fps))
            if abs(hz / n - fps) / fps < 0.008:          # the audio rate control compensates up to 1 %
                self.vsync_locked = True                 # e.g. 60 Hz (every picture) or 120 Hz (every second one)
                self.vsync_div = n
        log(f"monitor {hz} Hz, game {fps:.2f} fps -> "
            f"{f'locked to vsync (1/{self.vsync_div})' if self.vsync_locked else 'timed'}")

    def _audio_sink(self, frames):
        s = self.session
        if s is None:
            return
        s.count_audio(len(frames))
        if self._audio_on:
            self.audio.push(frames)

    _audio_on = True

    def stop_game(self, save_resume=True):
        s = self.session
        if s is None:
            return
        self.ext_stop()
        playtime = time.monotonic() - self.play_start if self.play_start is not None else 0.0
        self.play_start = None
        try:
            if save_resume and self.cfg.get("resume"):
                thumb = self._frame_png()
                s.save_state("auto", thumb)
                if thumb:
                    with open(os.path.join(DIRS["covers"], s.game.stem + ".png"), "wb") as fh:
                        fh.write(thumb)
                    self.forget_thumb(s.game)
        except Exception as exc:
            log(f"saving the current moment failed: {exc}")
        try:
            s.close(playtime)
        except Exception as exc:
            log(f"closing failed: {exc}")
        self.session = None
        self._unlock_save()
        self.audio.clear()
        self.cfg.save()
        self.win.title = brand.NAME
        pygame.mouse.set_visible(True)
        self._preview_tex = None
        self._update_repeat()
        self.lib_changed()

    def _frame_surface(self):
        s = self.session
        if s and s.core and s.core.frame is not None:
            return surf_from_rgb(frame_rgb(s.core.frame))
        return None

    def _frame_png(self):
        surf = self._frame_surface()
        return png_bytes(surf) if surf else None

    # ---------------------------------------------------------------- input state
    def _pad_names(self):
        names = self.gamepads.poll()
        self._pad_blocked.intersection_update(names)
        if not self.focus:                               # the game goes on, input only in the active window
            return set()
        if self._pad_wait_neutral:
            self._pad_wait_neutral = bool(names)
            return set()
        return names - self._pad_blocked

    def _held(self, action, keys, pad):
        for k in self.cfg["keys"].get(action, []):
            try:
                if keys[pygame.key.key_code(k)]:
                    return True
            except (ValueError, IndexError):
                pass
        return any(n in pad for n in self.cfg["pad"].get(action, []))

    def _poll_joypad(self, pad):
        keys = pygame.key.get_pressed()
        m = 0
        if self.focus:
            for b in GAME_BUTTONS:
                if self._held(b, keys, pad):
                    m |= 1 << JOY[b]
            self.turbo_phase = (self.turbo_phase + 1) % 6
            if self.turbo_phase < 3:
                if self._held("TURBO_A", keys, pad):
                    m |= 1 << JOY["A"]
                if self._held("TURBO_B", keys, pad):
                    m |= 1 << JOY["B"]
            if self._held("MIC", keys, pad):
                m |= 1 << JOY["L3"]
        return m, keys

    def _actions_for_key(self, key):
        name = pygame.key.name(key)
        return [a for a, ks in self.cfg["keys"].items() if name in ks]

    def _actions_for_pad(self, name):
        return [a for a, ns in self.cfg["pad"].items() if name in ns]

    def hotkey(self, a):
        s = self.session
        if a == "MENU":
            self.open_game_menu() if s else self.open_settings()
            return
        if a == "FULLSCREEN":
            self.set_cfg("fullscreen", not self.cfg.get("fullscreen"))
            return
        if s is None:
            return
        if a == "FF_TOGGLE":
            self.ff_toggle = not self.ff_toggle
            self.message(t("Fast-forward on ({speed})", speed=self._ff_label()) if self.ff_toggle
                         else t("Normal speed"), 1.2)
        elif a in ("FF_FASTER", "FF_SLOWER"):
            self.change_speed(1 if a == "FF_FASTER" else -1)
        elif a == "QSAVE":
            self.save_slot(self._slot())
        elif a == "QLOAD":
            self.load_slot(self._slot())
        elif a in ("SLOT_NEXT", "SLOT_PREV"):
            g = self.cfg.game(s.game.stem)
            g["slot"] = (g.get("slot", 1) + (1 if a == "SLOT_NEXT" else -1) - 1) % SLOTS + 1
            when = state_time(s.state_path(g["slot"]))
            self.message(t("Slot {slot}", slot=g["slot"]) + f" ({fmt_date(when) if when else t('empty')})", 1.5)
        elif a == "SCREENSHOT":
            self.screenshot()
        elif a == "PAUSE":
            self.paused = not self.paused
            self.message(t("Paused") if self.paused else t("Continue"), 1.0)
            self.next_t = time.perf_counter()
        elif a == "FRAME_ADVANCE":
            self.paused = True
            self._run_frames(1, audio=False)
            self.ui_dirty = True
        elif a == "LAYOUT":
            self.cycle_layout(1)
        elif a == "SWAP":
            self.swap_screens()

    def _slot(self):
        return self.cfg.game(self.session.game.stem).get("slot", 1)

    def _ff_label(self, sp=None):
        sp = int(self.cfg.get("ff_speed", 4)) if sp is None else sp
        return f"{sp}×" if sp else "max."

    def change_speed(self, d):
        """+/-: change the speed while playing. Below 2x = normal speed (fast-forward off)."""
        sp = int(self.cfg.get("ff_speed", 4))
        i = FF_STEPS.index(sp) if sp in FF_STEPS else 2
        if d > 0:
            if self.ff_toggle:
                i = min(len(FF_STEPS) - 1, i + 1)
            self.ff_toggle = True
        else:
            if not self.ff_toggle or i == 0:
                self.ff_toggle = False
                self.message(t("Normal speed"), 1.2)
                return
            i -= 1
        self.cfg["ff_speed"] = FF_STEPS[i]
        self.cfg.save()
        self.message(t("Speed {speed}", speed=self._ff_label()), 1.2)

    # digit = save, Ctrl + digit = load (key 0 = slot 10)
    _DIGITS = {getattr(pygame, f"K_{i}"): (i or 10) for i in range(10)}
    _DIGITS.update({getattr(pygame, f"K_KP{i}", None) or getattr(pygame, f"K_KP_{i}"): (i or 10) for i in range(10)})

    def _slot_key(self, ev, mods):
        slot = self._DIGITS.get(ev.key)
        if slot is None or mods & pygame.KMOD_ALT:
            return False
        self.cfg.game(self.session.game.stem)["slot"] = slot
        if mods & pygame.KMOD_CTRL:
            self.load_slot(slot)
        else:
            self.save_slot(slot)
        return True

    # ---------------------------------------------------------------- actions
    def save_slot(self, slot):
        if self.ext_states_blocked():
            return
        try:
            if self.session.save_state(slot, self._frame_png()):
                self.message(t("Saved to slot {slot}", slot=slot))
            else:
                self.message(t("Saving is not possible right now"))
        except Exception as exc:
            self.message(t("Saving failed: {error}", error=exc), 4)

    def load_slot(self, slot):
        if self.ext_states_blocked():
            return
        try:
            if self.session.load_state(slot):
                self.message(t("Save state loaded") if slot == "auto" else t("Slot {slot} loaded", slot=slot))
                self.next_t = time.perf_counter()
            else:
                self.message(t("Slot {slot} is empty", slot=slot))
        except Exception as exc:
            self.message(t("Loading failed: {error}", error=exc), 4)

    def screenshot(self):
        png = self._frame_png()
        if not png:
            return
        name = f"{self.session.game.stem}_{dt.datetime.now():%Y%m%d_%H%M%S}.png"
        try:
            with open(os.path.join(DIRS["screenshots"], name), "wb") as fh:
                fh.write(png)
            self.message(t("Screenshot saved: {name}", name=name), 2.5)
        except OSError as exc:
            self.message(t("Saving failed: {error}", error=exc), 4)

    def set_layout(self, value):
        self.cfg["nds_layout"] = value
        self.cfg.save()
        core = self.session.core if self.session else None
        for key, table in LAYOUT_OPTIONS.items():
            if core and key in core.options:
                core.set_option(key, table.get(value, value) if table else value)
        name = dict(NDS_LAYOUTS + SWAPPED).get(value)
        if name:
            self.message(t("Layout: {name}", name=t(name)), 1.5)
        self.ui_dirty = True

    def cycle_layout(self, d):
        if not self.session or self.session.game.system != "nds":
            return
        vals = [v for v, _ in NDS_LAYOUTS]
        cur = self.cfg.get("nds_layout", "top-bottom")
        base = cur if cur in vals else SWAP.get(cur, "top-bottom")
        self.set_layout(vals[((vals.index(base) if base in vals else 0) + d) % len(vals)])

    def swap_screens(self):
        if self.session and self.session.game.system == "nds":
            self.set_layout(SWAP.get(self.cfg.get("nds_layout", "top-bottom"), "bottom-top"))

    def _to_library(self):
        self.close_menus()
        self.stop_game()

    def quit(self):
        if self.menus.open:
            self.close_menus()
        if not self.ext_ask_quit():
            self.running = False

    # ================================================================ loop
    def run(self):
        try:
            while self.running:
                self.step()
        finally:
            self.shutdown()

    _debug_timing = bool(os.environ.get("EMU_DEBUG_TIMING"))

    def step(self):
        t0 = time.perf_counter()
        self._events()
        self.ext_poll()
        if self.menus.open and self.menus.tooltip_due():
            self.ui_dirty = True
        t1 = time.perf_counter()
        if self.ext_busy():
            self.next_t = time.perf_counter()
            self.ff_clock.reset()
        elif self.session and not self.menus.open and not self.paused and self.focus_ok():
            self._emulate()
        else:
            self.next_t = time.perf_counter()
            self.ff_clock.reset()
            self.audio.clear()
        t2 = time.perf_counter()
        drawn = self._render()
        t3 = time.perf_counter()
        if self._debug_timing and t3 - t0 > 0.035:
            log(f"SLOW: events {1000 * (t1 - t0):.0f} ms, emulation {1000 * (t2 - t1):.0f} ms, "
                f"drawing {1000 * (t3 - t2):.0f} ms")
        if not drawn:
            time.sleep(0.008)                            # nothing moves: save power
        elif not self.cfg.get("vsync") or self.ff_clock.last is not None or self.hidden:
            self._sleep_until_next()

    def focus_ok(self):
        return self.focus or not self.cfg.get("pause_on_focus_loss")

    def _sleep_until_next(self):
        if self.session and not self.menus.open and not self.paused and not self.ext_busy():
            target = self.next_t
        else:
            target = time.perf_counter() + 1 / 60
        while True:
            rem = target - time.perf_counter()
            if rem <= 0:
                break
            if rem > 0.002:
                time.sleep(rem - 0.0015)

    def _emulate(self):
        s = self.session
        now = time.perf_counter()
        keys = pygame.key.get_pressed()
        pad = self._pad_names()
        ff = self.ff_toggle or self._held("FF_HOLD", keys, pad)
        slow = self._held("SLOWMO", keys, pad)
        rewind = self._held("REWIND", keys, pad) and s.rewind_interval and self.cfg.get("rewind")
        ft = 1.0 / s.fps
        if slow:
            ft /= max(0.1, float(self.cfg.get("slowmo_speed", 0.5)))

        if ff and not rewind:
            self._rewinding = False
            speed = int(self.cfg.get("ff_speed", 4))
            load = speed / ft * self._frame_cost
            # At heavy speeds use a stable 60-90 Hz divisor of the display.
            # Larger CPU slices then preserve more speed without long stalls.
            if speed <= 0 or load > 0.75:
                self._ff_display_div = min(max(1, int(self.display_hz / 60)),
                                           max(1, int(np.ceil(self.display_hz / 90))))
            elif load < 0.5:
                self._ff_display_div = 1
            period = self._ff_display_div / self.display_hz
            if self.ff_clock.last is None:
                self.audio.clear()
            due = self.ff_clock.frames_due(now, 1.0 / ft, speed, period)
            # Reserve time for rendering/events; check the deadline after EACH
            # emulated frame, rather than after a whole speed-sized packet.
            budget = min(0.014, period * 0.82)
            self.next_t = now + period
            if due:
                executed = self._run_frames(due, audio=False, deadline=now + budget)
                self.ff_clock.complete(due, executed)
            return
        if self.ff_clock.last is not None:
            self.ff_clock.reset()
            self.next_t = now
            self.vsync_count = 0

        # How many emulated frames are due?
        if self.vsync_locked and not slow:
            self.vsync_count += 1
            due = 1 if self.vsync_count >= self.vsync_div else 0
            if due:
                self.vsync_count = 0
            self.next_t = now + ft
            # Safety: if vsync does not block (e.g. another monitor), switch to the timer
            self.loop_times.append(now)
            if len(self.loop_times) > 90:
                self.loop_times.pop(0)
                avg = (self.loop_times[-1] - self.loop_times[0]) / (len(self.loop_times) - 1)
                if avg * self.vsync_div < ft * 0.85:
                    self.vsync_locked = False
                    log("vsync does not block - using the timer")
        else:
            due = 0
            while self.next_t <= now and due < 4:
                due += 1
                self.next_t += ft
            if now - self.next_t > 0.2:
                self.next_t = now + ft
        if due == 0:
            return
        if rewind:
            stepped = False
            for _ in range(due):
                stepped = s.rewind_step() or stepped
            if stepped:
                self._audio_on = False
                s.core.want_video = True
                s.core.joypad = 0
                s.core.run()
                self._audio_on = True
            self._rewinding = stepped
            return
        self._rewinding = False
        self._run_frames(due, audio=True)

    _rewinding = False

    def _run_frames(self, n, audio=True, video=True, deadline=None):
        s = self.session
        core = s.core
        joy, _ = self._poll_joypad(self._pad_names())
        joy = self.ext_joypad(joy)
        if joy is None:
            return 0
        self._audio_on = audio
        pointer = self._pointer()
        executed = 0
        for i in range(n):
            started = time.perf_counter() if deadline is not None else 0
            core.joypad = joy
            core.pointer = pointer
            # A time-limited batch can end on any frame. Keep the latest image
            # in RAM; only _draw_game uploads it to the GPU once per display.
            core.want_video = video and (deadline is not None or i == n - 1)
            core.run()
            s.after_frame()
            self.fps_counter[0] += 1
            executed += 1
            if deadline is not None:
                now = time.perf_counter()
                self._frame_cost = self._frame_cost * 0.8 + (now - started) * 0.2
                if now + self._frame_cost >= deadline:
                    break
        self._audio_on = True
        self.ext_frames()
        if s.fps_corrected:
            s.fps_corrected = False
            self.audio.trim()
            self._update_vsync_lock()
        for m in core.messages:
            log(f"core: {m}")
        core.messages.clear()
        if s.flush_sram():
            log("save file written")
        return executed

    def _pointer(self):
        r = self.game_rect
        mx, my = self.mouse_pos
        if self.session.game.system != "nds" or not self.mouse_down or not r.collidepoint(mx, my) or r.w < 2 or r.h < 2:
            return (0, 0, 0)
        return (int((mx - r.x) / r.w * 65534 - 32767), int((my - r.y) / r.h * 65534 - 32767), 1)

    # ================================================================ events
    def _events(self):
        for ev in pygame.event.get():
            k = ev.type
            if k in (pygame.QUIT, pygame.WINDOWCLOSE):
                if not self.ext_ask_quit():
                    self.running = False
            elif k in (pygame.WINDOWRESIZED, pygame.WINDOWSIZECHANGED):
                self._resized()
            elif k == pygame.WINDOWMAXIMIZED:
                self.cfg["maximized"] = True
                self._resized()
            elif k == pygame.WINDOWRESTORED:
                self.cfg["maximized"] = False
                self._resized()
            elif k in (pygame.WINDOWEXPOSED, pygame.WINDOWSHOWN):
                self.ui_dirty = True
            elif k == getattr(pygame, "WINDOWDISPLAYCHANGED", -1):
                self._update_vsync_lock()
                self.ff_clock.reset()
                self.ui_dirty = True
            elif k == pygame.WINDOWFOCUSLOST:
                self.focus = False
                self._pad_wait_neutral = True
                self.prev_pad.clear()
                self.keys_down.clear()
                self.mouse_down = False
                self.nav_repeat = (None, 0.0)
                self.ui_dirty = True
            elif k == pygame.WINDOWFOCUSGAINED:
                self.focus = True
                self._pad_wait_neutral = True
                self.next_t = time.perf_counter()
                self.ui_dirty = True
            elif k == pygame.WINDOWLEAVE:
                self.mouse_pos = (-1, -1)
                self._hover_key = None
                self.ui_dirty = True
            elif k in (pygame.CONTROLLERDEVICEADDED, pygame.JOYDEVICEADDED):
                self.gamepads.add(ev.device_index)
                self._devices_changed()
            elif k in (pygame.CONTROLLERDEVICEREMOVED, pygame.JOYDEVICEREMOVED):
                self.gamepads.remove(ev.instance_id)
                if self.pad_setup and self.pad_setup["device"].instance_id == ev.instance_id:
                    self._cancel_pad_setup()
                self._devices_changed()
            elif k == pygame.DROPFILE:
                self.open_path(ev.file)
            elif k == pygame.KEYDOWN:
                repeat = ev.key in self.keys_down
                self.keys_down.add(ev.key)
                self._keydown(ev, repeat)
            elif k == pygame.KEYUP:
                self.keys_down.discard(ev.key)
            elif k == pygame.TEXTINPUT:
                if self.menus.textinput:
                    self.menus.textinput["text"] += ev.text
                    self.ui_dirty = True
                elif self.search_focus and not self.menus.open:
                    self.set_search(self.search + ev.text)
            elif k == pygame.MOUSEMOTION:
                self.mouse_pos = ev.pos
                self.last_mouse_move = time.monotonic()
                pygame.mouse.set_visible(True)
                if self.menus.open:
                    old, box = self.menus.top.hover, self.menus.close_btn
                    was = box and box.collidepoint(self.menus.mouse_xy)
                    self.menus.mouse(ev.pos)
                    if old != self.menus.top.hover or self.menus.top.tip_shown \
                            or was != (box and box.collidepoint(ev.pos)):
                        self.ui_dirty = True
                elif not self.session:
                    self.lib_hover(ev.pos)
            elif k == pygame.MOUSEBUTTONDOWN:
                self.mouse_pos = ev.pos
                self._mousedown(ev)
            elif k == pygame.MOUSEBUTTONUP and ev.button == 1:
                self.mouse_down = False
            elif k == pygame.MOUSEWHEEL:
                y = getattr(ev, "precise_y", ev.y) or ev.y
                if self.menus.open:
                    if not (self.menus.capture or self.menus.textinput):
                        self.menus.mouse(self.mouse_pos, wheel=y * 92 * self.scale)
                        self.ui_dirty = True
                elif not self.session and self.games:
                    self.lib_wheel(y)
        self._pad_events()

    def _resized(self):
        self.size = tuple(self.win.size)
        self.ui_dirty = True
        if not self.cfg.get("fullscreen") and not self.cfg.get("maximized"):
            self.cfg["window"] = list(self.size)

    def _devices_changed(self):
        self.ui_dirty = True
        if self.menus.top:
            self.menus.top.refresh()

    def _mousedown(self, ev):
        self.ui_dirty = True
        if self.ext_busy():
            self.ext_click(ev.pos, ev.button)
        elif ev.button == 1:
            if self.menus.open:
                if not (self.menus.capture or self.menus.textinput):
                    self.menus.mouse(ev.pos, click=True)
                    if not self.menus.open:
                        self._menu_closed()
            elif self.session:
                self.mouse_down = True
            else:
                self.lib_click(ev.pos)
        elif ev.button == 3:
            if self.pad_setup:
                self._cancel_pad_setup()
            elif self.menus.capture:
                self.menus.capture = None
            elif self.menus.textinput:
                self.menus.textinput = None
                pygame.key.stop_text_input()
            elif self.menus.open:
                self.menus.nav("back")
                if not self.menus.open:
                    self._menu_closed()
            elif self.session:
                self.open_game_menu()
            else:
                self.lib_click(ev.pos, 3)

    _MENU_KEYS = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
                  pygame.K_RETURN: "ok", pygame.K_KP_ENTER: "ok", pygame.K_SPACE: "ok", pygame.K_ESCAPE: "back",
                  pygame.K_BACKSPACE: "back", pygame.K_DELETE: "delete", pygame.K_PAGEUP: "pgup",
                  pygame.K_PAGEDOWN: "pgdn", pygame.K_HOME: "home", pygame.K_END: "end", pygame.K_F1: "back"}
    _REPEATABLE = {pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_PAGEUP, pygame.K_PAGEDOWN}

    def _keydown(self, ev, repeat=False):
        mods = pygame.key.get_mods()
        m = self.menus
        self.ui_dirty = True
        if self.pad_setup:
            if ev.key == pygame.K_ESCAPE:
                self._cancel_pad_setup()
            elif ev.key == pygame.K_DELETE and not repeat:
                self._advance_pad_setup(None)
            return
        if m.textinput:
            self._textinput_key(ev, mods, repeat)
            return
        if repeat and ev.key not in self._REPEATABLE and not (self.search_focus and ev.key == pygame.K_BACKSPACE):
            return
        if ev.key == pygame.K_RETURN and mods & pygame.KMOD_ALT:
            self.set_cfg("fullscreen", not self.cfg.get("fullscreen"))
            return
        if self.ext_busy() and self.ext_keydown(ev):
            return
        if m.capture:
            prompt, cb, kind = m.capture
            if ev.key == pygame.K_ESCAPE:
                m.capture = None
            elif ev.key == pygame.K_DELETE:
                m.capture = None
                cb(None)
            elif kind == "key":
                m.capture = None
                cb(pygame.key.name(ev.key))
            return
        if m.open:
            nav = self._MENU_KEYS.get(ev.key)
            if nav:
                m.nav(nav)
                if not m.open:
                    self._menu_closed()
            return
        if self.session:
            if self._slot_key(ev, mods):
                return
            for a in self._actions_for_key(ev.key):
                if a in HOTKEYS:
                    self.hotkey(a)
            return
        self.lib_key(ev, mods)

    def _textinput_key(self, ev, mods, repeat):
        m, ti = self.menus, self.menus.textinput
        if ev.key == pygame.K_BACKSPACE:
            ti["text"] = ti["text"][:-1]
        elif ev.key == pygame.K_v and mods & pygame.KMOD_CTRL:
            ti["text"] += self.clipboard().strip("\n").replace("\n", "+")
        elif repeat:
            return
        elif ev.key == pygame.K_ESCAPE:
            m.textinput = None
            pygame.key.stop_text_input()
        elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            m.textinput = None
            pygame.key.stop_text_input()
            ti["callback"](ti["text"])
            if m.top:
                m.top.refresh()

    def _menu_confirm_right(self):
        """True: the right button confirms, False: the bottom button."""
        mode = self.cfg.get("menu_confirm", "auto")
        if mode in ("right", "bottom"):
            return mode == "right"
        names = " ".join(d.name.lower() for d in self.controllers.values())
        # names reported by controllers whose confirm button is on the right
        return any(k in names for k in ("nintendo", "switch", "joy-con", "pro controller"))

    def _pad_events(self):
        if self.ext_pad_elsewhere():
            self.prev_pad = set()
            self._pad_wait_neutral = True
            return
        pad = self._pad_names()
        pressed = pad - self.prev_pad
        self.prev_pad = pad
        m = self.menus
        now = time.monotonic()
        if not self.focus or self._pad_wait_neutral:
            self.nav_repeat = (None, 0.0)
            return
        if self.pad_setup:
            self._poll_pad_setup()
            return
        if self.ext_busy():
            self.ext_pad(pressed)
            return
        ok_btn, back_btn = ("b", "a") if self._menu_confirm_right() else ("a", "b")
        navmap = {"dpup": "up", "lefty-": "up", "dpdown": "down", "lefty+": "down",
                  "dpleft": "left", "leftx-": "left", "dpright": "right", "leftx+": "right",
                  ok_btn: "ok", "start": "ok", back_btn: "back", "guide": "back"}
        if m.capture:
            prompt, cb, kind = m.capture
            if kind == "pad" and pressed:
                m.capture = None
                cb(sorted(pressed)[0])
                self.ui_dirty = True
            return
        if m.textinput:
            if back_btn in pressed:
                m.textinput = None
                pygame.key.stop_text_input()
                self.ui_dirty = True
            return
        chord = self.gamepads.menu_chord()
        chord_pressed = chord and not self._pad_chord
        self._pad_chord = chord
        if chord_pressed:
            self._pad_blocked.update({"back", "start"})
            if m.open:
                m.nav("back")
                if not m.open:
                    self._menu_closed()
            else:
                self.hotkey("MENU")
            self.ui_dirty = True
            return
        if m.open or not self.session:
            if not m.open:
                navmap.update({"y": "options", "x": "favorite", "leftshoulder": "prev", "rightshoulder": "next",
                               "guide": "settings", back_btn: "none", "triggerleft": "pgup", "triggerright": "pgdn"})
            cmds = list(dict.fromkeys(navmap[n] for n in sorted(pressed) if n in navmap))
            held = sorted({navmap[n] for n in pad if n in navmap and navmap[n] in ("up", "down", "left", "right")})
            if held:
                key, t0 = self.nav_repeat
                if key != held[0]:
                    self.nav_repeat = (held[0], now + 0.35)
                elif now >= t0:
                    if held[0] not in cmds:
                        cmds.append(held[0])
                    self.nav_repeat = (held[0], now + 0.07)
            else:
                self.nav_repeat = (None, 0.0)
            for c in cmds:
                self.ui_dirty = True
                if m.open:
                    m.nav(c)
                    if not m.open:
                        self._menu_closed()
                else:
                    self.lib_nav(c)
                if c not in ("up", "down", "left", "right"):
                    self._pad_blocked.update(pad)
                    break                # one press must not activate the next menu or reach the game
            return
        actions = {a for n in pressed for a in self._actions_for_pad(n) if a in HOTKEYS}
        for action in sorted(actions):
            self.hotkey(action)

    # ================================================================ drawing
    def _render(self):
        """Draws one picture; False if nothing has changed and nothing was drawn."""
        now = time.perf_counter()
        busy = self.ext_busy()
        live = busy or self.session and not self.menus.open and not self.paused and self.focus_ok()
        if not live:
            blink = self.menus.textinput or self.search_focus
            tick = now - self.last_draw > (.25 if blink else .1 if self.osd else 1.0)
            if not (self.ui_dirty or self._moving or tick):
                self._fps_tick()
                return False
        dt_ = min(.05, now - self.last_draw)
        self.last_draw = now
        self.ui_dirty = False
        r, c = self.renderer, self.canvas
        r.draw_color = (0, 0, 0, 255)
        r.clear()
        if busy:
            self.ext_draw()
            self._draw_osd()
        elif self.session:
            self._draw_game()
            if self.menus.open:
                self.menus.draw(c, self.size, self.scale, dt_)
            elif self.paused or not self.focus_ok():
                self._draw_pause()
            self._draw_osd()
        else:
            self.draw_library(c, dt_)
            self.menus.draw(c, self.size, self.scale, dt_)
            self._draw_osd()
        r.present()
        self._fps_tick()
        return True

    @property
    def _moving(self):
        return self.menus.moving or self.session is None and self.lib_scroll.moving

    def _fps_tick(self):
        fc = self.fps_counter
        now = time.perf_counter()
        if now - fc[1] >= 1.0:
            fc[2] = fc[0] / (now - fc[1])
            fc[0] = 0
            fc[1] = now

    def _draw_pause(self):
        (W, H), s, c = self.size, self.scale, self.canvas
        c.fill((0, 0, W, H), (5, 6, 11), 120)
        c.text(t("Paused") if self.paused else t("Paused (window inactive)"), (W / 2, H / 2 - 12 * s), 40 * s,
               ui.TEXT, True, "center")
        c.text(t("P = continue   O = single frame   Esc = menu"), (W / 2, H / 2 + 34 * s), 17 * s, ui.DIM, anchor="center")

    def _draw_game(self):
        s = self.session
        core = s.core
        if core.frame is None:
            return
        W, H = self.size
        fr = core.frame
        h, w = fr.shape[:2]
        soft = self.cfg.get("filter") == "soft"
        if self.frame_tex is None or self.frame_tex_key != (w, h, soft):
            os.environ["SDL_RENDER_SCALE_QUALITY"] = "1" if soft else "0"
            self.frame_tex = Texture(self.renderer, (w, h), streaming=True)
            os.environ["SDL_RENDER_SCALE_QUALITY"] = "1"
            self.frame_tex.blend_mode = 0
            self.frame_tex_key = (w, h, soft)
            core.frame_new = True
        if core.frame_new:
            self.frame_tex.update(pygame.image.frombuffer(fr, (w, h), "BGRA"))
            core.frame_new = False
        fw, fh = core.frame_size
        k = min(W / fw, H / max(1, fh))  # square pixels
        if self.cfg.get("integer_scale"):
            k = max(1, int(k))
        dw, dh = int(fw * k), int(fh * k)
        rect = self.game_rect = pygame.Rect((W - dw) // 2, (H - dh) // 2, dw, dh)
        self.frame_tex.draw(dstrect=rect)
        if self.cfg.get("filter") == "lcd" and dw / fw >= 2.5:
            self._draw_lcd(rect, fw, fh)
        if s.game.system != "nds" and time.monotonic() - self.last_mouse_move > 2 and not self.menus.open:
            pygame.mouse.set_visible(False)

    def _draw_lcd(self, rect, fw, fh):
        key = (rect.size, fw, fh)
        if self.lcd_key != key or self.lcd_tex is None:
            surf = pygame.Surface(rect.size, pygame.SRCALPHA)
            kx, ky = rect.w / fw, rect.h / fh
            lw = max(1, int(min(kx, ky) / 4))
            for x in range(fw + 1):
                surf.fill((0, 0, 0, 70), (int(x * kx), 0, lw, rect.h))
            for y in range(fh + 1):
                surf.fill((0, 0, 0, 70), (0, int(y * ky), rect.w, lw))
            self.lcd_tex = Texture.from_surface(self.renderer, surf)
            self.lcd_tex.blend_mode = 1
            self.lcd_key = key
        self.lcd_tex.draw(dstrect=rect)

    def _text_tex(self, txt, size, color, bold=False, bg=None):
        """Texture of a text with an optional box behind it."""
        key = (txt, size, color, bold, bg)
        tex = self._text_cache.get(key)
        if tex is None:
            img = font_for(txt, size, bold).render(txt, True, color)
            if bg:
                pad = int(size * 0.55)
                box = pygame.Surface((img.get_width() + 2 * pad, img.get_height() + pad), pygame.SRCALPHA)
                pygame.draw.rect(box, bg, box.get_rect(), border_radius=int(size * 0.5))
                box.blit(img, (pad, pad // 2))
                img = box
            tex = Texture.from_surface(self.renderer, img)
            tex.blend_mode = 1
            if len(self._text_cache) > 200:
                self._text_cache.clear()
            self._text_cache[key] = tex
        return tex

    def _draw_osd(self):
        now = time.monotonic()
        s, c = self.scale, self.canvas
        W, H = self.size
        self.osd = [(m, e) for m, e in self.osd if e > now]
        items = [(m, min(1.0, (e - now) / .25)) for m, e in self.osd]
        playing = self.session and not self.menus.open and not self.ext_busy()
        if playing:
            keys = pygame.key.get_pressed()
            if self._rewinding:
                items.insert(0, ("« " + t("Rewinding"), 1))
            elif self.ff_toggle or self._held("FF_HOLD", keys, self.prev_pad):
                items.insert(0, ("» " + t("Fast-forward {speed}", speed=self._ff_label()), 1))
            elif self._held("SLOWMO", keys, self.prev_pad):
                items.insert(0, (t("Slow motion"), 1))
        size, pad = 17 * s, 14 * s
        if self.session and not self.menus.open or self.ext_busy():      # top left while playing
            y = 14 * s
            for m, a in items:
                for ln in c.wrap(m, size, W * .7, lines=3):
                    w = c.width(ln, size) + 2 * pad
                    c.rect((14 * s, y, w, 34 * s), (8, 10, 18), 10 * s, 195 * a)
                    c.text(ln, (14 * s + pad, y + 17 * s), size, ui.TEXT, anchor="midleft", alpha=255 * a)
                    y += 38 * s
        else:                                            # bottom centre in the library and in menus
            y = H - 46 * s
            for m, a in reversed(items):
                lines = c.wrap(m, size, min(W - 60 * s, 900 * s), lines=3)
                w = max(c.width(ln, size) for ln in lines) + 2 * pad
                h = len(lines) * 24 * s + 16 * s
                y -= h
                box = ((W - w) / 2, y, w, h)
                c.rect(box, ui.PANEL2, 12 * s, 245 * a)
                c.border(box, ui.ACCENT, 12 * s, max(1, s), 200 * a)
                for i, ln in enumerate(lines):
                    c.text(ln, (W / 2, y + 8 * s + (i + .5) * 24 * s), size, ui.TEXT, anchor="center", alpha=255 * a)
                y -= 8 * s
        if self.session:
            self.ext_overlay()
            if self.cfg.get("show_fps"):
                tex = self._text_tex(f"{self.fps_counter[2]:.1f} fps", int(16 * s), ui.ACCENT, True, (8, 10, 18, 195))
                tex.draw(dstrect=(W - tex.width - int(14 * s), int(14 * s), tex.width, tex.height))

    # ================================================================ end
    def shutdown(self):
        for fn in (self.ext_shutdown, self.stop_game, self.cfg.save, self.audio.close, self.gamepads.close):
            try:
                fn()
            except Exception:
                log(traceback.format_exc())
        self.thumbs.clear()
        self._text_cache.clear()
        pygame.quit()


App = extensions.extend("App", BaseApp)


def main(argv=None):
    import faulthandler
    if sys.stdout is None:                               # program without a console
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    try:
        if os.path.getsize(LOG_PATH) > LOG_LIMIT:
            os.replace(LOG_PATH, LOG_PATH + ".old")
    except OSError:
        pass
    fh = open(os.path.join(DIRS["logs"], "crash.log"), "a", encoding="utf-8")
    faulthandler.enable(fh)
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(brand.APP_ID)
    except (AttributeError, OSError):
        pass
    argv = sys.argv[1:] if argv is None else argv
    log(f"{brand.NAME} {brand.VERSION}")
    try:
        App(argv[0] if argv else None).run()
    except Exception:
        log(traceback.format_exc())
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, t("The program had to be closed because of an error. Details are in "
                                                     "the file {path}", path=LOG_PATH), brand.NAME, 0x10)
        except (AttributeError, OSError):
            pass
        raise
