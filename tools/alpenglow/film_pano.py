#!/usr/bin/env python3
"""film_pano.py - what stands behind the view's end, all round, for the film.   film_pano.py ART_DIR RENDER_DIR

Column = compass x 1,024 / 360. The way turns from the sun to the moon, so each part is seen in
its own hour: the open sea in the west, the coast's hills, then the snow
peaks from north to east. Drawn in inks: an ink is a colour by the hour and how much of the haze
of that moment is in it. The land's foot is the haze itself, and so is the floor's first line."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import color as C
import sky as K
import sky2 as K2

LATE = 2                                # lines the floor begins later than its matrix: the panorama's foot stands there
HORIZON = K.H - (88 + LATE - 57)        # the row the eye's own height is on
ROWS = 8
# golden, dusk, night; and the haze in it
WEST = dict(sea1=((255, 214, 150), (232, 150, 128), (60, 80, 130), .0), sea2=((240, 190, 146), (200, 124, 134), (48, 68, 120), .22), sea3=((214, 164, 146), (160, 102, 144), (38, 58, 110), .52),
            sea4=((180, 140, 152), (124, 86, 148), (30, 50, 102), .78), sea5=((150, 124, 160), (104, 78, 150), (26, 44, 96), .92), spark=((255, 246, 206), (255, 220, 160), (150, 176, 220), .0),
            spark2=((255, 226, 168), (250, 184, 140), (110, 140, 196), .15), capel=((206, 146, 124), (160, 100, 132), (46, 60, 112), .45), caped=((160, 116, 126), (118, 78, 128), (34, 46, 96), .45),
            mist=((160, 128, 156), (104, 82, 152), (30, 48, 100), .97), haze=((0, 0, 0),) * 3 + (1.0,))
EAST = dict(farl=((214, 160, 138), (188, 130, 158), (74, 102, 160), .30), fard=((160, 122, 136), (118, 86, 146), (46, 68, 124), .30), farm=((186, 140, 138), (150, 106, 152), (60, 84, 142), .30),
            nearl=((190, 130, 116), (168, 108, 146), (60, 88, 148), .18), neard=((128, 94, 120), (86, 64, 128), (28, 44, 98), .18), nearm=((158, 112, 120), (124, 84, 138), (44, 66, 122), .18),
            snowl=((255, 226, 186), (244, 176, 172), (196, 214, 242), .10), snowd=((196, 160, 170), (152, 116, 172), (104, 136, 194), .12), snowf=((250, 214, 186), (222, 158, 172), (150, 176, 218), .30),
            hill=((176, 124, 116), (128, 86, 130), (40, 58, 108), .45), hilld=((146, 106, 118), (104, 72, 126), (30, 46, 94), .45),
            mist1=((150, 112, 126), (112, 80, 136), (36, 54, 106), .55), mist2=((176, 128, 126), (124, 88, 136), (42, 60, 112), .84), haze=((0, 0, 0),) * 3 + (1.0,))
INKS = [dict(WEST), dict(EAST)]


# the last sun on the snow, and on the lower ranges; what is in shade goes blue meanwhile
FIRE = dict(snowl=(255, 158, 84), snowf=(255, 120, 78), farl=(244, 104, 80), nearl=(206, 84, 88), farm=(196, 84, 98), nearm=(150, 66, 98), snowd=(150, 88, 140), fard=(98, 66, 128), neard=(70, 50, 112))


def ink_colours(t, haze, fire=0.0):
    """(2, 16, 3): the two palettes at an hour under a haze; fire: how much of the alpenglow is on the peaks."""
    i, f = min(int(t), 1), min(t, 2) - min(int(t), 1)
    out = np.zeros((2, 16, 3))
    for p, inks in enumerate(INKS):
        for k, v in enumerate(inks.values(), 1):
            c = np.array(v[i], float) * (1 - f) + np.array(v[i + 1], float) * f
            out[p, k] = c * (1 - v[3]) + np.array(haze, float) * v[3]
            name = list(inks)[k - 1]
            if p and fire and name in FIRE:
                out[p, k] = out[p, k] * (1 - fire) + np.array(FIRE[name], float) * fire
    return C.snap(out)


def draw():
    """-> index picture (120, 1024) of 16 x palette + ink; 0 = the sky."""
    im = Image.new("P", (3 * 1024, K.H), 0)                      # three turns, so that everything closes
    dr = ImageDraw.Draw(im)
    ix = {(p, n): p * 16 + k for p, inks in enumerate(INKS) for k, n in enumerate(inks, 1)}
    col = lambda deg: deg * 1024 / 360      # noqa: E731
    E, base = lambda n: ix[1, n], K.H

    def ridge(seed, a, b, lo, hi, step, inks, snow=None, line=.5, foot=base, rise=None):
        g = np.random.default_rng(seed)
        x, ps = col(a), []
        while x < col(b):
            f = 1.0 if rise is None else float(np.interp(x, [col(q[0]) for q in rise], [q[1] for q in rise]))
            ps.append((x, foot - max(3.0, g.uniform(lo, hi) * f), g.uniform(.95, 1.4)))
            x += step * g.uniform(.7, 1.15)
        li, da, mi = (E(n) for n in inks)
        for px, py, w in sorted(ps, key=lambda p: p[1]):
            w = w * (foot - py) + 5
            k = px + g.uniform(-.2, .24) * w
            west = [(px, py), (k, foot), (px - w, foot)]
            m = px + g.uniform(.25, .5) * w
            j = g.uniform(.3, .5)
            for turn in (0, 1024, 2048):
                s = lambda q: [(u + turn, v) for u, v in q]      # noqa: E731
                dr.polygon(s(west), fill=li)
                dr.polygon(s([(px, py), (k, foot), (px + w, foot)]), fill=da)
                dr.polygon(s([(px + (k - px) * j, py + (foot - py) * j), (k, foot), (m, foot)]), fill=mi)
                if snow and foot - py > 22:
                    q = line
                    y, kx = py + (foot - py) * q, px + (k - px) * q
                    dr.polygon(s([(px, py), (px - w * q, y), (px - w * q * .55, y - 4), (kx, y + 3)]), fill=E(snow[0]))
                    dr.polygon(s([(px, py), (kx, y + 3), (px + w * q * .5, y - 4), (px + w * q, y)]), fill=E(snow[1]))
    # ---- from north to east, and thinning out to the west
    up = [(296, 0.0), (308, .3), (322, .9), (338, .85), (350, 1.0), (520, 1.0)]
    ridge(12, 306, 520, 46, 62, 62, ("farl", "fard", "farm"), ("snowf", "snowd"), .52, rise=up)
    ridge(27, 322, 516, 24, 50, 74, ("nearl", "neard", "nearm"), ("snowl", "snowd"), .38, rise=up)
    ridge(6, 291, 520, 9, 17, 34, ("hill", "hilld", "mist1"), rise=[(290, .5), (306, 1), (520, 1)])
    a = np.asarray(im).copy()
    a = np.where(a[:, 1024:2048] > 0, a[:, 1024:2048], np.where(a[:, :1024] > 0, a[:, :1024], a[:, 2048:]))
    # ---- the west: water from the horizon down
    x = np.arange(1024)
    deg = x * 360 / 1024
    water = (deg > 196) & (deg < 345)
    n = base - HORIZON
    for r in range(HORIZON, base):
        q = (r - HORIZON) / (n - 1)
        k = "sea1" if q < .07 else "sea2" if q < .17 else "sea3" if q < .3 else "sea4" if q < .5 else "sea5" if q < .76 else "mist" if q < .93 else "haze"
        free = water & (a[r] == 0)
        a[r, free] = ix[0, k]
    # (the sun's path on it is the chip's: scene_ref.path)
    # a low cape in the south-west
    cape = 6 + 3 * np.sin(x / 17) + 2.5 * np.sin(x / 7.3) - np.abs(deg - 212) * .75
    for i in np.nonzero(cape > .5)[0]:
        t = int(round(cape[i]))
        a[HORIZON + 2 - t:HORIZON + 2, i] = ix[0, "capel" if (i // 9) % 2 else "caped"]
    # ---- the land's foot: mist, more of it, the haze
    land = a >= 17
    for r, k in ((base - 9, "mist1"), (base - 6, "mist2"), (base - 2, "haze")):
        rows = slice(r, base)
        a[rows][land[rows] | (a[rows] == 0)] = ix[1, k]
    a[base - 2:][a[base - 2:] < 16] = ix[0, "haze"]
    a[:base - 8 * ROWS] = 0
    # a tile has one palette: where the coast's hills stand in water, the land's
    c = K.cells(a)
    both = ((c >= 17).any(1)) & (((c > 0) & (c < 16)).any(1))
    lut = np.arange(33)
    for k, to in dict(sea1="snowf", sea2="farl", sea3="farl", sea4="farm", sea5="fard", spark="snowl", spark2="snowf", capel="hill", caped="hilld", mist="mist2", haze="haze").items():
        lut[ix[0, k]] = ix[1, to]
    c[both] = lut[c[both]]
    return K.uncells(c), c


def main():
    art, src = map(Path, sys.argv[1:3])
    lab = C.joint([np.asarray(Image.open(src / f"sky_{t}.png").convert("RGB")) for t in C.HOURS])
    K2.TOP, K2.HORIZON, K.SKY_TILES = 30, HORIZON + 1, 383
    st, sp, sf, sq, spal = K2.layer(lab, np.ones((K.H, K.W), bool), K.SKY_TILES)
    pal = np.zeros((3, 32, 3), np.uint8)
    for p in range(K.SKY_PALS):
        pal[:, p * 4:p * 4 + 4] = C.unjoint(spal[p])
    pic, c = draw()
    need = c.reshape(K.TH, K.TW, 64)[-ROWS:]
    p_of = (need >= 17).any(2).astype(int)
    np.savez_compressed(art / "film_pano.npz", sky_pal=pal, sky_tiles=st.astype(np.uint8), sky_cell=np.stack([sp, sf, sq], 1),
                        range_tiles=np.where(need > 0, need - 16 * p_of[..., None], 0).astype(np.uint8), range_pal=(6 + p_of).astype(np.uint8), picture=pic.astype(np.uint8),
                        sky=K.uncells(K.rebuild(st, np.arange(len(st)), sp, sf) + sq[:, None] * 4).astype(np.uint8))


if __name__ == "__main__":
    main()
