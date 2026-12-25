"""The art of IRONWORKS: every texture, solid, pose and icon, made from numbers in this file.
No picture is read and nothing here copies another game.

    TEXTURES = {name: rgb or (rgb, mask)}                      0-255 (h, w, 3); mask False = hole
    MODELS   = {name: {pose: [(texture, [(x, y, z, s, t, light), ...]), ...]}}
    POINTS   = {name: {"muzzle": (x, y, z)}}
    ICONS    = {name: colour numbers of the frame}

Enemies and things are in quarters of a world unit, stand on y = 0 and look towards +z; guns are
in view space (x right, y up, z forward, the eye at 0). Corners run clockwise seen from the front.
Light is baked, from above. How a solid is made: Solid, below.
"""
import math

import numpy as np

TEXTURES, MODELS, POINTS, ICONS = {}, {}, {}, {}
# The widest a bright effect may stand on the screen, as half its width in pixels. Close by, make the sprite
# smaller, never larger: half width in the world = min(its own, MOST * distance / 140). A burst is then at most
# a fifth of the picture, however near the barrel stood; and of two bursts at once the second waits 10 pictures.
MOST = dict(burst0=40, burst1=40, burst2=44, burst3=48, orb=30, flash_t=18, flash_b=28)

# ---- painting --------------------------------------------------------------------------------------

_rng = np.random.default_rng(1871)
SOOT, IRON, PALE, BONE = (30, 27, 25), (84, 90, 94), (150, 166, 152), (206, 198, 164)
BRASS, RUST, OXIDE, TEAL = (200, 146, 64), (150, 60, 30), (110, 56, 32), (44, 150, 136)
YELLOW, CREAM, LEATHER, COPPER = (222, 164, 34), (234, 220, 180), (112, 72, 46), (206, 112, 58)
FIRE = ((150, 26, 6), (244, 84, 8), (255, 176, 30), (255, 248, 200))
ICE = ((6, 60, 66), (24, 168, 172), (120, 240, 232), (240, 255, 250))


def grid(w, h):
    y, x = np.mgrid[:h, :w]
    return x, y


def grain(w, h, amount=.07, cells=4):
    """Coarse mottling: a surface that is neither a flat tone nor a shimmer."""
    g = _rng.normal(0, 1, (h // cells + 2, w // cells + 2))
    x, y = grid(w, h)
    fx, fy = x / cells, y / cells
    i, j = fx.astype(int), fy.astype(int)
    u, v = fx - i, fy - j
    return 1 + amount * ((g[j, i] * (1 - u) + g[j, i + 1] * u) * (1 - v) + (g[j + 1, i] * (1 - u) + g[j + 1, i + 1] * u) * v)


def flat(w, h, colour, amount=.07, cells=4):
    return np.array(colour, float) * grain(w, h, amount, cells)[:, :, None]


def edge(t, light=1.35, dark=.5):
    """Lit above and left, dark below and right."""
    t[0] *= light
    t[:, 0] *= light
    t[-1] *= dark
    t[:, -1] *= dark
    return t


def rivet(t, x, y, colour=None):
    c = t[y, x].copy() if colour is None else np.array(colour, float)
    t[y:y + 3, x:x + 3] = c * .45
    t[y:y + 2, x:x + 2] = np.minimum(255, c * 1.6 + 24)


def chips(t, under, share, cells=4):
    """Worn paint: what lies under it shows in patches with a lit lower lip."""
    h, w = t.shape[:2]
    m = grain(w, h, 1, cells) - 1 > share
    t[m] = (np.array(under, float) * grain(w, h, .15, 2)[:, :, None])[m]
    t[np.roll(m, 1, 0) & ~m] *= 1.25
    return t


def stripes(w, h, a, b, pitch=8):
    x, y = grid(w, h)
    return np.where(((x + y) // pitch % 2)[:, :, None] == 1, flat(w, h, a), flat(w, h, b))


def round_(t, across=True):
    """Shade a piece as the side of a pipe."""
    h, w = t.shape[:2]
    x, y = grid(w, h)
    s = (x + .5) / w if across else (y + .5) / h
    return t * (.6 + .62 * np.sin(np.pi * s))[:, :, None]


def lamp(w, h, rings, ground):
    """Rings from the outside in: (share of the half width, colour)."""
    x, y = grid(w, h)
    r = np.hypot((x + .5) / w - .5, (y + .5) / h - .5) * 2
    t = np.array(ground, float) if np.ndim(ground) == 3 else flat(w, h, ground)
    for rad, c in rings:
        t[r < rad] = c
    return t


AT = {}                                 # piece -> (texture, x, y, w, h)


def atlas(name, pieces, size=128, ground=(44, 40, 38)):
    """Lay pieces out on shelves in one texture."""
    x = y = shelf = 0
    a = np.zeros((size, size, 3)) + ground
    for n in sorted(pieces, key=lambda n: (-pieces[n].shape[0], -pieces[n].shape[1])):
        h, w = pieces[n].shape[:2]
        if x + w > size:
            x, y, shelf = 0, y + shelf, 0
        if y + h > size:
            raise ValueError(f"{name}: no room for {n}")
        a[y:y + h, x:x + w] = pieces[n]
        AT[f"{name}.{n}"] = (name, x, y, w, h)
        x, shelf = x + w, max(shelf, h)
    TEXTURES[name] = np.clip(a, 0, 255)


# ---- solids -------------------------------------------------------------------------------------------

SUN = np.array((-.36, .80, .48)) / math.sqrt(.36 ** 2 + .8 ** 2 + .48 ** 2)       # an enemy looks to +z


def rot(axis, degrees):
    a = np.array(axis, float) / np.linalg.norm(axis)
    t = math.radians(degrees)
    K = np.array(((0, -a[2], a[1]), (a[2], 0, -a[0]), (-a[1], a[0], 0)))
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


class Face:
    __slots__ = ("p", "uv", "piece", "glow")

    def __init__(self, p, uv, piece, glow=False):
        self.p, self.uv, self.piece, self.glow = np.array(p, float), np.array(uv, float), piece, glow

    @property
    def normal(self):
        n = sum(np.cross(self.p[i] - self.p[0], self.p[i + 1] - self.p[0]) for i in range(1, len(self.p) - 1))
        return n / max(1e-9, np.linalg.norm(n))


class Solid:
    """Faces, each with a piece of its texture; moved part by part, then added to a whole."""

    def __init__(self, name):
        self.name, self.faces = name, []

    def _piece(self, p):
        return p if "." in p else f"{self.name}.{p}"

    def face(self, points, uv, piece, front, glow=False):
        """Corners in any turn; front: roughly where it looks."""
        f = Face(points, uv, self._piece(piece), glow)
        if f.normal @ np.array(front, float) < 0:
            f = Face(points[::-1], uv[::-1], f.piece, glow)
        self.faces.append(f)
        return self

    def plate(self, a, b, c, d, piece, front, glow=False, uv=(0, 0, 1, 1)):
        """a, b the upper corners, c, d the lower ones, going round."""
        u0, v0, u1, v1 = uv
        return self.face([a, b, c, d], [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], piece, front, glow)

    def box(self, lo, hi, pieces, top=1.0, glow=()):
        """pieces: {side: piece} of front (+z) back left (-x) right top bottom; what is not named
        is not made. top: the upper end's size against the lower's, or (x, z)."""
        (x0, y0, z0), (x1, y1, z1) = lo, hi
        kx, kz = top if isinstance(top, tuple) else (top, top)
        mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
        q = lambda x, y, z: (mx + (x - mx) * kx, y, mz + (z - mz) * kz) if y == y1 else (x, y, z)
        for side, piece in pieces.items():
            a = dict(front=((x1, y1, z1), (x0, y1, z1), (x0, y0, z1), (x1, y0, z1), (0, 0, 1)),
                     back=((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (0, 0, -1)),
                     left=((x0, y1, z1), (x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (-1, 0, 0)),
                     right=((x1, y1, z0), (x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (1, 0, 0)),
                     top=((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (0, 1, 0)),
                     bottom=((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), (0, -1, 0)))[side]
            self.plate(*(q(*c) for c in a[:4]), piece, a[4], side in glow)
        return self

    def tube(self, p0, p1, r0, r1, n, piece, cap=None, end=None, glow=False, only=None, turn=.5, v=(0, 1), wrap=1):
        """A prism or, with r1 = 0, a cone from p0 (the piece's upper edge) to p1. cap closes p0,
        end p1. only: which sides are made; side i is at (i + 1/2 + turn) / n of the way round
        from +z (or up). wrap: sides a piece is spread over."""
        p0, p1 = np.array(p0, float), np.array(p1, float)
        d = (p1 - p0) / np.linalg.norm(p1 - p0)
        e = np.array((0, 0, 1.0)) if abs(d[2]) < .9 else np.array((0, 1.0, 0))
        e = e - d * (e @ d)
        e /= np.linalg.norm(e)
        f = np.cross(d, e)
        ring = lambda c, r: [c + r * (math.cos(t) * e + math.sin(t) * f) for t in (2 * math.pi * (i + turn) / n for i in range(n))]
        a, b = ring(p0, r0), ring(p1, r1) if r1 else [p1] * n
        for i in range(n) if only is None else only:
            j, k = (i + 1) % n, i % wrap
            u0, u1 = k / wrap, (k + 1) / wrap
            out = (a[i] + a[j]) / 2 - p0
            if r1:
                self.face([a[i], a[j], b[j], b[i]], [(u0, v[0]), (u1, v[0]), (u1, v[1]), (u0, v[1])], piece, out, glow)
            else:
                self.face([a[i], a[j], p1], [(u0, v[0]), (u1, v[0]), ((u0 + u1) / 2, v[1])], piece, out, glow)
        disc = [(.5 + .5 * math.sin(2 * math.pi * (i + turn) / n), .5 - .5 * math.cos(2 * math.pi * (i + turn) / n)) for i in range(n)]
        if cap:
            self.face(a, disc, cap, -d, glow)
        if end and r1:
            self.face(b, disc, end, d, glow)
        return self

    def block(self, near, far, piece, ends=None):
        """Closed: two outlines with the same corners in the same turn, and what lies between them. Bent sides are
        folded along a diagonal. ends: the piece of the two outlines."""
        near, far = np.array(near, float), np.array(far, float)
        mid, n = (near.mean(0) + far.mean(0)) / 2, len(near)
        disc = [(.5 + .5 * math.sin(2 * math.pi * (i + .5) / n) * 1.41, .5 - .5 * math.cos(2 * math.pi * (i + .5) / n) * 1.41) for i in range(n)]
        sides = [(near, disc, ends or piece), (far, disc, ends or piece)]
        sides += [((near[i], near[(i + 1) % n], far[(i + 1) % n], far[i]), ((0, 0), (1, 0), (1, 1), (0, 1)), piece) for i in range(n)]
        for p, uv, look in sides:
            p = np.array(p)
            k = np.cross(p[1] - p[0], p[2] - p[0])
            bent = len(p) == 4 and abs((p[3] - p[0]) @ k) > .8 * np.linalg.norm(k)
            for part in ((0, 1, 2), (0, 2, 3)) if bent else (range(len(p)),):
                self.face([p[i] for i in part], [uv[i] for i in part], look, p.mean(0) - mid)
        return self

    def mouth(self, p0, p1, outer, inner, deep, n, rim, dark, turn=.5, glow=False):
        """What closes a barrel at p1, seen from before it: a rim from outer to inner, a throat that narrows
        to deep at p0, its ground. dark: a round piece; the throat takes its colours from the middle of it."""
        p0, p1 = np.array(p0, float), np.array(p1, float)
        d = (p1 - p0) / np.linalg.norm(p1 - p0)
        e = np.array((0, 0, 1.0)) if abs(d[2]) < .9 else np.array((0, 1.0, 0))
        e = e - d * (e @ d)
        e /= np.linalg.norm(e)
        f = np.cross(d, e)
        way = [(math.cos(t), math.sin(t)) for t in (2 * math.pi * (i + turn) / n for i in range(n))]
        ring = lambda c, r: [c + r * (x * e + y * f) for x, y in way]
        on = lambda r: [(.5 + r * y, .5 - r * x) for x, y in way]
        a, b, c = ring(p1, outer), ring(p1, inner), ring(p0, deep)
        for i in range(n):
            j = (i + 1) % n
            self.face([a[i], a[j], b[j], b[i]], [(0, 1), (1, 1), (1, .85), (0, .85)], rim, d, glow)
            self.face([b[i], b[j], c[j], c[i]], [on(.34)[i], on(.34)[j], on(.16)[j], on(.16)[i]], dark, p1 - (b[i] + b[j]) / 2)
        return self.face(c, on(.16), dark, d)

    def turn(self, axis, degrees, about=(0, 0, 0)):
        R, o = rot(axis, degrees), np.array(about, float)
        for f in self.faces:
            f.p = (f.p - o) @ R.T + o
        return self

    def move(self, *by):
        for f in self.faces:
            f.p = f.p + by
        return self

    def add(self, *others):
        for o in others:
            self.faces += o.faces
        return self

    def mirrored(self):
        s = Solid(self.name)
        s.faces = [Face(f.p[::-1] * (-1, 1, 1), f.uv[::-1], f.piece, f.glow) for f in self.faces]
        return s

    def repaint(self, **pieces):
        for f in self.faces:
            n = f.piece.split(".")[1]
            if n in pieces:
                f.piece = self._piece(pieces[n])
        return self

    def cold(self):
        for f in self.faces:
            f.glow = False
        return self

    def ground(self):
        """Set it on the floor."""
        return self.move(0, -min(f.p[:, 1].min() for f in self.faces), 0)

    @property
    def triangles(self):
        return sum(len(f.p) - 2 for f in self.faces)

    def span(self):
        p = np.vstack([f.p for f in self.faces])
        return p.min(0), p.max(0)

    def out(self, scale=4, sun=SUN, dim=1.0):
        """-> the pose: [(texture, corners)]. scale: stored units a unit here."""
        r = []
        for f in self.faces:
            tex, x, y, w, h = AT[f.piece]
            l = 255 if f.glow else max(40, min(250, (140 + 92 * float(f.normal @ sun)) * dim))
            r.append((tex, [(*(int(round(c * scale)) for c in p), x + .5 + min(max(u, 0), 1) * (w - 1), y + .5 + min(max(v, 0), 1) * (h - 1), round(l))
                            for p, (u, v) in zip(f.p, f.uv)]))
        return r


def model(name, poses, scale=4, sun=SUN, dim=1.0):
    MODELS[name] = {k: s.out(scale, sun, dim) for k, s in poses.items()}


# ---- the tacker: a pneumatic tack driver ------------------------------------------------------------------
# In view space: 1 unit is a pixel at z = 140.

def paint_tacker():
    p = {}
    t = flat(64, 32, (128, 136, 140), .05)
    t[0:3] *= 1.45
    t[13:15], t[15] = (34, 34, 36), t[15] * 1.4
    t[18:29, 4:36] = np.array(RUST) * 1.15
    t[18, 4:36], t[28, 4:36] = np.array(RUST) * 1.8, np.array(RUST) * .5
    for x in range(8, 34, 7):
        rivet(t, x, 22, BRASS)
    t[18:29, 42:60] = stripes(18, 11, SOOT, YELLOW, 5)
    for x in (4, 38, 58):
        rivet(t, x, 6)
    p["side"] = edge(t, 1.2, .5)
    t = flat(32, 32, (164, 172, 172), .05)
    t[:, 13:19] = (42, 44, 46)
    for y in range(3, 30, 8):
        t[y:y + 3, 2:12] = t[y:y + 3, 20:30] = (66, 70, 72)
    p["top"] = edge(t, 1.35, .55)
    t = flat(32, 32, (98, 104, 110), .05)
    t[3:29, 3:29] *= .78
    for x in (4, 25):
        rivet(t, x, 4, BRASS), rivet(t, x, 25, BRASS)
    p["back"] = edge(t, 1.6, .5)
    c = ((150, 78, 38), (232, 146, 86), (196, 108, 58), (60, 30, 20))
    t = np.empty((32, 32, 3))
    for y in range(32):
        t[y] = c[y // 3 % 4]
    p["coil"] = round_(t)
    c = ((206, 58, 10), (255, 190, 70), (255, 128, 24), (96, 24, 8))
    t = np.empty((32, 32, 3))
    for y in range(32):
        t[y] = c[y // 3 % 4]
    p["coil_hot"] = t
    t = round_(flat(32, 32, BRASS, .05))
    t[0:3] *= 1.3
    t[14:18] *= .5
    p["collar"] = t
    t = lamp(32, 32, ((.98, BRASS), (.70, (84, 58, 30)), (.5, SOOT)), (60, 50, 40))
    p["ring"] = t

    def gauge(a0):
        t = lamp(32, 32, ((1.1, np.array(BRASS) * .8), (.86, BRASS), (.74, CREAM)), IRON)
        x, y = grid(32, 32)
        dx, dy = x - 15.5, y - 15.5
        a, r = np.degrees(np.arctan2(dy, dx)), np.hypot(dx, dy)
        t[(r > 7) & (r < 11.4) & (a > -62) & (a < 20)] = (206, 44, 20)
        q = math.radians(a0)
        along, off = dx * math.cos(q) + dy * math.sin(q), np.abs(-dx * math.sin(q) + dy * math.cos(q))
        t[(off < 1.4) & (along > -3) & (along < 9)] = SOOT
        t[r < 2.6] = SOOT
        return t
    p["gauge"], p["gauge_low"] = gauge(-20), gauge(-160)
    t = round_(flat(32, 32, TEAL, .06), False)
    t[:, 0:4], t[:, 28:] = np.array(BRASS), np.array(BRASS) * .8
    t[11:21, 8:24] = np.array(CREAM) * .95
    t[14:18, 11:21] = np.array(TEAL) * .6
    p["bottle"] = t
    t = flat(32, 32, LEATHER, .12, 4)
    for y in range(6, 24, 6):
        t[y:y + 2] *= .5
    t[26:] = (58, 54, 52)
    t[25:27] = np.array(BRASS)
    p["glove"] = edge(t, 1.3, .6)
    atlas("tacker", p)


def tacker(back=0, hot=False):
    """back: 0 at rest .. 1 the barrel driven home. Closed from every side: tests/iwf_solid.py looks."""
    n = lambda: Solid("tacker")
    s = n()                                         # the case: a block with one edge taken off
    s.box((-12, -16, 0), (12, 8, 40), dict(left="side", back="back", bottom="side"))
    s.face([(12, 14, 0), (12, 14, 40), (12, -16, 40), (12, -16, 0), (12, 8, 0)], [(0, 0), (1, 0), (1, 1), (0, 1), (0, .2)], "side", (1, 0, 0))  # (a corner where the back has one)
    s.plate((-12, 8, 40), (-6, 14, 40), (-6, 14, 0), (-12, 8, 0), "top", (-1, 1, 0), uv=(0, 0, .35, 1))
    s.plate((-6, 14, 40), (12, 14, 40), (12, 14, 0), (-6, 14, 0), "top", (0, 1, 0))
    s.face([(-6, 14, 0), (12, 14, 0), (12, 8, 0), (-12, 8, 0)], [(.2, 0), (1, 0), (1, .3), (0, .3)], "back", (0, 0, -1))
    s.face([(-6, 14, 40), (12, 14, 40), (12, -16, 40), (-12, -16, 40), (-12, 8, 40)], [(.2, 0), (1, 0), (1, 1), (0, 1), (0, .2)], "back", (0, 0, 1))
    slide, glow = 26 * back, hot
    s.tube((0, 2, 38), (0, 2, 104 - slide), 10, 9, 6, "coil_hot" if hot else "coil", turn=.5, glow=glow)
    s.tube((0, 2, 96 - slide), (0, 2, 118 - slide), 14, 12, 6, "collar", cap="ring", turn=.5)
    s.mouth((0, 2, 108 - slide), (0, 2, 118 - slide), 12, 8, 6, 6, "collar", "ring")
    face = "gauge_low" if back > .4 else "gauge"
    g = n().tube((0, 24, 5), (0, 24, 9), 11, 11, 6, "collar", cap=face, end="back")
    s.add(g.turn((1, 0, 0), 20, (0, 14, 6)).move(2, -2, 0))
    s.tube((-17, -9, 12), (-17, -9, 66), 8, 8, 6, "bottle", cap="ring", end="ring", turn=.5)
    s.block([(-27, -2, 34), (-11, -2, 34), (-13, -4, 4), (-33, -4, 4)], [(-29, -15, 34), (-13, -15, 34), (-14, -17, 4), (-34, -17, 4)], "glove")    # a glove round the bottle
    s.block([(-27, -2, 34), (-33, -4, 4), (-46, -40, -4), (-38, -36, 28)], [(-15, -8, 34), (-19, -10, 4), (-30, -43, -4), (-22, -39, 28)], "glove")
    return s.turn((0, 1, 0), -14).turn((1, 0, 0), -9).move(56, -62, 138)


def muzzle(gun):
    """The middle of its farthest ring."""
    p = np.vstack([f.p for f in gun.faces])
    end = p[p[:, 2] > p[:, 2].max() - 8]
    return tuple(int(round(c)) for c in (end.min(0) + end.max(0)) / 2)


def make_tacker():
    paint_tacker()
    sun = np.array((-.5, .8, -.35)) / math.sqrt(.5 ** 2 + .8 ** 2 + .35 ** 2)       # a gun is lit from behind the eye
    model("tacker", dict(idle=tacker(), fire0=tacker(1, True), fire1=tacker(.5)), 1, sun, 1.12)
    POINTS["tacker"] = dict(muzzle=muzzle(tacker()))


# ---- the stoker: a furnace on two short legs -----------------------------------------------------------------

def paint_stoker():
    p = {}
    t = chips(flat(32, 32, (176, 58, 30), .1), OXIDE, .9)
    t[14:16] *= .45
    t[16] *= 1.35
    for x in (3, 26):
        rivet(t, x, 4), rivet(t, x, 24)
    p["plate"] = edge(t)
    t = chips(flat(32, 32, (150, 48, 28), .1), (70, 40, 30), .8)
    for y in range(8, 26, 6):
        t[y:y + 3, 6:26] = SOOT
    p["back"] = edge(t)

    def grate(fire, bars):
        x, y = grid(32, 32)
        t = flat(32, 32, (64, 62, 62))
        d = np.maximum(np.abs(x - 15.5) / 13.5, np.abs(y - 15.5) / 13.5)
        t[d < 1] = fire[0]
        t[d < .80] = fire[1]
        t[d < .52] = fire[2]
        if len(fire) > 3:
            t[d < .30] = fire[3]
        for x0 in range(4, 30, 8)[:4] if bars else ():
            t[2:30, x0:x0 + 3] = (52, 46, 44)
            t[2:30, x0] = (110, 84, 60)
        for k in (0, 1, 30, 31):
            t[k] = t[:, k] = np.array(IRON) * (1.3 if k < 2 else .7)
        return t
    p["grate"] = grate(FIRE[:3], True)
    p["grate_hot"] = grate(FIRE, False)
    p["grate_out"] = grate(((34, 24, 22), (46, 30, 26), (62, 38, 30)), True)
    t = flat(32, 32, (96, 40, 28), .1)
    t[8:19, 3:29] = SOOT
    t[11:16, 5:13] = t[11:16, 19:27] = FIRE[2]
    t[12:15, 7:11] = t[12:15, 21:25] = FIRE[3]
    t[22:30:3, 6:26] = SOOT
    p["face"] = edge(t)
    far = t.copy()                                  # far off the eyes are the last thing to go
    far[5:24, 1:31] = SOOT
    far[7:22, 3:14] = far[7:22, 18:29] = FIRE[2]
    far[10:19, 5:12] = far[10:19, 20:27] = FIRE[3]
    p["face_far"] = far
    t = t.copy()
    t[9:18, 4:28] = SOOT
    t[13:15, 6:12] = t[13:15, 20:26] = (92, 40, 24)
    p["face_out"] = t
    t = flat(32, 32, IRON, .1)
    t[13:19] = (44, 46, 50)
    t[19] = np.array(IRON) * 1.5
    for x in (4, 25):
        rivet(t, x, 5), rivet(t, x, 24)
    p["iron"] = edge(t, 1.4, .5)
    x, y = grid(32, 32)
    t = flat(32, 32, (128, 126, 120), .1)           # the shovel: worn bright towards the lip
    t *= (.55 + .9 * (y / 31) ** 2)[:, :, None]
    t[28:] = (238, 226, 196)
    t[0:5] = np.array(RUST)
    for x0 in (7, 15, 23):
        t[6:24, x0:x0 + 2] *= .6
    p["shovel"] = t
    t = flat(32, 32, (70, 52, 46), .16)
    t[:6] = (20, 18, 18)
    t[6:9] = np.array(BRASS) * .9
    p["stack"] = round_(t)
    far = p["plate"].copy()                         # the far mesh's whole arm in one face
    far[16:] = p["shovel"][::2]
    p["arm_far"] = far
    t = chips(flat(32, 32, (62, 46, 40), .2), SOOT, .3)
    p["burnt"] = edge(t, 1.3, .5)
    atlas("stoker", p)


def stoker_arm(swing, spread=0, k=1):
    """The left (-x) one. swing: degrees up from hanging, forward."""
    a = Solid("stoker")
    a.box((-23, 22, -5), (-14, 46, 5), dict(front="plate", left="plate", back="iron"), top=1.25)
    a.plate((-25, 24, 3), (-10, 24, 3), (-9, 4, 11), (-26, 4, 11), "shovel", (0, 0, 1))
    a.plate((-10, 24, 3), (-25, 24, 3), (-26, 4, 11), (-9, 4, 11), "shovel", (0, 0, -1))
    a.face([(-25, 24, 3), (-26, 4, 11), (-26, 14, -3)], [(0, 0), (0, 1), (1, .5)], "iron", (-1, 0, 0))
    return a.turn((1, 0, 0), -swing, (0, 44, 0)).turn((0, 0, 1), -spread, (-16, 46, 0))


def stoker_leg(step, lift=0):
    """The left one. step: units forward."""
    l = Solid("stoker")
    hip, foot = np.array((-9, 20, 0.)), np.array((-11, 0, step))
    x0, x1 = -17, -4
    l.plate((x0 + 2, 20, 5), (x1, 20, 5), (x1 - 0, lift, step + 9), (x0, lift, step + 9), "iron", (0, 0, 1))
    l.plate((x1, 20, -5), (x0 + 2, 20, -5), (x0, lift, step - 6), (x1, lift, step - 6), "iron", (0, 0, -1))
    l.plate((x0 + 2, 20, 5), (x0 + 2, 20, -5), (x0, lift, step - 6), (x0, lift, step + 9), "plate", (-1, 0, 0))
    return l


def stoker_body(grate="grate", face="face"):
    b = Solid("stoker")
    b.box((-15, 17, -12), (15, 50, 11), dict(front="iron", back="back", left="plate", right="plate", top="plate"), top=(.86, .8))
    b.plate((11, 45, 10.6), (-11, 45, 10.6), (-12, 20, 11.6), (12, 20, 11.6), grate, (0, 0, 1), glow=grate != "grate_out")
    b.box((-9, 47, -2), (9, 60, 12), dict(front=face, left="iron", right="iron", top="plate"), top=(.8, .7), glow=("front",) if face == "face" else ())
    b.tube((8, 62, -8), (8, 44, -8), 4.5, 4.5, 3, "stack", turn=0)
    return b


def stoker(pose):
    arms = dict(walk0=(26, -8), walk1=(10, 10), walk2=(-8, 26), walk3=(10, 10), wind=(150, 150), attack=(58, 58), pain=(-20, 34))
    legs = dict(walk0=(9, 0, -8, 0), walk1=(2, 0, -1, 4), walk2=(-8, 0, 9, 0), walk3=(-1, 4, 2, 0), wind=(-3, 0, 5, 0), attack=(10, 0, -9, 0), pain=(-4, 0, -9, 0))
    if pose in arms:
        hot = pose in ("wind", "attack")
        l, r = arms[pose]
        w = -34 if pose == "wind" else 0
        s = stoker_body("grate_hot" if hot else "grate").add(stoker_arm(l, w), stoker_arm(r, w).mirrored())
        lean = dict(wind=-10, attack=20, pain=-14).get(pose, 5)
        s.turn((1, 0, 0), lean, (0, 20, 0)).turn((0, 0, 1), dict(walk0=3, walk2=-3, pain=7).get(pose, 0), (0, 20, 0))
        s.move(0, dict(walk1=1.5, walk3=1.5, attack=-3, wind=1).get(pose, 0), 0)
        a, la, b, lb = legs[pose]
        return s.add(stoker_leg(a, la), stoker_leg(b, lb).mirrored())
    if pose == "dead":                              # the shell on its back, the fire out: 14 triangles
        s = Solid("stoker")
        s.box((-17, 0, -22), (17, 13, 14), dict(front="iron", back="back", left="burnt", right="burnt"), top=(.8, .8))
        s.plate((12, 13, -19), (-12, 13, -19), (-13, 13.2, 11), (13, 13.2, 11), "grate_out", (0, 1, 0))
        s.plate((-19, 1, 34), (-34, 1, 26), (-30, 9, 8), (-15, 9, 14), "shovel", (0, 1, 0))
        s.plate((30, 1, 28), (17, 1, 36), (12, 9, 16), (26, 9, 8), "shovel", (0, 1, 0))
        return s
    k = int(pose[3])                                # it stops, sits down, goes over backwards
    s = stoker_body(("grate_hot", "grate", "grate_out")[k], ("face", "face_out", "face_out")[k])
    s.add(stoker_arm((40, 10, 60)[k], (20, 6, 30)[k]), stoker_arm((70, 30, 76)[k], (10, 14, 34)[k]).mirrored())
    s.turn((1, 0, 0), (-12, -24, -62)[k], (0, 17, -6)).move(0, (-2, -10, -13)[k], (0, -3, -8)[k])
    a = stoker_leg((6, 14, 20)[k])
    return s.add(a, a.mirrored()).ground()


def stoker_far(pose):
    hot = pose in ("wind", "attack")
    s = Solid("stoker")
    s.plate((13, 52, 8), (-13, 52, 8), (-14, 16, 11), (14, 16, 11), "grate_hot" if hot else "grate", (0, 0, 1), True)
    s.plate((9, 63, 6), (-9, 63, 6), (-11, 50, 9), (11, 50, 9), "face_far", (0, 0, 1), True)
    s.plate((-8, 62, 4), (8, 62, 4), (15, 16, -12), (-15, 16, -12), "back", (0, 0, -1))
    s.plate((-13, 54, 8), (-12, 54, -8), (-15, 16, -12), (-14, 16, 11), "plate", (-1, 0, 0))
    s.plate((12, 54, -8), (13, 54, 8), (14, 16, 11), (15, 16, -12), "plate", (1, 0, 0))
    l, r = dict(walk0=(26, -8), walk2=(-8, 26), wind=(150, 150), attack=(58, 58), pain=(-20, 34)).get(pose, (10, 10))
    for side, up in ((-1, l), (1, r)):
        a = Solid("stoker")
        a.plate((side * 15, 46, 6), (side * 25, 44, 4), (side * 26, 4, 10), (side * 13, 4, 10), "arm_far", (0, 0, 1))
        s.add(a.turn((1, 0, 0), -up, (0, 44, 0)))
    a, _, b, _ = dict(walk0=(9, 0, -8, 0), walk2=(-8, 0, 9, 0), attack=(10, 0, -9, 0)).get(pose, (0, 0, 0, 0))
    for side, step in ((-1, a), (1, b)):
        s.plate((side * 4, 18, 6), (side * 15, 18, 6), (side * 17, 0, step + 6), (side * 4, 0, step + 6), "iron", (0, 0, 1))
    if pose == "wind":
        s.turn((1, 0, 0), -10, (0, 0, 0)).ground()
    return s


# ---- the riveter: a gunner on stilts ---------------------------------------------------------------------------------

def paint_riveter():
    p = {}
    t = chips(flat(32, 32, PALE, .08), OXIDE, 1.2)
    t[15:17] *= .5
    t[17] *= 1.3
    for x in (3, 26):
        rivet(t, x, 4), rivet(t, x, 22)
    p["shell"] = edge(t)
    t = chips(flat(32, 32, BONE, .07), OXIDE, 1.35)
    t[6:17, 4:28] = (44, 50, 48)                    # the hopper: its rivets behind a window
    for x in range(6, 26, 5):
        t[9:15, x:x + 3] = BRASS
        t[9:11, x:x + 3] = (250, 212, 120)
    t[17, 4:28] *= 1.3
    t[21:24, 4:28] = np.array(TEAL) * .8
    rivet(t, 4, 26), rivet(t, 25, 26)
    p["chest"] = edge(t)
    t = chips(flat(32, 32, np.array(PALE) * .8, .08), OXIDE, 1.0)
    t[6:26, 9:23] = (52, 56, 54)
    for y in range(8, 25, 5):
        t[y:y + 2, 11:21] = np.array(BRASS) * .9
    p["back"] = edge(t)
    t = round_(flat(32, 32, BONE, .06))
    t[0:4], t[27:] = np.array(IRON) * 1.1, np.array(IRON) * .8
    t[14:18] = (66, 72, 68)
    p["limb"] = t
    t = round_(flat(32, 32, PALE, .06))
    t[0:5] = np.array(BRASS)
    t[20:] = (60, 64, 64)
    t[29:] = (210, 206, 190)
    p["foot"] = t
    t = chips(flat(32, 32, BONE, .07), OXIDE, 1.3)
    t[10:22, 6:22] = (54, 60, 58)
    t[12:20:4, 8:20] = np.array(BONE) * .8
    p["head"] = edge(t)

    def eye(rings):
        t = edge(flat(32, 32, BONE, .06))
        t[4:28, 3:29] = (36, 42, 42)
        x, y = grid(32, 32)
        r = np.hypot((x - 15.5) / 12, (y - 15.5) / 10)
        for rad, c in rings:
            t[r < rad] = c
        return t
    p["eye"] = eye(((.86, ICE[0]), (.66, ICE[1]), (.40, ICE[2])))
    p["eye_hot"] = eye(((1.1, ICE[1]), (.86, ICE[2]), (.60, ICE[3])))
    p["eye_out"] = eye(((.8, (24, 30, 30)), (.4, (52, 60, 58))))
    t = flat(32, 32, (92, 98, 98), .06)
    t[0:4], t[13:17] = np.array(BRASS) * 1.1, np.array(BRASS) * .8
    t[20:29, 4:28] = stripes(24, 9, SOOT, YELLOW, 5)
    p["gun"] = edge(t, 1.4, .55)
    p["bore"] = lamp(32, 32, ((1.0, BRASS), (.74, (80, 54, 30)), (.56, SOOT)), IRON)
    p["bore_warm"] = lamp(32, 32, ((1.0, BRASS), (.82, FIRE[1]), (.56, FIRE[2]), (.3, FIRE[3])), IRON)
    p["bore_hot"] = lamp(32, 32, ((1.2, FIRE[1]), (.92, FIRE[2]), (.66, FIRE[3])), FIRE[0])
    t = flat(32, 32, IRON, .05)
    t[::6] = t[1::6] = (36, 40, 42)
    p["neck"] = round_(t)
    atlas("riveter", p)


def riveter_leg(step, lift=0, bend=6, low=0):
    """The left one, a stilt with its knee forward. low: how far the hip has sunk."""
    l = Solid("riveter")
    hip, foot = np.array((-6, 38. - low, 0)), np.array((-11, lift, step))
    knee = (hip + foot) / 2 + (-3, 2, bend)
    l.tube(hip, knee, 4.4, 3.2, 3, "limb", turn=0)
    return l.tube(knee + (0, 2, 0), foot, 4.6, 0, 3, "foot", turn=0)


def riveter_top(eye="eye", bore="bore", gun=52, back=0, nod=0, arm=0):
    """gun: degrees it points below the level. back: units it has kicked."""
    s = Solid("riveter")
    s.box((-7, 35, -6), (7, 57, 6), dict(front="chest", back="back", left="shell", right="shell", top="shell"), top=(1.45, 1.2))
    s.tube((0, 66, 0), (0, 55, 0), 2.6, 3.4, 3, "neck", turn=0)
    h = Solid("riveter")
    h.box((-7, 63, -7), (7, 74, 8), dict(front=eye, back="head", left="head", right="head", top="head"), top=(.9, .8), glow=("front",) if eye != "eye_out" else ())
    s.add(h.turn((1, 0, 0), nod, (0, 64, 0)))
    s.add(Solid("riveter").tube((-13, 55, 0), (-17, 26, 6), 3.6, 0, 3, "limb", turn=0).turn((1, 0, 0), -arm, (-13, 54, 0)))
    g = Solid("riveter")
    g.tube((15, 52, -9 - back), (15, 52, 24 - back), 6, 5, 4, "gun", end=bore, glow=False)
    if bore != "bore":
        g.faces[-1].glow = True
    return s.add(g.turn((1, 0, 0), gun, (15, 52, 0)))


def riveter(pose):
    top = dict(walk0=dict(gun=48, arm=14), walk1=dict(gun=52), walk2=dict(gun=56, arm=-14), walk3=dict(gun=52), wind=dict(eye="eye_hot", bore="bore_warm", gun=0, arm=40),
               attack=dict(eye="eye_hot", bore="bore_hot", gun=-9, back=6, arm=30, nod=-6), pain=dict(gun=70, nod=-24, arm=-40))
    legs = dict(walk0=(12, 0, -11, 0), walk1=(3, 0, -2, 6), walk2=(-11, 0, 12, 0), walk3=(-2, 6, 3, 0), wind=(12, 0, -12, 0), attack=(12, 0, -14, 0), pain=(-8, 0, 6, 3))
    if pose in top:
        low = dict(walk0=2, walk2=2, wind=5, attack=6, pain=3).get(pose, 0)
        s = riveter_top(**top[pose]).move(0, -low, 0)
        s.turn((1, 0, 0), dict(pain=-16, attack=-5, wind=4).get(pose, 3), (0, 36, 0)).turn((0, 0, 1), dict(walk0=2, walk2=-2, pain=-8).get(pose, 0), (0, 36, 0))
        a, la, b, lb = legs[pose]
        return s.add(riveter_leg(a, la, low=low), riveter_leg(b, lb, low=low).mirrored())
    if pose == "dead":                              # a heap of long bones: 14 triangles
        s = Solid("riveter")
        s.plate((-9, 9, -20), (9, 9, -20), (12, 7, 6), (-12, 7, 6), "chest", (0, 1, 0))
        s.plate((-12, 7, 6), (12, 7, 6), (12, 0, 9), (-12, 0, 9), "shell", (0, 0, 1))
        s.plate((-9, 9, -20), (-12, 7, 6), (-13, 0, 6), (-11, 0, -20), "shell", (-1, 0, 0))
        s.plate((12, 7, 6), (9, 9, -20), (11, 0, -20), (13, 0, 6), "shell", (1, 0, 0))
        s.plate((-1, 10, 14), (12, 7, 16), (14, 3, 30), (1, 6, 28), "eye_out", (0, 1, 0))
        s.plate((14, 5, -16), (22, 5, -16), (30, 1, 22), (22, 1, 22), "gun", (0, 1, 0))
        s.face([(-10, 6, -18), (-14, 6, -10), (-34, 1, -34)], [(0, 0), (1, 0), (.5, 1)], "foot", (0, 1, 0))
        s.face([(8, 6, -20), (14, 6, -14), (24, 1, -46)], [(0, 0), (1, 0), (.5, 1)], "foot", (0, 1, 0))
        return s
    k = int(pose[3])                                # its knees go, it hangs on its gun, it falls on its face
    s = riveter_top(("eye_hot", "eye", "eye_out")[k], gun=(20, 64, 84)[k], nod=(-20, 26, 40)[k], arm=(60, 20, 90)[k])
    low = (4, 14, 26)[k]
    s.move(0, -low, 0).turn((1, 0, 0), (-10, 26, 74)[k], (0, 36 - low, 0)).turn((0, 0, 1), (-4, 8, 14)[k], (0, 0, 0))
    a, b = riveter_leg((8, 10, -8)[k], 0, (8, 16, 20)[k], low), riveter_leg((-10, -14, -26)[k], 0, (6, 12, 14)[k], low)
    return s.add(a, b.mirrored()).ground()


def riveter_far(pose):
    hot = pose in ("wind", "attack")
    low = 5 if hot else 0
    s = Solid("riveter")
    s.box((-7, 35, -5), (7, 58, 6), dict(front="chest", back="back", left="shell", right="shell"), top=(1.45, 1.1))
    s.plate((8, 75, 7), (-8, 75, 7), (-8, 61, 7), (8, 61, 7), "eye_hot", (0, 0, 1), True)
    s.plate((-8, 75, 5), (8, 75, 5), (8, 61, 5), (-8, 61, 5), "head", (0, 0, -1))
    if hot:
        s.plate((21, 57, 26), (9, 57, 26), (9, 45, 26), (21, 45, 26), "bore_hot" if pose == "attack" else "bore_warm", (0, 0, 1), True)
        s.plate((9, 56, -4), (9, 56, 26), (9, 46, 26), (9, 46, -4), "gun", (-1, 0, 0))
    else:
        s.plate((20, 58, 4), (10, 58, 4), (11, 30, 20), (19, 30, 20), "gun", (0, 1, 1))
        s.plate((10, 58, 0), (20, 58, 0), (19, 30, 16), (11, 30, 16), "gun", (0, -1, -1))
    a, b = dict(walk0=(12, -11), walk2=(-11, 12), wind=(12, -12), attack=(12, -14)).get(pose, (3, -2))
    for side, step in ((-1, a), (1, b)):
        q = [(side * 1, 38, 3), (side * 10, 38, 3), (side * 11, low, step)]
        s.face(q, [(0, 0), (1, 0), (.5, 1)], "foot", (0, 0, 1))
        s.face([(x, y, z - 1) for x, y, z in q], [(0, 0), (1, 0), (.5, 1)], "foot", (0, 0, -1))
    return s.move(0, -low, 0)


def make_riveter():
    paint_riveter()
    model("riveter", {p: riveter(p) for p in NEAR_POSES})
    model("riveter_far", {p: riveter_far(p) for p in NEAR_POSES[:7]})
    f = next(f for f in riveter("attack").faces if f.piece == "riveter.bore_hot")
    POINTS["riveter"] = dict(muzzle=tuple(int(round(c * 4)) for c in f.p.mean(0)))


NEAR_POSES = ("walk0", "walk1", "walk2", "walk3", "wind", "attack", "pain", "die0", "die1", "die2", "dead")


def make_stoker():
    paint_stoker()
    model("stoker", {p: stoker(p) for p in NEAR_POSES})
    model("stoker_far", {p: stoker_far(p) for p in NEAR_POSES[:7]})


# ---- the works: 128 x 128, a texel a unit ----------------------------------------------------------------------------
# No line is thinner than two texels and the strong contrasts are in big shapes: there are no smaller copies.

def tiled(w, h, amount, cells):
    """grain() that repeats: its last cells are its first."""
    g = _rng.normal(0, 1, (h // cells, w // cells))
    x, y = grid(w, h)
    fx, fy = x / cells, y / cells
    i, j = fx.astype(int), fy.astype(int)
    u, v = fx - i, fy - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    at = lambda b, a: g[b % g.shape[0], a % g.shape[1]]
    return amount * ((at(j, i) * (1 - u) + at(j, i + 1) * u) * (1 - v) + (at(j + 1, i) * (1 - u) + at(j + 1, i + 1) * u) * v)


def ground(colour, amount=.10, fine=.05, w=128, h=128):
    return np.array(colour, float) * (1 + tiled(w, h, amount, 16) + tiled(w, h, fine, 4))[:, :, None]


def panel(t, x0, y0, x1, y1, raised=True, k=2):
    """A bevelled rectangle, k texels of lit and dark edge."""
    a, b = (1.32, .56) if raised else (.5, 1.28)
    t[y0:y0 + k, x0:x1] *= a
    t[y0:y1, x0:x0 + k] *= a
    t[y1 - k:y1, x0:x1] *= b
    t[y0:y1, x1 - k:x1] *= b
    return t


def bolt(t, x, y, r=3, colour=None):
    gx, gy = grid(t.shape[1], t.shape[0])
    d = np.hypot(gx - x, gy - y)
    c = np.array(colour if colour is not None else t[y, x], float)
    t[d < r + 1.2] = c * .4
    t[d < r] = np.minimum(255, c * 1.25)
    t[np.hypot(gx - x + 1, gy - y + 1) < r - 1.4] = np.minimum(255, c * 1.7 + 10)


def runs(t, xs, y0, y1, colour, share=.55):
    """Rust and oil that has run down from something."""
    gx, gy = grid(t.shape[1], t.shape[0])
    for x in xs:
        w = 3.2 * (1 - (gy - y0) / max(1, y1 - y0)) + .8 + .8 * np.sin(gy * .31 + x)
        m = (np.abs(gx - x - 1.2 * np.sin(gy * .13 + x)) < w) & (gy >= y0) & (gy < y1)
        t[m] = t[m] * (1 - share) + np.array(colour) * share
    return t


STEEL, SLATE, BRICK, MORTAR = (132, 138, 138), (98, 106, 114), (172, 100, 62), (62, 48, 42)


def make_world():
    T = TEXTURES
    x, y = grid(128, 128)
    # ---- floors
    t = ground((106, 98, 86), .12)
    for k in range(4):                              # plates of 64, one in four a shade off
        px, py = k % 2 * 64, k // 2 * 64
        t[py:py + 64, px:px + 64] *= (1, .9, .94, 1.05)[k]
        panel(t, px, py, px + 64, py + 64, True, 2)
        t[py + 62:py + 64, px:px + 64] = t[py:py + 64, px + 62:px + 64] = (34, 30, 28)
        for bx, by in ((10, 10), (52, 52)):
            bolt(t, px + bx, py + by, 3, (88, 82, 74))
    dia = (((x + y) % 32 < 5) & ((x - y) % 32 > 9) & ((x - y) % 32 < 25)) | (((x - y) % 32 < 5) & ((x + y) % 32 > 9) & ((x + y) % 32 < 25))
    inner = (x % 64 > 16) & (x % 64 < 46) & (y % 64 > 16) & (y % 64 < 46)
    t[dia & inner] *= 1.22
    T["floor_plate"] = t
    t = ground((38, 34, 32), .1)
    bar = ground((112, 112, 104), .08)
    m = (x % 32 < 8) | (y % 32 < 8)
    t[m] = bar[m]
    t[(x % 32 < 2) & ~(y % 32 < 8) | (y % 32 < 2)] *= 1.4
    t[((x % 32 == 7) | (x % 32 == 6)) & (y % 32 >= 8) | ((y % 32 == 7) | (y % 32 == 6)) & (x % 32 >= 8)] *= .55
    t[(~m) & (y % 32 > 24)] = np.array((92, 40, 14)) * 1.0          # a breath of the fires below
    T["floor_grate"] = t
    # ---- walls
    def brick(tell=False):
        rng = np.random.default_rng(52)
        t = ground(BRICK, .10, .07)
        for r in range(8):
            for c in range(4):
                bx, by = (c * 32 + 16 * (r % 2)) % 128, r * 16
                q = np.zeros((128, 128), bool)
                q[by:by + 16] = ((x[by:by + 16] - bx) % 128) < 32
                t[q] *= rng.choice((.74, .88, 1, 1, 1.1, 1.22)) * np.array((1, rng.uniform(.93, 1.03), rng.uniform(.88, 1.02)))
        across = (x - 16 * (y // 16 % 2)) % 32
        t[y % 16 < 2] = np.array(MORTAR) * (1 + tiled(128, 128, .2, 4))[y % 16 < 2][:, None]
        t[across < 2] = np.array(MORTAR)
        t[(y % 16 == 2) & (across >= 2)] *= 1.3
        t[(y % 16 == 15) & (across >= 2)] *= .7
        soot = np.clip((y - 84) / 60, 0, .5) * 0
        t *= (1 - soot)[:, :, None]
        if tell:                                    # one brick stands proud, worn by a hand
            t[50:64, 50:78] = np.array((172, 112, 74)) * (1 + tiled(128, 128, .08, 4))[50:64, 50:78, None]
            panel(t, 50, 50, 78, 64, True, 2)
            t[55:59, 58:70] = (92, 54, 36)
            t[55:59, 58:60] = t[53:61, 63:65] = (60, 36, 26)
        return t
    T["wall_brick"], T["secret"] = brick(), brick(True)
    t = ground(STEEL, .1)
    for px in (0, 64):
        t[:, px:px + 64] *= 1 if px else .88
        panel(t, px, 0, px + 64, 128, True, 2)
        t[:, px + 62:px + 64] = (36, 34, 34)
        for by in (10, 42, 74, 106):
            bolt(t, px + 8, by, 3), bolt(t, px + 54, by, 3)
    t[60:64] *= .5
    t[64:66] *= 1.3
    runs(t, (8, 54, 72, 118), 46, 92, (120, 62, 34))
    runs(t, (30, 96), 66, 122, (96, 54, 36), .45)
    T["wall_plate"] = t
    t = ground(SLATE, .08)
    panel(t, 0, 0, 128, 128, True, 3)
    t[10:78, 10:118] *= .62
    panel(t, 10, 10, 118, 78, False, 3)
    for by, c in ((22, COPPER), (40, STEEL), (58, (92, 122, 112))):  # three pipes in a recess
        t[by:by + 12, 13:115] = np.array(c) * (.55 + .75 * np.sin(np.pi * (np.arange(12) + .5) / 12))[:, None, None]
        for cx in (30, 90):
            t[by - 2:by + 14, cx:cx + 8] = np.array(IRON) * (.6 + .8 * np.sin(np.pi * (np.arange(16) + .5) / 16))[:, None, None]
    t[88:118, 12:60] *= .5                          # louvres, a dial
    for by in range(91, 116, 7):
        t[by:by + 4, 15:57] = np.array(SLATE) * 1.25
    r = np.hypot(x - 92, y - 103)
    t[r < 16], t[r < 12.5] = np.array(BRASS) * .8, CREAM
    t[(r < 11) & (x > 92) & (y < 103)] = (190, 60, 30)
    t[(np.abs((x - 92) + (y - 103)) < 2.4) & (r < 11) & (x > 90)] = SOOT
    T["wall_panel"] = t
    t = ground((146, 110, 78), .08)
    s = (x % 32 + .5) / 32
    t *= (.42 + .82 * np.sin(np.pi * s) ** .8)[:, :, None]
    t[x % 32 < 2] = (30, 26, 24)
    for by in (0, 64):
        t[by:by + 12] = np.array(IRON) * (.55 + .8 * np.sin(np.pi * s))[by:by + 12, :, None]
        t[by:by + 2] *= 1.4
        t[by + 12:by + 14] *= .5
        for bx in range(16, 128, 32):
            bolt(t, bx, by + 6, 2, (150, 150, 140))
    runs(t, (14, 80, 112), 14, 58, (84, 44, 26), .5)
    T["wall_rib"] = t
    t = ground((88, 86, 80), .08)
    t *= (.62 + .5 * (np.sin(2 * np.pi * x / 32) > .2))[:, :, None]
    t[y % 64 < 10] = np.array((84, 80, 74)) * (1 + tiled(128, 128, .1, 8))[y % 64 < 10][:, None]
    t[y % 64 < 2] *= 1.4
    t[(y % 64 > 9) & (y % 64 < 13)] *= .45
    T["ceiling"] = t
    t = ground((158, 98, 54), .1)
    for py in (0, 64):                              # rusted beams of 64 with a riveted flange either side
        panel(t, 0, py, 128, py + 64, True, 2)
        t[py + 14:py + 50] *= .66
        t[py + 14:py + 17] *= .55
        t[py + 48:py + 51] *= 1.6
        for bx in range(8, 128, 24):
            bolt(t, bx, py + 8, 2, (168, 110, 64)), bolt(t, bx, py + 57, 2, (168, 110, 64))
    t = runs(t, (20, 92), 16, 48, (92, 48, 28), .5)
    T["girder"] = t
    t = np.where(((x + y) // 16 % 2)[:, :, None] == 1, ground((214, 158, 40), .07), ground((34, 31, 30), .1))
    wear = tiled(128, 128, 1, 8) > .95
    t[wear] = ground(STEEL, .1)[wear]
    for py in (0, 64):
        t[py:py + 4] = t[py + 60:py + 64] = np.array(IRON) * .7
        t[py:py + 2] = np.array(IRON) * 1.3
    T["hazard"] = t
    a = np.sin(2 * np.pi * (x / 64 + .22 * np.sin(2 * np.pi * y / 128))) + np.sin(2 * np.pi * (y / 64 + .22 * np.sin(2 * np.pi * x / 128)))
    a = a + tiled(128, 128, .5, 16)
    t = np.array((46, 120, 34)) * (1 + .16 * a)[:, :, None]
    t[a > 1.35] = (126, 206, 58)
    t[a < -1.45] = (24, 74, 30)
    for bx, by, br in ((22, 30, 7), (88, 18, 5), (60, 74, 8), (108, 92, 6), (26, 104, 5)):
        r = np.hypot(x - bx, y - by)
        t[r < br] = (92, 176, 48)
        t[r < br - 2.5] = (36, 98, 34)
        t[np.hypot(x - bx + 2, y - by + 2) < 1.8] = (214, 250, 150)
    T["slime"] = t
    t = ground((126, 92, 52), .09)                  # a crate: slats in an iron frame, 64 a side
    for px in (0, 64):
        for py in (0, 64):
            c = t[py:py + 64, px:px + 64]
            for k in range(8, 56, 12):
                c[8:56, k:k + 2] *= .45
                c[8:56, k + 2:k + 3] *= 1.3
            gx, gy = grid(64, 64)
            d = np.abs(gx - gy) < 6
            c[d & (gx > 8) & (gx < 56)] = np.array((150, 112, 66))
            c[(gx - gy == 6) | (gx - gy == 5)] *= .5
            f = (gx < 9) | (gx > 54) | (gy < 9) | (gy > 54)
            c[f] = np.array((78, 80, 80)) * (1 + .12 * _rng.normal(0, .5, f.sum())[:, None])
            panel(t, px, py, px + 64, py + 64, True, 2), panel(t, px + 7, py + 7, px + 57, py + 57, False, 2)
            for bx, by in ((5, 5), (58, 5), (5, 58), (58, 58)):
                bolt(t, px + bx, py + by, 2, (130, 130, 122))
    T["crate"] = t
    t = ground((150, 142, 128), .12, .05)
    for py in (0, 64):
        panel(t, 0, py, 128, py + 64, True, 2)
        t[py + 62:py + 64] = (58, 54, 50)
    t[:, 126:] = (64, 60, 54)
    for bx, by in ((16, 14), (110, 14), (16, 48), (110, 48), (16, 78), (110, 78), (16, 112), (110, 112)):
        r = np.hypot(x - bx, y - by)
        t[r < 4] = (66, 60, 54)
    runs(t, (44, 100), 2, 58, (74, 66, 56), .4), runs(t, (70, 20), 66, 120, (82, 62, 44), .4)
    T["concrete"] = t
    # ---- what is fixed to one face
    def leaf(colour):
        """A sliding door: two leaves that meet on a toothed seam, shown 160 units wide and 140 high."""
        t = ground(colour, .08)
        seam = 64 + 5 * (np.abs((y % 32) - 16) < 8) * 1.0 - 2.5
        for a, b in ((0, 60), (68, 128)):
            panel(t, a, 0, b, 128, True, 3)
        t[14:46, 8:56] *= .7
        t[14:46, 72:120] *= .7
        panel(t, 8, 14, 56, 46, False, 3), panel(t, 72, 14, 120, 46, False, 3)
        t[np.abs(x - seam) < 2.2] = (18, 16, 16)
        t[(x - seam > 2) & (x - seam < 4.4)] *= 1.4
        haz = np.where(((x + y) // 10 % 2)[:, :, None] == 1, ground((214, 158, 40), .06), ground((34, 31, 30), .08))
        t[104:122] = haz[104:122]
        t[102:104], t[122:125] = np.array(IRON) * 1.2, np.array(IRON) * .4
        for by in (56, 96):
            for bx in (8, 54, 74, 120):
                bolt(t, bx, by, 3)
        t[np.abs(x - seam) < 1.5] = (18, 16, 16)
        return t
    T["door"] = leaf((112, 118, 118))
    t = leaf((132, 76, 46))
    r = np.hypot(x - 64, y - 66)
    t[r < 31], t[r < 27] = (52, 34, 22), BRASS      # a brass lock plate as wide as both leaves
    t[(r < 27) & (r > 23)] = np.array(BRASS) * 1.35
    t[(r < 23) & ((x + y) % 128 > 128 - 0)] *= 1
    for k in range(8):
        a = k * math.pi / 4 + math.pi / 8
        bolt(t, int(64 + 20 * math.cos(a)), int(66 + 20 * math.sin(a)), 2, (150, 104, 44))
    key = (np.hypot(x - 64, y - 60) < 7) | ((np.abs(x - 64) < 3) & (y >= 60) & (y < 82)) | ((x >= 64) & (x < 72) & (((y > 72) & (y < 75)) | ((y > 78) & (y < 82))))
    t[key & ~(np.hypot(x - 64, y - 60) < 3)] = (34, 22, 14)
    t[5:12, 10:54] = t[5:12, 74:118] = (206, 40, 18)                # red lamps: shut
    t[7:10, 13:51] = t[7:10, 77:115] = (255, 128, 70)
    T["door_key"] = t
    t = ground((70, 66, 66), .08)                   # the gate: a wheel of iron, light behind its spokes
    panel(t, 0, 0, 128, 128, True, 3)
    r, a = np.hypot(x - 64, y - 64), np.arctan2(y - 64, x - 64)
    t[r < 56] = (196, 84, 20)
    t[r < 44] = (250, 156, 44)
    t[r < 30] = (255, 222, 130)
    spoke = np.abs(np.sin(a * 4)) * r < 6.5
    iron = np.array((92, 84, 80)) * (1 + tiled(128, 128, .1, 8))[:, :, None]
    m = (spoke & (r < 57)) | ((r > 48) & (r < 60)) | (r < 16) | ((r > 28) & (r < 34))
    t[m] = iron[m]
    t[(r > 57.5) & (r < 60)] *= .5
    t[(r > 48) & (r < 50)] *= .5
    t[(r > 9) & (r < 12)] = BRASS
    for k in range(8):
        q = (k + .5) * math.pi / 4
        bolt(t, int(64 + 54 * math.cos(q)), int(64 + 54 * math.sin(q)), 3, (150, 130, 110))
    T["gate"] = t

    def switch(on):
        t = ground((92, 96, 98), .08, .05, 64, 64)
        panel(t, 0, 0, 64, 64, True, 3)
        t[8:56, 12:52] = (34, 32, 32)
        panel(t, 8, 6, 56, 58, False, 2)
        gx, gy = grid(64, 64)
        c = ((20, 120, 104), (70, 232, 200), (220, 255, 240)) if on else ((92, 20, 10), (200, 44, 18), (255, 130, 80))
        r = np.hypot(gx - 32, gy - 16)
        t[r < 9], t[r < 7], t[r < 3.5] = np.array(c[0]), c[1], c[2]
        t[28:54, 29:35] = (18, 16, 16)              # the slot, and the lever's grip up or down in it
        k = 30 if on else 44
        t[k:k + 9, 18:46] = np.array(BRASS) * 1.05
        t[k:k + 2, 18:46] = np.array(BRASS) * 1.5
        t[k + 7:k + 9, 18:46] = np.array(BRASS) * .5
        return t
    T["switch_off"], T["switch_on"] = switch(False), switch(True)
    t = ground((66, 64, 62), .06)
    panel(t, 0, 0, 128, 128, True, 5)
    d = np.maximum(np.abs(x - 63.5) / 48, np.abs(y - 63.5) / 54)
    for k, c in ((1, (36, 26, 20)), (.92, (214, 96, 22)), (.8, (255, 172, 62)), (.58, (255, 232, 160))):
        t[d < k] = c
    t[(y % 32 > 12) & (y % 32 < 19) & (d < 1.02)] = (54, 44, 38)      # its guard
    T["lamp"] = t
    t = ground((54, 48, 44), .06)
    panel(t, 0, 0, 128, 128, True, 4), panel(t, 8, 8, 120, 120, False, 2)
    ink = letters("EXIT", 100, 44)
    h, w = ink.shape
    q = np.zeros((128, 128), bool)
    q[24:24 + h, 64 - w // 2:64 - w // 2 + w] = ink
    t[q] = (110, 246, 214)
    arrow = (np.abs(y - 94) < 6) & (x > 26) & (x < 76) | (np.abs(y - 94) < (102 - x) * .75) & (x >= 76) & (x < 102)
    t[arrow] = (255, 176, 52)
    T["sign_exit"] = t


# ---- lettering of our own: slabs cut from plate, their corners taken off with a torch ------------------------------------
# On a grid 10 wide and 12 high; W is 14, I is 5. The first polygons are metal, those after None are cut away.

GLYPHS = {
    "I": (5, [[(0, 0), (5, 0), (5, 2.6), (4, 3), (4, 9), (5, 9.4), (5, 12), (0, 12), (0, 9.4), (1, 9), (1, 3), (0, 2.6)]], []),
    "R": (10, [[(0, 0), (8, 0), (10, 2), (10, 5.6), (8.4, 7), (10, 9), (10, 12), (6.8, 12), (6.8, 9.6), (5, 7.6), (3.4, 7.6), (3.4, 12), (0, 12)]], [[(3.4, 2.6), (6.6, 2.6), (6.6, 5), (3.4, 5)]]),
    "O": (10, [[(2, 0), (8, 0), (10, 2), (10, 10), (8, 12), (2, 12), (0, 10), (0, 2)]], [[(3.4, 3.4), (4.2, 2.7), (5.8, 2.7), (6.6, 3.4), (6.6, 8.6), (5.8, 9.3), (4.2, 9.3), (3.4, 8.6)]]),
    "N": (10, [[(0, 0), (3, 0), (6.8, 6), (6.8, 0), (10, 0), (10, 12), (7, 12), (3.2, 6), (3.2, 12), (0, 12)]], []),
    "W": (14, [[(0, 0), (3.3, 0), (4.2, 7), (5.4, 3), (8.6, 3), (9.8, 7), (10.7, 0), (14, 0), (12, 12), (8.8, 12), (7, 7), (5.2, 12), (2, 12)]], []),
    "K": (10, [[(0, 0), (3.4, 0), (3.4, 4.4), (6.4, 0), (10, 0), (6.6, 5.6), (10, 12), (6.4, 12), (3.4, 7.8), (3.4, 12), (0, 12)]], []),
    "S": (10, [[(2, 0), (10, 0), (10, 3), (3.4, 3), (3.4, 4.6), (8, 4.6), (10, 6.4), (10, 10), (8, 12), (0, 12), (0, 9), (6.6, 9), (6.6, 7.4), (2, 7.4), (0, 5.6), (0, 2)]], []),
    "E": (10, [[(0, 0), (10, 0), (9.2, 3), (3.4, 3), (3.4, 4.6), (8, 4.6), (8, 7.4), (3.4, 7.4), (3.4, 9), (9.2, 9), (10, 12), (0, 12)]], []),
    "X": (10, [[(0, 0), (3.6, 0), (5, 3), (6.4, 0), (10, 0), (7, 6), (10, 12), (6.4, 12), (5, 9), (3.6, 12), (0, 12), (3, 6)]], []),
    "T": (10, [[(0, 0), (10, 0), (10, 3), (6.8, 3.4), (6.8, 12), (3.2, 12), (3.2, 3.4), (0, 3)]], []),
}


def letters(word, width, height, gap=1.2):
    """-> bool (height, about width)."""
    from PIL import Image, ImageDraw
    total = sum(GLYPHS[c][0] for c in word) + gap * (len(word) - 1)
    kx, ky, n = width / total, height / 12, 4
    im = Image.new("L", (int(width) * n, height * n))
    d, at = ImageDraw.Draw(im), 0
    for c in word:
        w, metal, holes = GLYPHS[c]
        for ink, polys in ((255, metal), (0, holes)):
            for p in polys:
                d.polygon([((at + a) * kx * n, b * ky * n) for a, b in p], fill=ink)
        at += w + gap
    a = np.asarray(im).reshape(height, n, int(width), n).mean((1, 3))
    return a > 127


def shifted(m, dx, dy):
    r = np.zeros_like(m)
    h, w = m.shape
    r[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)] = m[max(0, -dy):h + min(0, -dy), max(0, -dx):w + min(0, -dx)]
    return r


def make_logo():
    """Forged plate in two courses, furnace light rising on it from below."""
    W, H = 256, 128
    ink = np.zeros((H, W), bool)
    for word, wide, high, top in (("IRON", 196, 56, 5), ("WORKS", 244, 56, 66)):
        q = letters(word, wide, high)
        x0 = (W - q.shape[1]) // 2
        ink[top:top + high, x0:x0 + q.shape[1]] |= q
    x, y = grid(W, H)
    course = np.where(y < 63, (y - 5) / 56, (y - 66) / 56).clip(0, 1)
    cold, hot = np.array((126, 134, 142.)), np.array((214, 96, 30.))
    k = np.clip((course - .34) / .66, 0, 1)[:, :, None] ** 1.3
    t = (cold * (1 - k) + hot * k) * (1 + tiled(W, H, .09, 8) + tiled(W, H, .05, 4))[:, :, None]
    lit = np.zeros((H, W))
    for n in (1, 2):                                # a bevel two texels deep
        up, down = ink & ~shifted(ink, 0, n), ink & ~shifted(ink, 0, -n)
        left, right = ink & ~shifted(ink, n, 0), ink & ~shifted(ink, -n, 0)
        lit[left], lit[right] = .25, -.3
        lit[up] = .55
        lit[down] = -.1
        glow = down & (course > .3)
        t[glow] = (255, 190, 70)
    t *= (1 + lit)[:, :, None]
    body = ink.copy()
    for n in range(1, 6):
        body &= shifted(ink, n, 0) & shifted(ink, -n, 0) & shifted(ink, 0, n) & shifted(ink, 0, -n)
    taken = []
    for by in range(8, H, 2):                       # a rivet wherever the plate is broad enough
        for bx in range(4, W, 2):
            if body[by, bx] and all(abs(bx - a) + abs(by - b) > 25 for a, b in taken):
                taken.append((bx, by))
                bolt(t, bx, by, 2.4, np.minimum(255, t[by, bx] * 1.05))
    edge_ = np.zeros_like(ink)
    for dx in range(-3, 4):
        for dy in range(-3, 5):
            if dx * dx + dy * dy < 14:
                edge_ |= shifted(ink, dx, dy)
    t[edge_ & ~ink] = (20, 14, 12)
    under = shifted(ink, 0, 3) & ~ink & (course > .5)
    t[under] = (120, 34, 8)
    TEXTURES["logo"] = (np.clip(t, 0, 255), edge_)


# ---- effects: 64 x 64, seen facing the camera, at full light ------------------------------------------------------------------

def make_effects():
    x, y = grid(64, 64)
    dx, dy = x - 31.5, y - 31.5
    r, a = np.hypot(dx, dy), np.arctan2(dy, dx)
    rng = np.random.default_rng(404)
    lump = lambda seed, k: sum(np.sin(a * n + p) / n for n, p in zip(range(3, 3 + k), np.random.default_rng(seed).uniform(0, 7, k)))

    def rings(shape, cols):
        """shape: distance / reach, below 1 inside; cols: from the outside in."""
        t = np.zeros((64, 64, 3))
        for lim, c in cols:
            t[shape < lim] = c
        return (t, shape < cols[0][0])

    def star(n, reach, core, turn=0, sharp=2.2):
        return r / (core + (reach - core) * np.abs(np.cos((a - turn) * n / 2)) ** (sharp * 4))
    hot = ((1, FIRE[1]), (.74, FIRE[2]), (.50, FIRE[3]))
    TEXTURES["flash_t"] = rings(np.minimum(star(6, 30, 9, .3), r / 13), ((1, FIRE[1]), (.80, FIRE[2]), (.60, FIRE[3])))
    TEXTURES["flash_b"] = rings(np.minimum(star(9, 32, 17, .1, 1.2), r / 21), ((1, FIRE[0]), (.90, FIRE[1]), (.70, FIRE[2]), (.48, FIRE[3])))

    def spray(seed, n, r0, r1, wide, cols, core=0):
        g = np.random.default_rng(seed)
        t, m = np.zeros((64, 64, 3)), np.zeros((64, 64), bool)
        for i in range(n):
            q = 2 * math.pi * (i + g.uniform(-.3, .3)) / n
            u, v = dx * math.cos(q) + dy * math.sin(q), -dx * math.sin(q) + dy * math.cos(q)
            e = r1 * g.uniform(.6, 1)
            s = (u - r0) / (e - r0)
            k = (s > 0) & (s < 1) & (np.abs(v) < wide * (.35 + s * .65))
            t[k] = np.array(cols[0])
            t[k & (s > .45)] = np.array(cols[1])
            m |= k
        if core:
            t[r < core], m = np.array(FIRE[3]), m | (r < core)
        return t, m
    TEXTURES["spark0"] = spray(1, 9, 2, 20, 2.0, (FIRE[3], FIRE[3]), 7)
    TEXTURES["spark1"] = spray(2, 9, 9, 28, 1.8, (FIRE[2], FIRE[3]))
    TEXTURES["spark2"] = spray(3, 8, 19, 32, 2.4, (FIRE[1], FIRE[2]))
    for k, (reach, seed) in enumerate(((17, 8), (27, 9))):          # oil: black, a cold gleam on it, a hot heart at first
        s = r / (reach * (.72 + .34 * lump(seed, 5)))
        t, m = rings(s, ((1, (22, 20, 24)), (.74, (48, 44, 52))))
        t[(np.hypot(dx + 4, dy + 5) < reach * .22)] = (150, 160, 172)
        if k == 0:
            t[r < 7], t[r < 4] = FIRE[1], FIRE[3]
        else:
            m &= r > 9
        for i in range(7):
            q, e = rng.uniform(0, 6.28), rng.uniform(.8, 1.1) * reach
            d = np.hypot(dx - e * math.cos(q), dy - e * math.sin(q)) < rng.uniform(1.6, 3.2)
            t[d], m = (34, 30, 36), m | d
        TEXTURES[f"oil{k}"] = (t, m)
    six = np.maximum(np.abs(dx), np.maximum(np.abs(dx * .5 + dy * .866), np.abs(dx * .5 - dy * .866)))
    TEXTURES["bolt"] = rings(np.minimum(six / 17, r / 21 + .22 * (np.abs(np.sin(a * 3)) > .5)), ((1, FIRE[1]), (.82, FIRE[2]), (.60, FIRE[3])))
    s = r / (29 + 1.2 * np.sin(a * 7 + 1) + .8 * np.sin(a * 11))
    t, m = rings(s, ((1, FIRE[0]), (.86, FIRE[1]), (.64, FIRE[2]), (.40, FIRE[3])))
    t[(s > .68) & (s < .76)] = (96, 14, 4)
    TEXTURES["orb"] = (t, m)
    smoke = ((58, 50, 48), (88, 76, 70), (40, 34, 34))
    for k, reach in enumerate((15, 25, 30, 31)):
        n = tiled(64, 64, 1, 8) * .10 + tiled(64, 64, 1, 16) * .10
        s = r / (reach * (.86 + .10 * lump(20 + k, 6))) + n
        if k == 0:
            TEXTURES["burst0"] = rings(s, ((1, FIRE[1]), (.84, FIRE[2]), (.62, FIRE[3])))
        elif k == 1:
            TEXTURES["burst1"] = rings(s, ((1, FIRE[0]), (.90, FIRE[1]), (.68, FIRE[2]), (.40, FIRE[3])))
        elif k == 2:
            t, m = rings(s, ((1, smoke[0]), (.86, FIRE[0]), (.70, FIRE[1]), (.46, FIRE[2])))
            t[(s < .86) & (n > .09)] = smoke[0]
            TEXTURES["burst2"] = (t, m)
        else:
            t, m = rings(s, ((1, smoke[2]), (.86, smoke[0]), (.60, smoke[1])))
            t[(s < .5) & (n > .06)] = FIRE[0]
            TEXTURES["burst3"] = (t, m & ((n < .10) | (s < .45)))


# ---- the breaker: a breech gun for two hands ------------------------------------------------------------------------------

def paint_breaker():
    p = {}
    t = flat(64, 32, BRASS, .06)
    t[4:28] *= .92
    t[13:15], t[15] = (74, 50, 24), t[15] * 1.4
    t[18:28, 6:30] = (62, 40, 26)
    for x in range(9, 28, 6):                       # three charges struck on its side
        t[20:26, x:x + 3] = (240, 176, 70)
    for x in (4, 36, 58):
        rivet(t, x, 6), rivet(t, x, 24)
    p["side"] = edge(t, 1.35, .5)
    t = flat(32, 32, np.array(BRASS) * 1.12, .06)
    t[:, 12:20] = (86, 58, 28)
    t[8:12] = t[20:24] = (112, 78, 38)
    p["top"] = edge(t, 1.35, .5)
    t = flat(32, 32, (122, 84, 42), .06)
    t[4:28, 4:28] *= .7
    x, y = grid(32, 32)
    r = np.hypot(x - 15.5, y - 15.5)
    t[r < 9], t[r < 6] = np.array(IRON) * 1.2, (44, 44, 48)
    for bx, by in ((3, 3), (26, 3), (3, 26), (26, 26)):
        rivet(t, bx, by, (230, 176, 90))
    p["back"] = edge(t, 1.6, .5)
    t = flat(32, 64, (96, 100, 106), .06)
    for y0 in (0, 28, 56):                          # brass hoops on gun iron
        t[y0:y0 + 8] = np.array(BRASS) * 1.05
        t[y0:y0 + 2] *= 1.4
        t[y0 + 7] *= .4
    p["tube"] = round_(t)
    t = t.copy()
    t[8:28], t[36:56] = np.array((190, 74, 30)), np.array((236, 104, 26))
    p["tube_hot"] = round_(t)
    t = flat(32, 32, np.array(BRASS) * 1.1, .06)
    t[0:4] *= .5
    t[26:] = (250, 206, 120)
    p["bell"] = round_(t)
    t = t.copy()
    t[14:26], t[26:] = (244, 110, 20), (255, 224, 130)
    p["bell_hot"] = t
    p["empty"] = lamp(32, 32, ((1.1, np.array(IRON) * .8), (.86, BRASS), (.70, (26, 20, 18)), (.4, (12, 10, 10))), IRON)
    p["charged"] = lamp(32, 32, ((1.1, np.array(IRON) * .8), (.86, BRASS), (.72, (150, 48, 24)), (.56, (226, 170, 80)), (.2, (110, 70, 30))), IRON)
    t = flat(32, 32, LEATHER, .12, 4)
    for y0 in range(6, 24, 6):
        t[y0:y0 + 2] *= .5
    t[26:] = (58, 54, 52)
    t[25:27] = np.array(BRASS)
    p["glove"] = edge(t, 1.3, .6)
    atlas("breaker", p)


def breaker(tip=0, back=0, hot=False, chamber="empty", hand=None):
    """tip: degrees the barrel hangs open on its hinge. hand: where the left glove is, 0 at the
    barrel .. 1 at the open breech. Closed from every side: tests/iwf_solid.py looks."""
    n = lambda: Solid("breaker")
    s = n()                                         # the breech block, one edge taken off
    s.box((-15, -20, 0), (15, 8, 40), dict(left="side", back="back", bottom="side"))
    s.face([(15, 15, 0), (15, 15, 40), (15, -20, 40), (15, -20, 0), (15, 8, 0)], [(0, 0), (1, 0), (1, 1), (0, 1), (0, .2)], "side", (1, 0, 0))
    s.plate((-15, 8, 40), (-8, 15, 40), (-8, 15, 0), (-15, 8, 0), "top", (-1, 1, 0), uv=(0, 0, .35, 1))
    s.plate((-8, 15, 40), (15, 15, 40), (15, 15, 0), (-8, 15, 0), "top", (0, 1, 0))
    s.face([(-8, 15, 0), (15, 15, 0), (15, 8, 0), (-15, 8, 0)], [(.2, 0), (1, 0), (1, .3), (0, .3)], "back", (0, 0, -1))
    s.face([(-8, 15, 40), (15, 15, 40), (15, -20, 40), (-15, -20, 40), (-15, 8, 40)], [(.2, 0), (1, 0), (1, 1), (0, 1), (0, .2)], "back", (0, 0, 1))
    cock = n().box((-3, 13, 2), (4, 25, 10), dict(back="tube", left="tube", right="tube", front="tube", top="bell", bottom="bell"), top=(1, .6))
    s.add(cock.turn((1, 0, 0), (-34 if hot else 0) + (30 if tip else 0), (0, 14, 6)))
    b = n()                                         # the barrel: tube, bell and throat are one skin
    b.tube((0, 0, 40), (0, 0, 90), 15, 14, 8, "tube_hot" if hot else "tube", cap=chamber if tip else None)     # (shut, its end is in the breech)
    b.tube((0, 0, 90), (0, 0, 112), 14, 23, 8, "bell_hot" if hot else "bell", glow=hot)
    b.mouth((0, 0, 94), (0, 0, 112), 23, 20, 9, 8, "bell_hot" if hot else "bell", "empty", glow=hot)
    s.add(b.turn((1, 0, 0), tip, (0, -16, 68)).move(0, 0, -back))
    g = n()                                         # the left hand under the barrel, and its arm
    g.block([(-26, -4, 24), (-10, 4, 24), (-10, 2, -4), (-30, -8, -4)], [(-22, -16, 24), (-6, -18, 24), (-6, -20, -4), (-26, -20, -4)], "glove")
    g.block([(-26, -4, 24), (-30, -8, -4), (-44, -52, -10), (-38, -46, 20)], [(-12, -14, 24), (-14, -18, -4), (-28, -57, -10), (-22, -51, 20)], "glove")
    at = 0 if hand is None else hand
    s.add(g.move(0 + 12 * at, -8 + 16 * at, 58 - 36 * at))
    s.block([(13, -10, 6), (-7, -14, 2), (-2, -52, -4), (22, -52, 0)], [(13, -12, 22), (-7, -16, 18), (-2, -54, 12), (22, -54, 16)], "glove")      # the right one on the grip
    return s.turn((0, 1, 0), -13).turn((1, 0, 0), -7).move(52, -66, 142)


def make_breaker():
    paint_breaker()
    sun = np.array((-.5, .8, -.35)) / math.sqrt(.5 ** 2 + .8 ** 2 + .35 ** 2)
    model("breaker", dict(idle=breaker(), fire0=breaker(back=12, hot=True), fire1=breaker(back=5), load0=breaker(tip=56, chamber="empty", hand=.35),
                          load1=breaker(tip=56, chamber="charged", hand=1), load2=breaker(tip=12, chamber="charged", hand=.3)), 1, sun, 1.12)
    POINTS["breaker"] = dict(muzzle=muzzle(breaker()))


# ---- the Warden -----------------------------------------------------------------------------------------------------------
# The guardian of the arena keeps the figure it has in this repository's own Warden demo (tools/gen_warden.py): red
# enamel shoulders, a horned helmet with one eye, two drills, a furnace in its chest. Here it has fewer triangles, a
# second phase and a death. It hovers: the origin is its middle.

def paint_warden():
    p = {}
    t = chips(flat(32, 32, (204, 42, 24), .08), (84, 30, 22), 1.3)
    t[0:2], t[15:17] = t[0:2] * 1.35, (84, 18, 12)
    t[17] *= 1.35
    for x in (7, 23):
        rivet(t, x, 7, (240, 176, 84)), rivet(t, x, 23, (240, 176, 84))
    p["red"] = edge(t, 1.35, .45)
    t = flat(32, 32, (98, 106, 108), .08)
    t[6:26, 6:26] *= .62
    p["steel"] = edge(t, 1.4, .5)
    p["hazard"] = edge(stripes(32, 32, SOOT, (212, 172, 80), 8), 1.3, .5)
    t = flat(32, 32, (176, 108, 54), .1)            # a drill: its thread, painted aslant
    x, y = grid(32, 32)
    t[(y * 2 + x) % 20 < 7] = (84, 46, 24)
    t[(y * 2 + x) % 20 == 7] *= 1.5
    p["drill"] = t
    t = flat(32, 32, (168, 104, 54), .1)
    t[(y % 8) < 2] *= .5
    t[24:] = (230, 200, 150)
    p["horn"] = t

    def eye(rings, ground):
        t = edge(flat(32, 32, ground), 1.5, .5)
        r = np.hypot(x - 15.5, y - 15.5) / 15.5
        for rad, c in rings:
            t[r < rad] = c
        return t
    p["eye"] = eye(((.90, (109, 48, 22)), (.78, (245, 160, 39)), (.64, (38, 10, 4)), (.56, (255, 60, 8)), (.38, (255, 178, 22)), (.22, (255, 250, 212))), (52, 56, 58))
    p["chest_hot"] = eye(((1.0, FIRE[1]), (.88, FIRE[2]), (.66, FIRE[3])), (120, 40, 20))
    p["chest_ember"] = eye(((1.0, (92, 18, 8)), (.86, (150, 34, 8)), (.62, (204, 62, 10)), (.34, (236, 96, 18))), (58, 34, 28))     # banked: it hovers
    p["eye_out"] = eye(((.90, (74, 44, 28)), (.78, (96, 80, 60)), (.64, (20, 16, 16)), (.3, (52, 36, 32))), (52, 56, 58))
    t = flat(32, 32, (62, 26, 18), .1)
    t[9:23, 2:30] = FIRE[1]
    t[12:20, 4:28] = FIRE[2]
    p["slit"] = t
    t = flat(32, 32, (52, 48, 48), .1)              # what is under the armour: hoops of iron with the fire between
    t[(y % 11) < 5] = FIRE[0]
    t[((y % 11) > 0) & ((y % 11) < 4)] = FIRE[1]
    t[(y % 11) == 2] = FIRE[2]
    t[:, 0:4] = t[:, 14:18] = t[:, 28:] = (58, 52, 52)
    p["core"] = t
    t = chips(flat(32, 32, (112, 34, 24), .16), SOOT, .5)
    c = np.abs(y - 15 - 5 * np.sin(x / 4.1) - 3 * np.sin(x / 1.9)) < 1.4
    t[c] = FIRE[1]
    p["cracked"] = edge(t, 1.3, .5)
    t = chips(flat(32, 32, (58, 48, 46), .2), (24, 20, 20), .4)
    p["burnt"] = edge(t, 1.3, .5)
    atlas("warden", p)


def shell(s, rows, pieces, n=4, top=None, bottom=None):
    """Squared or six-sided rings, as (x, y, z, half width, half depth), a piece of texture on each band.
    A ring of no width is a point."""
    def ring(x, y, z, w, d):
        if not w:
            return [np.array((x, y, z), float)] * n
        k = math.cos(math.pi / n)
        return [np.array((x + w * math.sin((j + .5) * math.tau / n) / k, y, z + d * math.cos((j + .5) * math.tau / n) / k)) for j in range(n)]
    bands = [ring(*r) for r in rows]
    for i, (a, b) in enumerate(zip(bands, bands[1:])):
        for j in range(n):
            k = (j + 1) % n
            c, uv = [a[j], a[k], b[k], b[j]], [(0, 0), (1, 0), (1, 1), (0, 1)]
            if not rows[i][3]:
                c, uv = [a[j], b[k], b[j]], [(.5, 0), (1, 1), (0, 1)]
            elif not rows[i + 1][3]:
                c, uv = [a[j], a[k], b[j]], [(0, 0), (1, 0), (.5, 1)]
            s.face(c, uv, pieces[i], np.mean(c, 0) - (np.array(rows[i][:3]) + rows[i + 1][:3]) / 2)
    for name, band, look in ((top, bands[0], 1), (bottom, bands[-1], -1)):
        if name:
            s.face(band, [(.5 + .48 * math.sin(i * math.tau / n + .78), .5 + .48 * math.cos(i * math.tau / n + .78)) for i in range(n)], name, (0, look, 0))
    return s


def warden_arm(rage=False):
    """The left one, hanging: shoulder, forearm, drill."""
    a = Solid("warden")
    if rage:
        shell(a, [(-25, 24, 1, 6, 6), (-28, 14, 0, 7, 8), (-29, 3, 0, 5, 6)], ["steel", "core"], top="steel")
    else:
        shell(a, [(-26, 23, -1, 9, 9), (-29, 13, 0, 12, 14), (-29, 3, 0, 11, 13)], ["red", "hazard"], top="red", bottom="steel")
    shell(a, [(-29, 3, -1, 8, 9), (-32, -13, 5, 9, 13), (-32, -21, 5, 7, 10)], ["steel", "cracked" if rage else "red"], bottom="steel")
    a.plate((-26, -6, 18.5), (-38, -6, 18.5), (-38, -14, 18.5), (-26, -14, 18.5), "slit", (0, 0, 1), True)
    return shell(a, [(-32, -20, 6, 6, 8), (-33, -36, 8, 0, 0)], ["drill"])


def warden_head(eye="eye", rage=False):
    h = Solid("warden")
    shell(h, [(0, 41, 0, 8, 7), (0, 35, 3, 13, 12), (0, 21, 4, 11, 12)], ["cracked" if rage else "red", "steel"], top="cracked" if rage else "red", bottom="steel")
    h.plate((9.5, 37, 16.8), (-9.5, 37, 16.8), (-9.5, 21, 16.8), (9.5, 21, 16.8), eye, (0, 0, 1), eye != "eye_out")
    for side in (-1, 1):
        if rage and side > 0:                       # one horn has been shot away
            shell(h, [(13, 38, 0, 3, 4), (11, 27, 0, 5, 6)], ["burnt"], top="slit")
        else:
            shell(h, [(side * 23, 51, -4, 0, 0), (side * 15, 33, 0, 5, 6), (side * 11, 27, 0, 5, 6)], ["horn", "steel"])
    return h


def warden_trunk(chest="eye", rage=False):
    t = Solid("warden")
    if rage:                                        # the breastplate has gone: a cage with the furnace in it
        shell(t, [(0, 25, -1, 9, 9), (0, 16, 0, 13, 12), (0, -9, 0, 12, 11), (0, -21, -1, 8, 8)], ["steel", "core", "steel"], 6, top="steel", bottom="steel")
        t.plate((13, 14, 14), (-13, 14, 14), (-13, -12, 14), (13, -12, 14), chest, (0, 0, 1), True)
    else:
        shell(t, [(0, 25, -1, 10, 10), (0, 16, 0, 17, 15), (0, -9, 0, 15, 13), (0, -21, -1, 9, 9)], ["drill", "red", "steel"], 6, top="red", bottom="steel")
        t.plate((11.5, 9.5, 17), (-11.5, 9.5, 17), (-11.5, -13.5, 17), (11.5, -13.5, 17), chest, (0, 0, 1), chest != "eye_out")
    shell(t, [(0, -20, 0, 10, 9), (0, -28, 0, 13, 12), (0, -34, 0, 8, 8)], ["hazard", "steel"], bottom="slit")
    t.plate((8, -25, 13), (-8, -25, 13), (-8, -32, 13), (8, -32, 13), "slit", (0, 0, 1), chest != "eye_out")
    return t


def warden(pose):
    name, k = pose.rstrip("0123456789"), int(pose[-1]) if pose[-1].isdigit() else 0
    rage = name.startswith("rage") or name == "die"
    t = k * math.pi / 4
    SH = (0, 20, 0)
    l = r = dict(up=0, out=0)
    chest, eye, lean, tilt, dy = "eye", "eye", 0, 0, 0
    if name == "idle":
        l, r = dict(up=5 * math.sin(t), out=3), dict(up=-5 * math.sin(t), out=3)
        tilt = 2 * math.sin(t)
    elif name == "rage":                            # it shakes: wider, faster, leaning in
        l, r = dict(up=24 + 14 * math.sin(t), out=12), dict(up=24 - 14 * math.sin(t), out=12)
        chest, lean, tilt = "chest_ember", 9, 4 * math.sin(t + .8)      # banked, so that white means one thing
    elif name.endswith("charge"):                          # what the player reads: arms wide and up, the furnace white
        l = r = dict(up=-10, out=62)
        chest, lean = "chest_hot", -10
    elif name.endswith("fire"):
        l = r = dict(up=62, out=14)
        chest, lean = "chest_hot", 12
    elif name == "pain":
        l, r, lean, tilt = dict(up=-24, out=24), dict(up=20, out=30), -14, 10
    elif name == "die":
        l = (dict(up=30, out=70), dict(up=70, out=40), dict(up=12, out=10), dict(up=-10, out=48))[k]
        r = (dict(up=10, out=84), dict(up=-20, out=20), dict(up=-30, out=6), dict(up=4, out=22))[k]
        chest, eye = ("chest_hot", "chest_hot", "slit", "eye_out")[k], ("eye", "eye", "eye_out", "eye_out")[k]
        lean, tilt, dy = (-22, 14, 30, 84)[k], (8, -12, 16, 4)[k], (4, -4, -18, 0)[k]
    arm = lambda q: warden_arm(rage).turn((1, 0, 0), -q["up"], SH).turn((0, 0, 1), -q["out"], (-22, 22, 0))
    s = warden_trunk(chest, rage).add(warden_head(eye, rage).turn((1, 0, 0), {"die": (-20, 24, 34, -52)[k % 4]}.get(name, -lean * .6), (0, 22, 0)), arm(l), arm(r).mirrored())
    s.turn((1, 0, 0), lean, (0, -10, 0)).turn((0, 0, 1), tilt, (0, 0, 0)).move(0, dy, 0)
    if pose == "die3":                              # on the floor of the arena, which is 59 below its middle
        s.repaint(red="burnt", core="burnt", steel="burnt", slit="burnt", cracked="burnt").cold().ground().move(0, -57, 0)
    return s


WARDEN_POSES = [f"idle{i}" for i in range(8)] + ["charge", "fire", "pain"] + [f"rage{i}" for i in range(8)] + ["rage_charge", "rage_fire"] + [f"die{i}" for i in range(4)]


def make_warden():
    paint_warden()
    model("warden", {p: warden(p) for p in WARDEN_POSES})
    f = next(f for f in warden("fire").faces if f.piece == "warden.chest_hot")
    late = next(f for f in warden("rage_fire").faces if f.piece == "warden.chest_hot")
    POINTS["warden"] = {k: tuple(int(round(c * 4)) for c in q.p.mean(0) + (0, 0, 4)) for k, q in (("muzzle", f), ("rage_muzzle", late))}


# ---- things in the rooms ------------------------------------------------------------------------------------------------------

def paint_items():
    p = {}
    x, y = grid(32, 32)
    white, mint = (222, 232, 220), (40, 172, 136)
    t = flat(32, 32, white, .05)
    t[0:5], t[27:] = mint, np.array(mint) * .7
    t[(np.abs(x - 15.5) < 3) & (np.abs(y - 15.5) < 8.5) | (np.abs(y - 15.5) < 3) & (np.abs(x - 15.5) < 8.5)] = mint
    p["can"] = edge(t, 1.2, .6)
    p["can_top"] = lamp(32, 32, ((1.4, mint), (.8, white), (.45, (70, 78, 78)), (.25, BRASS)), mint)
    t = flat(32, 32, (218, 126, 34), .07)
    t[8:24, 3:29] = SOOT
    for k in range(5, 27, 7):
        t[10:22, k:k + 4] = (206, 212, 214)
        t[10:13, k - 1:k + 5] = (250, 252, 250)
    p["tacks"] = edge(t, 1.35, .5)
    t = flat(32, 32, (190, 104, 28), .07)
    t[5:27, 5:27] = (60, 50, 44)
    for a in range(8, 25, 6):
        for b in range(8, 25, 6):
            t[a:a + 3, b:b + 3] = (232, 236, 236)
    p["tacks_top"] = edge(t, 1.35, .5)
    t = flat(32, 32, (92, 42, 30), .08)
    for k in (3, 13, 23):                           # three fat charges side by side
        t[3:22, k:k + 7] = np.array((206, 60, 32))
        t[3:22, k:k + 2] = (255, 120, 74)
        t[18:29, k:k + 7] = np.array(BRASS) * 1.1
        t[18:29, k:k + 2] = (255, 222, 140)
    p["charges"] = edge(t, 1.3, .5)
    t = flat(32, 32, (92, 42, 30), .08)
    for k in (6, 16, 26):
        d = np.hypot(x - k + .5, y - 15.5)
        t[d < 4.8], t[d < 2.2] = (238, 90, 48), (255, 196, 120)
    p["charges_top"] = edge(t, 1.3, .5)
    r, a = np.hypot(x - 15.5, y - 15.5), np.arctan2(y - 15.5, x - 15.5)
    t = flat(32, 32, (96, 62, 24), .05)
    t[r < 15.6] = np.array(BRASS) * 1.2
    t[(r < 10) & (np.abs(np.sin(a * 1.5)) * r > 3.4)] = (92, 56, 24)
    t[(r > 13) & (r < 15.6)] = (255, 220, 130)
    t[r < 4.5] = (255, 226, 150)
    p["wheel"] = t
    t = round_(flat(32, 32, np.array(BRASS) * 1.25, .05))
    t[24:] = (255, 222, 140)
    t[14:17] *= .5
    p["shaft"] = t
    t = round_(flat(32, 32, (112, 116, 122), .06))
    t[0:9] = np.array(BRASS) * 1.1
    t[18:24] = np.array(BRASS)
    p["gun"] = t
    t = round_(flat(32, 32, np.array(BRASS) * 1.15, .06))
    t[24:] = (255, 222, 140)
    p["bell"] = t
    atlas("items", p)
    t = flat(64, 64, (206, 148, 38), .08)
    x, y = grid(64, 64)
    for k in (0, 20, 41, 60):
        t[k:k + 4] = np.array((92, 78, 60))
        t[k] = (150, 130, 96)
    for cx in (13.7, 32, 50.3):                             # a flame, cut black: it burns
        d = np.abs(x - cx - .8 * np.sin(y / 2.4))
        t[(y > 24) & (y < 40) & (d < np.minimum((y - 23) * .4, 4.4)) & (y < 39)] = SOOT
        t[(y > 32) & (y < 38) & (d < np.minimum((y - 31) * .5, 2))] = (240, 90, 20)
    TEXTURES["barrel"] = np.clip(chips(t, OXIDE, 1.5), 0, 255)
    AT["barrel.side"] = ("barrel", 0, 0, 64, 64)
    AT["barrel.top"] = ("barrel", 0, 4, 64, 16)


def make_items():
    paint_items()
    I = lambda: Solid("items")
    one = lambda name, s: model(name, dict(idle=s))
    one("health", I().tube((0, 20, 0), (0, 0, 0), 7, 7, 6, "can", cap="can_top", end="can_top"))
    one("health_big", I().tube((0, 24, 0), (0, 0, 0), 12, 13, 6, "can", cap="can_top", end="can_top"))
    four = lambda a, b: dict(front=a, back=a, left=a, right=a, top=b, bottom=b)
    one("tacks", I().box((-9, 0, -6), (9, 16, 6), four("tacks", "tacks_top"), top=.92))
    one("charges", I().box((-10, 0, -6), (10, 19, 6), four("charges", "charges_top"), top=.96))
    key, wheel = I(), I()                           # a valve key: a handwheel on a shaft with a square foot
    for z, look in ((1.2, 1), (-1.2, -1)):
        ring = [(12 * math.sin(i * math.pi / 3), 12 * math.cos(i * math.pi / 3), z) for i in range(6)]
        wheel.face(ring, [(.5 + a / 24, .5 - b / 24) for a, b, _ in ring], "wheel", (0, 0, look))
    ring = [(12 * math.sin(i * math.pi / 3), 12 * math.cos(i * math.pi / 3)) for i in range(6)]
    for i, (a, b) in enumerate(ring):               # its rim: the wheel's own light edge
        c, e = ring[(i + 1) % 6]
        wheel.face([(a, b, 1.2), (c, e, 1.2), (c, e, -1.2), (a, b, -1.2)], [(.3, .07), (.7, .07), (.7, .04), (.3, .04)], "wheel", (a + c, b + e, 0))
    key.add(wheel.move(0, 16, 0)).tube((0, 10, 0), (0, 0, 0), 3, 4, 4, "shaft", cap="shaft", end="shaft")
    for f in key.faces:                             # brass that is meant to be found
        f.glow = True
    one("key", key)
    one("breaker_item", I().tube((-20, 12, 0), (7, 13, 0), 6.5, 5, 4, "gun", cap="gun").tube((7, 13, 0), (21, 14, 0), 5, 9.5, 4, "bell")
        .mouth((11, 13.3, 0), (21, 14, 0), 9.5, 7.5, 4, 4, "bell", "charges"))
    one("barrel", Solid("barrel").tube((0, 40, 0), (0, 0, 0), 14, 14, 7, "side", cap="top", wrap=7))


# ---- the frame's icons ----------------------------------------------------------------------------------------------------------
# Colour numbers of the frame, 17 to 31: 17 glass, 19 label, 20 text, 22 red, 23 hot, 25 amber, 26 bright, 28 teal, 31 light.

def make_icons():
    ink = {".": 17, "l": 19, "t": 20, "h": 23, "a": 25, "b": 26, "g": 28, "w": 31, "r": 22}
    art = dict(
        health="........ ...gg... ...gg... .gggggg. .gggggg. ...gg... ...gg... ........",
        tacks="........ .bb..bb. .aa..aa. .aa..aa. .aa..aa. ..a...a. ..a...a. ........",
        charges="........ .hh..hh. .hh..hh. .rr..rr. .bb..bb. .aa..aa. .aa..aa. ........",
        key="..bbb... .b...b.. .b...b.. ..bbb... ...a.... ...aa... ...a.... ...aa...",
        secret="........ ..ttt... .t...t.. ....tt.. ...t.... ........ ...t.... ........",
        gun_t="........tt...... ........tt...... .www.aaawwwwww.. .bbbaaaawwwwwww. .www.aaawwwwww.. ..gggggg..ww.... ..........ww.... ................",
        gun_b="................ bb..........ww.. bbbaaaaaaawwwww. bbbwwwwwwwwwwwww bbbaaaaaaawwwwww bb..ll.....wwww. ....ll......lll. .............ll.")
    for n, rows in art.items():
        ICONS[n] = np.array([[ink[c] for c in r] for r in rows.split()], np.uint8)


for _make in (make_tacker, make_stoker, make_riveter, make_world, make_effects, make_logo, make_breaker, make_warden, make_items, make_icons):
    _make()


# ---- what the builder may ask of it ------------------------------------------------------------------------------

BUDGET = dict(tacker=140, breaker=145, health=20, health_big=20, key=32, breaker_item=36, stoker=64, stoker_far=20, riveter=60, riveter_far=20, warden=220, barrel=20)


def check():
    """-> what breaks the builder's page: sizes, budgets, flat convex corners in the right turn."""
    bad = []
    for n, t in TEXTURES.items():
        a = t[0] if isinstance(t, tuple) else t
        if any(k not in (32, 64, 128, 256) for k in a.shape[:2]):
            bad.append(f"{n}: {a.shape}")
    for n, poses in MODELS.items():
        for k, polys in poses.items():
            tris = sum(len(c) - 2 for _, c in polys)
            most = 14 if k == "dead" else BUDGET.get(n, 16)
            if tris > most:
                bad.append(f"{n} {k}: {tris} triangles, {most} allowed")
            for i, (tex, c) in enumerate(polys):
                p = np.array([v[:3] for v in c], float)
                a = TEXTURES[tex][0] if isinstance(TEXTURES[tex], tuple) else TEXTURES[tex]
                if not all(0 <= v[3] <= a.shape[1] and 0 <= v[4] <= a.shape[0] and 0 <= v[5] <= 255 for v in c):
                    bad.append(f"{n} {k} {i}: outside its texture")
                nn = sum(np.cross(p[j] - p[0], p[j + 1] - p[0]) for j in range(1, len(p) - 1))
                if np.linalg.norm(nn) < 1:
                    bad.append(f"{n} {k} {i}: no area")
                    continue
                nn /= np.linalg.norm(nn)
                size = np.ptp(p, 0).max()
                if np.abs((p - p.mean(0)) @ nn).max() > max(3, .06 * size):
                    bad.append(f"{n} {k} {i}: not flat by {np.abs((p - p.mean(0)) @ nn).max():.1f}")
                turns = [np.cross(p[(j + 1) % len(p)] - p[j], p[(j + 2) % len(p)] - p[(j + 1) % len(p)]) @ nn for j in range(len(p))]
                if min(turns) < -1e-6 * size ** 2 - 40:
                    bad.append(f"{n} {k} {i}: not convex")
    return bad


if __name__ == "__main__":
    print("\n".join(check()) or "nothing breaks the page")
    for n, poses in MODELS.items():
        print(n, {k: sum(len(c) - 2 for _, c in p) for k, p in poses.items()})
