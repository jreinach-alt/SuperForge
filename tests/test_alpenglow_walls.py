"""ALPENGLOW: the valley's walls are closed, live and recorded, and the plane rolls and climbs away without ever sliding
back. By the rehearsal's own rasteriser, which test_alpenglow.py compares with the console's picture dot by dot."""
import sys
from pathlib import Path

import pytest

from film_probe import np  # (first: the emulator's core before numpy)

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools/alpenglow")]

import cast as K  # noqa: E402
import closed as Z  # noqa: E402
import rehearse as H  # noqa: E402
import scene_ref as S  # noqa: E402
import tape as T  # noqa: E402

LIGHT = ROOT / "build/ag/gen/light.npz"


@pytest.fixture(scope="module")
def st():
    if not LIGHT.exists():
        pytest.skip("not built")
    s = H.Stage(ROOT / "art/alpenglow")
    K.load_light(s.c, LIGHT)                            # (what the ROM leaves out because nobody sees it is left out here as well)
    return s


def test_the_live_walls_have_no_gap(st):
    a, b = st.c.taped
    bad, n = [], 0
    for p in [*range(a - 108, a, 6), *range(b, b + 240, 6)]:
        for side in (-1, 1):
            slits, holes, hang = Z.count(Z.rock(st, p, side), side, Z.land(st, p))
            n += 1
            if slits or holes > 6 or hang:              # (six: single dots where two edges meet)
                bad.append((p, "left" if side < 0 else "right", slits, holes, hang))
    assert n == 2 * (18 + 40)
    assert not bad, (len(bad), "of", n, "(picture, side, columns one looks through, dots of holes, columns in the air)", bad[:12])


def test_nothing_shows_beside_the_arch(st):
    bad = [(p, q) for p in range(3636, 3830, 4) if (q := Z.beside_the_arch(st, p)) > 4]
    assert not bad, (len(bad), "(picture, dots seen through between the walls and the ridge)", bad[:12])


def test_the_recorded_walls_have_no_gap(st):
    t = T.Tape(st.f)
    bad = [(t.a + k, *q) for k in range(t.n) if (q := Z.recorded(t.shown(k)[0][1:125] > 0))[0] or q[1] > 40]
    assert not bad, (len(bad), "(picture, openings too many, dots of sky under rock)", bad[:12])


def test_the_counter_sees_a_gap():
    """It says so when there is one: a wall with a slit, one that stands off the screen's edge, one with a hole."""
    land = np.full(256, 60.)
    wall = np.zeros((100, 256), bool)
    wall[20:90, :80] = True
    assert Z.count(wall, -1, land) == (0, 0, 0)
    for cut, want in (((slice(None), slice(40, 44)), (4, 0, 0)), ((slice(None), slice(0, 9)), (9, 0, 0)), ((slice(40, 50), slice(30, 32)), (0, 20, 0)), ((slice(45, None), slice(None)), (0, 0, 80))):
        w = wall.copy()
        w[cut] = False
        assert Z.count(w, -1, land) == want


def test_the_plane_never_slides_back(st):
    """From the first picture to well after it has left the ground: on the strip it only goes forward, on the screen only up."""
    f = st.f
    lift = int(np.argmax(f.over > 0))
    y = []
    for p in range(f.picture(8.5)):
        o = S.view(st.c.plane(p)[2:], (*st.cam(p)[:3], st.cam(p)[3]), 2800)[0]
        S.LEAN[:] = S.leaning(f.lean[p])
        y.append(S.project(o.u, o.h, o.d, round(f.nose[p]))[1])
    y = np.array(y, float)
    back = y - np.minimum.accumulate(y)
    assert np.diff(f.s[:len(y)]).min() >= 0
    assert 200 < lift < len(y)
    assert back[:lift + 1].max() == 0, ("back on the screen before it is off the ground", int(back[:lift + 1].argmax()))
    assert back.max() <= 1, (back.max(), int(back.argmax()))      # (one line, once: the horizon goes by whole lines)
