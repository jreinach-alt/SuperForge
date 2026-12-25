"""The chip's view and HDMA: there is none, and the screen is blank whenever a transfer runs.

runtime: ~2 min - four child processes, two ROMs built if they are not there.

A version 1 processor can stop when a general DMA ends in the first 2.24 us of an H-blank
while HDMA is in use (SNES Development Manual, Book I, 25.1; docs/01). No emulator shows
it, so this looks at the cause: what is stored to HDMAEN, and when. The transfers of
sffx_view and sffx_cockpit end wherever they end; so HDMAEN has to be 0 in every frame. And
because the letterbox is then the 65816's work (scene_mgr's sm_blank_force, _release), each
transfer outside VBlank has to have the forced blank in front of it, and the screen has to be
back before the picture's first line. And every display frame's screen has to be one whole picture. The declaration's side is in test_blank_bands_claim.py.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
import sffx_core  # noqa: E402

INIDISP, MDMAEN, HDMAEN = 0x2100, 0x420B, 0x420C
VBLANK = range(225, 262)


@pytest.mark.parametrize("rom,first,below", [
    ("warden", 36 + 1, 189),            # sffx_cockpit, a bar of 8: the picture's first line, and
    ("sffx_hall", 40 + 1, 185)])        # sffx_view          the first black one below
def test_no_hdma_and_a_blank_screen_at_every_transfer(rom, first, below):
    subprocess.run(["make", rom], cwd=SUPERFORGE, check=True, capture_output=True)
    r = subprocess.run([sys.executable, "tests/sffx_band_probe.py", f"build/{rom}.sfc", "400"], cwd=SUPERFORGE,
                       capture_output=True, text=True, env=sffx_core.child_env())
    assert r.returncode == 0, r.stderr[-1500:]
    events = json.loads(r.stdout)
    frames = {f for *_, f in events}
    hdmaen = [v for reg, v, *_ in events if reg == HDMAEN]
    assert len(hdmaen) >= len(frames) - 2 > 20 and set(hdmaen) == {0}, "HDMA is switched on in the picture"

    blank, fired, back = False, 0, []
    for reg, value, line, frame in events:
        if reg == INIDISP:
            was, blank = blank, value >= 0x80
            if blank or line not in VBLANK:
                assert not first <= line < below, f"the screen is switched on line {line}, in the picture"
            if was and not blank and line < below:
                back.append(line)
        elif reg == MDMAEN and line not in VBLANK:
            assert blank, f"a transfer on line {line} of a lit screen"
            fired += 1
    print(f"\n{rom}: {fired} transfers outside VBlank in {len(frames)} frames, the screen back on line "
          f"{min(back)} to {max(back)} of {first}")
    assert fired > 40 and len(back) > 20


@pytest.mark.parametrize("rom,args", [("warden", ("build/ward", 256, 248, 36)), ("sffx_hall", ("build/sfxh", 344, 160, 40))])
def test_every_screen_is_one_whole_picture(rom, args):
    """Both display frames of a picture, turning and running: never a band of the next one, no line
    late, none dim. Off the screen; the upload's other checks look at video memory."""
    subprocess.run(["make", rom], cwd=SUPERFORGE, check=True, capture_output=True)
    r = subprocess.run([sys.executable, "tests/sffx_screen_probe.py", f"build/{rom}.sfc", *map(str, args), "360"], cwd=SUPERFORGE,
                       capture_output=True, text=True, env=sffx_core.child_env())
    assert r.returncode == 0, r.stderr[-1500:]
    got = json.loads(r.stdout)
    frames = got["frames"]
    print(f"\n{rom}: {len(frames)} screens, {got['pictures']} pictures")
    assert len(frames) > 280 and got["pictures"] > 140
    assert -1 not in frames, [i for i, k in enumerate(frames) if k < 0][:10]
    assert all(0 <= b - a <= 1 for a, b in zip(frames, frames[1:])), "a picture was left out, or came again"
