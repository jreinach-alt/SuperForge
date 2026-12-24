"""haze.py - the film's haze: what the HDMA table says for each line, and what the PPU makes of it."""
from __future__ import annotations

import numpy as np

HAZE_ROWS = 48                          # lines the table has, from four above the first one of the floor that is seen
TAIL = bytes([1, 0xE0, 0xA0, 0xFF, 0x10, 0xE0])     # no haze; the backdrop minus white; no haze where light is added


def haze_table(rgb, lit=False, hour=0.0):
    """CGADSUB, COLDATA for each line from four above the first floor line that is seen: that one's six
    lines are the floor and the haze, half and half; then what is left of it is added, less and less - little at dusk, when the haze is no brighter than the land."""
    v = np.clip(np.round(np.array(rgb, float) / 255 * 31), 0, 31).astype(int)
    out = bytearray()
    if lit:                                                     # light is added to the floor there: the haze is the sea's own colour, and no line needs more
        return bytes([0x10, 0xE0]) * HAZE_ROWS
    for k in range(HAZE_ROWS):
        p = k % 3
        if k < 10:
            out += bytes([1 if k < 4 else 0x41, 0x20 << p | int(v[p])])
        else:
            f = (.30 - .20 * min(max((hour - .45) / .35, 0), 1)) * max(0.0, 1 - (k - 10) / (HAZE_ROWS - 12)) ** 1.5
            w = np.round(v * f).astype(int)
            out += bytes([1, 0xE0 | int(w.min())] if k == 10 else [1, 0x20 << p | int(w[p])])
    return bytes(out)


def on_lines(tab):
    """The table, line by line from four above the first floor line that is seen -> [(added to the floor,
    halved, (r, g, b) in 1/31)]. COLDATA keeps each plane until it is written again."""
    now, out = [0, 0, 0], []
    for k in range(len(tab) // 2):
        a, b = tab[2 * k], tab[2 * k + 1]
        for p in range(3):
            if b & 0x20 << p:
                now[p] = b & 31
        out.append((bool(a & 1), bool(a & 0x40), tuple(now)))
    return out
