#!/usr/bin/env python3
"""film_flight_probe.py - does the plane of alpenglow SEEM to fly where the ground says it goes?

    film_flight_probe.py ROM OUT.npy        AG_TREE: the tree whose timeline the ROM was made from, if not this one

What an eye compares is on the screen: which way the drawn nose points, and which way the ground runs away under
the plane. So both are taken from what the chip has left in the cart's RAM when a picture is done: the corners of
the plane as it drew them, and the matrix rows the floor is shown with. The dot of ground behind the plane's middle is
looked for again six pictures (0.2 s) later. No angle of the plan is asked; that is how a plane whose
yaw had the wrong SIGN passed every test: nose, path and bank agreed in the plan, and the nose was drawn mirrored.

A row: picture, nose and way over the ground (degrees clockwise from straight up the screen), dots a second the
ground runs, x and y of the plane's middle, and SIDEWAYS: dots a second the ground runs across the plane's body, + = it
seems to slide to its right."""
from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TREE = Path(os.environ.get("AG_TREE", ROOT))
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "vendor"), str(TREE / "tools/alpenglow"), str(TREE)]

import film_chip_probe as FC  # noqa: E402

LATER = 6                                               # pictures
OBJ_MESH, OBJ_SV, OBJ_BYTES, OBJECTS = 12, 14, 64, 22    # scene_gen.OB


def measure(rom, every=3, last=5080):
    import mesen_runner  # noqa: F401  (before numpy: the core needs its TLS slots)
    import numpy as np
    import film
    import plane as PL
    import scene_gen as SG
    import scene_ref as S
    f, gen = film.Film(), FC.BUILD / "ag/gen"
    num = lambda n, name="scene_out.gsu": int(re.search(rf"^{n} = \$?([0-9A-Fa-f]+)", (gen / name).read_text(), re.M)[1], 16 if name.endswith("inc") else 10)      # noqa: E731
    objs, ab, cd, mesh, block = num("FS_OBJ"), num("FS_ROWS_AB"), num("FS_ROWS_CD"), num("FSJ_MESH_BIPLANE", "scene.inc"), num("ES_G_FS_IN", "../engine_state_globals.inc")
    z = np.array([v[2] for v in PL.PLANE.verts])
    y = np.array([v[1] for v in PL.PLANE.verts])
    nose, tail = np.nonzero(z == z.max())[0], np.nonzero((z == round(-.86 * PL.M.PLANE * 16)) & (y < .09 * PL.M.PLANE * 16) & (np.abs([v[0] for v in PL.PLANE.verts]) < .05 * PL.M.PLANE * 16))[0]
    assert len(nose) >= 4 and len(tail) >= 2, (nose, tail)
    seen = {}

    def look(p, ram):
        w = lambda at, n=1: np.frombuffer(ram[at:at + 2 * n].tobytes(), "<i2").astype(float)      # noqa: E731
        for o in range(objs, objs + OBJ_BYTES * OBJECTS, OBJ_BYTES):
            if int(w(o + OBJ_MESH)[0]) & 0xFFFF == mesh:
                break
        else:
            return
        sv = w(int(w(o + OBJ_SV)[0]) & 0xFFFF, 2 * len(z)).reshape(-1, 2) + (0, S.TOP_BAR)
        cam = w(block, 8)
        seen[p] = sv[nose].mean(0), sv[tail].mean(0), np.concatenate([w(ab, 2 * SG.ROWS).reshape(-1, 2), w(cd, 2 * SG.ROWS).reshape(-1, 2)], 1), cam[SG.FI["CAMX"] // 2], cam[SG.FI["CAMY"] // 2], cam[SG.FI["SHIFT"] // 2]

    def first_line(p, shift):
        rise = S.land_edge(round(math.tan(math.radians(f.lean[p])) * 8 * 256))[0]
        return S.SEAM + shift - rise
    FC.run(rom, None, 0, last, every, look=look)
    out = []
    for p in sorted(seen):
        if p + LATER not in seen or f.speed[p] < 8:
            continue
        a, b, rows, cx, cy, shift = seen[p]
        mid, top = (a + b) / 2, first_line(p, shift)
        x, ln = mid[0], max(mid[1], top + 10)
        k = ln - top
        A, B, C, D = (np.interp(k, np.arange(len(rows)), rows[:, q]) for q in range(4))
        down = ln + 1 - S.PIVOT - shift
        wx, wy = cx + (A * (x - 128) + B * down) / 256, cy + (C * (x - 128) + D * down) / 256
        _, _, rows, cx, cy, shift = seen[p + LATER]
        ls = first_line(p + LATER, shift) + np.arange(len(rows))
        keep = ls < 200 + 60
        ls, rows = ls[keep], rows[keep]
        dx, dy = ((q + 512) % 1024 - 512 for q in (wx - cx, wy - cy))
        down = ls + 1 - S.PIVOT - shift
        ex, ey = dx * 256 - rows[:, 1] * down, dy * 256 - rows[:, 3] * down
        off = (ex * rows[:, 2] - ey * rows[:, 0]) / np.hypot(rows[:, 0], rows[:, 2])      # on which line is that dot now?
        at = np.nonzero(np.sign(off[:-1]) != np.sign(off[1:]))[0]
        if not len(at):
            continue
        q = at[np.argmin(np.abs(ls[at] - ln))]
        t = off[q] / (off[q] - off[q + 1])
        X = 128 + (ex * rows[:, 0] + ey * rows[:, 2]) / (rows[:, 0] ** 2 + rows[:, 2] ** 2)
        run = np.array([x - (X[q] + t * (X[q + 1] - X[q])), ln - (ls[q] + t)]) * film.FPS / LATER
        n = (a - b) / np.hypot(*(a - b))
        ang = lambda v: math.degrees(math.atan2(v[0], -v[1]))      # noqa: E731
        out.append((p, ang(n), ang(run), np.hypot(*run), *mid, run[1] * n[0] - run[0] * n[1]))
    return np.array(out), f


def allowed(f, seconds=1.6):
    """Dots a second sideways that an eye forgives in each picture: next to nothing in straight flight; more while
    the plane is banked or was a moment ago, for then the land swings, and everybody sees why."""
    import numpy as np
    k = round(seconds * 30)
    b = np.abs(f.turn_bank)
    lately = np.array([b[max(0, p - k):p + 1].max() for p in range(f.n)])
    return 9 + 8 * np.clip(lately / 15, 0, 1)


if __name__ == "__main__":
    q, _ = measure(sys.argv[1])
    import numpy as np
    np.save(sys.argv[2], q)
