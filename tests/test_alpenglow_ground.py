"""ALPENGLOW's painted world: no tree stands on a road, a track or a stream, nor is one cut in half by it. Read from the
painting itself, dot by dot, not from the painter's own list of where ways are."""
import sys
from pathlib import Path

import pytest

from film_probe import np  # (first: the emulator's core before numpy)

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools/alpenglow")]

import cast as K  # noqa: E402
import film  # noqa: E402
import ground as G  # noqa: E402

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
