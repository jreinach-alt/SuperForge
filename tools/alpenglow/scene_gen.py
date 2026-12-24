#!/usr/bin/env python3
"""scene_gen.py - scene.gsu's constants, tables, meshes and world.
The meshes that are always there (the plane); everybody else is pool.py's."""
from __future__ import annotations

from pathlib import Path

import scene_ref as S
import view as VW

OB = dict(D=0, U=2, H=4, YAW=6, ROLL=8, SIZE=10, MESH=12, SV=14, LIGHT=20, M=36, TURN=54, KEY=56, FLAT=58, TONE=16)
OBJ_BYTES, MAXOBJ = 64, 22
FR = dict(MESH=0, X=2, Y=4, H=6, YAW=8, ROLL=10, SIZE=12, FAR=14, FARD=16, RAW=18)
FR_BYTES = 20
LISTS, MAXDYN, MAXSPR, MAXRAW, MAXGLINT = 6, 9, 70, 28, 18       # raw sprites: sun or moon, and the title's
FI = dict(CAMX=0, CAMY=2, HEAD=4, ALT=6, INV=8, LINES=10, SHIFT=12, REACH=14, LIGHT=16, AMB=22, AIM=24, NDYN=28, NRAW=30, RAWS=32, LIST=32 + 6 * MAXRAW, STAT=80 + 6 * MAXRAW, NSTAT=82 + 6 * MAXRAW, TOP=84 + 6 * MAXRAW, BOT=86 + 6 * MAXRAW, FULL=88 + 6 * MAXRAW, VID=90 + 6 * MAXRAW, GLOW=92 + 6 * MAXRAW)
FI_OBJ = FI["GLOW"] + 26
FI_GLINTS = FI_OBJ + FR_BYTES * MAXDYN      # the one list that is new every picture
FI_BYTES = FI_GLINTS + 8 * MAXGLINT
assert FI["STAT"] == FI["LIST"] + 8 * LISTS
RISES = 14
ROWS, MAXV, MAXPOLY, NEARS = 136, 438, 120, 24      # (the film: 383 corners over the village, 115 polygons, 16 objects, 16 faces to be cut)


def meshes():
    raise RuntimeError("build.py's stage() says who plays")


def main(out):
    ms = meshes()
    K = {f"FI_{k}": v for k, v in FI.items()} | {f"FR_{k}": v for k, v in FR.items()} | {f"OB_{k}": v for k, v in OB.items()}
    K |= dict(FI_OBJ=FI_OBJ, FR_BYTES=FR_BYTES, FS_OBJ_BYTES=OBJ_BYTES, FS_LISTS=LISTS, FS_MAXSPR=MAXSPR + 4, FS_H=S.H, FS_CH=S.CH,
              FS_TOP_BAR=S.TOP_BAR, FS_UNITS=S.UNITS, FS_ENTRIES=S.ENTRIES, FS_SLIVERS=S.SLIVERS, FS_SMALL=S.SMALL, FS_HIDE=S.HIDE,
              FS_CELL_ATTR=S.CELL_ATTR, FS_NEAR4=S.NEAR * 4, FS_BACK4=S.BACK4, FS_EDGE=S.EDGE, FS_H4=S.H4, FS_EYE=S.EYE - S.TOP_BAR,
              FS_DEEP=len(S.RK) * 2, FS_TABLE=len(S.RK) * 2, FS_VSOLID=944, FS_VATTR=0x2800, FS_LOD0=S.LOD0, FS_LOD1=S.LOD1, FS_LOD2=S.LOD2, FS_SMALL_BIT=0x4000, FS_F_NEAR=S.F_NEAR, FS_NEARD4=S.NEARD4, FS_FADE=S.FADE, FS_SPARE=S.SPARE, FS_DL_ROOM=10 * MAXPOLY + 2, FS_SV_ROOM=4 * MAXV, FS_NEARS=NEARS)
    (out / "scene_const.gsu").write_text("".join(f"{k} = {v}\n" for k, v in K.items()))
    L = []

    def data(label, vals, kind="word", per=10):
        L.append(f"{label}:")
        for i in range(0, len(vals), per):
            L.append(f"    .{kind} " + ", ".join(str(v) for v in vals[i:i + per]))
    L.append(".align 2")
    data("sin1024", S.SIN1024)
    data("inv", S.INV)
    data("rk", S.RK)
    data("seqs", [f"seq{n}" for n in range(3, 9)])                  # a cut polygon's corners are simply 0, 1, 2 ... twice
    data("s16rise", [v * 16 for v in S.scales(-RISES, 0)])
    data("s16", [v * 16 for v in S.scales(0, ROWS)])
    # by x >> 4 from -32 on: the columns from there on, the columns up to there (the first 32 of those are never asked for)
    data("upfrom", [(0xFFFF << max(c, 0)) & 0xFFFF for c in range(-32, 32)] + [0xFFFF >> max(15 - c, 0) for c in range(32)])
    for n in range(3, 9):
        data(f"seq{n}", [n, *[4 * i for i in range(n)], *[4 * i for i in range(n)]], "byte", 24)
    # the sun on the water: far under the horizon, half width, pace, where in the noise, how strong the light must be, lines
    data("path_rows", [w for y, h, v, k, need, n in S.PATH_ROWS for w in (y | h << 8, v, k | need << 8, n)] + [0], per=8)
    data("noise", S.NOISE, "byte", 16)
    # recorded pictures (valley.py): the two halves of a tile line where a colour has its bits
    data("planes", [w for c in range(16) for w in ((c & 1) * 255 | (c >> 1 & 1) * 0xFF00, (c >> 2 & 1) * 255 | (c >> 3 & 1) * 0xFF00)])
    data("ramps", [S.pair(n, i) for n in S.RAMPS for i in range(16)] + [0] * 16 * (16 - len(S.RAMPS)), "byte", 16)     # the rest: pool.py
    L.append(".export ramps")
    addr = {n: f"mesh_{n}" for n in ms}
    polys, vsets = {}, {}                                          # the same list of corners is there once, whoever uses it

    def poly(idx):
        return polys.setdefault(tuple(idx), "mp_" + "_".join(map(str, idx)))

    def corners(m):
        return vsets.setdefault(tuple(m.verts), f"mv_{m.name}")
    for n, m in ms.items():
        L.append(".align 2")
        data(f"mesh_{n}", [round(m.radius * 4) << 2, len(m.verts), corners(m), len(m.faces), f"mf_{n}"])
        # attributes: ramp x 16 | x, y | z, the plane, the polygon
        assert len(m.verts) <= 64 and 0 < len(m.faces) < 128, n        # (the chip counts behind its first face)
        data(f"mf_{n}", [w for k, (rp, nn, idx) in enumerate(m.faces) for w in (
            S.RAMPS.index(rp) * 16 | (nn[0] & 255) << 8, (nn[1] & 255) | (nn[2] & 255) << 8, S.plane_of(m, nn, idx) & 0xFFFF, poly(idx))], per=8)
        L.append(f".export mesh_{n}")
    for v, label in vsets.items():
        data(label, [c & 0xFFFF for p in v for c in p])
    for idx, label in polys.items():
        data(label, [len(idx), *[4 * i for i in idx], *[4 * i for i in idx]], "byte", 24)
    L += [".align 2", "pool:", ".export pool"]
    L += [f".assert ({n} / 2) * 2 = {n}, \"{n} must stand on an even address\"" for n in ("sin1024", "rk", "pool")]
    (out / "scene_data.gsu").write_text("\n".join(L) + "\n")
    nv, nf = sum(len(m.verts) for m in ms.values()), sum(len(m.faces) for m in ms.values())
    print(f"scene: {len(ms)} meshes always there, {nv} corners, {nf} faces")

