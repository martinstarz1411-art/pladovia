"""All controller tests again, with a simulated DualSense / DualSense Edge / DualShock 4 (real USB IDs, no hardware)."""
import ctypes
import os
import sys
import unittest

import test_controllers as T
import pygame
from pygame._sdl2 import controller


class Desc(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint16), ("type", ctypes.c_uint16), ("naxes", ctypes.c_uint16),
                ("nbuttons", ctypes.c_uint16), ("nhats", ctypes.c_uint16), ("vendor_id", ctypes.c_uint16),
                ("product_id", ctypes.c_uint16), ("padding", ctypes.c_uint16), ("button_mask", ctypes.c_uint32),
                ("axis_mask", ctypes.c_uint32), ("name", ctypes.c_char_p), ("userdata", ctypes.c_void_p),
                ("callbacks", ctypes.c_void_p * 6)]


PADS = {"dualsense": (0x054C, 0x0CE6, b"DualSense Wireless Controller"),
        "edge": (0x054C, 0x0DF2, b"DualSense Edge Wireless Controller"),
        "ds4": (0x054C, 0x09CC, b"Wireless Controller")}
WHICH = os.environ.get("PAD", "dualsense")
attach, attach_ex = T.SDL.SDL_JoystickAttachVirtual, T.SDL.SDL_JoystickAttachVirtualEx
attach_ex.argtypes, attach_ex.restype = [ctypes.POINTER(Desc)], ctypes.c_int
keep = []


def sony(kind, axes, buttons, hats):
    if not kind:                        # "unknown device" tests stay as they are
        return attach(kind, axes, buttons, hats)
    vid, pid, name = PADS[WHICH]
    d = Desc(version=1, type=1, naxes=axes, nbuttons=buttons, nhats=hats, vendor_id=vid, product_id=pid, name=name)
    keep.append(d)
    return attach_ex(ctypes.byref(d))


T.SDL.SDL_JoystickAttachVirtual = sony


class DualSenseIdentity(unittest.TestCase):
    def test_identity(self):
        T.configure_sdl()
        pygame.init()
        controller.init()
        pad = T.VirtualPad()
        try:
            j = pygame.joystick.Joystick(pad.index)
            print(WHICH, "|", j.get_name(), "|", j.get_guid(), "| gamepad:", controller.is_controller(pad.index), file=sys.stderr)
            self.assertTrue(controller.is_controller(pad.index))
            guid = bytes.fromhex(j.get_guid())
            self.assertEqual((guid[4] | guid[5] << 8, guid[8] | guid[9] << 8), PADS[WHICH][:2])
        finally:
            pad.detach()


ControllerTests = T.ControllerTests
if __name__ == "__main__":
    unittest.main()
