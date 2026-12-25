"""Operates the whole application with simulated input: library, menus, playing, saving, settings, import."""
import json
import os
import shutil
import sys
import time

import common
from common import ROMS, check

ARGS = sys.argv[1:]
SHOW = "--show" in ARGS
ONLY = [a for a in ARGS if not a.startswith("--")]
os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "0"
DATA = common.data_dir(rom_dir=ROMS, language="en", pause_on_focus_loss=False, volume=0.0,
                       vsync=SHOW)       # hidden windows are presented only about 30 times per second

import pygame  # noqa: E402

from emu import app as A  # noqa: E402
from emu import config, importer, paths, roms  # noqa: E402
from emu.i18n import t  # noqa: E402

K = pygame


def part(fn):
    parts.append(fn)
    return fn


parts = []


def nothing_open(app, d, where):
    if app.menus.open:
        check(False, f"{where}: menu still open")
        app.close_menus()


@part
def library(app, d):
    d.steps(3)
    n = len(app.games)
    check(n > 0, "library is empty")
    first = app.sel
    d.key(K.K_RIGHT)
    check(n == 1 or app.sel != first, "arrow keys do not move")
    for k in (K.K_DOWN, K.K_UP, K.K_PAGEDOWN, K.K_PAGEUP, K.K_END, K.K_HOME, K.K_LEFT):
        d.key(k)
        check(app.current_game() is not None, "no game selected")
    # filter with Tab, sorting with the button
    names = [k for k, _ in app.filters()]
    for want in names[1:] + names[:1]:
        d.key(K.K_TAB)
        check(app.lib_filter == want, f"filter {want}")
        if want in roms.SYSTEM_NAMES:
            check(all(app.games[i].system == want for _, idx in app.sections for i in idx), f"filter {want}: wrong games")
    for _ in range(4):
        r = next(r for r, _, name in app.lib_buttons if name == "sort")
        d.click(r.center)
        check(app.sections, "sorting loses the games")
    # search
    word = app.games[-1].name.split()[-1]
    d.key(K.K_f, K.KMOD_CTRL)
    d.text(word)
    check(app.sections and all(word.casefold() in (app.games[i].name + app.games[i].filename).casefold()
                               for _, idx in app.sections for i in idx), "search")
    d.shot("search")
    d.text("qqqqq")
    check(not app.sections, "search without a hit")
    d.key(K.K_RETURN)
    d.key(K.K_ESCAPE)
    check(app.search == "" and app.running, "Esc does not end the search")
    # favourite
    g = app.current_game()
    d.key(K.K_INSERT)
    check(app.info(g).get("favorite"), "favourite")
    check(app.sections[0][0] == t("Favourites") or app.sections[1][0] == t("Favourites"), "no favourites group")
    d.key(K.K_INSERT)
    # mouse: every visible tile can be selected, wheel scrolls
    for key, r in list(app.lib_rects)[:6]:
        if app.lib_view.contains(r):
            app.lib_click_t = (0.0, None)
            d.click(r.center)
            check(app.lib_pos == key, "click on a tile")
    nothing_open(app, d, "single click")
    if app.lib_max:
        app.lib_scroll.jump(0)
        app.lib_wheel(-3)
        d.steps(60)
        check(app.lib_scroll.value > 0, "wheel does not scroll")
    d.click(app.lib_view.topleft, 3)
    app.close_menus()
    d.key(K.K_SPACE)
    check(app.menus.open, "Space does not open the options")
    d.key(K.K_ESCAPE)
    nothing_open(app, d, "options")


@part
def versions(app, d):
    """Several versions of a game share a tile; a menu asks for the version."""
    folder = os.path.join(DATA, "versions")
    os.makedirs(folder)
    src = next(iter(common.samples(ROMS).values())).path
    ext = os.path.splitext(src)[1]
    names = [f"Twin Test ({x}){ext}" for x in ("Europe", "USA")] + [f"Twin Test{ext}", f"Lonely Test{ext}"]
    for n in names:
        shutil.copyfile(src, os.path.join(folder, n))
    app.cfg["extra_files"] = [os.path.join(folder, n) for n in names]
    app.rescan()
    twins = [i for i, g in enumerate(app.games) if g.name == "Twin Test"]
    check(len(twins) == 3, "versions are missing in the list of games")
    shown = [i for _, idx in app.sections for i in idx if i in twins]
    check(len(shown) == 1, f"{len(shown)} tiles instead of one")
    calls = []
    real = app.open_game_launcher, app.open_game_options
    app.open_game_launcher = lambda g: calls.append(("play", g.filename))
    app.open_game_options = lambda g: calls.append(("options", g.filename))
    try:
        for key, what in ((K.K_RETURN, "play"), (K.K_SPACE, "options")):
            app.sel = twins[-1]                          # a version behind the tile
            app.lib_changed()
            d.steps(2)
            check(app.current_game().name == "Twin Test", "selection is lost")
            d.key(key)
            if check(app.menus.open and len(app.menus.top.items) == 4, "no menu with the versions"):
                d.shot("versions")
                app.menus.top.sel = next(i for i, x in enumerate(app.menus.top.items) if x.label == "USA")
                d.key(K.K_RETURN)
            check(calls[-1:] == [(what, names[1])] and not app.menus.open, f"wrong version: {calls}")
        # double click on the tile
        r = next(r for k, r in app.lib_rects if k == app.lib_pos)
        app.lib_click_t = (0.0, None)
        d.click(r.center)
        d.click(r.center)
        check(app.menus.open and len(calls) == 2, "double click does not ask for the version")
        app.close_menus()
        # version played last is shown; one hit of the search needs no question
        usa = next(i for i in twins if app.games[i].filename == names[1])
        app.cfg.game(app.games[usa].stem)["last"] = 4e9
        app.lib_changed()
        check(usa in [i for _, idx in app.sections[1:] for i in idx], "version played last is not shown")
        app.set_search("usa")
        d.key(K.K_RETURN)
        check(calls[-1] == ("play", names[1]) and len(calls) == 3 and not app.menus.open, "search for a version")
        app.set_search("lonely")
        d.key(K.K_RETURN)
        check(calls[-1] == ("play", names[3]), "game with one version")
    finally:
        app.open_game_launcher, app.open_game_options = real
        app.close_menus()
        app.set_search("")
        app.cfg["games"].pop("Twin Test (USA)", None)
        app.cfg["extra_files"] = []
        app.rescan()


def walk(app, d, opener, seen, depth=0):
    """Visits every entry of a menu: draws it, changes choices back and forth, opens sub-menus."""
    skip = ("Quit", "Search again", "Open the", "Show the licence", "Games folder", "Import from", "Show the file",
            "Search for games", "Choose a cover", "Reset", "Delete", "Save as", "Rename", "Back", "Play", "Remove",
            "Set up", "Language", "VSync", "Full screen", "Audio buffer", "Add a cheat", "Screenshot", "Continue", "+")
    menu = app.menus.top
    d.steps(2)
    for i, it in enumerate(list(menu.items)):
        key = getattr(it.label, "key", str(it.label))
        if it.kind == "submenu" and it.enabled and it.action and depth < 3 and not key.startswith(skip) \
                and (menu.title, key) not in seen:
            seen.add((menu.title, key))
            it.action()
            if app.menus.top is not menu and app.menus.open:
                walk(app, d, opener, seen, depth + 1)
                while app.menus.open and app.menus.top is not menu:
                    app.menus.pop()
        elif it.kind in ("toggle", "choice") and it.enabled and not key.startswith(skip):
            seen.add((menu.title, key))
            old = it.get()
            menu.sel = i
            d.key(K.K_RIGHT, n=1)
            d.key(K.K_LEFT, n=1)
            now = menu.items[i].get() if i < len(menu.items) else old
            check(now == old or it.kind == "choice", f"{menu.title} > {it.label}: value does not return")
            if now != old:
                it.set(old)


@part
def settings(app, d):
    seen = set()
    d.key(K.K_F1)
    check(app.menus.open, "F1 does not open the settings")
    walk(app, d, "settings", seen)
    print("  menu entries visited:", len(seen))
    d.key(K.K_ESCAPE)
    nothing_open(app, d, "settings")
    app.cfg["volume"] = 0.0


@part
def languages(app, d):
    from emu import i18n
    app.cfg["language"] = "de"
    i18n.set_language("de")
    app.open_settings()
    check(any(str(it.label).startswith("Anzeige") or str(it.label).startswith("Bild") for it in app.menus.top.items),
          "German texts are missing")
    d.shot("german")
    app.close_menus()
    app.cfg["language"] = "en"
    i18n.set_language("en")


@part
def key_sets(app, d):
    cfg = app.cfg
    app.open_controls()
    item = next(i for i in app.menus.top.items if getattr(i.label, "key", "") == "Save as a new set …")
    item.action()
    d.text("Test")
    d.key(K.K_RETURN)
    check(cfg["profile"] == "Test", "new key set")
    app.close_menus()
    app.open_bindings("key", config.GAME_BUTTONS, "x")
    app.menus.top.items[0].action()
    d.key(K.K_j)
    a = config.GAME_BUTTONS[0]
    check(cfg["keys"][a] == ["j"], f"key binding: {cfg['keys'][a]}")
    app.close_menus()
    again = config.Config()
    check(again["profile"] == "Test" and again["keys"][a] == ["j"], "key set not saved")
    cfg.use_profile("Standard")
    check(cfg["keys"][a] == config.DEFAULT_KEYS[a], "default set changed")
    del cfg["profiles"]["Test"]
    cfg.save()


def play(app, d, game):
    from emu.libretro import JOY
    name = game.system
    print(f" {name}", flush=True)
    app.sel = app.games.index(game)
    app.lib_changed()
    d.steps(2)
    d.key(K.K_RETURN)
    if app.menus.open:                                   # start menu
        next(i for i in app.menus.top.items if getattr(i.label, "key", "") in ("Start normally", "Play")).action()
    if not check(app.session, f"{name}: does not start"):
        return
    s = app.session
    d.run(2.5, common.press_cycle)
    under = app.audio.underruns
    n, gap = d.run(6, common.press_cycle)
    print(f"  {n / 6:.1f} of {s.fps:.2f} fps, longest gap {gap * 1000:.0f} ms, "
          f"sound gaps {app.audio.underruns - under}, locked to vsync: {app.vsync_locked}")
    check(abs(n / 6 / s.fps - 1) < .03, f"{name}: {n / 6:.1f} fps instead of {s.fps:.1f}")
    check(app.audio.device is not None, "no sound device")
    check(app.audio.underruns - under <= 2, f"{name}: {app.audio.underruns - under} gaps in the sound")
    # keyboard reaches the game
    d.keys.held = {K.key.key_code(app.cfg["keys"]["A"][0])}
    d.steps(4)
    check(s.core.joypad & 1 << JOY["A"], f"{name}: key A")
    d.keys.held = set()
    d.steps(2)
    # slots: F5/F8, digits, Ctrl + digit
    d.key(K.K_F5)
    check(d.osd("Saved to slot {slot}"), f"{name}: F5")
    d.key(K.K_3)
    check(os.path.isfile(s.state_path(3)) and app._slot() == 3, f"{name}: digit key")
    d.key(K.K_3, K.KMOD_CTRL)
    check(d.osd("Slot {slot} loaded"), f"{name}: Ctrl + digit")
    d.key(K.K_F8)
    d.run(.3)
    # speed
    before = s.frame_count
    d.key(K.key.key_code(app.cfg["keys"]["FF_TOGGLE"][0]))
    check(app.ff_toggle, f"{name}: fast-forward key")
    n, _ = d.run(1.5)
    check(n / 1.5 / s.fps > 2.5, f"{name}: fast-forward only {n / 1.5 / s.fps:.1f}x")
    app.ff_toggle = False
    d.keys.held = {K.key.key_code(app.cfg["keys"]["SLOWMO"][0])} if app.cfg["keys"].get("SLOWMO") else set()
    if d.keys.held:
        n, _ = d.run(1.5)
        check(n / 1.5 / s.fps < .75, f"{name}: slow motion")
    d.keys.held = set()
    d.run(1)
    if s.rewind_interval:
        n = len(s.rewind_buf)
        d.keys.held = {K.key.key_code(app.cfg["keys"]["REWIND"][0])}
        d.steps(30)
        check(len(s.rewind_buf) < n, f"{name}: rewind")
        d.shot(f"{name}_rewind")
        d.keys.held = set()
        d.run(.3)
    # pause, single step, screenshot
    d.key(K.key.key_code(app.cfg["keys"]["PAUSE"][0]))
    f = s.frame_count
    d.steps(10)
    check(app.paused and s.frame_count == f, f"{name}: pause")
    app.hotkey("FRAME_ADVANCE")
    check(s.frame_count == f + 1, f"{name}: single step")
    app.hotkey("PAUSE")
    app.hotkey("SCREENSHOT")
    check(any(x.startswith(game.stem) for x in os.listdir(config.DIRS["screenshots"])), f"{name}: screenshot")
    d.run(.5)
    d.shot(f"{name}_play")
    if name == "nds":
        size = set()
        for _ in range(8):
            app.hotkey("LAYOUT")
            d.run(.25)
            size.add(s.core.frame.shape)
            app.hotkey("SWAP")
            d.run(.15)
        check(len(size) >= 3, f"layouts: {size}")
        app.set_layout("top-bottom")
        d.run(.3)
        r = app.game_rect
        pos = (int(r.x + r.w * .25), int(r.y + r.h * .75))
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
        d.steps(3)
        px, py, down = s.core.pointer
        check(down and abs(px + 16383) < 400 and abs(py - 16383) < 400, f"touch screen: {s.core.pointer}")
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))
        d.steps(3)
        check(not s.core.pointer[2], "touch screen: not released")
    # menu of the game
    d.key(K.K_ESCAPE)
    if check(app.menus.open, f"{name}: Esc does not open the menu"):
        f = s.frame_count
        seen = set()
        walk(app, d, "game", seen)
        check(s.frame_count == f, f"{name}: game runs behind the menu")
        d.shot(f"{name}_menu")
        d.key(K.K_ESCAPE)
        nothing_open(app, d, f"{name}: game menu")
    # cheat by keyboard
    app.open_cheats_menu()
    app._new_cheat()
    d.text("010342C1" if name in ("gb", "gbc") else "02000000 00000001")
    d.key(K.K_RETURN)
    d.text("One")
    d.key(K.K_RETURN)
    check([c["name"] for c in s.cheats] == ["One"] and s.cheats[0]["enabled"], f"{name}: cheat {s.cheats}")
    app.close_menus()
    d.run(.3)
    s.cheats.clear()
    s.save_cheats()
    # leave and resume
    frame = s.core.frame.copy()
    app._to_library()
    d.steps(3)
    check(app.session is None and os.path.isfile(app._auto_path(game)), f"{name}: no automatic state")
    check(os.path.isfile(os.path.join(config.DIRS["covers"], game.stem + ".png")), f"{name}: no preview picture")
    d.shot(f"{name}_library")
    d.key(K.K_RETURN)
    check(app.menus.open, f"{name}: no start menu")
    d.shot(f"{name}_start")
    d.key(K.K_RETURN)
    check(app.session and d.osd("Resumed where you left off"), f"{name}: resume")
    app._run_frames(1, audio=False)
    diff = abs(app.session.core.frame.astype(int) - frame.astype(int)).mean()
    check(diff < 40, f"{name}: other picture after resuming ({diff:.0f})")
    app.stop_game()
    check(app.info(game).get("playtime", 0) > 5, f"{name}: play time")


@part
def playing(app, d):
    for sy, g in common.samples(ROMS).items():
        own = next(x for x in app.games if x.path == g.path)
        play(app, d, own)


@part
def sizes(app, d):
    """No exception and nothing outside the window at any size."""
    from emu import i18n
    g = next(iter(common.samples(ROMS).values()))
    game = next(x for x in app.games if x.path == g.path)
    orig = app.canvas.text
    bad = set()

    def text(s, pos, size, *a, **k):
        r = orig(s, pos, size, *a, **k)
        W, H = app.size
        if r and (r.x < -2 or r.right > W + 2) and s:
            bad.add((app.size, str(s)[:40]))
        return r
    old = app.win.size
    app.start_game(game)
    app.stop_game()
    for size in ((640, 480), (800, 600), (1280, 720), (1080, 1400), (1920, 1080), (2560, 1080), (3840, 2160)):
        app.win.size = size
        app._resized()
        app.size = size                                  # hidden windows may be limited by the desktop
        app.canvas.text = text
        for lang in ("en", "de"):
            i18n.set_language(lang)
            for name, fn in (("library", lambda: None), ("settings", app.open_settings), ("controls", app.open_controls),
                             ("about", app.open_about), ("imprint", app.open_imprint), ("help", app.open_help),
                             ("options", lambda: app.open_game_options(game)),
                             ("start", lambda: app.open_game_launcher(game))):
                fn()
                for _ in range(3):
                    app.ui_dirty = True
                    app._render()
                if lang == "de":
                    d.shot(f"size_{size[0]}x{size[1]}_{name}")
                app.close_menus()
    app.canvas.text = orig
    i18n.set_language("en")
    app.win.size = old
    app._resized()
    check(not bad, f"text outside the window: {sorted(bad)[:8]}")


@part
def files(app, d):
    """File outside the library, own cover, second window, damaged settings, import."""
    g = common.samples(ROMS)
    g = g.get("gbc") or next(iter(g.values()))
    ext = os.path.splitext(g.path)[1]
    folder = os.path.join(DATA, "outside")
    os.makedirs(folder)
    p = os.path.join(folder, "My (Test) Game é" + ext)
    shutil.copyfile(g.path, p)
    n = len(app.games)
    pygame.event.post(pygame.event.Event(pygame.DROPFILE, file=p))
    d.steps(3)
    check(app.session and app.session.game.path == p, "dropped file does not start")
    check(len(app.games) == n + 1, "dropped file not in the library")
    # a second window must not use the same save file
    lock = config.file_lock(app.save_lock.path, wait=0)
    with lock:
        check(not lock.ok, "save file is not locked")
    app.stop_game()
    game = next(x for x in app.games if x.path == p)
    with config.file_lock(os.path.join(config.DIRS["logs"], game.stem + ".lock"), wait=0) as other:
        check(other.ok, "lock not released")
        app.start_game(game)
        check(app.session and app.session.game.stem.endswith(" [2]"), "no second save file")
        app.stop_game()
    pic = os.path.join(DATA, "pic.png")
    s = pygame.Surface((2000, 3000), 0, 32)
    s.fill((10, 200, 90))
    pygame.image.save(s, pic)
    app.set_cover(game, pic)
    check(app._picture(game)[1] == "art", "own cover")
    pygame.event.post(pygame.event.Event(pygame.DROPFILE, file=pic))
    d.steps(2)
    check(d.osd("This file is not a supported game: {name}"), "wrong file type is not reported")
    # broken game file
    q = os.path.join(folder, "Broken.nds")
    with open(q, "wb") as fh:
        fh.write(b"\0" * 100)
    app.open_path(q)
    d.steps(2)
    app.stop_game()
    # import: newer files are kept, older ones are replaced after a backup
    src = os.path.join(DATA, "old")
    for sub in ("saves", "states", "cheats"):
        os.makedirs(os.path.join(src, sub))
    now = time.time()
    for name, age, own_age, want in (("new", 0, None, b"src"), ("older", 100, 0, b"own"), ("newer", 0, 100, b"src")):
        a, b = os.path.join(src, "saves", name + ".srm"), os.path.join(config.DIRS["saves"], name + ".srm")
        for path, data, when in ((a, b"src", age), (b, b"own", own_age)):
            if when is not None:
                with open(path, "wb") as fh:
                    fh.write(data)
                os.utime(path, (now - when, now - when))
    with open(os.path.join(src, "config.json"), "w", encoding="utf-8") as fh:
        json.dump({"games": {"new": {"playtime": 77, "last": 5}}, "profiles": {"Mine": {"keys": {"A": ["q"]}, "pad": {}}}}, fh)
    stats = app.import_from(src)
    check(stats and stats["copied"] == 2 and stats["kept"] == 1, f"import: {stats}")
    for name, want in (("new", b"src"), ("older", b"own"), ("newer", b"src")):
        with open(os.path.join(config.DIRS["saves"], name + ".srm"), "rb") as fh:
            check(fh.read() == want, f"import: {name}")
    check(app.cfg["games"]["new"]["playtime"] == 77 and app.cfg["profiles"]["Mine"]["keys"]["A"] == ["q"],
          "import: settings")
    check(app.import_from(os.path.join(DATA, "outside")) is None, "import of a wrong folder")
    app.cfg.save()
    # damaged settings must not prevent the start
    for bad in ("{", "[]", '{"window": "x", "volume": "loud", "games": 5, "profiles": []}', ""):
        with open(config.CONFIG_PATH, "w", encoding="utf-8") as fh:
            fh.write(bad)
        try:
            c = config.Config()
            check(isinstance(c["games"], dict) and c["keys"]["A"], f"damaged settings {bad!r}")
        except Exception as exc:                          # noqa: BLE001
            check(False, f"damaged settings {bad!r}: {exc!r}")
    app.cfg.save()
    check(paths.read_json(config.CONFIG_PATH), "settings not saved")


app = A.App(hidden=not SHOW)
app.log = lambda m: None
driver = common.Driver(app)
for fn in parts:
    if ONLY and fn.__name__ not in ONLY:
        continue
    print(fn.__name__, flush=True)
    try:
        fn(app, driver)
    except Exception as exc:                              # noqa: BLE001
        import traceback
        traceback.print_exc()
        check(False, f"{fn.__name__}: {exc!r}")
        app.menus.clear()
        app.menus.capture = app.menus.textinput = None
        app.session and app.stop_game()
driver.key(K.K_ESCAPE)
check(not app.running, "Esc does not quit the library")
app.shutdown()
common.finish()
