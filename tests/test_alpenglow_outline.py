"""What of the ground a picture shows (tools/alpenglow/way.py): the outline that the planner of the stream and the
film's test both ask. No emulator. In the film of a6c216fa it was folded wherever points of it lay almost in one
line: in 432 pictures no cell lay inside, so the test compared none there and said nothing."""
import sys
from pathlib import Path

import pytest

from film_probe import np  # (first: the emulator's core before numpy)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools/alpenglow"))
import film  # noqa: E402
import way  # noqa: E402


def outside(q, points):
    """How far the farthest of these points lies outside the outline, px."""
    q, far = np.asarray(q), 0.0
    for a, b in zip(q, np.roll(q, -1, 0)):
        n = np.array([a[1] - b[1], b[0] - a[0]]) / np.hypot(*(b - a))           # inward, where it goes round to the left
        far = max(far, float((-(np.asarray(points) - a) @ n).max()))
    return far


@pytest.mark.parametrize("wobble", [0, 1e-12, 1e-9, 1e-6, 1e-4])
@pytest.mark.parametrize("turn", [0, .3, 1.5707963, 3.9])
def test_points_almost_in_one_line(wobble, turn):
    """The leaning edge's nine points, on a line but for the last digits, at any heading."""
    r = np.random.default_rng(5)
    p = np.array([(x, 400.0) for x in np.linspace(-600, 600, 9)] + [(90, 0), (-90, 0)]) + r.uniform(-wobble, wobble, (11, 2)) + (3000, 2000)
    p = p @ np.array([[np.cos(turn), np.sin(turn)], [-np.sin(turn), np.cos(turn)]])
    q = way.hull(p)
    assert len(q) == 4 and outside(q, p) < .01
    y, x = way.seen(q - q.min(0) + 16, 400, 400, margin=0)
    assert abs(len(x) * 64 - (1200 + 180) / 2 * 400) < 64 * 60                   # the trapezium's area, in cells


def test_a_point_twice_and_a_point_inside():
    q = way.hull([(0, 0), (80, 0), (80, 0), (80, 80), (0, 80), (40, 40), (40, 0)])
    assert sorted(map(tuple, q.tolist())) == [(0, 0), (0, 80), (80, 0), (80, 80)]


def test_every_picture_sees_the_ground_it_shows():
    """The world points under a grid of the screen's own dots lie in cells the outline says are in view."""
    f, bad, few = film.Film(), [], (1 << 30, 0)
    size = 672, 552                                                             # cells, both ways (ground.py)
    for p in range(0, f.n, 3):
        cells = set(zip(*(v.tolist() for v in way.seen(way.corners(f, p), *size))))
        few = min(few, (len(cells), p))
        lean, nose = np.tan(np.radians(f.lean[p])), round(f.nose[p])
        for x in range(-124, 125, 31):
            for y in np.linspace(way.FIRST + 1 - x * lean, way.LAST - nose, 8):
                e, s = way.on_floor(f, p, x, max(y, way.S.EYE_LINE + 2 * abs(lean) * 130))
                if (int(s // 8), int(e // 8)) not in cells:
                    bad.append((p, x, round(y)))
    assert few[0] > 1500, few
    assert not bad, (len(bad), bad[:8])
