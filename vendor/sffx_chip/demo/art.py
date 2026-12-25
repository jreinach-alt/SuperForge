# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The demo's textures and its colours: 8-bit texels, a 16-row colormap, one palette.

Everything is generated here from arithmetic; no outside art.
"""
from __future__ import annotations

import numpy as np


def noise(w, h, cells, seed, octaves=3):
    """Tiling value noise, 0..1."""
    rng = np.random.default_rng(seed)
    out, amp, tot = np.zeros((h, w)), 1.0, 0.0
    for o in range(octaves):
        c = cells << o
        g = rng.random((c, c))
        y, x = np.mgrid[0:h, 0:w]
        fx, fy = x * c / w, y * c / h
        ix, iy = fx.astype(int), fy.astype(int)
        u, v = fx - ix, fy - iy
        u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
        a, b = g[iy % c, ix % c], g[iy % c, (ix + 1) % c]
        d, e = g[(iy + 1) % c, ix % c], g[(iy + 1) % c, (ix + 1) % c]
        out += amp * ((a * (1 - u) + b * u) * (1 - v) + (d * (1 - u) + e * u) * v)
        tot += amp
        amp *= 0.5
    return out / tot


def col(*c):
    return np.array(c, float)


def mix(a, b, t):
    t = np.asarray(t)[..., None]
    return a * (1 - t) + b * t


def grid(n, m=None):
    return np.mgrid[0:m or n, 0:n].astype(float)


def floor():
    y, x = grid(64)
    n = noise(64, 64, 4, 1)
    dark, lite = mix(col(24, 62, 70), col(44, 96, 98), n), mix(col(120, 112, 100), col(158, 150, 132), n)
    a = np.abs(x - 31.5) + np.abs(y - 31.5)
    img = np.where((a < 27)[..., None], lite, dark)
    ring = (np.abs(a - 27) < 1.6) | (np.abs(a - 9) < 1.4)
    img = np.where(ring[..., None], col(214, 164, 66), img)
    img = np.where((a < 8)[..., None], mix(col(70, 26, 40), col(118, 44, 54), n), img)
    joint = (x < 1) | (y < 1)
    return np.where(joint[..., None], img * 0.45, img)


def wall():
    y, x = grid(64)
    row = (y // 16).astype(int)
    bx = (x + 16 * (row & 1)) % 32
    n = noise(64, 64, 8, 2)
    tone = np.random.default_rng(5).random((4, 3))[row, ((x + 16 * (row & 1)) // 32).astype(int) % 2]
    img = mix(col(122, 98, 78), col(176, 146, 112), 0.65 * n + 0.35 * tone)
    edge = np.minimum(np.minimum(bx, 31 - bx), np.minimum(y % 16, 15 - y % 16))
    img = np.where((edge < 1)[..., None], img * 0.42, img)
    img = np.where(((edge >= 1) & (edge < 2) & ((y % 16 < 3) | (bx < 3)))[..., None], img * 1.25, img)
    moss = np.clip((noise(64, 64, 4, 9) - 0.58) * 6, 0, 0.7)
    return mix(img, col(64, 92, 48) + 30 * n[..., None], moss)


def column():
    y, x = grid(32, 64)
    f = np.abs(((x % 8) - 3.5) / 4)
    n = noise(32, 64, 4, 3)
    return mix(col(206, 190, 160), col(112, 94, 84), f ** 1.5) * (0.82 + 0.3 * n)[..., None]


def trim():
    y, x = grid(32)
    n = noise(32, 32, 4, 4)
    img = mix(col(150, 98, 40), col(226, 178, 84), n)
    band = (y < 3) | (y > 28)
    zig = np.abs((x % 16) - 8) * 1.4 + 9
    img = np.where((np.abs(y - zig - 1) < 2)[..., None], col(92, 26, 38), img)
    return np.where(band[..., None], img * 0.6, img)


def sky():
    y, x = grid(128)
    n, m = noise(128, 128, 3, 11, 5), noise(128, 128, 4, 12, 4)
    img = mix(col(14, 12, 44), col(110, 44, 128), np.clip((n - 0.4) * 2.6, 0, 1))
    img = mix(img, col(34, 150, 160), np.clip((m - 0.56) * 3.2, 0, 0.75))
    rng = np.random.default_rng(13)
    for _ in range(110):
        i, j, b = rng.integers(128), rng.integers(128), rng.random()
        img[i, j] = col(255, 246, 220) * (0.45 + 0.55 * b)
        if b > 0.86:
            for d in (-1, 1):
                img[(i + d) % 128, j] = img[i, (j + d) % 128] = col(150, 160, 210)
    return img


def gem():
    y, x = grid(32)
    d = np.abs(x - 15.5) / 16 + y / 40
    img = mix(col(206, 255, 250), col(18, 120, 170), np.clip(d, 0, 1))
    streak = np.abs((x + y * 0.6) % 13 - 6) < 0.9
    img = np.where(streak[..., None], img * 0.5 + 126, img)
    rim = (x < 1) | (x > 30) | (y > 30)
    return np.where(rim[..., None], col(230, 255, 255), img)


def window():
    y, x = grid(128)
    dx, dy = x - 63.5, y - 63.5
    r, a = np.hypot(dx, dy), np.arctan2(dy, dx)
    pal = np.array([(236, 96, 40), (250, 190, 60), (60, 150, 220), (170, 50, 130), (70, 190, 130)], float)
    k = np.floor((a / (2 * np.pi) + 0.5) * 12).astype(int) % 12
    ringno = np.digitize(r, [12, 28, 46])
    img = pal[(k * (1 + (ringno & 1)) + ringno * 2) % 5] * (0.7 + 0.45 * noise(128, 128, 8, 21))[..., None]
    img[r < 12] = col(255, 236, 170)
    spoke = np.abs(((a / (2 * np.pi) + 0.5) * 12) % 1 - 0.5) > 0.5 - 0.9 / np.maximum(r * 0.52, 1)
    lead = (np.abs(r[..., None] - np.array([12, 28, 46, 60])) < 1.3).any(-1) | (spoke & (r > 12))
    img[lead] = col(34, 26, 30)
    stone = mix(col(110, 90, 76), col(164, 136, 108), noise(128, 128, 8, 22))
    img[r > 61] = stone[r > 61]
    return img


def banner():
    """RGB and a mask: cutout."""
    y, x = grid(32, 64)
    n = noise(32, 64, 4, 31)
    img = mix(col(120, 14, 34), col(186, 34, 46), 0.5 + 0.5 * np.sin(x / 3.2) * 0.6 + 0.2 * (n - 0.5))
    edge = (x < 4) | (x > 27)
    img[edge & ((x < 3) | (x > 28))] = col(226, 176, 70)
    d = np.hypot(x - 15.5, y - 26)
    img[(np.abs(d - 8) < 1.6) | (d < 3)] = col(240, 196, 90)
    keep = y < 63 - 14 * (1 - np.abs(x - 15.5) / 16)
    return img, keep


def flame(phase):
    y, x = grid(32, 64)
    v = 1 - y / 63
    sway = 3.2 * np.sin(v * 5 + phase * 2 * np.pi) * v
    wob = noise(32, 64, 4, 40)[(np.arange(64) + int(phase * 64)) % 64]
    w = 11.5 * np.sqrt(np.clip(v * 3.2, 0, 1)) * (1 - v) ** 0.8 * (0.75 + 0.6 * wob)
    d = np.abs(x - 15.5 - sway) / np.maximum(w, 0.01)
    img = mix(col(255, 250, 200), col(255, 150, 34), np.clip(d * 1.5 + v * 0.4, 0, 1))
    img = mix(img, col(214, 52, 18), np.clip((d - 0.55) * 2 + (v - 0.5), 0, 1))
    return img, (d < 1) & (v > 0.02)


# ---- colour ---------------------------------------------------------------

def kmeans(pts, w, k, iters=16):
    lum = pts @ np.array([0.3, 0.59, 0.11])
    order = np.argsort(lum, kind="stable")
    cw = np.cumsum(w[order])
    c = pts[order[np.searchsorted(cw, (np.arange(k) + 0.5) / k * cw[-1]).clip(0, len(pts) - 1)]].copy()
    for _ in range(iters):
        lab = nearest(pts, c)
        s = np.bincount(lab, w, k)
        for d in range(3):
            np.divide(np.bincount(lab, w * pts[:, d], k), s, out=c[:, d], where=s > 0)
    return c


def nearest(pts, c):
    out = np.empty(len(pts), int)
    for i in range(0, len(pts), 2048):
        p = pts[i:i + 2048]
        out[i:i + 2048] = (((c * c).sum(1)) - 2 * p @ c.T).argmin(1)
    return out


HAZE = col(30, 20, 58)


def shade(rgb, row):
    """What a texel looks like on colormap row 0..15: haze at 0, warm and bright at 15."""
    k = (row / 15) ** 1.15
    return np.clip(HAZE * (1 - k) ** 1.3 + rgb * k * col(1.16, 1.06, 0.94), 0, 255)


def colours(textures: dict):
    """textures: name -> RGB, or (RGB, mask). -> texel arrays by name, colormap (4096
    bytes), palette (512 bytes, BGR555), palette RGB (256, 3) as the console shows it."""
    names, imgs, masks = list(textures), [], []
    for n in names:
        t = textures[n]
        im, m = t if isinstance(t, tuple) else (t, None)
        imgs.append(np.clip(im, 0, 255))
        masks.append(np.ones(im.shape[:2], bool) if m is None else m)
    pts = np.concatenate([i[m] for i, m in zip(imgs, masks)])
    # every texture has the same say, whatever its size
    w = np.concatenate([np.full(m.sum(), 4096 / m.sum()) for m in masks])
    T = kmeans(pts, w, 255)
    texels, use = {}, np.zeros(255)
    for n, i, m in zip(names, imgs, masks):
        ix = nearest(i.reshape(-1, 3), T).reshape(m.shape)
        use += np.bincount(ix[m], minlength=255) * 4096 / m.sum()
        texels[n] = np.where(m, ix + 1, 0).astype(np.uint8)
    want = np.array([shade(T, r) for r in range(16)])                 # 16 x 255 x 3
    rw = np.array([1.5] + [1.0] * 15)
    c = kmeans(want.reshape(-1, 3), (rw[:, None] * (use + 8)).ravel(), 255)
    q = np.unique(np.clip(np.round(c / 255 * 31), 0, 31).astype(int) @ np.array([1, 32, 1024]))
    q = q[q != 0][:255]
    words = np.zeros(256, int)
    words[1:1 + len(q)] = q
    ch = np.stack([words & 31, words >> 5 & 31, words >> 10 & 31], -1)
    rgb = (ch << 3 | ch >> 2).astype(float)
    cmap = np.zeros((16, 256), np.uint8)
    cmap[:, 1:] = 1 + nearest(want.reshape(-1, 3), rgb[1:1 + len(q)]).reshape(16, 255)
    return texels, cmap.tobytes(), words.astype("<u2").tobytes(), rgb.astype(np.uint8)
