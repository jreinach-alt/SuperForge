"""mip.py - smaller copies of a texture, for a chip that picks one by distance (docs/notes/sffx.md).

NO CHIP READS THESE YET: revision 2 will (its handoff, section 2.2). The levels lie one
behind the other, each half as wide and half as high, down to one texel on the shorter
side; level 0 is the texture as it always was, so a chip without the feature sees no
difference. A chain takes a third more ROM.

    texels, colormap, palette, rgb = colour.solve(textures, shade)
    base = img.add(mip.chain(textures["wall"], texels["wall"], rgb))
    dl.material(slot, (128, 128), 0, base, mode=mip.k(near=8, focal=140, density=1.0))

Each level is made from the source's colours, not from the level above it: averaged as
light (linear, not as the numbers are stored), then given the nearest of the 255 texels
the picture already has. No new colours, no new clustering.
"""
from __future__ import annotations

import math

import numpy as np


def linear(c):
    c = np.clip(np.asarray(c, float), 0, 255) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def stored(v):
    return 255 * np.where(v <= 0.0031308, v * 12.92, 1.055 * np.maximum(v, 1e-12) ** (1 / 2.4) - 0.055)


def nearest(points, colours):
    """Index of the nearest colour, in stored values, green heaviest."""
    w = np.sqrt((0.3, 0.59, 0.11))
    p, c = points * w, colours * w
    return ((c ** 2).sum(1) - 2 * p @ c.T).argmin(1)


def levels(texture, texels, texel_rgb):
    """texture: RGB (h, w, 3), or (RGB, mask) for a cutout, as colour.make takes it.
    texels: what it became. Returns the list of levels, (h, w) uint8, the first unchanged."""
    rgb, mask = texture if isinstance(texture, tuple) else (texture, np.ones(np.shape(texture)[:2], bool))
    cover = np.asarray(mask, float)
    light = linear(rgb) * cover[:, :, None]
    out = [np.asarray(texels, np.uint8)]
    while min(cover.shape) > 1:
        light, cover = ((a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]) / 4 for a in (light, cover))
        mean = stored(light / np.maximum(cover, 1e-9)[:, :, None]).reshape(-1, 3)
        t = 1 + nearest(mean, texel_rgb).reshape(cover.shape)
        out.append(np.where(cover >= 0.5, t, 0).astype(np.uint8))      # 0 is a hole, as in level 0
    return out


def chain(texture, texels, texel_rgb) -> bytes:
    return b"".join(v.tobytes() for v in levels(texture, texels, texel_rgb))


def offset(level: int, size) -> int:
    """Where a level starts, from the chain's start. size: (width, height)."""
    return sum(size[0] * size[1] >> 2 * i for i in range(level))


def k(near: float, focal: float, density: float, floor: bool = False) -> int:
    """The material's number: the chip takes level K - n, n the place of the leading one
    in a pixel's 24-bit depth. density: texels a world unit; focal: in pixels. floor: one
    level more, for surfaces seen at a flat angle. 0 means no mip-maps."""
    v = round(23.5 + math.log2(near * density / focal)) + floor
    return min(v, 31) if v >= 1 else 0


def level_at(z: float, k_: int, near: float, size) -> int:
    """What the chip will take at distance z: for looking at, and for tests."""
    d = min(int(near * (1 << 24) / z), (1 << 24) - 1)
    return max(0, min(k_ - (d.bit_length() - 1), int(math.log2(min(size))))) if k_ else 0
