"""ALPENGLOW's harbour: the sun's column thins out over the water toward us, to single dots, and draws back into the sky's bands before the
lighthouse takes over; and the lighthouse's flash on the plane is a light that runs along the wing, not a change of the plane's colour. By the rehearsal's pictures, which test_alpenglow.py compares with the console's."""
import json
import sys
import zlib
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
    """The dots of the sun's column in picture p, by itself."""
    f = st.f
    S.BARS[:], S.LEAN[:], S.PATH[:] = (5 + f.bars[p], 186 - f.bars[p]), S.leaning(f.lean[p]), st.c.path(p)
    pix = np.zeros((S.H, S.W), np.uint8)
    S.path(pix, np.zeros((S.CH, S.CW), bool), round(f.nose[p]), {})
    return pix


def horizon(st, p):
    """The canvas's line of it, where the sun stands over it."""
    return S.EYE + round(st.f.nose[p]) - S.TOP_BAR - S.fm(st.c.path(p)[1] - 128, S.leaning(st.f.lean[p])[0])


def test_the_column_in_the_sky_is_the_old_one(st):
    """Dot for dot the film's of 3b774ec8: all of it until the sea opens, and its first 16 lines in every picture."""
    ref, n = {int(p): v for p, v in json.loads((ROOT / "tests/fixtures/alpenglow_column.json").read_text())["pictures"].items()}, 0
    for p, (whole, top) in ref.items():
        pix = column(st, p)
        if p < st.f.picture(18):
            assert zlib.crc32(pix.tobytes()) == whole, p
            n += 1
        pix[max(0, horizon(st, p) + 16):] = 0
        assert zlib.crc32(pix.tobytes()) == top, (p, "the part in the sky is another one")
    assert n > 20


def test_the_column_draws_back_from_the_water_and_stays_away(st):
    f = st.f
    dock, sweep = f.picture(21.5), min(st.c.light_plan)
    ps = [p for p in range(f.picture(18.6), f.picture(33)) if st.c.path(p)[1] > 24]      # (then the sun is out of view, to the left)
    assert ps[-1] > f.picture(29)
    ends = np.array([st.c.ends(p)[0] for p in ps])
    for p, e in zip(ps, ends):
        on = np.flatnonzero((column(st, p) > 0).any(1))
        assert len(on) and on.max() + 1 - horizon(st, p) <= e, p
    d, at = np.diff(ends), ps.index(dock)
    assert np.abs(d).max() <= 2, "its end moves two lines a picture at most"
    assert (d[at:] <= 0).all() and 120 <= ends[at] >= ends[at:].max() and ends.max() <= ends[at] + 10 and (ends[ps.index(sweep):] == 16).all()
    print(f"\nHARBOUR: the column ends at most {ends.max()} lines under the horizon (picture {ps[int(ends.argmax())]}), {ends[at]} at the pier, 16 from picture {ps[int((ends == 16).argmax())]} on; the first sweep is {sweep}")


def test_the_column_thins_out_to_single_dots(st):
    """Over the water: line by line, wide where it leaves the sky's foot, then ever narrower; no wide bar in the nearer half, single dots
    at the end, never two lines on each other, and gaps of a line or two."""
    f, seen, gaps, thin = st.f, 0, [], []
    for p in range(f.picture(19.5), f.picture(23.5)):
        end, top = st.c.ends(p)[0], horizon(st, p)
        w = (column(st, p)[top + 16:top + end] > 0).sum(1)       # dots a line, from 16 lines under the horizon on
        n = len(w)
        assert n > 30
        assert not ((w[17:-1] > 0) & (w[18:] > 0)).any(), (p, "a bar two lines high")
        assert w[n // 2:].max() <= 6 and w[n * 3 // 4:].max() <= 2 and w[-n // 6:].max() <= 1, (p, end, w.tolist())
        third = [w[k * n // 3:(k + 1) * n // 3] for k in range(3)]
        thin.append([q[q > 0].mean() if (q > 0).any() else 0 for q in third])
        on = np.flatnonzero(w[17:])
        gaps += (np.diff(on) - 1).tolist()
        seen += len(on)
    thin = np.mean(thin, 0)
    print(f"\nHARBOUR: dots a bar in the thirds of the water toward us: {thin.round(1)}; empty lines between two bars: {np.bincount(gaps)[:9]}")
    assert thin[0] > 1.7 * thin[1] > 3 * thin[2] and thin[2] < 1.2
    assert np.median(gaps) <= 2 and np.mean(np.array(gaps) <= 2) > .7


def test_the_light_does_not_cover_the_column(st):
    """While the lighthouse is lit its bars stand before its beam, and are gold, not white."""
    for p in range(min(st.c.light_plan), 1750, 4):
        pix = column(st, p)
        on = np.argwhere(pix > 0)
        tiles, ents, _ = st.solids(p)
        im, bare = (st.picture(p, bare=b)[0].astype(int) for b in (False, True))
        y, x = on[:, 0] + S.TOP_BAR - 1, on[:, 1]
        assert (st.pix[on[:, 0], on[:, 1]] == pix[pix > 0]).all(), (p, "something covers the sun's bars")
        q = im[y, x]
        assert (q[:, 0] > 200).all() and (q[:, 2] < 190).all() and (np.abs(q - bare[y, x]).max(1) > 20).mean() > .85, p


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
