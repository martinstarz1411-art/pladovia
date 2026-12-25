"""Controllers with virtual SDL devices; no game files needed."""
import ctypes
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

_data = tempfile.TemporaryDirectory(prefix="emutest-")
os.environ["EMU_DATA_DIR"] = _data.name
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"  # hidden virtual-device window
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import common

common.only_virtual_pads()
import pygame
from pygame._sdl2 import controller
from emu.app import App
from emu.config import Config
from emu import config
from emu.gamepads import Gamepads, SETUP_STEPS, configure_sdl
from emu.libretro import JOY
from emu.ui import Item, Menu, MenuStack


class VirtualPad:
    def __init__(self, mapped=True):
        self.index = SDL.SDL_JoystickAttachVirtual(1 if mapped else 0, 6, 15, 1)
        if self.index < 0:
            raise RuntimeError("SDL virtual joystick unavailable")
        self.handle = SDL.SDL_JoystickOpen(self.index)
        self.instance = pygame.joystick.Joystick(self.index).get_instance_id()
        if mapped:
            self.axis(4, -32768)
            self.axis(5, -32768)

    def button(self, index, down=True):
        assert SDL.SDL_JoystickSetVirtualButton(self.handle, index, int(down)) == 0
        pygame.event.pump()

    def axis(self, index, value):
        assert SDL.SDL_JoystickSetVirtualAxis(self.handle, index, value) == 0
        pygame.event.pump()

    def hat(self, value):
        assert SDL.SDL_JoystickSetVirtualHat(self.handle, 0, value) == 0
        pygame.event.pump()

    def detach(self):
        if self.handle:
            SDL.SDL_JoystickClose(self.handle)
            SDL.SDL_JoystickDetachVirtual(self.index)
            self.handle = None
            pygame.event.pump()


SDL = ctypes.CDLL(str(Path(pygame.__file__).parent / "SDL2.dll"))
for name, args, restype in [
    ("SDL_JoystickAttachVirtual", [ctypes.c_int] * 4, ctypes.c_int),
    ("SDL_JoystickDetachVirtual", [ctypes.c_int], ctypes.c_int),
    ("SDL_JoystickOpen", [ctypes.c_int], ctypes.c_void_p),
    ("SDL_JoystickClose", [ctypes.c_void_p], None),
    ("SDL_JoystickSetVirtualButton", [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint8], ctypes.c_int),
    ("SDL_JoystickSetVirtualAxis", [ctypes.c_void_p, ctypes.c_int, ctypes.c_int16], ctypes.c_int),
    ("SDL_JoystickSetVirtualHat", [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint8], ctypes.c_int),
]:
    fn = getattr(SDL, name)
    fn.argtypes, fn.restype = args, restype


class ControllerTests(unittest.TestCase):
    def setUp(self):
        configure_sdl()
        pygame.init()
        pygame.display.set_mode((640, 480), pygame.HIDDEN)
        controller.init()
        self.temp = tempfile.TemporaryDirectory(dir=_data.name)
        self.path_patch = patch.object(config, "CONFIG_PATH", str(Path(self.temp.name) / "config.json"))
        self.path_patch.start()
        self.cfg = Config()
        self.messages = []
        self.pads = Gamepads(self.cfg, self.messages.append)
        self.virtual = []

    def tearDown(self):
        self.pads.close()
        for pad in reversed(self.virtual):
            pad.detach()
        pygame.quit()
        self.path_patch.stop()
        self.temp.cleanup()

    def connect(self, mapped=True):
        pad = VirtualPad(mapped)
        self.virtual.append(pad)
        self.pads.add(pad.index)
        return pad, self.pads.devices[pad.instance]

    def app(self):
        app = App.__new__(App)
        app.cfg = self.cfg
        app.gamepads = self.pads
        app.controllers = self.pads.devices
        app.focus = True
        app.session = object()
        app.prev_pad = set()
        app.nav_repeat = (None, 0.0)
        app._pad_blocked = set()
        app._pad_wait_neutral = False
        app._pad_chord = False
        app.pad_setup = None
        app.turbo_phase = 0
        app.ui_dirty = False
        app.keys_down = set()
        app.search_focus = False
        app.menus = MenuStack()
        app.message = Mock()
        app.hotkey = Mock()
        app._menu_closed = Mock()
        app.open_game_menu = Mock()
        app.open_settings = Mock()
        app.lib_nav = Mock()
        return app

    def test_sdl_setup_and_database(self):
        self.assertEqual(os.environ["SDL_GAMECONTROLLER_USE_BUTTON_LABELS"], "0")
        database = Path(os.environ["SDL_GAMECONTROLLERCONFIG_FILE"])
        self.assertGreater(database.stat().st_size, 100000)
        content = database.read_text(encoding="utf-8")
        for brand in ("Xbox", "PS4", "PS5", "Switch", "8BitDo", "Logitech"):
            self.assertIn(brand.lower(), content.lower())

    def test_default_game_buttons_reach_core(self):
        pad, _ = self.connect()
        app = self.app()
        index = {"b": 1, "a": 0, "y": 3, "x": 2, "leftshoulder": 9, "rightshoulder": 10, "start": 6, "back": 4,
                 "dpup": 11, "dpdown": 12, "dpleft": 13, "dpright": 14}
        for button, action in [(index[config.DEFAULT_PAD[a][0]], a) for a in config.GAME_BUTTONS
                               if a in JOY and config.DEFAULT_PAD[a]]:
            with self.subTest(action=action):
                pad.button(button)
                self.assertEqual(app._poll_joypad(app._pad_names())[0], 1 << JOY[action])
                pad.button(button, False)
                self.assertEqual(app._poll_joypad(app._pad_names())[0], 0)

    def test_stick_deadzone_hysteresis_and_triggers(self):
        pad, _ = self.connect()
        self.assertEqual(self.pads.poll(), set())
        pad.axis(0, 9000)
        self.assertNotIn("leftx+", self.pads.poll())
        pad.axis(0, 17000)
        self.assertIn("leftx+", self.pads.poll())
        pad.axis(0, 11500)
        self.assertIn("leftx+", self.pads.poll())
        pad.axis(0, 5000)
        self.assertNotIn("leftx+", self.pads.poll())
        pad.axis(5, 32767)
        self.assertIn("triggerright", self.pads.poll())
        pad.axis(5, -32768)
        self.assertNotIn("triggerright", self.pads.poll())

    def test_hotplug_deduplicates_and_clears_held_input(self):
        pad, _ = self.connect()
        self.pads.scan()
        self.pads.add(pad.index)
        self.assertEqual(len(self.pads.devices), 1)
        self.assertEqual(len(self.messages), 1)
        pad.button(1)
        self.assertIn("b", self.pads.poll())
        pad.detach()
        app = self.app()
        app._events()
        self.assertFalse(self.pads.devices)
        self.assertEqual(self.pads.poll(), set())
        new_pad = VirtualPad()
        self.virtual.append(new_pad)
        app._events()
        self.assertIn(new_pad.instance, self.pads.devices)

    def test_menu_confirm_back_and_no_gameplay_leak(self):
        pad, _ = self.connect()
        app = self.app()
        activated = Mock()
        self.cfg["menu_confirm"] = "right"
        app.menus.push(Menu("Test", lambda: [Item("OK", action=activated)]))
        pad.button(1)
        app._pad_events()
        self.assertEqual(activated.call_count, 1)
        app._pad_events()
        self.assertEqual(activated.call_count, 1)
        self.assertEqual(app._poll_joypad(app._pad_names())[0], 0)
        pad.button(1, False)
        app._pad_events()
        pad.button(0)
        app._pad_events()
        self.assertFalse(app.menus.open)
        self.assertEqual(app._poll_joypad(app._pad_names())[0], 0)

    def test_dpad_and_stick_navigate_once_and_repeat(self):
        pad, _ = self.connect()
        app = self.app()
        app.session = None
        pad.button(12)
        pad.axis(1, 20000)
        app._pad_events()
        app.lib_nav.assert_called_once_with("down")
        app.nav_repeat = ("down", 0)
        app._pad_events()
        self.assertEqual(app.lib_nav.call_count, 2)

    def test_chord_same_device_only_and_no_start_leak(self):
        first, _ = self.connect()
        second, _ = self.connect()
        app = self.app()
        app.hotkey = lambda action: action == "MENU" and app.open_game_menu()
        first.button(4)
        second.button(6)
        app._pad_events()
        app.open_game_menu.assert_not_called()
        first.button(6)
        app._pad_events()
        app.open_game_menu.assert_called_once()
        self.assertEqual(app._poll_joypad(app._pad_names())[0], 0)
        app._pad_events()
        app.open_game_menu.assert_called_once()

    def test_focus_blocks_hotkeys_until_release(self):
        pad, _ = self.connect()
        app = self.app()
        pygame.event.clear()
        pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        app._events()
        pad.button(5)
        app._pad_events()
        app.hotkey.assert_not_called()
        pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSGAINED))
        app._events()
        app.hotkey.assert_not_called()
        pad.button(5, False)
        app._pad_events()
        pad.button(5)
        app._pad_events()
        app.hotkey.assert_called_once_with("MENU")

    def test_key_capture_does_not_navigate_on_gamepad(self):
        pad, _ = self.connect()
        app = self.app()
        app.menus.capture = ("Keyboard", Mock(), "key")
        app.menus.push(Menu("Test", lambda: [Item("One"), Item("Two")]))
        pad.button(12)
        app._pad_events()
        self.assertEqual(app.menus.top.sel, 0)
        app.menus.capture[1].assert_not_called()

    def test_unknown_setup_persists_by_guid_and_reconnects(self):
        pad, device = self.connect(mapped=False)
        self.assertFalse(device.ready)
        app = self.app()
        app._start_pad_setup(device)
        app._poll_pad_setup()  # neutral arms first step
        pad.hat(1)
        app._poll_pad_setup()
        self.assertEqual(app.pad_setup["step"], 1)
        app._poll_pad_setup()  # holding does not assign subsequent steps
        self.assertEqual(app.pad_setup["step"], 1)
        pad.hat(0)
        for value in (4, 8, 2):
            app._poll_pad_setup()
            pad.hat(value)
            app._poll_pad_setup()
            pad.hat(0)
        app._poll_pad_setup()
        pad.button(7)
        app._poll_pad_setup()  # arbitrary physical button becomes right/A
        pad.button(7, False)
        while app.pad_setup:
            app._advance_pad_setup(None)
        self.assertTrue(device.ready)
        loaded = Config()
        self.assertEqual(loaded["controller_mappings"][device.guid]["bindings"]["b"], "button7")
        self.assertEqual(loaded["pad"], self.cfg["pad"])
        self.pads.remove(pad.instance)
        pad.detach()
        new_pad, new_device = self.connect(mapped=False)
        self.assertNotEqual(pad.instance, new_pad.instance)
        self.assertEqual(device.guid, new_device.guid)
        new_pad.button(7)
        self.assertIn("b", self.pads.poll())
        new_pad.button(7, False)
        new_pad.hat(8)
        self.assertIn("dpleft", self.pads.poll())

    def test_setup_cancel_disconnect_and_empty_setup_preserve_mapping(self):
        pad, device = self.connect(mapped=False)
        app = self.app()
        old = {"bindings": {"b": "button9"}, "neutral": [0] * 6}
        self.cfg["controller_mappings"][device.guid] = old
        app._start_pad_setup(device)
        app._advance_pad_setup("hat0:up")
        app._keydown(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertEqual(device.custom, old)
        app._start_pad_setup(device)
        while app.pad_setup:
            app._advance_pad_setup(None)
        self.assertEqual(device.custom, old)
        app._start_pad_setup(device)
        pad.detach()
        app._events()
        self.assertIsNone(app.pad_setup)
        self.assertIsNone(app.menus.capture)
        self.assertEqual(self.cfg["controller_mappings"][device.guid], old)

    def test_raw_trigger_neutral_and_axis_directions(self):
        pad, device = self.connect(mapped=False)
        pad.axis(4, -32768)
        neutral = device.calibrate()
        self.assertEqual(device.raw(neutral=neutral), set())
        pad.axis(4, 32767)
        self.assertIn("axis4+", device.raw(neutral=neutral))
        pad.axis(0, -25000)
        self.assertIn("axis0-", device.raw(neutral=neutral))

    def test_confirm_button_setting(self):
        self.connect()
        app = self.app()
        for value, right in (("right", True), ("bottom", False), ("auto", False)):
            self.cfg["menu_confirm"] = value
            self.assertEqual(app._menu_confirm_right(), right)

    def test_custom_hotkey_fires_once(self):
        pad, _ = self.connect()
        app = self.app()
        self.cfg["pad"]["PAUSE"] = ["x", "y"]
        pad.button(2)
        pad.button(3)
        app._pad_events()
        app.hotkey.assert_called_once_with("PAUSE")

    def test_legacy_config_profiles_survive(self):
        self.cfg["pad"]["A"] = ["x"]
        self.cfg["keys"]["A"] = ["z"]
        del self.cfg["controller_mappings"]
        del self.cfg["controller_deadzone"]
        self.cfg.save()
        loaded = Config()
        self.assertEqual(loaded["pad"]["A"], ["x"])
        self.assertEqual(loaded["keys"]["A"], ["z"])
        self.assertEqual(loaded["controller_deadzone"], 0.4)
        self.assertEqual(loaded["controller_mappings"], {})


if __name__ == "__main__":
    unittest.main(argv=["test"], verbosity=1)
