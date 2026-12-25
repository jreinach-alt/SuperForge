"""models.py - what stands, hangs and flies in the valley, as meshes in px
(x right, y up, z ahead), drawn by arithmetic. Faces are in paint order as seen
from behind and above; convex parts need no order."""
from __future__ import annotations

import math

import numpy as np

import scene_ref as S

TAU = math.tau


class Kit:
    def __init__(self):
        self.v, self.f = [], []

    def vert(self, p):
        p = tuple(round(float(c), 3) for c in p)
        if p not in self.v:
            self.v.append(p)
        return self.v.index(p)

    def face(self, ramp, pts, inside):
        """Wound to face away from `inside`."""
        pts = [np.array(p, float) for p in pts]
        n = np.cross(pts[1] - pts[0], pts[2] - pts[0])
        if n @ (pts[0] - np.array(inside, float)) < 0:
            pts = pts[::-1]
        self.f.append((ramp, *[self.vert(p) for p in pts]))

    def hull(self, ramps, p, q, mid):
        n = len(p)
        for i in range(n):
            self.face(ramps[i % len(ramps)], [p[i], p[(i + 1) % n], q[(i + 1) % n], q[i]], mid)

    def mesh(self, name):
        return S.make(name, self.v, self.f)


WING_LEAN = math.radians(16)


PLANE = 14.0                            # half its span, camera px: 33 px on the screen


def biplane(s=PLANE):
    """A two-winged tourer: all red but for its cream wing tips and dark nose. (With
    cream wings it was lost over the golden fields.) s = half its span."""
    k = Kit()
    P = lambda x, y, z: (x * s, y * s, z * s)                                    # noqa: E731
    sec = lambda x, y0, y1, z: [P(-x, y0, z), P(x, y0, z), P(x, y1, z), P(-x, y1, z)]   # noqa: E731
    BACK, DOWN, UP = P(0, 0, 9), P(0, -9, 0), P(0, 9, 0)

    def wing(y, z, half, chord, dih):
        th = -.04
        for g in (-1, 1):
            i0, i1 = P(0, y, z + chord), P(0, y, z)
            t0, t1 = P(g * half * .74, y + dih * .74, z + chord * .92), P(g * half * .74, y + dih * .74, z + .02)
            o0, o1 = P(g * half, y + dih, z + chord * .86), P(g * half, y + dih, z + .05)
            lo = lambda p: (p[0], p[1] + th * s, p[2])                           # noqa: E731
            k.face("red", [i0, i1, t1, t0], DOWN)
            k.face("snow", [t0, t1, o1, o0], DOWN)
            if y > 0:
                k.face("cliff", [i0, i1, o1, o0], UP)

    def strut(x0, y0, z0, x1, y1, z1, w=.034):
        k.face("rock", [P(x0, y0, z0), P(x0 + w, y0, z0), P(x1 + w, y1, z1), P(x1, y1, z1)], BACK)
    wing(-.16, .04, .84, .34, .05)
    for g in (-1, 1):
        strut(g * .62, -.13, .20, g * .64, .30, .24, .045)
    n, b, e = sec(.12, -.14, .13, .60), sec(.12, -.15, .16, -.14), sec(.035, .00, .08, -.86)
    k.hull(["cliff"], n, b, P(0, 0, .2))
    wing(.33, .08, 1.0, .36, .03)
    k.face("dark", [P(-.075, .165, .02), P(.075, .165, .02), P(.065, .165, -.13), P(-.065, .165, -.13)], DOWN)
    k.hull(["red"], b, e, P(0, .03, -.5))
    k.face("red", e, (0, 0, 0))
    for g in (-1, 1):
        tp = [P(0, .07, -.60), P(0, .07, -.88), P(g * .38, .08, -.86), P(g * .32, .08, -.66)]
        k.face("red", tp, DOWN)
        k.face("cliff", tp, UP)
    fin = [P(0, .07, -.58), P(0, .34, -.80), P(0, .34, -.94), P(0, .07, -.90)]
    k.face("red", fin, P(9, 0, 0))
    k.face("red", fin, P(-9, 0, 0))
    m = k.mesh("biplane")
    # the wings answer the light as if they were vaulted: each half leans a little
    # outward, so one catches it as the other loses it, and a bank moves both
    c, t = math.cos(WING_LEAN), math.sin(WING_LEAN)
    for q, (rp, n, idx) in enumerate(m.faces):
        side = sum(m.verts[i][0] for i in idx)
        if n[1] > 56 and abs(side) > 40 * len(idx):
            g = 1 if side > 0 else -1
            m.faces[q] = (rp, (round(n[0] * c + g * n[1] * t), round(n[1] * c - g * n[0] * t), n[2]), idx)
    return m


def shade(s=PLANE * .95):
    """The plane's shadow: wings and body, flat on whatever is below; every other
    pixel of it is left out, so that the ground shows through."""
    k = Kit()
    for x, z0, z1 in ((.62, .06, .24), (.08, -.62, .42)):
        k.face("shadow", [(-x * s, 0, z0 * s), (x * s, 0, z0 * s), (x * s, 0, z1 * s), (-x * s, 0, z1 * s)], (0, -9, 0))
    return k.mesh("shade")


def propeller(turn=0, s=PLANE):
    """Its two blades, `turn` of four; the plane's own mesh space."""
    k = Kit()
    a = turn * math.pi / 4 + .3
    for t in (a, a + math.pi):
        c, d = math.cos(t), math.sin(t)
        k.face("dark", [(0, 0, .66 * s), ((.56 * c - .055 * d) * s, (.56 * d + .055 * c) * s, .66 * s), ((.56 * c + .055 * d) * s, (.56 * d - .055 * c) * s, .66 * s)], (0, 0, 9 * s))
    return k.mesh(f"prop{turn}")


def balloon_far(a="red", b="snow", name="balloon_far", r=22.0):
    """The same at a distance: six gores, two rows, and a block of a basket."""
    k = Kit()
    N = 6
    ring = lambda rr, y: [(rr * r * math.cos(TAU * i / N), y * r, rr * r * math.sin(TAU * i / N)) for i in range(N)]   # noqa: E731
    k.face("rock", [(-.17 * r, -1.62 * r, 0), (.17 * r, -1.62 * r, 0), (.17 * r, -1.36 * r, 0), (-.17 * r, -1.36 * r, 0)], (0, -1.5 * r, 9 * r))
    p, q = ring(.98, .12), ring(.52, .86)
    for i in range(N):
        k.face(a if i & 1 else b, [(0, -1.2 * r, 0), p[i], p[(i + 1) % N]], (0, 0, 0))
    k.hull([b, a], p, q, (0, 0, 0))
    for h in (q[:4], q[3:] + q[:1]):                      # (six corners cannot be cut by three planes)
        k.face(b, h, (0, 0, 0))
    return k.mesh(name)


def balloon(r=22.0, gores=6, a="red", b="snow", name="balloon"):
    """An envelope of `gores` stripes over a wicker basket; r = its radius."""
    k = Kit()
    q = [(-.13, -.13), (.13, -.13), (.13, .13), (-.13, .13)]
    lo, hi = [(x * r, -1.62 * r, z * r) for x, z in q], [(x * 1.15 * r, -1.40 * r, z * 1.15 * r) for x, z in q]
    k.hull(["rock"], lo, hi, (0, -1.5 * r, 0))
    ring = lambda rr, y: [(rr * r * math.cos(TAU * i / gores), y * r, rr * r * math.sin(TAU * i / gores)) for i in range(gores)]   # noqa: E731
    rows = [ring(.20, -1.16), ring(.82, -.52), ring(1.0, .08), ring(.62, .78)]
    for p, t in zip(rows, rows[1:]):
        k.hull([b, a], p, t, (0, 0, 0))
    for i in range(gores):
        k.face(a if i & 1 else b, [rows[-1][i], rows[-1][(i + 1) % gores], (0, .98 * r, 0)], (0, 0, 0))
    return k.mesh(name)


# ---- the chains: a ridge along x, ribs every RIB px round the whole world ------------------
RIB, RIBS = 64, 16
JOINT = 1.0                             # px a piece reaches into the next: no crack between two roundings


def ribs(seed, lo=62, hi=98):
    """What the ridge is at each rib: its crest's height and place, its foot's
    width, where the steep lower slopes end on both sides."""
    r = np.random.default_rng(seed)
    out = []
    for i in range(RIBS):
        high = i % 2 == 0
        h = r.uniform(hi * .86, hi) if high else r.uniform(lo * .72, lo)
        c = 26 * math.sin(TAU * i / RIBS * 2 + seed) + r.uniform(-8, 8)
        w = r.uniform(62, 78) if high else r.uniform(52, 64)
        out.append(dict(h=h, c=c, w=w, a=r.uniform(.36, .52), b=r.uniform(.36, .52), ya=r.uniform(.40, .58), yb=r.uniform(.40, .58)))
    return out


def rib(r, x):
    """South foot, south shoulder, crest, north shoulder, north foot (z north)."""
    c, w, h = r["c"], r["w"], r["h"]
    return [(x, 0, c - w), (x, h * r["ya"], c - w * r["a"]), (x, h, c), (x, h * r["yb"], c + w * r["b"]), (x, 0, c + w)]


def chain(rr, i, name, n=2, far=False):
    """Ribs i .. i + n, their middle in the middle: only the southern side, the
    one that is seen. Far off without the shoulders."""
    k = Kit()
    p = [rib(rr[(i + j) % RIBS], (j - n / 2) * RIB + (JOINT if j == n else -JOINT if j == 0 else 0)) for j in range(n + 1)]
    f, m = 0, 1
    for a, b in zip(p, p[1:]):
        mid = ((a[0][0] + b[0][0]) / 2, 10, (a[2][2] + b[2][2]) / 2)
        if far:
            k.face("snow", [a[f], b[f], b[2]], mid)
            k.face("snow", [a[f], b[2], a[2]], mid)
            continue
        k.face("foot", [a[f], b[f], b[m], a[m]], mid)
        if a[2][1] > b[2][1]:
            k.face("snow", [a[m], b[m], a[2]], mid)
            k.face("rock", [b[m], b[2], a[2]], mid)
        else:
            k.face("rock", [a[m], b[m], b[2]], mid)
            k.face("snow", [a[m], b[2], a[2]], mid)
    return k.mesh(name + "_far" * far)


ARCH = dict(
    lip=[(-104, 0), (-100, 62), (-70, 114), (-10, 138), (66, 118), (98, 58), (104, 0)],
    shoulder=[(-140, 0), (-126, 66), (-92, 128), (-14, 158), (84, 134), (122, 64), (142, 0)],
    crest=[(-168, 70), (-142, 114), (-104, 134), (-30, 180), (80, 148), (134, 96), (170, 72)],
    zl=[27, 24, 21, 18, 21, 24, 28], zs=[56, 38, 44, 28, 42, 36, 56], zc=[4, -5, 3, -4, 4, -3, 0])


def rockarch(low=(), high=()):
    """The ridge itself with a hole worn through: round the hole a steep face,
    a shoulder that juts and draws back, upper slopes to a broken crest. Its
    southern side. `low`, `high`: segments whose two triangles are one face,
    round the hole and up to the crest."""
    k = Kit()
    g = -1
    A = ARCH
    lip = [(x, y, g * z) for (x, y), z in zip(A["lip"], A["zl"])]
    sho = [(x, y, g * z) for (x, y), z in zip(A["shoulder"], A["zs"])]
    cre = [(x, y, z) for (x, y), z in zip(A["crest"], A["zc"])]
    back = [(x, y, -g * z) for (x, y), z in zip(A["lip"], A["zl"])]
    for i in range(len(lip) - 1):
        m = [sum(p[j] for p in (lip[i], lip[i + 1], sho[i], sho[i + 1], back[i], back[i + 1])) / 6 for j in (0, 1)]
        k.face("under", [lip[i], lip[i + 1], back[i + 1], back[i]], (m[0] * 1.3, m[1] * 1.25 + 8, 0))
    for i in range(len(lip) - 1):
        m = (L := lip[i][0] * .55 + lip[i + 1][0] * .55), (lip[i][1] + sho[i + 1][1]) / 2, -g * 30
        a, b, c, d = lip[i], lip[i + 1], sho[i + 1], sho[i]
        if i in low:
            k.face(("cliff", "body")[i % 2], [a, b, c, d], m)
        for rp, t in () if i in low else zip(("cliff", "body") if i % 2 else ("body", "cliff"), ([a, b, c], [a, c, d]) if i % 2 else ([a, b, d], [b, c, d])):
            k.face(rp, t, m)
        a, b, c, d = sho[i], sho[i + 1], cre[i + 1], cre[i]
        if i in high:
            k.face(("snow", "rock")[i % 2], [a, b, c, d], (L, m[1], -g * 60))
        for rp, t in () if i in high else zip(("rock", "snow") if i % 2 else ("snow", "rock"), ([a, b, d], [b, c, d]) if i % 2 else ([a, c, d], [a, b, c])):
            k.face(rp, t, (L, m[1], -g * 60))
    return k.mesh("rockarch")


def rockarch_far():
    """From afar: one ring of broad faces round the hole, the same outline."""
    k = Kit()
    A = ARCH
    lip = [(x, y, -z) for (x, y), z in zip(A["lip"], A["zl"])]
    cre = [(x, y, z) for (x, y), z in zip(A["crest"], A["zc"])]
    cre[0], cre[-1] = (A["shoulder"][0][0] - 14, 0, 0), (A["shoulder"][-1][0] + 14, 0, 0)
    for i in range(len(lip) - 1):
        a, b, c, d = lip[i], lip[i + 1], cre[i + 1], cre[i]
        L, m = a[0] * .55 + b[0] * .55, (a[1] + c[1]) / 2
        k.face(("cliff", "rock", "body", "snow", "rock", "cliff")[i], [a, b, c, d], (L, m, 45))
    return k.mesh("rockarch_far")


GATE_HALF = 52                          # px from the middle of the notch to its rock, at the ground


def gate(far=False, beyond=True):
    """The way out of the valley: the ridge is split to the ground, a tower on either side, two of
    them and no more alike than towers are. Its southern side, and the inner sides of the notch;
    `beyond`: two dark slopes in it, all one sees of the gorge from here."""
    k = Kit()
    if beyond:
        for g in (-1, 1):
            k.face("under", [(g * 60, 0, 40), (g * -8, 0, 40), (g * 60, 158, 40)], (0, 40, 400))
    for g, j in ((-1, 0), (1, 1)):
        lip = [(52, 0, -34), (47 + 4 * j, 74, -27), (55 - 6 * j, 146 - 14 * j, -14), (70, 192 - 22 * j, 0)]
        mid = [(94, 0, -66), (86 + 6 * j, 82, -46), (92, 148, -22)]
        out = [(152, 0, -66), (146, 74 - 6 * j, -38), (158, 88, 0)]
        lip, mid, out = ([(g * x, y, z) for x, y, z in q] for q in (lip, mid, out))
        top = (g * (108 + 8 * j), 176 - 10 * j, 0)
        back = [(x, y, 34) for x, y, _ in lip]
        c = (g * 104, 60, 20)
        if far:
            k.face("cliff", [lip[0], mid[0], mid[2], lip[2]], c)
            k.face("snow", [mid[0], out[0], out[2], mid[2]], c)
            k.face("rock", [lip[2], mid[2], top, lip[3]], c)
            k.face("body", [mid[2], out[2], top], c)
            continue
        k.face("under", [lip[0], lip[1], back[1], back[0]], (g * 200, 60, 0))
        k.face("under", [lip[1], lip[2], back[2], back[1]], (g * 200, 60, 0))
        a, b = ("cliff", "body") if j else ("body", "cliff")
        k.face(a, [lip[0], mid[0], lip[1]], c)
        k.face(b, [mid[0], mid[1], lip[1]], c)
        k.face(b, [lip[1], mid[1], mid[2], lip[2]], c)
        k.face("rock", [lip[2], mid[2], top, lip[3]], c)
        k.face("foot", [mid[0], out[0], out[1], mid[1]], c)
        k.face("snow" if j else "rock", [mid[1], out[1], mid[2]], c)
        k.face("rock" if j else "snow", [out[1], out[2], mid[2]], c)
        k.face("body", [mid[2], out[2], top], c)
    return k.mesh("gate_far" if far else "gate")


S.ramp("deck", [7])
S.ramp("verge", [9])
S.ramp("kerb", [10])                    # its edges and dashes: the pale of the road below, but quiet
S.ramp("worn", [8])                     # and from farther off: a shade beside the asphalt
SPAN, RISE, UP, WIDE = 150, 110, 11, 46  # px: the raised road's level part, each ramp, its height, its width
OVER = [(-SPAN / 2 - RISE, .4), (-SPAN / 2, UP), (SPAN / 2, UP), (SPAN / 2 + RISE, .4)]


def on_deck(k, ramp, a, b, za, zb):
    """A piece of its surface, from a to b along it, za to zb across."""
    up = lambda x: float(np.interp(x, *zip(*OVER)))      # noqa: E731
    k.face(ramp, [(a, up(a), za), (b, up(b), za), (b, up(b), zb), (a, up(a), zb)], (0, -99, 0))


def overpass(far=False):
    """The interchange's raised road, along x, whole: a deck from the ground up and down again, its sides, and in them
    the dark way through for the road below. The deck is a real surface: what drives below is hidden by it, and no
    paint of the ground shows between its edges. From afar it is asphalt and nothing else: ANY line on it that is less than a screen's
    line high breaks up and crawls. The median comes first, `markings` after it."""
    k = Kit()
    x0, x1 = OVER[3][0], OVER[2][0]
    for s in (-1, 1):
        z = s * WIDE / 2
        k.face("under", [(-x0, 0, z), (-x1, UP, z), (x1, UP, z), (x0, 0, z)], (0, 3, 0))
        k.face("dark", [(-24, 0, z), (24, 0, z), (24, UP - 3, z), (-24, UP - 3, z)], (0, 3, 0))
    for (a, _), (b, _) in zip(OVER, OVER[1:]):
        on_deck(k, "deck", a, b, -WIDE / 2, WIDE / 2)
        if not far:
            on_deck(k, "verge", a, b, -2, 2)
    return k.mesh("overpass_far" if far else "overpass")


def markings(side, far=False, ahead=1.0):
    """Half of what is painted on it (all of it had too many corners for one mesh): dashes between the lanes, as long as their
    gaps, and the edges. far: dashes alone, wider, or they were less than a screen's line, and hardly paler than the asphalt.
    ahead: it stands so much nearer to us than the deck, that it is painted after it, and its paint lies so much farther."""
    k = Kit()
    half = 1.6 if far else .9
    for z in (-12.5, 12.5):
        for n in range(6):
            a = side * (8 + 32 * n)                          # (the first of them lies across the middle)
            if side < 0 and n == 0:
                continue
            on_deck(k, "worn" if far else "kerb", a - 8, a + 8, z - half + ahead, z + half + ahead)
    if not far:
        x = sorted(side * q for q in (0, SPAN / 2, SPAN / 2 + RISE))
        for a, b in zip(x, x[1:]):
            for s in (-1, 1):
                on_deck(k, "kerb", a, b, s * (WIDE / 2 - 2) + ahead, s * WIDE / 2 + ahead)
    return k.mesh(f"marks{'LR'[side > 0]}{'_far' if far else ''}")


CAR, GAP, ENGINE = 27, 5, 26              # px: a railway car, what is between two, the engine


def train(name, cars, engine=True, d=8.4, h=9.5):
    """A piece of a train along x, going toward the low end: an engine with a sloping nose and its lamp, and cars, each by
    itself, daylight and a coupling between two. (A mesh has 64 corners at most: the whole train is two of these.) -> the
    mesh, its length."""
    k, b = Kit(), 0
    end = lambda x, y, to: k.face("dark", [(x, 1, -d / 2), (x, 1, d / 2), (x, y, d / 2), (x, y, -d / 2)], (to, 4, 0))      # noqa: E731
    if engine:
        a, b = 0, ENGINE
        for s in (-1, 1):
            k.face("red", [(a, 1, s * d / 2), (b, 1, s * d / 2), (b, h, s * d / 2), (a + 8, h, s * d / 2), (a, 5, s * d / 2)], (a + 13, h / 2, 0))
        k.face("dark", [(a, 5, -d / 2), (a, 5, d / 2), (a + 8, h, d / 2), (a + 8, h, -d / 2)], (b, 0, 0))
        end(b, h, a)
        k.face("lamp", [(a - .2, 2, -2), (a - .2, 2, 2), (a - .2, 4.4, 2), (a - .2, 4.4, -2)], (b, 3, 0))
        k.face("snow", [(a + 8, h, -d / 2), (b, h, -d / 2), (b, h, d / 2), (a + 8, h, d / 2)], (a + 13, 0, 0))
    for _ in range(cars):
        k.face("dark", [(b, 2.2, -1.2), (b + GAP, 2.2, -1.2), (b + GAP, 2.2, 1.2), (b, 2.2, 1.2)], (b, -9, 0))
        a, b = b + GAP, b + GAP + CAR
        end(a, h - 1, b)
        end(b, h - 1, a)
        for rp, x0, x1, y0, y1 in (("red", a, b, 1, h - 1), ("lamp", a + 2.5, b - 2.5, 4, 6.8)):
            for s in (-1, 1):
                k.face(rp, [(x0, y0, s * d / 2), (x1, y0, s * d / 2), (x1, y1, s * d / 2), (x0, y1, s * d / 2)], ((a + b) / 2, h / 2, 0))
        k.face("snow", [(a, h - 1, -d / 2), (b, h - 1, -d / 2), (b, h - 1, d / 2), (a, h - 1, d / 2)], ((a + b) / 2, 0, 0))
    k.v = [(round(x - b / 2, 3), y, z) for x, y, z in k.v]      # (0 is its middle: a thing's place is what it is sorted by)
    return k.mesh(name), b


def tower_far(h=46.0):
    k = Kit()
    N = 5
    ring = lambda r, y: [(r * math.cos(TAU * (i + .5) / N), y, r * math.sin(TAU * (i + .5) / N)) for i in range(N)]   # noqa: E731
    a, b, c = ring(6.5, 0), ring(4.6, h * .5), ring(4.0, h * .76)
    k.hull(["snow"], a, b, (0, h * .3, 0))
    k.hull(["red"], b, c, (0, h * .3, 0))
    k.hull(["lamp"], c, ring(3.4, h * .92), (0, h * .8, 0))
    for i in range(N):
        k.face("red", [ring(4.4, h * .92)[i], ring(4.4, h * .92)[(i + 1) % N], (0, h * 1.05, 0)], (0, h * .85, 0))
    return k.mesh("tower_far")


def beam():
    """The lighthouse's light: a flat blade from the lantern outward, along z."""
    k = Kit()
    for r, a, b in (("lamp", (3, 1.2), (34, 4)), ("ember", (34, 4), (74, 8.5))):
        k.face(r, [(-a[1], 0, a[0]), (a[1], 0, a[0]), (b[1], 0, b[0]), (-b[1], 0, b[0])], (0, -9, 0))
    return k.mesh("beam")


def tower(h=46.0):
    """The lighthouse."""
    k = Kit()
    N = 6
    ring = lambda r, y: [(r * math.cos(TAU * (i + .5) / N), y, r * math.sin(TAU * (i + .5) / N)) for i in range(N)]   # noqa: E731
    rows = [ring(6.5, 0), ring(5.4, h * .28), ring(4.6, h * .52), ring(4.0, h * .74)]
    for n, (p, q) in enumerate(zip(rows, rows[1:])):
        k.hull(["red" if n == 1 else "snow"], p, q, (0, h * .3, 0))
    k.hull(["lamp"], ring(3.2, h * .76), ring(3.2, h * .90), (0, h * .8, 0))
    c = ring(4.2, h * .90)
    for i in range(N):
        k.face("red", [c[i], c[(i + 1) % N], (0, h * 1.04, 0)], (0, h * .85, 0))
    return k.mesh("tower")


# the city's, the hills' and the trees' own ramps; two entries of the solids' palette are the haze's (9, 10)
for _n, _e in dict(snow=[2, 3, 4, 5, 6], rock=[1, 7, 7, 8, 8], foot=[7, 2, 8, 3, 3, 4], cliff=[1, 7, 7, 8, 8, 2], body=[7, 7, 8, 2, 3, 3], town=[7, 7, 8, 3, 4], tree=[7, 7, 8]).items():
    S.ramp(_n, _e)


# ---- the film's: city, harbour, farms, hills, village -----------------------------------------------
def box(k, x0, x1, y0, y1, z0, z1, front="town", side="town", top="snow"):
    m = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
    k.face(front, [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], m)
    for x in (x0, x1):
        k.face(side, [(x, y0, z0), (x, y0, z1), (x, y1, z1), (x, y1, z0)], m)
    if top:
        k.face(top, [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], m)


def block(name, w, h, d, rows=3, step=None, lit=()):
    """A tall house of the city: a box, perhaps a smaller one on it, whole rows of windows as strips."""
    k = Kit()
    box(k, -w / 2, w / 2, 0, h, -d / 2, d / 2)
    if step:
        box(k, -w * .3, w * .3, h, h * step, -d * .3, d * .3)
    for i in range(rows):
        y, x1 = h * (i + .5) / rows, w * (.1 if i % 2 else .4)
        k.face("lamp" if i in lit else "dark", [(-w * .4, y, -d / 2 - .2), (x1, y, -d / 2 - .2), (x1, y + h * .09, -d / 2 - .2), (-w * .4, y + h * .09, -d / 2 - .2)], (0, y, 0))
    return k.mesh(name)


def house(name, w=26, h=13, d=20, roof=11, body="town", top="snow", church=False, lit=2):
    k = Kit()
    m = 0, h / 2, 0
    box(k, -w / 2, w / 2, 0, h, -d / 2, d / 2, body, body, None)
    for s in (-1, 1):                                          # its gable to the front
        k.face(top, [(0, h + roof, -d / 2 - 2), (0, h + roof, d / 2 + 2), (s * (w / 2 + 3), h - 2, d / 2 + 2), (s * (w / 2 + 3), h - 2, -d / 2 - 2)], m)
    k.face(body, [(-w / 2, h, -d / 2), (w / 2, h, -d / 2), (0, h + roof, -d / 2)], m)
    for x in (-w * .26, w * .26)[:lit]:
        k.face("lamp", [(x - 3, h * .34, -d / 2 - .3), (x + 3, h * .34, -d / 2 - .3), (x + 3, h * .8, -d / 2 - .3), (x - 3, h * .8, -d / 2 - .3)], m)
    if church:
        z = -d / 2 - 6
        box(k, -5, 5, 0, 38, z - 5, z + 5, body, body, None)
        q = [(6, 38, z + 6), (-6, 38, z + 6), (-6, 38, z - 6), (6, 38, z - 6)]
        for i in range(4):
            k.face("snow", [q[i], q[(i + 1) % 4], (0, 66, z)], (0, 40, z))
        k.face("dark", [(-2, 26, z - 5.4), (2, 26, z - 5.4), (2, 33, z - 5.4), (-2, 33, z - 5.4)], (0, 20, z))      # (its light is a `pane`)
    return k.mesh(name)


def pane(name, w, h, y, z):
    """A window by itself: one that goes on and off."""
    k = Kit()
    k.face("lamp", [(-w, y, z), (w, y, z), (w, y + h, z), (-w, y + h, z)], (0, y, z + 50))
    return k.mesh(name)


def again(m):
    """The same with ramps under a name of their own: the village comes so long after the farms that its ramps are not
    the farms' ones, kept all the way, but new ones in their places (pool.py)."""
    for q in ("town", "lamp", "tree"):
        S.RAMP.setdefault(q + "2", S.RAMP[q])
    m.faces[:] = [(r + "2" if r in ("town", "lamp", "tree") else r, n, i) for r, n, i in m.faces]
    return m


def cottage(name, w, h, d, roof, body="town", top="snow"):
    """`house` from afar: its front in one piece, the eaves on the walls, both windows in one."""
    k = Kit()
    m, z = (0, h / 2, 0), d / 2
    wall = lambda s, e: [(s * w / 2, 0, e * z), (s * w / 2, h, e * z)]      # noqa: E731
    k.face(body, [*wall(-1, -1), (0, h + roof, -z), *wall(1, -1)[::-1]], m)
    for s in (-1, 1):
        k.face(body, [*wall(s, -1), *wall(s, 1)[::-1]], m)
        k.face(top, [(0, h + roof, -z), (0, h + roof, z), (s * w / 2, h, z), (s * w / 2, h, -z)], m)
    k.face("lamp", [(-w * .3, h * .34, -z - .3), (w * .3, h * .34, -z - .3), (w * .3, h * .7, -z - .3), (-w * .3, h * .7, -z - .3)], m)
    return k.mesh(name)


def homes(far=False):
    """The village's: a cottage, one with a red roof, a long one, the church (its window is dark: `pane`)."""
    three = [("cot0", 24, 12, 26, 11, "town", "snow"), ("cot1", 28, 13, 24, 12, "town", "red"), ("cot2", 38, 12, 22, 10, "town", "snow")]
    if far:
        return [*(again(cottage(n + "f", *q)) for n, *q in three), None]
    return [*(again(house(*q)) for q in three), again(house("church", 24, 15, 40, 13, "town", "snow", church=True))]


def ship():
    """A coaster, along z."""
    k = Kit()
    bow, w, h = 62, 11, 11
    deck = [(-w, h, -58), (w, h, -58), (w, h, 34), (0, h + 4, bow), (-w, h, 34)]
    keel = [(-w * .8, 0, -56), (w * .8, 0, -56), (w * .8, 0, 32), (0, 0, bow - 8), (-w * .8, 0, 32)]
    k.hull(["dark", "red", "red", "red", "red"], keel, deck, (0, 4, 0))
    k.face("snow", deck, (0, -9, 0))
    box(k, -8, 8, h, h + 17, -50, -30, "snow", "snow", "snow")
    k.face("lamp", [(-6, h + 10, -50.4), (6, h + 10, -50.4), (6, h + 13, -50.4), (-6, h + 13, -50.4)], (0, h, 0))
    box(k, -3.5, 3.5, h + 17, h + 29, -44, -36, "red", "red", "dark")
    k.face("dark", [(-1, h, 8), (1, h, 8), (1, h + 34, 8), (-1, h + 34, 8)], (0, h, 60))
    return k.mesh("ship")


def crane():
    k = Kit()
    for a in ([(-9, 0, 0), (-6, 0, 0), (-1, 44, 0), (-3, 44, 0)], [(6, 0, 0), (9, 0, 0), (3, 44, 0), (1, 44, 0)], [(-34, 50, 0), (16, 43, 0), (16, 47, 0), (-34, 52, 0)]):
        k.face("dark", a, (0, 20, 60))
    return k.mesh("crane")


def pines(seed, n=5):
    r = np.random.default_rng(seed)
    k = Kit()
    z = r.uniform(-14, 14, n)
    for i in np.argsort(-z):
        x, h = (i - n / 2) * 11 + r.uniform(-3, 3), r.uniform(17, 27)
        k.face("tree", [(x - h * .27, 0, z[i]), (x, 0, z[i]), (x, h, z[i])], (0, 5, 99))
        k.face("dark", [(x, 0, z[i]), (x + h * .27, 0, z[i]), (x, h, z[i])], (0, 5, 99))
    return k.mesh(f"pines{seed}")


# the hills are the land itself, risen: its two colours in the light, violet in the shade only
S.ramp("turf", [7, 2, 2, 3, 3, 3])
S.ramp("face", [7, 7, 7, 8, 8, 8, 9])   # the valley's walls, as the recorded ones are
S.ramp("gloom", [7])
S.ramp("ink", [1])                      # black: a cell full of it costs no tiles
S.ramp("brow", [7, 7, 2, 2, 3, 4])


def spur(seed, side, length=330, h=40, pines_=5, snow=0.0, steep=.55, rock=False):
    """A ridge that runs down toward us and to the way: its toe at x = 0, its back rising outward (side: +1 to the
    right). In front a lower and an upper row of slopes; pines along its back and down its side."""
    g = np.random.default_rng(seed)
    k = Kit()
    n = 6
    x = np.array([0, .13, .31, .52, .76, 1.0]) * length + np.r_[0, g.uniform(-.03, .03, n - 2), 0] * length
    y = np.array([.02, .36, .60, 1.0, .82, .97]) * h * np.r_[1, g.uniform(.9, 1.12, n - 1)]
    z = x * .16 + np.where(np.arange(n) % 2, 1, -1) * g.uniform(.05, .10, n) * length * .5
    crest = [(side * a, b, c) for a, b, c in zip(x, y, z)]
    foot = [(side * (a - (14 if i == 0 else 0)), 0, c - 10 - steep * b * g.uniform(.85, 1.2)) for i, (a, b, c) in enumerate(zip(x, y, z))]
    cut = [.55 if i % 2 else .42 for i in range(n)]
    mid = [tuple(p + (q - p) * f for p, q in zip(a, b)) for a, b, f in zip(foot, crest, cut)]
    mid = [(a, b * (1.12 if i % 2 else .95), c) for i, (a, b, c) in enumerate(mid)]
    lo, hi = ("rock", "cliff") if rock else ("turf", "brow")
    for i in range(n - 1):
        inside = side * (x[i] + x[i + 1]) / 2, -h, 200
        k.face(lo, [foot[i], foot[i + 1], mid[i + 1], mid[i]], inside)
        k.face("snow" if (y[i] + y[i + 1]) / 2 > h * (1 - snow) else hi, [mid[i], mid[i + 1], crest[i + 1], crest[i]], inside)
    for i in range(pines_):                                     # on its back, and some on the slope
        f = (i + g.uniform(.2, .8)) / pines_ * (n - 1.3) + .35
        a = int(f)
        u = f - a
        p = [crest[a][q] * (1 - u) + crest[a + 1][q] * u for q in range(3)]
        if i % 3 == 2:
            m = [mid[a][q] * (1 - u) + mid[a + 1][q] * u for q in range(3)]
            p = m
        t = g.uniform(11, 17) * (.8 if rock else 1)
        k.face("tree", [(p[0] - t * .3, p[1] - 2, p[2] - 1), (p[0] + t * .3, p[1] - 2, p[2] - 1), (p[0], p[1] + t, p[2] - 1)], (p[0], p[1], p[2] + 60))
    return k.mesh(f"spur{seed}")


def cliff(name, seed, side, length, h0, h1, cap=False, night=False, n=1, u1=0.0, ledge=True, front=130):
    """A piece of the valley's wall, along the way: its foot at x = 0 (u1 px farther out at its far end), h0 high where it begins and h1 where it
    ends. Rubble, a face, a ledge, a broken upper part; `cap`: one sees its top from above. `night`: one black face."""
    g = np.random.default_rng(seed)
    k = Kit()
    t = np.linspace(0, 1, n + 1)
    z = t * length + np.r_[0, g.uniform(-.12, .12, n - 1) * length / n, 0]
    fold = np.where(np.arange(n + 1) % 2, 1, -1) * g.uniform(5, 11, n + 1) * np.r_[0, np.ones(n - 1), 0] + t * u1
    h = (h0 + (h1 - h0) * t) * np.r_[1, g.uniform(*((.92, 1.42) if night else (1.04, 1.2)), n - 1), 1]
    row = lambda x, f: [(side * (a + x), b * e, c) for a, b, c, e in zip(fold, h, z, np.broadcast_to(f, n + 1))]      # noqa: E731
    if night:                                               # a broken crest: each piece rises and falls
        h = (h0 + (h1 - h0) * t) * np.interp(t, [0, .34, .7, 1], [.74, 1.24, 1.02, 1.0]) * np.r_[1, g.uniform(.94, 1.1, n - 1), 1]
    rows = [row(-8, 0), row(8, .58), row(20, .63), row(32, 1)] if not night else [row(0, 0), row(24, 1)]
    ramps = ("face", "snow" if side < 0 else "brow", "face") if not night else ("ink",)
    if not night and not ledge:
        rows, ramps = [rows[0], rows[3]], ("face",)
    foot, crest = rows[0][0], rows[-1][0]                    # its front, across the way: without it one looks in behind the wall, and between it and the last
    if front:
        k.face("ink" if night else "face", [foot, crest, (crest[0] + side * front, crest[1] * .92, crest[2]), (foot[0] + side * front, 0, foot[2])], (side * front / 2, h[0] / 2, 400))
    if cap:
        rows.append([(a + side * 130, b * .92, c) for a, b, c in rows[-1]])
        ramps += ("turf",)
    for j, (p, q) in enumerate(zip(rows, rows[1:])):
        for i in range(n):
            up = cap and j == len(rows) - 2
            ramp_ = ramps[j]
            a, b = p[i + 1], q[i + 1]
            if night and i < n - 1:                         # a little into the next one: cut by the near plane, the two would part by a dot
                a, b = (tuple(v + (v - u) * 5 / length for u, v in zip(o, e)) for o, e in ((p[i], a), (q[i], b)))
            k.face(ramp_, [p[i], a, b, q[i]], (side * (400 if not up else 60), (-h[i] if up or j == 1 and ledge and not night else h[i] * .4), length / 2))
    return k.mesh(name)


def flare():
    """What flashes on the plane when the lighthouse finds it: a star that lies in its wings' plane, longer behind the way it runs
    (to the right) than before it, with a white heart. (Its record is
    lifted to the brightest shade: the last of either ramp.)"""
    k, ahead = Kit(), (0, 0, 50)                            # (one sees it from behind)
    for rp, l, r, up, w in (("lamp", 16, 13, 10, 1.9), ("snow", 9, 7, 5, 1.1)):
        k.face(rp, [(-l, 0, 0), (0, w, 0), (r, 0, 0), (0, -w, 0)], ahead)
        k.face(rp, [(-w, 0, 0), (0, up, 0), (w, 0, 0), (0, -up, 0)], ahead)
    hexa = [(2.7 * math.cos(math.tau * i / 6), 2.7 * math.sin(math.tau * i / 6), 0) for i in range(6)]
    k.face("snow", hexa[:4], ahead)
    k.face("snow", hexa[3:] + hexa[:1], ahead)
    return k.mesh("flare")


def door():
    """The ridge across the valley with a hole worn through it: `ARCH`'s own outline, thick, a face from the hole's lip up to the broken
    crest, and the hole's inside; black, a few faces a shade less. It goes on to both sides, out of sight."""
    k, A = Kit(), ARCH
    lip = [(.80 * x, .80 * y, -.9 * z) for (x, y), z in zip(A["lip"], A["zl"])]
    cre = [(.80 * x, .78 * y if abs(x) < 130 else 106, z - 6) for (x, y), z in zip(A["crest"], A["zc"])]
    back = [(x, y, -z) for x, y, z in lip]
    for i in range(6):
        m = [sum(p[j] for p in (lip[i], lip[i + 1], cre[i], cre[i + 1])) / 4 for j in (0, 1)]
        k.face("gloom" if i in (0, 2, 4) else "ink", [lip[i], lip[i + 1], back[i + 1], back[i]], (m[0] * 1.3, m[1] * 1.25 + 8, 0))
        k.face("ink", [lip[i], lip[i + 1], cre[i + 1], cre[i]], (m[0], m[1], 60))
    return k.mesh("door")


def peak(seed, w=120, h=120, snow=.5):
    """One bold mountain, its front: four ribs, a broken snow line."""
    g = np.random.default_rng(seed)
    k = Kit()
    base = [(-w, 0, 20), (-w * .45, 0, -w * .5), (w * .2, 0, -w * .62), (w * .75, 0, -w * .3), (w, 0, 30)]
    top = (g.uniform(-.1, .15) * w, h, 10)
    line = [snow + (.13 if i % 2 else -.1) for i in range(5)]
    edge = [tuple(v + (t - v) * f for v, t in zip(p, top)) for p, f in zip(base, line)]
    for i in range(4):
        k.face("foot" if i % 2 else "body", [base[i], base[i + 1], edge[i + 1], edge[i]], (0, 0, 60))
        k.face("snow", [edge[i], edge[i + 1], top], (0, 0, 60))
    return k.mesh(f"peak{seed}")
