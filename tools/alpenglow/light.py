"""light.py - the evening's light on the solids: where the sun or the moon
stands, the one 15-colour palette all solids share at each hour, and the lake,
whose colour is the sky's when you look toward the light."""
from __future__ import annotations

import math

import numpy as np

import color as C

# 1 the darkest; 2-6 snow and cream; 7-10 rock; 11-13 red; 14-15 lamp light
SOLIDS = [
    [(26, 22, 58), (62, 84, 168), (112, 122, 190), (206, 150, 132), (255, 200, 108), (255, 240, 178),
     (52, 44, 88), (94, 68, 92), (156, 104, 84), (224, 158, 92), (112, 26, 52), (204, 52, 32), (255, 118, 44), (255, 176, 72), (255, 236, 160)],
    [(18, 14, 48), (42, 48, 122), (76, 68, 150), (136, 88, 156), (214, 120, 150), (255, 184, 170),
     (34, 28, 76), (62, 44, 96), (104, 62, 104), (164, 88, 108), (72, 16, 56), (150, 34, 52), (226, 66, 52), (255, 120, 48), (255, 194, 104)],
    [(6, 8, 30), (14, 28, 72), (28, 50, 104), (56, 88, 148), (108, 144, 200), (190, 216, 246),
     (12, 20, 52), (24, 36, 74), (44, 62, 104), (80, 104, 148), (34, 12, 44), (84, 24, 48), (190, 62, 36), (255, 154, 52), (255, 226, 140)],
]
SUN = dict(golden=(262, 17, 74, 5), dusk=(268, 14, 58, 6), night=(72, 34, 70, 4))      # compass, height, strength 1/64, ambient


def solid_palettes():
    out = np.zeros((3, 16, 3), np.uint8)
    for i, p in enumerate(SOLIDS):
        out[i, 1:] = p
    return C.snap(out)


def at(t):
    """Light at time t (0 golden, 1 dusk, 2 night): the sun gives way to the moon at 1.35."""
    if t < 1.35:
        f = min(1, t)
        a, b = SUN["golden"], SUN["dusk"]
        v = [p + (q - p) * f for p, q in zip(a, b)]
        v[2] *= 1 if t <= 1 else 1 - (t - 1) * 1.4
        return v
    a = list(SUN["night"])
    a[2] *= .5 + .5 * min(1, (t - 1.35) / .5)
    a[3] += 2 * (1 - min(1, (t - 1.35) / .5))
    return a


def vector(t, heading):
    """-> (camera-space light 1/64, ambient). heading 0..65535 left of north."""
    az, el, power, amb = at(t)
    b = math.radians(az) + heading * math.tau / 65536
    e = math.radians(el)
    return tuple(round(power * v) for v in (math.sin(b) * math.cos(e), math.sin(e), math.cos(b) * math.cos(e))), round(amb)


WATER = [((40, 70, 150), (118, 112, 168)), ((56, 52, 126), (168, 92, 140)), ((8, 22, 62), (40, 72, 128))]   # away from the light, toward it


def water(t, heading):
    i = min(int(t), 1)
    f = t - i
    lab = [C.to_lab(np.array(w, float)) for w in WATER]
    away, toward = lab[i] + (lab[i + 1] - lab[i]) * f
    az = at(t)[0] if t < 1.35 else SUN["night"][0]
    face = math.cos(math.radians(az) + heading * math.tau / 65536)
    k = max(0.0, face) ** 1.5 * (.85 if t < 1.35 else .55)
    return C.snap(C.from_lab((away + (toward - away) * k)[None]))[0]


def hills(two, t, f):
    """Entries 2 and 3 of the solids' palette, blue shade until then, become the open land's own colours (f: 0 .. 1), so
    that a slope grows out of the ground it stands on."""
    import ground as G
    c = G.colours(t).astype(float)
    land = np.array([c[G.ID["heath"]] * .74, c[G.ID["heath"]] * .98])
    return C.snap(np.asarray(two, float) * (1 - f) + land * f)
