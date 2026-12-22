#!/usr/bin/env python3
"""gsu_poly reference — the demo's data generator AND its bit-exact reference
renderer.

Two jobs, one file, so the GSU program and its oracle cannot drift apart:

  gen   writes `poly_data.gsu` (included by engine/features/gsu_poly/poly.gsu):
        the sine / perspective / slope-reciprocal tables, the meshes imported
        from Wavefront .obj files, and the object tables.
  render(...) re-runs the GSU program's INTEGER algorithm step for step —
        FMULT as (a*b)>>16, LMULT+MERGE as (p>>8)&$FFFF, arithmetic shifts,
        PLOT's 4bpp tile packing in the 128-high column order and the POR
        dither rule — and returns the bitmap bytes the GSU must leave in
        Game Pak RAM. tests/test_gsu_demo.py compares the two byte for byte.

Every constant here is also a constant in poly.gsu; the generated include
carries the ones the GSU code reads (the .assert lines in poly.gsu check the
rest), so a change on one side fails the build instead of the comparison.

USAGE
    python3 tools/gsu/poly_ref.py gen OUT_DIR [--meshes DIR]
    python3 tools/gsu/poly_ref.py faces [--meshes DIR]   # the OBJ importer's
                                                         # face/triangle report
"""
from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MESH_DIR = REPO / "game" / "gsu_demo" / "meshes"

# ---- geometry contract (mirrored in poly.gsu) ------------------------------
SCREEN_W, SCREEN_H = 256, 128      # the PLOT bitmap: 128-high, 16 colours
COL_BYTES = 512                    # one 8-px column: 16 tiles x 32 B
MAXOBJ = 24
MAXV = 12                          # vertices per mesh (verts array size)
MAXN = 20                          # polygons (normals) per mesh
RADIUS = 16                        # model radius in pixels
UNIT = 128                         # model coordinates: pixel x 128
PERSP_D = 160                      # eye distance in pixels
NORMAL_LEN = 32 * UNIT             # normals are 32 px long in model units
LIGHT_BIAS = 1024                  # level = clamp((i + bias) >> 9, 0, 6)
MESH_ORDER = ["icosahedron", "cube", "octahedron", "prism"]
HUES = 3                           # 3 ramps x 4 shades in CGRAM 2..13


def cells():
    """24 slots, 8 columns x 3 rows of 31 x 42 px, row-major. A solid's
    projected extent is under 18 px from its centre at every angle, so every
    slot stays inside the 256 x 128 canvas (the rasteriser does not clip;
    tests/test_gsu_poly_ref.py checks the bound over all angles)."""
    return [(18 + 31 * (k % 8), 22 + 42 * (k // 8)) for k in range(MAXOBJ)]


# ---- OBJ import -------------------------------------------------------------
@dataclass
class Mesh:
    name: str
    verts: list          # [(x, y, z)] model units (pixel x 128)
    normals: list        # one per polygon, length NORMAL_LEN
    tris: list           # [(i0, i1, i2, polygon)]
    polygons: int


def load_obj(path: Path) -> tuple[list, list]:
    verts, faces = [], []
    for line in path.read_text().splitlines():
        p = line.split()
        if not p or p[0].startswith("#"):
            continue
        if p[0] == "v":
            verts.append(tuple(float(c) for c in p[1:4]))
        elif p[0] == "f":
            idx = []
            for tok in p[1:]:
                i = int(tok.split("/")[0])
                idx.append(i - 1 if i > 0 else len(verts) + i)
            faces.append(idx)
    return verts, faces


def import_mesh(path: Path, radius: int = RADIUS, maxv: int = MAXV,
                maxn: int = MAXN) -> Mesh:
    """An OBJ -> integer mesh: scaled to `radius` px, polygons
    fan-triangulated, one flat normal per polygon. Refuses what the renderer
    cannot draw (the limits are the GSU program's array sizes: gsu_poly's by
    default, gsu_opoly passes its own)."""
    v, faces = load_obj(path)
    if not v or not faces:
        raise ValueError(f"{path.name}: no vertices or faces")
    if len(v) > maxv:
        raise ValueError(f"{path.name}: {len(v)} vertices > MAXV {maxv}")
    if len(faces) > maxn:
        raise ValueError(f"{path.name}: {len(faces)} polygons > MAXN {maxn}")
    r = max(math.sqrt(sum(c * c for c in p)) for p in v)
    s = radius * UNIT / r
    verts = [tuple(round(c * s) for c in p) for p in v]
    normals, tris = [], []
    for fi, f in enumerate(faces):
        if len(f) < 3:
            raise ValueError(f"{path.name}: face {fi} has < 3 vertices")
        a, b, c = (v[i] for i in f[:3])
        u = [b[k] - a[k] for k in range(3)]
        w = [c[k] - a[k] for k in range(3)]
        n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2],
             u[0] * w[1] - u[1] * w[0]]
        ln = math.sqrt(sum(x * x for x in n))
        normals.append(tuple(round(x / ln * NORMAL_LEN) for x in n))
        for k in range(1, len(f) - 1):
            tris.append((f[0], f[k], f[k + 1], fi))
    return Mesh(path.stem, verts, normals, tris, len(faces))


def load_meshes(mesh_dir: Path = MESH_DIR) -> dict[str, Mesh]:
    return {n: import_mesh(mesh_dir / f"{n}.obj") for n in MESH_ORDER}


def object_table(mix: str) -> list[tuple]:
    """(cx, cy, mesh, colour base, off1, off2) per slot."""
    out = []
    for k, (cx, cy) in enumerate(cells()):
        mesh = MESH_ORDER[k % 4] if mix == "mixed" else "icosahedron"
        base = 2 + 4 * (k % HUES)
        out.append((cx, cy, mesh, base, (k * 37) & 255, (k * 101) & 255))
    return out


def face_counts(meshes, mix: str, n: int) -> tuple[int, int]:
    objs = object_table(mix)[:n]
    return (sum(meshes[o[2]].polygons for o in objs),
            sum(len(meshes[o[2]].tris) for o in objs))


# ---- tables ------------------------------------------------------------------
def sin_table() -> list[int]:
    """320 words: sin over 256 steps, + 64 so cos(a) = table[a + 64]."""
    return [round(32767 * math.sin(2 * math.pi * i / 256)) for i in range(320)]


def recip_table() -> list[int]:
    """128 words indexed by z_pixels + 64: 16384 * D / (D + z)."""
    return [round(16384 * PERSP_D / (PERSP_D + (k - 64))) for k in range(128)]


def inv_table() -> list[int]:
    """128 words: inv[dy] = 32768 // dy (inv[1] = 32767, inv[0] unused)."""
    return [0, 32767] + [32768 // d for d in range(2, 128)]


# ---- the integer algorithm (mirrors poly.gsu) -------------------------------
def s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def fm(a: int, b: int) -> int:
    """FMULT: (Sreg * R6) >> 16, signed, as a 16-bit register value."""
    return s16((s16(a) * s16(b)) >> 16)


def mult8(a: int, b: int) -> int:
    """MULT: signed 8 x 8 of the low bytes."""
    def s8(x):
        x &= 0xFF
        return x - 0x100 if x & 0x80 else x
    return s16(s8(a) * s8(b))


def rot(x, y, z, c1, s1, c2, s2):
    """poly.gsu `rot`: returns (x2, y2, z2) in pixel x 32 units.

    Each FMULT by a 1.15 sine halves the scale: x, z enter at pixel x 128
    and leave the Y-axis turn at x 64, so y is halved to x 64 before the
    X-axis turn mixes it with z1."""
    y = s16(y) >> 1
    x1 = s16(fm(x, c1) + fm(z, s1))
    z1 = s16(fm(z, c1) - fm(x, s1))
    y2 = s16(fm(y, c2) - fm(z1, s2))
    z2 = s16(fm(y, s2) + fm(z1, c2))
    return x1 >> 1, y2, z2


def slope(dx: int, dy: int, inv) -> int:
    """poly.gsu `slope`: LMULT(2dx, inv[dy]) then MERGE -> 8.8 (as u16)."""
    p = s16(2 * dx) * inv[dy]
    return (p >> 8) & 0xFFFF


def shade(n, c1, s1, c2, s2, base) -> int:
    nx, ny, nz = rot(*n, c1, s1, c2, s2)
    i = s16(ny - nx - nz - nz + LIGHT_BIAS)
    if i < 0:
        lvl = 0
    else:
        lvl = min((i >> 8) >> 1, 6)
    lo = base + (lvl >> 1)
    hi = base + ((lvl + 1) >> 1)
    return (hi << 4) + lo


def xprod(x0, y0, x1, y1, x2, y2) -> int:
    return s16(mult8(x1 - x0, y2 - y0) - mult8(y1 - y0, x2 - x0))


def project(meshes, objs, ang1, ang2, tabs):
    """Per object: screen vertices, colours, bbox — what the GSU computes."""
    sint, recip, _ = tabs
    out = []
    for (cx, cy, mname, base, o1, o2) in objs:
        m = meshes[mname]
        a1, a2 = (ang1 + o1) & 255, (ang2 + o2) & 255
        s1, c1 = sint[a1], sint[a1 + 64]
        s2, c2 = sint[a2], sint[a2 + 64]
        sv = []
        for (x, y, z) in m.verts:
            x2, y2, z2 = rot(x, y, z, c1, s1, c2, s2)
            r = recip[(z2 >> 5) + 64]
            sx = s16(((fm(x2, r) + 4) >> 3) + cx)
            sy = s16(cy - ((fm(y2, r) + 4) >> 3))
            sv.append((sx, sy))
        cols = [shade(n, c1, s1, c2, s2, base) for n in m.normals]
        bbox = (min(p[0] for p in sv), min(p[1] for p in sv),
                max(p[0] for p in sv), max(p[1] for p in sv))
        out.append((sv, cols, bbox, m))
    return out


def raster(pix, tri, col, inv, stats):
    (x0, y0), (x1, y1), (x2, y2) = tri
    if y1 < y0:
        x0, y0, x1, y1 = x1, y1, x0, y0
    if y2 < y1:
        x1, y1, x2, y2 = x2, y2, x1, y1
    if y1 < y0:
        x0, y0, x1, y1 = x1, y1, x0, y0
    if y2 == y0:
        return
    cr = xprod(x0, y0, x1, y1, x2, y2)
    if cr == 0:
        return
    stats["tris"] += 1
    xa = ((x0 << 8) + 128) & 0xFFFF
    sa = slope(x2 - x0, y2 - y0, inv)

    def rows(lx, rx, sl, sr, y, n):
        for _ in range(n):
            xl, xr = lx >> 8, rx >> 8
            for x in range(xl, xr):
                c = col >> 4 if (x ^ y) & 1 else col
                pix[y][x] = c & 0x0F
                stats["pixels"] += 1
            stats["rows"] += 1
            lx = (lx + sl) & 0xFFFF
            rx = (rx + sr) & 0xFFFF
            y += 1
        return lx, rx

    y = y0
    if y1 > y0:
        xb, sb = xa, slope(x1 - x0, y1 - y0, inv)
        if cr < 0:
            xb, xa = rows(xb, xa, sb, sa, y, y1 - y0)
        else:
            xa, xb = rows(xa, xb, sa, sb, y, y1 - y0)
        y = y1
    if y2 > y1:
        xb, sb = ((x1 << 8) + 128) & 0xFFFF, slope(x2 - x1, y2 - y1, inv)
        if cr < 0:
            rows(xb, xa, sb, sa, y, y2 - y1)
        else:
            rows(xa, xb, sa, sb, y, y2 - y1)


def render(meshes, mix: str, nobj: int, ang1: int, ang2: int,
           stats: dict | None = None):
    """The bitmap (256 x 128 palette indices) and per-object bboxes."""
    tabs = (sin_table(), recip_table(), inv_table())
    objs = object_table(mix)[:nobj]
    pix = [[0] * SCREEN_W for _ in range(SCREEN_H)]
    st = stats if stats is not None else {}
    for k in ("tris", "pixels", "rows", "culled"):
        st.setdefault(k, 0)
    bbs = []
    for sv, cols, bbox, m in project(meshes, objs, ang1, ang2, tabs):
        bbs.append(bbox)
        for (i0, i1, i2, pi) in m.tris:
            v0, v1, v2 = sv[i0], sv[i1], sv[i2]
            if xprod(*v0, *v1, *v2) <= 0:        # back face (see poly.gsu)
                st["culled"] += 1
                continue
            raster(pix, (v0, v1, v2), cols[pi], tabs[2], st)
    return pix, bbs


def pack_4bpp(pix) -> bytes:
    """PLOT's layout: 128-high column order, 4bpp SNES planar tiles."""
    out = bytearray(SCREEN_W * SCREEN_H // 2)
    for y in range(SCREEN_H):
        for x in range(SCREEN_W):
            c = pix[y][x]
            if not c:
                continue
            tile = (x >> 3) * (SCREEN_H // 8) + (y >> 3)
            a = tile * 32 + (y & 7) * 2
            bit = 7 - (x & 7)
            for plane, off in enumerate((0, 1, 16, 17)):
                if c >> plane & 1:
                    out[a + off] |= 1 << bit
    return bytes(out)


def unpack_4bpp(data: bytes):
    pix = [[0] * SCREEN_W for _ in range(SCREEN_H)]
    for y in range(SCREEN_H):
        for x in range(SCREEN_W):
            tile = (x >> 3) * (SCREEN_H // 8) + (y >> 3)
            a = tile * 32 + (y & 7) * 2
            bit = 7 - (x & 7)
            c = 0
            for plane, off in enumerate((0, 1, 16, 17)):
                c |= ((data[a + off] >> bit) & 1) << plane
            pix[y][x] = c
    return pix


# ---- palette -----------------------------------------------------------------
RAMPS = [((40, 70, 160), (230, 240, 255)),     # blue -> white
         ((150, 40, 30), (255, 220, 120)),     # red -> gold
         ((20, 110, 60), (200, 255, 180))]     # green -> mint


def palette_rgb() -> list[tuple]:
    """16 colours: 0 backdrop black, 1 unused black, 3 ramps x 4 shades."""
    pal = [(0, 0, 0), (0, 0, 0)]
    for lo, hi in RAMPS:
        for s in range(4):
            t = s / 3
            pal.append(tuple(round(lo[i] + (hi[i] - lo[i]) * t) for i in range(3)))
    pal += [(0, 0, 0)] * (16 - len(pal))
    return pal


def palette_bgr15() -> bytes:
    out = bytearray()
    for r, g, b in palette_rgb():
        w = (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)
        out += w.to_bytes(2, "little")
    return bytes(out)


# ---- the generated include -----------------------------------------------------
def gen(out_dir: Path, mesh_dir: Path = MESH_DIR):
    meshes = load_meshes(mesh_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    L = ["; GENERATED by tools/gsu/poly_ref.py gen — do not edit.",
         f"; meshes: {', '.join(f'{m.name} ({m.polygons} faces, {len(m.tris)} tris)' for m in meshes.values())}",
         f"G_MAXOBJ = {MAXOBJ}", f"G_MAXV = {MAXV}", f"G_MAXN = {MAXN}",
         f"G_LIGHT_BIAS = {LIGHT_BIAS}", f"G_COL_BYTES = {COL_BYTES}", ""]

    def words(label, ws):
        L.append(f"{label}:")
        for i in range(0, len(ws), 8):
            L.append("    .word " + ", ".join(str(w) for w in ws[i:i + 8]))

    words("sintab", sin_table())
    words("recip", recip_table())
    words("invtab", inv_table())
    for m in meshes.values():
        # mesh record: nv, vptr, nn, nptr, nt, tptr
        L.append(f"mesh_{m.name}:")
        L.append(f"    .word {len(m.verts)}, mv_{m.name}, {len(m.normals)}, "
                 f"mn_{m.name}, {len(m.tris)}, mt_{m.name}")
        words(f"mv_{m.name}", [c for v in m.verts for c in v])
        words(f"mn_{m.name}", [c for n in m.normals for c in n])
        # triangle record: SV offsets (index x 4) x 3, COL offset (index x 2)
        words(f"mt_{m.name}", [w for t in m.tris
                               for w in (t[0] * 4, t[1] * 4, t[2] * 4, t[3] * 2)])
    for mix in ("mixed", "ico"):
        L.append(f"objtab_{mix}:")
        for (cx, cy, mesh, base, o1, o2) in object_table(mix):
            L.append(f"    .word {cx}, {cy}, mesh_{mesh}, {base}, {o1}, {o2}")
    (out_dir / "poly_data.gsu").write_text("\n".join(L) + "\n")
    (out_dir / "gsu_poly_pal.bin").write_bytes(palette_bgr15())
    # the 65816's side: object cap and the HUD's numbers, as packed BCD so
    # bg_text's hex printer shows them in decimal with no conversion code.
    def bcd(n):
        return int(str(n), 16)
    C = ["; GENERATED by tools/gsu/poly_ref.py gen — do not edit.",
         f"GPOLY_MAXOBJ = {MAXOBJ}"]
    for mix in ("mixed", "ico"):
        f = [bcd(face_counts(meshes, mix, n)[0]) for n in range(MAXOBJ + 1)]
        t = [bcd(face_counts(meshes, mix, n)[1]) for n in range(MAXOBJ + 1)]
        C.append(f"gpoly_faces_{mix}: .word " + ", ".join(f"${v:04X}" for v in f))
        C.append(f"gpoly_tris_{mix}:  .word " + ", ".join(f"${v:04X}" for v in t))
    C.append("gpoly_bcd: .word " + ", ".join(f"${bcd(n):04X}" for n in range(64)))
    (out_dir / "gsu_poly_counts.inc").write_text("\n".join(C) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gen")
    g.add_argument("out")
    g.add_argument("--meshes", default=str(MESH_DIR))
    f = sub.add_parser("faces")
    f.add_argument("--meshes", default=str(MESH_DIR))
    a = ap.parse_args(argv)
    if a.cmd == "gen":
        gen(Path(a.out), Path(a.meshes))
    else:
        ms = load_meshes(Path(a.meshes))
        for m in ms.values():
            print(f"{m.name:12s} {len(m.verts):3d} verts {m.polygons:3d} faces "
                  f"{len(m.tris):3d} triangles")
        for mix in ("mixed", "ico"):
            for n in (1, 4, 8, 12):
                p, t = face_counts(ms, mix, n)
                print(f"{mix:5s} x{n:2d}: {p:3d} faces {t:3d} triangles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
