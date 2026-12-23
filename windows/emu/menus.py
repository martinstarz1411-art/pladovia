"""All menu pages (mixin of the application)."""
from __future__ import annotations

import copy
import json
import os
import time

import pygame

from . import brand, i18n, importer, paths, roms, ui
from .config import (ACTION_NAMES, DATA, DEFAULT_KEYS, DEFAULT_PAD, DIRS, FF_STEPS, GAME_BUTTONS, HOTKEYS, RES, SLOTS)
from .gamepads import LABELS as PAD_LABELS, SETUP_STEPS
from .i18n import t
from .session import state_time
from .ui import Item, Menu

NDS_LAYOUTS = [
    ("top-bottom", "Stacked"), ("left-right", "Side by side"),
    ("largescreen-top", "Large top + small"), ("largescreen-bottom", "Large bottom + small"),
    ("hybrid-top", "Hybrid (large top)"), ("hybrid-bottom", "Hybrid (large bottom)"),
    ("top", "Top only"), ("bottom", "Bottom only (touch)"),
]
SWAPPED = [("bottom-top", "Stacked, swapped"), ("right-left", "Side by side, swapped")]

ONOFF = {"ON": "On", "OFF": "Off", "enabled": "On", "disabled": "Off", "yes": "On", "no": "Off"}
# Options of the cores that are offered, with own texts: key -> (label, {value: text} or format, needs restart)
CORE_OPTIONS = {
    "mgba_gb_colors": ("Colour palette for GB games", {"Grayscale": "Greyscale", "DMG Green": "Classic green",
                                                       "GB Pocket": "Silver", "GB Light": "Turquoise"}, False),
    "mgba_interframe_blending": ("Blend consecutive frames", {
        "OFF": "Off", "mix": "Simple", "mix_smart": "Smart", "lcd_ghosting": "LCD afterglow",
        "lcd_ghosting_fast": "LCD afterglow (fast)"}, False),
    "mgba_audio_low_pass_filter": ("Soften the sound (low-pass filter)", ONOFF, False),
    "mgba_audio_low_pass_range": ("Strength of the low-pass filter", "{} %", False),
    "mgba_allow_opposing_directions": ("Allow opposite directions at once", ONOFF, False),
    "mgba_solar_sensor_level": ("Light sensor level", {"sensor": "Sensor"}, False),
    "mgba_frameskip": ("Skip frames", {"disabled": "Off", "auto": "Automatic", "auto_threshold": "Automatic (threshold)",
                                       "fixed_interval": "Fixed interval"}, False),
    "mgba_frameskip_interval": ("Skipped frames (fixed interval)", {}, False),
    "melonds_audio_interpolation": ("Sound interpolation", {
        "disabled": "Off", "linear": "Linear", "cosine": "Cosine", "cubic": "Cubic", "gaussian": "Gaussian"}, False),
    "melonds_audio_bitdepth": ("Sound resolution", {"auto": "Automatic", "10bit": "10 bit", "16bit": "16 bit"}, False),
    "melonds_screen_gap": ("Gap between the screens", "{} px", False),
    "melonds_hybrid_ratio": ("Size ratio of the large layouts", "{} : 1", False),
    "melonds_hybrid_small_screen": ("Small screens in the hybrid layout", {"both": "Both", "one": "One"}, False),
    "melonds_secondary_screen_scale": ("Size of the second screen", "{} %", False),
    "melonds_show_cursor": ("Touch cursor", {"timeout": "Hide after a while", "disabled": "Off",
                                             "touching": "While touching", "always": "Always"}, False),
    "melonds_mic_input": ("Microphone key produces", {"silence": "Silence", "blow": "Blowing", "noise": "Noise"}, False),
    "melonds_slot2_device": ("Second cartridge slot", {
        "auto": "Automatic", "rumble-pak": "Rumble", "expansion-pak": "Memory expansion", "solar1": "Light sensor 1",
        "solar2": "Light sensor 2", "solar3": "Light sensor 3", "motion-pak-homebrew": "Motion sensor 1",
        "motion-pak-retail": "Motion sensor 2"}, True),
    "melonds_jit_enable": ("Fast processor emulation", ONOFF, True),
    "melonds_threaded_renderer": ("Draw 3D graphics in parallel", ONOFF, True),
    "melonds_start_time_mode": ("Clock", {"real": "Real time", "sync": "Synchronised", "relative": "Shifted",
                                          "absolute": "Fixed start"}, True),
}


def short_path(p, n=44):
    return p if len(p) <= n else "…" + p[-(n - 1):]


KEY_NAMES = {"up": "Arrow ↑", "down": "Arrow ↓", "left": "Arrow ←", "right": "Arrow →", "return": "Enter",
             "enter": "Enter (number pad)", "space": "Space", "escape": "Esc", "backspace": "Backspace",
             "left shift": "Left Shift", "right shift": "Right Shift", "left ctrl": "Left Ctrl",
             "right ctrl": "Right Ctrl", "left alt": "Left Alt", "right alt": "Right Alt", "page up": "Page up",
             "page down": "Page down", "[+]": "+ (number pad)", "[-]": "− (number pad)", "home": "Home", "end": "End",
             "insert": "Ins", "caps lock": "Caps Lock"}


def key_label(names):
    return ", ".join(t(KEY_NAMES[n]) if n in KEY_NAMES else n.upper() if len(n) == 1 else n.title()
                     for n in names) or "–"


class Menus:
    RAW_CORE_OPTIONS = False             # also show every other option with its original text

    # ------------------------------------------------------------ hooks for add-ons
    def ext_launcher_items(self, game, resumable, items):
        """Change the start menu of a game."""
        return items

    def ext_has_launcher(self, game):
        """Always show the start menu for this game."""
        return False

    def ext_game_menu(self, items):
        return items

    def ext_settings(self, page, items):
        """Change a settings page; page: main, display, audio, play, library, controller, about."""
        return items

    def ext_import(self, stats):
        """After the import of user data."""

    # ------------------------------------------------------------ basics
    def _push(self, menu):
        self.menus.push(menu)
        self._update_repeat()
        self.ui_dirty = True

    def _menu_closed(self):
        self._update_repeat()
        self.next_t = time.perf_counter()
        self.cfg.save()
        self.ui_dirty = True

    def close_menus(self):
        self.menus.clear()
        self._menu_closed()

    def _text_input(self, prompt, cb, text=""):
        self.menus.textinput = {"prompt": prompt, "text": text, "callback": cb}
        pygame.key.start_text_input()
        self.ui_dirty = True

    def _back(self):
        return Item(t("Back"), action=self.menus.pop)

    # ------------------------------------------------------------ starting a game
    def open_game_launcher(self, game):
        auto = self._auto_path(game)
        has_auto = os.path.isfile(auto)
        second = self.second_items(game)
        if not has_auto and not second and not self.ext_has_launcher(game):
            self.start_game(game)
            return

        def items():
            its = []
            if has_auto:
                its.append(Item(t("Resume"), get=lambda: self.fmt_date(state_time(auto)),
                                action=lambda: self.start_game(game, True)))
                its.append(Item(t("Start normally"), action=lambda: self.start_game(game, False)))
            else:
                its.append(Item(t("Play"), action=lambda: self.start_game(game, False)))
            its += second
            its.append(Item(t("Cancel"), action=self.menus.pop))
            return self.ext_launcher_items(game, has_auto, its)
        self._push(Menu(game.name, items, subtitle=game.system_name, preview=lambda c, r, it: self._preview_file(
            c, r, auto + ".png") if has_auto else self._preview_tile(c, r, game)))

    def second_items(self, game):
        g = self.second_game(game)
        auto = self._auto_path(g)
        if not (os.path.isfile(auto) or os.path.isfile(os.path.join(DIRS["saves"], g.stem + ".srm"))):
            return []
        return [Item(t("Second save file"), action=lambda: self.start_game(g, os.path.isfile(auto)))]

    # ------------------------------------------------------------ pictures next to a menu
    def _preview_surface(self, key, make):
        """Texture of a preview; only the latest one is kept."""
        old = getattr(self, "_preview_tex", None)
        if old is None or old[0] != key:
            surf = make()
            self._preview_tex = old = (key, self.canvas.upload(surf) if surf else None,
                                       surf.get_size() if surf else (0, 0))
        return old[1], old[2]

    def _fit_preview(self, c, rect, tex, size, caption=""):
        s = self.scale
        room = pygame.Rect(rect.x, rect.y, rect.w, rect.h - int(34 * s))
        if tex:
            k = min(room.w / size[0], room.h / size[1])
            r = pygame.Rect(0, 0, int(size[0] * k), int(size[1] * k))
            r.midtop = (room.centerx, room.y + 4 * s)
            c.image(tex, r)
            c.border(r.inflate(2, 2), ui.LINE, 0, max(1, s))
            y = r.bottom + 10 * s
        else:
            c.icon("clock", (room.centerx, room.y + 80 * s), 44 * s, ui.LINE)
            c.text(t("No preview picture"), (room.centerx, room.y + 124 * s), 16 * s, ui.DIM, anchor="center", maxw=room.w)
            y = room.y + 150 * s
        if caption:
            c.text(caption, (rect.centerx, min(y, rect.bottom - 24 * s)), 14 * s, ui.DIM, anchor="midtop", maxw=rect.w)

    def _preview_file(self, c, rect, path, caption=""):
        def make():
            try:
                return pygame.image.load(path)
            except (pygame.error, OSError):
                return None
        try:
            key = (path, os.path.getmtime(path))
        except OSError:
            key = (path, 0)
        self._fit_preview(c, rect, *self._preview_surface(key, make), caption)

    def _preview_tile(self, c, rect, game):
        size = (int(rect.w), int(rect.w * .7))
        tex = self.thumb(game, size, int(12 * self.scale), now=True)
        c.image(tex, (rect.x, rect.y + 4 * self.scale, *size))

    def _preview_frame(self, c, rect, item):
        s = self.session
        if not s:
            return
        pt = self.info(s.game).get("playtime", 0) + (time.monotonic() - self.play_start if self.play_start else 0)
        tex, size = self._preview_surface(("frame", s.frame_count), self._frame_surface)
        self._fit_preview(c, rect, tex, size, t("Play time: {time}", time=self.fmt_time(pt)))

    # ------------------------------------------------------------ menu in a game
    def open_game_menu(self):
        s = self.session
        if s is None:
            return
        self.audio.clear()
        self.osd.clear()

        def then_close(fn):
            fn()
            self.close_menus()

        def items():
            slot = self._slot()
            when = state_time(s.state_path(slot))
            its = [
                Item(t("Continue"), action=self.close_menus),
                Item(t("Save to slot {slot}", slot=slot), action=lambda: then_close(lambda: self.save_slot(self._slot()))),
                Item(t("Load from slot {slot}", slot=slot), enabled=when is not None,
                     get=lambda: self.fmt_date(when) if when else t("empty"),
                     action=lambda: then_close(lambda: self.load_slot(self._slot()))),
                Item(t("Active slot"), "choice", get=self._slot,
                     set=lambda v: self.cfg.game(s.game.stem).__setitem__("slot", v),
                     choices=[(i, str(i)) for i in range(1, SLOTS + 1)]),
                Item(t("All save states …"), "submenu", action=self.open_states_menu),
            ]
            if s.game.system == "nds":
                its.append(Item(t("Screen layout"), "choice", get=lambda: self.cfg.get("nds_layout", "top-bottom"),
                                set=self.set_layout, choices=[(k, t(v)) for k, v in NDS_LAYOUTS + SWAPPED]))
            its += [
                Item(t("Screenshot"), action=lambda: (self.close_menus(), self.screenshot())),
                Item(t("Cheats …"), "submenu", action=self.open_cheats_menu),
                Item(t("Settings …"), "submenu", action=self.open_settings),
                Item(t("Advanced core options …"), "submenu", action=self.open_core_options),
                Item(t("Reset the game …"), "submenu", action=self._confirm_reset),
                Item(t("Back to the library"), action=self._to_library),
                Item(t("Quit"), action=self.quit),
            ]
            return self.ext_game_menu(its)
        sub = f"{s.game.system_name} · {s.core.name}"
        if s.rewind_interval and self.cfg.get("rewind"):
            sub += " · " + t("Rewind: {n} s available", n=f"{s.rewind_seconds():.0f}")
        self._push(Menu(s.game.name, items, subtitle=sub, preview=self._preview_frame))

    def _confirm_reset(self):
        def do():
            self.session.core.reset()
            self.session.clear_rewind()
            self.close_menus()
            self.message(t("The game was reset"))
        self._push(Menu(t("Reset the game?"), lambda: [
            Item(t("Progress that is not saved gets lost. Progress saved inside the game is kept."), "info"),
            Item(t("No"), action=self.menus.pop), Item(t("Yes, reset"), action=do)]))

    # ------------------------------------------------------------ save states
    def open_states_menu(self):
        s = self.session

        def items():
            its = []
            for slot in [*range(1, SLOTS + 1), "auto"]:
                p = s.state_path(slot)
                when = state_time(p)
                its.append(Item(self._slot_name(slot), "submenu",
                                get=lambda when=when: self.fmt_date(when) if when else t("empty"),
                                action=lambda slot=slot: self._state_actions(slot), data=slot,
                                on_delete=(lambda p=p: self._delete_state(p)) if when else None))
            return its
        self._push(Menu(t("Save states"), items, preview=lambda c, r, it: it and self._preview_file(
            c, r, s.state_path(it.data) + ".png")))

    @staticmethod
    def _slot_name(slot):
        return t("Automatic") if slot == "auto" else t("Slot {slot}", slot=slot)

    def _state_actions(self, slot):
        s = self.session
        path = s.state_path(slot)
        exists = os.path.isfile(path)

        def items():
            its = []
            if exists:
                its.append(Item(t("Load"), action=lambda: (self.load_slot(slot), self.close_menus())))
            if slot != "auto":
                its.append(Item(t("Save here (overwrites)") if exists else t("Save here"),
                                action=lambda: (self.save_slot(slot), self.close_menus())))
            if exists:
                its.append(Item(t("Delete"), action=lambda: (self._delete_state(path), self.menus.pop())))
            return its + [self._back()]
        self._push(Menu(self._slot_name(slot), items, preview=lambda c, r, it: self._preview_file(c, r, path + ".png")))

    def _delete_state(self, p):
        for f in (p, p + ".png"):
            if os.path.isfile(f):
                os.remove(f)
        self.message(t("Save state deleted"))

    # ------------------------------------------------------------ cheats
    def open_cheats_menu(self):
        s = self.session

        def toggle(ch, v):
            ch["enabled"] = bool(v)
            s.save_cheats()

        def delete(ch):
            s.cheats.remove(ch)
            s.save_cheats()

        def items():
            its = [Item(t("Add a cheat code …"), action=self._new_cheat)]
            for ch in s.cheats:
                its.append(Item(ch.get("name", "Cheat"), "toggle", get=lambda ch=ch: ch.get("enabled", False),
                                set=lambda v, ch=ch: toggle(ch, v), on_delete=lambda ch=ch: delete(ch),
                                hint=t("Del = delete") + "  ·  " + ch.get("code", "")[:90]))
            if not s.cheats:
                its.append(Item(t("No cheats yet"), "info"))
            return its + [self._back()]
        self._push(Menu(t("Cheats"), items, subtitle=t("Cheats can damage save files – save first!")))

    def _new_cheat(self):
        def got_code(code):
            code = code.strip()
            if not code:
                return

            def got_name(name):
                cheats = self.session.cheats
                cheats.append({"name": name.strip() or f"Cheat {len(cheats) + 1}", "code": code, "enabled": True})
                self.session.save_cheats()
                self.message(t("Cheat added and switched on"))
                if self.menus.top:
                    self.menus.top.refresh()
            self._text_input(t("Name of the cheat:"), got_name)
        self._text_input(t("Enter the cheat code (separate several lines with +):"), got_code)

    # ------------------------------------------------------------ settings
    def _opt(self, key, label, kind="toggle", choices=None, hint=""):
        return Item(label, kind, get=lambda: self.cfg.get(key), set=lambda v: self.set_cfg(key, v),
                    choices=choices, hint=hint)

    def _page(self, page, title, items):
        self._push(Menu(title, lambda: self.ext_settings(page, items()) + [self._back()]))

    def open_settings(self):
        def items():
            return self.ext_settings("main", [
                Item(t("Display …"), "submenu", action=self.open_display),
                Item(t("Sound …"), "submenu", action=self.open_sound),
                Item(t("Speed and saving …"), "submenu", action=self.open_play),
                Item(t("Controller …"), "submenu", action=self.open_controllers,
                     get=lambda: ", ".join(d.name for d in self.controllers.values()) or t("none connected")),
                Item(t("Key bindings …"), "submenu", action=self.open_controls, get=lambda: self._profile_name()),
                Item(t("Show all keys"), "submenu", action=self.open_help),
                Item(t("Library and folders …"), "submenu", action=self.open_folders),
                Item(t("Language"), "choice", get=lambda: self.cfg.get("language"), set=self.set_language,
                     choices=[(k, t("System default") if k == "auto" else n) for k, n in i18n.LANGUAGES]),
                Item(t("About and licences …"), "submenu", action=self.open_about),
            ]) + [self._back()]
        self._push(Menu(t("Settings"), items))

    def set_language(self, code):
        """Switch immediately; the open menus are built again in the new language."""
        self.set_cfg("language", code)
        i18n.set_language(code)
        self.lib_changed()
        in_game = self.session is not None and len(self.menus.stack) > 1
        self.menus.clear()
        if in_game:
            self.open_game_menu()
        self.open_settings()
        self.menus.top.sel = next((i for i, it in enumerate(self.menus.top.items)
                                   if getattr(it.label, "key", "") == "Language"), 0)

    def open_display(self):
        self._page("display", t("Display"), lambda: [
            self._opt("filter", t("Picture filter"), "choice",
                      [("sharp", t("Sharp")), ("soft", t("Soft")), ("lcd", t("LCD grid"))]),
            self._opt("integer_scale", t("Whole-number scaling only")),
            self._opt("fullscreen", t("Full screen")),
            self._opt("vsync", t("VSync")),
            self._opt("show_fps", t("Show frame rate")),
            self._opt("gb_colors", t("GB colours"), "choice",
                      [("auto", t("Colourised")), ("original", t("Classic green")), ("sgb", t("Enhanced with border"))],
                      hint=t("Applies when a game is started")),
            self._opt("color_correction", t("Colour correction (GBA/GBC)"), hint=t("Applies when a game is started")),
            self._opt("ui_size", t("Interface size"), "choice",
                      [(v / 100, f"{v} %") for v in (80, 90, 100, 110, 125, 150)]),
        ])

    def open_sound(self):
        self._page("audio", t("Sound"), lambda: [
            self._opt("volume", t("Volume"), "choice", [(round(i / 10, 1), f"{i * 10} %") for i in range(11)]),
            self._opt("audio_latency", t("Audio buffer"), "choice",
                      [(32, t("32 ms (very direct)")), (48, "48 ms"), (64, t("64 ms (recommended)")), (96, "96 ms"),
                       (128, t("128 ms (very stable)"))]),
        ])

    def open_play(self):
        self._page("play", t("Speed and saving"), lambda: [
            self._opt("ff_speed", t("Fast-forward speed"), "choice",
                      [(v, f"{v}×" if v else t("Unlimited")) for v in FF_STEPS]),
            self._opt("slowmo_speed", t("Slow motion"), "choice", [(0.25, "25 %"), (0.5, "50 %"), (0.75, "75 %")]),
            self._opt("rewind", t("Rewind (hold R)")),
            self._opt("resume", t("Remember the moment on exit")),
            self._opt("pause_on_focus_loss", t("Pause when the window is inactive")),
        ])

    def open_folders(self):
        self._page("library", t("Library and folders"), lambda: [
            Item(t("Games folder"), action=self.choose_rom_dir, get=lambda: short_path(roms.ROM_DIR)),
            Item(t("Search for games again"), action=self.rescan_message, hint="F5"),
            Item(t("Folders"), "head"),
            Item(t("Open the games folder"), action=lambda: paths.open_folder(roms.ROM_DIR)),
            Item(t("Open the saves folder"), action=lambda: paths.open_folder(DIRS["saves"])),
            Item(t("Open the screenshots folder"), action=lambda: paths.open_folder(DIRS["screenshots"])),
            Item(t("Import"), "head"),
            Item(t("Import from another folder …"), action=self.import_data, enabled=self.session is None),
        ])

    def import_data(self):
        folder = paths.choose_folder(t("Choose the data folder of an earlier version"))
        self.after_dialog()
        if folder:
            self.import_from(folder)

    def import_from(self, folder):
        self.message(t("Importing …"), 1)
        self._render()
        try:
            stats = importer.run(folder, self.cfg)
        except (OSError, ValueError) as exc:
            self.log(f"import failed: {exc!r}")
            self.message(t("Import failed: {error}", error=exc), 8)
            return None
        if stats is None:
            self.message(t("No saves were found in this folder"), 6)
            return None
        self.ext_import(stats)
        self.thumbs.clear()
        self.rescan()
        self.message(t("Imported: {copied} files, {kept} already up to date", copied=stats["copied"], kept=stats["kept"])
                     + (" · " + t("{n} failed", n=stats["failed"]) if stats["failed"] else ""), 8)
        return stats

    # ------------------------------------------------------------ about and licences
    def open_about(self):
        def items():
            its = [
                Item(brand.NAME + " " + brand.VERSION, "head"),
                Item(t("Emulator for GB, GBC, GBA and NDS games"), "info"),
                Item(brand.COPYRIGHT, "info"),
                Item(t("Free software"), "head"),
                Item(t("This program is free software under the GNU General Public License, version 3 or later. You may "
                       "use, study, share and change it under its terms. It comes with ABSOLUTELY NO WARRANTY."), "info"),
                Item(t("Show the licence"), action=lambda: self.open_text("LICENSE.txt")),
                Item(t("Third-party components …"), "submenu", action=self.open_licenses),
                Item(t("Source code"), "head"),
                Item((t("The complete source code can be downloaded here:") + " " + brand.SOURCE_URL) if brand.SOURCE_URL else
                     t("The complete source code is offered together with this program, at the same place where you "
                       "received it."), "info"),
                *([Item(t("Legal notice and contact"), "submenu", action=self.open_imprint)] if brand.IMPRINT else []),
                Item(t("Notice"), "head"),
                Item(t("This program contains no games and no system software. Use only games that you legally own."),
                     "info"),
                Item(t("{name} is an independent project. It is not affiliated with, authorised or endorsed by any "
                       "console manufacturer or game publisher. All trademarks belong to their respective owners; "
                       "system names only describe compatibility.", name=brand.NAME), "info"),
                Item(t("Your data"), "head"),
                Item(t("The program works offline and sends no data. Saves and settings are stored here:") + " " + DATA,
                     "info"),
            ]
            return self.ext_settings("about", its) + [self._back()]
        self._push(Menu(t("About and licences"), items))

    def open_imprint(self):
        def items():
            its = []
            for block in brand.IMPRINT.split("\n\n"):
                head, *lines = block.split("\n")
                its += [Item(head, "head"), *(Item(x, "info") for x in lines)]
            return its + [self._back()]
        self._push(Menu(t("Legal notice and contact"), items))

    def open_text(self, *parts):
        p = os.path.join(RES, *parts)
        if os.path.isfile(p):
            os.startfile(p)
        else:
            self.message(t("File not found: {name}", name=parts[-1]), 4)

    def open_licenses(self):
        try:
            with open(os.path.join(RES, "licenses", "components.json"), encoding="utf-8") as fh:
                comps = json.load(fh)
        except (OSError, ValueError):
            comps = []
        comps = comps.get("components", []) if isinstance(comps, dict) else comps

        def items():
            its = []
            for c in comps:
                files = c["file"] if isinstance(c.get("file"), list) else [c.get("file")]
                its.append(Item(f"{c['name']} {c.get('version') or ''}".strip(), "submenu",
                                get=lambda c=c: c.get("license", ""),
                                action=lambda c=c, files=files: self._open_component(c, files)))
            return its + [self._back()]
        self._push(Menu(t("Third-party components"), items))

    def _open_component(self, c, files):
        def items():
            its = [Item(x, "info") for x in (c.get("license"), c.get("copyright"), c.get("url")) if x]
            for f in dict.fromkeys(x for x in files if x):
                its.append(Item(t("Show the licence"), get=lambda f=f: os.path.basename(f),
                                action=lambda f=f: self.open_text("licenses", os.path.basename(f))))
            return its + [self._back()]
        self._push(Menu(c["name"], items))

    # ------------------------------------------------------------ keys
    def _profile_name(self, name=None):
        name = self.cfg.get("profile", "Standard") if name is None else name
        return t("Default") if name == "Standard" else name

    def open_help(self):
        def items():
            its = [Item(t("Mouse"), "head"),
                   Item(t("Left button = touch screen (NDS)   ·   right button = menu"), "info"),
                   Item(t("Save states"), "head"),
                   Item(t("1–9, 0 = save to slot 1–10   ·   Ctrl + digit = load"), "info")]
            for title, actions in ((t("Game buttons"), GAME_BUTTONS), (t("Program functions"), HOTKEYS)):
                its.append(Item(title, "head"))
                its += [Item(t(ACTION_NAMES[a]), "info", get=lambda a=a: key_label(self.cfg["keys"].get(a, [])))
                        for a in actions]
            return its + [self._back()]
        self._push(Menu(t("All keys"), items))

    def open_controls(self):
        c = self.cfg

        def switch(name):
            c.use_profile(name)
            c.save()
            self.message(t("Set “{name}” is active", name=self._profile_name()), 1.5)

        def valid(name):
            name = (name or "").strip()[:30]
            if name in c["profiles"] or name == t("Default"):
                self.message(t("“{name}” already exists", name=name), 2)
                return None
            return name or None

        def save_as():
            def got(name):
                name = valid(name)
                if name:
                    c["profiles"][name] = copy.deepcopy({"keys": c["keys"], "pad": c["pad"]})
                    switch(name)
            self._text_input(t("Name of the new set:"), got)

        def rename():
            old = c["profile"]

            def got(name):
                name = valid(name)
                if name:
                    c["profiles"] = {(name if k == old else k): v for k, v in c["profiles"].items()}
                    switch(name)
            self._text_input(t("New name for “{name}”:", name=self._profile_name(old)), got)

        def delete():
            old = c["profile"]
            if len(c["profiles"]) <= 1:
                self.message(t("The last set cannot be deleted"), 2)
                return
            del c["profiles"][old]
            switch(next(iter(c["profiles"])))
            self.message(t("Set “{name}” deleted", name=self._profile_name(old)), 2)

        def reset():
            for store, default in (("keys", DEFAULT_KEYS), ("pad", DEFAULT_PAD)):
                c[store].clear()
                c[store].update(copy.deepcopy(default))
            c.save()
            self.message(t("“{name}” reset to the defaults", name=self._profile_name()), 2)

        def items():
            return [
                Item(t("Active set"), "choice", get=lambda: c["profile"], set=switch,
                     choices=[(n, self._profile_name(n)) for n in c["profiles"]]),
                Item(t("Keyboard"), "head"),
                Item(t("Game buttons …"), "submenu", action=lambda: self.open_bindings("key", GAME_BUTTONS, t("Game buttons"))),
                Item(t("Program functions …"), "submenu",
                     action=lambda: self.open_bindings("key", HOTKEYS, t("Program functions"))),
                Item(t("Controller"), "head"),
                Item(t("Game buttons …"), "submenu", action=lambda: self.open_bindings("pad", GAME_BUTTONS, t("Game buttons"))),
                Item(t("Program functions …"), "submenu",
                     action=lambda: self.open_bindings("pad", HOTKEYS, t("Program functions"))),
                Item(t("Detect or set up a controller …"), "submenu", action=self.open_controllers),
                Item(t("Sets"), "head"),
                Item(t("Save as a new set …"), action=save_as),
                Item(t("Rename the active set …"), action=rename),
                Item(t("Delete the active set"), action=delete, enabled=len(c["profiles"]) > 1),
                Item(t("Reset the active set"), action=reset),
                self._back(),
            ]
        self._push(Menu(t("Key bindings"), items))

    def open_bindings(self, kind, actions, title):
        store = "keys" if kind == "key" else "pad"

        def label(names):
            return key_label(names) if kind == "key" else ", ".join(t(PAD_LABELS.get(n, n)) for n in names) or "–"

        def bind(action, add=False):
            def cb(name):
                binds = self.cfg[store]
                if name is None:
                    binds[action] = []
                else:
                    for a, ns in binds.items():          # a key has only one meaning
                        if name in ns and a != action:
                            ns.remove(name)
                    if add:
                        if name not in binds[action]:
                            binds[action].append(name)
                    else:
                        binds[action] = [name]
                self.cfg.save()
                if self.menus.top:
                    self.menus.top.refresh()
            name = t(ACTION_NAMES[action])
            prompt = (t("Press a key for “{name}” …", name=name) if kind == "key"
                      else t("Press a controller button for “{name}” …", name=name))
            self.menus.capture = (prompt, cb, kind)
            self.ui_dirty = True

        def clear(a):
            self.cfg[store][a] = []
            self.cfg.save()

        def items():
            its = [Item(t(ACTION_NAMES[a]), get=lambda a=a: label(self.cfg[store].get(a, [])),
                        action=lambda a=a: bind(a), on_delete=lambda a=a: clear(a),
                        hint=t("Enter = new binding   Del = remove binding")) for a in actions]
            its.append(Item(t("Add a second key"), "head"))
            its += [Item("+ " + t(ACTION_NAMES[a]), action=lambda a=a: bind(a, add=True)) for a in actions]
            return its + [self._back()]
        where = t("Keyboard") if kind == "key" else t("Controller")
        self._push(Menu(title, items, subtitle=f"{where} · {self._profile_name()}"))

    # ------------------------------------------------------------ controllers
    def open_controllers(self):
        def items():
            its = [Item(t("Connected"), "head")]
            for d in self.controllers.values():
                status = t("own setup") if d.custom else t("recognised") if d.ready else t("setup needed")
                its.append(Item(d.name, "submenu", action=lambda d=d: self._open_pad_device(d),
                                get=lambda status=status: status))
            if not self.controllers:
                its.append(Item(t("No controller connected. Plug it in by USB or pair it in the Windows Bluetooth settings."),
                                "info"))
            its += [
                Item(t("Search again"), action=self._open_controllers),
                Item(t("Menu control"), "head"),
                Item((t("Confirm: right button · Back: bottom button") if self._menu_confirm_right()
                      else t("Confirm: bottom button · Back: right button"))
                     + " · " + t("Menu: Home or Select + Start"), "info"),
                Item(t("Confirm button in menus"), "choice", get=lambda: self.cfg.get("menu_confirm", "auto"),
                     set=lambda v: self.set_cfg("menu_confirm", v),
                     choices=[("auto", t("Automatic")), ("bottom", t("Bottom button")), ("right", t("Right button"))],
                     hint=t("Automatic follows the labels of the controller. Start always confirms.")),
                Item(t("Stick dead zone"), "choice", get=lambda: self.cfg["controller_deadzone"],
                     set=lambda v: self.set_cfg("controller_deadzone", v),
                     choices=[(v / 100, f"{v} %") for v in (20, 30, 40, 50, 60)]),
                Item(t("Buttons"), "head"),
                Item(t("Game buttons …"), "submenu", action=lambda: self.open_bindings("pad", GAME_BUTTONS, t("Game buttons"))),
                Item(t("Program functions …"), "submenu",
                     action=lambda: self.open_bindings("pad", HOTKEYS, t("Program functions"))),
            ]
            return self.ext_settings("controller", its) + [self._back()]
        self._push(Menu(t("Controller"), items))

    def _open_pad_device(self, device):
        def reset():
            self.cfg["controller_mappings"].pop(device.guid, None)
            self.cfg.save()
            self.message(t("The controller is recognised automatically again"))
        self._push(Menu(device.name, lambda: [
            Item(t("Release sticks and triggers, then start the setup."), "info"),
            Item(t("Set up step by step"), action=lambda: self._start_pad_setup(device)),
            Item(t("Reset the setup of this device"), action=reset, enabled=bool(device.custom)),
            Item(t("Missing button: Del  ·  Cancel: Esc (the previous setup is kept)"), "info"),
            self._back(),
        ]))

    def _start_pad_setup(self, device):
        if device.instance_id not in self.controllers:
            self.message(t("Connect the controller first"))
            return
        self.pad_setup = {"device": device, "step": 0, "bindings": {}, "neutral": device.calibrate(), "released": False}
        self._pad_setup_prompt()

    def _pad_setup_prompt(self):
        step = self.pad_setup["step"]
        self.menus.capture = (f"{step + 1}/{len(SETUP_STEPS)}: {t(SETUP_STEPS[step][1])}", lambda _: None, "device")
        self.ui_dirty = True

    def _advance_pad_setup(self, token):
        setup = self.pad_setup
        if token:
            if token in setup["bindings"].values():
                self.message(t("This button is already assigned; press another one or Del"))
                setup["released"] = False
                return
            setup["bindings"][SETUP_STEPS[setup["step"]][0]] = token
        setup["step"] += 1
        setup["released"] = False
        if setup["step"] < len(SETUP_STEPS):
            self._pad_setup_prompt()
            return
        if setup["bindings"]:
            self.cfg["controller_mappings"][setup["device"].guid] = {"bindings": setup["bindings"],
                                                                     "neutral": setup["neutral"]}
            self.cfg.save()
            self.message(t("Controller set up and saved"))
        else:
            self.message(t("No buttons were set up; the previous setup is kept"))
        self._cancel_pad_setup()

    def _poll_pad_setup(self):
        setup = self.pad_setup
        try:
            raw = setup["device"].raw(0.55, setup["neutral"])
        except pygame.error:
            self._cancel_pad_setup()
            return
        if not raw:
            setup["released"] = True
        elif setup["released"]:
            self._advance_pad_setup(sorted(raw)[0])

    def _cancel_pad_setup(self):
        self.pad_setup = None
        self.menus.capture = None
        self._pad_wait_neutral = True
        self.prev_pad.clear()
        if self.menus.top:
            self.menus.top.refresh()
        self.ui_dirty = True

    # ------------------------------------------------------------ core options
    def open_core_options(self):
        core = self.session.core
        store = self.cfg["core_options"].setdefault(core.short_name, {})

        def setv(key, v):
            core.set_option(key, v)
            store[key] = v
            self.cfg.save()

        def text(o, names, i, v):
            if isinstance(names, str):
                return names.format(v)
            if v in names:
                return t(names[v])
            return t("Palette {n}", n=i + 1) if o.key == "mgba_gb_colors" else v

        def reset():
            store.clear()
            for k, v in self.session.options_for(self.session.game.system, core.short_name).items():
                if k in core.options and v in core.options[k].values:
                    core.set_option(k, v)
            for k, o in core.options.items():
                if k in CORE_OPTIONS and k not in self.session.options_for(self.session.game.system, core.short_name):
                    core.set_option(k, o.values[0])
            self.cfg.save()
            self.message(t("Core options reset"))

        def items():
            its = []
            for key, (label, names, restart) in CORE_OPTIONS.items():
                o = core.options.get(key)
                if o is None or len(o.values) < 2 or key == "mgba_gb_colors" and self.session.game.system != "gb":
                    continue
                vals = [v for v in o.values if not (key == "melonds_mic_input" and v == "microphone")]
                its.append(Item(t(label), "choice", get=lambda key=key: core.get_option(key),
                                set=lambda v, key=key: setv(key, v),
                                choices=[(v, text(o, names, i, v)) for i, v in enumerate(vals)],
                                hint=t("Applies when a game is started") if restart else ""))
            if self.RAW_CORE_OPTIONS:
                its.append(Item(t("All other options"), "head"))
                for key, o in core.options.items():
                    if key in CORE_OPTIONS or len(o.values) < 2 or "path" in key:
                        continue
                    its.append(Item(o.desc, "choice", get=lambda key=key: core.get_option(key),
                                    set=lambda v, key=key: setv(key, v), choices=[(v, v) for v in o.values], hint=key))
            return its + [Item(t("Reset all core options"), action=reset), self._back()]
        self._push(Menu(t("Advanced core options"), items, subtitle=core.name))
