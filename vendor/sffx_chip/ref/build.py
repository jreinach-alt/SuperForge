# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""Builds ROM images and records for the chip (docs/SPEC_DL.md): what an SDK's tools do.

Floating point is allowed here: these are asset tools, not part of the contract.
World space in this kit has y up; VIEW flips it to the chip's y down.
"""
from __future__ import annotations

import math
import struct

import numpy as np

END, CALL, JUMP, CULL, FRAME, DRAW, PROJ, VIEW, MODEL, LIGHT, FOG, MATERIAL, COLORMAP, \
    PALETTE, VERTS, TRIS, SPRITE, TABLES, PROGRAM = range(19)
TEXTURED, FLAT, CUTOUT = 0, 1 << 10, 2 << 10
CLAMP_S, CLAMP_T, TWO_SIDED = 1 << 8, 1 << 9, 1 << 12
RAM_SPACE = 1 << 24


class Rom:
    """An image that grows; add() returns the ROM offset."""

    def __init__(self, base: int = 0):
        self.b = bytearray(base)

    def add(self, data: bytes, align: int = 2) -> int:
        while len(self.b) % align:
            self.b.append(0)
        at = len(self.b)
        self.b += data
        return at

    def bytes(self) -> bytes:
        return bytes(self.b)


def cmd(op: int, p: int = 0, w: int = 0, v: int = 0) -> bytes:
    return struct.pack("<BBHI", op, p, w & 0xFFFF, v & 0xFFFFFFFF)


def r16(x: float) -> int:
    return max(-32768, min(32767, int(round(x))))


def matrix(R, P) -> bytes:
    """R 3x3 floats, P 3 floats."""
    return (struct.pack("<9hH", *(r16(v * 16384) for v in np.asarray(R).ravel()), 0)
            + struct.pack("<3i", *(int(round(v * 256)) for v in P)))


def look(eye, target, roll: float = 0.0):
    """Rows right, down, forward for a camera in a y-up world."""
    f = np.asarray(target, float) - np.asarray(eye, float)
    f /= np.linalg.norm(f)
    r = np.cross([0.0, 1.0, 0.0], f)
    r /= np.linalg.norm(r)
    u = np.cross(f, r)
    c, s = math.cos(roll), math.sin(roll)
    r, u = r * c + u * s, u * c - r * s
    return np.array([r, -u, f])


def projection(W: int, H: int, focal: float, near: float) -> bytes:
    hw, hh = math.atan(W / 2 / focal), math.atan(H / 2 / focal)
    q14 = lambda v: int(round(v * 16384))
    return struct.pack("<13i", q14(near), q14(2 * focal / near), q14(2 * focal / near),
                       W * 8, H * 8, 1024 * 16, 328 * 16, q14(focal / 1024), q14(focal / 328),
                       q14(math.cos(hw)), q14(math.sin(hw)), q14(math.cos(hh)), q14(math.sin(hh)))


def light(direction, intensity: float) -> bytes:
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d) * intensity * 128
    return struct.pack("<4h", *(r16(v) for v in d), 0)


def fog(start: float, end: float) -> bytes:
    return struct.pack("<ii", int(round(end * 16384)), max(1, int(round(2 ** 18 / (end - start)))))


NO_FOG = struct.pack("<ii", 1 << 30, 1 << 18)


def vertex(p, st, n=(0, 0, 0), l=255) -> bytes:
    s8 = lambda v: max(-127, min(127, int(round(v * 127))))
    return struct.pack("<5h3bBH", *(r16(v) for v in p), *(r16(v * 32) for v in st),
                       *(s8(v) for v in n), l, 0)


def tri(a: int, b: int, c: int, mat: int) -> int:
    return a | b << 9 | c << 18 | mat << 27


class Mesh:
    """Triangles with vertices (pos, st, normal, light); emits VERTS/TRIS batches."""

    def __init__(self):
        self.tris = []                              # ((v, v, v), mat)

    def add(self, verts, mat: int, normal=None):
        """A convex polygon, clockwise seen from its front; normal overrides the vertices'."""
        vs = []
        for v in verts:
            p = tuple(r16(c) for c in v[0])         # as stored, so that equal vertices merge
            st = tuple(r16(c * 32) / 32 for c in v[1])
            n = tuple(normal) if normal is not None else (tuple(v[2]) if len(v) > 2 else (0, 0, 0))
            vs.append((p, st, n, v[3] if len(v) > 3 else 255))
        for i in range(1, len(vs) - 1):
            self.tris.append(((vs[0], vs[i], vs[i + 1]), mat))

    def quad(self, o, eu, ev, su, sv, mat, normal, nu=1, nv=1, s0=0.0, t0=0.0, light=255):
        """A grid of nu x nv quads from corner o along eu and ev, texture su x sv texels.
        The winding is chosen so that the front is on normal's side."""
        o, eu, ev, N = (np.asarray(a, float) for a in (o, eu, ev, normal))
        # the screen's clockwise is cross(e1, e2) along the normal in a y-up world (VIEW mirrors)
        flip = np.dot(np.cross(eu, ev), N) < 0
        lf = light if callable(light) else (lambda p: light)
        def v(i, j):
            p = o + eu * (i / nu) + ev * (j / nv)
            return p, (s0 + su * i / nu, t0 + sv * j / nv), N, int(lf(p))
        for j in range(nv):
            for i in range(nu):
                a, b, c, d = v(i, j), v(i + 1, j), v(i + 1, j + 1), v(i, j + 1)
                # alternate the diagonal
                q = (a, b, c, d) if not flip else (a, d, c, b)
                if (i + j) & 1:
                    q = q[1:] + q[:1]
                self.add(q, mat)

    def emit(self, rom: Rom, lit: bool) -> bytes:
        """The commands that draw it (vertex batches of at most 64)."""
        out, cache, tl = b"", {}, []

        def flush():
            nonlocal out, cache, tl
            if tl:
                vp = rom.add(b"".join(vertex(*v) for v in cache))
                tp = rom.add(struct.pack(f"<{len(tl)}I", *tl))
                out += cmd(VERTS, len(cache), 256 if lit else 0, vp) + cmd(TRIS, 0, len(tl), tp)
            cache, tl = {}, []
        for vs, mat in self.tris:
            if len(cache) + len(set(vs) - cache.keys()) > 64:
                flush()
            ix = [cache.setdefault(v, len(cache)) for v in vs]
            tl.append(tri(*ix, mat))
        flush()
        return out

    def sphere(self) -> bytes:
        p = np.array([v[0] for vs, _ in self.tris for v in vs])
        c = np.round((p.min(0) + p.max(0)) / 2)
        r = math.ceil(np.sqrt(((p - c) ** 2).sum(1).max())) + 1
        return struct.pack("<4h", *(int(v) for v in c), r)
