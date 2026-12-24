"""cost.py - what a picture costs the chip: a linear fit, for placing scenery before a ROM is built.

Fitted to the two jobs of some 480 pictures of the film as the cart core runs them: simulated from its published source on the
cart RAM each picture begins with (not in this repository). An estimate all the same, +-RMS lines: what counts is that
simulation of every picture and, in the end, the console."""
from __future__ import annotations

LINE = 1364                             # clocks
STARTS = 6                              # the line the first job begins on
RMS = 7
CLOCKS = dict(one=82409, objects=3138, verts=-70, faces=1137, tris=-619, near=6650, edges=648, bytes8=6.1, spans=42.5, again=2872, whole=2675, quarters=1078,
              marked=822, listed=656)


def line(st, c):
    """The line of its second frame the chip is done on (201 is too late). st, c: scene_ref's counts."""
    n = {**{k: c[k] for k in ("edges", "bytes8", "quarters")}, **st, "one": 1}
    return STARTS + sum(n[k] * v for k, v in CLOCKS.items()) / LINE - 262
