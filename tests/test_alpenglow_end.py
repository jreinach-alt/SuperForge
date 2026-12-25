"""ALPENGLOW's last picture and Start, in the film as it ships and in the console's build: it has to begin again, and
somebody who pressed has to SEE something within half a second. (The film of e593df78 faded out and stayed black: "looks
like a lockup".)"""
import pytest

from film_probe import BUILD, Machine, Probe, np  # (first: the emulator's core before numpy)

from PIL import Image


@pytest.fixture(params=["alpenglow", "alpenglow_console"])
def ended(request, tmp_path):
    rom = BUILD / f"{request.param}.sfc"
    if not rom.exists():
        pytest.skip(f"{rom.name} is not built")
    a = Probe(rom=rom)
    a.begin()
    last = a.f.n - 1
    while (p := a.u16("US_SHOWN")) < last:
        a.m.advance(min(60, max(1, 2 * (last - p))))
    a.m.advance(400)                                    # it stands there; in the console's build the words have come up
    assert a.u16("US_SHOWN") == last

    def light():
        a.m.take_screenshot(str(tmp_path / "e.png"))
        return float(np.asarray(Image.open(tmp_path / "e.png").convert("L")).mean())
    yield a, light
    Machine.close_current()


def test_start_begins_the_film_again(ended):
    a, light = ended
    before = light()
    a.m.advance(3, pad1=dict(start=True))
    seen = next((k for k in range(27) if light() < .8 * before), None)
    assert seen is not None, "half a second after Start the screen is the same"
    dark = lit = 0
    for k in range(300):
        v = light()
        dark += v < 1
        if a.u16("US_TITLE") and v > .5 * before:
            lit = k
            break
    print(f"\nSTART at the end: it dims after {seen + 3} frames; {dark} frames dark; the title is there after {seen + lit + 4}")
    assert lit, "the title does not come back"
    assert dark <= 60, (dark, "frames of black: that reads as a lockup")
    a.m.advance(120)
    assert a.u16("US_HOLD") == 1 and a.u16("US_CARD") == 0
    a.m.advance(4, pad1=dict(start=True))
    a.m.advance(120)
    assert 20 < a.u16("US_SHOWN") < 100, "and Start does not begin the film a second time"
