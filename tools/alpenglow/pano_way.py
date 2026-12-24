"""pano_way.py - the panorama as part of the film's stream: which of its 128 columns are seen when, and what
has to go up before. Two layers of 8 x 8 cells in 16 colours: ranges in front (BG2, palettes 6 and 7), sky
behind (BG1, palette 0; where the ranges hide it, nothing). Each has a 64 x 32 map that uses rows 4 to 15, and
they share 472 places for tiles, in whatever VRAM is left (engine/features/fly_world/feature.toml)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

import view as VW

ART = Path(__file__).resolve().parents[2] / "art/alpenglow/film_pano.npz"
CHARS, MAPS = 0x4000, (0x6000, 0x6800)                  # tile 0; the ranges' map, the sky's
PLACES = [n for a, z in ((0x5200, 0x5800), (0x6220, 0x6400), (0x6620, 0x6800), (0x6A20, 0x6C00), (0x6E20, 0x7000), (0x7000, 0x8000)) for n in range((a - CHARS) >> 4, (z - CHARS) >> 4)]
ROWS = range(4, 16)                                     # map rows that can come into view
COLS, SEEN = 128, 34
EARLY = 48                                              # pictures a column may be there before it is seen
FLIPS = ((0, lambda t: t), (0x4000, lambda t: t[:, ::-1]), (0x8000, lambda t: t[::-1]), (0xC000, lambda t: t[::-1, ::-1]))


def sky16(pano):
    """The sky's shades, 1 to 16 from the first on: its picture, and the colours of two palettes (3 hours, 32): the first
    has shades 1 to 15, the second 2 to 16. Entry 0 is the backdrop, which is the haze's."""
    pal, lut, names = pano["sky_pal"], np.zeros(32, np.uint8), {}
    ids = {k: n for n, k in enumerate(sorted({tuple(pal[:, i].ravel()) for i in range(32)}))}
    im = np.array([ids[tuple(pal[:, i].ravel())] for i in range(32)])[pano["sky"]]
    met = np.eye(len(ids), dtype=bool)                          # which shades share a cell: two that never do are the first and the last
    for c in im.reshape(-1, 8, im.shape[1] // 8, 8).swapaxes(1, 2).reshape(-1, 64):
        u = np.unique(c)
        met[np.ix_(u, u)] = True
    a, b = np.argwhere(~met)[0]
    order = [a, *[n for n in range(len(ids)) if n not in (a, b)], b]
    for k, n in ids.items():
        names[k] = order.index(n) + 1
    for i in range(32):
        lut[i] = names[tuple(pal[:, i].ravel())]
    assert len(names) <= 16, f"{len(names)} colours in the sky"
    out = np.zeros((3, 32, 3), np.uint8)
    for k, i in names.items():
        for at in ([i] if i < 16 else []) + ([15 + i] if i > 1 else []):
            out[:, at] = np.array(k).reshape(3, 3)
    return lut[pano["sky"]], out


def planar4(t):
    b = [np.packbits(t.astype(np.uint8) >> p & 1, axis=1)[:, 0] for p in range(4)]
    return np.concatenate([np.stack(b[:2], 1).ravel(), np.stack(b[2:], 1).ravel()]).astype(np.uint8).tobytes()


class Columns:
    """tiles: every different one (planar); words[layer][column][row]: (tile, the word's other bits)."""
    def __init__(self, pano):
        sky, _ = sky16(pano)
        far = pano["picture"].astype(int)
        far = np.concatenate([far, np.repeat(far[-1:], 8, 0)])                 # its last row, the haze, goes on below
        sky = np.concatenate([sky, np.zeros((8, 1024), np.uint8)])
        self.tiles, ids = [planar4(np.zeros((8, 8), int))], {bytes(64): (0, 0)}

        def of(t):
            t = t.astype(np.uint8)
            if t.tobytes() not in ids:
                k = len(self.tiles)
                self.tiles.append(planar4(t))
                for f, turn in FLIPS:
                    ids.setdefault(turn(t).tobytes(), (k, f))
            return ids[t.tobytes()]
        self.words = [np.zeros((COLS, 16, 2), int) for _ in MAPS]
        for c in range(COLS):
            for r in ROWS:
                q = (slice(r * 8, r * 8 + 8), slice(c * 8, c * 8 + 8))
                t = far[q]
                p = int((t >= 17).any())
                assert not (p and ((t > 0) & (t < 17)).any()), "a cell of two palettes"
                k, f = of(np.where(t > 0, t - 16 * p, 0))
                self.words[0][c, r] = k, f | 0x2000 | (6 + p) << 10
                b = sky[q] * (not (t > 0).all())
                second = b.max() == 16
                assert not (second and (b == 1).any()), "a cell of the sky's lightest and darkest shade"
                k, f = of(np.where(b > 0, b.astype(int) - second, 0))
                self.words[1][c, r] = k, f | second << 10


def runs(ps, gap):
    out = []
    for p in ps:
        if out and p - out[-1][1] <= gap:
            out[-1][1] = p
        else:
            out.append([p, p])
    return out


def plan(f, p0, slots, say=print):
    """-> the VRAM's 19,456 bytes at picture p0 ($5200-$57FF, $6000-$7FFF); [(not before, not after, VMAIN, port, word address, bytes)]"""
    col = Columns(np.load(ART))
    x = np.array([VW.pano_x(round(-(h + f.north) * 65536 / 360) & 65535) >> 3 for h in f.heading])
    seen = {}
    for p in range(p0, f.n):
        for k in range(SEEN):
            seen.setdefault(int(x[p] + k) % COLS, []).append(p)
    visits = sorted((a, b, c) for c, ps in seen.items() for a, b in runs(ps, 150))
    # ---- tiles: there while a column that has them is seen, and somewhat before
    need = {}
    for a, b, c in visits:
        for w in col.words:
            for t in np.unique(w[c, list(ROWS), 0]):
                need.setdefault(int(t), []).append((a, b))
    need[int(col.words[0][0, 15, 0])] = [(0, f.n - 1)]        # (the haze stays)
    ts = []
    for t, q in need.items():
        cur = None
        for a, b in sorted(q):
            if cur and a <= cur[2] + EARLY + 60:
                cur[2] = max(cur[2], b)
            else:
                cur = [t, a, b]
                ts.append(cur)
    ts = np.array([[t, a - EARLY, b] if t else [t, -999, f.n] for t, a, b in ts])
    place = slots(ts, len(PLACES))
    assert place.max() < len(PLACES), f"{place.max() + 1} places for tiles, there are {len(PLACES)}"
    for p in range(p0, f.n):                                # nothing above row 4 or below row 16 may be seen
        up = 128 * abs(np.tan(np.radians(f.lean[p])))
        assert 49 + f.bars[p] - f.nose[p] - up >= 32 and up <= 15, f"picture {p}: the panorama's edge is in view (nose {f.nose[p]:.1f}, lean {f.lean[p]:.1f})"
    say(f"panorama: {len(col.tiles)} tiles, at most {place.max() + 1} at once; {len(visits)} columns come into view")
    vram, jobs, last, blank = np.zeros(0x8000, "<u2"), [], {}, None
    where = {}
    for (t, a, b), s in sorted(zip(ts.tolist(), place.tolist()), key=lambda q: q[0][1]):
        n = PLACES[s]
        where.setdefault(t, []).append((a, b, n))
        at, data = CHARS + n * 16, col.tiles[t]
        if n in last:
            jobs.append((last[n] + 1, a + EARLY - 1, 0x80, 0x98, at, data))
        else:
            vram[at:at + 16] = np.frombuffer(data, "<u2")
        last[n] = b
    t, o = col.words[0][0, 15]                              # and below row 15 of the ranges the haze once more, for good
    # (and none of the sky's: a tile's bytes, read as a map, may stand in front of everything)
    haze = next(n for i, j, n in where[int(t)]) | int(o)
    vram[MAPS[0] + 16 * 32:][:32] = vram[MAPS[0] + 0x400 + 16 * 32:][:32] = haze
    last = {}
    for a, b, c in visits:
        for m, w in zip(MAPS, col.words):
            v = np.array([next(n for i, j, n in where[int(t)] if i <= a and j >= b) | int(o) for t, o in w[c, list(ROWS)]], "<u2")
            at = m + (0x400 if c & 32 else 0) + (c & 31) + ROWS[0] * 32
            if (m, c & 63) in last:
                jobs.append((last[m, c & 63] + 1, a - 1, 0x81, 0x98, at, v.tobytes()))
            else:
                vram[at:at + 32 * len(v):32] = v
        for m in MAPS:
            last[m, c & 63] = b
    for a, b, *_ in jobs:
        assert a <= b, "a place is not free in time"
    return vram[0x5200:0x5800].tobytes() + vram[0x6000:0x8000].tobytes(), jobs
