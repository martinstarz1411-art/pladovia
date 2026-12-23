"""The Windows dialogs for folders and files (they appear for a moment and are operated by the test)."""
import ctypes
from ctypes import c_int, c_ssize_t, c_ulong, c_void_p
import os
import threading
import time

import common
from common import check

DATA = common.data_dir()
from emu import paths  # noqa: E402

u32 = ctypes.windll.user32
PROC = ctypes.WINFUNCTYPE(c_int, c_void_p, c_ssize_t)


def dialog(title):
    found = []

    def cb(h, _):
        pid, name, cls = c_ulong(), ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(50)
        u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        u32.GetWindowTextW(h, name, 200)
        u32.GetClassNameW(h, cls, 50)
        if pid.value == os.getpid() and cls.value == "#32770" and name.value == title and u32.IsWindowVisible(h):
            found.append(h)
        return True
    u32.EnumWindows(PROC(cb), 0)
    return found[0] if found else None


def answer(title, command):
    def run():
        end = time.monotonic() + 15
        while time.monotonic() < end:
            h = dialog(title)
            if h:
                time.sleep(.8)
                u32.PostMessageW(c_void_p(h), 0x111, command, 0)       # WM_COMMAND: 1 = OK, 2 = Cancel
                time.sleep(.5)
            elif end - time.monotonic() < 13 and not h:
                time.sleep(.1)
            if stop.is_set():
                return
            time.sleep(.05)
    stop = threading.Event()
    threading.Thread(target=run, daemon=True).start()
    return stop


folder = os.path.join(DATA, "Ordner mit Ümlaut")
os.makedirs(folder)
stop = answer("Test 1", 1)
got = paths.choose_folder("Test 1", folder)
stop.set()
check(got and os.path.samefile(got, folder), f"folder dialog: {got}")
stop = answer("Test 2", 2)
got = paths.choose_folder("Test 2", folder)
stop.set()
check(got is None, f"cancelled folder dialog: {got}")
stop = answer("Test 3", 2)
got = paths.choose_file("Test 3", [("Pictures", "*.png;*.jpg")], folder)
stop.set()
check(got is None, f"cancelled file dialog: {got}")
common.finish()
