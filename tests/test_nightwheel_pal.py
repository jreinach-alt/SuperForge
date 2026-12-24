"""test_nightwheel_pal.py — the show on a 50 Hz console, a whole round and into the next.

A PAL console draws five frames where an NTSC one draws six, and the show takes a sixth
step in every five frames to keep its time. Until 2026-12-24 the check for a stopped
SA-1 subtracted a count of frames from a count of steps, and told a PAL player THE SECOND
CHIP STOPPED from 15 seconds on. The picture tests leave every letter out, and the PAL
test ended before it came. So here the words are read off the sprites, for a whole round.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "build" / "nightwheel.sfc"
PROBE = ROOT / "tests" / "nightwheel_round_probe.py"
SAYS = {"IT HAULS UP THE MOON", "THE MOON IS UP", "GOOD NIGHT"}     # all it says when all is well


def start(rom, region, *args):
    assert Path(rom).exists(), f"{rom} is not built — run `make nightwheel` first"
    return subprocess.Popen([sys.executable, str(PROBE), str(rom), *map(str, args)], text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, SF_REGION=region))


def result(p):
    out, err = p.communicate(timeout=2400)
    line = next((x for x in out.splitlines() if x.startswith("NWROUND ")), None)
    assert line, out[-400:] + err[-800:]
    return json.loads(line[8:])


@pytest.fixture(scope="module")
def rounds():
    both = {r: start(ROM, r, 24) for r in ("ntsc", "pal")}
    return {r: result(p) for r, p in both.items()}


def test_every_step_of_the_round_comes_at_the_same_second(rounds):
    n, p = rounds["ntsc"]["steps"], rounds["pal"]["steps"]
    assert [s for s, _ in n] == [s for s, _ in p] == [*range(12), 0, 1, 2]
    apart = max(abs(a[1] - b[1]) for a, b in zip(n, p))
    assert apart < 0.4, f"{apart:.2f} s apart: {list(zip(n, p))}"


@pytest.mark.parametrize("region", ["ntsc", "pal"])
def test_it_says_what_it_should_and_no_more(rounds, region):
    r = rounds[region]
    assert set(r["words"]) == SAYS, r["words"]
    begun = [t for s, t in r["steps"] if s == 11][0]
    for text in ("THE MOON IS UP", "GOOD NIGHT"):
        assert abs(r["words"][text][0] - begun) < 0.2 and r["words"][text][1] - begun > 4.5
    assert r["title"][0] < 1 and r["title2"], "the title opens both rounds"


@pytest.mark.parametrize("region", ["ntsc", "pal"])
def test_every_picture_is_right_and_in_time(rounds, region):
    r = rounds[region]
    assert r["frames"] > 180 and r["wrong"] == [], r["wrong"][:8]
    assert r["late"] == r["again"] == 0 and r["pictures"] > (2000 if region == "pal" else 2400)
    assert r["used"] < (624 if region == "pal" else 524) * 0.8
    assert r["ends"][0] <= (311 if region == "pal" else 261) and r["ends"][1] <= 12


def test_the_music_goes_with_the_picture(rounds):
    """the pitches the sound chip plays, four times a second: the same at the same second
    on both, all through a round whose steps come at the same second too"""
    a, b = rounds["ntsc"]["music"], rounds["pal"]["music"]
    n = min(len(a), len(b)) - 2
    assert n > 340
    for v in range(6):                      # (6 and 7 are the sounds')
        same = sum(a[i][v] in (b[i - 1][v], b[i][v], b[i + 1][v]) for i in range(8, n))
        assert same >= 0.97 * (n - 8), f"voice {v}: {same} of {n - 8}"
    assert len({row[1] for row in a}) > 5, "the voice that carries the harmony moves"


@pytest.mark.parametrize("region", ["ntsc", "pal"])
def test_a_chip_that_stops_is_still_reported(tmp_path, region):
    """`bra *` planted where the SA-1 draws: three to five seconds later the screen says
    so, and goes on saying it"""
    rom = bytearray(ROM.read_bytes())
    draw = bytes.fromhex("0ba900005ba90000ae0c35")      # nw_job_draw: phd, D = 0, the buffer
    assert rom.count(draw) == 1
    at = rom.find(draw)
    rom[at:at + 2] = b"\x80\xFE"
    (tmp_path / "stopped.sfc").write_bytes(rom)
    r = result(start(tmp_path / "stopped.sfc", region, 100000, 14))
    said = {k: v for k, v in r["words"].items() if k not in SAYS}
    assert set(said) == {"THE SECOND CHIP STOPPED", "TURN THE CONSOLE OFF AND ON"}, r["words"]
    for first, last in said.values():
        assert 2.5 < first < 5.5 and last > 13.5, said
