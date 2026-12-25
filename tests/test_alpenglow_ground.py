"""ALPENGLOW's painted world: no tree stands on a road, a track or a stream, nor is one cut in half by it. Read from the
painting itself, dot by dot, not from the painter's own list of where ways are. One line runs from the canyon to the town.
And the raised road, as the chip draws it, is calm: no line on it breaks up or crawls."""
import sys
from pathlib import Path

import pytest

from film_probe import np  # (first: the emulator's core before numpy)

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools/alpenglow")]

import cast as K  # noqa: E402
import film  # noqa: E402
import ground as G  # noqa: E402
import rehearse as RH  # noqa: E402
import scene_ref as S  # noqa: E402

WAYS = ("road", "line", "edge", "track", "lane", "stream", "ice", "sand", "quay")     # what one drives, walks or lands on, or what flows
TREES = ("tree", "tree2", "tree3")


@pytest.fixture(scope="module")
def world():
    g = G.Ground(film.Film())
    g.paint()
    return g, np.isin(g.m, [G.ID[k] for k in WAYS]), np.isin(g.m, [G.ID[k] for k in TREES])


def test_no_painted_tree_on_or_against_a_way(world):
    g, way, tree = world
    assert way.sum() > 100000 and tree.sum() > 100000
    near = way.copy()
    for k in (1, 2, 3):
        near[k:] |= way[:-k]
        near[:-k] |= way[k:]
        near[:, k:] |= way[:, :-k]
        near[:, :-k] |= way[:, k:]
    y, x = np.nonzero(tree & near)
    assert not len(y), (len(y), "dots of a tree within 3 px of a way", sorted({(int(a) // 8, int(b) // 8) for a, b in zip(x, y)})[:12])


def test_no_standing_tree_on_a_way(world):
    """The pines that are solids: none of their trunks' feet."""
    g, way, _ = world
    c, bad, n = K.Cast(), [], 0
    for q in c.props:
        if not q.mesh.name.startswith("pines"):
            continue
        a = q.yaw * np.pi / 128
        for v in q.mesh.verts:
            if v[1] > 16:                                   # (sixteenths of a px: what is above the ground)
                continue
            vx, vz = v[0] / 16, v[2] / 16
            x, y = q.x + vx * np.cos(a) + vz * np.sin(a), q.y - vz * np.cos(a) + vx * np.sin(a)
            n += 1
            if way[int(y) - 1:int(y) + 2, int(x) - 1:int(x) + 2].any():
                bad.append((q.mesh.name, round(x), round(y)))
    assert n > 60, "no feet found: the test looks at nothing"
    assert not bad, bad[:10]


def test_one_line_from_the_canyon_to_the_town(world):
    """Column by column of the map, from 280 px before the door to the church's square: the stream, its banks, the ice and the lane are
    ONE run of dots, without a gap, a side step or a sudden change of width; and no other way begins or ends beside it."""
    g = world[0]
    line = np.isin(g.m, [G.ID[k] for k in ("stream", "sand", "ice", "track")])
    y0, mid, wide = g.vy - 100, [], []
    for x in range(g.gate_x - 280, g.gate_x + 720):
        on = np.flatnonzero(line[y0:g.vy + 100, x])
        assert len(on), (x - g.gate_x, "no line")
        assert on[-1] - on[0] == len(on) - 1, (x - g.gate_x, "two of them", (on + y0 - g.vy).tolist())
        mid.append((on[0] + on[-1]) / 2)
        wide.append(len(on))
    mid, wide = np.array(mid), np.array(wide)
    print(f"\nLANE: width {wide.min()} to {wide.max()} px, steps at most {np.abs(np.diff(mid)).max()} px aside and {np.abs(np.diff(wide)).max()} in width; at the door {mid[280] + y0 - g.vy:+.1f} px beside our way")
    assert np.abs(np.diff(mid)).max() <= 1 and np.abs(np.diff(wide)).max() <= 2
    assert np.abs(wide[8:] - wide[:-8]).max() <= 4 and np.abs(mid[8:] - mid[:-8]).max() <= 6
    # the water does not stop: it narrows
    core = np.isin(g.m, [G.ID["stream"], G.ID["ice"]])[y0:g.vy + 100, g.gate_x - 280:g.gate_x + 720].sum(0)
    end = int(np.flatnonzero(core)[-1])
    assert 380 < end < 440 and core[:end].min() > 0 and core[end - 12:end + 1].max() <= 3, (end, core[end - 20:end + 2].tolist())


def test_the_raised_road_is_calm():
    """What the chip draws of it alone, from the first sight until it has passed below."""
    st, seen = RH.Stage(ROOT / "art/alpenglow", True), {}
    f, c = st.f, st.c
    ours = {i for i, q in enumerate(c.props) if q.mesh.name.startswith(("overpass", "marks"))}
    assert len(ours) == 3
    for p in range(860, 1090):
        recs = [r for i, r in c.solids(p) if i in ours]
        x, y, h, inv, _ = st.cam(p)
        S.BARS[:], S.LEAN[:] = (5 + f.bars[p], 186 - f.bars[p]), S.leaning(f.lean[p])
        pix = S.paint(S.view(recs, (x, y, h, inv), 700 * 4), *st.light(p), round(f.nose[p]))[0]
        names = {r.mesh.name for r in recs}
        assert not np.isin(pix, [4, 5, 6, 13, 14, 15]).any(), (p, "a bright line on it")
        deck = np.flatnonzero((pix == 7).sum(0) >= 3)
        if "overpass" in names and p < 1074:                    # the median: whole, from one end to the other
            gone = [x for x in deck[4:-4] if not (pix[:, x] == 9).any()]
            assert len(gone) <= len(deck) * .03, (p, len(gone), "columns without a median of", len(deck))
        seen[p] = names, int((pix == 8).sum() + (pix == 10).sum()), int((pix > 0).sum())
    dashed = [p for p, (n, _, _) in seen.items() if any(q.startswith("marks") for q in n)]
    first = next(p for p, (n, _, _) in seen.items() if "overpass" in n)
    assert 1000 < first < min(dashed) < 1050 and all(seen[p][1] == 0 for p in range(960, min(dashed))), "afar it is asphalt alone"
    # the dashes do not flicker: how many dots they have goes with the size of the road, picture by picture
    share = {p: seen[p][1] / seen[p][2] for p in dashed if p < 1066}
    jumps = {p: round(share[p] / share[p - 1], 2) for p in share if p - 1 in share and seen[p][0] == seen[p - 1][0]}
    print(f"\nDECK: median from picture {first}, dashes from {min(dashed)}; their share {min(share.values()):.3f} to {max(share.values()):.3f}, from one picture to the next times {min(jumps.values())} to {max(jumps.values())}")
    assert .8 < min(jumps.values()) and max(jumps.values()) < 1.25
