"""The whole application with a virtual controller that is present at the start."""
import ctypes
import os

import common
from common import check

os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
common.data_dir(rom_dir=common.ROMS, language="en", pause_on_focus_loss=False, volume=0.0, vsync=False)
import pygame  # noqa: E402

from emu import app as A  # noqa: E402
from emu.config import DEFAULT_PAD, GAME_BUTTONS  # noqa: E402
from emu.gamepads import configure_sdl  # noqa: E402
from emu.libretro import JOY  # noqa: E402

common.only_virtual_pads()
configure_sdl()
pygame.init()
sdl = ctypes.CDLL(os.path.join(os.path.dirname(pygame.__file__), "SDL2.dll"))
sdl.SDL_JoystickOpen.restype = ctypes.c_void_p
sdl.SDL_JoystickSetVirtualButton.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint8]
sdl.SDL_JoystickSetVirtualAxis.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int16]
index = sdl.SDL_JoystickAttachVirtual(1, 6, 15, 1)
handle = sdl.SDL_JoystickOpen(index)
for axis in (4, 5):
    sdl.SDL_JoystickSetVirtualAxis(handle, axis, -32768)
pygame.event.pump()

app = A.App(hidden=True)
app.log = lambda m: None
d = common.Driver(app)


def press(button, steps=2):
    for down in (1, 0):
        sdl.SDL_JoystickSetVirtualButton(handle, button, down)
        pygame.event.pump()
        d.steps(steps)


check(len(app.controllers) == 1, "controller not recognised at the start")
d.steps(2)
# library: A (bottom) starts, B (right) does nothing, X favourite, Y options, shoulder = filter
f = app.lib_filter
press(10)
check(app.lib_filter != f, "shoulder button does not change the filter")
press(9)
check(app.lib_filter == f, "shoulder button back")
first = app.sel
press(14)
check(app.sel != first or len(app.games) == 1, "D-pad does not move")
press(3)
check(app.menus.open, "options button")
press(1)
check(not app.menus.open and app.running, "back button")
press(5)
check(app.menus.open, "Home does not open the settings")
press(5)
check(not app.menus.open, "Home does not close the settings")
for name, fn in (("controllers", app.open_controllers), ("bindings", lambda: app.open_bindings("pad", GAME_BUTTONS, "x"))):
    fn()
    d.shot("pad_" + name)
device = next(iter(app.controllers.values()))
app._open_pad_device(device)
app._start_pad_setup(device)
d.shot("pad_setup")
app._cancel_pad_setup()
app.close_menus()
# a binding by controller
app.open_bindings("pad", GAME_BUTTONS, "x")
app.menus.top.items[0].action()
press(7)
check(app.cfg["pad"][GAME_BUTTONS[0]] == ["leftstick"], f"binding: {app.cfg['pad'][GAME_BUTTONS[0]]}")
app.close_menus()
app.cfg["pad"][GAME_BUTTONS[0]] = list(DEFAULT_PAD[GAME_BUTTONS[0]])
app.cfg.save()
# the game receives exactly the pressed button
game = next(iter(common.samples().values()))
app.start_game(next(g for g in app.games if g.path == game.path), resume=False)
if check(app.session, "game does not start"):
    d.steps(3)
    action = next(a for a, names in DEFAULT_PAD.items() if "a" in names)      # button 0 = bottom
    for down, want in ((1, 1 << JOY[action]), (0, 0)):
        sdl.SDL_JoystickSetVirtualButton(handle, 0, down)
        pygame.event.pump()
        app._run_frames(2, audio=False)
        check(app.session.core.joypad == want, f"button in the game: {app.session.core.joypad}")
    press(5)
    check(app.menus.open, "menu in the game")
app.shutdown()
common.finish()
