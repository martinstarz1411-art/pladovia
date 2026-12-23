"""Every core with a real file of each system: picture, sound, speed, states, rewind, battery save, cheats.

Arguments: systems (gb gbc gba nds); --all = every file of the folder instead of one per system
"""
import os
import sys
import time

import common
from common import check

DATA = common.data_dir()
from emu import config, roms, session as S  # noqa: E402
from emu.libretro import JOY  # noqa: E402


def one(game, frames):
    cfg = config.Config()
    s = S.Session(game, cfg, log=lambda m: None)
    s.start()
    core = s.core
    sound = [0, 0]

    def sink(a):
        sound[0] += len(a)
        sound[1] = max(sound[1], int(abs(a.astype(int)).max()) if len(a) else 0)
    core.audio_sink = sink
    seen = set()
    t0 = time.perf_counter()
    for f in range(frames):
        core.joypad = common.press_cycle(f)
        core.pointer = (0, 16000, 1) if game.system == "nds" and 70 <= f % 90 < 74 else (0, 0, 0)
        core.run()
        s.after_frame()
        if f % 60 == 59:
            seen.add(hash(core.frame[::4, ::4].tobytes()))
    speed = frames / (time.perf_counter() - t0) / core.fps
    name = f"{game.system} ({core.name} {core.version})" + (f" {game.stem}" if "--all" in sys.argv else "")
    print(f"{name}: {speed:.1f}x, {len(seen)} pictures, volume {sound[1]}, {core.fps:.3f} fps", flush=True)
    check(core.frame is not None and core.frame.std() > 3, f"{name}: blank picture")
    check(len(seen) > 3, f"{name}: picture does not change")
    check(sound[1] > 200, f"{name}: silent")
    check(abs(sound[0] / (frames / core.fps * core.sample_rate) - 1) < .03, f"{name}: wrong amount of sound")
    check(speed > 1.3, f"{name}: only {speed:.1f}x speed")
    if s.rewind_interval:
        n = len(s.rewind_buf)
        check(n > 100 and s.rewind_step() and len(s.rewind_buf) == n - 1, f"{name}: rewind")
    # save state: same state -> same pictures
    check(s.save_state(1, b"x"), f"{name}: state not saved")

    def ahead():
        core.joypad, core.pointer = 0, (0, 0, 0)
        for _ in range(40):
            core.run()
        return core.frame.tobytes()
    s.load_state(1)
    a = ahead()
    check(s.load_state(1), f"{name}: state not loaded")
    b = ahead()
    check(a == b, f"{name}: state is not reproducible")
    with open(s.state_path(1), "rb") as fh:
        blob = fh.read()
    check(blob.startswith(S.STATE_MAGIC), f"{name}: format")
    with open(s.state_path(2), "wb") as fh:                # file of the earlier version
        fh.write(S.MAGICS[1] + blob[len(S.STATE_MAGIC):])
    check(s.load_state(2), f"{name}: older format not readable")
    # battery save: write, backup, reload
    sram = core.read_sram()
    if check(sram, f"{name}: no battery save"):
        new = bytearray(sram)
        new[100:104] = b"TEST"
        core.write_sram(bytes(new))
        check(s.flush_sram(True), f"{name}: save not written")
        new[100:104] = b"NEXT"
        core.write_sram(bytes(new))
        s.flush_sram(True)
        s.close(5)
        check(os.path.isfile(s.sram_path), f"{name}: no save file")
        s2 = S.Session(game, cfg, log=lambda m: None)
        s2.start()
        check(s2.core.read_sram()[100:104] == b"NEXT", f"{name}: save not restored")
        # cheat codes: a code that writes a byte in RAM
        code = {"gb": "010342C1", "gbc": "010342C1"}.get(game.system)
        if code:
            s2.cheats = [{"name": "x", "code": code, "enabled": True}]
            s2.save_cheats()
            for _ in range(5):
                s2.core.run()
            ram = s2.core.memory(2)
            check(ram and ram[0x142] == 3, f"{name}: cheat code has no effect")
        for _ in range(40):
            s2.core.run()
        s2.core.reset()
        s2.close()
        check(cfg.game(game.stem)["playtime"] >= 5, f"{name}: play time")
        check(os.listdir(os.path.join(DATA, "saves", S.brand.BACKUP_FOLDER)) if game.system else True, "no backup")


only = [a for a in sys.argv[1:] if a != "--all"]
games = common.samples().items()
if "--all" in sys.argv:
    games = [(g.system, g) for g in roms.load(roms.files(common.ROMS)) if g.system in roms.CORES]
for sy, g in games:
    if not only or sy in only:
        try:
            one(g, 1500)
        except Exception as exc:                          # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(False, f"{sy}: {exc!r}")
common.finish()
