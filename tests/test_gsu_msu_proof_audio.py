"""runtime: ~1 min — one audio boot, one 20 s recording.

gsu_msu_proof — what the MSU-1 played while the SuperFX drew (docs/notes/gsu.md §9),
read from a recording of the emulator's output. The tones name themselves by
pitch and side, the film's soundtrack by its 1 kHz marks, so the recording
says which track sounded when:

  * the solids' scene: the eight tones, in order, each in its own channel, and
    around again (track 1 loops), all through three 64 KB loads;
  * the film: the sync marks, one every fourth picture (track 2 started with
    the first picture);
  * the result screen: the tones again.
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

# mesen_runner FIRST: MesenCore must load before numpy's own libraries
from mesen_runner import MesenRunner  # noqa: E402
import gen_gsu_msu_proof as gp  # noqa: E402
import numpy as np  # noqa: E402

ROM = SUPERFORGE / "build" / "gsu_msu_proof.sfc"
SECONDS = 20


@pytest.fixture(scope="module")
def rec(tmp_path_factory):
    r = run_make("gsu_msu_proof")
    assert r.returncode == 0, r.stdout + r.stderr
    d = tmp_path_factory.mktemp("gmp_audio")
    gp.fixtures(d)
    shutil.copy(ROM, d / "gsu_msu_proof.sfc")
    m = MesenRunner(enable_audio=True)
    try:
        m.boot_rom(str(d / "gsu_msu_proof.sfc"), frames=1)
        m.start_audio_recording(str(d / "run.wav"))
        m.wait_frames(SECONDS * 60)
        m.stop_audio_recording()
    finally:
        m.stop()
    with wave.open(str(d / "run.wav")) as w:
        rate = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2)
    return x.astype(np.float64), rate


def _events(x, rate, ms=50, floor=300):
    """[(start s, pitch Hz, side)] runs of one steady tone."""
    n = rate * ms // 1000
    out = []
    for i in range(0, len(x) - n + 1, n):
        seg = x[i:i + n]
        rms = np.sqrt((seg ** 2).mean(0))
        if rms.max() < floor:
            out.append(None)
            continue
        side = "both" if rms.min() > 0.5 * rms.max() else "LR"[int(rms.argmax())]
        s = seg[:, int(rms.argmax())]
        f = np.abs(np.fft.rfft(s * np.hanning(n), 16 * n))
        out.append((i / rate, np.argmax(f) * rate / (16 * n), side))
    return out


def _tone_runs(ev):
    """Consecutive windows -> [(first s, tone index parity-checked)]."""
    runs = []
    for e in ev:
        if e is None or e[2] == "both":
            continue
        k = [i for i, f in enumerate(gp.TONES)
             if abs(f - e[1]) < 12 and "LR"[i & 1] == e[2]]
        if k and (not runs or runs[-1][1] != gp.TONES[k[0]]
                  or runs[-1][2] != e[2]):
            runs.append((e[0], gp.TONES[k[0]], e[2]))
    return runs


def test_the_tones_play_through_the_solids_scene(rec):
    x, rate = rec
    runs = [r for r in _tone_runs(_events(x, rate)) if r[0] < 11]
    want = [(f, "LR"[i & 1]) for i, f in enumerate(gp.TONES)]
    got = [(f, s) for _, f, s in runs]
    assert len(got) >= 40, f"only {len(got)} tones in the first 11 s"
    assert got == (want * 8)[:len(got)], "the tones are out of order or on the wrong side"
    steps = np.diff([t for t, _, _ in runs])
    assert abs(np.median(steps) - gp.TONE_S) < 0.03, "the wrong speed"
    assert steps.max() < 0.36, f"a gap in the music: {steps.max():.2f} s"


def test_the_film_brings_its_own_track_and_the_tones_return(rec):
    x, rate = rec
    ev = _events(x, rate, ms=20)
    marks = [e[0] for e in ev if e and e[2] == "both" and abs(e[1] - 1000) < 30]
    assert marks, "no sync mark: the film's track never sounded"
    starts = [marks[0]] + [b for a, b in zip(marks, marks[1:]) if b - a > 0.05]
    # the fixture marks pictures 0, 4, 8, 12: 8 VBlanks apart
    assert len(starts) >= 4, starts
    assert all(abs(b - a - 8 / 60.1) < 0.03 for a, b in zip(starts[:4], starts[1:4]))
    after = [r for r in _tone_runs(_events(x, rate)) if r[0] > starts[-1] + 0.5]
    assert len(after) >= 8, "the tones did not come back on the result screen"
