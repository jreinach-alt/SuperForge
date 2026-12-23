"""colossus — a great wheel and its pinion, turned and scaled live by the SA-1
(docs/colossus.md), verified from the SCREEN.

  * THE PICTURE   consecutive screenshots while the wheel comes forward, docks
                  and runs: every pixel of the wheel and of the pinion has the
                  colour an independent floating-point rotation of the source
                  art gives it, or that of the texel beside it
                  (tests/colossus_reference.py). No frame may match only in
                  part, so this is the tearing test too
  * LIVE          no stored frames: every picture's angle and size come from
                  the running show, and more distinct ones pass than the ROM
                  could hold as pictures
  * THE RATE      a new picture every second display frame, read off the flips
  * THE WINDOWS   the forced-blank transfers end before the picture's first
                  line, and no conversion or SA-1 call ever timed out

BUILD FIRST: `make colossus` (AGENTS.md).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tests"))
import machine as M  # noqa: E402
from mesen_runner import MemoryType as T  # noqa: E402

ROM = SUPERFORGE / "build" / "colossus.sfc"
# first frame, frames: far down the bore; coming; nearly docked; at speed with
# the pinion and sparks
WINDOWS = [(60, 6), (300, 10), (470, 10), (900, 12)]
u16 = lambda b, o: int.from_bytes(b[o:o + 2], "little")  # noqa: E731


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    if not ROM.exists():
        pytest.fail(f"{ROM} is not built — run `make colossus` first")
    import colossus_reference as C
    out, sym, recs, shots = tmp_path_factory.mktemp("colossus"), C.symbols(), {}, {}
    m = M.Machine(str(ROM))
    at = m.ppu_frame_count
    m.advance(1)
    first = at()
    last = WINDOWS[-1][0] + WINDOWS[-1][1]
    want = {f for a, n in WINDOWS for f in range(a, a + n)}
    for f in range(1, last + 2):
        assert at() == first + f - 1
        recs[f] = C.record(m, sym, T)
        if f in want:                   # the capture itself spends the frame
            p = m.take_screenshot(str(out / f"{f}.png"))
            shots[f] = np.asarray(Image.open(p).convert("RGB")).astype(int)
        else:
            m.advance(1)
    m.close()
    return recs, shots


def _jobs(recs):
    return {u16(r["mbox"], 4): r["job"] for r in recs.values()}


def test_every_frame_is_one_whole_exact_picture(run):
    import colossus_reference as C
    recs, shots = run
    ref, jobs, seen, pinions = C.Reference(), _jobs(recs), [], 0
    for f, shot in shots.items():
        r = recs[f]
        n = u16(r["diag"], 6)
        oams = [recs[k]["oam"] for k in (f - 1, f, f + 1)]
        # the park may fall before or after this frame's flip: one of two
        # pictures is on screen, and the frame must be ALL of that one
        tries = [(ref.wheel(shot, jobs[k], recs[q], r["pal"], r["shake"], oams), k)
                 for k in (n, n + 1) if k in jobs for q in (f, f - 1)]
        (bad, exact, count), k = min(tries)
        assert bad == 0, f"frame {f}: {bad} of {count} wheel pixels fit no texel near theirs"
        assert exact > 0.8 and count > 20000
        seen.append(k)
        if u16(jobs[k], C.JOB["pon"]):
            bad, exact, count = ref.pinion(shot, jobs[k], r["pal"], r["shake"], oams)
            assert bad == 0, f"frame {f}: {bad} of {count} pinion pixels are wrong"
            pinions += 1
    assert seen == sorted(seen), "an older picture came back"
    assert pinions >= 10


def test_the_parts_are_drawn_not_stored(run):
    """each picture's angle and scale are its own; as stored pictures the ones
    this short run shows would already overflow the ROM"""
    recs, _ = run
    poses = {(j[2:8], j[14:16]) for j in _jobs(recs).values()}
    assert len(poses) * 384 * 32 > ROM.stat().st_size * 8


def test_a_new_picture_every_second_frame(run):
    recs, _ = run
    a, b = 60, WINDOWS[-1][0]
    flips = u16(recs[b]["diag"], 6) - u16(recs[a]["diag"], 6)
    assert flips * 2 == b - a, f"{flips} pictures in {b - a} frames"


def test_the_windows_end_in_time_and_nothing_timed_out(run):
    recs, _ = run
    d, s = recs[max(recs)]["diag"], recs[max(recs)]["sa1"]
    assert u16(d, 2) <= 261, "the VBlank window ran into line 0"
    assert u16(d, 4) <= 12, "the top band's window ran into the picture"
    assert u16(d, 8) == 0, "a top band's IRQ came late"
    assert u16(s, 0) == 0 and u16(s, 8) == 0 and u16(s, 10) == 0
