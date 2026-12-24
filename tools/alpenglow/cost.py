"""cost.py - what a picture costs the chip: a fit over 60 measured pictures (within 0.7 ms of each), and the
line a real console's chip would be done on."""
from __future__ import annotations


def cost(st, c):
    """Milliseconds of the draw job, by phase: corners, faces, fill, pack."""
    return (.0817 * st["objects"] + .0072 * st["verts"] + .56, .0251 * st["objects"] + .0085 * st["faces"] + .0107 * st["tris"] + .2,
            .0104 * c["edges"] + .0022 * c["bytes8"] + .0014 * st.get("spans", 0),
            .0403 * st["marked"] + .0404 * st["units"] + .0078 * c["quarters"] + .75)


VIEW_MS, LINE_MS = 2.3, .06355            # the view job; a scanline
CHIP = 1.22                              # a console's chip against Mesen's: 105 late frames of a console run, where Mesen
                                         # has as many only with a deadline 80 lines earlier


def ready(units_before, ms, chip=CHIP):
    """The line of its second frame the chip is done on: it starts behind the
    copy in the upper bar, 6.2 lines a KB over the seven that fit before."""
    late = max(0, -(-units_before // 8) - 7)
    return (1.5 + 6.2 * late if late else -8) + chip * (VIEW_MS + ms) / LINE_MS - 262
