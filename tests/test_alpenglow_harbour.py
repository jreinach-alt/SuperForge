"""ALPENGLOW's harbour: the sun's light on sky and water goes as the lighthouse takes over, and its flash on the plane is a light
that runs along the wing, not a change of the plane's colour. By the rehearsal's pictures, which test_alpenglow.py compares with the console's."""
import sys
from pathlib import Path

import pytest

from film_probe import np  # (first: the emulator's core before numpy)

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools/alpenglow")]

import cast as K  # noqa: E402
import rehearse as H  # noqa: E402
import scene_ref as S  # noqa: E402

LIGHT = ROOT / "build/ag/gen/light.npz"


@pytest.fixture(scope="module")
def st():
    if not LIGHT.exists():
        pytest.skip("not built")
    s = H.Stage(ROOT / "art/alpenglow", True)
    K.load_light(s.c, LIGHT)
    return s


def column(st, p):
    """The dots of the sun's column, by itself: above the land's first line (on the sky's bands), and on the water."""
    f = st.f
    S.BARS[:], S.LEAN[:], S.PATH[:] = (5 + f.bars[p], 186 - f.bars[p]), S.leaning(f.lean[p]), st.c.path(p)
    pix = np.zeros((S.H, S.W), np.uint8)
    S.path(pix, np.zeros((S.CH, S.CW), bool), round(f.nose[p]), {})
    seam = S.SEAM + round(f.nose[p]) - S.TOP_BAR + 1
    return int((pix[:seam] > 0).sum()), int((pix[seam:] > 0).sum())


def test_the_suns_light_goes_as_the_lighthouse_comes(st):
    f = st.f
    dock, sweep, coast = f.picture(21.6), min(st.c.light_plan), f.picture(28.4)
    q = np.array([column(st, p) for p in range(dock - 24, coast + 60)], float)
    q = np.stack([np.convolve(v, np.ones(24) / 24, "valid") for v in q.T], 1)      # (it shimmers: a mean over 24 pictures, those behind p - 24)
    at = lambda p: q[p - dock]      # noqa: E731
    print(f"\nHARBOUR: dots of sunlight on the sky's bands and on the water: at the pier {at(dock).round()}, at the first sweep {at(sweep).round()}, over the coast {at(coast + 24).round()}")
    assert (at(dock) > 100).all()
    assert (at(sweep) < .3 * at(dock)).all() and (at(sweep) > 0).all(), "faint by then, not cut"
    assert not at(coast + 24).any(), "and nothing is left over the coast"
    step = np.abs(np.diff(q, axis=0)).max(0) / at(dock)
    assert (step < .05).all(), ("it goes in a jump", step)


def test_the_flash_runs_along_the_wing_and_the_plane_stays_red(st):
    c, f = st.c, st.f
    m = f.picture(f.meets)
    ps = [p for p in range(m - 30, m + 30) if c.flare(p)]
    assert 12 <= len(ps) <= 24 and ps == list(range(ps[0], ps[-1] + 1)) and ps[0] < m < ps[-1]
    x = [c.flare(p)[0][1].x / 4 - c.plane(p)[2].x / 4 for p in ps]
    assert (np.diff(x) > 0).all() and x[0] < -8 and x[-1] > 8, "from the left tip to the right one"
    heads = [f.picture(at) for at, e in f.effects if e == "glint"]
    assert len(heads) == 1 and ps[0] <= heads[0] <= m, "its sound"
    for p in (ps[0] - 4, *ps, ps[-1] + 4):
        im = st.picture(p)[0].astype(int)
        r = c.plane(p)[2]
        S.LEAN[:] = S.leaning(f.lean[p])
        X, Y = S.project(r.x, r.h, r.y, round(f.nose[p]))
        q = im[Y + 15 - 14:Y + 15 + 14, X - 20:X + 20].reshape(-1, 3)
        white, red, pink = (q.min(1) > 200).sum(), ((q[:, 0] > 150) & (q[:, 1] < 110) & (q[:, 2] < 90)).sum(), ((q[:, 0] > 200) & (q[:, 1] < 170) & (q[:, 2] > 170)).sum()
        assert pink == 0, (p, pink, "dots of the plane are pink")
        assert red > 25, (p, red, "the plane is not red")
        assert white > 12 if ps[2] <= p <= ps[-3] else white < 60 and (p in ps or white == 0), (p, white)
