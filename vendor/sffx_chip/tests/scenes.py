# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""Test scenes as display lists."""
import math
import random

import numpy as np

from ref import build as B
from ref import chip as C

W, H = 224, 144


class Scene:
    def __init__(self, W=W, H=H, layout=0, near=8.0, focal=160.0, base=64):
        """base: ROM bytes left free in front (0x8000 for an image with 65816 code)."""
        self.rom = B.Rom(base)
        self.W, self.H, self.layout = W, H, layout
        self.cm = self.rom.add(bytes((t + 13 * r) & 255 or 1 for r in range(16) for t in range(256)))
        self.proj = self.rom.add(B.projection(W, H, focal, near))
        self.nofog = self.rom.add(B.NO_FOG)
        self.l = b""
        self.nmat = 0
        self.rnd = random.Random(7)

    def texture(self, lw, lh, seed=0, holes=False):
        r = random.Random(seed)
        d = bytes(0 if holes and r.random() < .5 else r.randint(1, 255) for _ in range(1 << lw + lh))
        return self.rom.add(d)

    def material(self, w=0, v=0):
        self.l += B.cmd(B.MATERIAL, self.nmat, w, v)
        self.nmat += 1
        return self.nmat - 1

    def tex(self, lw=6, lh=6, flags=0, seed=0):
        return self.material(lw | lh << 4 | flags, self.texture(lw, lh, seed, flags >> 10 & 3 == 2))

    def flat(self, texel, flags=0):
        return self.material(B.FLAT | flags, texel << 24)

    def view(self, eye=(0, 0, 0), target=(0, 0, 100), roll=0.0):
        self.l += B.cmd(B.VIEW, 0, 0, self.rom.add(B.matrix(B.look(eye, target, roll), eye)))

    def mesh(self, m, lit=False):
        self.l += m.emit(self.rom, lit)

    def raw(self, verts, tris, first=0, lit=False):
        """verts: (x, y, z, s, t, light); y down as seen from the identity view"""
        v = self.rom.add(b"".join(B.vertex((x, -y, z), (s, t), (0, 0, 0), l) for x, y, z, s, t, l in verts))
        t = self.rom.add(b"".join(B.tri(*q).to_bytes(4, "little") for q in tris))
        self.l += B.cmd(B.VERTS, len(verts), first | lit << 8, v) + B.cmd(B.TRIS, 0, len(tris), t)

    def screen(self, x, y, z=160):
        """The world point that projects to pixel position x, y (focal 160)."""
        return (x - self.W / 2) * z / 160, (y - self.H / 2) * z / 160, z

    def done(self, body=None, draw=True):
        l = (B.cmd(B.FRAME, 0, self.W // 8 | self.H // 8 << 8, self.layout)
             + B.cmd(B.COLORMAP, 0, 0, self.cm) + B.cmd(B.PROJ, 0, 0, self.proj)
             + B.cmd(B.FOG, 0, 0, self.nofog) + (self.l if body is None else body)
             + (B.cmd(B.DRAW) if draw else b"") + B.cmd(B.END))
        self.ptr = self.rom.add(l)
        return self

    def chip(self, **kw):
        return C.Chip(self.rom.bytes(), **kw)

    def go(self, **kw):
        c = self.chip(**kw)
        c.job = c.run(self.ptr)
        c.rows = C.picture(c.ram, 0x8000, self.W, self.H, self.layout)
        return c


def room(seed=0, cut=False, **kw):
    """A textured box with things in it: floor and walls pass beside and behind the camera."""
    s = Scene(**kw)
    mats = [s.tex(6, 6, seed=1), s.tex(5, 7, seed=2), s.tex(8, 3, seed=3), s.flat(77)]
    s.view((10, 12, -40), (0, 0, 200), 0.1)
    m = B.Mesh()
    l = lambda p: 60 + (p[2] % 190)
    m.quad((-90, -40, -80), (180, 0, 0), (0, 0, 500), 360, 700, mats[0], (0, 1, 0), 2, 3, light=l)
    m.quad((-90, -40, -80), (0, 120, 0), (0, 0, 500), 120, 700, mats[1], (1, 0, 0), 1, 3, light=l)
    m.quad((90, -40, -80), (0, 120, 0), (0, 0, 500), 120, 700, mats[2], (-1, 0, 0), 1, 3, light=l)
    m.quad((-90, -40, 420), (180, 0, 0), (0, 120, 0), 180, 120, mats[3], (0, 0, -1), light=l)
    # two boxes' faces that cut through each other
    m.quad((-40, -40, 120), (80, 0, 30), (0, 60, 0), 64, 64, mats[1], (0, 0, -1), light=200)
    m.quad((-40, -30, 150), (80, 0, -30), (0, 40, 0), 64, 64, mats[0], (0, 0, -1), light=120)
    s.mesh(m)
    if cut:
        cm = s.tex(4, 4, B.CUTOUT | B.TWO_SIDED, seed=5)
        c = B.Mesh()
        c.quad((-30, -40, 60), (60, 0, 10), (0, 60, 0), 40, 40, cm, (0, 0, -1))
        c.quad((-60, -40, 90), (90, 0, 0), (0, 70, 0), 33, 47, cm, (0, 0, -1), light=99)
        s.mesh(c)
        bill = s.rom.add(np.array([30, -40, 80, 15, 40, 16 * 32, 16 * 32, 180], "<i2").tobytes())
        s.l += B.cmd(B.SPRITE, cm, 0, bill)
    return s.done()


def lattice(seed=0, n=9, k=6, zr=(100, 400)):
    """A grid of random points covering more than the screen, every cell two triangles,
    depths random: every pixel belongs to exactly one triangle if edges are watertight."""
    s = Scene()
    r = random.Random(seed)
    f = [s.flat(1 + i) for i in range(16)]
    s.view()
    v = []
    for j in range(k):
        for i in range(n):
            x = -30 + (284 * i / (n - 1)) + (r.uniform(-12, 12) if 0 < i < n - 1 else 0)
            y = -30 + (204 * j / (k - 1)) + (r.uniform(-14, 14) if 0 < j < k - 1 else 0)
            z = r.randint(*zr)
            v.append((*s.screen(x, y, z), 0, 0, 255))
    t = []
    for j in range(k - 1):
        for i in range(n - 1):
            a, b, c, d = j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i
            m = f[r.randrange(16)]
            t += [(a, b, c, m), (a, c, d, m)] if r.random() < .5 else [(a, b, d, m), (b, c, d, m)]
    s.raw(v, t)
    return s.done()


def grid(cols=23, rows=8, **kw):
    """2 x cols x rows textured triangles over the whole picture, sharing vertices, two rows
    of the grid in the cache at a time. The default fills mode A's triangle store (368);
    grid(16, 12, W=176, H=112) that of the small modes (384)."""
    s = Scene(**kw)
    m = s.tex(7, 7)
    s.view()
    r = random.Random(3)
    n = cols + 1
    for j in range(rows + 1):
        v = [(*s.screen(-2 + (s.W + 4) * i / cols, -2 + (s.H + 4) * j / rows, r.randint(150, 260)),
              i * 9, j * 8, r.randint(30, 255)) for i in range(n)]
        a, b = (n, 0) if j & 1 else (0, n)            # this row's cache base, the last one's
        t = [] if j == 0 else [q for i in range(cols) for q in
                               ((b + i, b + i + 1, a + i + 1, m), (b + i, a + i + 1, a + i, m))]
        if t:
            s.raw(v, t, first=a)
        else:
            s.l += B.cmd(B.VERTS, n, a, s.rom.add(b"".join(
                B.vertex((x, -y, z), (u, w), (0, 0, 0), l) for x, y, z, u, w, l in v)))
    return s.done()


def long_floor(far, texels, near=1.0, n=8):
    """A floor from beside the camera to far: texture precision against distance."""
    s = Scene(near=near)
    m = s.tex(8, 8)
    s.view()
    me = B.Mesh()
    zs = [0] + [int(round(4 * (far / 4) ** (i / (n - 1)))) for i in range(n)]
    for a, b in zip(zs, zs[1:]):
        # texels: across a segment along z; as much across x
        me.quad((-b - 8, -6, a), (2 * b + 16, 0, 0), (0, 0, b - a), texels, texels, m, (0, 1, 0))
    s.mesh(me)
    return s.done()
