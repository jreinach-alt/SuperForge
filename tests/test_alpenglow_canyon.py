"""ALPENGLOW's recorded canyon and the changes into it and out of it: EVERY display frame, 60 a second.

A picture stands for two display frames, and a console showed one wrong one at every step of the hour (a
palette's parts went up over the recording's own colours, between two pictures). A test that looks once a picture, right
after it came up, cannot see that. So: all 256 colours in CGRAM and the whole screen, in each frame."""
import pytest

from film_probe import BUILD, CG, Machine, Probe, ROOT, np

import cast as K
import rehearse as H
import tape as TAPE
from PIL import Image

BEFORE, BEHIND = 24, 64                              # pictures looked at on either side: a step of the hour lies in both
STEP = 40


def words(raw):
    w = np.frombuffer(raw, "<u2").astype(int)
    return np.stack([w & 31, w >> 5 & 31, w >> 10 & 31], -1)


@pytest.fixture(scope="module")
def frames(tmp_path_factory):
    """[(picture on screen, CGRAM (256, 3), screen (224, 256, 3))], a display frame each."""
    a = Probe()
    st = H.Stage(ROOT / "art/alpenglow", True)
    K.load_light(st.c, BUILD / "ag/gen/light.npz")
    t = TAPE.Tape(a.f)
    shot = tmp_path_factory.mktemp("canyon") / "f.png"
    a.begin()
    a.go_to(t.a - BEFORE)
    out = []
    while (p := a.u16("US_SHOWN")) < t.b + BEHIND:
        cg, n = words(a.m.read_bytes(CG, 0, 512)), a.m.ppu_frame_count()
        a.m.take_screenshot(str(shot))                   # (it holds the frame that was current, and spends one: no `advance` beside it)
        assert a.m.ppu_frame_count() == n + 1
        im = np.asarray(Image.open(shot).convert("RGB"))
        assert im.shape[1] == 256, (p, "a line in high resolution")
        out.append((p, cg, im[(im.shape[0] - 224) // 2:][:224].copy()))
    yield a, st, t, out
    Machine.close_current()


def test_every_picture_stands_two_frames(frames):
    a, st, t, out = frames
    p, n = np.unique([q[0] for q in out[2:-2]], return_counts=True)
    print(f"\nALPENGLOW: {len(out)} display frames of {len(p)} pictures looked at")
    assert (np.diff(p) == 1).all() and (n[1:-1] == 2).all(), [(int(x), int(y)) for x, y in zip(p[1:-1], n[1:-1]) if y != 2][:8]


def test_a_recorded_picture_has_its_own_colours_in_every_frame(frames):
    """CGRAM 32-95 as the recording says, 96-127 as the far peaks burn then. (In a picture's second frame the next one's may
    be in already: they go up in the dark, under the lower bar. The test below says that nobody sees them.)"""
    a, st, t, out = frames
    own = lambda k: np.concatenate([t.shown(k)[1], np.asarray(t.inks(k)).astype(int) >> 3])      # noqa: E731
    seen, bad = 0, []
    for i, (p, cg, _) in enumerate(out):
        if t.a <= p < t.b:
            have, k = cg[32:128], p - t.a
            off = (have != own(k)).any(1)
            if out[i - 1][0] == p and k + 1 < t.n:
                off &= (have != own(k + 1)).any(1)
            seen += 1
            if off.any() and (k + 1 < t.n or out[i - 1][0] != p):      # (behind the last one the floor's come back)
                bad.append((p, i, int(off.sum()), 32 + int(off.argmax())))
    assert seen >= 2 * t.n - 1
    assert not bad, (len(bad), "frames with somebody else's colours", bad[:12])


def test_no_frame_differs_from_its_picture(frames):
    """The second frame of each picture is the first one again (but for a step's small move of the live colours), and
    every recorded one, whole, is the one that was rehearsed."""
    a, st, t, out = frames
    twice, wrong = [], []
    for i in range(1, len(out)):
        (p0, _, x), (p, _, y) = out[i - 1], out[i]
        if p0 == p:
            d = np.abs(x.astype(int) - y).max(2)
            if (d > (9 if t.a <= p < t.b else 24)).any():       # (nine: one shade of 32, the plane's own step of the hour)
                twice.append((p, int((d > 0).sum()), int(d.max())))
        elif t.a <= p < t.b:
            off = np.abs(y.astype(int) - st.picture(p)[0]).max(2) > 12
            if off[21:201].sum() > 8:
                wrong.append((p, int(off[21:201].sum())))
    assert not twice, (len(twice), "pictures change while they stand", twice[:12])
    assert not wrong, (len(wrong), wrong[:12])
