"""The library: groups of tiles, search, sorting, details of the selected game (mixin of the application)."""
from __future__ import annotations

import hashlib
import os
import time

import numpy as np
import pygame

from . import brand, paths, roms, ui
from .config import DIRS, RES
from .gfx import Smooth, mix, round_corners
from .i18n import t
from .ui import Item, Menu

FILTERS = [("all", "All"), ("fav", "Favourites")]
SORTS = [("name", "Name"), ("recent", "Last played"), ("playtime", "Play time"), ("size", "File size")]
RECENT = 8
C = brand.COLORS


class Library:
    search = ""
    search_focus = False
    lib_filter = "all"
    lib_pos = (0, 0)                     # (section, position); self.sel is the index of the game
    _lib_sections = None
    _lib_versions = ()                   # per section: {index of the shown game: indices of all its versions}
    _hover_key = None

    # ------------------------------------------------------------ hooks for add-ons
    def ext_sections(self, sections):
        """Change the groups: list of (title, [indices of games])."""
        return sections

    def ext_picture(self, game):
        """File name of a picture for this game or None."""
        return None

    def ext_tile_text(self, game):
        """Second line of a tile or None."""
        return None

    def ext_badge(self, game):
        """(text, colour) on the picture or None."""
        return None

    def ext_details(self, game):
        """Further lines [(text, colour)] in the details."""
        return []

    # ------------------------------------------------------------ data
    def lib_init(self):
        self.lib_scroll = Smooth(0, 18)
        self.lib_follow = True
        self.lib_max = 0
        self.lib_rects = []              # ((section, position), rect)
        self.lib_buttons = []            # (rect, action, name)
        self.lib_click_t = (0.0, None)
        self.lib_cols = 1
        self.thumbs = {}
        self.thumb_queue = []

    def rescan(self):
        stem = self.games[self.sel].stem if self.games and self.sel < len(self.games) else None
        self.games = self.scan_games()
        self.sel = next((i for i, g in enumerate(self.games) if g.stem == stem), 0)
        self.lib_changed()

    def scan_games(self):
        games = roms.scan()
        known = {os.path.normcase(g.path) for g in games}
        extra = [p for p in self.cfg.get("extra_files", [])
                 if os.path.isfile(p) and os.path.normcase(p) not in known]
        return games + roms.load(extra, {g.stem.casefold() for g in games})

    def lib_changed(self):
        self._lib_sections = None
        self.lib_follow = True
        self.ui_dirty = True

    def info(self, game):
        return self.cfg["games"].get(game.stem, {})

    def _sorted(self, idx):
        mode = self.cfg.get("sort", "name")
        g = self.games
        if mode == "recent":
            return sorted(idx, key=lambda i: (-(self.info(g[i]).get("last") or 0), g[i].sort_key))
        if mode == "playtime":
            return sorted(idx, key=lambda i: (-(self.info(g[i]).get("playtime") or 0), g[i].sort_key))
        if mode == "size":
            return sorted(idx, key=lambda i: (-g[i].size, g[i].sort_key))
        return sorted(idx, key=lambda i: g[i].sort_key)

    @property
    def sections(self):
        if self._lib_sections is not None:
            return self._lib_sections
        g, out = self.games, []
        single = ()                      # groups that show every version on its own
        idx = self._sorted(range(len(g)))
        words = self.search.casefold().split()
        if words:
            idx = [i for i in idx if all(w in f"{g[i].name} {g[i].filename} {g[i].system_name}".casefold()
                                         for w in words)]
            out = [(t("Search results"), idx)]
        elif self.lib_filter == "fav":
            out = [(t("Favourites"), [i for i in idx if self.info(g[i]).get("favorite")])]
            single = (t("Favourites"),)
        else:
            systems = roms.SYSTEM_ORDER if self.lib_filter == "all" else [self.lib_filter]
            if self.lib_filter == "all":
                rec = sorted((i for i in idx if self.info(g[i]).get("last")), key=lambda i: -self.info(g[i])["last"])
                out.append((t("Continue playing"), rec[:RECENT]))
                out.append((t("Favourites"), [i for i in idx if self.info(g[i]).get("favorite")]))
            for sy in systems:
                out.append((roms.SYSTEM_NAMES[sy], [i for i in idx if g[i].system == sy]))
            out = self.ext_sections(out)
            single = (t("Continue playing"), t("Favourites"))
        self._lib_sections, self._lib_versions = [], []
        for title, part in out:
            if part:
                shown, versions = (part, {}) if title in single else self._collapse(part)
                self._lib_sections.append((title, shown))
                self._lib_versions.append(versions)
        self._sync_pos()
        return self._lib_sections

    def _collapse(self, idx):
        """One entry per game: ([shown indices], {shown index: indices of all versions})."""
        groups = {}
        for i in idx:
            key = self.games[i].version_key
            groups.setdefault(("", i) if key is None else key, []).append(i)
        shown, versions = [], {}
        for part in groups.values():
            part.sort(key=lambda i: self.games[i].sort_key)
            top = max(part, key=lambda i: self.info(self.games[i]).get("last") or 0)      # played last, else the first
            shown.append(top)
            if len(part) > 1:
                versions[top] = part
        return shown, versions

    def versions_at(self, pos):
        """Games behind the tile at (section, position) if there are several versions, otherwise []."""
        secs = self.sections
        a, b = pos
        if a < len(secs) and b < len(secs[a][1]):
            return [self.games[i] for i in self._lib_versions[a].get(secs[a][1][b], ())]
        return []

    def with_version(self, then):
        """Calls then(game) for the selected tile; asks first which version is meant if there are several."""
        game = self.current_game()
        games = self.versions_at(self.lib_pos)
        if game is None:
            return
        if not games:
            then(game)
            return
        names = [g.version_name for g in games]

        def label(g):
            if g.version_name and names.count(g.version_name) == 1:
                return g.version_name
            return f"{g.version_name} · {g.stem}" if g.version_name else g.stem

        def played(g):
            last = self.info(g).get("last")
            return self.fmt_date(last) if last else ""

        def choose(g):
            self.menus.pop()
            then(g)

        def items():
            return [Item(label(g), "submenu", action=lambda g=g: choose(g), get=lambda g=g: played(g), hint=g.filename)
                    for g in games] + [Item(t("Cancel"), action=self.menus.pop)]
        menu = Menu(game.group_name, items, subtitle=t("Choose a version"))
        menu.sel = games.index(game)
        menu.follow = True
        self._push(menu)

    def _sync_pos(self):
        """Keep the selected game selected after the groups have changed."""
        secs = self._lib_sections
        a, b = self.lib_pos
        if a < len(secs) and b < len(secs[a][1]) and secs[a][1][b] == self.sel:
            return
        for a, (_, idx) in enumerate(secs):
            if self.sel in idx:
                self.lib_pos = (a, idx.index(self.sel))
                return
        for a, versions in enumerate(self._lib_versions):
            top = next((k for k, part in versions.items() if self.sel in part), None)
            if top is not None:          # the selected version is behind the tile of its game
                self.sel, self.lib_pos = top, (a, secs[a][1].index(top))
                return
        self.lib_pos = (0, 0)
        if secs:
            self.sel = secs[0][1][0]

    def current_game(self):
        """Selected and visible game or None."""
        secs = self.sections
        a, b = self.lib_pos
        if a < len(secs) and b < len(secs[a][1]):
            if secs[a][1][b] != self.sel:
                self._sync_pos()
            return self.games[self.sel]
        return None

    # ------------------------------------------------------------ input
    def set_search(self, text):
        self.search = text[:60]
        self.lib_scroll.target = 0
        self._lib_sections = None
        secs = self.sections
        if self.search and secs:
            self.lib_pos, self.sel = (0, 0), secs[0][1][0]
        self.ui_dirty = True

    def focus_search(self, on=True):
        self.search_focus = on
        (pygame.key.start_text_input if on else pygame.key.stop_text_input)()
        self.ui_dirty = True

    def lib_key(self, ev, mods):
        k = ev.key
        if self.search_focus:
            if k == pygame.K_ESCAPE:
                self.set_search("")
                self.focus_search(False)
            elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_DOWN, pygame.K_TAB):
                self.focus_search(False)
            elif k == pygame.K_BACKSPACE:
                self.set_search("" if mods & pygame.KMOD_CTRL else self.search[:-1])
            elif k == pygame.K_v and mods & pygame.KMOD_CTRL:
                self.set_search(self.search + self.clipboard().replace("\n", " "))
            return
        if k == pygame.K_f and mods & pygame.KMOD_CTRL or k in (pygame.K_SLASH, pygame.K_KP_DIVIDE):
            self.focus_search()
            return
        c = {pygame.K_UP: "up", pygame.K_DOWN: "down", pygame.K_RETURN: "ok", pygame.K_KP_ENTER: "ok",
             pygame.K_ESCAPE: "quit", pygame.K_F1: "settings", pygame.K_LEFT: "left", pygame.K_RIGHT: "right",
             pygame.K_HOME: "home", pygame.K_END: "end", pygame.K_PAGEUP: "pgup", pygame.K_PAGEDOWN: "pgdn",
             pygame.K_o: "folder", pygame.K_SPACE: "options", pygame.K_MENU: "options", pygame.K_F5: "rescan",
             pygame.K_TAB: "next", pygame.K_INSERT: "favorite"}.get(k)
        if c == "next" and mods & pygame.KMOD_SHIFT:
            c = "prev"
        if c:
            self.lib_nav(c)
        elif "FULLSCREEN" in self._actions_for_key(k):
            self.hotkey("FULLSCREEN")

    def lib_nav(self, c):
        self.ui_dirty = True
        self.lib_follow = True
        if c == "quit":
            if self.search:
                self.set_search("")
            else:
                self.quit()
            return
        simple = {"settings": self.open_settings, "folder": self.choose_rom_dir, "rescan": self.rescan_message}
        if c in simple:
            simple[c]()
            return
        if c in ("next", "prev"):
            keys = [k for k, _ in self.filters()]
            i = keys.index(self.lib_filter) if self.lib_filter in keys else 0
            self.set_filter(keys[(i + (1 if c == "next" else -1)) % len(keys)])
            return
        game, secs = self.current_game(), self.sections
        if game is None:
            return
        if c == "ok":
            self.with_version(self.open_game_launcher)
            return
        if c == "options":
            self.with_version(self.open_game_options)
            return
        if c == "favorite":
            self.toggle_favorite(game)
            return
        (a, b), n = self.lib_pos, self.lib_cols
        flat = [(i, j) for i, (_, idx) in enumerate(secs) for j in range(len(idx))]
        if c in ("left", "right"):
            a, b = flat[(flat.index((a, b)) + (1 if c == "right" else -1)) % len(flat)]
        elif c in ("home", "end"):
            a, b = flat[0 if c == "home" else -1]
        elif c in ("up", "down", "pgup", "pgdn"):
            d = 1 if c in ("down", "pgdn") else -1
            for _ in range(1 if c in ("up", "down") else 3):
                size, col = len(secs[a][1]), b % n
                if d > 0:
                    if b // n < (size - 1) // n:
                        b = min(b + n, size - 1)
                    elif a + 1 < len(secs):
                        a, b = a + 1, min(col, len(secs[a + 1][1]) - 1)
                elif b >= n:
                    b -= n
                elif a:
                    a -= 1
                    last = len(secs[a][1]) - 1
                    b = min(last // n * n + col, last)
        self.lib_pos, self.sel = (a, b), secs[a][1][b]

    def lib_hover(self, pos):
        key = next((k for k, r in self.lib_rects if r.collidepoint(pos)), None) if self.lib_view.collidepoint(pos) else None
        if key is None:
            key = next((name for r, _, name in self.lib_buttons if r.collidepoint(pos)), None)
        if key != self._hover_key:
            self._hover_key = key
            self.ui_dirty = True

    lib_view = pygame.Rect(0, 0, 0, 0)

    def lib_click(self, pos, button=1):
        self.ui_dirty = True
        for r, action, name in self.lib_buttons:
            if r.collidepoint(pos):
                if name != "search" and self.search_focus:
                    self.focus_search(False)
                if button == 1:
                    action()
                return
        if self.search_focus:
            self.focus_search(False)
        if not self.lib_view.collidepoint(pos):
            return
        for key, r in self.lib_rects:
            if r.collidepoint(pos):
                self.lib_follow = False
                now = time.monotonic()
                double = self.lib_click_t[1] == key and now - self.lib_click_t[0] < 0.45
                again = not self.lib_wide and key == self.lib_pos
                self.lib_click_t = (now, key)
                self.lib_pos, self.sel = key, self.sections[key[0]][1][key[1]]
                if button == 3:
                    self.with_version(self.open_game_options)
                elif double or again:
                    self.lib_click_t = (0.0, None)
                    self.with_version(self.open_game_launcher)
                return

    def lib_wheel(self, amount):
        self.lib_follow = False
        self.lib_scroll.target = max(0, min(self.lib_max, self.lib_scroll.target - amount * 110 * self.scale))
        self.ui_dirty = True

    def filters(self):
        have = {g.system for g in self.games}
        return [(k, t(n)) for k, n in FILTERS] + [(s, roms.SYSTEM_NAMES[s]) for s in roms.SYSTEM_ORDER if s in have]

    def set_filter(self, key):
        self.lib_filter = key
        self.search = ""
        self.lib_scroll.jump(0)
        self.lib_changed()

    def cycle_sort(self):
        keys = [k for k, _ in SORTS]
        cur = self.cfg.get("sort")
        self.set_cfg("sort", keys[(keys.index(cur) + 1 if cur in keys else 0) % len(keys)])
        self.lib_changed()

    # ------------------------------------------------------------ actions
    def toggle_favorite(self, game):
        g = self.cfg.game(game.stem)
        g["favorite"] = not g.get("favorite")
        self.cfg.save()
        self.lib_changed()

    def rescan_message(self):
        self.rescan()
        self.message(t("{n} games found", n=len(self.games)), 2)

    def choose_rom_dir(self):
        path = paths.choose_folder(t("Choose the folder with your games"), roms.ROM_DIR)
        self.after_dialog()
        if not path:
            return
        paths.set_rom_dir(self.cfg, path)
        self.games = self.scan_games()
        self.sel = 0
        self.lib_filter, self.search = "all", ""
        self.lib_changed()
        self.message(t("Games folder: {path}  ·  {n} games found", path=path, n=len(self.games)), 4)

    def open_game_options(self, game):
        def choose_cover():
            p = paths.choose_file(t("Choose a cover picture"), [(t("Pictures"), "*.png;*.jpg;*.jpeg;*.bmp;*.webp;*.gif")])
            self.after_dialog()
            if p:
                self.set_cover(game, p)

        def remove_cover():
            self.cfg.game(game.stem).pop("artwork", None)
            self.cfg.save()
            self.forget_thumb(game)

        def remove_entry():
            self.cfg["extra_files"] = [p for p in self.cfg.get("extra_files", []) if p != game.path]
            self.cfg.save()
            self.close_menus()
            self.rescan()

        def items():
            its = [Item(t("Play …") if os.path.isfile(self._auto_path(game)) else t("Play"),
                        action=lambda: (self.menus.pop(), self.open_game_launcher(game))),
                   Item(t("Favourite"), "toggle", get=lambda: self.info(game).get("favorite", False),
                        set=lambda v: self.toggle_favorite(game)),
                   Item(t("Choose a cover picture …"), action=choose_cover)]
            if self.info(game).get("artwork"):
                its.append(Item(t("Remove the cover picture"), action=remove_cover))
            its.append(Item(t("Show the file in its folder"), action=lambda: self.show_file(game.path)))
            if game.path in self.cfg.get("extra_files", []):
                its.append(Item(t("Remove from the library (keeps the file)"), action=remove_entry))
            its.append(Item(t("Cancel"), action=self.menus.pop))
            return its
        self._push(Menu(game.name, items, subtitle=f"{game.system_name} · {game.filename}"))

    @staticmethod
    def show_file(path):
        import subprocess
        subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')

    def set_cover(self, game, path):
        """Keeps a scaled copy of the picture in the data folder."""
        try:
            img = pygame.image.load(path)
        except (pygame.error, OSError):
            self.message(t("This picture cannot be read"), 4)
            return
        w, h = img.get_size()
        k = min(1.0, 900 / max(w, h))
        if k < 1:
            img = pygame.transform.smoothscale(img.convert_alpha() if pygame.display.get_surface() else _rgba(img),
                                               (max(1, int(w * k)), max(1, int(h * k))))
        name = hashlib.sha1(game.stem.encode("utf-8"), usedforsecurity=False).hexdigest()[:20] + ".png"
        pygame.image.save(img, os.path.join(DIRS["artwork"], name))
        self.cfg.game(game.stem)["artwork"] = name
        self.cfg.save()
        self.forget_thumb(game)

    def forget_thumb(self, game):
        for k in [k for k in self.thumbs if k[0] == game.stem]:
            del self.thumbs[k]
        self.ui_dirty = True

    @staticmethod
    def _auto_path(game):
        return os.path.join(DIRS["states"], f"{game.stem}.auto.state")

    # ------------------------------------------------------------ pictures
    def _picture(self, game):
        """(surface, kind): cover chosen by the user, picture of an add-on, last picture of the game, or nothing."""
        art = self.info(game).get("artwork")
        for p, kind in ((art and os.path.join(DIRS["artwork"], art), "art"), (self.ext_picture(game), "art"),
                        (os.path.join(DIRS["covers"], game.stem + ".png"), "shot")):
            if p and os.path.isfile(p):
                try:
                    return pygame.image.load(p), kind
                except (pygame.error, OSError):
                    continue
        return None, None

    def _tile_surface(self, game, size):
        w, h = size
        col = brand.SYSTEM_COLORS.get(game.system, C["violet"])
        img, kind = self._picture(game)
        out = pygame.Surface((w, h), 0, 32)
        if img is not None:
            img = _rgba(img)
            iw, ih = img.get_size()
            k = max(w / iw, h / ih)      # blurred background fills the tile, the picture itself stays complete
            small = pygame.transform.smoothscale(img, (max(2, w // 16), max(2, h // 16)))
            bg = pygame.transform.smoothscale(small, (max(w, int(iw * k)), max(h, int(ih * k))))
            out.blit(bg, bg.get_rect(center=(w // 2, h // 2)))
            shade = pygame.Surface((w, h), pygame.SRCALPHA)
            shade.fill((8, 10, 18, 130))
            out.blit(shade, (0, 0))
            k = min(w / iw, h / ih)
            fg = (pygame.transform.scale if kind == "shot" and k >= 2 else pygame.transform.smoothscale)(
                img, (max(1, int(iw * k)), max(1, int(ih * k))))
            out.blit(fg, fg.get_rect(center=(w // 2, h // 2)))
            return out
        # generated tile: colour of the system, a soft light, icon of the file or initials
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        base, dark = np.array(col, np.float32), np.array(mix(col, C["bg"], .72), np.float32)
        k = np.clip((xx / w + yy / h) / 2, 0, 1)[..., None]
        arr = base * .8 * (1 - k) + dark * k
        light = np.clip(1 - np.hypot(xx - w * .78, yy - h * .18) / (w * .6), 0, 1)[..., None] ** 2
        arr = np.clip(arr + light * 70, 0, 255).astype(np.uint8)
        out.blit(pygame.image.frombuffer(arr.tobytes(), (w, h), "RGB"), (0, 0))
        icon = game.icon
        if icon is not None:
            rgb, mask = icon
            px = np.dstack([rgb, (mask * 255).astype(np.uint8)])
            n = max(1, int(h * .55) // 32)
            ic = pygame.transform.scale(pygame.image.frombuffer(np.ascontiguousarray(px).tobytes(), (32, 32), "RGBA"),
                                        (32 * n, 32 * n))
            out.blit(ic, ic.get_rect(center=(w // 2, h // 2)))
        else:
            words = [x for x in game.name.replace("-", " ").split() if x[0].isalnum()]
            letters = "".join(x[0] for x in words[:2]).upper() or "?"
            im = ui.font(h * .4, True).render(letters, True, (255, 255, 255))
            im.set_alpha(225)
            out.blit(im, im.get_rect(center=(w // 2, h // 2)))
        return out

    def thumb(self, game, size, radius, now=False):
        """Texture of a tile; missing ones are created a few per frame, so that scrolling stays smooth."""
        key = (game.stem, size)
        tex = self.thumbs.get(key)
        if tex is None:
            if not now and time.perf_counter() > self._thumb_deadline:
                self.ui_dirty = True     # continue in the next frame
                return None
            if len(self.thumbs) > 600:
                self.thumbs.clear()
            tex = self.thumbs[key] = self.canvas.upload(round_corners(self._tile_surface(game, size), radius))
        return tex

    _thumb_deadline = 0.0

    # ------------------------------------------------------------ drawing
    def draw_library(self, c, dt):
        W, H = self.size
        s = self.scale
        self._thumb_deadline = time.perf_counter() + 0.006
        self.lib_buttons = []
        c.gradient((0, 0, W, H), C["bg2"], C["bg"])
        c.glow((W * .12, -40 * s), 420 * s, C["accent"], 26)
        pad = int((24 if W >= 900 * s else 14) * s)
        top = self._draw_top(c, W, s, pad)
        foot = int(34 * s)
        wide = self.lib_wide = W >= 1040 * s and H >= 520 * s
        pw = int(min(400 * s, W * .34)) if wide else 0
        view = self.lib_view = pygame.Rect(0, top, W - (pw + pad if wide else 0), H - top - foot)
        if not self.games:
            self._draw_empty(c, W, H, top, s)
        elif not self.sections:
            msg = t("Nothing found for “{text}”", text=self.search) if self.search else t("No favourites yet – mark games with the heart")
            c.text(msg, view.center, 19 * s, C["dim"], anchor="center", maxw=view.w - 2 * pad)
        else:
            self._draw_grid(c, view, pad, s, dt)
        if wide and self.current_game():
            self._draw_details(c, pygame.Rect(W - pw - pad, top + 4 * s, pw, H - top - foot - 8 * s), s)
        names = ", ".join(d.name for d in self.controllers.values())
        help_ = t("Enter Play   Space Options   Tab Filter   Ctrl+F Search   F1 Settings   F11 Full screen")
        if names:
            help_ = t("Controller: {names}", names=names) + "   ·   " + help_
        c.text(help_, (pad, H - foot / 2), 13.5 * s, C["dim"], anchor="midleft", maxw=W - 2 * pad)

    def _button(self, c, rect, name, action, icon=None, label=None, s=1.0, primary=False, on=False):
        hov = self._hover_key == name and not self.menus.open
        rect = pygame.Rect(rect)
        rad = 12 * s
        if primary:
            c.rect(rect, mix(C["accent"], (255, 255, 255), .25 if hov else 0), rad)
            col = C["on_accent"]
        else:
            c.rect(rect, C["accent_dark"] if on else C["panel2"] if hov else C["panel"], rad)
            col = C["accent"] if on else C["text"]
        if label:
            size = (18 if primary else 15) * s
            room = rect.w - (icon and 40 * s or 20 * s)
            tw = min(room, c.width(label, size, primary))
            x = rect.centerx - (tw + (24 * s if icon else 0)) / 2
            if icon:
                c.icon(icon, (x + 8 * s, rect.centery), 19 * s, col)
                x += 24 * s
            c.text(label, (x, rect.centery), size, col, primary, "midleft", maxw=room)
        elif icon:
            c.icon(icon, rect.center, 21 * s, col)
        self.lib_buttons.append((rect, action, name))

    def _draw_top(self, c, W, s, pad):
        y, h = int(16 * s), int(42 * s)
        x = pad
        logo = self.logo_texture(int(40 * s))
        if logo:
            c.image(logo, (x, y + 1, 40 * s, 40 * s))
            x += int(50 * s)
        narrow = W < 860 * s
        if not narrow:
            r = c.text(brand.NAME, (x, y + h / 2), 25 * s, C["text"], True, "midleft")
            x = r.right + int(28 * s)
        right = W - pad
        self._button(c, (right - h, y, h, h), "settings", self.open_settings, "gear", s=s)
        right -= h + int(8 * s)
        self._button(c, (right - h, y, h, h), "folder", self.choose_rom_dir, "folder", s=s)
        right -= h + int(8 * s)
        sort = t(dict(SORTS).get(self.cfg.get("sort"), "Name"))
        sw = h if narrow else int(c.width(sort, 15 * s) + 62 * s)
        self._button(c, (right - sw, y, sw, h), "sort", self.cycle_sort, "sort", None if narrow else sort, s)
        right -= sw + int(8 * s)
        # search field
        fw = int(min(right - x, 460 * s))
        f = pygame.Rect(right - fw, y, fw, h)
        c.rect(f, C["panel"], 12 * s)
        c.border(f, C["accent"] if self.search_focus else C["line"], 12 * s, max(1, s))
        c.icon("search", (f.x + 21 * s, f.centery), 18 * s, C["accent"] if self.search_focus else C["dim"])
        txt = self.search
        if txt or self.search_focus:
            while txt and c.width(txt, 16 * s) > f.w - 84 * s:
                txt = txt[1:]
            r = c.text(txt, (f.x + 40 * s, f.centery), 16 * s, C["text"], anchor="midleft")
            if self.search_focus and time.monotonic() % 1 < .55:
                c.fill((f.x + 41 * s + c.width(txt, 16 * s), f.y + 11 * s, max(1, 2 * s), f.h - 22 * s), C["accent"])
        else:
            c.text(t("Search games"), (f.x + 40 * s, f.centery), 16 * s, C["dim"], anchor="midleft", maxw=f.w - 56 * s)
        if self.search:
            q = pygame.Rect(f.right - 36 * s, f.y + 5 * s, 32 * s, 32 * s)
            c.icon("close", q.center, 15 * s, C["dim"])
            self.lib_buttons.append((q, lambda: self.set_search(""), "clear"))
        self.lib_buttons.append((f, self.focus_search, "search"))
        # filter chips
        y += h + int(12 * s)
        ch = int(32 * s)
        x = pad
        for key, name in self.filters():
            w = int(c.width(name, 15 * s) + 28 * s)
            if x + w > W - pad:
                break
            on, hov = key == self.lib_filter and not self.search, self._hover_key == "f:" + key
            r = pygame.Rect(x, y, w, ch)
            c.rect(r, C["accent"] if on else C["panel2"] if hov else C["panel"], ch // 2)
            c.text(name, r.center, 15 * s, C["on_accent"] if on else C["text"], on, "center")
            self.lib_buttons.append((r, lambda key=key: self.set_filter(key), "f:" + key))
            x += w + int(8 * s)
        return y + ch + int(10 * s)

    def logo_texture(self, size):
        key = ("", "logo", size)
        if key not in self.thumbs:
            p = os.path.join(RES, "assets", "icon-256.png")
            try:
                self.thumbs[key] = self.canvas.upload(pygame.transform.smoothscale(_rgba(pygame.image.load(p)), (size, size)))
            except (pygame.error, OSError):
                self.thumbs[key] = None
        return self.thumbs[key]

    def _draw_empty(self, c, W, H, top, s):
        cy = (top + H) / 2
        c.icon("chip", (W / 2, cy - 96 * s), 72 * s, C["accent"])
        c.text(t("No games yet"), (W / 2, cy - 30 * s), 27 * s, C["text"], True, "center")
        for i, ln in enumerate(c.wrap(t("Choose the folder that contains your own games ({types}).",
                                        types=" ".join(roms.SYSTEMS)), 16 * s, min(W - 40 * s, 640 * s))):
            c.text(ln, (W / 2, cy + (6 + i * 23) * s), 16 * s, C["dim"], anchor="center")
        c.text(roms.ROM_DIR, (W / 2, cy + 60 * s), 14 * s, C["dim"], anchor="center", maxw=W - 40 * s)
        self._button(c, (W / 2 - 140 * s, cy + 84 * s, 280 * s, 50 * s), "choose", self.choose_rom_dir, "folder",
                     t("Choose a folder"), s, True)

    def _draw_grid(self, c, view, pad, s, dt):
        gap = int(14 * s)
        room = view.w - 2 * pad + gap
        cols = self.lib_cols = max(2, int(room // (196 * s + gap)))
        tw = int(room / cols - gap)
        ph = int(tw * .68)
        th = ph + int(52 * s)
        head = int(38 * s)
        secs = self.sections
        self.current_game()
        # layout of all groups
        y, tops = 0, []
        for _, idx in secs:
            tops.append(y)
            y += head + -(-len(idx) // cols) * (th + gap) + int(6 * s)
        self.lib_max = max(0, y - view.h)
        if self.lib_follow:
            a, b = self.lib_pos
            ty = tops[a] + head + b // cols * (th + gap)
            up = ty - head - 4 * s if b < cols else ty - 10 * s
            if up < self.lib_scroll.target:
                self.lib_scroll.target = up
            elif ty + th + 12 * s > self.lib_scroll.target + view.h:
                self.lib_scroll.target = ty + th + 12 * s - view.h
        self.lib_scroll.target = max(0, min(self.lib_scroll.target, self.lib_max))
        off = int(self.lib_scroll.step(dt))
        self.lib_rects = []
        c.push_clip(view)
        for a, (title, idx) in enumerate(secs):
            y0 = view.y + tops[a] - off
            if y0 > view.bottom:
                break
            if y0 + head > view.y:
                r = c.text(title, (pad, y0 + head - 10 * s), 18 * s, C["text"], True, "bottomleft", maxw=view.w * .7)
                c.text(str(len(idx)), (r.right + 10 * s, r.bottom - 2 * s), 14 * s, C["dim"], anchor="bottomleft")
            first = max(0, int((view.y - y0 - head) // (th + gap))) * cols
            for b in range(first, len(idx)):
                r = pygame.Rect(pad + b % cols * (tw + gap), y0 + head + b // cols * (th + gap), tw, th)
                if r.y > view.bottom:
                    break
                if r.bottom >= view.y:
                    self._draw_tile(c, r, ph, (a, b), self.games[idx[b]], s)
                    self.lib_rects.append(((a, b), r))
        c.pop_clip()
        if self.lib_max:
            h = max(36 * s, view.h * view.h / (self.lib_max + view.h))
            c.rect((view.right - 7 * s, view.y + (view.h - h) * off / self.lib_max, max(3, 4 * s), h), C["line"], 2 * s)

    def _draw_tile(self, c, r, ph, key, g, s):
        sel, hov = key == self.lib_pos, key == self._hover_key and not self.menus.open
        rad = int(14 * s)
        c.rect(r, C["panel2"] if sel or hov else C["panel"], rad)
        m = int(6 * s)
        pic = pygame.Rect(r.x + m, r.y + m, r.w - 2 * m, ph - m)
        tex = self.thumb(g, pic.size, rad - m // 2)
        if tex:
            c.image(tex, pic, 255 if not g.encrypted else 110)
        else:
            c.rect(pic, C["panel2"], rad - m // 2)
        info = self.info(g)
        versions = self.versions_at(key)
        badge = self.ext_badge(g)
        if badge:
            w = c.width(badge[0], 11.5 * s, True) + 14 * s
            b = pygame.Rect(pic.x + 6 * s, pic.y + 6 * s, w, 20 * s)
            c.rect(b, badge[1], 6 * s)
            c.text(badge[0], b.center, 11.5 * s, (255, 255, 255), True, "center")
        if info.get("favorite"):
            c.rect((pic.right - 30 * s, pic.y + 6 * s, 24 * s, 24 * s), (8, 10, 18), 12 * s, 170)
            c.icon("heart", (pic.right - 18 * s, pic.y + 18 * s), 14 * s, C["red"])
        if sel:
            c.border(r, C["accent"], rad, max(2, 2.5 * s))
        x, w = r.x + 12 * s, r.w - 24 * s
        c.text(g.group_name if versions else g.name, (x, r.y + ph + 5 * s), 15.5 * s, C["text"], True, maxw=w)
        sub = self.ext_tile_text(g)
        if sub is None:
            sub = g.system_name
            if versions:
                sub += "  ·  " + t("{n} versions", n=len(versions))
            elif info.get("playtime", 0) >= 60:
                sub += "  ·  " + self.fmt_time(info["playtime"])
        c.text(sub, (x, r.y + ph + 27 * s), 13 * s, C["dim"], maxw=w)

    def _draw_details(self, c, r, s):
        g = self.current_game()
        info = self.info(g)
        versions = self.versions_at(self.lib_pos)
        c.rect(r, C["panel"], 18 * s)
        c.border(r, C["line"], 18 * s, max(1, s))
        pad = int(18 * s)
        w = r.w - 2 * pad
        ph = int(min(w * .72, r.h * .40))
        tex = self.thumb(g, (w, ph), int(12 * s))
        if tex:
            c.image(tex, (r.x + pad, r.y + pad, w, ph))
        y = r.y + pad + ph + int(16 * s)
        bottom = r.bottom - pad - int(50 * s)
        for ln in c.wrap(g.group_name if versions else g.name, 23 * s, w, True, 2):
            c.text(ln, (r.x + pad, y), 23 * s, C["text"], True)
            y += 31 * s
        y += 4 * s
        auto = os.path.isfile(self._auto_path(g))
        saved = os.path.isfile(os.path.join(DIRS["saves"], g.stem + ".srm"))
        lines = [(g.system_name + f"  ·  {g.size / 1048576:.1f} MB".replace(".0 ", " "), C["dim"])]
        if versions:
            lines.append((t("{n} versions", n=len(versions)) + "  ·  " + (g.version_name or g.filename), C["accent"]))
        lines += self.ext_details(g)
        lines += [(t("Play time: {time}", time=self.fmt_time(info.get("playtime", 0))), C["text"]),
                  (t("Last played: {date}", date=self.fmt_date(info.get("last"))), C["dim"]),
                  (t("Save file available") if saved else t("No save file yet"), C["dim"])]
        if auto:
            lines.append((t("Can be resumed"), C["accent"]))
        for txt, col in lines:
            for ln in c.wrap(txt, 15.5 * s, w, lines=2):
                if y + 22 * s > bottom - 6 * s:
                    break
                c.text(ln, (r.x + pad, y), 15.5 * s, col)
                y += 25 * s
        h = int(48 * s)
        by = r.bottom - pad - h
        self._button(c, (r.right - pad - h, by, h, h), "options", lambda: self.with_version(self.open_game_options), "dots", s=s)
        fav = info.get("favorite")
        self._button(c, (r.right - pad - 2 * h - 8 * s, by, h, h), "favorite", lambda: self.toggle_favorite(g),
                     "heart" if fav else "heart-line", s=s, on=bool(fav))
        self._button(c, (r.x + pad, by, w - 2 * h - 16 * s, h), "play", lambda: self.with_version(self.open_game_launcher),
                     "play", t("Choose a version") if versions else t("Continue") if auto or saved else t("Play"), s, True)


def _rgba(img):
    """Picture in a 32-bit format (smoothscale needs 24 or 32 bits)."""
    if img.get_bitsize() == 32:
        return img
    out = pygame.Surface(img.get_size(), pygame.SRCALPHA)
    out.blit(img, (0, 0))
    return out
