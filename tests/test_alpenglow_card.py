"""alpenglow's page of text, which is there only when there is no film: a chip that does not answer or stops, and
a multitap (THE POWER RULE). Read as a person would, from the screen: each cell is looked up in the font. In the
film of 9985da59 the words stood right in the tilemap and showed other tiles; nothing had looked."""
import sys

import pytest

from film_probe import BUILD, Machine, Probe, ROOT, W, np

sys.path.insert(0, str(ROOT / "vendor"))
import mesen_runner as mr  # noqa: E402

from build import font  # noqa: E402  (tools/alpenglow: the very letters the ROM carries)


def read(machine, path):
    """The screen's words, row by row: 8 x 8 letters, and 16 x 16 ones (they stand on two rows)."""
    from PIL import Image
    machine.take_screenshot(str(path))
    im = np.asarray(Image.open(path).convert("RGB")).astype(int)
    im = im[(im.shape[0] - 224) // 2:][:224]
    lit = im.max(2) > 130                                   # ink; the big letters' shadow is dark
    t = font()
    small = t[:96].reshape(96, 8, 8) == 1
    big = t[96:].reshape(96, 2, 2, 8, 8).swapaxes(2, 3).reshape(96, 16, 16)
    big = (big > 0) & (big < 8)
    out = []
    for size, face in ((8, small), (16, big)):
        for y in range(0, 225 - size, 8):
            word = ""
            for x in range(0, 256, 8) if size == 8 else range(0, 256 - 15, 8):
                cell = lit[y:y + size, x:x + size]
                hit = np.nonzero((face == cell).all((1, 2)))[0]
                word += chr(32 + hit[0]) if len(hit) else "?"
            if size == 16:                                  # its letters are two cells wide: one of the two halves is in step
                word = max(word[::2], word[1::2], key=lambda w: len(w) - 9 * w.count("?") - w.count(" "))
            out.append(word.strip())
    return out


@pytest.fixture
def shot(tmp_path):
    yield tmp_path / "card.png"
    Machine.close_current()


def test_a_chip_that_stops(shot):
    a = Probe()
    a.begin()
    a.m.advance(120)
    a.m.write_bytes(W, a.sym["ES_FS_CTL"] + 22, b"\x01\x00")          # FS_ERR, as fs_wait leaves it
    a.m.advance(60)
    page = read(a.m, shot)
    assert "No answer" in page and "The SuperFX chip stopped." in page, page


def test_a_chip_that_never_answered(shot):
    a = Probe()
    a.m.advance(60)
    a.m.write_bytes(W, a.sym["ES_FS_CTL"] + 22, b"\x01\x00\x00\x00")  # ... and no picture shown yet
    a.m.advance(60)
    page = read(a.m, shot)
    assert "No answer" in page and "The SuperFX chip in the" in page and "cartridge did not reply." in page, page
    a.m.advance(4, pad1=dict(start=True))                             # Start tries again
    a.m.advance(120)
    assert a.u16("US_CARD") == 0 and a.u16("ES_FS_CTL", 24) > 0


def test_a_multitap(shot):
    a = Probe(port2=mr.PORT2_MULTITAP)
    a.m.advance(240)
    page = read(a.m, shot)
    assert "Multitap" in page and "Please unplug the multitap," in page and "then switch off and on again." in page, page
    assert a.u16("ES_FS_CTL", 24) == 0
