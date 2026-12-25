# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""Prints what a picture costs, and how exact it is (not a test).

    python tests/report.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools"), str(ROOT / "tests")]

import numpy as np

from ref import profile
from ref.floatref import compare
from ref.gp import PATTERNS
from scenes import grid, long_floor

print("== a grid: 368 triangles, 216 vertices, whole picture, textured ==")
s = grid()
for p in PATTERNS:
    c = s.go(slots=p)
    j = c.job
    print(p, f"{j.ms:.2f} ms, scene {j.stats['scene_clk'] / 85867:.2f} ms,",
          j.perf, "ROM words", j.rom_grants, "fetches", j.stats["fetches"])
    if p == "console":
        print(profile.show(c))



def arithmetic(c, tr, W, H):
    """Texels from the chip against exact planes through the *same* (snapped, stored)
    vertices: what the fixed-point setup and the per-pixel division add on their own."""
    out = []
    s16 = lambda v: ((v & 0xFFFF) ^ 0x8000) - 0x8000
    for k in range(c.job.perf["kept"]):
        t = c.tri[k]
        v = [c.vtx[t >> i & 1023] for i in (0, 10, 20)]
        P = np.array([[s16(a[0]) / 16, (a[0] >> 16) / 16, 1] for a in v])
        if abs(np.linalg.det(P)) < 1e-6:
            continue
        q = np.array([a[1] & 0xFFFFFF for a in v], float)
        I = np.linalg.inv(P)
        y0, y1 = int(max(0, P[:, 1].min())), int(min(H, P[:, 1].max() + 1))
        x0, x1 = int(max(0, P[:, 0].min())), int(min(W, P[:, 0].max() + 1))
        for y in range(y0, y1):
            for x in range(x0, x1):
                l = np.array([x + .5, y + .5, 1]) @ I
                if l.min() < 1e-9 or (x, y) not in tr:
                    continue
                Q = l @ q
                _, si, ti, D, _ = tr[x, y]
                if abs(D / Q - 1) > 0.01:
                    continue
                e = [abs(((l * q) @ [w(a[2]) / 32 for a in v] / Q - (i + .5) + 128) % 256 - 128) - .5
                     for w, i in ((s16, si), (lambda a: a >> 16, ti))]
                out.append((c.near * 2 ** 24 / Q, max(0, *e), abs(D / Q - 1)))
    return np.array(out)


print("== texture precision, near = 1: the chip's texel against exact planes through the")
print("   stored vertices, by z/near (texels beyond the exact one; relative depth error) ==")
for texels in (128, 700):
    for far in (250, 1000, 4000):
        s = long_floor(far, texels)
        c = s.chip()
        c.near = 1.0
        c.trace = {}
        c.job = c.run(s.ptr)
        a = arithmetic(c, c.trace, s.W, s.H)
        line = []
        for lo, hi in ((1, 30), (30, 256), (256, 1000), (1000, 5000)):
            b = a[(a[:, 0] >= lo) & (a[:, 0] < hi)]
            if len(b):
                line.append(f"{lo}-{hi}: {len(b)} px mean {b[:, 1].mean():.3f} max {b[:, 1].max():.2f} "
                            f"depth {b[:, 2].max():.1e}")
        c.trace = None
        r = compare(c, s.ptr)
        print(f"{texels} texels a segment, far {far}: " + "; ".join(line))
        print(f"    against the float renderer (adds the snapping of vertices to 1/16 pixel): within 1 texel "
              f"{100 * r['texel_within_1']:.2f} %, worst {r['texel_max']:.2f}")
