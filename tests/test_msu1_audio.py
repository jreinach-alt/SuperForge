"""runtime: ~30 s — one audio boot, four recordings.

msu1_demo — the MSU-1 AUDIO, read from what the emulator actually played
(docs/104). The companion of tests/test_msu1_demo.py, which covers the chip
detection, the fallback, the video and the busy waits on the lockstep core.

The track is tools/gen_msu1.py's fixture: eight 0.1 s blocks, block i a pure
tone FIX_FREQS[i] on the left channel, loop point = block 3. So a recording
says WHICH BLOCK is playing from its pitch alone, which turns "the loop point
is honoured" into a sequence to read: 0 1 2 3 4 5 6 7 3 4 5 6 7 3 ...

WHAT IS CLAIMED, each read from the recorded WAV:

  * it plays, and what plays is the file: the first pass correlates with the
    source PCM (resampled to the recording's rate) above 0.98;
  * the loop point is honoured: after block 7 comes block 3, and 0-2 never
    come back;
  * X halves the volume: the steady-state RMS ratio is 128/255 (the chip
    scales by vol/255) within 2 %;
  * A fades out to silence and A again fades back in, both monotonically,
    at the demo's step of 4 volume units a frame.

Recording runs in emulated time (`wait_frames`, not a sleep), so the WAV's
length is a function of the frames run, not of the host's load; it is still
a recording, so the parked `Machine` cannot make it — this module uses
MesenRunner with audio on, free-running between parked input steps.
"""
import shutil
import sys
import wave
from pathlib import Path

import pytest

from conftest import run_make

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))

# mesen_runner FIRST: its import preloads MesenCore, which segfaults if numpy
# (gen_msu1's import) has already loaded its own shared libraries.
from mesen_runner import MesenRunner  # noqa: E402
import gen_msu1 as g  # noqa: E402
import numpy as np  # noqa: E402

ROM = SUPERFORGE / "build" / "msu1_demo.sfc"
VOL_HALF = 128 / 255
FADE_FRAMES_FROM_HALF = 128 // 4        # 32 frames at MSD_FADE_STEP = 4


@pytest.fixture(scope="module")
def rec(tmp_path_factory):
    r = run_make("msu1_demo")
    assert r.returncode == 0, f"make msu1_demo failed:\n{r.stdout}\n{r.stderr}"
    d = tmp_path_factory.mktemp("msu1_audio")
    shutil.copy(ROM, d / "msu1_demo.sfc")
    g.write_fixtures(d, "msu1_demo", n_frames=1)
    wavs = {k: d / f"{k}.wav" for k in ("boot", "half", "out", "in")}
    m = MesenRunner(enable_audio=True)
    try:
        # one emulated frame of boot, then record: the track starts a few
        # frames in, so the first block is captured whole
        m.boot_rom(str(d / "msu1_demo.sfc"), frames=1)
        m.start_audio_recording(str(wavs["boot"]))
        m.wait_frames(150)                      # 2.5 s: three passes
        m.stop_audio_recording()
        for key, button, frames in (("half", "x", 60), ("out", "a", 90),
                                    ("in", "a", 90)):
            m.frame_step(2, **{button: True})
            m.frame_step(1)
            m.debug_resume()
            m.start_audio_recording(str(wavs[key]))
            m.wait_frames(frames)
            m.stop_audio_recording()
    finally:
        m.stop()
    out = {}
    for k, p in wavs.items():
        with wave.open(str(p)) as w:
            rate, ch = w.getframerate(), w.getnchannels()
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2")
        assert ch == 2 and len(x), f"{k}: empty or not stereo"
        out[k] = x.reshape(-1, 2).astype(np.float64)
    out["rate"] = rate
    return out


def _windows(x, rate, ms=50):
    win = rate * ms // 1000
    for i in range(0, len(x) - win + 1, win):
        yield x[i:i + win, 0]


def _rms(seg):
    return float(np.sqrt((seg ** 2).mean()))


def _block(seg, rate):
    f = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    pk = np.argmax(f) * rate / len(seg)
    k = int(np.argmin([abs(pk - q) for q in g.FIX_FREQS]))
    assert abs(pk - g.FIX_FREQS[k]) < rate / len(seg), f"stray pitch {pk:.0f}"
    return k


def _sequence(x, rate, floor=300):
    seq = []
    for seg in _windows(x, rate):
        if _rms(seg) > floor:
            k = _block(seg, rate)
            if not seq or seq[-1] != k:
                seq.append(k)
    return seq


def test_what_plays_is_the_file(rec):
    """Cross-correlate the recorded first pass with the source PCM."""
    rate = rec["rate"]
    src, _ = g.fixture_track()
    ref = g.resample(src.astype(np.float64), g.PCM_RATE, rate)[:, 0]
    x = rec["boot"][:, 0]
    onset = int(np.argmax(np.abs(x) > 1000))
    n = int(0.7 * rate)
    best = 0.0
    for lag in range(max(0, onset - 200), onset + 200):
        a = x[lag:lag + n]
        b = ref[:len(a)]
        c = float(a @ b / np.sqrt((a @ a) * (b @ b)))
        best = max(best, c)
    assert best > 0.98, f"recording vs source PCM correlation {best:.3f}"


def test_the_loop_point_is_honoured(rec):
    seq = _sequence(rec["boot"], rec["rate"])
    assert seq[:8] == list(range(8)), f"first pass out of order: {seq}"
    after = seq[8:]
    assert len(after) >= 7, f"not enough looped audio recorded: {seq}"
    cyc = [3, 4, 5, 6, 7]
    assert after == (cyc * 4)[:len(after)], f"loop did not return to 3: {seq}"


def test_x_halves_the_volume(rec):
    full = np.median([_rms(s) for s in _windows(rec["boot"][rec["rate"] // 5:],
                                                rec["rate"])])
    half = np.median([_rms(s) for s in _windows(rec["half"][rec["rate"] // 10:],
                                                rec["rate"])])
    assert abs(half / full - VOL_HALF) < 0.02 * VOL_HALF, \
        f"half/full = {half / full:.4f}, want {VOL_HALF:.4f}"


def test_a_fades_out_then_back_in(rec):
    rate = rec["rate"]
    out = [_rms(s) for s in _windows(rec["out"], rate, ms=20)]
    back = [_rms(s) for s in _windows(rec["in"], rate, ms=20)]
    # out: non-increasing (5 % slack for the window edges), then silence
    assert all(b <= a * 1.05 + 50 for a, b in zip(out, out[1:])), out
    assert max(out[-10:]) < 50, f"fade-out did not reach silence: {out[-10:]}"
    gone = next(i for i, v in enumerate(out) if v < 50) * 20 / 1000 * 60
    assert abs(gone - FADE_FRAMES_FROM_HALF) <= 6, \
        f"silent after {gone:.0f} frames, want ~{FADE_FRAMES_FROM_HALF}"
    # in: non-decreasing, ending at the pre-fade (half) level
    assert all(b >= a * 0.95 - 50 for a, b in zip(back, back[1:])), back
    half = np.median([_rms(s) for s in _windows(rec["half"], rate)])
    assert abs(np.median(back[-10:]) / half - 1) < 0.03, (back[-10:], half)
