"""color.py - Oklab, joint colours (one entry = its colour at every hour), k-means."""
from __future__ import annotations

import numpy as np

HOURS = ("golden", "dusk", "night")
WEIGHT = np.array([1.0, 1.1, 1.25])       # night is dark: its errors need the help
M1 = np.array([[.4122214708, .5363325363, .0514459929], [.2119034982, .6806995451, .1073969566],
               [.0883024619, .2817188376, .6299787005]])
M2 = np.array([[.2104542553, .7936177850, -.0040720468], [1.9779984951, -2.4285922050, .4505937099],
               [.0259040371, .7827717662, -.8086757660]])
I1, I2 = np.linalg.inv(M1), np.linalg.inv(M2)


def to_lab(rgb):
    c = np.asarray(rgb, np.float64) / 255
    c = np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    return np.cbrt(c @ M1.T) @ M2.T


def from_lab(lab):
    c = np.clip(((np.asarray(lab) @ I2.T) ** 3) @ I1.T, 0, 1)
    c = np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)
    return np.clip(np.round(c * 255), 0, 255).astype(np.uint8)


def snap(rgb):
    """To the 5-bit colours the PPU has, shown as 8 bits."""
    q = np.clip(np.round(np.asarray(rgb, float) / 255 * 31), 0, 31).astype(int)
    return ((q << 3) | (q >> 2)).astype(np.uint8)


def words(rgb):
    q = np.asarray(rgb).astype(int) >> 3
    return (q[..., 0] | q[..., 1] << 5 | q[..., 2] << 10).astype("<u2")


def joint(times):
    return np.concatenate([to_lab(t) * w for t, w in zip(times, WEIGHT)], -1).astype(np.float32)


def unjoint(v):
    """(n, 9) -> (hours, n, 3) snapped 8-bit colours."""
    return np.stack([snap(from_lab(v[..., 3 * i:3 * i + 3] / w)) for i, w in enumerate(WEIGHT)])


def near(x, c, chunk=20000):
    """Index of the nearest row of c for each row of x, and its squared distance."""
    out, dist = np.empty(len(x), np.int32), np.empty(len(x), np.float32)
    cc = (c * c).sum(1)
    for i in range(0, len(x), chunk):
        p = x[i:i + chunk]
        d = cc[None] - 2 * p @ c.T
        k = d.argmin(1)
        out[i:i + chunk], dist[i:i + chunk] = k, d[np.arange(len(p)), k] + (p * p).sum(1)
    return out, np.maximum(dist, 0)


def kmeans(x, k, w=None, iters=20, seed=1, fixed=None):
    """Weighted k-means, seeded by spread. `fixed` rows stay as they are."""
    rng = np.random.default_rng(seed)
    w = np.ones(len(x), np.float32) if w is None else w.astype(np.float32)
    nf = 0 if fixed is None else len(fixed)
    cen = list(fixed) if nf else [x[rng.choice(len(x), p=w / w.sum())]]
    d = near(x, np.array(cen))[1]
    while len(cen) < k:
        p = d * w
        i = rng.choice(len(x), p=p / p.sum())
        cen.append(x[i])
        d = np.minimum(d, ((x - x[i]) ** 2).sum(1))
    cen = np.array(cen, np.float32)
    for _ in range(iters):
        a, d = near(x, cen)
        for j in range(nf, k):
            m = a == j
            if m.any():
                cen[j] = np.average(x[m], axis=0, weights=w[m])
            else:
                cen[j] = x[int((d * w).argmax())]
    return cen


BAYER = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) + .5) / 16


def dither(x, pal, thr, span):
    """x (n, D) to indices of pal, mixing with the best second entry within
    `span` by the ordered threshold; span 0 = nearest only."""
    a, _ = near(x, pal)
    if span <= 0:
        return a
    out = a.copy()
    seg = pal[None] - pal[:, None]
    s2 = (seg ** 2).sum(-1)
    for j in range(len(pal)):
        idx = np.nonzero(a == j)[0]
        cand = np.nonzero((s2[j] < span ** 2) & (s2[j] > 0))[0]
        if not len(idx) or not len(cand):
            continue
        r = x[idx] - pal[j]
        t = np.clip(r @ seg[j, cand].T / s2[j, cand], 0, .5)
        e = (r ** 2).sum(1)[:, None] - 2 * t * (r @ seg[j, cand].T) + t * t * s2[j, cand] + .10 * t * (1 - t) * s2[j, cand]
        b = e.argmin(1)
        n = np.arange(len(idx))
        out[idx] = np.where(thr[idx] < t[n, b], cand[b], j)
    return out


def mix(pals, t):
    i = min(int(t), 1)
    a, b = to_lab(pals[i]), to_lab(pals[i + 1])
    return snap(from_lab(a + (b - a) * (t - i)))
