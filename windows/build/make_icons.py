"""Draws the application icon (own design: a rounded screen from which light rises) in all sizes.

Usage: python build/make_icons.py [output folder]
Creates icon-1024/512/256.png, icon-foreground-1024.png (transparent, for adaptive icons),
icon.ico and icon.svg.
"""
import os
import struct
import sys

import numpy as np

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame  # noqa: E402

INK, INK2 = np.array([30, 36, 58.]), np.array([10, 12, 20.])
MINT, VIOLET, WHITE = np.array([94, 226, 196.]), np.array([134, 120, 255.]), np.array([244, 255, 251.])


def box(x, y, hw, hh, r):
    """Signed distance to a rounded box centred at 0."""
    qx, qy = np.abs(x) - hw + r, np.abs(y) - hh + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def cover(d, px):
    return np.clip(.5 - d / px, 0, 1)[..., None]


def draw(n, background=True, zoom=1.0):
    """RGBA picture; coordinates run from -1 to 1."""
    c = ((np.arange(n) + .5) / n * 2 - 1) / zoom
    x, y = np.meshgrid(c, c)
    px = 2 / n / zoom
    rgb = np.zeros((n, n, 3)) + INK2
    alpha = np.zeros((n, n, 1))
    if background:
        d = box(x, y, .94, .94, .42)
        k = np.clip((x + y + 1.9) / 3.8, 0, 1)[..., None]
        rgb = INK * (1 - k) + INK2 * k
        alpha = cover(d, px)
    # screen
    hw, hh, r = .60, .50, .20
    d = box(x, y, hw, hh, r)
    k = np.clip((x / hw + y / hh + 2) / 4, 0, 1)[..., None]
    col = MINT * (1 - k) + VIOLET * k
    glow = np.exp(-np.maximum(d, 0) / .13)[..., None] * .42 * (alpha if background else (d < .34)[..., None])
    if background:
        rgb = rgb * (1 - glow) + col * glow
    inside = cover(d, px)
    dark = INK2 * .8 + col * .10
    # light rising from the lower edge of the screen
    dist = np.hypot(x, (y - hh) * 1.06)
    halo = np.clip(1 - dist / .98, 0, 1)[..., None] ** 1.5
    scr = dark * (1 - halo) + col * halo
    disc = cover(dist - .33, px)
    scr = scr * (1 - disc) + (WHITE * .82 + col * .18) * disc
    for i, rad in enumerate((.50, .67)):
        ring = cover(np.abs(dist - rad) - .026, px) * (.85 - .35 * i)
        scr = scr * (1 - ring) + (WHITE * .35 + col * .65) * ring
    rgb = rgb * (1 - inside) + scr * inside
    edge = cover(np.abs(d + .035) - .035, px)
    rgb = rgb * (1 - edge) + col * edge
    alpha = np.maximum(alpha, inside)
    return np.dstack([np.clip(rgb, 0, 255), alpha * 255]).round().astype(np.uint8)


def smooth(n, **kw):
    """Drawn larger and averaged, so that small sizes stay clean."""
    k = 4 if n <= 256 else 2
    a = draw(n * k, **kw).astype(float)
    al = a[..., 3:] / 255
    pm = np.dstack([a[..., :3] * al, al]).reshape(n, k, n, k, 4).mean((1, 3))
    rgb = pm[..., :3] / np.maximum(pm[..., 3:], 1e-6)
    return np.dstack([rgb, pm[..., 3:] * 255]).round().clip(0, 255).astype(np.uint8)


def save(arr, path):
    pygame.image.save(pygame.image.frombuffer(arr.tobytes(), arr.shape[1::-1], "RGBA"), path)


SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
 <defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1e243a"/><stop offset="1" stop-color="#0a0c14"/></linearGradient>
  <linearGradient id="lume" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5ee2c4"/><stop offset="1" stop-color="#8678ff"/></linearGradient>
  <radialGradient id="halo" gradientUnits="userSpaceOnUse" cx="512" cy="768" r="500"><stop offset="0" stop-color="#7aadE2" stop-opacity="1"/><stop offset="1" stop-color="#0c1220" stop-opacity="0"/></radialGradient>
  <clipPath id="screen"><rect x="205" y="256" width="614" height="512" rx="102"/></clipPath>
 </defs>
 <rect x="31" y="31" width="962" height="962" rx="215" fill="url(#bg)"/>
 <g clip-path="url(#screen)">
  <rect x="205" y="256" width="614" height="512" fill="#0c1220"/>
  <rect x="205" y="256" width="614" height="512" fill="url(#halo)"/>
  <circle cx="512" cy="768" r="343" fill="none" stroke="#a9d6e6" stroke-opacity=".5" stroke-width="26"/>
  <circle cx="512" cy="768" r="256" fill="none" stroke="#b4dbe8" stroke-opacity=".85" stroke-width="26"/>
  <circle cx="512" cy="768" r="169" fill="#e3f4f3"/>
 </g>
 <rect x="223" y="274" width="578" height="476" rx="84" fill="none" stroke="url(#lume)" stroke-width="36"/>
</svg>
"""


def main(out):
    os.makedirs(out, exist_ok=True)
    for n in (1024, 512, 256):
        save(smooth(n), os.path.join(out, f"icon-{n}.png"))
    save(smooth(1024, background=False, zoom=.82), os.path.join(out, "icon-foreground-1024.png"))
    sizes, blobs = (256, 128, 64, 48, 32, 24, 20, 16), []
    for n in sizes:
        # small sizes: the drawing fills more of the area
        p = os.path.join(out, "_tmp.png")
        save(smooth(n, zoom=1.0 if n > 48 else 1.06), p)
        with open(p, "rb") as fh:
            blobs.append(fh.read())
        os.remove(p)
    head, off = struct.pack("<HHH", 0, 1, len(sizes)), 6 + 16 * len(sizes)
    for n, b in zip(sizes, blobs):
        head += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(b), off)
        off += len(b)
    with open(os.path.join(out, "icon.ico"), "wb") as fh:
        fh.write(head + b"".join(blobs))
    with open(os.path.join(out, "icon.svg"), "w", encoding="ascii", newline="\n") as fh:
        fh.write(SVG.replace("#7aadE2", "#7aade2"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else
         os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets"))
