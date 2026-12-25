"""alpenglow: does the plane SEEM to fly where the ground says it goes? The whole film, on what the chip drew.

The first version of this question was asked of the plan (nose against path, bank against turn), and the plan was right
to 2 degrees while a viewer saw the plane slide along the sky: the renderer had been given its yaw and its pitch
with the wrong sign, so that it pointed as far to the left as it flew to the right. So ask the picture."""
import os
import re
import subprocess
import sys

import pytest

from film_probe import BUILD, ROOT, np

import film as F
import plane as PL
import scene_ref as S
from film_flight_probe import allowed

ROM = BUILD / "alpenglow.sfc"


@pytest.fixture(scope="module")
def seen(tmp_path_factory):
    out = tmp_path_factory.mktemp("flight") / "seen.npy"
    r = subprocess.run([sys.executable, str(ROOT / "tests/film_flight_probe.py"), str(ROM), str(out)], capture_output=True, text=True, timeout=3000, env=dict(os.environ))
    assert out.exists(), re.sub(r"\[CPU\] Unini.*\n", "", r.stdout)[-2000:] + r.stderr[-2000:]
    return np.load(out)


def test_the_ground_runs_from_nose_to_tail(seen):
    """Dots a second that the ground under the plane runs ACROSS its body. Before: 18 (rms) at the interchange and 25 in the harbour, up to 44."""
    f = F.Film()
    p, side = seen[:, 0].astype(int), np.abs(seen[:, 6])
    assert len(seen) > 1500 and p.max() > .93 * f.n
    over = side - allowed(f)[p]
    k = int(over.argmax())
    print(f"\nALPENGLOW: sideways {np.sqrt((side ** 2).mean()):.1f} dots a second (rms), most {side.max():.1f}; nearest to what is allowed: picture {p[k]}, {side[k]:.1f}")
    assert over.max() <= 0, [(int(a), round(float(b), 1)) for a, b in zip(p[over > 0], side[over > 0])][:20]


def test_the_horizon_leans_with_the_bank_and_not_after_it():
    """The view may lean a little late, but never begin to lean, or lean farther, while the plane is rolling level:
    between them that looks as if the world slid."""
    f = F.Film()
    lean, bank = np.abs(f.lean), np.abs(f.turn_bank)
    n = round(1.2 * F.FPS)                               # (a turn's beginning reaches the camera so late)
    wrong = [p for p in range(n, f.n) if lean[p] - lean[p - n] > .6 and bank[p] < bank[p - n] - 3]
    assert not wrong, (wrong[0], wrong[-1])


@pytest.mark.parametrize("way", [-30, -12, 0, 12, 30])
@pytest.mark.parametrize("bank", [-28, 0, 28])
def test_the_renderer_is_told_the_attitude_that_is_meant(way, bank):
    """Through scene_ref's own matrix (the chip's): to the right is right, a bank to the right lowers the right wing, up is up."""
    S.LEAN[:] = 0, 0, 0
    a, at = np.radians(way), (0, 140, 104)
    y, p, r = PL.attitude((np.sin(a), 0, np.cos(a)), 14, bank, at)
    m = np.array(S.matrix(S.Obj(PL.PLANE, *at, y, p, r, turn=y * 4))) / 16384
    nose, wing = m[:, 2], m[:, 0]
    assert abs(PL.on_screen(at, nose) - PL.on_screen(at, (np.sin(a), 0, np.cos(a)))) < 3
    assert way == 0 or nose[0] * way > 0
    assert .15 < nose[1] < .32
    assert abs(np.degrees(np.arcsin(wing[1] / np.cos(np.arcsin(nose[1])))) + bank) < 2.5
