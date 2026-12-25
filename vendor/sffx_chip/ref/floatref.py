# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""An independent floating-point renderer, used only to check the reference.

It shares no code with ref/gp.py, ref/chip.py or the GP program, and works differently:
it reads the display list into view-space triangles and solves every pixel's ray against
each triangle's 3x3 vertex matrix, so there is no projection of vertices, no clipping, no
edge walking and no setup. What it returns per pixel is continuous (depth, texels, light).
"""
from __future__ import annotations

import struct

import numpy as np

EDGE = 1 / 16                       # pixel: "too close to an edge to call"


class FloatScene:
    def __init__(self, rom: bytes, ram: bytes, ptr: int):
        self.mem = (rom, ram)
        self.mats, self.tris, self.points = {}, [], []
        self.V = (np.eye(3), np.zeros(3))
        self.lw, self.amb, self.fog = np.zeros(3), 0.0, (1e9, 1.0)
        self.cache = [None] * 64
        self._list(ptr)

    def _get(self, ptr, fmt):
        m = self.mem[ptr >> 24]
        return struct.unpack_from("<" + fmt, m, ptr & 0xFFFFFF)

    def _matrix(self, ptr):
        r = np.array(self._get(ptr, "9h"), float).reshape(3, 3) / 16384
        return r, np.array(self._get(ptr + 20, "3i"), float) / 256

    def _list(self, ptr):
        while True:
            op, p, w, v = self._get(ptr, "BBHI")
            ptr += 8
            if op == 0:
                return
            elif op == 1:
                self._list(v)
            elif op == 2:
                ptr = v
            elif op == 3:
                pass                        # nothing is skipped: culling must not show
            elif op == 4:
                self.W, self.H = (w & 255) * 8, (w >> 8) * 8
                self.tris, self.points = [], []
            elif op == 5:
                pass
            elif op == 6:
                f = self._get(v, "13i")
                self.near = f[0] / 16384
                self.f = f[1] / 32768 * self.near, f[2] / 32768 * self.near
                self.c = f[3] / 16, f[4] / 16
            elif op == 7:
                r, pos = self._matrix(v)
                self.V = self.MV = (r, -r @ pos)
                self.lm = self.lw
            elif op == 8:
                r, pos = self._matrix(v)
                self.MV = (self.V[0] @ r, self.V[0] @ pos + self.V[1])
                self.lm = r.T @ self.lw
            elif op == 9:
                self.amb, self.lw = p, np.array(self._get(v, "3h"), float) / 16384
            elif op == 10:
                e, k = self._get(v, "2i")
                self.fog = e / 16384, k / 1024      # factor in 1/256
            elif op == 11:
                self.mats[p] = (w, v & 0xFFFFFF, v >> 24)
            elif op == 14:
                for i in range(p):
                    x, y, z, s, t, a, b, c, l = self._get(v + 16 * i, "5h3bB")
                    q = self.MV[0] @ np.array([x, y, z], float) + self.MV[1]
                    if w >> 8 & 1:
                        l = min(255.0, self.amb + max(0.0, float(np.dot((a, b, c), self.lm))))
                    self.cache[(w & 255) + i] = (q, s / 32, t / 32, self._fog(l, q[2]))
                    if q[2] > self.near:
                        self.points.append((self.f[0] * q[0] / q[2] + self.c[0],
                                            self.f[1] * q[1] / q[2] + self.c[1], q[2]))
            elif op == 15:
                for i in range(w):
                    r, = self._get(v + 4 * i, "I")
                    self.tris.append(([self.cache[r >> k & 511] for k in (0, 9, 18)], r >> 27))
            elif op == 16:
                x, y, z, hw, h, tw, th, l = self._get(v, "7hB")
                q = self.MV[0] @ np.array([x, y, z], float) + self.MV[1]
                l = self._fog(l, q[2])
                c = [(q + (dx * hw, dy * h, 0), (dx + 1) / 2 * (tw - 1) / 32, (dy + 1) * (th - 1) / 32, l)
                     for dx, dy in ((-1, -1), (1, -1), (1, 0), (-1, 0))]
                self.tris += [([c[0], c[1], c[2]], p), ([c[0], c[2], c[3]], p)]

    def _fog(self, l, z):
        return l * min(1.0, max(0.0, (self.fog[0] - z) * self.fog[1] / 256))

    def render(self, tie: float = 2e-4):
        """tie: relative depth difference of two surfaces that is too close to call.
        -> dict of (H, W) arrays: base, s, t, z (inf = nothing), light, near_edge."""
        W, H = self.W, self.H
        px = (np.arange(W) + 0.5 - self.c[0]) / self.f[0]
        py = (np.arange(H) + 0.5 - self.c[1]) / self.f[1]
        X, Y = np.meshgrid(px, py)
        o = {k: np.zeros((H, W)) for k in ("base", "s", "t", "light")}
        o["z"] = np.full((H, W), np.inf)
        o["near_edge"] = np.zeros((H, W), bool)
        rom = np.frombuffer(self.mem[0], np.uint8)
        for cut in (False, True):
            for vs, m in self.tris:
                w, base, flat = self.mats[m]
                kind = w >> 10 & 3
                if (kind == 2) != cut:
                    continue
                M = np.array([v[0] for v in vs]).T
                det = np.linalg.det(M)
                if abs(det) < 1e-9 or (det < 0 and not w >> 12 & 1):
                    continue
                I = np.linalg.inv(M)
                lam = [I[i, 0] * X + I[i, 1] * Y + I[i, 2] for i in range(3)]
                g = [np.hypot(I[i, 0] / self.f[0], I[i, 1] / self.f[1]) for i in range(3)]
                d = np.minimum.reduce([l / max(k, 1e-30) for l, k in zip(lam, g)])      # pixels inside
                iz = lam[0] + lam[1] + lam[2]
                with np.errstate(divide="ignore", invalid="ignore"):
                    z = np.where(iz > 0, 1 / iz, np.inf)
                    s, t, l = (sum(a * v[k] for a, v in zip(lam, vs)) * z for k in (1, 2, 3))
                front = (iz > 0) & (z >= self.near)
                # undecidable: beside this edge, or a depth tie, and not hidden anyway
                o["near_edge"] |= (np.abs(d) < EDGE) & front & (z < o["z"] * 1.001)
                o["near_edge"] |= (np.abs(z - self.near) < 0.01) & (d > -EDGE)
                hit = front & (d >= 0) & (z < o["z"])
                with np.errstate(invalid="ignore"):
                    close = front & (d >= 0) & (np.abs(z - o["z"]) < tie * z)
                o["near_edge"] |= close
                if cut:
                    lw, lh = w & 15, w >> 4 & 15
                    si = np.floor(np.where(hit, s, 0)).astype(int)
                    ti = np.floor(np.where(hit, t, 0)).astype(int)
                    si = np.clip(si, 0, (1 << lw) - 1) if w >> 8 & 1 else si & (1 << lw) - 1
                    ti = np.clip(ti, 0, (1 << lh) - 1) if w >> 9 & 1 else ti & (1 << lh) - 1
                    hit &= rom[base + (ti << lw) + si] != 0
                    o["near_edge"] |= front & (d >= 0)      # texel edges: checked by eye
                for k, v in (("s", s), ("t", t), ("z", z), ("light", l)):
                    o[k][hit] = v[hit]
                o["base"][hit] = base
                o["mat"] = o.get("mat", np.full((H, W), -1))
                o["mat"][hit] = m
        return o


def compare(chip, ptr: int, base_ram: bytes | None = None, tie: float = 2e-4) -> dict:
    """Run a list on the chip with tracing and against this renderer."""
    ram0 = bytes(chip.ram) if base_ram is None else base_ram
    fs = FloatScene(chip.rom, ram0, ptr)
    chip.trace = {}
    job = chip.run(ptr)
    tr, chip.trace = chip.trace, None
    o = fs.render(tie)
    W, H = fs.W, fs.H
    n = covered = cov_bad = 0
    tex_err, z_err, l_err = [], [], []
    for y in range(H):
        for x in range(W):
            a = tr.get((x, y))
            hit = np.isfinite(o["z"][y, x])
            if a is None and not hit:
                continue
            covered += 1
            if o["near_edge"][y, x]:
                continue
            if (a is None) != (not hit) or a[0] != o["base"][y, x]:
                cov_bad += 1
                continue
            n += 1
            z = fs.near * 2 ** 24 / a[3]
            z_err.append(abs(z / o["z"][y, x] - 1))
            l_err.append(abs(a[4] - o["light"][y, x]))
            w = fs.mats[int(o["mat"][y, x])][0]
            if w >> 10 & 3 != 1:
                e = 0.0
                for v, i, lg, cl in ((o["s"], a[1], w & 15, w >> 8 & 1),
                                     (o["t"], a[2], w >> 4 & 15, w >> 9 & 1)):
                    size = 1 << lg
                    v = v[y, x]
                    if cl:
                        d = abs(min(max(v, 0), size - 0.5) - (i + 0.5))
                    else:
                        d = abs((v - (i + 0.5) + size / 2) % size - size / 2)
                    e = max(e, d - 0.5)
                tex_err.append(max(0.0, e))
    # the vertex store against the exact projections
    pts = np.array(fs.points)
    worst = 0.0
    for k in range(max([max(t & 1023, t >> 10 & 1023, t >> 20 & 1023)
                        for t in chip.tri[:job.perf["kept"]]], default=-1) + 1):
        v = chip.vtx[k][0]
        x, y = ((v & 0xFFFF) ^ 0x8000) - 0x8000, v >> 16
        q = chip.vtx[k][1] & 0xFFFFFF
        d = np.maximum(np.abs(pts[:, 0] - x / 16), np.abs(pts[:, 1] - y / 16))
        near = np.abs(pts[:, 2] * q / (fs.near * 2 ** 24) - 1) < 1e-2
        if near.any() and d[near].min() < 1:     # else a clipped vertex: no counterpart
            worst = max(worst, d[near].min())
    te = np.array(tex_err or [0.0])
    return dict(job=job, float=o, covered=covered, compared=n, coverage_bad=cov_bad,
                texel_within_1=float((te <= 1).mean()), texel_max=float(te.max()),
                texel_mean=float(te.mean()), texel_errors=te,
                depth_max=float(max(z_err, default=0)), light_max=float(max(l_err, default=0)),
                vertex_max=float(worst))
