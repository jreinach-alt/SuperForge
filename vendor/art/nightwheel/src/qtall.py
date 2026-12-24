#!/usr/bin/env python3
"""quantize_joint.py - one set of tiles that is right at several times of day.

The title's evening is a palette change only: the tiles and maps never move,
the CGRAM words do. So the picture is quantised JOINTLY: a pixel is not a
colour but the list of colours it has at each time of day, a palette entry is
such a list too, and distances run over the whole list (Oklab, root mean
square over the times). A pixel that is red at sunset and red at night and
one that is red at sunset and black at night therefore never share an entry.

Two layers, so that the sky's things (sun, moon, stars, the train) can pass
between them: the foreground (BG1, colour 0 clear where the sky shows) and
the sky (BG2). The method is quantize.py's: a master list, an ordered 4x4
dither, 15-entry subsets per tile, and the fold to the tile budget.
"""
from __future__ import annotations

import numpy as np

import quantize as Q


def joint(times, weights):
    """[(224,256,3) uint8] -> (224,256,3T) with rms-over-times distances."""
    w = np.sqrt(np.asarray(weights, float) / np.sum(weights))
    return np.concatenate([Q.to_lab(t) * k for t, k in zip(times, w)], axis=-1)


def unjoint(v, weights):
    """(...,3T) -> [(...,3) RGB555-snapped uint8] per time."""
    w = np.sqrt(np.asarray(weights, float) / np.sum(weights))
    return [Q.snap555(Q.from_lab(v[..., 3 * i:3 * i + 3] / k)) for i, k in enumerate(w)]


def tiles_of(a):
    h, w = a.shape[:2]
    return a.reshape(h // 8, 8, w // 8, 8, *a.shape[2:]).swapaxes(1, 2).reshape(-1, 64, *a.shape[2:])


def untile(t):
    return t.reshape(-1, 32, 8, 8).swapaxes(1, 2).reshape(-1, 256)


def layer(times, weights, solid, slots, master, max_tiles, fixed=None, pin=None, pin_cols=(), flat=None,
          dither_span=0.085, edge_limit=0.05, rounds=30, keep=0, grain=None, log=print):
    """times: the picture at each time; solid: bool mask, the pixels this
    layer draws (the rest is colour 0 where the layer is a foreground, or
    don't-care where something in front hides it). slots: palette numbers.
    fixed: {slot: [rgb]} entries at positions 1.. that never change with time.
    grain: how far apart two entries of a palette may be and still be dithered
    (wider hides a step, and leaves lone specks of a far colour).
    keep: entries left black at the end of every palette, for the caller.
    Returns idx (224,256) and pal (T,128,3)."""
    fixed = fixed or {}
    T = len(times)
    lab = joint(times, weights)
    pin = np.zeros(solid.shape, bool) if pin is None else pin
    flat = np.zeros(solid.shape, bool) if flat is None else flat
    fx = []
    for c in [c for s in slots for c in fixed.get(s, [])] + list(pin_cols):
        if tuple(c) not in fx:
            fx.append(tuple(c))
    fxl = joint([np.array([fx], np.uint8)] * T, weights)[0] if fx else np.zeros((0, 3 * T))
    pts = lab[solid & ~pin][::3]
    free = Q.kmeans(pts, np.ones(len(pts)), master - len(fx), fixed=fxl if len(fx) else None, iters=25) \
        if len(fx) == 0 else kmeans_fixed(pts, master - len(fx), fxl)
    m_lab = np.concatenate([fxl, free])
    m_lab = joint([c[None] for c in unjoint(m_lab, weights)], weights)[0]
    M = len(m_lab)
    midx = Q.dither_to(lab, m_lab, pin | flat, dither_span, 1.0, edge_limit)
    for i, c in enumerate(fx):
        midx[pin & (Q.snap555(times[0]) == Q.snap555(np.array(c))).all(-1)] = i
    D = ((m_lab[:, None] - m_lab[None]) ** 2).sum(-1)
    tl, sl, pl = tiles_of(midx), tiles_of(solid), tiles_of(pin)
    nt = len(tl)
    hist = np.stack([((tl == m) & sl).sum(1) + 400.0 * ((tl == m) & sl & pl).sum(1) for m in range(M)], 1)
    used = hist.sum(1) > 0
    start = {s: [fx.index(tuple(c)) for c in fixed.get(s, [])] for s in slots}
    mean = hist @ m_lab / np.maximum(hist.sum(1, keepdims=True), 1)
    seeds = Q.kmeans(mean[used], np.ones(used.sum()), len(slots))
    assign = ((mean[:, None] - seeds[None]) ** 2).sum(-1).argmin(1)
    best = None
    for _ in range(rounds):
        subs = [Q.choose_subset(hist[assign == j].sum(0), D, start[s], 15 - keep) for j, s in enumerate(slots)]
        c = hist @ np.stack([D[:, S].min(1) if S else np.full(M, 9.0) for S in subs], 1)
        tot = c[np.arange(nt), assign].sum()
        if best is None or tot < best[0] - 1e-9:
            best = (tot, subs)
        new = c.argmin(1)
        for j in range(len(slots)):
            if not (new == j).any():
                new[int(c.min(1).argmax())] = j
        if (new == assign).all():
            break
        assign = new
    subs = best[1]
    assign = (hist @ np.stack([D[:, S].min(1) for S in subs], 1)).argmin(1)
    pal = np.zeros((T, 128, 3), np.uint8)
    palv = np.zeros((128, 3 * T))
    out = np.zeros((nt, 64), np.int64)
    lt = tiles_of(lab)
    for j, s in enumerate(slots):
        S = subs[j]
        palv[s * 16 + 1:s * 16 + 1 + len(S)] = m_lab[S]
        for i, c in enumerate(unjoint(m_lab[S], weights)):
            pal[i, s * 16 + 1:s * 16 + 1 + len(S)] = c
    # each tile again, dithered straight into the palette it got (the edges are
    # the whole picture's: a tile's own border is not an edge)
    lum = np.stack([lab[..., 3 * i] for i in range(T)], -1)
    g = np.maximum(np.abs(np.diff(lum, axis=0, prepend=lum[:1])).max(-1), np.abs(np.diff(lum, axis=1, prepend=lum[:, :1])).max(-1))
    g = np.maximum(g, np.maximum(np.roll(g, -1, 0), np.roll(g, -1, 1)))
    hard = tiles_of((g > edge_limit) | pin | flat)
    thr = tiles_of(np.tile(Q.BAYER4, (solid.shape[0] // 4, 64)))
    for j, s in enumerate(slots):
        sel = np.nonzero(assign == j)[0]
        out[sel] = s * 16 + 1 + mix_into(lt[sel].reshape(-1, 3 * T), m_lab[subs[j]], thr[sel].ravel(), hard[sel].ravel(),
                                         grain or dither_span * 2.2).reshape(-1, 64)
    for i, c in enumerate(fx):                                      # pinned pixels, exact
        for j, s in enumerate(slots):
            if i in subs[j]:
                m = (tl == i) & pl & (assign == j)[:, None]
                out[m] = s * 16 + 1 + subs[j].index(i)
    out[~sl] = 0
    n0 = count(out, sl)
    out = fold(out, sl, assign, slots, palv, max_tiles, pl, log)
    err = np.sqrt(((palv[out] - lt) ** 2).sum(-1))[sl].mean()
    log(f"    {len(slots)} palettes, master {M}, tiles {n0} -> {count(out, sl)} (budget {max_tiles}), mean error {err:.4f}")
    return untile(out), pal, untile(sl)


def mix_into(px, P, thr, hard, span):
    """each pixel to its nearest entry, or by the ordered pattern to that
    entry's best partner within `span` (never on a hard edge)."""
    out = np.zeros(len(px), np.int64)
    seg = P[None] - P[:, None]                                      # (from, to, D)
    seg2 = (seg ** 2).sum(-1)
    for part in np.array_split(np.arange(len(px)), max(1, len(px) // 4000)):
        x = px[part]
        d = ((x[:, None] - P[None]) ** 2).sum(-1)
        c1 = d.argmin(1)
        ar = np.arange(len(x))
        pr = np.clip(((x[:, None] - P[c1][:, None]) * seg[c1]).sum(-1) / np.maximum(seg2[c1], 1e-12), 0, 0.5)
        e = ((x[:, None] - (P[c1][:, None] + pr[..., None] * seg[c1])) ** 2).sum(-1)
        e = e + 0.06 * pr * (1 - pr) * seg2[c1]                     # a wide pair must earn its grain
        e = np.where(seg2[c1] > span ** 2, np.inf, e)
        e[ar, c1] = d[ar, c1]
        c2 = e.argmin(1)
        out[part] = np.where((thr[part] < pr[ar, c2]) & ~hard[part], c2, c1)
    return out


def kmeans_fixed(pts, k, fxl):
    d = ((pts[:, None] - fxl[None]) ** 2).sum(-1).min(1)
    cen = []
    for _ in range(k):
        i = int(d.argmax())
        cen.append(pts[i])
        d = np.minimum(d, ((pts - pts[i]) ** 2).sum(-1))
    cen = np.array(cen)
    for _ in range(25):
        a = np.concatenate([fxl, cen])
        lab = np.concatenate([((c[:, None] - a[None]) ** 2).sum(-1).argmin(1) for c in np.array_split(pts, 8)])
        for j in range(k):
            m = lab == len(fxl) + j
            if m.any():
                cen[j] = pts[m].mean(0)
    return cen


def keys(t):
    a = (t & 15).astype(np.uint8).reshape(8, 8)
    return [a.tobytes(), a[:, ::-1].tobytes(), a[::-1].tobytes(), a[::-1, ::-1].tobytes()]


def count(out, sl):
    seen = set()
    for t in out:
        if not any(k in seen for k in keys(t)):
            seen.add(keys(t)[0])
    return len(seen)


def fold(out, sl, assign, slots, palv, budget, pl, log):
    """drop the cheapest single tiles until the budget holds: a tile takes
    another tile's pattern (any flip) under its own palette."""
    n = count(out, sl)
    if n <= budget:
        return out
    pats, own = {}, np.zeros(len(out), int)
    plist = []
    for i, t in enumerate(out):
        k = keys(t)
        h = next((pats[x] for x in k if x in pats), None)
        if h is None:
            h = pats[k[0]] = len(plist)
            plist.append((t & 15).reshape(8, 8))
        own[i] = h
    P = np.array(plist)
    F = np.stack([P, P[:, :, ::-1], P[:, ::-1], P[:, ::-1, ::-1]], 1).reshape(-1, 64)
    uses = np.bincount(own, minlength=len(P))
    cand = []
    for i in range(len(out)):
        if uses[own[i]] != 1 or pl[i].any() or not sl[i].any():
            continue
        lut = palv[slots[assign[i]] * 16:slots[assign[i]] * 16 + 16]
        me = lut[out[i] & 15]
        clear = (F == 0) != (~sl[i])[None]                          # the outline may not move
        e = ((lut[F] - me[None]) ** 2).sum(-1).sum(-1) + 1e3 * clear.any(1)
        used = (F.max(1) > 0)
        e[~used] = np.inf
        e[own[i] * 4:own[i] * 4 + 4] = np.inf
        cand.append((e, i))
    alive = np.ones(len(P), bool)
    locked = np.zeros(len(P), bool)
    E = np.array([c[0] for c in cand])
    who = np.array([c[1] for c in cand])
    while n > budget:
        flat = int(E.argmin())
        r, f = divmod(flat, E.shape[1])
        if E[r, f] > 900:
            log(f"    cannot fold below {n}")
            break
        i, b = who[r], f // 4
        a = own[i]
        out[i] = np.where(F[f] == 0, 0, slots[assign[i]] * 16 + F[f])
        alive[a] = False
        locked[b] = True
        E[r] = np.inf
        E[:, a * 4:a * 4 + 4] = np.inf
        if (own[who] == b).any():
            E[np.nonzero(own[who] == b)[0]] = np.inf
        n -= 1
    return out
