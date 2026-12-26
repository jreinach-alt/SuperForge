#!/usr/bin/env python3
"""gsu_opoly reference — GSU polygons drawn as SPRITES over a Mode 7 floor.

The OBJ-canvas sibling of poly_ref.py (docs/notes/gsu.md §8). Same two jobs in one
file, so the GSU program (engine/features/gsu_opoly/opoly.gsu) and its oracle
cannot drift apart:

  gen   writes `opoly_data.gsu` (tables, meshes, the cell table, the floor's
        inverse-projection tables) plus the 65816-side include and the OBJ
        palette.
  frame(...) re-runs the GSU job's INTEGER algorithm step for step: the
        projection of each object's world point onto the Mode 7 floor, its
        perspective scale, the mesh transform, cull, shade and fill into the
        object's 32 x 32 cell of an OBJ-layout atlas — and returns the atlas
        bytes and the per-object results (visible, screen x/y, depth, size).
  oam(...) is what the 65816 builds from those results: entries sorted near
        to far, sizes chosen from each object's drawn bounding box.

THE ATLAS. The GSU plots in OBJ mode (SCMR HT = 3): tile = (y/128)*512 +
(x/128)*256 + (y/8 & 15)*16 + (x/8 & 15) (fullsnes "GSU Bitmap I/O"). Only
the top-left 128 x 64 pixels are used: eight 32 x 32 cells, four across, two
down. That region is OBJ tiles 0..127 — 4 KB, one contiguous block, already
in the PPU's 2-D OBJ layout, so ONE 4 KB DMA puts every cell in OBJ VRAM and
an OAM entry names a cell by its top-left tile.

THE FLOOR. mode7_persp streams pose tables (tools/gen_pose_tables.py) whose
line k (screen line TOP + k) has scale S(k) (8.8). With the origin at the
camera (M7X/Y = cam, HOFS = cam_x - 128, VOFS = cam_y - PIVOT) the PPU maps
screen (sx, TOP + k) to the world texel

    W = cam + S(k)/256 * R(h) * (sx - 128, TOP + k - PIVOT),
    R(h) = [[cos, sin], [-sin, cos]],  angle = 2 pi h / 64

so a world point is at camera-frame (u, v) = R(h)^T (W - cam), lies on the
line k whose v(k) = S(k) (TOP + k - PIVOT) / 256 equals v, and at screen
x = 128 + u * 256 / S(k). The GSU reads k from a table indexed by the
forward distance d = -v (KLUT), and 256 / S(k) from RK32 (x 32, so one FMULT
of the x 8 distance gives pixels). An object hovers h world px above its
point: the same pixels-per-unit lifts it h * 256 / S(k) lines.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools.gsu import poly_ref as P  # noqa: E402

MESH_DIR = REPO / "game" / "gsu_m7_demo" / "meshes"

# ---- geometry contract (mirrored in opoly.gsu / the 65816 side) ------------
MAXOBJ = 8
CELL = 32                          # one object's 32 x 32 OBJ cell
CELLS_X = 4                        # cells across the 128-px atlas
ATLAS_W, ATLAS_H = 128, 64         # the used corner of the 256 x 256 screen
ATLAS_TILES = (ATLAS_W // 8) * (ATLAS_H // 8)   # 16 per tile row x 8 rows = 128
ATLAS_BYTES = ATLAS_TILES * 32     # 4bpp
MAXV = 42                          # vertices per mesh (the geosphere)
MAXN = 80                          # polygons per mesh (the geosphere)
RADIUS = 13                        # model radius in pixels at scale 1.0: the
                                   # in-object perspective (160 / (160 - 13))
                                   # keeps every vertex within 15 px of the
                                   # cell centre (tests/test_gsu_opoly_ref.py)
MESH_ORDER = ["icosahedron", "cube", "octahedron", "prism", "dart", "geosphere"]
SETS = {                           # mesh set -> the mesh of slot k
    "fleet": ["dart", "icosahedron", "cube", "dart",
              "octahedron", "prism", "dart", "icosahedron"],
    "ico": ["icosahedron"] * MAXOBJ,
    "geo": ["geosphere"] * MAXOBJ,
}
SET_ORDER = ["fleet", "ico", "geo"]

# the floor (pose tables: gen_pose_tables.py --lines LINES --scale-far S_FAR
# --scale-near S_NEAR; the band starts at TOP = HUD_LINES)
TOP = 32
LINES = 224 - TOP
S_FAR, S_NEAR = 960, 72
PIVOT = 208                        # the camera's own floor point's line
WORLD = 1024                       # 128 x 128 tiles, wrapping (M7SEL = 0)
WORLD_R = 12                       # an object's radius in world px
DMIN = 4                           # nearer than this: not drawn
POSES = 64


def scales() -> list[int]:
    """S(k), exactly as tools/gen_pose_tables.py rounds it."""
    L, sf, sn = LINES, S_FAR, S_NEAR
    k0 = sn * (L - 1) / (sf - sn)
    K = sf * k0
    return [round(K / (k + k0)) for k in range(L)]


def v_of_k(S, k) -> float:
    return S[k] * (TOP + k - PIVOT) / 256


def klut(S) -> list[int]:
    """q (0..QMAX), the forward distance in QUARTER world px -> the line k
    whose forward distance -v(k) is nearest q / 4. -v(k) falls as k grows,
    from DMAX at k = 0 to 0 at k = PIVOT - TOP; near the pivot one world px
    spans three lines, hence the quarter-px index."""
    out = []
    ks = list(range(PIVOT - TOP + 1))
    dv = [-v_of_k(S, k) for k in ks]
    for q in range(qmax(S) + 1):
        best = min(ks, key=lambda k: (abs(dv[k] - q / 4), k))
        out.append(best)
    return out


def dmax(S) -> int:
    return int(-v_of_k(S, 0))


def qmax(S) -> int:
    return 4 * dmax(S)


def rk32(S) -> list[int]:
    """32 x 256 / S(k) — one FMULT of an x8 distance gives pixels."""
    return [round(32 * 65536 / s) for s in S]


def sctab(S) -> list[int]:
    """The object's scale at line k (1.15, clamped below 1.0): its screen
    radius WORLD_R * 256 / S(k) over the mesh radius."""
    return [min(32767, round(WORLD_R * 256 / s / RADIUS * 32768)) for s in S]


def sin64(h: int) -> int:
    """The 65816's motion table: round(256 sin(2 pi h / 64))."""
    return round(256 * math.sin(2 * math.pi * (h % POSES) / POSES))


def cells() -> list[tuple[int, int]]:
    return [(16 + CELL * (k % CELLS_X), 16 + CELL * (k // CELLS_X))
            for k in range(MAXOBJ)]


def cell_tile(k: int) -> int:
    """The OBJ tile number of cell k's top-left 8 x 8."""
    return (k // CELLS_X) * 4 * 16 + (k % CELLS_X) * 4


# ---- meshes ---------------------------------------------------------------------
def load_meshes(mesh_dir: Path = MESH_DIR) -> dict:
    out = {}
    for n in MESH_ORDER:
        m = P.import_mesh(mesh_dir / f"{n}.obj", radius=RADIUS,
                          maxv=MAXV, maxn=MAXN)
        out[n] = m
    return out


def face_counts(meshes, mset: str, n: int) -> tuple[int, int]:
    names = SETS[mset][:n]
    return (sum(meshes[x].polygons for x in names),
            sum(len(meshes[x].tris) for x in names))


# ---- one object's parameters (what the 65816 writes) -------------------------
class Obj:
    __slots__ = ("mesh", "base", "a1", "a2", "wx", "wy", "h")

    def __init__(self, mesh, base, a1, a2, wx, wy, h):
        self.mesh, self.base, self.a1, self.a2 = mesh, base, a1, a2
        self.wx, self.wy, self.h = wx, wy, h


s16, fm = P.s16, P.fm


def project(o: Obj, camx, camy, head, S, KL, RK, SC):
    """opoly.gsu `proj`: -> (visible, sx, sy, d, k, scale)."""
    sint = P.sin_table()
    s, c = sint[(head * 4) & 255], sint[((head * 4) & 255) + 64]
    dx = ((o.wx - camx + 512) & 1023) - 512
    dy = ((o.wy - camy + 512) & 1023) - 512
    dx16, dy16 = s16(dx << 4), s16(dy << 4)
    U8 = s16(fm(dx16, c) - fm(dy16, s))
    V8 = s16(fm(dx16, s) + fm(dy16, c))
    d = s16(-V8) >> 1                  # quarter world px
    if d < 4 * DMIN or d > len(KL) - 1:
        return (0, 0, 0, d, 0, 0)
    k = KL[d]
    rk = RK[k]
    sx = s16(128 + fm(U8, rk))
    sy = s16(TOP + k - fm(s16(o.h << 3), rk))
    return (1, sx, sy, d, k, SC[k])


def frame(meshes, objs, camx, camy, head, stats=None):
    """One GSU job: -> (atlas pixels [64][128], results per object).
    results[k] = (visible, sx, sy, d, big) — big = 1: the drawn box needs
    the 32 x 32 sprite, 0: it fits the cell's centre 16 x 16."""
    S = scales()
    KL, RK, SC = klut(S), rk32(S), sctab(S)
    sint, recip, inv = P.sin_table(), P.recip_table(), P.inv_table()
    pix = [[0] * ATLAS_W for _ in range(ATLAS_H)]
    st = stats if stats is not None else {}
    for key in ("tris", "pixels", "rows", "culled"):
        st.setdefault(key, 0)
    res = []
    for k, o in enumerate(objs):
        vis, sx, sy, d, _, sc = project(o, camx, camy, head, S, KL, RK, SC)
        if not vis:
            res.append((0, 0, 0, d, 0))
            continue
        cx, cy = cells()[k]
        m = meshes[o.mesh]
        a1, a2 = o.a1 & 255, o.a2 & 255
        s1, c1 = sint[a1], sint[a1 + 64]
        s2, c2 = sint[a2], sint[a2 + 64]
        sv = []
        for (x, y, z) in m.verts:
            x2, y2, z2 = P.rot(x, y, z, c1, s1, c2, s2)
            r = recip[(z2 >> 5) + 64]
            r = s16(fm(r, sc) << 1)
            vx = s16(((fm(x2, r) + 4) >> 3) + cx)
            vy = s16(cy - ((fm(y2, r) + 4) >> 3))
            sv.append((vx, vy))
        cols = [P.shade(n, c1, s1, c2, s2, o.base) for n in m.normals]
        x0 = min(p[0] for p in sv)
        y0 = min(p[1] for p in sv)
        x1 = max(p[0] for p in sv)
        y1 = max(p[1] for p in sv)
        big = 0 if (x0 >= cx - 8 and x1 <= cx + 8
                    and y0 >= cy - 8 and y1 <= cy + 8) else 1
        for (i0, i1, i2, pi) in m.tris:
            v0, v1, v2 = sv[i0], sv[i1], sv[i2]
            if P.xprod(*v0, *v1, *v2) <= 0:
                st["culled"] += 1
                continue
            P.raster(pix, (v0, v1, v2), cols[pi], inv, st)
        res.append((1, sx, sy, d, big))
    return pix, res


def obj_tile(x: int, y: int) -> int:
    """GSU OBJ-mode tile number (fullsnes)."""
    return ((y >> 7) * 0x200 + (x >> 7) * 0x100 + ((y >> 3) & 15) * 0x10
            + ((x >> 3) & 15))


def pack_obj(pix) -> bytes:
    """PLOT's OBJ-mode layout, tiles 0..ATLAS_TILES-1."""
    out = bytearray(ATLAS_BYTES)
    for y in range(ATLAS_H):
        for x in range(ATLAS_W):
            c = pix[y][x]
            if not c:
                continue
            a = obj_tile(x, y) * 32 + (y & 7) * 2
            bit = 7 - (x & 7)
            for plane, off in enumerate((0, 1, 16, 17)):
                if c >> plane & 1:
                    out[a + off] |= 1 << bit
    return bytes(out)


def unpack_obj(data: bytes):
    pix = [[0] * ATLAS_W for _ in range(ATLAS_H)]
    for y in range(ATLAS_H):
        for x in range(ATLAS_W):
            a = obj_tile(x, y) * 32 + (y & 7) * 2
            bit = 7 - (x & 7)
            c = 0
            for plane, off in enumerate((0, 1, 16, 17)):
                c |= ((data[a + off] >> bit) & 1) << plane
            pix[y][x] = c
    return pix


# ---- the 65816's OAM build ------------------------------------------------------
OAM_HIDE_Y = 224                   # a hidden entry: below the display, small
OBJ_ATTR = 0x30                    # priority 3 (over the floor), palette 0


def oam(res, nobj):
    """-> (entries [(x9, y, tile, attr, big)] x MAXOBJ, order) exactly as
    gsu_opoly's STOP handler writes them: visible and on-screen objects
    first, nearest (smallest d) first, ties by slot; then hidden ones."""
    vis = []
    for k in range(nobj):
        v, sx, sy, d, big = res[k]
        if not v:
            continue
        half = 16 if big else 8
        x, y = sx - half, sy - half
        if x <= -2 * half or x >= 256 or y <= -2 * half or y >= 224:
            continue
        vis.append((d, k, x, y, big))
    vis.sort(key=lambda t: (t[0], t[1]))
    out = []
    for d, k, x, y, big in vis:
        tile = cell_tile(k) + (0 if big else 17)
        # OAM y is the line BEFORE the sprite's first: the PPU draws an
        # entry from line y + 1 (fullsnes "OBJ"), so the solid's top line is
        # y + 1 = sy - half on screen.
        out.append((x & 0x1FF, (y - 1) & 0xFF, tile, OBJ_ATTR, big))
    while len(out) < MAXOBJ:
        out.append((0, OAM_HIDE_Y, 0, 0, 0))
    return out, [t[1] for t in vis]


# ---- the Mode 7 floor, independently (for the consistency test) ----------------
def pose_coeffs(h: int, k: int, S) -> tuple[int, int, int, int]:
    th = 2 * math.pi * h / POSES
    c, s = math.cos(th), math.sin(th)
    A = round(S[k] * c)
    B = round(S[k] * s)
    return A, B, -B, A


def floor_texel(sx, line, camx, camy, h, S) -> tuple[float, float]:
    """The world texel the PPU samples at screen (sx, line) — the pose
    table's A..D on the mode7_persp origin convention, real-valued."""
    k = line - TOP
    A, B, C, D = pose_coeffs(h, k, S)
    a, b = sx - 128, line - PIVOT
    return camx + (A * a + B * b) / 256, camy + (C * a + D * b) / 256


# ---- the generated includes -------------------------------------------------------
def gen(out_dir: Path, mesh_dir: Path = MESH_DIR):
    meshes = load_meshes(mesh_dir)
    S = scales()
    out_dir.mkdir(parents=True, exist_ok=True)
    K = ["; GENERATED by tools/gsu/opoly_ref.py gen - do not edit.",
         "; the constants opoly.gsu sizes its variables by (included first)",
         f"G_MAXOBJ = {MAXOBJ}", f"G_MAXV = {MAXV}", f"G_MAXN = {MAXN}",
         f"G_LIGHT_BIAS = {P.LIGHT_BIAS}", f"G_ATLAS_BYTES = {ATLAS_BYTES}",
         f"G_TOP = {TOP}", f"G_QMIN = {4 * DMIN}", f"G_QMAX = {qmax(S)}"]
    (out_dir / "opoly_const.gsu").write_text("\n".join(K) + "\n")
    L = ["; GENERATED by tools/gsu/opoly_ref.py gen - do not edit.",
         f"; meshes: {', '.join(f'{m.name} ({m.polygons} faces, {len(m.tris)} tris)' for m in meshes.values())}",
         ""]

    def words(label, ws):
        L.append(f"{label}:")
        for i in range(0, len(ws), 8):
            L.append("    .word " + ", ".join(str(w) for w in ws[i:i + 8]))

    def bytes_(label, bs):
        L.append(f"{label}:")
        for i in range(0, len(bs), 16):
            L.append("    .byte " + ", ".join(str(b) for b in bs[i:i + 16]))

    words("sintab", P.sin_table())
    words("recip", P.recip_table())
    words("invtab", P.inv_table())
    words("rk32", rk32(S))
    words("sctab", sctab(S))
    # cell table: cx, cy per slot (the object's centre inside the atlas)
    words("celltab", [c for xy in cells() for c in xy])
    for m in meshes.values():
        L.append(f".export mesh_{m.name}")   # the 65816 names meshes by these
        L.append(f"mesh_{m.name}:")
        L.append(f"    .word {len(m.verts)}, mv_{m.name}, {len(m.normals)}, "
                 f"mn_{m.name}, {len(m.tris)}, mt_{m.name}")
        words(f"mv_{m.name}", [c for v in m.verts for c in v])
        words(f"mn_{m.name}", [c for n in m.normals for c in n])
        words(f"mt_{m.name}", [w for t in m.tris
                               for w in (t[0] * 4, t[1] * 4, t[2] * 4, t[3] * 2)])
    bytes_("klut", klut(S))       # last: the one table read by LDB
    (out_dir / "opoly_data.gsu").write_text("\n".join(L) + "\n")
    (out_dir / "gsu_opoly_pal.bin").write_bytes(P.palette_bgr15())
    # the 65816's side: the mesh sets as GSU mesh-record labels are only
    # known after assembly, so the set table names them through the
    # assembler's exported symbols (GSU_MESH_*).
    def bcd(n):
        return int(str(n), 16)
    C = ["; GENERATED by tools/gsu/opoly_ref.py gen - do not edit.",
         f"GOP_MAXOBJ = {MAXOBJ}", f"GOP_SETS = {len(SET_ORDER)}",
         f"GOP_ATLAS_BYTES = {ATLAS_BYTES}",
         f"GOP_CELL_TILES = {CELL // 8}"]
    for s in SET_ORDER:
        C.append(f"gop_set_{s}: .word " + ", ".join(
            f"GSU_MESH_{n.upper()}" for n in SETS[s]))
    C.append("gop_set_tab: .word " + ", ".join(f"gop_set_{s}" for s in SET_ORDER))
    C.append("gop_cell_tile: .word " + ", ".join(
        f"${cell_tile(k):04X}" for k in range(MAXOBJ)))
    for s in SET_ORDER:
        f = [bcd(face_counts(meshes, s, n)[0]) for n in range(MAXOBJ + 1)]
        C.append(f"gop_faces_{s}: .word " + ", ".join(f"${v:04X}" for v in f))
    C.append("gop_faces_tab: .word " + ", ".join(f"gop_faces_{s}" for s in SET_ORDER))
    for s in SET_ORDER:
        f = [bcd(face_counts(meshes, s, n)[1]) for n in range(MAXOBJ + 1)]
        C.append(f"gop_tris_{s}: .word " + ", ".join(f"${v:04X}" for v in f))
    C.append("gop_tris_tab: .word " + ", ".join(f"gop_tris_{s}" for s in SET_ORDER))
    # the camera's own heading table for the 65816's motion: sin(2 pi h / 64)
    # x 256, signed, + 16 entries so cos(h) = gop_sin64[h + 16]
    C.append("gop_sin64: .word " + ", ".join(
        f"${sin64(h) & 0xFFFF:04X}" for h in range(80)))
    C.append("gop_bcd: .word " + ", ".join(f"${bcd(n):04X}" for n in range(64)))
    (out_dir / "gsu_opoly_tabs.inc").write_text("\n".join(C) + "\n")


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
        for s in SET_ORDER:
            p, t = face_counts(ms, s, MAXOBJ)
            print(f"{s:5s} x{MAXOBJ}: {p:3d} faces {t:3d} triangles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
