"""Menu system for keyboard, controller and mouse."""
from __future__ import annotations

import time

import pygame

from . import gfx
from .brand import COLORS
from .gfx import Smooth, font, mix  # noqa: F401  (font is also used by add-ons)
from .i18n import t

BG, PANEL, PANEL2, LINE = COLORS["bg"], COLORS["panel"], COLORS["panel2"], COLORS["line"]
ACCENT, ACCENT2, TEXT, DIM = COLORS["accent"], COLORS["accent_dark"], COLORS["text"], COLORS["dim"]
RED, GREEN = COLORS["red"], COLORS["green"]
PICKER = 5                               # choices with at least this many values open a list


class Item:
    """Menu entry. kind: action | toggle | choice | submenu | info | head"""

    def __init__(self, label, kind="action", action=None, get=None, set=None,
                 choices=None, hint="", enabled=True, on_delete=None, data=None):
        self.label, self.kind, self.action = label, kind, action
        self.get, self.set, self.choices = get, set, choices or []
        self.hint, self.enabled, self.on_delete, self.data = hint, enabled, on_delete, data

    @property
    def selectable(self):
        return self.enabled and self.kind not in ("info", "head")

    def value_text(self):
        if self.kind == "toggle":
            return t("On") if self.get() else t("Off")
        if self.kind == "choice":
            v = self.get()
            for val, name in self.choices:
                if val == v:
                    return str(name)
            return str(v)
        return str(self.get()) if self.get else ""

    def cycle(self, d):
        if self.kind == "toggle":
            self.set(not self.get())
        elif self.kind == "choice" and self.choices:
            vals = [c[0] for c in self.choices]
            cur = self.get()
            i = vals.index(cur) if cur in vals else 0
            self.set(vals[(i + d) % len(vals)])


class Menu:
    def __init__(self, title, items_fn, subtitle="", preview=None, on_close=None):
        self.title = title
        self.items_fn = items_fn         # callable -> list[Item]; called again after every change
        self.items: list[Item] = items_fn()
        self.sel = 0
        self.subtitle = subtitle
        self.preview = preview           # callable(canvas, rect, item)
        self.on_close = on_close
        self.rects = []                  # (index, rect) of the visible rows
        self.arrows = []                 # (index, direction, rect) of the arrows next to a choice
        self.hover = None                # row below the mouse (highlight only, no selection)
        self.hover_t = 0.0
        self.tip_shown = False
        self.scroll = Smooth(0, 22)
        self.follow = False              # keep the selection visible; a new menu starts at the top
        self.rows = []                   # (index, y, height, lines) and height of the view of the last drawing
        self.view_h = 0
        self.max_scroll = 0
        self._skip_disabled(1)

    def refresh(self):
        self.items = self.items_fn()
        self.sel = min(self.sel, max(0, len(self.items) - 1))
        self._skip_disabled(1)

    def _skip_disabled(self, d):
        n = len(self.items)
        for _ in range(n):
            if self.items[self.sel].selectable:
                return
            self.sel = (self.sel + d) % n

    def move(self, d):
        if not self.items:
            return
        self.follow = True
        self.sel = (self.sel + d) % len(self.items)
        self._skip_disabled(d)

    def step(self, d, amount):
        """Next entry, or scroll if long texts lie in between."""
        n = len(self.items)
        i = self.sel + d
        while 0 <= i < n and not self.items[i].selectable:
            i += d
        pos = self.scroll.target
        end = pos >= self.max_scroll if d > 0 else pos <= 0
        if self.max_scroll and len(self.rows) == n and not end:
            if not 0 <= i < n:
                far = True
            else:
                _, y, h, _ = self.rows[i]
                far = y + h > pos + self.view_h + amount if d > 0 else y < pos - amount
            if far:
                self.follow = False
                self.scroll.target = max(0, min(self.max_scroll, pos + d * amount))
                return
        self.move(d)

    def current(self):
        return self.items[self.sel] if self.items else None


class MenuStack:
    """Nested menus: input and drawing."""
    TIP_DELAY = 1.2

    def __init__(self):
        self.stack: list[Menu] = []
        self.capture = None              # (prompt, callback, kind) while waiting for a key
        self.textinput = None            # dict(prompt, text, callback)
        self.mouse_xy = (0, 0)
        self.panel = pygame.Rect(0, 0, 0, 0)
        self.fade = Smooth(0, 20)
        self.close_btn = None

    @property
    def open(self):
        return bool(self.stack)

    def push(self, menu):
        if not self.stack:
            self.fade.jump(0)
        self.fade.target = 100
        self.stack.append(menu)

    def pop(self):
        if self.stack:
            m = self.stack.pop()
            if m.on_close:
                m.on_close()
        if self.stack:
            self.stack[-1].refresh()

    def clear(self):
        while self.stack:
            self.pop()

    @property
    def top(self):
        return self.stack[-1] if self.stack else None

    @property
    def moving(self):
        return bool(self.stack) and (self.fade.moving or self.top.scroll.moving or bool(self.textinput))

    # ------------------------------------------------------------ input
    def _pick(self, it):
        """List of all values of a choice."""
        def choose(v):
            it.set(v)
            if self.top is menu:
                self.pop()

        def items():
            cur = it.get()
            return [Item(name, action=lambda v=v: choose(v), data="check" if v == cur else None)
                    for v, name in it.choices]
        menu = Menu(it.label, items)
        menu.sel = next((i for i, x in enumerate(menu.items) if x.data == "check"), 0)
        menu.follow = True
        self.push(menu)

    def nav(self, cmd):
        """cmd: up/down/left/right/ok/back/delete/pgup/pgdn/home/end"""
        m = self.top
        if m is None:
            return
        it = m.current()
        if cmd in ("up", "down"):
            m.step(-1 if cmd == "up" else 1, m.view_h * .4)
        elif cmd in ("pgup", "pgdn"):
            d = -1 if cmd == "pgup" else 1
            for _ in range(8):
                if 0 <= m.sel + d < len(m.items):
                    m.sel += d
            m.follow = True
            m._skip_disabled(d)
        elif cmd in ("home", "end"):
            m.sel = 0 if cmd == "home" else max(0, len(m.items) - 1)
            m.follow = True
            m._skip_disabled(1 if cmd == "home" else -1)
        elif cmd in ("left", "right") and it and it.selectable:
            if it.kind in ("toggle", "choice"):
                it.cycle(-1 if cmd == "left" else 1)
                m.refresh()
        elif cmd == "ok" and it and it.selectable:
            if it.kind == "choice" and len(it.choices) >= PICKER:
                self._pick(it)
            elif it.kind in ("toggle", "choice"):
                it.cycle(1)
                m.refresh()
            elif it.action:
                it.action()
                if self.top is m:
                    m.refresh()
        elif cmd == "back":
            self.pop()
        elif cmd == "delete" and it and it.on_delete:
            it.on_delete()
            m.refresh()

    def mouse(self, pos, click=False, wheel=0):
        m = self.top
        if m is None:
            return
        self.mouse_xy = pos
        if wheel:
            m.follow = False
            m.scroll.target = max(0, min(m.max_scroll, m.scroll.target - wheel))
            return
        hit = next((i for i, r in m.rects if r.collidepoint(pos) and i < len(m.items) and m.items[i].selectable), None)
        if hit != m.hover:
            m.hover_t = time.monotonic()
            m.tip_shown = False
        m.hover = hit
        if not click:
            return
        if self.close_btn and self.close_btn.collidepoint(pos):
            self.nav("back")
            return
        if hit is None:
            return
        m.sel = hit
        for i, d, r in m.arrows:
            if i == hit and r.collidepoint(pos):
                self.nav("left" if d < 0 else "right")
                return
        self.nav("ok")

    def _tip_item(self):
        m = self.top
        if m is None or m.hover is None or m.hover >= len(m.items) or time.monotonic() - m.hover_t < self.TIP_DELAY:
            return None
        it = m.items[m.hover]
        return it if self._tip_text(it) else None

    @staticmethod
    def _tip_text(it):
        from .hints import hint_for
        return hint_for(it.label, it.hint or "")

    def tooltip_due(self):
        """True exactly once when the info bubble has to appear."""
        m = self.top
        if m is None or m.tip_shown or self.capture or self.textinput:
            return False
        if self._tip_item() is not None:
            m.tip_shown = True
            return True
        return False

    # ------------------------------------------------------------ drawing
    def draw(self, c: gfx.Canvas, size, s=1.0, dt=0.016, shade=170):
        if not self.stack:
            return
        W, H = size
        k = self.fade.step(dt) / 100
        c.fill((0, 0, W, H), (5, 6, 11), shade * k)
        m = self.top
        margin = int(16 * s)
        with_preview = m.preview is not None and W >= 760 * s
        pw = int(min(W - 2 * margin, (1000 if with_preview else 700) * s))
        list_w = int(pw * 0.58 if with_preview else pw) - int(40 * s)
        rows = self._layout(c, m, list_w, s)
        content = rows[-1][1] + rows[-1][2] if rows else 0
        head = int((98 if m.subtitle else 74) * s)
        foot = int(46 * s)
        ph = int(min(H - 2 * margin, max(content + head + foot + 8 * s, (430 if m.preview else 200) * s)))
        panel = self.panel = pygame.Rect((W - pw) // 2, (H - ph) // 2 + int((1 - k) * 24 * s), pw, ph)
        c.shadow(panel, 20 * s, int(28 * s), 120 * k)
        c.rect(panel, PANEL, 20 * s)
        c.border(panel, LINE, 20 * s, max(1, s))
        # title, path of the parent menus
        x0 = panel.x + int(28 * s)
        cb = self.close_btn = pygame.Rect(panel.right - 54 * s, panel.y + 16 * s, 38 * s, 38 * s)
        if cb.collidepoint(self.mouse_xy):
            c.rect(cb, PANEL2, 19 * s)
        c.icon("close", cb.center, 17 * s, DIM)
        r = c.text(m.title, (x0, panel.y + 18 * s), 26 * s, TEXT, True, maxw=cb.x - x0 - 10 * s)
        if len(self.stack) > 1 and cb.x - r.right > 90 * s:
            c.text("‹ " + str(self.stack[-2].title), (cb.x - 12 * s, r.centery + 2 * s), 14 * s, DIM,
                   anchor="midright", maxw=cb.x - r.right - 40 * s)
        if m.subtitle:
            c.text(m.subtitle, (x0, panel.y + 55 * s), 15 * s, DIM, maxw=pw - 60 * s)
        # rows
        view = pygame.Rect(panel.x + 6 * s, panel.y + head, list_w + 30 * s, panel.bottom - foot - panel.y - head)
        m.max_scroll, m.rows, m.view_h = max(0, content - view.h), rows, view.h
        if m.follow and rows:
            y, h = rows[m.sel][1], rows[m.sel][2]
            first = next((i for i, it in enumerate(m.items) if it.selectable), 0)
            top = 0 if m.sel <= first else y - 34 * s
            if top < m.scroll.target:
                m.scroll.target = top
            elif y + h > m.scroll.target + view.h:
                m.scroll.target = y + h - view.h
        m.scroll.target = max(0, min(m.scroll.target, m.max_scroll))
        off = int(m.scroll.step(dt))
        m.rects, m.arrows = [], []
        c.push_clip(view)
        for i, y, h, lines in rows:
            r = pygame.Rect(panel.x + 18 * s, view.y + y - off, list_w, h - int(4 * s))
            if r.bottom >= view.y and r.y <= view.bottom:
                self._row(c, m, i, r, lines, s)
                m.rects.append((i, r.clip(view)))
        c.pop_clip()
        if m.max_scroll > 0:
            bar_h = max(26 * s, view.h * view.h / content)
            by = view.y + (view.h - bar_h) * off / m.max_scroll
            c.rect((panel.x + 18 * s + list_w + 6 * s, by, max(3, 4 * s), bar_h), LINE, 2 * s)
        if with_preview:
            px = panel.x + list_w + int(50 * s)
            m.preview(c, pygame.Rect(px, view.y, panel.right - px - 24 * s, view.h), m.current())
        self._footer(c, m, panel, foot, s)
        self._tooltip(c, size, s)
        if self.capture:
            hint = (t("Release between steps  ·  Del = skip  ·  Esc = cancel")
                    if len(self.capture) > 2 and self.capture[2] == "device"
                    else t("Esc = cancel   Del = remove binding"))
            self._modal(c, size, s, self.capture[0], hint)
        if self.textinput:
            ti = self.textinput
            self._modal(c, size, s, ti["prompt"], t("Enter = OK   Esc = cancel   Ctrl+V = paste"),
                        ti["text"] + ("|" if (pygame.time.get_ticks() // 500) % 2 == 0 else " "))

    def _layout(self, c, m, list_w, s):
        """[(index, y, height, text lines)]"""
        out, y = [], 0
        for i, it in enumerate(m.items):
            lines = None
            if it.kind == "head":
                h = int((30 if i == 0 else 40) * s)
            elif it.kind == "info" and not it.get:
                lines = c.wrap(it.label, 16 * s, list_w - 24 * s)
                h = int(len(lines) * 22 * s + 10 * s)
            else:
                h = int(46 * s)
            out.append((i, y, h, lines))
            y += h
        return out

    def _row(self, c, m, i, r, lines, s):
        it = m.items[i]
        if it.kind == "head":
            c.text(str(it.label).upper(), (r.x + 12 * s, r.bottom - 5 * s), 13 * s, ACCENT, True, "bottomleft",
                   maxw=r.w - 24 * s)
            return
        if lines is not None:
            for n, ln in enumerate(lines):
                c.text(ln, (r.x + 12 * s, r.y + 4 * s + n * 22 * s), 16 * s, DIM if it.enabled else mix(DIM, PANEL, .15))
            return
        sel = i == m.sel and it.selectable
        if sel:
            c.rect(r, ACCENT2, 11 * s)
            c.rect((r.x + 4 * s, r.y + r.h * .28, 3 * s, r.h * .44), ACCENT, 2 * s)
        elif i == m.hover:
            c.rect(r, PANEL2, 11 * s)
        cy, right = r.centery, r.right - 14 * s
        col = TEXT if it.enabled and it.kind != "info" else DIM
        if it.kind == "toggle":
            on, w, h = bool(it.get()), int(42 * s), int(24 * s)
            sw = pygame.Rect(right - w, cy - h // 2, w, h)
            c.rect(sw, ACCENT if on else mix(PANEL2, DIM, .25), h // 2)
            d = h - int(6 * s)
            c.rect((sw.right - d - 3 * s if on else sw.x + 3 * s, cy - d // 2, d, d),
                   COLORS["on_accent"] if on else TEXT, d // 2)
            right = sw.x
        elif it.kind == "choice":
            vt = it.value_text()
            c.icon("right", (right - 6 * s, cy), 15 * s, ACCENT if sel else DIM)
            m.arrows.append((i, 1, pygame.Rect(right - 20 * s, r.y, 34 * s, r.h)))
            maxw = r.w * .5
            tr = c.text(vt, (right - 20 * s, cy), 16 * s, TEXT if sel else DIM, anchor="midright", maxw=maxw)
            c.icon("left", (tr.x - 14 * s, cy), 15 * s, ACCENT if sel else DIM)
            m.arrows.append((i, -1, pygame.Rect(tr.x - 30 * s, r.y, 28 * s, r.h)))
            right = tr.x - 24 * s
        else:
            if it.kind == "submenu":
                c.icon("right", (right - 4 * s, cy), 15 * s, ACCENT if sel else DIM)
                right -= 20 * s
            elif it.data == "check":
                c.icon("check", (right - 6 * s, cy), 19 * s, ACCENT)
                right -= 26 * s
            vt = it.value_text()
            if vt:
                room = max(r.w * .3, right - r.x - 34 * s - c.width(it.label, 18 * s))
                right = c.text(vt, (right, cy), 16 * s, TEXT if sel else DIM, anchor="midright", maxw=room).x
        c.text(it.label, (r.x + 16 * s, cy), 18 * s, col, anchor="midleft", maxw=right - r.x - 30 * s)

    def _footer(self, c, m, panel, foot, s):
        it = m.current()
        base = t("↑↓ Select   ←→ Change   Enter OK   Esc Back")
        if it and it.on_delete:
            base += "   " + t("Del Delete")
        c.fill((panel.x + 20 * s, panel.bottom - foot + 2 * s, panel.w - 40 * s, max(1, int(s))), LINE)
        c.text((it.hint if it and it.hint else "") or base, (panel.x + 28 * s, panel.bottom - foot / 2 + 1 * s),
               14 * s, DIM, anchor="midleft", maxw=panel.w - 56 * s)

    def _tooltip(self, c, size, s):
        it = self._tip_item()
        if it is None or self.capture or self.textinput:
            return
        (mx, my), (W, H) = self.mouse_xy, size
        lines = c.wrap(self._tip_text(it), 15 * s, min(430 * s, W * .6))
        w = max(c.width(ln, 15 * s) for ln in lines) + int(28 * s)
        box = pygame.Rect(mx + 18 * s, my + 18 * s, w, len(lines) * 21 * s + 20 * s)
        if box.right > W - 8:
            box.right = max(box.w + 8, int(mx - 12 * s))
        if box.bottom > H - 8:
            box.bottom = int(my - 12 * s)
        box.clamp_ip((4, 4, W - 8, H - 8))
        c.shadow(box, 10 * s, int(14 * s), 130)
        c.rect(box, PANEL2, 10 * s)
        c.border(box, mix(LINE, DIM, .4), 10 * s, max(1, s))
        for i, ln in enumerate(lines):
            c.text(ln, (box.x + 14 * s, box.y + 9 * s + i * 21 * s), 15 * s, TEXT)

    def _modal(self, c, size, s, prompt, hint, value=None):
        W, H = size
        c.fill((0, 0, W, H), (5, 6, 11), 150)
        bw = int(min(W - 32 * s, 640 * s))
        lines = c.wrap(prompt, 20 * s, bw - 48 * s, True)
        bh = int(len(lines) * 28 * s + (138 if value is not None else 76) * s)
        box = pygame.Rect((W - bw) // 2, (H - bh) // 2, bw, bh)
        c.shadow(box, 18 * s, int(26 * s), 140)
        c.rect(box, PANEL, 18 * s)
        c.border(box, ACCENT, 18 * s, max(1, 1.5 * s))
        for i, ln in enumerate(lines):
            c.text(ln, (box.centerx, box.y + 34 * s + i * 28 * s), 20 * s, TEXT, True, "center")
        if value is not None:
            fr = pygame.Rect(box.x + 24 * s, box.bottom - 96 * s, box.w - 48 * s, 46 * s)
            c.rect(fr, BG, 10 * s)
            c.border(fr, LINE, 10 * s, max(1, s))
            while c.width(value, 18 * s) > fr.w - 28 * s and len(value) > 1:       # show the end of long entries
                value = value[1:]
            c.text(value, (fr.x + 14 * s, fr.centery), 18 * s, ACCENT, anchor="midleft")
        c.text(hint, (box.centerx, box.bottom - 26 * s), 14 * s, DIM, anchor="center", maxw=box.w - 30 * s)
