"""colour.py - textures in RGB -> texels, a colormap and one palette (docs/notes/sffx.md).

The chip looks every pixel up: colour = colormap[16 light rows][texel]. So a set
of textures shares 255 texel values (0 is "nothing" in a cutout) and the palette
has to hold each of them at 16 brightnesses. Both are found by clustering.

Palette words 0, 1 and 2 are not the picture's: black, and the ink and paper of
sffx_view's text line.
"""
from __future__ import annotations

import numpy as np

RESERVED = np.array([(0, 0, 0), (255, 255, 255), (16, 12, 28)], float)


def _nearest(points, centres):
    out = np.empty(len(points), int)
    cc = (centres ** 2).sum(1)
    for i in range(0, len(points), 4096):
        p = points[i:i + 4096]
        out[i:i + 4096] = (cc - 2 * p @ centres.T).argmin(1)
    return out


def _cluster(points, weights, k, rounds=14):
    order = np.argsort(points @ (0.3, 0.6, 0.1), kind="stable")
    at = np.searchsorted(np.cumsum(weights[order]), (np.arange(k) + 0.5) / k * weights.sum())
    c = points[order[np.minimum(at, len(points) - 1)]].copy()
    for _ in range(rounds):
        who = _nearest(points, c)
        n = np.bincount(who, weights, k)
        for d in range(3):
            s = np.bincount(who, weights * points[:, d], k)
            c[:, d] = np.where(n > 0, s / np.maximum(n, 1e-9), c[:, d])
    return c


def make(textures: dict, shade, reserved=RESERVED):
    return solve(textures, shade, reserved)[:3]


def solve(textures: dict, shade, reserved=RESERVED):
    """textures: name -> RGB (h, w, 3), or (RGB, mask) for a cutout.
    shade(rgb, light 0..1) -> what a surface of that colour looks like.
    reserved: the palette's first words, RGB, which no texel gets (sffx_cockpit: 32).
    Returns texels by name (h, w) uint8, the colormap (4,096 B), the palette (512 B), and the
    RGB that texels 1-255 stand for (mip.chain needs it). make() is the first three."""
    rgb = {n: np.clip(t[0] if isinstance(t, tuple) else t, 0, 255).astype(float) for n, t in textures.items()}
    mask = {n: t[1] if isinstance(t, tuple) else np.ones(t.shape[:2], bool) for n, t in textures.items()}
    points = np.concatenate([rgb[n][mask[n]] for n in rgb])
    weights = np.concatenate([np.full(mask[n].sum(), 1 / mask[n].sum()) for n in rgb])
    texel_rgb = _cluster(points, weights, 255)
    texels = {n: np.where(mask[n], 1 + _nearest(rgb[n].reshape(-1, 3), texel_rgb).reshape(mask[n].shape), 0)
              .astype(np.uint8) for n in rgb}
    want = np.stack([np.clip(shade(texel_rgb, r / 15), 0, 255) for r in range(16)]).reshape(-1, 3)
    free = 256 - len(reserved)
    five = np.round(np.concatenate([reserved, _cluster(want, np.ones(len(want)), free)]) / 255 * 31).astype(int)
    words = (five @ (1, 32, 1024)).astype("<u2")
    colormap = np.zeros((16, 256), np.uint8)
    n = len(reserved)
    colormap[:, 1:] = n + _nearest(want, five[n:] * 255 / 31).reshape(16, 255)
    return texels, colormap.tobytes(), words.tobytes(), texel_rgb
