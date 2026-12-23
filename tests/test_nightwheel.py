"""nightwheel — a great wheel and its pinion, turned and scaled live by the SA-1
(docs/nightwheel.md), verified from the SCREEN.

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
# first frame, frames: far down the bore; coming; nearly docked; at speed with
# the pinion and sparks
WINDOWS = [(60, 6), (300, 10), (470, 10), (900, 12)]
u16 = lambda b, o: int.from_bytes(b[o:o + 2], "little")  # noqa: E731


STRAIN = SUPERFORGE / "build" / "nightwheel_strain.sfc"


def film(tmp_path_factory, rom, windows, hands_on):
    if not rom.exists():
        pytest.fail(f"{rom} is not built — run `make nightwheel` first")
    import nightwheel_reference as C
    out, sym, recs, shots = tmp_path_factory.mktemp("nightwheel"), C.symbols(), {}, {}
    m = M.Machine(str(rom))
    at = m.ppu_frame_count
    m.advance(1)
    first = at()
    last = windows[-1][0] + windows[-1][1]
    want = {f for a, n in windows for f in range(a, a + n)}
    for f in range(1, last + 2):
        assert at() == first + f - 1
        recs[f] = C.record(m, sym, T)
        if f in want:                   # the capture itself spends the frame
            p = m.take_screenshot(str(out / f"{f}.png"))
            shots[f] = np.asarray(Image.open(p).convert("RGB")).astype(int)
        else:
            m.advance(1)
    if not hands_on:
        m.close()
        return recs, shots
    # hands on: drive it the other way, then send it back into the bore
    m.advance(200, pad1={"left": True})
    recs["left"] = C.record(m, sym, T)
    m.advance(150, pad1={"down": True})
    recs["down"] = C.record(m, sym, T)
    m.close()
    return recs, shots


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return film(tmp_path_factory, ROM, WINDOWS, True)


@pytest.fixture(scope="module")
def strained(tmp_path_factory):
    return film(tmp_path_factory, STRAIN, [(300, 40), (700, 40)], False)


def _jobs(recs):
    return {u16(r["mbox"], 4): r["job"] for f, r in recs.items() if isinstance(f, int)}


def test_every_frame_is_one_whole_exact_picture(run):
    assert whole_pictures(*run) >= 10


def test_a_slow_chip_shows_late_pictures_never_wrong_ones(strained):
    """the strained build: drawing takes up to twice as long, bands open late,
    VBlanks go missing — every frame must still be one whole picture"""
    recs, _ = strained
    whole_pictures(*strained)
    d = recs[max(recs)]["diag"]
    assert u16(d, 16) > 20 and u16(d, 18) >= 4, "the strain did not bite"
    assert u16(d, 20) > 10, "no half picture was ever sent again"


def whole_pictures(recs, shots):
    import nightwheel_reference as C
    ref, jobs, seen, pinions = C.Reference(), _jobs(recs), [], 0
    for f, shot in shots.items():
        r = recs[f]
        n = u16(r["diag"], 6)
        oams = [recs[k]["oam"] for k in (f - 1, f, f + 1)]
        # the park may fall before or after this frame's flip: one of two
        # pictures is on screen, and wheel AND pinion must be all of that one
        best = None
        for k in (n, n + 1):
            for q in (f, f - 1):
                if k not in jobs or (best and best[0] == 0):
                    continue
                w = ref.wheel(shot, jobs[k], recs[q], r["pal"], r["shake"], oams)
                p = (0, 1.0, 0)
                if u16(jobs[k], C.JOB["pon"]):
                    p = ref.pinion(shot, jobs[k], r["pal"], r["shake"], oams)
                if best is None or w[0] + p[0] < best[0]:
                    best = (w[0] + p[0], w, p, k)
        bad, w, p, k = best
        assert bad == 0, (f"frame {f}: {w[0]} of {w[2]} wheel and {p[0]} of {p[2]} "
                          f"pinion pixels fit no texel near theirs")
        assert w[1] > 0.8 and w[2] > 20000
        pinions += p[2] > 0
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
    a = [u16(recs[f]["job"], 2) for f in range(900, 912, 2)]
    steps = [(q - p) % 1024 for p, q in zip(a, a[1:])]
    assert max(steps) - min(steps) <= 1 and min(steps) >= 1, steps


def test_a_new_picture_every_second_frame(run):
    recs, _ = run
    a, b = 60, WINDOWS[-1][0]
    flips = u16(recs[b]["diag"], 6) - u16(recs[a]["diag"], 6)
    assert flips * 2 == b - a, f"{flips} pictures in {b - a} frames"


def test_the_pad_takes_the_wheel(run):
    """read off the pictures the SA-1 was asked for, not the show's targets"""
    recs, _ = run
    last = recs[WINDOWS[-1][0]]
    assert last["om"] > 0 > recs["left"]["om"]
    size = lambda r: 256 / u16(r["job"], 6) / (2 if u16(r["job"], 10) == 64 * 257 else 1)  # noqa: E731
    assert size(last) == size(recs["left"]) == 1.0
    assert size(recs["down"]) < 0.8


def test_the_windows_end_in_time_and_nothing_timed_out(run):
    recs, _ = run
    d, s = recs["down"]["diag"], recs["down"]["sa1"]
    assert u16(d, 2) <= 261, "the VBlank window ran into line 0"
    assert u16(d, 4) <= 12, "the top band's window ran into the picture"
    assert u16(d, 8) == 0, "a top band's IRQ came late"
    assert u16(d, 16) == 0 and u16(d, 20) == 0, "a picture came late"
    assert u16(d, 22) <= 420, f"a picture took {u16(d, 22)} of 524 lines: under 20 % spare"
    assert u16(s, 0) == 0 and u16(s, 8) == 0 and u16(s, 10) == 0
