"""dl.py - display lists, meshes and images for the SuperForge FX chip (docs/notes/sffx.md).

The PC side of the builder. engine/features/sffx makes the same bytes on the
65816: view_matrix() and yaw_matrix() here are its integer routines, bit for bit,
so a list a game wrote can be compared with one made here.

    img = Image()                          # chip data from image offset $080000
    tex = img.add(texels)                  # -> image offset, what the chip wants
    mesh = Mesh(); mesh.quad(...)
    wall = img.add_list(mesh.commands(img))
    cmd(CALL, v=wall)

World space has y up; the VIEW matrix turns it into the chip's x right, y down,
z forward. Floating point is fine here: the chip only sees the rounded records.
"""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

DATA_AT = 0x80000                          # substrate.toml [sffx] data_offset
RAM = 1 << 24                              # a pointer into cart RAM
MIN_WIDTH = 32                             # substrate.toml [sffx] min_width
AREA, MTX_AT = 2048, 1024                  # sffx.asm: SFFX_AREA, SFFX_MTX_AT

(END, CALL, JUMP, CULL, FRAME, DRAW, PROJ, VIEW, MODEL, LIGHT, FOG, MATERIAL, COLORMAP,
 PALETTE, VERTS, TRIS, SPRITE, TABLES, PROGRAM) = range(19)
FLAT, CUTOUT = 1 << 10, 2 << 10            # material bits; textured is 0
CLAMP_S, CLAMP_T, TWO_SIDED = 1 << 8, 1 << 9, 1 << 12


def cmd(op: int, p: int = 0, w: int = 0, v: int = 0) -> bytes:
    """One command. Fields out of range are errors, never wrapped."""
    if op == FRAME and 8 * (w & 63) < MIN_WIDTH:
        raise ValueError(f"FRAME: a picture is at least {MIN_WIDTH} pixels wide, not {8 * (w & 63)}")
    return struct.pack("<BBHI", op, p, w, v)


def _s16(v, what):
    v = round(v)
    if not -32768 <= v <= 32767:
        raise ValueError(f"{what} {v} does not fit 16 bits")
    return v


# ---- the image ---------------------------------------------------------------

class Image:
    """Chip data. add() returns the image offset, which is the chip's pointer."""

    def __init__(self, at: int = DATA_AT):
        self.at, self.b = at, bytearray()

    def add(self, data: bytes, align: int = 4) -> int:
        self.b += bytes(-(self.at + len(self.b)) % align)
        where = self.at + len(self.b)
        self.b += data
        if where + len(data) > 12 << 20:
            raise ValueError("an image holds 12 MB")
        return where

    def add_list(self, commands: bytes) -> int:
        return self.add(commands + cmd(END))

    def rom(self) -> bytes:
        """What the chip sees, for the reference model: zeros below the data."""
        return bytes(self.at) + bytes(self.b)


# ---- records -----------------------------------------------------------------

def matrix(rows, pos) -> bytes:
    """rows: nine 2.14 integers. pos: three integers with 8 fraction bits."""
    return struct.pack("<9hH3i", *rows, 0, *pos)


def projection(w: int, h: int, focal: float, near: float) -> bytes:
    q = lambda v: round(v * 16384)
    ah, av = math.atan2(w / 2, focal), math.atan2(h / 2, focal)
    return struct.pack("<13i", q(near), q(2 * focal / near), q(2 * focal / near), w * 8, h * 8,
                       16384, 5248, q(focal / 1024), q(focal / 328),
                       q(math.cos(ah)), q(math.sin(ah)), q(math.cos(av)), q(math.sin(av)))


def light(towards, strength: float) -> bytes:
    n = math.sqrt(sum(c * c for c in towards))
    return struct.pack("<4h", *(_s16(c / n * strength * 128, "light") for c in towards), 0)


def fog(start: float, end: float) -> bytes:
    return struct.pack("<ii", round(end * 16384), max(1, round(2 ** 18 / (end - start))))


NO_FOG = struct.pack("<ii", 1 << 30, 1 << 18)


def material(slot: int, texture, flags: int = 0, base: int = 0, mode: int = 0) -> bytes:
    """texture: (width, height) in texels, powers of two up to 256; base: its offset, and
    for a FLAT material its texel in the top byte. mode: the top byte of a textured one:
    0, or mip.k() for a texture stored as a chain. Today's chip does not look at it."""
    if not flags & FLAT and base >> 24:
        raise ValueError(f"material {slot}: an offset of {base:#x}; the top byte is mode's")
    if mode and (flags & FLAT or not 0 < mode < 32):
        raise ValueError(f"material {slot}: mode {mode}")
    base |= mode << 24
    lw, lh = (int(math.log2(n)) for n in texture)
    if (1 << lw, 1 << lh) != tuple(texture) or max(lw, lh) > 8 or not 0 <= slot < 32:
        raise ValueError(f"material {slot}: a texture of {texture}")
    return cmd(MATERIAL, slot, lw | lh << 4 | flags, base)


def sprite(foot, half_width, height, texture, bright: int = 255) -> bytes:
    return struct.pack("<7hBx", *(_s16(c, "position") for c in foot), half_width, height,
                       texture[0] * 32, texture[1] * 32, bright)


# ---- the 65816's matrices, bit for bit ------------------------------------------

SIN = [round(16384 * math.sin(2 * math.pi * i / 1024)) for i in range(257)]


def sin(a: int) -> int:
    i = (a & 0xFFFF) >> 6
    v = SIN[min(i & 511, 512 - (i & 511))]
    return -v if i >= 512 else v


def cos(a: int) -> int:
    return sin(a + 0x4000)


def view_matrix(yaw: int, pitch: int, pos) -> bytes:
    """sffx_mtx_view. pos: 24.8 integers."""
    sy, cy, sp, cp = sin(yaw), cos(yaw), sin(pitch), cos(pitch)
    m = lambda a, b: (a * b) >> 14
    return matrix((cy, 0, -sy, m(sp, sy), -cp, m(sp, cy), m(cp, sy), sp, m(cp, cy)), pos)


def yaw_matrix(a: int, pos) -> bytes:
    """sffx_mtx_yaw."""
    s, c = sin(a), cos(a)
    return matrix((c, 0, s, 0, 16384, 0, -s, 0, c), pos)


class List:
    """A display list as sffx_dl_begin .. sffx_start leave it in cart RAM:
    commands from its start, matrices from its middle. store: the frame store, 0
    or 1. ram: the list's cart RAM offset (ES_X_SFX_LIST_OFS)."""

    def __init__(self, store: int, ram: int):
        self.store, self.at = store, ram
        self.commands, self.matrices = b"", b""

    def put(self, *commands: bytes):
        self.commands += b"".join(commands)

    def mtx(self, m: bytes) -> int:
        self.matrices += m
        return RAM | (self.at + MTX_AT + len(self.matrices) - len(m))

    def frame(self, w: int, h: int, layout: int = 0):
        self.put(cmd(FRAME, self.store, w // 8 | h // 8 << 8, layout))

    def close(self):
        """(commands, matrices): at the list's start and at MTX_AT."""
        c = self.commands + cmd(END)
        if len(c) > MTX_AT or len(self.matrices) > AREA - MTX_AT:
            raise ValueError(f"{len(c)} B of commands and {len(self.matrices)} B of matrices "
                             f"do not fit a list")
        return c, self.matrices


# ---- meshes ------------------------------------------------------------------------

class Mesh:
    """Triangles. A vertex is (position, (s, t) in texels, light 0..255) or, for a
    mesh lit by the chip, (position, (s, t), normal)."""

    def __init__(self, lit: bool = False):
        self.lit, self.tris = lit, []

    def poly(self, verts, mat: int):
        """A convex polygon, its corners clockwise as seen from the front."""
        packed = [self._vertex(*v) for v in verts]
        for i in range(1, len(packed) - 1):
            self.tris.append((packed[0], packed[i], packed[i + 1], mat))

    def _vertex(self, pos, st, shade):
        n, l = (shade, 0) if self.lit else ((0, 0, 0), max(0, min(255, int(shade))))
        return struct.pack("<5h3bBH", *(_s16(c, "a coordinate") for c in pos),
                           *(_s16(c * 32, "a texel coordinate") for c in st),
                           *(max(-127, min(127, round(c * 127))) for c in n), l, 0)

    def quad(self, corner, u, v, texels, mat, shade, cells=(1, 1), st0=(0, 0)):
        """cells[0] x cells[1] rectangles from corner along u and v; texels: the
        texture's extent over the whole. The front is where u x v points in the
        y-up world. shade: light by position, or a normal for a lit mesh."""
        nu, nv = cells

        def at(i, j):
            p = [corner[k] + u[k] * i / nu + v[k] * j / nv for k in range(3)]
            return p, (st0[0] + texels[0] * i / nu, st0[1] + texels[1] * j / nv), \
                shade if self.lit else shade(p)
        for j in range(nv):
            for i in range(nu):
                c = [at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)]
                k = (i + j) & 1                       # turn every other diagonal
                self.poly(c[k:] + c[:k], mat)

    def commands(self, img: Image) -> bytes:
        """VERTS and TRIS runs, at most 64 vertices each; the records go into img."""
        out, cache, run = b"", {}, []

        def flush():
            nonlocal out, cache, run
            if run:
                out += cmd(VERTS, len(cache), 256 * self.lit, img.add(b"".join(cache)))
                out += cmd(TRIS, 0, len(run), img.add(struct.pack(f"<{len(run)}I", *run)))
            cache, run = {}, []
        for *vs, mat in self.tris:
            if len(cache) + len({v for v in vs if v not in cache}) > 64:
                flush()
            a, b, c = (cache.setdefault(v, len(cache)) for v in vs)
            run.append(a | b << 9 | c << 18 | mat << 27)
        flush()
        return out

    def sphere(self) -> bytes:
        """The record CULL tests: a sphere round every vertex."""
        ps = {struct.unpack_from("<3h", v) for *vs, _ in self.tris for v in vs}
        mid = [round((min(p[k] for p in ps) + max(p[k] for p in ps)) / 2) for k in range(3)]
        return struct.pack("<4h", *mid, math.ceil(max(math.dist(p, mid) for p in ps)) + 1)

    def culled(self, img: Image) -> bytes:
        """commands() behind a CULL that skips them when nothing can be seen."""
        c = self.commands(img)
        return cmd(CULL, 0, len(c) // 8, img.add(self.sphere())) + c


def main(argv):
    """sin OUT.inc: sffx.asm's quarter wave"""
    if len(argv) != 2 or argv[0] != "sin":
        raise SystemExit("usage: dl.py sin OUT.inc")
    rows = [", ".join(str(v) for v in SIN[i:i + 8]) for i in range(0, 257, 8)]
    Path(argv[1]).write_text("; GENERATED by tools/sffx/dl.py\n" + "".join(f"    .word {r}\n" for r in rows))


if __name__ == "__main__":
    main(sys.argv[1:])
