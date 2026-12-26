"""tools/frame_scan.py: a clean game scans clean, and one slowed frame is found.

runtime: ~15 s (two runs of game/breaker). Reads the game's own round counter in
work RAM. The slow frame is real: extra work put into the running ROM at a known
frame, so that the main loop misses a VBlank.
"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "vendor")]
import frame_scan as FS  # noqa: E402
from nmi_overrun_probe import NmiOverrunProbe  # noqa: E402

PADS = FS.pads("60 start, 64 -, 200 a, 204 left")


@pytest.fixture(scope="module")
def game():
    subprocess.run(["make", "breaker"], cwd=ROOT, check=True, capture_output=True)
    return ROOT / "build" / "breaker.sfc", FS.address("US_BLINK", ROOT / "build" / "bk" / "symbol_map.json")


def test_a_game_that_keeps_up_scans_clean(game):
    r = FS.scan(game[0], game[1], 400, PADS)
    assert r["judged"] > 250 and r["missed"] == [], r


def test_a_slowed_frame_is_found(game):
    probe = {}

    def slow(m, i):
        if i == 250:
            probe["p"] = NmiOverrunProbe(m)
            probe["p"].install()
        elif i == 300:
            probe["p"].set_tail(0x3000)
        elif i == 301:
            probe["p"].set_tail(0)

    r = FS.scan(game[0], game[1], 400, PADS, each=slow)
    assert len(r["missed"]) == 1 and 300 <= r["missed"][0][0] <= 302, r
