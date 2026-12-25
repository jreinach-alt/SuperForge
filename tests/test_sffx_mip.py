"""tools/sffx/mip.py: the smaller copies of a texture that a later chip will pick from.

runtime: ~20 s - pure Python: no emulator, no ROM build. No chip reads a chain yet, so what
is held here is the layout, the colours, and that today's data stays what it was.
"""
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SUPERFORGE / "tools"), str(SUPERFORGE / "vendor")]
import mesen_runner  # noqa: E402,F401  (before numpy: its loader note; the next module may need the core)
import numpy as np  # noqa: E402
import gen_ironworks_tour as iron  # noqa: E402
from sffx import colour, dl, mip  # noqa: E402


@pytest.fixture(scope="module")
def art():
    t = iron.textures()
    return t, *colour.solve(t, iron.shade)


def test_the_levels_lie_one_behind_the_other(art):
    """Each half as wide and high, down to one texel on the shorter side; offset() finds
    them; level 0 is the texture unchanged, and the whole is a third more."""
    t, texels, _, _, rgb = art
    b = mip.chain(t[1], texels[1], rgb)
    assert len(b) == sum(4 ** i for i in range(8)) and b[:128 * 128] == texels[1].tobytes()
    lv = mip.levels(t[1], texels[1], rgb)
    assert [v.shape for v in lv] == [(128 >> i, 128 >> i) for i in range(8)]
    for i, v in enumerate(lv):
        at = mip.offset(i, (128, 128))
        assert b[at:at + v.size] == v.tobytes()
    flat = mip.levels(t[1][:16], texels[1][:16], rgb)               # 128 x 16
    assert flat[-1].shape == (1, 8) and mip.offset(2, (128, 16)) == 2048 + 512


def test_colours_are_averaged_as_light():
    """Black and white in equal parts is the grey that gives half the light, 188 and not
    128; and the level is made from the source, so the last one is still that grey."""
    grey = np.repeat(np.arange(256)[:, None], 3, 1).astype(float)[1:]
    board = np.kron(np.indices((8, 8)).sum(0) % 2, np.ones((1, 1)))[:, :, None] * np.array([255.0, 255, 255])
    lv = mip.levels(board, np.where(board[:, :, 0] > 0, 255, 1), grey)
    for v in lv[1:]:
        assert set(np.unique(v)) == {188}
    assert mip.stored(mip.linear(np.arange(256.0))) == pytest.approx(np.arange(256), abs=1e-6)


def test_the_maps_textures_keep_their_colour(art):
    """The mean light of each level against the source: under 10 of 441 at the levels these
    maps' distances reach (1 to 3), for every texture."""
    t, texels, _, _, rgb = art
    look = np.vstack([[0, 0, 0], rgb])
    for name, source in t.items():
        want = mip.stored(mip.linear(source).mean((0, 1)))
        for v in mip.levels(source, texels[name], rgb)[1:4]:
            got = mip.stored(mip.linear(look[v]).mean((0, 1)))
            assert np.linalg.norm(got - want) < 10, name


def test_a_hole_stays_a_hole():
    rgb = np.full((4, 4, 3), 200.0)
    mask = np.ones((4, 4), bool)
    mask[:2, :2] = False
    mask[2, 2] = False
    lv = mip.levels((rgb, mask), np.where(mask, 9, 0), np.tile(np.arange(255.0)[:, None], (1, 3)))
    assert lv[1].tolist() == [[0, 201], [201, 201]]                 # 200 is texel 201; no black mixed in


def test_which_level_the_chip_will_take(art):
    """The rule of the handoff: K minus the place of the depth's leading one, in range."""
    assert mip.k(8, 140, 1.0) == 19 and mip.k(8, 140, 1.0, floor=True) == 20 and mip.k(8, 140, 1e-9) == 0
    at = lambda z, k=19: mip.level_at(z, k, 8, (128, 128))
    assert [at(z) for z in (20, 255, 257, 511, 513)] == [0, 0, 1, 1, 2]
    assert at(5000, 0) == 0 and at(1e6) == 7


def test_the_mode_byte_is_asked_for_or_refused():
    assert dl.material(3, (128, 128), 0, 0x123456, mode=19) == dl.cmd(dl.MATERIAL, 3, 0x77, 0x13123456)
    assert dl.material(3, (128, 128), 0, 0x123456) == dl.cmd(dl.MATERIAL, 3, 0x77, 0x123456)
    assert dl.material(3, (1, 1), dl.FLAT, 0x7F000000)
    for bad in (dict(base=0x1000000), dict(base=1, mode=32), dict(flags=dl.FLAT, mode=3)):
        with pytest.raises(ValueError):
            dl.material(3, (128, 128), **bad)


def test_no_material_of_the_games_has_a_mode_byte(art, tmp_path):
    """Every MATERIAL of the maps' set-up list. A later chip reads that byte, once a game
    turns it on; dl.material refuses it everywhere else."""
    iron.build(tmp_path)
    b, inc = (tmp_path / "ironworks_tour.bin").read_bytes(), (tmp_path / "ironworks_tour.inc").read_text()
    at = int(inc.split("HALL_SETUP = ")[1].split()[0]) - dl.DATA_AT
    seen = 0
    while b[at] != dl.END:
        if b[at] == dl.MATERIAL and not int.from_bytes(b[at + 2:at + 4], "little") & dl.FLAT:
            assert b[at + 7] == 0
            seen += 1
        at += 8
    assert seen == 32
