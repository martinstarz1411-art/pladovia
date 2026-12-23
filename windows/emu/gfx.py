"""Drawing on the GPU: rounded boxes, text, icons, pictures. All shapes are cached white textures that are tinted."""
from __future__ import annotations

import math
import os

import numpy as np
import pygame
from pygame._sdl2.video import Texture

from .brand import COLORS

_fonts: dict = {}
FONT = "segoeui,arial,helvetica,dejavusans"
FONT_CJK = "yugothicui,yugothic,meiryo,msgothic,microsoftyahei,malgungothic,segoeui"


def font(size, bold=False, cjk=False, symbols=False):
    """System font; none is shipped with the program."""
    key = (max(8, int(size)), bool(bold), cjk, symbols)
    f = _fonts.get(key)
    if f is None:
        p = os.path.join(os.environ.get("WINDIR", ""), "Fonts", "seguisym.ttf" if symbols else "segoeuib.ttf" if bold else "segoeui.ttf")
        if not cjk and os.path.isfile(p):
            f = pygame.font.Font(p, key[0])  # by file: a search by name may return the light weight
        else:
            f = pygame.font.SysFont(FONT_CJK if cjk else FONT, key[0], bold=key[1])
        _fonts[key] = f
    return f


def font_for(s, size, bold):
    if any("\u25a0" <= c <= "\u27bf" for c in s):           # symbols that the normal font does not have
        return font(size, bold, symbols=True)
    return font(size, bold, any(c > "\u2e7f" and c < "\ufb00" or c > "\ufeff" for c in s))


def mix(a, b, k):
    return tuple(int(x + (y - x) * k) for x, y in zip(a, b))


class Smooth:
    """A value that glides towards its target."""

    def __init__(self, value=0.0, speed=16.0):
        self.value = self.target = float(value)
        self.speed = speed

    def step(self, dt):
        d = self.target - self.value
        if abs(d) < 0.4 / max(1.0, self.speed / 16):
            self.value = self.target
        else:
            self.value += d * (1 - math.exp(-self.speed * dt))
        return self.value

    def jump(self, value):
        self.value = self.target = float(value)

    @property
    def moving(self):
        return self.value != self.target


class Canvas:
    def __init__(self, renderer):
        self.r = renderer
        renderer.draw_blend_mode = 1
        self.tex: dict = {}
        self.text_tex: dict = {}
        self.widths: dict = {}
        self.ox = self.oy = 0
        self.clips = []

    # ------------------------------------------------------------ textures
    def upload(self, surf, smooth=True):
        t = Texture.from_surface(self.r, surf)
        t.blend_mode = 1
        return t

    def _shape(self, key, make):
        t = self.tex.get(key)
        if t is None:
            if len(self.tex) > 500:
                self.tex.clear()
            t = self.tex[key] = self.upload(make())
        return t

    @staticmethod
    def _mask(alpha):
        """White surface with the given alpha values (0..1)."""
        a = (np.clip(alpha, 0, 1) * 255).astype(np.uint8)
        arr = np.full((*a.shape, 4), 255, np.uint8)
        arr[..., 3] = a
        return pygame.image.frombuffer(arr.tobytes(), (a.shape[1], a.shape[0]), "RGBA").copy()

    # ------------------------------------------------------------ clipping
    def push_clip(self, rect):
        rect = pygame.Rect(rect)
        if self.clips:
            rect = rect.clip(self.clips[-1])
        self.clips.append(rect)
        self._clip()

    def pop_clip(self):
        self.clips.pop()
        self._clip()

    def _clip(self):
        if self.clips:
            c = self.clips[-1]
            self.r.set_viewport(pygame.Rect(c.x, c.y, max(1, c.w), max(1, c.h)))
            self.ox, self.oy = c.x, c.y
        else:
            self.r.set_viewport(None)
            self.ox = self.oy = 0

    # ------------------------------------------------------------ boxes
    def fill(self, rect, color, alpha=255):
        x, y, w, h = (int(v) for v in rect)
        if w > 0 and h > 0:
            self.r.draw_color = (*color[:3], int(alpha))
            self.r.fill_rect(pygame.Rect(x - self.ox, y - self.oy, w, h))

    def _corners(self, t, rect, rad, color, alpha):
        x, y, w, h = rect
        x, y = x - self.ox, y - self.oy
        t.color, t.alpha = color[:3], int(alpha)
        for sx, sy, dx, dy in ((0, 0, x, y), (rad, 0, x + w - rad, y),
                               (0, rad, x, y + h - rad), (rad, rad, x + w - rad, y + h - rad)):
            t.draw(srcrect=(sx, sy, rad, rad), dstrect=(dx, dy, rad, rad))

    def rect(self, rect, color, radius=0, alpha=255):
        x, y, w, h = r = tuple(int(v) for v in rect)
        rad = int(min(radius, w // 2, h // 2))
        if rad < 2:
            self.fill(r, color, alpha)
            return
        t = self._shape(("disc", rad), lambda: self._mask(rad + 0.5 - _dist(rad)))
        self._corners(t, r, rad, color, alpha)
        self.fill((x + rad, y, w - 2 * rad, rad), color, alpha)
        self.fill((x, y + rad, w, h - 2 * rad), color, alpha)
        self.fill((x + rad, y + h - rad, w - 2 * rad, rad), color, alpha)

    def border(self, rect, color, radius=0, width=1, alpha=255):
        x, y, w, h = r = tuple(int(v) for v in rect)
        width = max(1, int(width))
        rad = int(min(max(radius, width), w // 2, h // 2))
        if rad >= 2:
            def ring():
                d = _dist(rad)
                return self._mask(np.minimum(rad + 0.5 - d, d - (rad - width) + 0.5))
            self._corners(self._shape(("ring", rad, width), ring), r, rad, color, alpha)
        else:
            rad = 0
        self.fill((x + rad, y, w - 2 * rad, width), color, alpha)
        self.fill((x + rad, y + h - width, w - 2 * rad, width), color, alpha)
        self.fill((x, y + rad, width, h - 2 * rad), color, alpha)
        self.fill((x + w - width, y + rad, width, h - 2 * rad), color, alpha)

    def shadow(self, rect, radius, spread, alpha=120):
        """Soft shadow around a box."""
        rad = int(radius + spread)
        x, y, w, h = (int(v) for v in pygame.Rect(rect).inflate(2 * spread, 2 * spread))
        if w < 2 * rad or h < 2 * rad:
            return

        def make():
            d = _dist(rad)
            k = np.clip((rad - d) / max(1, spread), 0, 1)
            return self._mask(k * k * (3 - 2 * k))
        t = self._shape(("shadow", rad, int(spread)), make)
        self._corners(t, (x, y, w, h), rad, (0, 0, 0), alpha)
        px, py = x - self.ox, y - self.oy
        for src, dst in (((rad - 1, 0, 1, rad), (px + rad, py, w - 2 * rad, rad)),
                         ((rad - 1, rad, 1, rad), (px + rad, py + h - rad, w - 2 * rad, rad)),
                         ((0, rad - 1, rad, 1), (px, py + rad, rad, h - 2 * rad)),
                         ((rad, rad - 1, rad, 1), (px + w - rad, py + rad, rad, h - 2 * rad))):
            t.draw(srcrect=src, dstrect=dst)
        self.fill((x + rad, y + rad, w - 2 * rad, h - 2 * rad), (0, 0, 0), alpha)

    def gradient(self, rect, top, bottom):
        def make():
            k = np.linspace(0, 1, 128)[:, None]
            col = np.array(top[:3]) * (1 - k) + np.array(bottom[:3]) * k
            arr = np.repeat(col[:, None, :], 2, 1).round().astype(np.uint8)
            return pygame.image.frombuffer(arr.tobytes(), (2, 128), "RGB")
        t = self._shape(("grad", tuple(top), tuple(bottom)), make)
        t.color, t.alpha = (255, 255, 255), 255
        x, y, w, h = rect
        t.draw(dstrect=(int(x - self.ox), int(y - self.oy), int(w), int(h)))

    def glow(self, center, radius, color, alpha=60):
        """Round light spot."""
        t = self._shape("glow", lambda: self._mask(np.clip(1 - _dist(64) / 64, 0, 1) ** 2))
        t.color, t.alpha = color[:3], int(alpha)
        cx, cy = center
        t.draw(dstrect=(int(cx - radius - self.ox), int(cy - radius - self.oy), int(2 * radius), int(2 * radius)))

    # ------------------------------------------------------------ text
    def width(self, s, size, bold=False):
        s = str(s)
        key = (s, int(size), bold)
        w = self.widths.get(key)
        if w is None:
            if len(self.widths) > 20000:
                self.widths.clear()
            w = self.widths[key] = font_for(s, size, bold).size(s)[0]
        return w

    def fit(self, s, size, bold, maxw):
        """Shorten with an ellipsis so that the text fits."""
        s = str(s)
        if self.width(s, size, bold) <= maxw:
            return s
        lo, hi = 0, len(s)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.width(s[:mid].rstrip() + "…", size, bold) <= maxw:
                lo = mid
            else:
                hi = mid - 1
        return s[:lo].rstrip() + "…"

    def wrap(self, s, size, maxw, bold=False, lines=0):
        out = []
        for para in str(s).split("\n"):
            cur = ""
            for word in para.split(" "):
                test = word if not cur else cur + " " + word
                if cur and self.width(test, size, bold) > maxw:
                    out.append(cur)
                    cur = word
                else:
                    cur = test
                while self.width(cur, size, bold) > maxw and len(cur) > 1:       # one very long word
                    n = max(1, int(len(cur) * maxw / self.width(cur, size, bold)))
                    while n > 1 and self.width(cur[:n], size, bold) > maxw:
                        n -= 1
                    out.append(cur[:n])
                    cur = cur[n:]
            out.append(cur)
        if lines and len(out) > lines:
            out = out[:lines - 1] + [self.fit(" ".join(out[lines - 1:]), size, bold, maxw)]
        return out

    def text(self, s, pos, size=16, color=COLORS["text"], bold=False, anchor="topleft", maxw=None, alpha=255):
        s, size = str(s), max(8, int(size))
        if maxw is not None:
            s = self.fit(s, size, bold, maxw)
        if not s.strip():
            return pygame.Rect(int(pos[0]), int(pos[1]), 0, size)
        key = (s, size, bold)
        t = self.text_tex.get(key)
        if t is None:
            if len(self.text_tex) > 1500:
                self.text_tex.clear()
            t = self.text_tex[key] = self.upload(font_for(s, size, bold).render(s, True, (255, 255, 255)))
        r = pygame.Rect(0, 0, t.width, t.height)
        setattr(r, anchor, (int(pos[0]), int(pos[1])))
        if anchor in ("center", "midleft", "midright"):
            r.y -= round(size * .06)     # letters sit below the middle of their line
        t.color, t.alpha = color[:3], int(alpha)
        t.draw(dstrect=(r.x - self.ox, r.y - self.oy, r.w, r.h))
        return r

    # ------------------------------------------------------------ pictures and icons
    def image(self, tex, rect, alpha=255, color=(255, 255, 255)):
        tex.alpha, tex.color = int(alpha), color
        x, y, w, h = (int(v) for v in rect)
        tex.draw(dstrect=(x - self.ox, y - self.oy, w, h))

    def icon(self, name, center, size, color=COLORS["text"], alpha=255):
        size = max(6, int(size))
        t = self._shape(("icon", name, size), lambda: draw_icon(name, size))
        self.image(t, (int(center[0] - size / 2), int(center[1] - size / 2), size, size), alpha, color[:3])


def _dist(rad):
    """Distance of every pixel centre from the centre of a (2*rad)^2 square."""
    c = np.arange(2 * rad) + 0.5 - rad
    return np.hypot(c[None, :], c[:, None])


def round_corners(surf, radius):
    """Copy of a picture with transparent rounded corners."""
    w, h = surf.get_size()
    rad = int(min(radius, w // 2, h // 2))
    rgb = pygame.surfarray.array3d(surf).transpose(1, 0, 2)
    out = np.full((h, w, 4), 255, np.uint8)
    out[..., :3] = rgb
    if rad > 1:
        a = (np.clip(rad + 0.5 - _dist(rad), 0, 1) * 255).astype(np.uint8)
        out[:rad, :rad, 3], out[:rad, -rad:, 3] = a[:rad, :rad], a[:rad, rad:]
        out[-rad:, :rad, 3], out[-rad:, -rad:, 3] = a[rad:, :rad], a[rad:, rad:]
    return pygame.image.frombuffer(out.tobytes(), (w, h), "RGBA")


def draw_icon(name, size):
    """Simple line icons on a 24 x 24 grid, drawn large and scaled down."""
    k = max(2, 96 // size + 1) * size / 24
    n = int(round(24 * k))
    s = pygame.Surface((n, n), pygame.SRCALPHA)
    s.fill((255, 255, 255, 0))
    W = (255, 255, 255, 255)
    lw = max(1, int(2 * k))

    def p(*pts):
        return [(x * k, y * k) for x, y in pts]

    def line(*pts, closed=False):
        q = p(*pts)
        if closed:
            q.append(q[0])
        for a, b in zip(q, q[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy) or 1
            nx, ny = -dy / ln * lw / 2, dx / ln * lw / 2
            pygame.draw.polygon(s, W, [(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny),
                                       (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)])
        for a in q:
            pygame.draw.circle(s, W, a, lw / 2)

    def ring(x, y, r):
        pygame.draw.circle(s, W, (x * k, y * k), r * k + lw / 2, lw)

    def dot(x, y, r):
        pygame.draw.circle(s, W, (x * k, y * k), r * k)

    def heart():
        pts = []
        for i in range(60):
            a = 2 * math.pi * i / 60
            pts.append((12 + 0.56 * 16 * math.sin(a) ** 3,
                        11.4 - 0.56 * (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))))
        return pts

    if name == "search":
        ring(10.5, 10.5, 6)
        line((15, 15), (20, 20))
    elif name == "gear":
        for i in range(8):
            a = math.pi * i / 4
            line((12 + 6.5 * math.cos(a), 12 + 6.5 * math.sin(a)), (12 + 9 * math.cos(a), 12 + 9 * math.sin(a)))
        ring(12, 12, 6)
        ring(12, 12, 2)
    elif name == "heart":
        pygame.draw.polygon(s, W, p(*heart()))
        line(*heart(), closed=True)
    elif name == "heart-line":
        line(*heart(), closed=True)
    elif name == "play":
        pygame.draw.polygon(s, W, p((8, 5), (19, 12), (8, 19)))
        line((8, 5), (19, 12), (8, 19), closed=True)
    elif name == "folder":
        line((3, 6.5), (9, 6.5), (11, 9), (21, 9), (21, 19), (3, 19), closed=True)
    elif name == "sort":
        line((7, 5), (7, 19), (4, 16))
        line((7, 19), (10, 16))
        line((13, 7), (21, 7))
        line((13, 12), (19, 12))
        line((13, 17), (17, 17))
    elif name == "dots":
        for x in (5.5, 12, 18.5):
            dot(x, 12, 1.8)
    elif name == "close":
        line((6, 6), (18, 18))
        line((18, 6), (6, 18))
    elif name == "check":
        line((5, 12.5), (10, 17.5), (19, 7.5))
    elif name == "right":
        line((9, 5.5), (15.5, 12), (9, 18.5))
    elif name == "left":
        line((15, 5.5), (8.5, 12), (15, 18.5))
    elif name == "clock":
        ring(12, 12, 8)
        line((12, 7.5), (12, 12), (15.5, 14))
    elif name == "pad":
        line((7, 7), (17, 7), (20.5, 11), (21.5, 17), (19, 18), (15.5, 14.5), (8.5, 14.5), (5, 18), (2.5, 17), (3.5, 11),
             closed=True)
        line((8, 9.2), (8, 12.2))
        line((6.5, 10.7), (9.5, 10.7))
        dot(16, 10.7, 1.4)
    elif name == "chip":
        line((7, 7), (17, 7), (17, 17), (7, 17), closed=True)
        for v in (9.5, 14.5):
            line((v, 4), (v, 7))
            line((v, 17), (v, 20))
            line((4, v), (7, v))
            line((17, v), (20, v))
    elif name == "plus":
        line((12, 5), (12, 19))
        line((5, 12), (19, 12))
    return pygame.transform.smoothscale(s, (size, size))
