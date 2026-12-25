"""Shared helpers: isolated user data, simulated input, collected problems."""
import atexit
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.dirname(HERE))
    sys.dont_write_bytecode = True
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

ROMS = os.environ.get("TEST_ROMS", "")
OUT = os.environ.get("TEST_OUT", "")
problems = []


def data_dir(**config):
    """Own data folder for this process; must be called before emu is imported."""
    d = tempfile.mkdtemp(prefix="emutest_")
    os.environ["EMU_DATA_DIR"] = d
    if config:
        with open(os.path.join(d, "config.json"), "w", encoding="utf-8") as fh:
            json.dump(config, fh)
    atexit.register(shutil.rmtree, d, True)
    return d


def check(ok, text):
    if not ok:
        problems.append(text)
        print("  PROBLEM:", text, flush=True)
    return bool(ok)


def finish():
    print("FAILED: " + "; ".join(problems) if problems else "OK", flush=True)
    sys.stdout.flush()
    sys.exit(1 if problems else 0)


def samples(folder=None):
    """One game file per system from the folder in TEST_ROMS (the smallest one)."""
    from emu import roms
    out = {}
    for g in roms.load(roms.files(folder or ROMS)):
        if g.system in roms.CORES and (g.system not in out or g.size < out[g.system].size):
            out[g.system] = g
    if not out:
        raise SystemExit("No games found: set TEST_ROMS to a folder with your own files")
    return out


class Keys:
    """Replaces pygame.key.get_pressed: keys held by the test."""
    def __init__(self):
        self.held = set()

    def __getitem__(self, k):
        return k in self.held

    def __call__(self):
        return self


class Driver:
    """Operates the real application."""
    def __init__(self, app):
        import pygame
        self.pg, self.app, self.keys = pygame, app, Keys()
        pygame.key.get_pressed = self.keys
        self.mods = 0
        pygame.key.get_mods = lambda: self.mods
        app.focus = True

    def steps(self, n=2):
        for _ in range(n):
            self.app.focus = True
            self.app._pad_wait_neutral = False
            self.app.step()

    def key(self, k, mods=0, n=2):
        self.mods = mods
        for e in (self.pg.KEYDOWN, self.pg.KEYUP):
            self.pg.event.post(self.pg.event.Event(e, key=k, mod=mods, unicode="", scancode=0))
        self.steps(n)
        self.mods = 0

    def text(self, s):
        self.pg.event.post(self.pg.event.Event(self.pg.TEXTINPUT, text=s))
        self.steps(1)

    def click(self, pos, button=1, n=2):
        pos = tuple(int(v) for v in pos)
        self.pg.event.post(self.pg.event.Event(self.pg.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))
        for e in (self.pg.MOUSEBUTTONDOWN, self.pg.MOUSEBUTTONUP):
            self.pg.event.post(self.pg.event.Event(e, pos=pos, button=button))
        self.steps(n)

    def run(self, secs, joy=None):
        """Real time; joy(frame) -> buttons. Returns (frames, longest gap between frames in s)."""
        app, stamps, first = self.app, [], self.app.session.frame_count
        orig = app._poll_joypad
        if joy:
            app._poll_joypad = lambda pad: (joy(app.session.frame_count), self.keys)
        end = time.perf_counter() + secs
        try:
            while time.perf_counter() < end:
                f = app.session.frame_count
                self.steps(1)
                if app.session.frame_count != f:
                    stamps.append(time.perf_counter())
        finally:
            app._poll_joypad = orig
        return app.session.frame_count - first, max((b - a for a, b in zip(stamps, stamps[1:])), default=0)

    def osd(self, key):
        """Was the message with this text (of the source language) shown?"""
        from emu.i18n import t
        head = t(key).split("{")[0]
        return any(head in m for m, _ in self.app.osd)

    def shot(self, name):
        if not OUT:
            return
        self.app.ui_dirty = True
        real = self.app.renderer
        pg = self.pg
        if self.app.ext_busy():                          # an add-on draws with textures of the real renderer
            self.app._render()
            pg.image.save(real.to_surface(), os.path.join(OUT, name + ".png"))
            return

        class Proxy:
            def __getattr__(self, k):
                return getattr(real, k)

            def __setattr__(self, k, v):
                setattr(real, k, v)

            def present(self):
                pg.image.save(real.to_surface(), os.path.join(OUT, name + ".png"))
        self.app.renderer = Proxy()
        try:
            self.app._render()
        finally:
            self.app.renderer = real


def press_cycle(f):
    from emu.libretro import JOY
    ph = f % 80
    return 1 << JOY["START"] if 5 <= ph < 10 else 1 << JOY["A"] if 45 <= ph < 50 else 0


def only_virtual_pads():
    """Turn the real controller drivers off, so a plugged-in controller does not disturb the tests (call before configure_sdl)."""
    for hint in ("HIDAPI", "HIDAPI_PS4", "HIDAPI_PS5", "HIDAPI_SWITCH", "HIDAPI_JOY_CONS", "HIDAPI_COMBINE_JOY_CONS",
                 "RAWINPUT", "WGI"):
        os.environ["SDL_JOYSTICK_" + hint] = "0"
    os.environ["SDL_XINPUT_ENABLED"] = os.environ["SDL_DIRECTINPUT_ENABLED"] = "0"
