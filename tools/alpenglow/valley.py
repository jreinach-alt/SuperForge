#!/usr/bin/env python3
"""valley.py - the narrow place: some three hundred pictures of rock and ground, drawn here in advance
and streamed from ROM; the plane, the far peaks and the sky are drawn live.

    valley.py ART OUT.npz [PART PARTS]     valley.py ART PREVIEW.png BAR ...
    valley.py join OUT.npz PART.npz ...

The film's own camera (film.py), its painted ground (ground.py) and its haze, the renderer's own
projection; the same flat faces as everywhere, but with a depth buffer and as many of them as look
good: walls this near fill the picture several times over, and nothing on the cartridge draws that
thirty times a second. At both ends the live solids are drawn into it by the integer renderer, so
that the first and the last recorded picture are the live ones. All arithmetic, fixed seeds."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

import color as C
import film
import lz as LZ
import rehearse as RH
import scene_ref as S

W, H, TOP = 256, 128, 48                # a picture; its first screen line
STEP = 34                               # px between two ribs of rock
EYE, FOCAL, HORIZON = S.CAM_H, S.FOCAL, S.EYE_LINE
LAST, FEW = 150, 9                      # ... but in the last nine pictures, when the floor comes back beside them
TILES = 294                             # new 8 x 8 ones a picture: what one blank can take
SOLID, HALF = 944, 400                  # tile numbers: one tile of each colour; where the odd pictures' tiles begin
PAL0, PRIO = 2, 0x2000                  # BG palettes 2-5, the floor's 64 colours; in front of the ranges
PALS = 4                                # of 15 colours
COLMAX = 512
SEE = 470                               # px: the view's end


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


# dusk, night: the rock in shade; the last sun on what looks west
DUSK = dict(talus=(66, 50, 92), wall=(70, 50, 98), upper=(92, 62, 110), crown=(120, 78, 118), ledge=(116, 86, 128), strata=(48, 34, 78), stone=(80, 58, 104))
NIGHT = dict(talus=(26, 34, 74), wall=(28, 38, 82), upper=(38, 54, 100), crown=(56, 76, 126), ledge=(62, 84, 136), strata=(18, 26, 62), stone=(34, 48, 92))
COME = 34                               # pictures until the first recorded rock is all there
SUN = [(236, 122, 82), (255, 158, 88), (214, 92, 84)]
WEST = np.array([-.88, .30, .36])       # toward the sun: east, north, up


class Valley:
    def __init__(self, art):
        self.st = RH.Stage(art, True)
        self.f = f = self.st.f
        self.a, self.b = (f.picture(q) for q in f.taped)
        self.s0, self.s1 = f.where(f.starts[5]) + 318, float(f.s[self.b]) - 40      # px of way: where the walls begin and end
        self.faces = self.rock()
        self.gx, self.gy, _ = self.at(self.s0 - 400)

    def at(self, s):
        """The way at s: x east, y north, degrees left of north."""
        f = self.f
        i = np.clip(np.interp(s, f.s, np.arange(f.n)), 0, f.n - 1)
        return np.interp(i, np.arange(f.n), f.px), -np.interp(i, np.arange(f.n), f.py), -np.interp(i, np.arange(f.n), f.course)

    # ---- ribs across the way, folded out and in; seven heights, two ledges --------------------------
    def ribs(self, side, seed):
        r, out = np.random.default_rng(seed), []
        span = self.s1 - self.s0
        for i, s in enumerate(np.arange(self.s0, self.s1 + STEP, STEP)):
            x, y, deg = self.at(s)
            t = math.radians(deg)
            rx, ry = math.cos(t), math.sin(t)                # to the right of the way
            out_ = 17 if (i + (side > 0)) % 2 else -9        # a buttress, a bay
            q = (s - self.s0) / span
            wide = 74 - 24 * smooth(0, .45, q) + 34 * smooth(.80, 1, q) + out_ + r.uniform(-5, 5)      # it closes, and opens
            bend = (self.at(s + 40)[2] - self.at(s - 40)[2]) / 80      # the inside of a bend stands back, or it would cut the camera
            wide += max(0.0, -side * bend) * 30
            g = r.uniform(.92, 1.14) * (.80 + .20 * smooth(0, .3, q)) * (1 - .35 * smooth(.86, 1.02, q))
            prof = [(-13, 0), (0, 14 + r.uniform(-4, 6)), (4 + out_ * .15, 58 * g), (17 + out_ * .35, 63 * g), (21 + r.uniform(-2, 4), 104 * g),
                    (33 + r.uniform(-2, 4), 109 * g), (42 + r.uniform(-4, 9), (186 if i % 2 else 146) * g)]
            out.append([(x + side * (wide + a) * rx, y + side * (wide + a) * ry, h) for a, h in prof])
            if i == 0:                                       # where it begins it has a front
                out.insert(0, [(x + side * (wide + a + 170) * rx + 40 * math.sin(t), y + side * (wide + a + 170) * ry - 40 * math.cos(t), h * .72) for a, h in prof])
        return out

    def rock(self):
        """[(corners (n, 3), kind, normal, the middle of the piece of wall it belongs to)]"""
        f = []

        def add(p, kind, inside):
            p = np.array(p, float)
            n = np.cross(p[1] - p[0], p[2] - p[0])
            n /= np.linalg.norm(n) or 1
            f.append((p, kind, -n if n @ (np.array(inside) - p[0]) < 0 else n, m[:2]))
        for side, seed in ((-1, 5), (1, 8)):
            R = self.ribs(side, seed)
            for i, (a, b) in enumerate(zip(R, R[1:])):
                m = self.at(self.s0 + STEP * (i - .5) - (60 if i == 0 else 0))
                mid = (m[0], m[1], 60)
                for j, kind in enumerate(("talus", "wall", "ledge", "upper", "ledge", "crown")):
                    up = mid if kind != "ledge" else (m[0], m[1], 400)
                    q = [a[j], b[j], b[j + 1], a[j + 1]]
                    if kind in ("wall", "upper", "crown"):   # two triangles, the cut changing sides
                        for c in ((0, 1, 2), (0, 2, 3)) if (i + j) % 2 else ((0, 1, 3), (1, 2, 3)):
                            add([q[k] for k in c], kind, up)
                    else:
                        add(q, kind, up)
                for h0, h1 in ((30, 33), (84, 86.5)):        # strata: a thin band across the faces
                    def on(r_, h):
                        for p, q_ in zip(r_, r_[1:]):
                            if p[2] <= h <= q_[2] and q_[2] > p[2]:
                                t = (h - p[2]) / (q_[2] - p[2])
                                return tuple(p[k] + (q_[k] - p[k]) * t for k in range(3))
                        return r_[-1]
                    toward = lambda p: (p[0] + (m[0] - p[0]) * .012, p[1] + (m[1] - p[1]) * .012, p[2])      # noqa: E731
                    add([toward(on(a, h0)), toward(on(b, h0)), toward(on(b, h1)), toward(on(a, h1))], "strata", mid)
        r = np.random.default_rng(3)                         # fallen blocks beside the stream: a leaning base, a smaller broken top
        for k, q in enumerate(np.linspace(.04, .94, 13)):
            s, side, w, h = self.s0 + q * (self.s1 - self.s0) + r.uniform(-14, 14), 1 if r.random() < .5 else -1, r.uniform(8, 16), r.uniform(7, 20)
            x, y, deg = self.at(s)
            t = math.radians(deg)
            cx, cy = x + side * 40 * math.cos(t), y + side * 40 * math.sin(t)
            ang = np.arange(5) * math.tau / 5 + k
            base = [np.array([cx + w * math.cos(a) * r.uniform(.8, 1.2), cy + w * math.sin(a) * r.uniform(.8, 1.2), 0]) for a in ang]
            top = [np.array([cx + .55 * (q_[0] - cx) + 2, cy + .55 * (q_[1] - cy) - 2, h * r.uniform(.75, 1.1)]) for q_ in base]
            mid = np.array([cx, cy, h * .4])
            for p, kind in [([base[i], base[(i + 1) % 5], top[(i + 1) % 5], top[i]], "stone") for i in range(5)] + [(top, "ledge")]:
                p = np.array(p, float)
                n = np.cross(p[1] - p[0], p[2] - p[0])
                n /= np.linalg.norm(n) or 1
                f.append((p, kind, n if n @ (p.mean(0) - mid) > 0 else -n, mid[:2]))
        return f

    # ---- a picture ------------------------------------------------------------------------------------
    def picture(self, p):
        """-> (H, W, 3) colours, (H, W) True where there is rock or ground."""
        f = self.f
        q = (p - self.a) / (self.b - self.a)
        u = float(smooth(.52, .97, q))                       # 0 dusk .. 1 night
        haze = f.haze[p]
        full, land = self.st.picture(p, bare=True)
        img = full[TOP:TOP + H].astype(float)
        solid = np.zeros((H, W), bool)
        solid[max(0, land - TOP):] = True
        solid0 = solid.copy()
        nose = round(f.nose[p])
        z = 256 / f.alt[p]
        t = -math.radians(f.heading[p])
        c, sn = math.cos(t), math.sin(t)
        x, y = float(int(f.x[p])), -float(int(f.y[p]))
        yy, _ = np.mgrid[0:H, 0:W]
        py = yy + TOP + .5 - nose
        thin = np.zeros((H, W), bool)                        # dots of faces seen from the edge
        depth = np.where(solid, EYE * FOCAL / np.maximum(py - HORIZON, 1e-3), 1e9)
        sunline = 62 + 22 * smooth(0, .4, q) + 130 * smooth(.42, .80, q)      # the shadow climbs, and the last light goes up with it
        eye = np.array([x + EYE / z * sn, y - EYE / z * c, EYE / z])
        for pts, kind, n, at in self.faces:
            rel = pts[:, :2] - (x, y)
            f_ = -rel[:, 0] * sn + rel[:, 1] * c
            if (y - at[1]) * -c - (at[0] - x) * sn - STEP / 2 > SEE / z or f_.max() < -100:      # (a piece comes into view whole: face by face, a ledge stood in the sky before its wall)
                continue
            r_ = rel[:, 0] * c + rel[:, 1] * sn
            if (eye - pts[0]) @ n < 0 and kind != "strata" or kind == "strata" and f_.mean() > 200:
                continue
            v = np.stack([r_ * z, EYE - pts[:, 2] * z, f_ * z + EYE], 1)      # right, down from the eye, away
            a = []                                           # cut at 8 px before the eye
            for g, b in zip(v, np.roll(v, -1, 0)):
                if g[2] >= 8:
                    a.append(g)
                if (g[2] >= 8) != (b[2] >= 8):
                    a.append(g + (b - g) * (8 - g[2]) / (b[2] - g[2]))
            if len(a) < 3:
                continue
            a = np.array(a)
            sx, sy = 128 + a[:, 0] * FOCAL / a[:, 2], HORIZON + a[:, 1] * FOCAL / a[:, 2] + nose - TOP
            x0, x1, y0, y1 = max(0, math.floor(sx.min())), min(W, math.ceil(sx.max()) + 1), max(0, math.floor(sy.min())), min(H, math.ceil(sy.max()) + 1)
            if x0 >= x1 or y0 >= y1:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
            area = np.sum(sx * np.roll(sy, -1) - np.roll(sx, -1) * sy)
            if abs(area) < .5:
                continue
            ins = np.ones(X.shape, bool)
            for (ex, ey), (fx, fy) in zip(zip(sx, sy), zip(np.roll(sx, -1), np.roll(sy, -1))):
                cr = (fx - ex) * (Y - ey) - (fy - ey) * (X - ex)
                ins &= cr * np.sign(area) >= -1e-6 * abs(area) - .02 * math.hypot(fx - ex, fy - ey)
            cf, *_ = np.linalg.lstsq(np.stack([sx, sy, np.ones(len(sx))], 1), 1 / a[:, 2], rcond=None)      # 1 / distance is linear on the screen
            iz = cf[0] * X + cf[1] * Y + cf[2]
            dd = np.where(iz > 1e-6, 1 / np.maximum(iz, 1e-6), 1e9)
            box = (slice(y0, y1), slice(x0, x1))
            win = ins & (dd < depth[box] + (.0 if kind != "strata" else 1.5))
            if not win.any():
                continue
            far = float(f_.mean()) * z
            veil = smooth(90, 440, far)
            sky = .80 + .26 * n[2] + .20 * max(0.0, float(n @ WEST)) * (1 - u)
            shade = mix(mix(DUSK[kind], NIGHT[kind], u) * sky, haze, veil)
            part = np.broadcast_to(shade, win.shape + (3,)).copy()
            w_ = float(n @ WEST)
            if w_ > .12 and kind != "strata" and pts[:, 2].max() > sunline - 10:
                h = (EYE - (Y + TOP - nose - HORIZON) * dd / FOCAL) / z                          # how high the pixel's rock is
                part[h > sunline + 7 * math.sin(pts[0, 0] * .13 + pts[0, 1] * .07)] = mix(SUN[1] if w_ > .55 else SUN[0] if w_ > .34 else SUN[2], haze, .75 * veil)
            img[box][win], solid[box][win], depth[box][win] = part[win], True, dd[win]
            edge = np.hypot(sx - np.roll(sx, -1), sy - np.roll(sy, -1)).max()
            thin[box][win] = kind != "strata" and abs(area) / 2 / max(edge, 1) < 1.5
        # a face seen from its edge covers a dot in some rows and none in others: a dotted line down the wall. Its dots take
        # the colour of the nearest whole face beside them, the nearer to the eye if both are as near
        for r_, c_ in zip(*np.nonzero(thin)):
            side = [q for q in (next((k for k in range(c_ - 1, max(-1, c_ - 5), -1) if not thin[r_, k]), None), next((k for k in range(c_ + 1, min(W, c_ + 5)) if not thin[r_, k]), None)) if q is not None and solid[r_, q]]
            if side:
                img[r_, c_] = img[r_, min(side, key=lambda k: (abs(k - c_), depth[r_, k]))]
        # the rock comes out of what was behind the live walls, sky, peaks and ground: in the first film a violet wall stood
        # before the pink peaks from one picture to the next
        come = float(smooth(0, COME, p - self.a + 1))
        if come < 1:
            rock = depth < np.where(solid0, EYE * FOCAL / np.maximum(py - HORIZON, 1e-3), 1e9)
            img[rock] = mix(full[TOP:TOP + H].astype(float), img, come)[rock]
        # what stands there live, by the chip's own arithmetic
        for i, r in self.st.c.solids(p, taping=True):
            pic, d = self.one(p, r)
            on = (pic > 0).any(2) & (d < depth)
            if r.mesh.name.startswith("gate"):               # the last live walls: from here on they have what the others have
                pic = self.grown(pic, self.distance(self.st.c.props[i], eye, z, (x, y, c, sn), nose), float(smooth(0, 40, p - self.a)), u, sunline, haze, nose, z, (x, y, c, sn), int(r.mesh.name[4:]) & 1)
            img[on], solid[on], depth[on] = pic[on], True, d
        return img, solid

    def distance(self, q, eye, z, cam, nose):
        """How far each dot of a live wall is, from its faces as they stand in the world."""
        x, y, c, sn = cam
        t = q.yaw * math.tau / 256
        out = np.full((H, W), 1e9)
        X, Y = np.meshgrid(np.arange(W) + .5, np.arange(H) + .5)
        for _, _, idx in q.mesh.faces:
            v = np.array([q.mesh.verts[k] for k in idx], float) / 16
            rel = np.stack([q.x + v[:, 0] * math.cos(t) + v[:, 2] * math.sin(t) - x, -q.y + v[:, 2] * math.cos(t) - v[:, 0] * math.sin(t) - y], 1)
            f_, r_ = -rel[:, 0] * sn + rel[:, 1] * c, rel[:, 0] * c + rel[:, 1] * sn
            v = np.stack([r_ * z, EYE - v[:, 1] * z, f_ * z + EYE], 1)
            n = np.cross(v[1] - v[0], v[2] - v[0])           # its plane, and every dot's ray through it
            down = n[0] * (X - 128) / FOCAL + n[1] * (Y + TOP - nose - HORIZON) / FOCAL + n[2]
            with np.errstate(divide="ignore", invalid="ignore"):
                d = (n @ v[0]) / down
            px, py = (X - 128) / FOCAL * d, (Y + TOP - nose - HORIZON) / FOCAL * d
            i_ = np.ones((H, W), bool)                       # inside its outline, a dot's width to spare
            m = v.mean(0)
            for a, b in zip(v, np.roll(v, -1, 0)):
                e = np.cross(n, b - a)
                e = e if e @ (m - a) > 0 else -e
                i_ &= (e[0] * px + e[1] * py + e[2] * d - e @ a) > -2.0 * np.linalg.norm(e)
            ok = i_ & (d > 4)
            out[ok] = np.minimum(out[ok], d[ok])
        return out

    def grown(self, pic, d, w, u, sunline, haze, nose, z, cam, right):
        """The flat faces of a live wall turn, w 0 .. 1, into the recorded ones': ledges, strata, buttresses, and on the right the last sun."""
        x, y, c, sn = cam
        yy, xx = np.mgrid[0:H, 0:W]
        d = d.copy()                                         # a dot on its edge that no ray hits is as far as the one beside it: as
        for k in (1, -1, 2, -2, 3, -3):                      #   "plain wall" these made a dotted dark line down the lit rock
            q = np.roll(d, k, 1)
            q[:, slice(0, k) if k > 0 else slice(k, None)] = 1e9
            miss = (d >= 1e8) & (pic > 0).any(2) & (q < 1e8)
            d[miss] = q[miss]
        far = np.where(d < 1e8, d, 0)
        h = (EYE - (yy + TOP + .5 - nose - HORIZON) * far / FOCAL) / z
        h = np.where(d < 1e8, h, 40.0)                       # (a dot on its edge that no ray hits: plain wall)
        f_, r_ = (far - EYE) / z, (xx + .5 - 128) * far / FOCAL / z
        wx, wy = x - f_ * sn + r_ * c, y + f_ * c + r_ * sn
        i = np.floor(np.hypot(wx - self.gx, wy - self.gy) / (1.5 * STEP)).astype(int)
        g = np.array([.92, 1.06, .98, 1.12])[(i * 3 + right + (h > 60)) & 3]
        k = g * .92
        up = 58 + 5 * np.sin(i * 2.1)
        out = np.empty(pic.shape)
        bands = np.select([(h > 30) & (h < 33), h < up, h < up + 6], [5, 1, 2], 3)
        for j, kind in enumerate(("talus", "wall", "ledge", "upper", "crown", "strata")):
            out[bands == j] = mix(DUSK[kind], NIGHT[kind], u)
        out *= k[..., None]
        if right:
            out[h > sunline + 7 * np.sin(i * 1.3)] = SUN[0]
            out[(h > sunline + 7 * np.sin(i * 1.3)) & (g > 1)] = SUN[1]
        veil = (np.round(smooth(90, 440, far - EYE) * 6) / 6)[..., None]      # (in steps: a tile has few colours)
        out = out * (1 - veil) + haze * veil
        return pic * (1 - w) + out * w

    def one(self, p, rec):
        f, st = self.f, self.st
        x, y, h, inv, alt = st.cam(p)
        lv, amb = st.light(p)
        S.BARS[:], S.LEAN[:] = (5 + f.bars[p], 186 - f.bars[p]), S.leaning(0)
        o = S.view([rec], (x, y, h, inv), 2800)
        out = np.zeros((H, W, 3))
        if not o:
            return out, 1e9
        pix, _, _ = S.paint(o, lv, amb, round(f.nose[p]))
        k = TOP - S.TOP_BAR + 1                              # (the canvas's row r is the screen's r + TOP_BAR - 1: `pack`)
        q = pix[k:k + H]
        out[q > 0] = st.colours(p)[q[q > 0]]
        return out, o[0].d / 4 + EYE


# ---- a picture's own colours, four palettes, its tiles, its bytes ----------------------------
def settle(ix, solid):
    """Single stray pixels take their row neighbours' colour: they cost a tile a palette and nobody sees them."""
    a, b, c = np.roll(ix, 1, 1), np.roll(ix, -1, 1), ix
    u, d = np.roll(ix, 1, 0), np.roll(ix, -1, 0)
    lone = (c != a) & (c != b) & (c != u) & (c != d) & (a == b) & solid
    lone[:, (0, -1)] = lone[(0, -1), :] = False
    return np.where(lone, a, ix)


HUES = {}                                # the picture before's: a colour as the eye measures it -> its 5-bit parts


def own_colours(im, so, last, tol=.018):
    """Merge what the eye cannot tell apart, commonest first; what the picture before had stays as long as
    it fits, so that no face changes sides from one picture to the next. -> indices (0: nothing), 15-bit colours."""
    q, back = np.unique(np.round(im / 8.226).astype(int).clip(0, 31).reshape(-1, 3), axis=0, return_inverse=True)
    back = back.reshape(H, W)
    n = np.bincount(back[so], minlength=len(q))
    lab = C.to_lab(q * 8.226)
    keep = [v for v in last if ((lab[n > 0] - v) ** 2).sum(1).min() < (tol * .6) ** 2]
    to = np.zeros(len(q), int)
    for i in np.argsort(-n):
        if n[i] == 0:
            break
        d = [((lab[i] - v) ** 2).sum() for v in keep]
        if d and min(d) < tol * tol:
            to[i] = int(np.argmin(d)) + 1
        else:
            keep.append(lab[i])
            to[i] = len(keep)
    ix = settle(np.where(so, to[back], 0), so)
    # a colour is the commonest one it stands for, and in the next picture still that: as the mean of them all it moved with
    # the area of each, red one picture and blue the next, and the ground flickered by a shade
    near = [int(((lab - v) ** 2).sum(1).argmin()) if len(lab) else 0 for v in keep]
    cols = np.array([HUES.get(v.tobytes(), q[k]) for v, k in zip(keep, near)], int).reshape(-1, 3)
    HUES.clear()
    HUES.update({v.tobytes(): c for v, c in zip(keep, cols)})
    return ix, cols, keep


def cells(ix):
    return ix.reshape(H // 8, 8, W // 8, 8).swapaxes(1, 2).reshape(-1, 8, 8)


def pack_palettes(sets, colours):
    """Which 15 colours each palette has, so that as many tiles as can be find all of theirs in one."""
    pal = [set() for _ in range(PALS)]
    for q, _ in sorted(sets.items(), key=lambda kv: -kv[1] * len(kv[0])):
        if not any(q <= p for p in pal):
            fit = [(len(q - p), -len(q & p), i) for i, p in enumerate(pal) if len(p | q) <= 15]
            if fit:
                pal[min(fit)[2]] |= q
    return [sorted(p) for p in pal]


FLIPS = (lambda t: t, lambda t: t[:, ::-1], lambda t: t[::-1], lambda t: t[::-1, ::-1])      # none, H, V, both


def planar(t):
    b = [np.packbits(t >> p & 1, axis=1)[:, 0] for p in range(4)]
    return b"".join(bytes((b[0][y], b[1][y])) for y in range(8)) + b"".join(bytes((b[2][y], b[3][y])) for y in range(8))


def encode(ix, cols, lab, odd, tiles=TILES):
    """-> (64 colour words, the stream, new tiles, tiles that lost something). The stream, cell by cell:
    00nnnnnn        the last map word n times more
    01ppaaaa b m*8  a new tile: colour b where m has a bit, else a
    10ppaaaa        the ready tile of colour a (0: nothing)
    11pp0000 ab c m*8 n*8    three colours: a; b where m; c where n
    11pp0001 *32    a new tile as it is
    11000010 lo hi  a map word: a tile that is there already, perhaps mirrored"""
    from collections import Counter
    T = cells(ix)
    sets = Counter(frozenset(np.unique(t).tolist()) - {0} for t in T)
    pal = pack_palettes(sets, len(cols))
    where = [{c: i + 1 for i, c in enumerate(p)} for p in pal]
    words = np.zeros(64, int)
    for p, q in enumerate(pal):
        for i, c in enumerate(q):
            r_, g, b = cols[c - 1]
            words[16 * p + i + 1] = r_ | g << 5 | b << 10
    base, new, seen, out, run, last, hurt = HALF * odd, 0, {}, bytearray(), 0, None, 0

    def flush():
        nonlocal run
        while run:
            out.append(min(run, 63))
            run -= min(run, 63)
    P = []
    for t in T:
        cs = set(np.unique(t).tolist()) - {0}
        p = next((i for i in range(PALS) if cs <= where[i].keys()), None)
        if p is None:                                        # the palette that comes nearest
            def loss(i):
                return sum((t == c).sum() * min(((lab[c - 1] - lab[d - 1]) ** 2).sum() for d in pal[i]) for c in cs if c not in where[i])
            p = min((i for i in range(PALS) if pal[i]), key=loss)
            t = t.copy()
            for c in cs - where[p].keys():
                t[t == c] = min(pal[p], key=lambda d: ((lab[c - 1] - lab[d - 1]) ** 2).sum())
            hurt += 1
        m = np.zeros(COLMAX, np.uint8)
        for c, i in where[p].items():
            m[c] = i
        P.append((p, m[t]))
    # over the blank's measure: the two most alike become one
    kinds = {}
    for p, t in P:
        kinds.setdefault(min(f(t).tobytes() for f in FLIPS), 0)
        kinds[min(f(t).tobytes() for f in FLIPS)] += 1
    many = [k for k in kinds if len(set(k)) > 1]
    swap = {}
    if len(many) > tiles:
        A = np.array([np.frombuffer(k, np.uint8) for k in many]).astype(np.int16)
        D = (A[:, None] != A[None]).sum(2).astype(np.int32) + 1000 * np.eye(len(A), dtype=np.int32)
        for _ in range(len(many) - tiles):
            i, j = np.unravel_index(D.argmin(), D.shape)
            if kinds[many[i]] > kinds[many[j]]:
                i, j = j, i
            swap[many[i]] = many[j]
            D[i], D[:, i] = 1000, 1000
            hurt += 1
    for p, t in P:
        key = min((f(t).tobytes(), n) for n, f in enumerate(FLIPS))
        k, fl = key
        while k in swap:
            k = swap[k]
        t0 = np.frombuffer(k, np.uint8).reshape(8, 8)
        cs = np.unique(t0).tolist()
        attr = (p + PAL0) << 10 | PRIO
        op = b""
        if len(cs) == 1:
            w = SOLID + cs[0] | (attr if cs[0] else 0)
            op = bytes((0x80 | p << 4 | cs[0],)) if cs[0] else b"\x80"
        elif k in seen:
            num, first = seen[k]
            w = num | attr | (fl ^ first) << 14
            op = b"\xC2" + w.to_bytes(2, "little")
        else:                                                # stored the way it is first seen
            seen[k] = base + new, fl
            w = base + new | attr
            new += 1
            t1 = FLIPS[fl](t0)
            if len(cs) == 2:
                a, b = cs
                op = bytes((0x40 | p << 4 | a, b)) + np.packbits(t1 == b, axis=1)[:, 0].tobytes()
            elif len(cs) == 3:
                a, b, c = cs
                op = bytes((0xC0 | p << 4, a << 4 | b, c)) + np.packbits(t1 == b, axis=1)[:, 0].tobytes() + np.packbits(t1 == c, axis=1)[:, 0].tobytes()
            else:
                op = bytes((0xC1 | p << 4,)) + planar(t1)
        if w == last:
            run += 1
            continue
        flush()
        out += op
        last = w
    flush()
    return words, bytes(out), new, hurt


def decode(stream, odd):
    """What the GSU's routine (scene.gsu, `video`) makes of it -> 512 map words, the new tiles."""
    m, tiles, i, base = [], [], 0, HALF * odd
    while len(m) < 512:
        o = stream[i]
        i += 1
        p = (o >> 4 & 3) + PAL0 << 10 | PRIO
        if o < 0x40:
            m += [m[-1]] * o
        elif o < 0x80 or o & 0xCF == 0xC0:
            if o < 0x80:
                a, b, c, ms = o & 15, stream[i], 0, [stream[i + 1:i + 9], bytes(8)]
                i += 9
            else:
                a, b, c, ms = stream[i] >> 4, stream[i] & 15, stream[i + 1], [stream[i + 2:i + 10], stream[i + 10:i + 18]]
                i += 18
            t = np.full((8, 8), a, np.uint8)
            for v, q in zip((b, c), ms):
                t[np.unpackbits(np.frombuffer(q, np.uint8)[:, None], axis=1) > 0] = v
            tiles.append(planar(t))
            m.append(base + len(tiles) - 1 | p)
        elif o < 0xC0:
            m.append(SOLID + (o & 15) | (p if o & 15 else 0))
        elif o & 0xCF == 0xC1:
            tiles.append(stream[i:i + 32])
            i += 32
            m.append(base + len(tiles) - 1 | p)
        else:
            m.append(stream[i] | stream[i + 1] << 8)
            i += 2
    assert i == len(stream)
    return m, tiles


def sheet(ims, cols, path, scale=1):
    h, w = ims[0].shape[:2]
    out = np.zeros((-(-len(ims) // cols) * h, cols * w, 3), np.uint8)
    for i, m in enumerate(ims):
        out[i // cols * h:i // cols * h + h, i % cols * w:i % cols * w + w] = np.clip(m, 0, 255)
    Image.fromarray(out).resize((cols * w * scale, out.shape[0] * scale), 0).save(path)


def main():
    if sys.argv[1] == "join":
        return join(sys.argv[2], sys.argv[3:])
    v = Valley(sys.argv[1])
    if sys.argv[2].endswith(".png"):
        ims = []
        for b in map(float, sys.argv[3:]):
            p = v.f.picture(b)
            im, so = v.picture(p)
            back = v.st.picture(p, bare=True)[0][TOP:TOP + H]
            ims.append(np.where(so[..., None], im, back))
        sheet(ims, 4, sys.argv[2], 2)
        return
    record(v, sys.argv[2], *map(int, sys.argv[3:]))


def stamp(f):
    """What the recording was made for: if one of these numbers changes, it has to be made again."""
    a, b = (f.picture(q) for q in f.taped)
    return np.stack([np.floor(f.x[a:b]), np.floor(f.y[a:b]), np.round(-f.heading[a:b] * 1024 / 360) % 1024, np.round(f.alt[a:b] * 16), np.round(f.nose[a:b])], 1).astype(int)


def record(v, out, part=0, parts=1):
    """Every picture, its bytes tried against `decode`, into one file, not packed yet (`join`). (Its colours lean on the one before: a part
    begins some pictures early.)"""
    n = v.b - v.a
    a, b = n * part // parts, n * (part + 1) // parts
    words, streams, news, hurt, lab = [], [], [], 0, []
    for k in range(max(0, a - 6), b):
        im, so = v.picture(v.a + k)
        ix, cols, lab = own_colours(im, so, lab)
        w, st, new, h = encode(ix, cols, lab, k & 1, LAST if n - k <= FEW else TILES)
        if k < a:
            continue
        m, t = decode(st, k & 1)
        assert len(m) == 512 and len(t) == new
        plain = np.asarray(w, "<u2").tobytes() + st
        assert len(plain) <= LZ.BUF and new <= 240 + 54      # (scene.gsu: where they stand)
        words.append(w)
        streams.append(plain)
        news.append(new)
        hurt += h
        if k % 28 == 0:
            print(f"picture {v.a + k}: {len(cols)} colours, {new} new tiles, {len(plain)} B, {h} tiles touched", flush=True)
    size = [len(q) for q in streams]
    print(f"{len(size)} pictures: {sum(size) / 1024:.0f} KB, most {max(size)} B, {max(news)} tiles; {hurt} tiles of {512 * len(size)} touched")
    np.savez_compressed(out, stamp=stamp(v.f), stream=np.frombuffer(b"".join(streams), np.uint8), size=np.array(size), new=np.array(news))


# lines of the console's chip an entry of the stream takes (the cart core on all 350 pictures; the fit is right within 2 or 3): a cell
# more of a run, two colours, one, three, a tile as it is, a map word. Three colours are the dearest: as it is, a tile takes 14 bytes more and less time
COST, QUICK = dict(run=.26, two=.85, one=.41, three=1.51, whole=1.23, word=.52), 390


def quicker(st):
    """The same tiles in less time: as many of the three-coloured ones as it takes are sent as they are."""
    ops, i = [], 0
    while i < len(st):
        kind, n = ("run", 1) if st[i] < 64 else ("two", 10) if st[i] < 128 else ("one", 1) if st[i] < 192 else ("word", 3) if st[i] == 0xC2 else ("whole", 33) if st[i] & 1 else ("three", 19)
        ops.append((kind, st[i:i + n]))
        i += n
    line = sum(COST[k] * (b[0] if k == "run" else 1) for k, b in ops)
    size = len(st) + 128
    for j, (kind, b) in enumerate(ops):
        if line <= QUICK or size + 14 > LZ.BUF - 16:
            break
        if kind == "three":
            bit = lambda q: np.unpackbits(np.frombuffer(q, np.uint8)[:, None], axis=1)      # noqa: E731
            t = np.where(bit(b[11:19]) > 0, b[2], np.where(bit(b[3:11]) > 0, b[1] & 15, b[1] >> 4)).astype(np.uint8)
            ops[j] = "whole", bytes((b[0] | 1,)) + planar(t)
            line, size = line - COST["three"] + COST["whole"], size + 14
    return b"".join(b for _, b in ops)


def join(out, parts):
    """The parts as one, packed: each picture with the one before it to copy from."""
    z = [np.load(p) for p in parts]
    s, size, new = (np.concatenate([q[k] for q in z]) for k in ("stream", "size", "new"))
    at, last, packed = np.cumsum([0, *size]), b"", []
    for k, (a, b) in enumerate(zip(at, at[1:])):
        was = s[a:b].tobytes()
        plain = was[:128] + quicker(was[128:])
        (m0, t0), (m1, t1) = decode(was[128:], k & 1), decode(plain[128:], k & 1)
        assert list(m0) == list(m1) and all(bytes(x) == bytes(y) for x, y in zip(t0, t1)) and len(t0) == len(t1)
        q = LZ.pack(plain, last)
        assert LZ.unpack(q, last) == plain
        packed.append(q + bytes(len(q) & 1))
        last = plain
    size = [len(q) for q in packed]
    print(f"{len(size)} pictures: {sum(size) / 1024:.0f} KB, most {max(size)} B")
    np.savez_compressed(out, stamp=z[0]["stamp"], stream=np.frombuffer(b"".join(packed), np.uint8), size=np.array(size), new=new)


if __name__ == "__main__":
    main()
