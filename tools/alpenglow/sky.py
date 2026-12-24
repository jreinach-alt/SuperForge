#!/usr/bin/env python3
"""sky.py - the panorama: sky (BG3, 2bpp) and mountain ranges (BG2, 4bpp,
colour 0 clear), one full turn of 1024 x 120 px, right at every hour.

    sky.py RENDER_DIR OUT.npz

Moon, sun and the like are sprites between the two layers. Stars are pixels
of the sky whose colour is the sky's own until dusk.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

import color as C

W, H, TW, TH = 1024, 120, 128, 15
SKY_TILES, RANGE_TILES = 383, 319
SKY_PALS, STAR_PALS = 8, 2               # the last STAR_PALS hold a star entry
FLOOR_AT = 32                            # CGRAM: sky 0-31, floor 32-95, ranges 96-127
RANGE_PALS = (6, 7)


def cells(a):
    return a.reshape(TH, 8, TW, 8, *a.shape[2:]).swapaxes(1, 2).reshape(TH * TW, 64, *a.shape[2:])


def uncells(t):
    return t.reshape(TH, TW, 8, 8).swapaxes(1, 2).reshape(H, W)


THR = np.tile(C.BAYER, (2, 2)).ravel()


def fold(idx, pal_of, cols, budget, care=None, flips=True):
    """idx (n, 64) palette-relative; cols (npal, k, 9). Drops patterns, the
    cheapest first, until `budget` are left; every cell then points at the best
    survivor in any flip. Transparent pixels never move."""
    n = len(idx)
    F = [idx.reshape(-1, 8, 8)]
    if flips:
        F += [F[0][:, :, ::-1], F[0][:, ::-1], F[0][:, ::-1, ::-1]]
    F = np.stack(F, 1).reshape(n, -1, 64)                    # n, flips, 64
    nf = F.shape[1]
    want = np.stack([cols[p][i] for p, i in zip(pal_of, idx)])      # n, 64, 9
    E = np.empty((n, n * nf), np.float32)
    need = np.ones(n, bool) if care is None else care > 0
    clear = cols.shape[1] == 16                              # 4bpp: 0 is a hole
    for p in np.unique(pal_of):
        rows = np.nonzero(pal_of == p)[0]
        c = cols[p]
        # low-passed and exact colour both count: a dither may shift, a tone may not
        pat = c[F.reshape(-1, 64)].astype(np.float32)
        lo = pat.reshape(-1, 2, 4, 2, 4, 9).mean((2, 4)).reshape(len(pat), -1) * 4
        me = want[rows].astype(np.float32)
        ml = me.reshape(-1, 2, 4, 2, 4, 9).mean((2, 4)).reshape(len(me), -1) * 4
        for a, b, k in ((lo, ml, 1.0), (pat.reshape(len(pat), -1), me.reshape(len(me), -1), .22)):
            d = k * ((b * b).sum(1)[:, None] + (a * a).sum(1)[None] - 2 * b @ a.T)
            E[rows] = d if k == 1.0 else E[rows] + d
        if clear:
            z = (F.reshape(-1, 64) == 0).astype(np.float32)
            mz = (idx[rows] == 0).astype(np.float32)
            E[rows] += 4.0 * (mz.sum(1)[:, None] + z.sum(1)[None] - 2 * mz @ z.T)
    if care is not None:
        E *= care[:, None]
    E = E.reshape(n, n, nf)
    best = E.min(2)
    _, first = np.unique(idx, axis=0, return_index=True)
    alive = np.zeros(n, bool)
    alive[first] = True
    if clear:
        blank = np.nonzero((idx == 0).all(1))[0]
        keep = set(blank[:1])
    else:
        keep = set()
    while alive.sum() > budget:
        live = np.nonzero(alive)[0]
        b = best[:, live]
        o = np.argpartition(b, 1, axis=1)[:, :2]
        v = np.take_along_axis(b, o, 1)
        s = v[:, 0] > v[:, 1]
        o[s], v[s] = o[s][:, ::-1], v[s][:, ::-1]
        loss = np.bincount(o[:, 0], v[:, 1] - v[:, 0], minlength=len(live))
        for k in keep:
            loss[live == k] = 1e9
        drop = max(1, min(24, (alive.sum() - budget) // 4))
        alive[live[np.argsort(loss)[:drop]]] = False
    live = np.nonzero(alive)[0]
    e = E[:, live].reshape(n, -1)
    k = settle(e, F[live].reshape(-1, 64), pal_of, cols, want, clear, need)
    return live, k // nf, k % nf, np.sqrt(e[np.arange(n), k].mean())


def settle(e, pats, pal_of, cols, want, clear, need, best=40, lam=2.0, rounds=8):
    """Every cell's pattern again, now with its neighbours in mind: a step in
    tone at a tile's border costs unless the picture itself has it there."""
    n = len(e)
    c = np.argpartition(e, best, axis=1)[:, :best]
    px = np.stack([cols[p][pats[k]] for p, k in zip(pal_of, c)]).reshape(n, best, 8, 8, 9)
    hole = (pats[c].reshape(n, best, 8, 8) == 0) if clear else np.zeros((n, best, 8, 8), bool)
    w = want.reshape(TH, TW, 8, 8, 9)
    side = {"l": (np.s_[..., :, 0, :], np.s_[..., :, 0]), "r": (np.s_[..., :, 7, :], np.s_[..., :, 7]),
            "t": (np.s_[..., 0, :, :], np.s_[..., 0, :]), "b": (np.s_[..., 7, :, :], np.s_[..., 7, :])}
    ec = np.take_along_axis(e, c, 1)
    pick = ec.argmin(1).reshape(TH, TW)
    for _ in range(rounds):
        for col in (0, 1):
            for y in range(TH):
                for x in range((y + col) & 1, TW, 2):
                    i = y * TW + x
                    if not need[i]:
                        continue
                    cost = ec[i].copy()
                    for dy, dx, a, b in ((0, -1, "l", "r"), (0, 1, "r", "l"), (-1, 0, "t", "b"), (1, 0, "b", "t")):
                        yy, xx = y + dy, (x + dx) % TW
                        j = yy * TW + xx
                        if not 0 <= yy < TH or not need[j]:
                            continue
                        q = pick[yy, xx]
                        mine, his = px[i][side[a][0]], px[j, q][side[b][0]]
                        real = w[y, x][side[a][0]] - w[yy, xx][side[b][0]]
                        ok = ~(hole[i][side[a][1]] | hole[j, q][side[b][1]])
                        # the step's low half: four pairs of pixels, not eight specks
                        d = ((mine - his - real) * ok[..., None]).reshape(best, 4, 2, 9).mean(2)
                        cost += lam * 16 * (d ** 2).sum((1, 2))
                    pick[y, x] = cost.argmin()
    return c[np.arange(n), pick.ravel()]


def apply_flip(t, f):
    t = t.reshape(8, 8)
    return (t if f == 0 else t[:, ::-1] if f == 1 else t[::-1] if f == 2 else t[::-1, ::-1]).reshape(64)


def rebuild(idx, live, pick, flip):
    return np.stack([apply_flip(idx[live[p]], f) for p, f in zip(pick, flip)])


def stars(lab, seen):
    """Adds the stars; -> their mask. Whitest at night, a few at dusk already."""
    rng = np.random.default_rng(9)
    m = np.zeros((H, W), bool)
    n = 0
    while n < 150:
        x, y = rng.integers(2, W - 2), int(rng.integers(2, H - 34))
        if rng.random() > 1.15 - y / 96 or not seen[y - 1:y + 2, x - 1:x + 2].all() or m[max(0, y - 5):y + 6, max(0, x - 5):x + 6].any():
            continue
        m[y, x] = True
        n += 1
    return m


def fit_palettes(t, sl, ids, shared, white, seed):
    """Eight 2bpp palettes for the sky's tiles, all sharing colour 0. The last
    STAR_PALS spend one entry on a star, so they must be the high night sky's."""
    rng = np.random.default_rng(seed)
    pals = np.zeros((SKY_PALS, 4, 9), np.float32)
    mean = np.stack([t[i][sl[i]].mean(0) for i in ids])
    seeds = C.kmeans(mean, SKY_PALS, iters=20, seed=seed)
    asg = C.near(mean, seeds)[0]
    up = np.argsort(seeds[:, 6])[:STAR_PALS]                 # the darkest at night: high sky
    order = [p for p in range(SKY_PALS) if p not in up] + list(up)
    asg = np.array([order.index(a) for a in asg])
    usable = [slice(0, 3) if p >= SKY_PALS - STAR_PALS else slice(0, 4) for p in range(SKY_PALS)]
    for it in range(12):
        for p in range(SKY_PALS):
            m = np.nonzero(asg == p)[0]
            if not len(m):
                m = np.array([rng.integers(len(ids))])
            q = np.concatenate([t[ids[i]][sl[ids[i]]] for i in m])
            q = q[rng.choice(len(q), min(len(q), 5000), replace=False)]
            free = usable[p].stop - 1
            pals[p, 0] = shared
            pals[p, 1:1 + free] = C.kmeans(q, 1 + free, iters=8, fixed=shared[None], seed=it + 1)[1:]
            if free == 2:
                s = pals[p, 1].copy()                        # by day the star is sky
                s[6:9] = white * C.WEIGHT[2] * .93
                s[3:6] = s[3:6] + (white * C.WEIGHT[1] - s[3:6]) * .30
                pals[p, 3] = s
        cost = np.empty((len(ids), SKY_PALS))
        for p in range(SKY_PALS):
            use = pals[p, usable[p]]
            # error against the best mix of two entries: what a dither can reach
            mix = np.concatenate([use] + [((use[i] + use[j]) / 2)[None] for i in range(len(use)) for j in range(i)
                                          if ((use[i] - use[j]) ** 2).sum() < SPAN ** 2])
            _, d = C.near(t[ids].reshape(-1, 9), mix)
            cost[:, p] = (d.reshape(-1, 64) * sl[ids]).sum(1)
        asg = cost.argmin(1)
    return pals, asg, cost, usable, cost.min(1).sum()


SPAN = .17


def sky_layer(lab, seen):
    star = stars(lab, seen)
    t, sl, st = cells(lab), cells(seen), cells(star)
    need = sl.any(1)
    ids = np.nonzero(need)[0]
    white = C.to_lab(np.array([[255, 255, 255]]))[0]
    shared = np.median(lab[seen], 0)
    pals, asg, cost, usable, total = min((fit_palettes(t, sl, ids, shared, white, k) for k in range(1, 9)), key=lambda r: r[4])
    # a star lives where a star palette fits the sky; elsewhere it is left out
    sp = cost[:, -STAR_PALS:]
    fits = sp.min(1) < 1.6 * cost.min(1) + .05
    has = st[ids].any(1)
    asg = np.where(has & fits, SKY_PALS - STAR_PALS + sp.argmin(1), asg)
    st[ids[has & ~fits]] = False
    idx = np.zeros((TH * TW, 64), np.int32)
    pal_of = np.zeros(TH * TW, np.int32)
    for p in range(SKY_PALS):
        m = ids[asg == p]
        if len(m):
            idx[m] = C.dither(t[m].reshape(-1, 9), pals[p, usable[p]], np.tile(THR, len(m)), SPAN).reshape(-1, 64)
            pal_of[m] = p
    idx[st] = 3
    care = np.where(st.any(1), 30.0, 1.0) * need
    live, pick, flip, err = fold(idx, pal_of, pals, SKY_TILES, care)
    print(f"sky: {len(np.unique(idx, axis=0))} -> {len(live)} tiles, {SKY_PALS} palettes, {int(st.sum())} stars, "
          f"palette cost {total:.2f}, error {err:.4f}")
    return idx[live], pick, flip, pal_of, pals


def range_layer(lab, solid):
    t, sl = cells(lab), cells(solid)
    need = np.nonzero(sl.any(1))[0]
    mean = np.stack([t[i][sl[i]].mean(0) for i in need])
    asg = C.near(mean, C.kmeans(mean, len(RANGE_PALS), iters=20))[0]
    pals = np.zeros((len(RANGE_PALS), 16, 9), np.float32)
    rng = np.random.default_rng(3)
    for _ in range(8):
        for p in range(len(RANGE_PALS)):
            q = np.concatenate([t[i][sl[i]] for i in need[asg == p]])
            pals[p, 1:] = C.kmeans(q[rng.choice(len(q), min(len(q), 12000), replace=False)], 15, iters=10)
        cost = np.stack([(C.near(t[need].reshape(-1, 9), pals[p, 1:])[1].reshape(-1, 64) * sl[need]).sum(1) for p in range(len(RANGE_PALS))], 1)
        asg = cost.argmin(1)
    idx = np.zeros((TH * TW, 64), np.int32)
    pal_of = np.zeros(TH * TW, np.int32)
    for p in range(len(RANGE_PALS)):
        m = need[asg == p]
        idx[m] = 1 + C.dither(t[m].reshape(-1, 9), pals[p, 1:], np.tile(THR, len(m)), .10).reshape(-1, 64)
        pal_of[m] = p
    idx[~sl] = 0
    live, pick, flip, err = fold(idx, pal_of, pals, RANGE_TILES)
    print(f"ranges: {len(np.unique(idx, axis=0))} -> {len(live)} tiles, error {err:.4f}")
    return idx[live], pick, flip, pal_of, pals


def main():
    src, out = map(Path, sys.argv[1:3])
    sky = C.joint([np.asarray(Image.open(src / f"sky_{t}.png").convert("RGB")) for t in C.HOURS])
    rg = [np.asarray(Image.open(src / f"ranges_{t}.png")) for t in C.HOURS]
    solid = rg[0][..., 3] > 127
    ran = C.joint([a[..., :3] for a in rg])
    st, sp, sf, sq, spal = sky_layer(sky, ~solid)
    rt, rp, rf, rq, rpal = range_layer(ran, solid)
    pal = np.zeros((3, 128, 3), np.uint8)
    for p in range(SKY_PALS):
        pal[:, p * 4:p * 4 + 4] = C.unjoint(spal[p])
    for i, p in enumerate(RANGE_PALS):
        pal[:, p * 16 + 1:p * 16 + 16] = C.unjoint(rpal[i, 1:])
    sidx = rebuild(st, np.arange(len(st)), sp, sf)
    ridx = rebuild(rt, np.arange(len(rt)), rp, rf)
    spic = uncells(np.where(sidx > 0, sidx + sq[:, None] * 4, 0))
    rpic = uncells(np.where(ridx > 0, ridx + np.array(RANGE_PALS)[rq][:, None] * 16, 0))
    np.savez_compressed(out, sky=spic.astype(np.uint8), ranges=rpic.astype(np.uint8), pal=pal, floor_at=FLOOR_AT,
                        sky_tiles=st.astype(np.uint8), sky_cell=np.stack([sp, sf, sq], 1), range_tiles=rt.astype(np.uint8),
                        range_cell=np.stack([rp, rf, np.array(RANGE_PALS)[rq]], 1))
    for i, h in enumerate(C.HOURS):
        im = pal[i][spic]
        im[rpic > 0] = pal[i][rpic[rpic > 0]]
        Image.fromarray(im).save(out.with_name(f"pano_{h}.png"))


if __name__ == "__main__":
    main()
