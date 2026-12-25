"""closed.py - are the valley's walls closed? What stands on one side of the way has to be one piece of rock.

    closed.py ART_DIR LIGHT.npz FROM TO STEP

In every column from the EDGE OF THE SCREEN to a side's innermost dot of rock there has to be rock, without a hole
in it, and down to the ground (no foot above the land's first line). Three counts a side: columns without rock (a slit
one looks through), dots with rock above and below them (a hole), columns whose rock hangs in the air."""
from __future__ import annotations

import sys

import numpy as np

import cast as K
import scene_ref as S

HAZE = 9                                 # lines: the floor ends 480 px away, a piece of wall that begins there goes on a little, its foot that far up in the haze
STONE = 12                               # lines: what is no higher, far away in the opening, is a stone and no wall
WALLS = ("gate", "top", "black")


def side_of(name):
    """-1 left, 1 right: of two pieces of wall that stand across from each other the even one is the left one; the door is both."""
    n = "".join(c for c in name if c.isdigit())
    return 0 if not n else 1 if int(n) % 2 else -1


def rock(st, p, side):
    """The canvas's dots that rock of one side covers, as the chip draws it, nothing else before it."""
    f = st.f
    x, y, h, inv, _ = st.cam(p)
    lv, amb = st.light(p)
    mine = [r for _, r in st.c.solids(p) if r.mesh.name.startswith(WALLS) and side_of(r.mesh.name) in (0, side)]
    S.BARS[:], S.LEAN[:] = (5 + f.bars[p], 186 - f.bars[p]), S.leaning(f.lean[p])
    objs = S.view(mine, (x, y, h, inv), 2800)
    pix = S.paint(objs, lv, amb, round(f.nose[p]))[0] > 0 if objs else np.zeros((S.H, S.W), bool)
    return pix[21 + f.bars[p] - S.TOP_BAR + 1:201 - f.bars[p] - S.TOP_BAR + 1]


def land(st, p):
    """The land's first line in every column, a row of `rock`."""
    f = st.f
    return S.SEAM + round(f.nose[p]) - 21 - f.bars[p] - np.tan(np.radians(f.lean[p])) * (np.arange(256) - 128)


def count(rock, side, land):
    """(columns one looks through, dots in holes, columns that hang in the air)."""
    if side > 0:
        rock, land = rock[:, ::-1], land[::-1]
    cols = np.flatnonzero(rock.any(0))
    if not len(cols):
        return 256, 0, 0                                        # (no wall at all: nothing but gap)
    q = rock[:, :cols[-1] + 1]
    some = q.any(0)
    low = len(q) - 1 - q[::-1].argmax(0)
    under, over = np.logical_or.accumulate(q, 0), np.logical_or.accumulate(q[::-1], 0)[::-1]
    out, inn = np.logical_or.accumulate(q, 1), np.logical_or.accumulate(q[:, ::-1], 1)[:, ::-1]
    hole = int((~q & under & over & out & inn).sum())           # (rock on all four sides: a dent in the wall's own edge is none)
    return int((~some).sum()), hole, int((some & (low < land[:cols[-1] + 1] - HAZE)).sum())


def beside_the_arch(st, p):
    """Dots one sees through between the walls and the ridge with the hole: every patch without rock that rock encloses, but the largest,
    which is the hole."""
    f = st.f
    x, y, h, inv, _ = st.cam(p)
    lv, amb = st.light(p)
    S.BARS[:], S.LEAN[:] = (5 + f.bars[p], 186 - f.bars[p]), S.leaning(f.lean[p])
    objs = S.view([r for _, r in st.c.solids(p) if r.mesh.name.startswith((*WALLS, "door"))], (x, y, h, inv), 2800)
    free = S.paint(objs, lv, amb, round(f.nose[p]))[0][21 + f.bars[p] - S.TOP_BAR + 1:201 - f.bars[p] - S.TOP_BAR + 1] == 0
    out, left, sky = [], free.copy(), land(st, p).min()
    while left.any():
        a = tuple(np.argwhere(left)[0])
        heap, size, edge = [a], 0, False
        left[a] = False
        while heap:
            j, i = heap.pop()
            size += 1
            edge |= j == 0 or i in (0, 255) and j < sky          # (open to the sky; the ground reaches the screen's side as well, with the hole)
            for v, u in ((j + 1, i), (j - 1, i), (j, i + 1), (j, i - 1)):
                if 0 <= v < len(free) and 0 <= u < 256 and left[v, u]:
                    left[v, u] = False
                    heap.append((v, u))
        if not edge:
            out.append(size)
    return sum(sorted(out)[:-1])


def recorded(solid):
    """(openings beside the one the valley leads on through, dots of sky under rock); solid: a recorded picture's rows, True
    where there is rock or ground."""
    top = solid.argmax(0)
    ground = int(np.median(np.sort(top)[-3:]))                  # the land's first line: the lowest sky there is
    under = int(sum((~solid[top[c]:max(top[c], ground - HAZE), c]).sum() for c in range(solid.shape[1])))
    deep = np.r_[False, top >= ground - 2, False].astype(int)
    ends = np.flatnonzero(np.diff(deep))                        # first, behind the last, first, ...
    walls = [ground - int(top[b:a].min()) for b, a in zip(ends[1::2], ends[2::2])]      # how high it is between two openings
    return sum(h > STONE for h in walls), under


def main():
    import rehearse as H
    st = H.Stage(sys.argv[1])
    if sys.argv[2] != "-":                                      # (a plan made for other walls hides the wrong ones)
        K.load_light(st.c, sys.argv[2])
    for p in range(*map(int, sys.argv[3:6])):
        if not st.c.taped[0] <= p < st.c.taped[1]:
            print(p, *(count(rock(st, p, v), v, land(st, p)) for v in (-1, 1)), flush=True)


if __name__ == "__main__":
    main()
