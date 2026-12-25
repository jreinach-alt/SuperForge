"""scene_ref.py - fly_scene's renderer, step for step in integers: polygon
objects in true perspective over the Mode 7 floor, clipped to the picture, into
one canvas; then only the 16 x 16 cells that hold something become sprites.

What gsu_opoly cannot do and this does: an object of ANY size on screen, seen
in real perspective (a vertex has its own depth), cut by the screen's edge, and
lit from the evening's own sun.

  camera space   U right, H up, D ahead, all in quarter camera px. D = 0 is the
                 floor point under line `pivot`; the eye is EYE_BACK px behind it
  a vertex       mesh words are 1/16 px; the object's matrix (2.14, its size and
                 1 / height in it) brings them to quarter px
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.gsu import poly_ref as P  # noqa: E402

s16, fm = P.s16, P.fm
W, TOP_BAR, H = 256, 16, 192            # the canvas: screen lines 16..207
CW, CH = 16, 12                         # cells across and down
UNITS = 72                              # 16 x 16 units of tiles a picture may use: a 9 KB copy
NEAR = 72                               # px behind D = 0 where the near plane stands
FAR = 970                               # a piece of a chain, or the arch, may begin at the reach and go on: 620 + 180 x 256 / 136
SEAM, PIVOT = 88, 223                   # the floor's first line and its pivot, level
K0 = 180 * 135 / 780                    # S(k) = KS / (k + K0)
KS = 960 * K0
CAM_H = KS / 256                        # the eye's height, camera px
FOCAL = PIVOT - SEAM + K0
EYE_BACK = 180 * FOCAL / 256            # its distance behind D = 0
EYE_LINE = SEAM - K0


def rk_table():
    """32 x 65536 / S by depth, in half px from the near plane."""
    n = (NEAR + FAR) * 2
    return [min(32767, round(8192 * FOCAL / (EYE_BACK + i / 2 - NEAR))) for i in range(n)]


RK = rk_table()
INV = [0, 32767] + [32768 // d for d in range(2, 1024)]
SIN1024 = [round(32767 * math.sin(math.tau * i / 1024)) for i in range(1280)]
SIN = [v >> 1 for v in SIN1024[::4]]    # 256 a turn, 2.14
H4 = round(CAM_H * 4)
EYE = round(EYE_LINE)


@dataclass
class Mesh:
    name: str
    verts: list                         # (x, y, z) 1/16 px, y up, z ahead
    faces: list                         # (ramp, normal (3 x 1/64), [indices])
    radius: float = 0.0


def make(name, verts, faces):
    """verts in px; faces [(ramp, i, j, k ...)] wound outward, in paint order."""
    f = []
    for ramp_, *idx in faces:
        a, b, c = (np.array(verts[i], float) for i in idx[:3])
        n = np.cross(b - a, c - a)
        n = n / (np.linalg.norm(n) or 1)
        f.append((ramp_, tuple(round(v * 63) for v in n), list(idx)))
    v = [tuple(round(c * 16) for c in p) for p in verts]
    return Mesh(name, v, f, max(math.sqrt(sum(c * c for c in p)) for p in verts))


@dataclass
class Obj:
    mesh: Mesh
    u: int                              # centre, quarter px
    h: int
    d: int
    yaw: int = 0                        # 1/256 turns: about the vertical, then
    pitch: int = 0                      #   about the screen's x, then its z
    roll: int = 0
    size: int = 16384                   # 2.14: 1 / height x its own size
    lift: int = 0                       # shades added: the plane is never lost in the dark
    turn: int = 0                       # 1/1024 turns: yaw and heading together, one rounding for all
    flat: int = 0                       # quarter px: from here on it lies flat; 0 = it floats, or is near
    key: int = 0                        # the painting order: far first
    tone: str = ""
    who: int | None = None              # its number among the props (OWN)


def matrix(o):
    """Rows for U, H, D: Rz(roll) Rx(pitch) Ry(yaw), 2.14."""
    sy, cy = SIN1024[o.turn & 1023] >> 1, SIN1024[(o.turn & 1023) + 256] >> 1
    sp, cp = SIN[o.pitch & 255], SIN[(o.pitch & 255) + 64]
    sr, cr = SIN[o.roll & 255], SIN[(o.roll & 255) + 64]
    m2 = lambda a, b: s16(fm(a, b) << 2)                       # noqa: E731  2.14 x 2.14
    a = [cy, 0, sy]
    b = [m2(sp, sy), cp, s16(-m2(sp, cy))]
    c = [s16(-m2(cp, sy)), sp, m2(cp, cy)]
    if o.roll & 255:
        a, b = ([s16(m2(cr, p) - m2(sr, q)) for p, q in zip(a, b)],
                [s16(m2(sr, p) + m2(cr, q)) for p, q in zip(a, b)])
    return a, b, c


# ramps: a shade 0..15 -> the colour. No dither: the shades are few and flat,
# so an edge stays an edge on a sharp screen
RAMP = {}


def ramp(name, entries):
    n = len(entries)
    RAMP[name] = [entries[min(n - 1, i * n // 16)] for i in range(16)]


ramp("snow", [2, 3, 4, 5, 6])
ramp("rock", [1, 7, 8, 9, 10])
ramp("foot", [7, 2, 8, 3, 9, 4])        # a mountain's lowest slopes: near the ground's own tones at every hour
ramp("cliff", [1, 7, 7, 8, 8, 9, 10])   # the arch: steep and dark, then its broader faces
ramp("body", [7, 7, 8, 2, 9, 10, 10])
ramp("under", [1, 7, 7, 8])             # what a thing shades itself
ramp("deck", [7, 2, 2, 2])              # a road in the air, its lane line, its edges
ramp("lane", [10, 14])
ramp("rim", [3, 4])
ramp("red", [11, 12, 13])
ramp("dark", [1, 7])
ramp("glow", [13, 14, 15])
ramp("lamp", [14, 15])
ramp("ember", [13, 14])
ramp("shadow", [1])
HALF = {"shadow"}                       # only every other pixel, as a checkerboard
BOTH = {}                               # a ramp of one shade, both its digits: a mixture of two colours
RAMPS = list(RAMP)


def pair(name, shade):
    """A ramp's colour as the chip's COLOR takes it: for even x + y | for odd x 16."""
    if name in BOTH:
        return BOTH[name]
    c = RAMP[name][shade]
    return c if name in HALF else c * 17


def plane_of(mesh, n, idx):
    """How far a face's plane lies from its object's middle, along its normal:
    (1/63) x px / 2."""
    v = mesh.verts[idx[0]]
    return round(sum(a * b for a, b in zip(n, v)) / 32)


def light_in(m, light):
    """The light (camera space, 1/64) turned into the object's own space."""
    return [s16(fm(m[0][i], light[0] << 4) + fm(m[1][i], light[1] << 4) + fm(m[2][i], light[2] << 4)) for i in range(3)]


def project(U, G, D, shift, cut=False):
    i = (D + NEAR * 4) >> 1
    if i < 0 or i >= len(RK):
        return None
    r = RK[i]
    x, y = s16(128 + fm(s16(U * 2), r)), s16(EYE + shift - TOP_BAR + fm(s16((H4 - G) * 2), r))
    if not cut and not (-512 <= x < 512 and -512 <= y < 512):
        return None                     # too far out for the edge arithmetic: to be cut
    assert not cut or -512 <= x <= 512 and -512 <= y <= 512, (x, y)
    return x, y


def scaled(m, o):
    """The matrix with the object's size in it."""
    return [[s16(fm(c, o.size) << 2) for c in r] for r in m]


# ---- the lean ------------------------------------------------------------------------------------------
# A Mode 7 line can follow a slanted line of the ground: then the picture leans. Along it the map goes by even
# steps, so what stands to the side is spread a little (by its share of the eye's height), and solids and
# sprites get exactly the same: a point U to the right, G over the ground goes to U - U U lean / height - G lean,
# G + U lean. Then floor and solids agree to the last bit of the arithmetic; the panorama is offset by column.
LEAN = [0, 0, 0]                        # the angle's tangent x 65536; x 4096 x 280 / ... (`leaning`)


def leaning(degrees):
    """The three words the chip takes: for U, for U squared, for the floor's lines."""
    t = math.tan(math.radians(degrees))
    return [round(t * 65536), round(t * 65536 * 65536 / (H4 * 32)), round(t * 16384 * 65536 * FOCAL / (KS * 32))]


def lean(u, g):
    if not LEAN[0]:
        return u, g
    t = fm(u << 2, LEAN[1]) << 3
    return s16(u - fm(u, t) - fm(g, LEAN[0])), s16(g + fm(u, LEAN[0]))


def corner(v, ms, o):
    """A mesh corner in camera space, quarter px: (U, height, D)."""
    x, y, z = v
    u, g, d = (s16(fm(x, r[0]) + fm(y, r[1]) + fm(z, r[2]) + c) for r, c in zip(ms, (o.u, o.h, o.d)))
    if o.flat and d > o.flat - FADE:    # the far end of the reach: the ground's own height
        g = fm(g * 2, max(0, min(32767, (o.flat - d) << 7)))
    return *lean(u, g), d


def clip(p):
    """A polygon in camera space, cut by the near plane and by two planes that
    keep what is left within the edge arithmetic. A cut is always reckoned from
    the inner corner, so that two faces that share an edge share the cut."""
    side = lambda q: ((q[2] + BACK4) * 9 >> 2)                                   # noqa: E731
    for d in (lambda q: q[2] + NEAR * 4, lambda q: side(q) - q[0], lambda q: side(q) + q[0]):
        out = []
        for a, b in zip(p, p[1:] + p[:1]):
            da, db = d(a), d(b)
            if da >= 0:
                out.append(a)
            if (da >= 0) != (db >= 0):
                (i, o), (di, do) = ((a, b), (da, db)) if da >= 0 else ((b, a), (db, da))
                t = min(32767, (di << 15) // (di - do))
                out.append(tuple(s16(v + fm(s16((w - v) * 2), t)) for v, w in zip(i, o)))
        p = out
        if len(p) < 3:
            return []
    return p


BARS = [0, H]                          # the first canvas line that is drawn, and the one behind the last
LOG, COST = [], dict(edges=0, runs=0, bytes8=0, quarters=0)      # what a picture cost (budget.py)


# ---- the sun on the water ----------------------------------------------------------------------------------
# One column of bars from the waterline under the sun down to us: the chip draws it, first of all. A row knows how
# far under the horizon it lies, its half width there, how fast it changes, where it is in the noise, how strong the
# light must be for it, how many lines it has. The noise is smooth and goes round; a row runs through it at its
# own pace, far ones slowly.
def _path_rows():
    g, out, y = np.random.default_rng(12), [], 1
    while y < 146:
        near = y / 146
        out.append((y, round(3.2 + 20 * near ** 1.15), round(90 + 900 * near ** 1.3), int(g.integers(64)), int(g.integers(24, 232)), 1 if y < 60 else 2))
        y += 2 + int(near * 4.4)
    # On the water, from 41 on (nearer to the horizon a row can stand in the sky, when that leans), others: one every two or three
    # lines, a line high, none wider at its best than the last in the sky; the nearer the livelier. How they thin out toward the
    # column's end is `path`'s.
    out, y, g = [r for r in out if r[0] < 41], 41, np.random.default_rng(31)
    while y < 146:
        near = y / 146
        out.append((y, 7, round(180 + 1500 * near ** 1.2), int(g.integers(64)), int(g.integers(24, 200)), 1))
        y += 2 + int(g.random() < .1 + .5 * near)
    return out


def _noise():
    g = np.random.default_rng(5)
    t = np.arange(64) * math.tau / 64
    v = sum(g.normal() / k ** .5 * np.cos(k * t + g.uniform(0, 6.3)) for k in range(1, 9))
    v = np.argsort(np.argsort(v))                               # evenly spread
    return [int(q) * 195 // 63 for q in v]


PATH_ROWS, NOISE = _path_rows(), _noise()
PATH = [0, 0, 0, 0, 0, 0, 0]                # strength (0: none), the sun's x on the canvas, which bands of 8 lines from 32 under
                                        #   the horizon on are water, the time, the outer colour | the inner one << 8


def path(pix, mask, shift, st):
    strong, sx, wet, wave, cols, down, taper = PATH
    n, line = 0, EYE + shift - TOP_BAR - fm(sx - 128, LEAN[0])      # the horizon, where the sun stands over it
    for off, half, pace, phase, need, lines in PATH_ROWS if strong else ():
        if off >= down:                                         # (its end)
            break
        y = line + off
        if y < BARS[0]:
            continue
        if y + lines > BARS[1]:
            break
        if need >= strong or (k := y - (EYE + shift - TOP_BAR) - 32) >= 0 and not wet >> (k >> 3) & 1:
            continue
        k = ((wave * pace & 0xFFFF) >> 10) + phase & 63
        half_now, there = (half * (NOISE[k + 21 & 63] + 60) >> 8) + 1, NOISE[k + 21 & 63]
        x = sx + (half * NOISE[k] >> 8) - (half * 3 >> 3) + fm(off, LEAN[0])
        if (left := fm(down - off << 7, taper)) < 256 and taper:      # it thins out: 0 at its end .. 256
            if left < 128 and there >= 167:                     # (in the nearer half a dot is out now and then)
                continue
            w = (half_now * (left * left >> 8) >> 7) + 1         # dots
            a = x - (w >> 1)
            spans = [(a, w, cols & 15), (a + (w - (w * 5 >> 3) >> 1), w * 5 >> 3, cols >> 12)] if w > 1 else [(a, 1, cols & 15 if phase & 1 else cols >> 12)]
            for a, w, c in spans:
                a, b = max(a, 0), min(a + w, W)
                if a < b:
                    n += lines
                    pix[y:y + lines, a:b] = c
                    mask[y >> 4:(y + lines - 1 >> 4) + 1, a >> 4:(b - 1 >> 4) + 1] = True
            continue
        bars = [(x, half_now, cols & 15), (x, half_now * 5 >> 3, cols >> 12)]
        for x, q, c in bars:
            a, b = max(x - q, 0), min(x + q, W)
            if a < b:
                n += lines
                for j in range(lines):
                    pix[y + j, a:b] = c
                mask[y >> 4:(y + lines - 1 >> 4) + 1, a >> 4:(b - 1 >> 4) + 1] = True
    st["bars"] = n


LATE = [False]                          # the lighthouse is lit: the sun's bars are drawn last, or its light would cover them
OWN = None                              # a dictionary: a prop's number, a mesh's name for the plane -> how many of its dots are seen


def paint(objs, light, ambient=5, shift=0, with_path=False):
    """objs in painting order (farthest first) -> the canvas, the cells its
    triangles may have touched, counts."""
    pix = np.zeros((H, W), np.uint8)
    mask = np.zeros((CH, CW), bool)
    COST.update(edges=0, runs=0, bytes8=0, quarters=0)
    st = dict(verts=0, faces=0, tris=0, pixels=0, near=0)
    if with_path and not LATE[0]:
        path(pix, mask, shift, st)
    whole, seen = pix, []
    for o in objs:
        if OWN is not None:                                 # who is seen at all? (cast.py, plan_hidden)
            pix = np.zeros((H, W), np.uint8)
            seen.append((o, pix))
        m = matrix(o)
        L = light_in(m, light)
        ms = scaled(m, o)
        cam3 = [corner(v, ms, o) for v in o.mesh.verts]
        sv = [project(*q, shift) for q in cam3]
        st["verts"] += len(sv)
        # the eye in the object's own space, px x 32: what cannot face it is not drawn
        e = (s16(-o.u), s16(H4 - o.h), s16(-(o.d + BACK4)))
        E = [s16(s16(fm(s16(e[0] * 8), m[0][i]) + fm(s16(e[1] * 8), m[1][i]) + fm(s16(e[2] * 8), m[2][i])) << 2) for i in range(3)]
        for rp, n, idx in o.mesh.faces:
            st["faces"] += 1
            if fm(plane_of(o.mesh, n, idx), o.size) - s16(fm(n[0] << 8, E[0]) + fm(n[1] << 8, E[1]) + fm(n[2] << 8, E[2])) >= 0:
                continue
            p = [sv[i] for i in idx]
            if None in p:
                p = [project(*q, shift, True) for q in clip([cam3[i] for i in idx])]
                st["near"] += 1
                if len(p) < 3:
                    continue
            dot = s16(fm(n[0] << 8, L[0]) + fm(n[1] << 8, L[1]) + fm(n[2] << 8, L[2]))
            col = pair(o.tone or rp, max(0, min(15, ambient + o.lift + (dot >> 3))))
            LOG.append((col, o.mesh.name, idx, p))
            xs, ys = [v[0] for v in p], [v[1] for v in p]
            if min(ys) >= max(ys) or max(ys) <= BARS[0] or max(xs) <= 0 or min(xs) >= W or min(ys) >= BARS[1]:
                continue
            mask[max(min(ys), BARS[0]) >> 4:(min(max(ys), BARS[1]) - 1 >> 4) + 1, max(min(xs), 0) >> 4:(min(max(xs), W) - 1 >> 4) + 1] = True
            fill(pix, p, col, st)
    if with_path and LATE[0]:
        path(whole, mask, shift, st)
    if OWN is not None:
        left = np.ones((H, W), bool)
        for o, q in reversed(seen):
            k = o.mesh.name if o.who is None else o.who
            OWN[k] = OWN.get(k, 0) + int((left & (q > 0)).sum())
            left &= q == 0
    return whole, mask, st


SMALL = 2                               # a cell with so few filled quarters becomes 8 x 8 sprites
ENTRIES, SLIVERS, HIDE = 128, 34, 224
CELL_ATTR = 0x3000                      # OBJ palette 0, in front


def unit_tile(u):
    return (u >> 3) * 32 + (u & 7) * 2


def pack(pix, mask, sprites=(), st=None):
    """The canvas as tiles and an OAM list. sprites: (x, y, word), x and y on
    the canvas, 16 x 16, in the order they may have what the cells leave.
    -> 9 KB of tiles, entries (x, y, word, big), units used."""
    out = np.zeros((UNITS * 4 + 32, 8, 8), np.uint8)
    ents, band, flat = [], [0] * CH, {}
    unit, small, quarter, lost, again, whole = 0, 0, 4, 0, 0, 0
    for r in range(CH):
        for c in range(CW):
            if not mask[r, c]:
                continue
            q = [pix[r * 16 + 8 * (k >> 1):r * 16 + 8 * (k >> 1) + 8, c * 16 + 8 * (k & 1):c * 16 + 8 * (k & 1) + 8] for k in range(4)]
            full = [bool(v.any()) for v in q]
            n = sum(full)
            if not n:
                continue
            if n > SMALL:
                k = int(pix[r * 16, c * 16])                    # a cell of one colour: one unit does for all of them
                one = bool((pix[r * 16:r * 16 + 16, c * 16:c * 16 + 16] == k).all())
                if one and k in flat and len(ents) < ENTRIES:
                    ents.append((c * 16, r * 16, flat[k], 1))
                    band[r] += 2
                    again += 1
                    continue
                if unit == UNITS or len(ents) == ENTRIES:
                    lost += 1
                    continue
                t = unit_tile(unit)
                unit += 1
                whole += 1
                if one:
                    flat[k] = t
                for k in range(4):
                    out[t + (k >> 1) * 16 + (k & 1)] = q[k]
                ents.append((c * 16, r * 16, t, 1))
                band[r] += 2
                continue
            for k in (0, 2, 1, 3):
                if not full[k]:
                    continue
                if len(ents) == ENTRIES:
                    lost += 1
                    continue
                if quarter == 4:
                    if unit == UNITS:
                        lost += 1
                        continue
                    small, quarter = unit, 0
                    unit += 1
                t = unit_tile(small) + (quarter >> 1) * 16 + (quarter & 1)
                quarter += 1
                COST["quarters"] += 1
                out[t] = q[k]
                ents.append((c * 16 + 8 * (k & 1), r * 16 + 8 * (k >> 1), t, 0))
                band[r] += 1
    ents = [(x, y + TOP_BAR - 1, t | CELL_ATTR, big) for x, y, t, big in ents]
    dropped = 0
    for x, y, w in sprites:
        if len(ents) == ENTRIES:
            dropped += 1
            continue
        n = 1 if w & 0x4000 else 2                               # a small one: 8 x 8, in the middle of the 16
        x, y, w = (x, y, w) if n == 2 else (x + 4, y + 4, w - 0x4000)
        rows = [k for k in {y >> 4, (y + 8 * n - 1) >> 4} if 0 <= k < CH]
        if any(band[k] + 2 > SLIVERS for k in rows):
            dropped += 1
            continue
        for k in rows:
            band[k] += n
        ents.append((x & 511, (y + TOP_BAR - 1) & 255, w, n - 1))
    if st is not None:
        st.update(marked=int(mask.sum()), units=unit, entries=len(ents), lost=lost, dropped=dropped, slivers=max(band), again=again, whole=whole)
    return out, ents, unit


# ---- the view job: world -> camera, what is in view, what is painted first --
EDGE = round(1.25 * 128 / FOCAL * 32768)       # (a quarter more, for the lean) half the screen's width over its focal length
BACK4 = round(EYE_BACK * 4)
LOD0, LOD1, LOD2 = round(2048 * 1.1), round(2048 * .6), round(2048 * .3)        # by size on the screen: 2048 = a world px is one
F_NEAR, F_LOD, F_FOUR = 4, 0x80, 0x81    # sprite flags: drawn close by only; three sizes of art; and a third, 8 x 8, a dot behind it
NEARD4 = 150 * 4


def inverse(alt):
    return 4194304 // alt               # 1 / height, 2.14


@dataclass
class Rec:
    """An object as the 65816 or the world's list states it."""
    mesh: Mesh
    x: int                              # world px; raw: U, quarter camera px
    y: int                              # raw: D
    h: int                              # quarter px (world; raw: camera)
    yaw: int = 0
    pitch: int = 0
    roll: int = 0
    lift: int = 0
    size: int = 16384
    far: Mesh | None = None
    fard: int = 0                       # quarter camera px
    raw: bool = False
    keep: bool = False                  # never shed: always seen to the full reach
    stand: bool = False                 # on the ground: its far parts lie flat, its near ones stand
    row: bool = False                   # a piece of a chain: at the reach's end it lies down corner by corner
    tone: str = ""                      # one ramp for all its faces, whatever theirs are
    who: int | None = None


def ground(x, y, cam):
    """World px -> (U, D), quarter camera px."""
    camx, camy, head, inv = cam
    s, c = SIN1024[head], SIN1024[head + 256]
    dx, dy = (((x - camx + 512) & 1023) - 512) * 32, (((y - camy + 512) & 1023) - 512) * 32
    d = s16(-s16(fm(dx, s) + fm(dy, c)))
    u = s16(fm(dx, c) - fm(dy, s))
    return fm(u, inv), fm(d, inv)


def scales(a, b):
    """The floor's scale on its lines a to b - 1, counted from SEAM: 256ths of a world px a screen px at height 256."""
    return [round(KS / (k + K0)) for k in range(a, b)]


RISES = 9                               # not all of what 5 degrees would want: what is masked at the other side was panorama


def land_edge(st):
    """How the land's edge leans, from the panorama's step `st` (2,048 x the tangent): how many lines higher the
    floor begins, and for each of the 26 lines from there on what is masked, (left, right) or None. (fs_edge)"""
    if st == 0:
        return 0, [None] * 26
    rise, q, out = min(abs(st) + 15 >> 4, RISES), 32768 // abs(st), []
    x = 2048 + (2 * rise - 1) * (q >> 1)
    for _ in range(26):
        k = min(x >> 4, 256)
        out.append(None if k <= 0 else (0, k - 1) if st > 0 else (256 - k, 255))
        x -= q
    return rise, out


def rows(scale, heading, alt, n):
    """The floor's matrix, (A, B, C, D) a line: scale = the 256ths of a world px
    a screen px is at height 256, by line; heading 0..1023, alt in world px."""
    s, c = SIN1024[heading], SIN1024[heading + 256]
    out = []
    for v in scale[:n]:
        r = s16((v * 16 * round(alt * 64) >> 15) * 2)
        a, b = fm(r, c), fm(r, s)
        k = s16(v * 16 * LEAN[2] >> 15)
        out.append((s16(a + 4 * fm(b, k) + 4) >> 3, s16(b + 4) >> 3, s16(4 * fm(a, k) - b + 4) >> 3, s16(a + 4) >> 3))
    return out


SPARE = 840                             # quarter px: shed down to here, everything is drawn as from afar
FADE = 256                              # quarter px over which the reach's far end lies down
PLANE_D = 26 * 4                        # where the plane flies


def view(recs, cam, reach, near=None):
    """`near`: the reach for everything that may be shed (else `reach` too)."""
    head, inv = cam[2], cam[3]
    full, out = reach, []
    for o in recs:
        if not o.size:
            continue
        if o.raw:
            out.append(Obj(o.mesh, o.x, o.h, o.y, o.yaw, o.pitch, o.roll, o.size, o.lift, o.yaw * 4, 0, o.y + o.fard))
            continue
        reach = full if o.keep or near is None else near
        U, D = ground(o.x, o.y, cam)
        size = s16(fm(o.size, inv) << 2)
        r = fm(round(o.mesh.radius * 4) << 2, size)
        if D + r < -NEAR * 4 or D - r > reach:
            continue
        if abs(U) - r > fm((D + BACK4) * 2, EDGE) + 16:
            continue
        flat, gone = 0, reach - D
        if o.row:                       # corner by corner: the ridge stays one thing
            flat = reach if D + r > reach - FADE else 0
        else:
            if o.stand:                 # what stands grows out of its foot's middle, from half its width before the reach on
                gone += r >> 1
            elif D - r < -NEAR * 4:     # a balloon is never seen cut open
                continue
            if gone < 0:
                continue
            if gone < FADE:
                size = s16(fm(size, gone << 6) << 2)
        mesh = o.far if o.far and (D > o.fard or reach <= SPARE) else o.mesh
        out.append(Obj(mesh, U, fm(o.h << 2, inv), D, 0, o.pitch, o.roll, size, o.lift, (o.yaw * 4 + head) & 1023, flat, D, o.tone, o.who))
    return sorted(out, key=lambda q: -q.key)


def sprites_in(lists, cam, shift, most=40, seen=None):
    """lists: [([(x, y, h, flags, word)], ax, ay)] -> [(x, y, word)]. `seen`: how far, quarter camera px."""
    out = []
    for recs, ax, ay in lists:
        for x, y, h, fl, w in recs:
            if len(out) == most:
                break
            U, D = ground(x + ax, y + ay, cam)
            if fl & F_NEAR and D > NEARD4 or seen is not None and D >= seen:
                continue
            U, G = lean(U, fm(h << 4, cam[3]))
            p = project(U, G, D, shift)
            if p is None:
                continue
            X, Y = p[0] - 8, p[1] - 8
            if not (-16 < X < 256 and -16 < Y < H):
                continue
            if fl & F_LOD:
                r = fm(RK[(D + NEAR * 4) >> 1], cam[3])
                w += 2 * ((r < LOD0) + (r < LOD1))
                if fl & 1 and r < LOD1:
                    w += 0x4000 + (r < LOD2)
            out.append((X, Y, w))
    return out


def slope(dx, dy, frac=6):
    return s16(dx * INV[dy] >> 15 - frac)


def fill(pix, p, col, st):
    """A convex polygon, clockwise on screen when it faces us: from its top
    corner the next ones run down the right side, the ones before down the left."""
    n = len(p)
    top = min(range(n), key=lambda i: p[i][1])              # the first of the highest
    left = max(v[1] for v in p) - p[top][1]                 # lines to go
    y = p[top][1]
    if left == 0:
        return
    st["tris"] += 1
    il = ir = top
    hl = hr = 0
    # 8.8 from a pixel left of it, mod 256 px; 10.6 for one that is wider
    lo = min(v[0] for v in p) - 1
    frac = 6 if max(v[0] for v in p) - lo >> 8 else 8          # (as the chip has it: 255 px are not yet wide)
    unit = lambda x: x if frac == 6 else x - (lo << 8) & 0xFFFF      # noqa: E731
    at = lambda x: x >> 6 if frac == 6 else (x >> 8) + lo      # noqa: E731
    while left > 0:
        if hl == 0:
            il, xl, sl, hl = edge(p, il, -1, frac)
            xl = unit(xl)
        if hr == 0:
            ir, xr, sr, hr = edge(p, ir, 1, frac)
            xr = unit(xr)
        k = min(hl, hr)
        COST["runs"] += 1
        hl, hr, left = hl - k, hr - k, left - k
        for _ in range(k):
            if BARS[0] <= y < BARS[1]:
                a, b = max(at(xl), 0), min(at(xr), W)
                if a < b:
                    pix[y, a + (a + y & 1):b:2] = col & 15
                    if col & 15:                                # (the chip asks this of the lower digit alone, and then plots
                        pix[y, a + (a + y + 1 & 1):b:2] = col >> 4      #   the upper one even if it is 0: a gap is written)
                    st["pixels"] += b - a
                    COST["bytes8"] += ((b - 1) >> 3) - (a >> 3) + 1
                    st["spans"] = st.get("spans", 0) + 1
            xl, xr, y = (s16(xl + sl), s16(xr + sr), y + 1) if frac == 6 else (xl + sl & 0xFFFF, xr + sr & 0xFFFF, y + 1)
        if y >= BARS[1]:
            return


def edge(p, i, way, frac):
    """The next edge that goes down from corner i -> (its end, x, slope, lines)."""
    while True:
        j = (i + way) % len(p)
        COST["edges"] += 1
        dy = p[j][1] - p[i][1]
        if dy > 0:
            return j, (p[i][0] << frac) + (1 << frac - 1), slope(p[j][0] - p[i][0], dy, frac), dy
        i = j
