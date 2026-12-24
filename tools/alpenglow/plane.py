"""plane.py - the plane, its propeller and its shadow as the renderer's records."""
from __future__ import annotations

import models as M
import scene_ref as S

SHADE, PLANE, PROPS = M.shade(), M.biplane(), [M.propeller(b) for b in range(4)]
PLANE.faces[:] = [("dark" if r == "rock" else r, n, i) for r, n, i in PLANE.faces]      # its struts
SHADE_FIRST = 2000                      # px: the shadow is painted before everything. Its gaps are pixels of colour 0,
                                        #   which the chip WRITES (it tests the colour before it dithers, in Mesen and in the cart's gsu.v alike)


def plane(bank, nose=0, blade=0, u=0, h=144, d=104, away=(0, 0), size=16384):
    """The plane, its propeller and its shadow, already in camera space (h, d: quarter
    camera px; size: 1 / the eye's height, as everything else's: one world, one scale). The
    shadow lies `away` from below it, away from the light, the farther the
    higher they fly, and is smaller then. (A raw record's far distance moves its
    place in the painting order.)"""
    a = dict(yaw=(-(bank // 3)) & 255, pitch=(246 + nose) & 255, roll=bank & 255, lift=5, raw=True)
    u = round(u * 4)
    return [S.Rec(SHADE, u + away[0], d + away[1], 0, a["yaw"], size=size, raw=True, fard=SHADE_FIRST), S.Rec(PROPS[blade], u, d + 1, h, size=size, **a), S.Rec(PLANE, u, d, h, size=size, **a)]
