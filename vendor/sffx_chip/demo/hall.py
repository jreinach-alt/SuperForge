# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The first demo scene: a flight through a roofless lantern hall to a turning crystal.

    python -m demo.hall OUT_DIR [--pictures 240] [--from N] [--every N]

Renders with the reference model (the chip's exact rules) and writes to OUT_DIR:
frames/NNNN.png, records.bin (one 32,768-byte film record a picture), stats.csv.
"""
from __future__ import annotations

import argparse
import csv
import math
import struct
import sys
import time
from pathlib import Path

import numpy as np

from ref import build as B
from ref import chip as C
from ref.gp import PATTERNS
from . import art

W, H = 224, 144
FPS = 60.0988 / 2
FOCAL, NEAR = 138.0, 8.0
SEC, NSEC = 110, 8                       # a hall section, and how many
HX, TOP = 112, 118                       # half width, wall height
COLX, COLR, COLH = 66, 9, 92
END_Z = 130 + SEC * NSEC
GEM = np.array([0.0, 62.0, 860.0])
LIST = 0x1C000


class Hall:
    def __init__(self):
        tx = {n: getattr(art, n)() for n in ("floor", "wall", "column", "trim", "sky", "gem",
                                             "window", "banner")}
        for i in range(4):
            tx[f"flame{i}"] = art.flame(i / 4)
        self.texels, cmap, pal, self.rgb = art.colours(tx)
        r = self.rom = B.Rom(0x8000)                       # room for 65816 code
        self.at = {n: r.add(t.tobytes()) for n, t in self.texels.items()}
        self.cmap, self.pal = r.add(cmap), r.add(pal)
        self.proj = r.add(B.projection(W, H, FOCAL, NEAR))
        self.fog = r.add(B.fog(140, 1080))
        self.nofog = r.add(B.NO_FOG)
        self.sun = r.add(B.light((0.35, 0.75, -0.55), 190))
        self.mat, self.mats = {}, b""
        for n, fl in (("floor", 0), ("wall", 0), ("column", 0), ("trim", 0), ("sky", 0), ("gem", 0),
                      ("window", B.CLAMP_S | B.CLAMP_T),
                      ("banner", B.CUTOUT | B.TWO_SIDED | B.CLAMP_S | B.CLAMP_T),
                      ("flame", B.CUTOUT | B.CLAMP_S | B.CLAMP_T)):
            k = self.mat[n] = len(self.mat)
            t = self.texels.get(n, self.texels.get(n + "0"))
            lg = int(math.log2(t.shape[1])) | int(math.log2(t.shape[0])) << 4
            self.mats += B.cmd(B.MATERIAL, k, lg | fl, self.at.get(n, self.at.get(n + "0")))
        self.flame_attr = lg | fl
        self.lamps = [np.array([s * 46.0, 30.0, 75.0 + 2 * SEC * i + (SEC if s > 0 else 0)])
                      for i in range(4) for s in (-1, 1)]
        self.near = [self._list(self._section(k, 0)) for k in range(-1, NSEC)]
        self.far = [self._list(self._section(k, 1)) for k in range(-1, NSEC)]
        self.last = [self._list(self._section(k, 2)) for k in range(-1, NSEC)]
        self.apse = self._list(self._apse())
        self.lampost = [self._list(self._lamp(l)) for l in self.lamps]
        self.dome = self._list(self._dome())
        self.crystal = self._list(self._gem(17, 30))
        self.shard = self._list(self._octa(4, 9))
        self.sprites = [r.add(struct.pack("<7hBx", *map(int, p), 9, 30, 32 * 32, 64 * 32, 255))
                        for p in self.lamps]

    def _list(self, body: bytes) -> int:
        return self.rom.add(body + B.cmd(B.END))

    def lit(self, p, n) -> int:
        """Baked light: a cool floor plus the lamps and the crystal's glow."""
        e = 78.0
        for l in self.lamps + [GEM]:
            d = l + (0, 14, 0) - p
            r = np.linalg.norm(d) + 1e-6
            e += (380 if l is GEM else 330) * (0.25 + 0.75 * max(0.0, float(d @ n) / r)) / (1 + (r / 46) ** 2)
        return int(min(255, e))

    def _chunk(self, fill) -> bytes:
        """One culled piece of world."""
        m = B.Mesh()
        fill(m)
        body = m.emit(self.rom, False)
        return B.cmd(B.CULL, 0, len(body) // 8, self.rom.add(m.sphere())) + body

    def _prism(self, m, c, r, y0, y1, k, mat, su, sv, r1=None, cap=False):
        r1 = r if r1 is None else r1
        a = [2 * math.pi * (i + 0.5) / k for i in range(k + 1)]
        for i in range(k):
            p = [np.array([c[0] + q * math.cos(b), y, c[1] + q * math.sin(b)])
                 for b, q, y in ((a[i], r, y0), (a[i + 1], r, y0), (a[i + 1], r1, y1), (a[i], r1, y1))]
            mid = (a[i] + a[i + 1]) / 2
            N = np.array([math.cos(mid), (r - r1) / max(1, y1 - y0), math.sin(mid)])
            N /= np.linalg.norm(N)
            st = [(su * i, sv), (su * (i + 1), sv), (su * (i + 1), 0), (su * i, 0)]
            v = [(q, s, (0, 0, 0), self.lit(q, N)) for q, s in zip(p, st)]
            m.add(v[::-1], mat)
            if cap:
                t = np.array([c[0], y1, c[1]])
                m.add([(p[3], (16 + 14 * math.cos(a[i]), 16 + 14 * math.sin(a[i])), (0, 0, 0), self.lit(p[3], N)),
                       (t, (16, 16), (0, 0, 0), self.lit(t, np.array([0, 1.0, 0]))),
                       (p[2], (16 + 14 * math.cos(a[i + 1]), 16 + 14 * math.sin(a[i + 1])), (0, 0, 0),
                        self.lit(p[2], N))], mat)

    def _section(self, k: int, lod: int) -> bytes:
        """Hall section k; lod 1 and 2 are what the distance shows: fewer facets,
        no banners, then no pillars."""
        M, out, z = self.mat, b"", 40.0 + SEC * k
        up = np.array([0, 1.0, 0])
        out += self._chunk(lambda m: m.quad(
            (-HX, 0, z), (2 * HX, 0, 0), (0, 0, SEC), 4 * 64, 2 * 64, M["floor"], up,
            *((4, 2), (2, 1), (1, 1))[lod], light=lambda p: self.lit(p, up)))
        for s in (-1, 1):
            N = np.array([-s, 0, 0], float)

            def side(m):
                m.quad((s * HX, TOP, z), (0, 0, SEC), (0, -TOP, 0), 2 * 64, 2 * 64, M["wall"], N,
                       *((1, 1) if lod else (2, 2)), light=lambda p: self.lit(p, N))
                if not lod:
                    m.quad((s * (HX - 1), 100, z + 40), (0, 0, 34), (0, -66, 0), 32, 64, M["banner"], N,
                           light=lambda p: min(255, self.lit(p, N) + 40))
            out += self._chunk(side)
            if k < 0 or k == NSEC - 1 or lod == 2:
                continue

            def pillar(m):
                c = (s * COLX, z + 20)
                if lod:
                    self._prism(m, c, COLR, 0, COLH, 4, M["column"], 24, 128)
                    self._prism(m, c, COLR, COLH, COLH + 12, 4, M["trim"], 24, 32, COLR + 6)
                    return
                self._prism(m, c, COLR, 7, COLH, 6, M["column"], 16, 128)
                self._prism(m, c, COLR + 5, 0, 7, 6, M["trim"], 16, 32, COLR + 1)
                self._prism(m, c, COLR, COLH, COLH + 12, 6, M["trim"], 16, 32, COLR + 6)
            out += self._chunk(pillar)
        if 0 <= k < NSEC - 1:
            def arch(m):
                pts = [(-COLX, COLH + 12), (-40, 126), (0, 138), (40, 126), (COLX, COLH + 12)]
                F = np.array([0, 0, -1.0])
                for i, ((xa, ya), (xb, yb)) in enumerate(zip(pts, pts[1:])):
                    a, b = np.array([xa, ya, z + 12.0]), np.array([xb, yb, z + 12.0])
                    rise, back = np.array([0, 11.0, 0]), np.array([0, 0, 16.0])
                    m.quad(a + rise, b - a, -rise, 32, 32, M["trim"], F, s0=32 * i,
                           light=lambda p: self.lit(p, F))
                    if lod:
                        continue
                    n = np.cross(b - a, back)
                    n = n / np.linalg.norm(n) * (-1 if n[1] > 0 else 1)
                    m.quad(a, b - a, back, 32, 32, M["column"], n, s0=32 * i,
                           light=lambda p: self.lit(p, up))
            out += self._chunk(arch)
        return out

    def _lamp(self, l) -> bytes:
        M = self.mat
        return self._chunk(lambda m: (self._prism(m, (l[0], l[2]), 3, 0, 24, 4, M["column"], 8, 64),
                                      self._prism(m, (l[0], l[2]), 4, 24, 31, 6, M["trim"], 16, 32, 10)))

    def _apse(self) -> bytes:
        """The end: the steps under the crystal and the great window."""
        M, g = self.mat, (GEM[0], GEM[2])
        zf, F = 40.0 + SEC * NSEC, np.array([0, 0, -1.0])
        return (self._chunk(lambda m: self._prism(m, g, 46, 0, 8, 10, M["trim"], 32, 32, 42, True))
                + self._chunk(lambda m: self._prism(m, g, 26, 8, 18, 8, M["trim"], 32, 32, 22, True))
                + self._chunk(lambda m: m.quad((-HX, 1.5 * HX, zf), (2 * HX, 0, 0), (0, -1.5 * HX, 0),
                                               128, 128, M["window"], F, light=235)))

    def _dome(self) -> bytes:
        m, s, k = B.Mesh(), 1400.0, self.mat["sky"]
        m.quad((-s, s, s), (2 * s, 0, 0), (0, -s, 0), 256, 128, k, (0, 0, -1))
        m.quad((-s, s, -s), (0, 0, 2 * s), (0, -s, 0), 256, 128, k, (1, 0, 0))
        m.quad((s, s, -s), (0, 0, 2 * s), (0, -s, 0), 256, 128, k, (-1, 0, 0))
        m.quad((-s, s, -s), (2 * s, 0, 0), (0, 0, 2 * s), 256, 256, k, (0, -1, 0))
        m.quad((-s, s, -s), (2 * s, 0, 0), (0, -s, 0), 256, 128, k, (0, 0, 1))
        return m.emit(self.rom, False)

    def _gem(self, r, h) -> bytes:
        m, k, n = B.Mesh(), self.mat["gem"], 8
        ring = [np.array([r * math.cos(2 * math.pi * i / n), 0, r * math.sin(2 * math.pi * i / n)])
                for i in range(n)]
        for i in range(n):
            a, b = ring[i], ring[(i + 1) % n]
            for tip in (np.array([0, h, 0.0]), np.array([0, -h, 0.0])):
                N = np.cross(b - a, tip - a)
                N = N / np.linalg.norm(N) * (1 if N @ (a + b) > 0 else -1)
                v = [(a, (0, 31)), (b, (31, 31)), (tip, (15, 0))]
                if np.dot(np.cross(b - a, tip - b), N) < 0:
                    v = v[::-1]
                m.add(v, k, N)
        return m.emit(self.rom, True)

    def _octa(self, r, h) -> bytes:
        m, k = B.Mesh(), self.mat["gem"]
        ring = [np.array(p, float) * r for p in ((1, 0, 0), (0, 0, 1), (-1, 0, 0), (0, 0, -1))]
        for i in range(4):
            a, b = ring[i], ring[(i + 1) % 4]
            for tip in (np.array([0, h, 0.0]), np.array([0, -h, 0.0])):
                N = np.cross(b - a, tip - a)
                N = N / np.linalg.norm(N) * (1 if N @ (a + b) > 0 else -1)
                v = [(a, (0, 31)), (b, (31, 31)), (tip, (15, 0))]
                if np.dot(np.cross(b - a, tip - b), N) < 0:
                    v = v[::-1]
                m.add(v, k, N)
        return m.emit(self.rom, True)

    # ---- a picture ---------------------------------------------------------
    def camera(self, t: float):
        """t seconds of 8 -> eye, target, roll."""
        u = t / 8.0
        ease = lambda a, b, x: (lambda q: q * q * (3 - 2 * q))(min(1.0, max(0.0, (x - a) / (b - a))))
        z = -30 + 770 * (0.55 * u + 0.45 * ease(0.0, 0.9, u))
        eye = np.array([20 * math.sin(u * 7.5) * (1 - ease(0.7, 0.9, u)),
                        24 + 30 * ease(0.05, 0.55, u) + 8 * math.sin(u * 9), z])
        look = eye + (-14 * math.sin(u * 7.5 + 0.9) * (1 - ease(0.6, 0.8, u)), 8 - 6 * u, 100)
        o = ease(0.68, 1.0, u)                       # then around the crystal
        ang = -math.pi / 2 + 0.5 * o
        rad = max(120.0, GEM[2] - eye[2])
        ring = GEM + (rad * math.cos(ang), -8 + 16 * o, rad * math.sin(ang))
        eye = eye * (1 - o) + ring * o
        aim = ease(0.45, 0.72, u)
        look = look * (1 - aim) + (GEM - (0, 6, 0)) * aim
        return eye, look, 0.05 * math.cos(u * 7.5) * (1 - o)

    def picture_list(self, i: int, buffer: int, first: bool, near: float = 1.1, far: float = 2.6,
                     posts: float = 240, flames: float = 420, draw: bool = True) -> bytes:
        """What the 65816 writes into cart RAM for picture i. near, far: up to how many
        sections away a section is drawn in full, or without its smallest parts; posts, flames:
        how far the lamps are drawn. draw False leaves out the rendering (to count)."""
        t = i / FPS
        blob = bytearray(2048)                       # matrices after the list
        at = [1024]

        def put(b):
            p = at[0]
            blob[p:p + len(b)] = b
            at[0] += (len(b) + 3) & ~3
            return B.RAM_SPACE | (LIST + p)
        eye, look, roll = self.camera(t)
        c = B.cmd
        l = c(B.FRAME, buffer, W // 8 | H // 8 << 8, 0) + c(B.PALETTE, 0, 0, self.pal)
        if first:
            l += c(B.COLORMAP, 0, 0, self.cmap) + c(B.PROJ, 0, 0, self.proj) + self.mats
        l += c(B.MATERIAL, self.mat["flame"], self.flame_attr, self.at[f"flame{int(t * 12) & 3}"])
        view = put(B.matrix(B.look(eye, look, roll), eye))
        l += c(B.LIGHT, 60, 0, self.sun) + c(B.VIEW, 0, 0, view)
        l += c(B.FOG, 0, 0, self.fog)
        # what is near the camera, by distance: the game knows its own hall
        for k in range(-1, NSEC):
            d = 40.0 + SEC * k - eye[2]
            if d > -SEC - 60:
                lod = self.near if d < near * SEC else self.far if d < far * SEC else self.last
                l += c(B.CALL, 0, 0, lod[k + 1])
        l += c(B.CALL, 0, 0, self.apse)
        for s, p, post in zip(self.sprites, self.lamps, self.lampost):
            if -40 < p[2] - eye[2] < flames:
                if p[2] - eye[2] < posts:
                    l += c(B.CALL, 0, 0, post)
                l += c(B.SPRITE, self.mat["flame"], 0, s)
        l += c(B.FOG, 0, 0, self.nofog)
        l += c(B.MODEL, 0, 0, put(B.matrix(np.eye(3), eye - (0, 60, 0)))) + c(B.CALL, 0, 0, self.dome)

        def spin(a, tilt=0.0):
            ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(tilt), math.sin(tilt)
            return np.array([[ca, 0, sa], [0, 1, 0], [-sa, 0, ca]]) @ np.array([[1, 0, 0], [0, cb, -sb], [0, sb, cb]])
        l += c(B.LIGHT, 110, 0, self.sun)
        l += c(B.MODEL, 0, 0, put(B.matrix(spin(t * 1.7), GEM + (0, 3 * math.sin(t * 2), 0)))) \
            + c(B.CALL, 0, 0, self.crystal)
        for k in range(5):
            a = t * 1.1 + k * 2 * math.pi / 5
            p = GEM + (32 * math.cos(a), 9 * math.sin(2 * a + k), 32 * math.sin(a))
            l += c(B.MODEL, 0, 0, put(B.matrix(spin(-3 * t + k, 0.5), p))) + c(B.CALL, 0, 0, self.shard)
        l += (c(B.DRAW) if draw else b"") + c(B.END)
        assert len(l) <= 1024 and at[0] <= 2048
        blob[:len(l)] = l
        return bytes(blob)


def png(rows, rgb):
    from PIL import Image
    a = np.array([list(r) for r in rows], np.uint8)
    im = Image.fromarray(a, "P")
    im.putpalette(rgb.tobytes())
    return im


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--pictures", type=int, default=240)
    ap.add_argument("--from", dest="first", type=int, default=0)
    ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--profile", action="store_true")
    ap.add_argument("--slots", default="console", choices=PATTERNS, help="memory slot pattern")
    ap.add_argument("--go-line", type=int, default=0, help="the console line on which a job starts")
    a = ap.parse_args(argv)
    (a.out / "frames").mkdir(parents=True, exist_ok=True)
    hall = Hall()
    rom = hall.rom.bytes()
    (a.out / "hall.bin").write_bytes(rom)
    chip = C.Chip(rom, slots=a.slots, go_line=a.go_line)
    rows, t0 = [], time.time()
    with open(a.out / "records.bin", "wb") as rec:
        for n, i in enumerate(range(a.first, a.pictures, a.every)):
            buf = n & 1
            blob = hall.picture_list(i, buf, n == 0)
            chip.ram[LIST:LIST + len(blob)] = blob
            j = chip.run(B.RAM_SPACE | LIST)
            base = 0x8000 + 0x8000 * buf
            rec.write(chip.ram[base:base + 32768])
            png(C.picture(chip.ram, base, W, H), hall.rgb).save(a.out / "frames" / f"{i:04d}.png")
            s = j.stats
            rows.append(dict(picture=i, error=j.error, ms=round(j.ms, 3),
                             scene_ms=round(s["scene_clk"] / C.CHIP_HZ * 1000, 3), **j.perf,
                             vertices=chip.gp.data[reg("nvtx")], spans=s["spans"],
                             span_pixels=s["span_pixels"], covered=s["covered"],
                             textured=s["textured"], fetches=s["fetches"], cut_pixels=s["cut_pixels"],
                             rom_grants=j.rom_grants, ram_grants=j.ram_grants,
                             instructions=sum(chip.gp.count),
                             gp_busy_ms=round((sum(chip.gp.clocks) - s["gp_wait"]) / C.CHIP_HZ * 1000, 3)))
            if a.profile and n % 5 == 0:
                from ref import profile
                print(profile.show(chip), flush=True)
            if n % 20 == 0 or j.error:
                print(f"{i} {j.ms:.2f} ms {j.perf} err {j.error} ({time.time() - t0:.0f} s)", flush=True)
    with open(a.out / "stats.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    return 0


_regs = {}


def reg(name: str) -> int:
    """The data word of a name in the default program."""
    if not _regs:
        import importlib.util
        spec = importlib.util.spec_from_file_location("gpasm", C.ROOT / "tools" / "gpasm.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _regs.update(mod.assemble((C.ROOT / "gp" / "default.gp").read_text()).regs)
    return _regs[name]


if __name__ == "__main__":
    sys.exit(main())
