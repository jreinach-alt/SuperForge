#!/usr/bin/env python3
"""The lantern nave: sffx_hall's world, its chip data, and the oracle of its lists.

    python3 tools/gen_sffx_hall.py OUT_DIR

writes sffx_hall.bin (the chip data, image offset $080000 on), sffx_hall.inc
(where things are in it, for the game) and nothing else. Every texture and every
wall is made here from arithmetic. World units: the camera's eye height is 50.

Fly and Lists below are game/sffx_hall/scenes/fly.asm's update and list code
again, in the same integers: tests/test_sffx_hall.py holds the two together.
"""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sffx import colour, dl  # noqa: E402

W, H, FOCAL, NEAR = 224, 144, 140.0, 8.0
BAY, BAYS = 128, 7                      # a bay is 128 units: the game shifts by 7
HALF, WALL = 112, 120                   # half the nave's width, the wall's height
PILLAR_X, PILLAR_H = 64, 92             # pillars stand in the middle of a bay
GEM = (0, 52, 3 * BAY + 64)             # the crystal turns in the middle bay
LAMP_X = 88

# ---- textures ---------------------------------------------------------------------


def noise(w, h, cells, seed):
    """Tiling noise in 0..1, three octaves."""
    rng, out, amp = np.random.default_rng(seed), np.zeros((h, w)), 1.0
    ys, xs = np.mgrid[0:h, 0:w]
    for o in range(3):
        n = cells << o
        g = rng.random((n, n))
        fy, fx = ys * n / h, xs * n / w
        iy, ix = fy.astype(int), fx.astype(int)
        ty, tx = (3 * f * f - 2 * f ** 3 for f in (fy - iy, fx - ix))
        at = lambda j, i: g[(iy + j) % n, (ix + i) % n]
        out += amp * ((at(0, 0) * (1 - tx) + at(0, 1) * tx) * (1 - ty) + (at(1, 0) * (1 - tx) + at(1, 1) * tx) * ty)
        amp /= 2
    return out / 1.75


def blend(a, b, t):
    t = np.clip(t, 0, 1)[..., None]
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def put(img, where, rgb):
    img[where] = rgb if np.ndim(rgb) == 1 else np.broadcast_to(rgb, img.shape)[where]


def textures():
    t = {}
    y, x = np.mgrid[0:64, 0:64]
    n = noise(64, 64, 5, 101)
    # the floor: slate squares set cornerwise, a brass inlay round each
    a = np.abs((x + y) % 64 - 32)
    b = np.abs((x - y) % 64 - 32)
    img = blend((40, 58, 92), (74, 100, 132), n)
    put(img, (a < 16) ^ (b < 16), blend((134, 120, 112), (178, 164, 146), n))
    put(img, (np.abs(a - 16) < 1.5) | (np.abs(b - 16) < 1.5), (206, 160, 74))
    t["floor"] = img
    # the walls: courses of dressed stone, damp at the joints
    n = noise(64, 64, 6, 102)
    course = y // 16
    across = (x + 13 * course) % 32
    img = blend((128, 92, 96), (190, 150, 132), 0.6 * n + 0.1 * ((course * 5 + (x + 13 * course) // 32 % 2 * 3) % 4))
    img = blend(img, (70, 98, 82), (noise(64, 64, 3, 103) - 0.55) * 5)
    put(img, (y % 16 == 0) | (across == 0), (58, 42, 52))
    put(img, (y % 16 == 1) & (across > 0), img * 1.25)
    t["wall"] = img
    # the pillars: flutes
    y, x = np.mgrid[0:64, 0:32]
    f = 0.5 + 0.5 * np.cos(2 * np.pi * x / 8)
    t["pillar"] = blend((112, 96, 110), (224, 208, 186), f) * (0.8 + 0.3 * noise(32, 64, 4, 104))[..., None]
    # the gilding: a wave between two fillets
    y, x = np.mgrid[0:32, 0:32]
    img = blend((160, 104, 40), (236, 190, 92), noise(32, 32, 4, 105))
    put(img, np.abs(y - 16 - 6 * np.sin(2 * np.pi * x / 16)) < 1.8, (60, 34, 70))
    put(img, (y < 3) | (y > 28), (120, 74, 34))
    t["gilt"] = img
    # the night: two clouds and stars
    img = blend((10, 12, 38), (62, 44, 120), (noise(128, 128, 3, 106) - 0.35) * 2.4)
    img = blend(img, (52, 132, 150), (noise(128, 128, 4, 107) - 0.58) * 3)
    rng = np.random.default_rng(108)
    for k in range(120):
        i, j = rng.integers(128, size=2)
        img[i, j] = np.array((250, 244, 226)) * (0.4 + 0.6 * rng.random())
    t["night"] = img
    # the crystal: a bright core, hard edges
    img = blend((40, 150, 190), (214, 255, 250), 1 - np.hypot(x - 16, y - 20) / 18)
    put(img, (x == 0) | (x == 31) | (y > 30), (240, 255, 255))
    put(img, (x + 2 * y) % 23 < 2, (170, 240, 250))
    t["crystal"] = img
    # the window at each end: petals of coloured glass in stone
    y, x = np.mgrid[0:128, 0:128]
    r, ang = np.hypot(x - 63.5, y - 63.5), np.arctan2(y - 63.5, x - 63.5)
    glass = np.array([(232, 88, 52), (246, 196, 72), (64, 142, 216), (150, 66, 160), (74, 184, 140)], float)
    petal = np.floor((ang / (2 * np.pi) + 0.5) * 16 + (r > 36) * 0.5).astype(int) % 16
    img = glass[(petal * 2 + (r > 36)) % 5] * (0.75 + 0.4 * noise(128, 128, 8, 109))[..., None]
    put(img, r < 14, (255, 238, 180))
    edge = np.abs(((ang / (2 * np.pi) + 0.5) * 16 + (r > 36) * 0.5) % 1 - 0.5) > 0.5 - 1.6 / np.maximum(r * 0.4, 1)
    put(img, (edge & (r > 14)) | (np.abs(r - 14) < 1.6) | (np.abs(r - 36) < 1.6) | (np.abs(r - 58) < 2.5), (30, 24, 36))
    put(img, r > 60, blend((116, 88, 92), (174, 140, 124), noise(128, 128, 8, 110)))
    t["window"] = img
    # a banner, cut to a point
    y, x = np.mgrid[0:64, 0:32]
    img = blend((26, 62, 120), (52, 112, 168), 0.5 + 0.4 * np.sin(x / 3))
    put(img, (np.abs(np.abs(x - 15.5) + np.abs(y - 24) - 9) < 1.5) | (np.hypot(x - 15.5, y - 24) < 3), (240, 204, 104))
    put(img, (x < 2) | (x > 29), (226, 178, 80))
    t["banner"] = img, y < 63 - 0.9 * np.abs(np.abs(x - 15.5) - 15.5)
    # a flame in four phases
    v = 1 - y / 63
    for k in range(4):
        lean = 3 * v * np.sin(4.5 * v + k * math.pi / 2)
        wide = 10.5 * np.sqrt(np.clip(4 * v, 0, 1)) * (1 - v) * (1 + 0.25 * np.sin(9 * v - k * math.pi / 2))
        d = np.abs(x - 15.5 - lean) / np.maximum(wide, 0.01)
        img = blend(blend((255, 252, 214), (255, 170, 50), 1.4 * d + 0.3 * v), (206, 58, 30), 2 * d - 1.1 + 0.5 * v)
        t[f"flame{k}"] = img, (d < 1) & (v > 0.03)
    return t


def shade(rgb, light):
    """The colormap's rows: indigo in the dark, a warm lamp at full light."""
    k = light ** 1.2
    return rgb * k * (1.14, 1.04, 0.92) + np.array((26, 22, 60)) * (1 - k) ** 1.4


# ---- the world -----------------------------------------------------------------------

SLOTS = ("floor", "wall", "pillar", "gilt", "night", "crystal", "window", "banner", "flame")
FLAGS = {"window": dl.CLAMP_S | dl.CLAMP_T, "flame": dl.CUTOUT | dl.CLAMP_S | dl.CLAMP_T,
         "banner": dl.CUTOUT | dl.CLAMP_S | dl.CLAMP_T | dl.TWO_SIDED}
FLOOR, WALLS, SHAFT, GILT, NIGHT, CRYSTAL, WINDOW, BANNER, FLAME = range(9)


class World:
    """at: name -> image offset (or a list of them)."""

    def __init__(self):
        self.img = img = dl.Image()
        self.texels, cmap, self.palette = colour.make(textures(), shade)
        tex = {n: img.add(t.tobytes()) for n, t in self.texels.items()}
        size = lambda n: self.texels[n].shape[::-1]
        self.lamps = [(s * LAMP_X, 34, BAY * k + (32 if s < 0 else 96)) for k in range(BAYS) for s in (-1, 1)]
        self.at = at = dict(
            cmap=img.add(cmap), pal=img.add(self.palette), proj=img.add(dl.projection(W, H, FOCAL, NEAR)),
            fog=img.add(dl.fog(160, 1150)), nofog=img.add(dl.NO_FOG), sun=img.add(dl.light((0.4, 0.8, -0.45), 170)))
        for n in ("flame0", "flame1", "flame2", "flame3"):
            at[n] = tex[n]
        self.flame_w = 5 | 6 << 4 | FLAGS["flame"]
        # everything that stays between pictures, one CALL in the first list
        setup = dl.cmd(dl.COLORMAP, v=at["cmap"]) + dl.cmd(dl.PROJ, v=at["proj"])
        for k, n in enumerate(SLOTS):
            first = n if n in tex else n + "0"
            setup += dl.material(k, size(first), FLAGS.get(n, 0), tex[first])
        at["setup"] = img.add_list(setup)
        at["near"] = [img.add_list(self.bay(k, 0)) for k in range(BAYS)]
        at["mid"] = [img.add_list(self.bay(k, 1)) for k in range(BAYS)]
        at["far"] = [img.add_list(self.bay(k, 2)) for k in range(BAYS)]
        at["ends"] = img.add_list(self.ends())
        at["night"] = img.add_list(self.night())
        at["gem"] = img.add_list(self.spindle(8, 15, 27))
        at["shard"] = img.add_list(self.spindle(4, 4, 9))

    def lit(self, normal):
        """Baked light at a point of a surface facing normal: the lamps, the
        crystal, a little sky."""
        def f(p):
            e = 66.0
            for l in (*self.lamps, GEM):
                d = [l[0] - p[0], l[1] + 16 - p[1], l[2] - p[2]]
                r = math.sqrt(sum(c * c for c in d)) + 0.01
                facing = max(0.0, sum(c * m for c, m in zip(d, normal)) / r)
                e += (300 if l is not GEM else 260) * (0.3 + 0.7 * facing) / (1 + (r / 44) ** 2)
            return min(255, e)
        return f

    def ring(self, mesh, at, sides, r0, y0, r1, y1, mat, texels):
        """A band of a pillar: sides flat faces between two circles."""
        for i in range(sides):
            a, b = (2 * math.pi * (i + k) / sides for k in (0, 1))
            m = (a + b) / 2
            p = lambda ang, r, y: (at[0] + r * math.cos(ang), y, at[1] + r * math.sin(ang))
            f = self.lit((math.cos(m), 0, math.sin(m)))
            s0, s1 = texels[0] * i, texels[0] * (i + 1)
            corners = ((p(a, r1, y1), (s0, 0)), (p(b, r1, y1), (s1, 0)), (p(b, r0, y0), (s1, texels[1])),
                       (p(a, r0, y0), (s0, texels[1])))
            mesh.poly([(q, st, f(q)) for q, st in corners][::-1], mat)

    def bay(self, k, lod):
        """Bay k of the nave. lod 1 has fewer facets and no banners, lod 2 only
        the floor and the walls."""
        img, z = self.img, BAY * k
        shell = dl.Mesh()
        shell.quad((-HALF, 0, z + BAY), (2 * HALF, 0, 0), (0, 0, -BAY), (224, 128), FLOOR, self.lit((0, 1, 0)),
                   ((4, 2), (2, 1), (1, 1))[lod])
        for s in (-1, 1):
            along = (0, 0, -s * BAY)
            shell.quad((s * HALF, WALL, z + (BAY if s > 0 else 0)), along, (0, -WALL, 0), (128, 128), WALLS,
                       self.lit((-s, 0, 0)), ((2, 2), (1, 1), (1, 1))[lod])
        out = shell.culled(img)
        if lod == 2:
            return out
        for s in (-1, 1):
            m, at = dl.Mesh(), (s * PILLAR_X, z + 64)
            n = 4 if lod else 6
            self.ring(m, at, n, 9, 0 if lod else 8, 8, PILLAR_H, SHAFT, (16, 128))
            if not lod:
                self.ring(m, at, n, 14, 0, 10, 8, GILT, (16, 32))
            self.ring(m, at, n, 8, PILLAR_H, 15, PILLAR_H + 12, GILT, (16, 32))
            out += m.culled(img)
        beam = dl.Mesh()                      # from pillar to pillar, over the nave
        y, d = PILLAR_H + 12, 7
        for s in (-1, 1):
            beam.quad((s * -80, y + 14, z + 64 + s * d), (s * 160, 0, 0), (0, -14, 0), (160, 32), GILT, self.lit((0, 0, s)),
                      (1 if lod else 2, 1))
        beam.quad((-80, y, z + 64 + d), (0, 0, -2 * d), (160, 0, 0), (32, 160), GILT, self.lit((0, -1, 0)))
        out += beam.culled(img)
        if not lod:
            m = dl.Mesh()
            for s in (-1, 1):
                m.quad((s * (HALF - 2), 104, z + 64 + s * 17), (0, 0, -s * 34), (0, -68, 0), (32, 64), BANNER,
                       self.lit((-s, 0, 0)))
            out += m.culled(img)
        for x, y, lz in self.lamps[2 * k:2 * k + 2]:
            if not lod:
                m = dl.Mesh()
                self.ring(m, (x, lz), 4, 3, 0, 3, y - 5, SHAFT, (8, 64))
                self.ring(m, (x, lz), 4, 4, y - 5, 9, y, GILT, (16, 32))
                out += m.culled(img)
            out += dl.cmd(dl.SPRITE, FLAME, 0, img.add(dl.sprite((x, y - 2, lz), 9, 30, (32, 64))))
        return out

    def ends(self):
        """The two end walls with their windows, and the step under the crystal."""
        out = b""
        for z, s in ((0, 1), (BAY * BAYS, -1)):
            m = dl.Mesh()
            m.quad((s * HALF, 224, z), (-s * 2 * HALF, 0, 0), (0, -224, 0), (128, 128), WINDOW, lambda p: 225)
            out += m.culled(self.img)
        m = dl.Mesh()
        self.ring(m, (GEM[0], GEM[2]), 8, 34, 0, 30, 10, GILT, (32, 32))
        m.poly([((GEM[0] + 30 * math.cos(-a), 10, GEM[2] + 30 * math.sin(-a)),
                 (32 + 30 * math.cos(-a), 32 + 30 * math.sin(-a)), 210) for a in np.arange(8) * math.pi / 4], FLOOR)
        return out + m.culled(self.img)

    def night(self):
        """A box of sky round the camera; no light, no floor."""
        m, r = dl.Mesh(), 1300
        full = lambda p: 255
        for dx, dz in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            m.quad((r * dx - r * dz, r, r * dz + r * dx), (2 * r * dz, 0, -2 * r * dx), (0, -r - 100, 0),
                   (256, 128), NIGHT, full)
        m.quad((-r, r, -r), (2 * r, 0, 0), (0, 0, 2 * r), (256, 256), NIGHT, full)
        return m.commands(self.img)

    def spindle(self, sides, r, h):
        """Two cones base to base, lit by the chip."""
        m = dl.Mesh(lit=True)
        for i in range(sides):
            a, b = (2 * math.pi * (i + k) / sides for k in (0, 1))
            p, q = ((r * math.cos(t), 0, r * math.sin(t)) for t in (a, b))
            for tip in (h, -h):
                flat = np.array((h * math.cos((a + b) / 2), math.copysign(r, tip), h * math.sin((a + b) / 2)))
                n = tuple(flat / np.linalg.norm(flat))
                tri = [(p, (0, 31), n), (q, (31, 31), n), ((0, tip, 0), (16, 0), n)]
                m.poly(tri if tip < 0 else tri[::-1], CRYSTAL)
        return m.commands(self.img)


# ---- the game's own arithmetic, again ----------------------------------------------------

BUTTONS = {"up": 1 << 11, "down": 1 << 10, "left": 1 << 9, "right": 1 << 8, "l": 1 << 5, "r": 1 << 4,
           "x": 1 << 6, "b": 1 << 15, "y": 1 << 14, "a": 1 << 7, "start": 1 << 12}
START = dict(yaw=0, pitch=0, x=0, y=50 << 8, z=40 << 8, vturn=0, vlook=0, vfwd=0, vside=0, vrise=0)
TURN, LOOK, SPEED, RISE = 560, 288, 1400, 700
XMAX, YMIN, YMAX, ZMIN, ZMAX = 90 << 8, 14 << 8, 100 << 8, 22 << 8, (BAY * BAYS - 22) << 8
LOOK_MAX = 0x1C00
MID = 4                                 # bays nearer than this have pillars
CLEAR = 21                              # units kept from a pillar's axis


def s16(v):
    return (v & 0xFFFF) - ((v & 0x8000) << 1)


class Fly:
    """fly.asm's fly_step, one picture at a time."""

    def __init__(self, **state):
        self.__dict__.update(START, **state)

    def state(self):
        return {k: self.__dict__[k] for k in START}

    @staticmethod
    def _ease(v, want):
        d = want - v
        return want if -3 <= d <= 3 else v + (d >> 2)

    @staticmethod
    def _axis(pad, plus, minus, amount):
        return amount if pad & BUTTONS[plus] else -amount if pad & BUTTONS[minus] else 0

    def _blocked(self, x, z):
        return (abs(abs(x >> 8) - PILLAR_X) < CLEAR and abs(((z >> 8) & 127) - 64) < CLEAR)

    def step(self, pad: int):
        ax = self._axis
        self.vturn = self._ease(self.vturn, ax(pad, "right", "left", TURN))
        self.vlook = self._ease(self.vlook, ax(pad, "y", "a", LOOK))
        self.vfwd = self._ease(self.vfwd, ax(pad, "up", "down", SPEED))
        self.vside = self._ease(self.vside, ax(pad, "r", "l", SPEED))
        self.vrise = self._ease(self.vrise, ax(pad, "x", "b", RISE))
        self.yaw = (self.yaw + self.vturn) & 0xFFFF
        self.pitch = max(-LOOK_MAX, min(LOOK_MAX, self.pitch + self.vlook))
        self.y = max(YMIN, min(YMAX, self.y + self.vrise))
        s, c = dl.sin(self.yaw), dl.cos(self.yaw)
        m = lambda a, b: (a * b) >> 14
        x = max(-XMAX, min(XMAX, self.x + m(s, self.vfwd) + m(c, self.vside)))
        if not self._blocked(x, self.z):
            self.x = x
        z = max(ZMIN, min(ZMAX, self.z + m(c, self.vfwd) - m(s, self.vside)))
        if not self._blocked(self.x, z):
            self.z = z


def picture_list(at: dict, fly: Fly, n: int, ram: int):
    """fly.asm's fly_list for picture n: a dl.List. ram: ES_X_SFX_LIST_OFS."""
    a, c = dl.List(n & 1, ram), dl.cmd
    a.frame(W, H)
    a.put(c(dl.PALETTE, v=at["pal"]))
    if n == 0:
        a.put(c(dl.CALL, v=at["setup"]))
    a.put(c(dl.MATERIAL, FLAME, 5 | 6 << 4 | FLAGS["flame"], at[f"flame{n >> 2 & 3}"]))
    eye = (fly.x, fly.y, fly.z)
    a.put(c(dl.LIGHT, 100, 0, at["sun"]), c(dl.FOG, v=at["fog"]),
          c(dl.VIEW, v=a.mtx(dl.view_matrix(fly.yaw, fly.pitch, eye))))
    here = fly.z >> 15
    for k in range(BAYS):
        d = abs(k - here)
        a.put(c(dl.CALL, v=at["near" if d < 2 else "mid" if d < MID else "far"][k]))
    a.put(c(dl.CALL, v=at["ends"]), c(dl.FOG, v=at["nofog"]),
          c(dl.MODEL, v=a.mtx(dl.yaw_matrix(0, eye))), c(dl.CALL, v=at["night"]),
          c(dl.MODEL, v=a.mtx(dl.yaw_matrix(n * 420, tuple(g << 8 for g in GEM)))), c(dl.CALL, v=at["gem"]))
    for k in range(3):
        t = n * 300 + k * 21845
        pos = (dl.sin(t) >> 1, (GEM[1] << 8) + (dl.sin(2 * t) >> 3), (GEM[2] << 8) + (dl.cos(t) >> 1))
        a.put(c(dl.MODEL, v=a.mtx(dl.yaw_matrix(-t * 2, pos))), c(dl.CALL, v=at["shard"]))
    a.put(c(dl.DRAW))
    return a


def write(out: Path):
    w = World()
    at = w.at
    out.mkdir(parents=True, exist_ok=True)
    (out / "sffx_hall.bin").write_bytes(w.img.b)
    lines = ["; GENERATED by tools/gen_sffx_hall.py: image offsets (the chip's pointers)"]
    lines += [f"HALL_{n.upper()} = {v:#08x}".replace("0x", "$") for n, v in at.items() if isinstance(v, int)]
    lines += [f"HALL_FLAME_W = {w.flame_w}", f"HALL_BYTES = {len(w.img.b)}", ".macro HALL_BAY_TABLES"]
    for n in ("near", "mid", "far"):
        lines += [f"hall_{n}:", "    .dword " + ", ".join(f"${v:06X}" for v in at[n])]
    k = dict(TURN=TURN, LOOK=LOOK, SPEED=SPEED, RISE=RISE, BAYS=BAYS, MID=MID, CLEAR=CLEAR, PILLAR_X=PILLAR_X, GEM_Y=GEM[1], GEM_Z=GEM[2],
             XMAX=XMAX, YMIN=YMIN, YMAX=YMAX, ZMIN=ZMIN, ZMAX=ZMAX, LOOK_MAX=LOOK_MAX, START_Y=START["y"], START_Z=START["z"])
    lines += [".endmacro"] + [f"FLY_{n} = {v}" for n, v in k.items()]
    (out / "sffx_hall.inc").write_text("\n".join(lines) + "\n")
    print(f"  sffx_hall.bin: {len(w.img.b)} B of chip data")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    write(Path(sys.argv[1]))
