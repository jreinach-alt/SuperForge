"""runtime: ~90 s — one stepped recording, one 62 s free-running recording.

msu1_fmv_demo — A/V SYNC, read from what the emulator actually played
(docs/105 §6). The companion of tests/test_msu1_fmv_demo.py.

The soundtrack is tools/gen_msu1.py's `fixtures8` track: silence with a
40 ms 1 kHz burst (a sync mark) at the instant each NTSC frame 4j is due
(8j display frames after the start), then one every 60 display frames out to
62 s. The video clock is the console's VBlank count; the marks put the audio
on that clock, so

  * OFFSET — a recording made while stepping exact frames (and taking no
    screenshots: take_screenshot steps a frame of its own) is contiguous
    emulated time, the free-run lead before the first park being
    total - N * samples_per_frame; it puts each mark's
    onset beside the park at which its frame first shows. Mesen2 starts an
    MSU-1 track on its per-frame audio-mix boundary, not at the $2007 write
    (measured: moving the write a whole VBlank earlier moved no onset by a
    sample — docs/105 §6), so the emulator resolves the offset to one frame:
    claimed |video - audio| < one frame, the same for every mark;
  * LOCK — the in-video marks are 8 display frames apart (to 8 samples at
    48 kHz, 0.17 ms: the emulator's resampler start jitter, see TOL_SAMPLES),
    the frames 2 parks apart: audio and picture on one clock;
  * THE SOUNDTRACK ON THE DISPLAY CLOCK — over 62 s free-running, every
    mark lands 60j display frames after mark 0 within 1 ms. This measures
    the AUDIO against the console's display-frame clock, not against the
    picture (the fixture film is 16 frames, half a second): the picture's
    side of the bargain is that frame k goes up exactly PF * k display
    frames after frame 0, which the film checks at EVERY flip on the
    console (a late flip is counted and re-seeked, docs/105 §6) and
    tests/test_msu1_fmv_demo.py asserts frame by frame (`_on_clock`).
    Together: video and audio on one clock (audit-1 F9's rename).
"""
import json
import shutil
import sys
import wave
from pathlib import Path

import pytest

from conftest import run_make

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))

from mesen_runner import MesenRunner, MemoryType  # noqa: E402
import gen_msu1 as g  # noqa: E402
import msu1_video8 as v8  # noqa: E402
import numpy as np  # noqa: E402

ROM = SUPERFORGE / "build" / "msu1_fmv_demo.sfc"
MAP = SUPERFORGE / "build" / "mfd" / "symbol_map.json"
BASE = "msu1_fmv_demo"
N_FRAMES = 16
LINES = 262
PARK = 224                       # MesenRunner's canonical park scanline
PIC_LINE = 41                    # internal line of the picture's first line
ONSET = 2000                     # |sample| that counts as a mark's onset
# Mesen2 resamples the 44.1 kHz track to its 48 kHz output from a fractional
# position set when the track starts, so the FIRST mark's onset moves by a few
# output samples from run to run (measured: up to 7, 0.15 ms); the later
# marks are exact to a sample. 8 samples = 0.17 ms.
TOL_SAMPLES = 8


def _sym(name):
    j = json.loads(MAP.read_text())
    for p in j["scenes"]["film"]["placements"]:
        if p["sym"] == name:
            return p["start"]
    raise KeyError(name)


def _wav(p):
    with wave.open(str(p)) as w:
        rate = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2")
    return x.reshape(-1, 2)[:, 0].astype(np.float64), rate


def _onsets(x, rate, start=0, n=None):
    out, i = [], start
    env = np.abs(x)
    while i < len(env) and (n is None or len(out) < n):
        if env[i] > ONSET:
            out.append(i)
            i += int(0.1 * rate)
        else:
            i += 1
    return out


@pytest.fixture(scope="module")
def rec(tmp_path_factory):
    r = run_make("msu1_fmv_demo")
    assert r.returncode == 0, f"make msu1_fmv_demo failed:\n{r.stdout}\n{r.stderr}"
    d = tmp_path_factory.mktemp("fv2_audio")
    shutil.copy(ROM, d / f"{BASE}.sfc")
    g.write_fixtures8(d, BASE, N_FRAMES)
    shown = _sym("ES_FV2_SHOWN")
    stepped, free = d / "stepped.wav", d / "free.wav"
    steps = []
    m = MesenRunner(enable_audio=True)
    try:
        m.boot_rom(str(d / f"{BASE}.sfc"), frames=1)
        m.wait_frames(60)
        # --- stepped: restart with A inside the recording, read each park --
        m.start_audio_recording(str(stepped))
        for _ in range(4):
            m.frame_step(1)
            steps.append(None)
        m.frame_step(1, a=True)
        steps.append("A")
        for _ in range(2 * N_FRAMES + 8):
            m.frame_step(1)
            steps.append(int.from_bytes(
                m.read_bytes(MemoryType.SnesWorkRam, shown, 2), "little"))
        m.debug_resume()
        m.stop_audio_recording()
        # --- free-running: restart again, record 62 s ----------------------
        m.start_audio_recording(str(free))
        m.frame_step(1, a=True)
        m.debug_resume()
        m.wait_frames(int(g.DRIFT_S * 60.1) + 30)
        m.stop_audio_recording()
    finally:
        m.stop()
    xs, rate = _wav(stepped)
    xf, rate_f = _wav(free)
    assert rate == rate_f
    return dict(steps=steps, xs=xs, xf=xf, rate=rate)


def _first_parks(steps):
    ia = steps.index("A")
    first = {}
    for s, k in enumerate(steps, start=1):
        if s > ia + 1 and isinstance(k, int) and k != 0xFFFF and k not in first:
            first[k] = s
    return ia + 1, first


def test_the_marks_and_the_frames_share_one_clock(rec):
    rate, steps = rec["rate"], rec["steps"]
    spf = rate / v8.NTSC_HZ
    lead = len(rec["xs"]) - len(steps) * spf
    ia, first = _first_parks(steps)
    on = _onsets(rec["xs"], rate, start=int(lead + ia * spf), n=4)
    assert len(on) == 4, f"marks found: {on}"
    gaps = np.diff(on)
    assert all(abs(gp - 8 * spf) <= TOL_SAMPLES for gp in gaps), \
        f"mark spacing {gaps}, want {8 * spf:.1f} samples (8 display frames)"
    parks = [first[4 * j] for j in range(4)]
    assert np.diff(parks).tolist() == [8, 8, 8], f"frames 0/4/8/12 at parks {parks}"


def test_the_av_offset_is_under_one_frame(rec):
    rate, steps = rec["rate"], rec["steps"]
    spf = rate / v8.NTSC_HZ
    lead = len(rec["xs"]) - len(steps) * spf
    ia, first = _first_parks(steps)
    on = _onsets(rec["xs"], rate, start=int(lead + ia * spf), n=4)
    offs = []
    for j, o in enumerate(on):
        t_vid = lead + first[4 * j] * spf - (PARK - PIC_LINE) / LINES * spf
        offs.append((t_vid - o) / rate * 1000)
    frame_ms = 1000 / v8.NTSC_HZ
    assert all(abs(x) < frame_ms for x in offs), f"video - audio (ms): {offs}"
    assert max(offs) - min(offs) < TOL_SAMPLES / rate * 1000 + 0.05, \
        f"offset moved between marks: {offs}"


def test_the_soundtrack_keeps_the_display_clock_over_sixty_seconds(rec):
    rate = rec["rate"]
    spf = rate / v8.NTSC_HZ
    on = _onsets(rec["xf"], rate)
    assert len(on) == 4 + g.DRIFT_S, f"{len(on)} marks in the 62 s recording"
    o0 = on[0]
    drift = [(o - o0 - 60 * j * spf) / rate * 1000
             for j, o in enumerate(on[4:], start=1)]
    assert max(abs(x) for x in drift) < 1.0, \
        f"worst drift {max(drift, key=abs):+.2f} ms over {g.DRIFT_S} s"
