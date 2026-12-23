"""The finished .exe as a user starts it: with a visible window, a game as argument, closed by the window button.

Needs TEST_PROGRAM = path of the .exe (set by run.py --program).
"""
import ctypes
from ctypes import c_int, c_ssize_t, c_ulong, c_void_p
import json
import os
import subprocess
import time

import common
from common import check

EXE = os.environ.get("TEST_PROGRAM", "")
DATA = common.data_dir(rom_dir=common.ROMS, language="en", volume=0.0, window=[900, 700])
u32 = ctypes.windll.user32
PROC = ctypes.WINFUNCTYPE(c_int, c_void_p, c_ssize_t)


def window(pid):
    out = []

    def cb(h, _):
        p, name = c_ulong(), ctypes.create_unicode_buffer(300)
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        u32.GetWindowTextW(h, name, 300)
        if p.value == pid and u32.IsWindowVisible(h) and name.value:
            out.append((h, name.value))
        return True
    u32.EnumWindows(PROC(cb), 0)
    return out[0] if out else (None, "")


def start(*args):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    t0 = time.monotonic()
    p = subprocess.Popen([EXE, *args], env=env, cwd=os.environ.get("SystemRoot", "C:\\"))
    while time.monotonic() - t0 < 30 and not window(p.pid)[0] and p.poll() is None:
        time.sleep(.05)
    return p, time.monotonic() - t0


def close(p, name):
    u32.PostMessageW(c_void_p(window(p.pid)[0]), 0x10, 0, 0)            # WM_CLOSE
    try:
        check(p.wait(20) == 0, f"{name}: exit code {p.returncode}")
    except subprocess.TimeoutExpired:
        p.kill()
        check(False, f"{name}: does not close")


p, secs = start()
print(f"  window after {secs:.1f} s: {window(p.pid)[1]}")
check(window(p.pid)[0], "no window")
time.sleep(3)
check(p.poll() is None, "library: crashed")
close(p, "library")
for g in common.samples().values():
    p, secs = start(g.path)
    time.sleep(5)
    title = window(p.pid)[1]
    print(f"  {g.system}: {title}")
    if check(p.poll() is None, f"{g.system}: crashed"):
        check(g.name in title, f"{g.system}: window title {title}")
        close(p, g.system)
        check(os.path.isfile(os.path.join(DATA, "states", g.stem + ".auto.state")), f"{g.system}: no automatic state")
with open(os.path.join(DATA, "config.json"), encoding="utf-8") as fh:
    cfg = json.load(fh)
check(all(v.get("playtime", 0) >= 2 for v in cfg["games"].values()) and cfg["games"], f"play times: {cfg['games']}")
with open(os.path.join(DATA, "logs", "emulator.log"), encoding="utf-8", errors="replace") as fh:
    log = fh.read()
check("Traceback" not in log and "Audio not" not in log, "errors in the log:\n" + log[-1500:])
common.finish()
