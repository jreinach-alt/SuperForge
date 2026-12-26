"""nightwheel — a great wheel and its pinion, turned and scaled live by the SA-1
(docs/notes/nightwheel.md), verified from the SCREEN.

  * THE PICTURE   consecutive screenshots while the wheel comes forward, docks
                  and runs: every pixel of the wheel and of the pinion has the
                  colour an independent floating-point rotation of the source
                  art gives it, or that of the texel beside it
                  (tests/nightwheel_reference.py). No frame may match only in
                  part, so this is the tearing test too
  * LIVE          no stored frames: every picture's angle and size come from
                  the running show, and more distinct ones pass than the ROM
                  could hold as pictures
  * THE RATE      a new picture every second display frame, read off the flips
  * THE WINDOWS   the forced-blank transfers end before the picture's first
                  line, and no conversion or SA-1 call ever timed out

BUILD FIRST: `make nightwheel` (AGENTS.md).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tests"))
import machine as M  # noqa: E402
from mesen_runner import MemoryType as T  # noqa: E402
# AFTER the core: numpy's libraries loaded first make the core's own load
# segfault (mesen_runner._eager_preload_mesen_core)
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

ROM = SUPERFORGE / "build" / "nightwheel.sfc"
# first frame, frames: asleep; the wheel coming; its jolt as it docks; at speed with the pinion and
# sparks; the climb, with the wheel sinking away; bare wall, where the scenes change
# over; the roof coming; the moon rising; hanging; the way down, twice; the wheel
# going back; the next round's title
WINDOWS = [(60, 4), (600, 8), (768, 16), (1000, 12), (1500, 10), (1630, 24), (1780, 10),
           (2300, 8), (3250, 6), (3760, 10), (4090, 10), (4380, 6),
           (5310, 4)]
STRAINED = [(600, 16), (1500, 40), (1640, 30), (2100, 20)]
u16 = lambda b, o: int.from_bytes(b[o:o + 2], "little")  # noqa: E731


STRAIN = SUPERFORGE / "build" / "nightwheel_strain.sfc"


def film(tmp_path_factory, rom, windows):
    if not rom.exists():
        pytest.fail(f"{rom} is not built — run `make nightwheel` first")
    import nightwheel_reference as C
    out, sym, recs, shots = tmp_path_factory.mktemp("nightwheel"), C.symbols(), {}, {}
    m = M.Machine(str(rom))
    m.advance(1)
    first = m.ppu_frame_count()
    want = {f for a, n in windows for f in range(a, a + n)}
    for f in range(1, windows[-1][0] + windows[-1][1] + 2):
        assert m.ppu_frame_count() == first + f - 1
        recs[f] = C.record(m, sym, T)
        if f in want:                   # the capture itself spends the frame
            p = m.take_screenshot(str(out / f"{f}.png"))
            shots[f] = np.asarray(Image.open(p).convert("RGB")).astype(int)
        else:
            m.advance(1)
    m.close()
    return recs, shots


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return film(tmp_path_factory, ROM, WINDOWS)


@pytest.fixture(scope="module")
def strained(tmp_path_factory):
    return film(tmp_path_factory, STRAIN, STRAINED)


def _jobs(recs):
    return {u16(r["mbox"], 4): r["job"] for r in recs.values()}


def test_every_frame_is_one_whole_exact_picture(run):
    assert whole_pictures(*run) >= 10


def test_a_slow_chip_shows_late_pictures_never_wrong_ones(strained):
    """the strained build: drawing takes up to twice as long, bands open late,
    VBlanks go missing — every frame must still be one whole picture. One allowance: a band
    that comes late just as the climb waits for a tower row leaves the camera where it was
    with the sprites already moved, so the pinion may stand off the tower for that frame"""
    recs, _ = strained
    whole_pictures(*strained, slips=2)
    d = recs[max(recs)]["diag"]
    assert u16(d, 16) > 20 and u16(d, 18) >= 4, "the strain did not bite"
    assert u16(d, 20) > 10, "no half picture was ever sent again"


def whole_pictures(recs, shots, slips=0):
    import nightwheel_reference as C
    ref, jobs, seen, pinions = C.Reference(), _jobs(recs), [], 0
    for f, shot in shots.items():
        bad, s, p, k = ref.best(shot, jobs, recs, f)
        if bad and not s[0] and slips and u16(recs[f]["diag"], 20) > u16(recs[f - 1]["diag"], 20):
            slips -= 1                      # whole, and where the camera is about to be
            bad = ref.pinion(shot, jobs[k], {**recs[f], "cam": recs[f + 1]["cam"]},
                             [recs[i]["oam"] for i in (f - 1, f, f + 1)])[0]
        assert bad == 0, (f"frame {f} (camera {recs[f]['cam']}): {s[0]} of {s[3]} pixels of the "
                          f"picture and {p[0]} of {p[2]} of the pinion fit nothing near them")
        # most live pixels are the exact texel, not its neighbour: about 0.8 at full size,
        # 0.62 at the worst angles of the small wheel (a wrong angle fails `bad` first)
        assert s[2] == 0 or s[1] > 0.55 * s[2], (f, s)
        pinions += p[2] > 0
        if s[2] or p[2]:                    # on bare wall every picture fits: no telling which
            seen.append(k)
    assert seen == sorted(seen), "an older picture came back"
    return pinions


def test_the_parts_are_drawn_not_stored(run):
    """each picture's angle and scale are its own; as stored pictures the ones
    this short run shows would already overflow the ROM four times"""
    recs, _ = run
    poses = {(j[2:8], j[14:16]) for j in _jobs(recs).values()}
    assert len(poses) * 346 * 32 > ROM.stat().st_size * 4


def test_the_turn_is_smooth(run):
    """at a steady speed each picture is as far round as the last: the exact
    pictures above say nothing about WHICH angles were asked for"""
    recs, _ = run
    a = [u16(recs[f]["job"], 2) for f in range(1300, 1360, 2)]
    steps = [(q - p) % 1024 for p, q in zip(a, a[1:])]
    assert max(steps) - min(steps) <= 1 and min(steps) >= 1, steps


def test_a_new_picture_every_second_frame(run):
    recs, _ = run
    a, b = 60, 1600             # (the scenes' change-over is a planned pause)
    flips = u16(recs[b]["diag"], 6) - u16(recs[a]["diag"], 6)
    assert flips * 2 == b - a, f"{flips} pictures in {b - a} frames"


def test_the_title_opens_every_round(run):
    """the letters on the screen, a round apart: the same, and there"""
    _, shots = run
    box = np.s_[96:142, 20:236]             # the title's two lines, over the dark hall
    first, again = shots[62][box].max(-1) > 140, shots[5312][box].max(-1) > 140
    assert first.sum() > 1000, "no title on the screen"
    assert (first == again).all(), f"{(first != again).sum()} pixels of the title differ in round two"


def test_every_control(tmp_path):
    """the pad from power-on: read off the pictures the SA-1 was asked for, the
    camera and the speed — never off the show's own targets"""
    import nightwheel_reference as C
    sym, m = C.symbols(), M.Machine(str(ROM))
    m.advance(100)

    def hold(frames, *keys):
        m.advance(frames, pad1={k: True for k in keys} or None)
        return C.record(m, sym, T)

    def size(r):
        half = u16(r["job"], 10) in (64 * 257, 192 * 256 + 64)
        return 256 / u16(r["job"], 6) / (2 if half else 1)
    r = hold(420, "up")
    assert size(r) == 1.0 and r["cam"] >= 440, "up brings the wheel to its dock"
    r = hold(60, "right")
    assert r["om"] > 0, "right drives it"
    r = hold(560, "up")
    assert r["cam"] == 0 and r["place"] == 1, "up again climbs to the roof"
    low = hold(60, "right")
    high = hold(420, "right")
    assert u16(high["job"], 24) == 1 and size(high) > size(low), "right hauls the moon up"
    r = hold(500, "left")
    assert r["om"] < 0 and size(r) < size(high), "left lets it down again"
    m.advance(1)
    r = hold(8, "a")
    speed = abs(r["om"])
    assert abs(hold(60)["om"]) < speed, "A brakes"
    r = hold(620, "down")
    assert r["cam"] == 464 and r["place"] == 0, "down goes back to the hall"
    r = hold(200, "down")
    assert size(r) < 0.8, "and then sends the wheel into its bore"
    m.close()


@pytest.mark.parametrize("rom,wrong", [
    ("nightwheel_diag", [0, 0, 0, 0, 0, 0]),
    # way 4 is sent from one tile back after its 7th, in each of its five pieces
    ("nightwheel_diag_slip", [0, 0, 0, 8 * (416 - 5 * 7), 0, 0]),
    # the console's board: 13 bits of a bank-0 address, so tiles 256-415 are others
    ("nightwheel_diag_core", [8 * 160] * 3 + [0, 0, 0])])
def test_the_console_check_counts_what_is_wrong(rom, wrong):
    """the results page as the screen's own map spells it: nothing wrong, a tile
    slipped on purpose, and the fault the console showed"""
    path = SUPERFORGE / "build" / f"{rom}.sfc"
    assert path.exists(), f"{path} is not built — run `make nightwheel_diag` first"
    glyph = {b: chr(32 + i) for i, b in enumerate((SUPERFORGE / "build/assets/nw_glyph.bin").read_bytes()) if b}
    m = M.Machine(str(path))
    m.advance(780)
    page = m.read_region(T.SnesVideoRam)[0x7000:0x7800]
    m.close()
    lines = ["".join(glyph.get(page[r * 64 + c * 2], " ") for c in range(32)) for r in range(32)]
    got = [lines[10 + 2 * k][20:25].strip() for k in range(6)]
    assert got == [str(n) if n else "CLEAN" for n in wrong], "\n".join(lines)


def test_pal_keeps_the_shows_time():
    """50 frames a second, the same show: to the start of the climb in the same real
    time, the wheel at the same speed, and still no picture late"""
    got = {}
    for region in ("ntsc", "pal"):
        r = subprocess.run([sys.executable, str(SUPERFORGE / "tests/nightwheel_region_probe.py"), str(ROM)],
                           capture_output=True, text=True, timeout=1800, env=dict(os.environ, SF_REGION=region))
        line = next((x for x in r.stdout.splitlines() if x.startswith("NWREGION ")), None)
        assert line, f"{region} probe failed:\n{r.stdout[-800:]}\n{r.stderr[-800:]}"
        got[region] = json.loads(line[9:])
    n, p = got["ntsc"], got["pal"]
    assert n["cam"] != 464 and p["cam"] != 464
    assert abs(p["leaves"] / n["leaves"] - 1) < 0.02, got
    assert abs(p["turned"] / n["turned"] - 1) < 0.04, got
    assert n["late"] == p["late"] == 0, got
    assert p["vblank"] <= 311 and p["top"] <= 12, got


def test_the_windows_end_in_time_and_nothing_timed_out(run):
    recs, _ = run
    d, s = recs[max(recs)]["diag"], recs[max(recs)]["sa1"]
    assert u16(d, 2) <= 261, "the VBlank window ran into line 0"
    assert u16(d, 4) <= 12, "the top band's window ran into the picture"
    assert u16(d, 8) == 0, "a top band's IRQ came late"
    assert u16(d, 16) == 0 and u16(d, 20) == 0, "a picture came late"
    assert u16(d, 22) <= 420, f"a picture took {u16(d, 22)} of 524 lines: under 20 % spare"
    assert u16(s, 0) == 0 and u16(s, 8) == 0 and u16(s, 10) == 0
