"""plane.py - the plane, its propeller and its shadow as the renderer's records."""
from __future__ import annotations

import math

import models as M
import scene_ref as S

SHADE, PLANE, PROPS = M.shade(), M.biplane(), [M.propeller(b) for b in range(4)]
PLANE.faces[:] = [("dark" if r == "rock" else r, n, i) for r, n, i in PLANE.faces]      # its struts
SHADE_FIRST = 2000                      # px: the shadow is painted before everything. Its gaps are pixels of colour 0,
                                        #   which the chip WRITES (it tests the colour before it dithers, in Mesen and in the cart's gsu.v alike)


NOSE, TAIL = .6 * M.PLANE, -.86 * M.PLANE       # px ahead of its middle
LIFT = 5                                # shades it is lighter than its light: never lost in the dark
TILT = 10                               # 1/256 turn: its nose is drawn so much higher than it flies, or one sees it from above alone


def point(u, h, d, x=0.0):
    """(U, height, D), quarter camera px -> where it is on the screen, dots; x and y grow right and down from the horizon's middle."""
    k, t = S.FOCAL / (d / 4 + S.EYE_BACK), S.LEAN[0] / 65536
    u, g = u / 4, h / 4
    u, g = u - u * u * t / S.CAM_H - g * t, g + u * t
    return u * k, (S.CAM_H - g) * k


def on_screen(at, way, scale=1.0):
    """The direction in which something at `at` that points along `way` (right, up, ahead) is seen, degrees clockwise from
    straight up the screen: from where its tail is to where its nose is."""
    a, b = (point(*(c + q * scale * 4 * w for c, w in zip(at, way))) for q in (TAIL, NOSE))
    return math.degrees(math.atan2(b[0] - a[0], a[1] - b[1]))


def attitude(way, pitch, bank, at=(0, 0, 0), scale=1.0):
    """How the renderer has to turn the plane, (yaw, pitch, roll) in 1/256 turns, so that it is SEEN to fly along `way`
    (right, up, ahead: camera space, any length) from `at`.

    In the air a plane rolls about its own body, then pitches, then stands on its heading. The renderer's angles come in
    another order (yaw, then about the screen's x, then the screen's z), so the turn is made here as a whole and taken
    apart into those. pitch, bank: degrees, nose up, to the right. Its heading is not that of the way but the one at which its nose, held
    higher than it flies, still lies along the way ON THE SCREEN: that is what an eye compares with the ground."""
    n = math.hypot(*way)
    want = on_screen(at, [q / n for q in way], scale)
    cp, sp, cb, sb = (f(math.radians(q)) for q in (pitch, bank) for f in (math.cos, math.sin))
    off = lambda y: (on_screen(at, (math.sin(y) * cp, sp, math.cos(y) * cp), scale) - want + 180) % 360 - 180      # noqa: E731
    y = math.atan2(way[0], way[2])
    a, b = y - .7, y + .7
    if off(a) < 0 < off(b):
        for _ in range(20):
            y = (a + b) / 2
            a, b = (y, b) if off(y) < 0 else (a, y)
    cy, sy = math.cos(y), math.sin(y)
    # its right wing, its fin, its nose in camera space (right, up, ahead)
    nose, r, up = (sy * cp, sp, cy * cp), (cy, 0, -sy), (-sy * sp, cp, -cy * sp)
    right, fin = [r[i] * cb - up[i] * sb for i in range(3)], [up[i] * cb + r[i] * sb for i in range(3)]
    rp = math.asin(max(-1, min(1, fin[2])))
    ry, rr = math.atan2(-right[2], nose[2]), math.atan2(-fin[0], fin[1])
    return tuple(round(q * 256 / math.tau) for q in (ry, rp, rr))


def plane(turn, blade=0, u=0, h=144, d=104, away=(0, 0), size=16384, heading=0):
    """The plane, its propeller and its shadow, already in camera space (u, h, d: quarter
    camera px; size: 1 / the eye's height, as everything else's: one world, one scale). turn: `attitude`'s; heading: the shadow's, 1/256 turn
    clockwise from the camera's. The shadow lies `away` from below it, away from the light, the farther the
    higher they fly, and is smaller then. (A raw record's far distance moves its
    place in the painting order.)"""
    y, p, r = (q & 255 for q in turn)
    a = dict(yaw=y, pitch=p, roll=r, lift=LIFT, raw=True)
    return [S.Rec(SHADE, u + away[0], d + away[1], 0, heading & 255, size=size, raw=True, fard=SHADE_FIRST), S.Rec(PROPS[blade], u, d + 1, h, size=size, **a), S.Rec(PLANE, u, d, h, size=size, **a)]
