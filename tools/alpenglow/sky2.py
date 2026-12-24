"""sky2.py - the sky in flat bands, as the ranges are flat facets: no dither, and
nothing that follows the tiles. The bands run level and swell up over the place
where the sun goes down and over the one where the moon comes up. A 2bpp tile
has three colours and the backdrop; the eight palettes are windows on the row of
bands that share their ends, so neighbours have the band they meet in in common."""
from __future__ import annotations

import numpy as np

import color as C
import sky as K

TOP, HORIZON = 40, 104                   # the first row that ever shows; where the ranges have closed
WEST, EAST = (768, 38, 135), (205, 9, 130)       # column, swell in rows, width: in the east so low that by day nobody sees an arch
N = 9                                    # level bands; then 3 of the sunset's own, 3 of the moonrise's
GLOW = 3
STAR = -1
# Colour 0 of a tile is a hole in EVERY palette: the backdrop shows. So it is one
# of the bands, the same for all, and a palette adds three.
BACKDROP = 2
WINDOWS = [(0, 1, STAR), (3, 4, STAR), (4, 5, 6), (6, 7, 8), (8, N, N + 1), (N, N + 1, N + 2), (8, N + 3, N + 4), (N + 3, N + 4, N + 5)]


def bands():
    """The band of every pixel (120, 1024)."""
    y, x = np.mgrid[0:K.H, 0:K.W].astype(float)
    d = lambda c: (x - c + 512) % 1024 - 512                     # noqa: E731
    w, e = (a * np.exp(-(d(c) / s) ** 2) for c, a, s in (WEST, EAST))
    s = np.maximum(y - TOP + w + e, 0)
    step = (HORIZON - TOP) / N
    low = np.minimum((s / step).astype(int), N - 1)
    up = np.clip(((s - (HORIZON - TOP)) / (step * 1.5)).astype(int), 0, GLOW - 1)
    return np.where(s < HORIZON - TOP, low, N + up + np.where(np.abs(d(EAST[0])) < 300, GLOW, 0))


def layer(lab, seen, budget):
    """-> tile patterns, by cell: pattern, flip, palette; palettes (8, 4, 9)."""
    seen = seen.copy()
    seen[:TOP // 8 * 8] = False
    star = K.stars(lab, seen)
    white = C.to_lab(np.array([[255, 255, 255]]))[0]
    b = bands()
    tone = np.zeros((N + 2 * GLOW, 9))
    for k in range(len(tone)):
        m = b == k
        m &= seen if (m & seen).sum() > 60 else True
        tone[k] = np.median(lab[m], 0) if m.any() else tone[k - 1]
    # night: the horizon pales, and most where the moon is; no step between the two
    dark, pale = tone[5, 6:9].copy(), C.to_lab(np.array([[112, 146, 200]]))[0] * C.WEIGHT[2]
    for k, f in [(6, .06), (7, .15), (8, .27), *zip(range(N, N + 3), (.31, .34, .37)), *zip(range(N + 3, N + 6), (.42, .60, .85))]:
        tone[k, 6:9] = dark + (pale - dark) * f
    tone[N + 2, :6] = tone[N + 1, :6]                            # the deepest valley under the sun is not darker than the glow
    tone[N + GLOW:, :6] = tone[N - 1, :6]                        # the moonrise's own bands are the horizon's until it is night
    P = np.array([[tone[BACKDROP]] + [tone[max(k, 0)] for k in w] for w in WINDOWS])
    for q, w in enumerate(WINDOWS):
        if STAR in w:
            P[q, 3] = P[q, 1]
            P[q, 3, 3:6] = P[q, 1, 3:6] * .7 + white * C.WEIGHT[1] * .3
            P[q, 3, 6:9] = white * C.WEIGHT[2]
    d = ((tone[:, None] - tone[None]) ** 2).sum(-1)
    bc, st, sl = K.cells(b), K.cells(star), K.cells(seen)
    ids = np.nonzero(sl.any(1))[0]
    idx, pal, off, stars = np.zeros((K.TH * K.TW, 64), np.int32), np.zeros(K.TH * K.TW, np.int32), 0, 0
    for c in ids:
        costs = [d[bc[c]][:, [BACKDROP] + [k for k in w if k != STAR]] for w in WINDOWS]
        tot = np.array([(v.min(1) * sl[c]).sum() for v in costs])
        q = int(np.argmin(tot + 1e-6 * np.arange(len(tot))))
        starry = st[c].any() and tot[:2].min() < 1e-6            # a star only where its palette has the bands too
        if starry:
            q = int(np.argmin(tot[:2]))
        idx[c], pal[c] = costs[q].argmin(1), q
        off += (costs[q].min(1) > 1e-9)[sl[c]].sum()
        if starry and STAR in WINDOWS[q]:
            idx[c][st[c]] = 3
            stars += st[c].sum()
    n0 = len(np.unique(idx[ids], axis=0))
    care = np.where((idx == 3).any(1) & (pal < 2), 30.0, 1.0) * np.isin(np.arange(len(idx)), ids)
    live, pick, flip, err = K.fold(idx, pal, P, budget, care)
    print(f"sky: {n0} -> {len(live)} tiles, {stars} stars, {off} pixels in a neighbouring band's colour, error {err:.4f}")
    return idx[live], pick, flip, pal, P
