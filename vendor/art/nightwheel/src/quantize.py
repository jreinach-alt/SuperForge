#!/usr/bin/env python3
"""quantize.py — SUPERFORGE GT interface: a 256x224 RGB picture to SNES Mode 1
BG art — eight 16-colour palettes, ONE palette per 8x8 tile.

This is the art-side half of the pipeline (tools/fgt/ui_convert.py is the
build-side half and only packs what this writes). The method:

  1. work in Oklab, where distances look like differences;
  2. reduce the whole picture to a MASTER palette (weighted k-means, the
     pinned colours included) and map every pixel to it with an ORDERED 4x4
     dither between the nearest colour and its best close partner — only
     between colours that are near each other, and not across hard edges or
     on pinned (logo) pixels. The 4-pixel pattern period divides the tile
     size, so flat areas repeat tile-for-tile and deduplicate;
  3. make each of the eight palettes a 15-colour SUBSET of the master:
     cluster the 28x32 tiles (k-means on mean colour), then alternate
        a. per group: grow its subset greedily, always adding the master
           colour that most reduces the group's remap error,
        b. per tile: move to the palette that loses it the least,
     until it settles. Because every palette draws on the one master, two
     neighbouring tiles in different palettes still show the same colours —
     smooth areas do not break up into visible 8x8 blocks;
  4. if the picture still has more unique tiles than its budget, fold the
     most similar single-use tiles together until it fits.

Output: an 8-bit indexed PNG whose pixel value is palette * 16 + colour and
whose palette's first 128 entries are the eight palettes — exactly what the
converter reads. Deterministic (no randomness anywhere).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float64)
BAYER4 = (BAYER4 + 0.5) / 16.0


def snap555(rgb):
    v = (np.asarray(rgb, dtype=np.int64) * 31 + 127) // 255
    return ((v << 3) | (v >> 2)).astype(np.uint8)


def to_lab(rgb):
    """sRGB uint8 (...,3) -> Oklab float64 (...,3)."""
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    l = 0.4122214708 * lin[..., 0] + 0.5363325363 * lin[..., 1] + 0.0514459929 * lin[..., 2]
    m = 0.2119034982 * lin[..., 0] + 0.6806995451 * lin[..., 1] + 0.1073969566 * lin[..., 2]
    s = 0.0883024619 * lin[..., 0] + 0.2817188376 * lin[..., 1] + 0.6299787005 * lin[..., 2]
    l, m, s = np.cbrt(l), np.cbrt(m), np.cbrt(s)
    return np.stack([0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
                     1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
                     0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s], axis=-1)


def from_lab(lab):
    lab = np.asarray(lab, dtype=np.float64)
    l = lab[..., 0] + 0.3963377774 * lab[..., 1] + 0.2158037573 * lab[..., 2]
    m = lab[..., 0] - 0.1055613458 * lab[..., 1] - 0.0638541728 * lab[..., 2]
    s = lab[..., 0] - 0.0894841775 * lab[..., 1] - 1.2914855480 * lab[..., 2]
    l, m, s = l ** 3, m ** 3, s ** 3
    lin = np.stack([4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
                    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
                    -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s], axis=-1)
    lin = np.clip(lin, 0, 1)
    c = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    return np.clip(np.round(c * 255), 0, 255).astype(np.uint8)


def kmeans(points, weights, k, fixed=None, iters=24, init=None):
    """weighted k-means in Lab with some centres held fixed. Deterministic:
    seeds by farthest-point from the fixed set / the weighted mean."""
    fixed = np.zeros((0, 3)) if fixed is None or len(fixed) == 0 else np.asarray(fixed, dtype=np.float64)
    if k <= 0 or len(points) == 0:
        return np.zeros((0, 3))
    centres = []
    if init is not None and len(init) == k:
        centres = [c for c in np.asarray(init, dtype=np.float64)]
        d = np.zeros(len(points))
    elif len(fixed):
        d = ((points[:, None, :] - fixed[None]) ** 2).sum(-1).min(1)
    else:
        mean = (points * weights[:, None]).sum(0) / weights.sum()
        d = ((points - mean) ** 2).sum(-1)
        first = int(np.argmin(d))
        centres.append(points[first])
        d = ((points - points[first]) ** 2).sum(-1)
    while len(centres) < k:
        score = d * np.sqrt(weights)
        i = int(np.argmax(score))
        if score[i] <= 0:
            centres.append(points[i] + 1e-4 * (len(centres) + 1))
        else:
            centres.append(points[i])
        d = np.minimum(d, ((points - centres[-1]) ** 2).sum(-1))
    centres = np.array(centres)
    for _ in range(iters):
        allc = np.concatenate([fixed, centres]) if len(fixed) else centres
        dist = ((points[:, None, :] - allc[None]) ** 2).sum(-1)
        lab = dist.argmin(1)
        nf = len(fixed)
        moved = 0.0
        for j in range(k):
            sel = lab == nf + j
            if sel.any():
                w = weights[sel]
                new = (points[sel] * w[:, None]).sum(0) / w.sum()
            else:                                   # dead centre: take the worst-served point
                worst = int(np.argmax(dist.min(1) * weights))
                new = points[worst]
            moved = max(moved, float(((new - centres[j]) ** 2).sum()))
            centres[j] = new
        if moved < 1e-9:
            break
    return centres


def unique_weighted(rgb_pixels):
    """(N,3) uint8 -> unique 555-snapped colours and their counts."""
    s = snap555(rgb_pixels).astype(np.uint32)
    key = (s[:, 0] << 16) | (s[:, 1] << 8) | s[:, 2]
    u, cnt = np.unique(key, return_counts=True)
    cols = np.stack([(u >> 16) & 255, (u >> 8) & 255, u & 255], axis=-1).astype(np.uint8)
    return cols, cnt.astype(np.float64)


def tile_view(a):
    """(224,256,C) -> (784, 64, C)"""
    h, w = a.shape[:2]
    c = a.shape[2]
    return a.reshape(h // 8, 8, w // 8, 8, c).swapaxes(1, 2).reshape(-1, 64, c)


def master_palette(rgb, n, fixed_rgb):
    """the picture's MASTER palette: the fixed colours first, then free ones
    from a weighted k-means over every colour in the picture. Returned as
    (Lab (M,3), RGB555 (M,3)), duplicates removed."""
    fx = snap555(np.array(fixed_rgb, dtype=np.uint8).reshape(-1, 3))
    cols, cnt = unique_weighted(rgb.reshape(-1, 3))
    free = kmeans(to_lab(cols), cnt, max(0, n - len(fx)), fixed=to_lab(fx), iters=40)
    allc = np.concatenate([fx, snap555(from_lab(free))]) if len(free) else fx
    seen, keep = set(), []
    for c in allc:
        k = tuple(int(v) for v in c)
        if k not in seen:
            seen.add(k)
            keep.append(c)
    allc = np.array(keep, dtype=np.uint8)
    return to_lab(allc), allc


def dither_to(lab, pal_lab, pin, dither_span, dither_amount, edge_limit):
    """map every pixel to an index into pal_lab with an ordered 4x4 dither
    between the nearest colour and its best NEAR partner (never across hard
    edges, never on pinned pixels)."""
    H, W = lab.shape[:2]
    gy = np.abs(np.diff(lab[..., 0], axis=0, prepend=lab[:1, :, 0]))
    gx = np.abs(np.diff(lab[..., 0], axis=1, prepend=lab[:, :1, 0]))
    edge = np.maximum(gx, gy)
    edge = np.maximum(edge, np.roll(edge, -1, 0))
    edge = np.maximum(edge, np.roll(edge, -1, 1))
    thr = np.tile(BAYER4, (H // 4, W // 4))
    out = np.zeros((H, W), dtype=np.int64)
    ar = np.arange(W)
    for y in range(H):
        px = lab[y]                                             # (W,3)
        d = ((px[:, None, :] - pal_lab[None]) ** 2).sum(-1)     # (W,M)
        c1 = d.argmin(1)
        v1 = pal_lab[c1]
        seg = pal_lab[None, :, :] - v1[:, None, :]
        seg2 = (seg ** 2).sum(-1)
        proj = ((px[:, None, :] - v1[:, None, :]) * seg).sum(-1) / np.maximum(seg2, 1e-12)
        proj = np.clip(proj, 0.0, 0.5)
        mix = v1[:, None, :] + proj[..., None] * seg
        err = ((px[:, None, :] - mix) ** 2).sum(-1)
        err = np.where(seg2 > dither_span ** 2, np.inf, err)
        err[ar, c1] = d[ar, c1]
        c2 = err.argmin(1)
        frac = proj[ar, c2] * dither_amount
        frac = np.where((edge[y] > edge_limit) | pin[y], 0.0, frac)
        out[y] = np.where(thr[y] < frac, c2, c1)
    return out


def choose_subset(hist, D, start, size):
    """greedy: grow `start` (master ids) to `size` ids, each time adding the
    master colour that most reduces the group's remap error."""
    S = list(start)
    cur = D[:, S].min(1) if S else np.full(D.shape[0], np.inf)
    while len(S) < size:
        gain = (hist[:, None] * np.maximum(cur[:, None] - D, 0.0)).sum(0)       # (M,)
        gain[S] = -1.0
        m = int(gain.argmax())
        if gain[m] <= 0:
            break
        S.append(m)
        cur = np.minimum(cur, D[:, m])
    return S


def quantize(rgb, slots, fixed=None, backdrop=(8, 8, 16), pin=None, pin_colours=(), master=64,
             dither_span=0.085, dither_amount=1.0, edge_limit=0.05, max_tiles=896, rounds=40,
             pin_weight=400.0, flat=None, log=print):
    """rgb: (224,256,3) uint8. slots: palette numbers free to use.
    fixed: {slot: [rgb, ...]} colours that must sit at positions 1.. of a slot.
    pin: bool mask of pixels whose (555-snapped) colour must be reproduced
    exactly; pin_colours lists every colour they use (they join the master
    palette as-is, and pinned pixels weigh so much in the palette choice that
    the palettes of their tiles always carry them).
    flat: bool mask of pixels that are never dithered (each takes its nearest
    colour). For detail a composite TV must carry — the title car's nose: an
    ordered dither there is a 1-px luma/hue pattern near the colour
    subcarrier, which the set turns into crawl and smear (ntsc_preview.py).
    Returns (index image uint8 (224,256), palette (128,3) uint8, info dict)."""
    fixed = fixed or {}
    rgb = np.asarray(rgb, dtype=np.uint8)
    H, W = rgb.shape[:2]
    lab = to_lab(rgb)
    pin = np.zeros((H, W), dtype=bool) if pin is None else pin
    slots = list(slots)

    # ---- 1. the master palette and the master-indexed, dithered picture
    fixed_all = [tuple(backdrop)]
    for s in slots:
        for c in fixed.get(s, []):
            if tuple(c) not in fixed_all:
                fixed_all.append(tuple(c))
    for c in pin_colours:
        if tuple(c) not in fixed_all:
            fixed_all.append(tuple(c))
    m_lab, m_rgb = master_palette(rgb, master, fixed_all)
    M = len(m_lab)
    key = {tuple(int(v) for v in c): i for i, c in enumerate(m_rgb)}
    flat = np.zeros((H, W), dtype=bool) if flat is None else flat
    midx = dither_to(lab, m_lab, pin | flat, dither_span, dither_amount, edge_limit)
    if pin.any():
        want = snap555(rgb[pin])
        miss = int((m_rgb[midx[pin]] != want).any(-1).sum())
        if miss:
            log(f"    WARNING: {miss} pinned pixels are not exact — pin colours must be fixed colours")
    D = ((m_lab[:, None, :] - m_lab[None]) ** 2).sum(-1)
    log(f"    master palette: {M} colours")

    # ---- 2. tiles -> palettes; each palette is a 15-subset of the master
    tiles = midx.reshape(H // 8, 8, W // 8, 8).swapaxes(1, 2).reshape(-1, 64)
    nt = tiles.shape[0]
    ptiles = pin.reshape(H // 8, 8, W // 8, 8).swapaxes(1, 2).reshape(-1, 64)
    hist = np.zeros((nt, M))
    for m in range(M):
        hist[:, m] = (tiles == m).sum(1) + pin_weight * ((tiles == m) & ptiles).sum(1)
    allow = np.ones((nt, len(slots)), dtype=bool)
    bd = key[tuple(int(v) for v in snap555(np.array(backdrop)))]
    start = {s: [bd] + [key[tuple(int(v) for v in snap555(np.array(c)))] for c in fixed.get(s, [])]
             for s in slots}
    # initial grouping: k-means on the tiles' mean colour
    mean = (hist / hist.sum(1, keepdims=True)) @ m_lab
    seeds = kmeans(mean, np.ones(nt), len(slots))
    d0 = ((mean[:, None, :] - seeds[None]) ** 2).sum(-1)
    d0[~allow] = np.inf
    assign = d0.argmin(1)                                   # index into slots

    def subsets_for(assign):
        subs = []
        for j, s in enumerate(slots):
            h = hist[assign == j].sum(0)
            subs.append(choose_subset(h, D, start[s], 16))
        return subs

    def costs(subs):
        near = np.stack([D[:, S].min(1) for S in subs], axis=1)     # (M, slots)
        c = hist @ near
        c[~allow] = np.inf
        return c

    best = None
    for r in range(rounds):
        subs = subsets_for(assign)
        c = costs(subs)
        total = float(c[np.arange(nt), assign].sum())
        if best is None or total < best[0] - 1e-12:
            best = (total, assign.copy(), subs)
        new = c.argmin(1)
        # an empty palette is a wasted palette: hand it the worst-served tile
        for j in range(len(slots)):
            if not (new == j).any():
                worst = np.where(allow[:, j], c.min(1), -1.0)
                new[int(worst.argmax())] = j
        changed = int((new != assign).sum())
        if r % 4 == 0 or changed == 0:
            log(f"    round {r:2d}: remap error {total:9.4f}, {changed} tiles moved")
        if changed == 0:
            break
        assign = new
    total, assign, subs = best
    c = costs(subs)
    assign = c.argmin(1)
    log(f"    final remap error {float(c.min(1).sum()):.4f} "
        f"({int((c.min(1) > 1e-9).sum())} of {nt} tiles lose a colour)")

    # ---- 3. write the indices. A pixel whose master colour its tile's
    # palette does not hold is re-dithered from the ORIGINAL colour between
    # the palette's two best candidates, rather than snapped to one.
    idx = np.zeros((nt, 64), dtype=np.uint8)
    palette = np.zeros((128, 3), dtype=np.uint8)
    palette[0::16] = m_rgb[bd]
    lab_t = tile_view(lab)
    thr_t = np.tile(BAYER4, (H // 4, W // 4)).reshape(H // 8, 8, W // 8, 8).swapaxes(1, 2).reshape(-1, 64)
    flat_t = tile_view(flat[..., None])[..., 0]
    for j, s in enumerate(slots):
        S = subs[j]
        for i, m in enumerate(S):
            palette[s * 16 + i] = m_rgb[m]
        inS = np.zeros(M, dtype=bool)
        inS[S] = True
        pos = np.zeros(M, dtype=np.int64)
        pos[S] = np.arange(len(S))
        P = m_lab[S]
        for t in np.nonzero(assign == j)[0]:
            ids = tiles[t]
            out = pos[ids]
            lost = ~inS[ids]
            if lost.any():
                px = lab_t[t][lost]
                d = ((px[:, None, :] - P[None]) ** 2).sum(-1)
                c1 = d.argmin(1)
                v1 = P[c1]
                seg = P[None] - v1[:, None, :]
                seg2 = (seg ** 2).sum(-1)
                proj = np.clip(((px[:, None, :] - v1[:, None, :]) * seg).sum(-1) / np.maximum(seg2, 1e-12), 0, 0.5)
                err = ((px[:, None, :] - (v1[:, None, :] + proj[..., None] * seg)) ** 2).sum(-1)
                err = np.where(seg2 > (dither_span * 1.6) ** 2, np.inf, err)
                ar = np.arange(len(px))
                err[ar, c1] = d[ar, c1]
                c2 = err.argmin(1)
                frac = np.where(flat_t[t][lost], 0.0, proj[ar, c2])
                out[lost] = np.where(thr_t[t][lost] < frac, c2, c1)
            idx[t] = (s * 16 + out).astype(np.uint8)
    idx = idx.reshape(H // 8, W // 8, 8, 8).swapaxes(1, 2).reshape(H, W)
    if pin.any():
        got = palette[idx][pin]
        miss = int((got != snap555(rgb[pin])).any(-1).sum())
        if miss:
            log(f"    WARNING: {miss} pinned pixels did not survive the palette split")
    idx = fold_tiles(idx, palette, max_tiles, log)
    shown = palette.copy()
    shown[0::16] = palette[0]
    diff = np.sqrt(((to_lab(shown[idx]) - lab) ** 2).sum(-1))
    info = dict(master=M, mean_error=float(diff.mean()), p99_error=float(np.percentile(diff, 99)),
                tiles=count_tiles(idx)[0])
    log(f"    result: mean error {info['mean_error']:.4f}, 99th percentile {info['p99_error']:.4f}")
    return idx, palette, info


def quantize_best(rgb, slots, masters, accept=None, **kw):
    """try several master-palette sizes and keep the most faithful result —
    of those `accept(idx, palette)` passes, when it is given."""
    log = kw.get("log", print)
    best = None
    for m in masters:
        log(f"   master size {m}:")
        idx, pal, info = quantize(rgb, slots, master=m, **kw)
        score = info["mean_error"] + 0.25 * info["p99_error"]
        if accept is not None and not accept(idx, pal):
            log(f"   master size {m}: refused by the picture's own check")
            continue
        if best is None or score < best[0]:
            best = (score, idx, pal, info)
    if best is None:
        raise SystemExit("no master palette size gave a picture its check accepts")
    log(f"   kept master size {best[3]['master']} (mean error {best[3]['mean_error']:.4f})")
    return best[1], best[2], best[3]


def canon(idx):
    """colour 0 of every palette is the same backdrop: normalise it."""
    return np.where(idx % 16 == 0, 0, idx).astype(np.uint8)


def count_tiles(idx):
    col = (idx & 15)
    tiles = col.reshape(28, 8, 32, 8).swapaxes(1, 2).reshape(-1, 8, 8)
    seen = {}
    owner = []
    for t in tiles:
        k = None
        for v in (t, t[:, ::-1], t[::-1], t[::-1, ::-1]):
            if v.tobytes() in seen:
                k = seen[v.tobytes()]
                break
        if k is None:
            k = len(seen)
            seen[t.tobytes()] = k
        owner.append(k)
    return len(seen), np.array(owner)


def fold_tiles(idx, palette, max_tiles, log=print):
    """merge the most similar single-use tiles until the budget is met."""
    n, owner = count_tiles(idx)
    if n <= max_tiles:
        log(f"    {n} unique tiles (budget {max_tiles})")
        return idx
    log(f"    {n} unique tiles, folding down to {max_tiles}")
    lab_pal = to_lab(palette)
    col = (idx & 15).reshape(28, 8, 32, 8).swapaxes(1, 2).reshape(-1, 8, 8).copy()
    pal_of = (idx >> 4).reshape(28, 8, 32, 8).swapaxes(1, 2).reshape(-1, 8, 8)
    pal_of = np.array([np.bincount(p[c != 0], minlength=8).argmax() if (c != 0).any() else p[0, 0]
                       for p, c in zip(pal_of, col)])
    uses = np.bincount(owner, minlength=n)
    first = np.array([np.nonzero(owner == k)[0][0] for k in range(n)])      # a tile showing pattern k
    single = np.nonzero(uses == 1)[0]
    # cost of drawing pattern b (any flip) where single-use pattern a is, under a's palette
    pat = col[first]                                                        # (n,8,8)
    flips = np.stack([pat, pat[:, :, ::-1], pat[:, ::-1, :], pat[:, ::-1, ::-1]], axis=1)   # (n,4,8,8)
    best_cost = np.full((len(single), n), np.inf, dtype=np.float32)
    best_flip = np.zeros((len(single), n), dtype=np.uint8)
    for i, a in enumerate(single):
        base = pal_of[first[a]] * 16
        lut = lab_pal[base:base + 16].copy()
        lut[0] = lab_pal[0]
        ra = lut[pat[a]]                                                    # (8,8,3)
        rb = lut[flips]                                                     # (n,4,8,8,3)
        d = ((rb - ra[None, None]) ** 2).sum(-1).sum(-1).sum(-1)            # (n,4)
        best_flip[i] = d.argmin(1)
        best_cost[i] = d.min(1)
        best_cost[i, a] = np.inf
    alive = np.ones(n, dtype=bool)
    locked = np.zeros(n, dtype=bool)        # a tile others now borrow must stay
    remap = {}
    order_cost = 0.0
    removed = 0
    while n - removed > max_tiles:
        masked = np.where(alive[None, :], best_cost, np.inf)
        masked[~alive[single] | locked[single]] = np.inf
        flat = int(masked.argmin())
        i, b = divmod(flat, n)
        if not np.isfinite(masked[i, b]):
            raise SystemExit("quantize: cannot fold the picture into its tile budget")
        a = single[i]
        alive[a] = False
        locked[b] = True
        remap[a] = (b, int(best_flip[i, b]))
        order_cost += float(masked[i, b])
        removed += 1
    out_col = col.copy()
    for a, (b, f) in remap.items():
        t = first[a]
        out_col[t] = flips[b, f]
    out = idx.copy().reshape(28, 8, 32, 8).swapaxes(1, 2).reshape(-1, 8, 8)
    for a in remap:
        t = first[a]
        out[t] = pal_of[t] * 16 + out_col[t]
    out = out.reshape(28, 32, 8, 8).swapaxes(1, 2).reshape(224, 256)
    n2, _ = count_tiles(out)
    log(f"    folded {removed} tiles (summed error {order_cost:.3f}); now {n2} unique")
    return out.astype(np.uint8)


def shared_palettes():
    """the text and panel palettes exactly as the converter will export them."""
    _, fpal = UC.load_indexed(UC.SRC / "font.png")
    _, ppal = UC.load_indexed(UC.SRC / "panels.png")
    text = UC.bgr555_to_rgb(UC.sheet_palette(fpal))
    tw = UC.sheet_palette(fpal).copy()
    tw[4::4] = 0
    text = UC.bgr555_to_rgb(tw)
    panel = UC.bgr555_to_rgb(UC.sheet_palette(ppal))
    return text, panel


def save_screen(idx, palette, path, reserve_ui=False):
    pal = palette.copy()
    if reserve_ui:
        text, panel = shared_palettes()
        pal[0:16] = text
        pal[16:32] = panel
        pal[0] = palette[0]
        pal[16] = palette[0]
    img = Image.fromarray(idx, "P")
    img.putpalette(pal.reshape(-1).tolist() + [0] * (768 - 384))
    img.save(path)


def preview(idx, palette):
    p = palette.copy()
    p[0::16] = palette[0]
    return p[idx]
