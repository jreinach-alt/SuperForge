#!/usr/bin/env python3
"""gen_msu1_content — render msu1_demo's real MSU-1 files (docs/104 §8).

    build/msu1_demo.msu     15 s of video: this tree's own rails, filmed
    build/msu1_demo-1.pcm   this tree's own SPC song, recorded, looped

Both inputs are SuperForge's: the music is `drive_song` as the demo itself
plays it when the chip is absent (the SPC fallback), recorded from the
emulator; the video is four rails of this tree played by a fixed input
script and screenshotted every third frame. Nothing is downloaded and
nothing is hand-made, so the files regenerate exactly from the tree.

The outputs are large and generated, so they are NOT committed (build/ is
outside git). `make msu1-content` runs this; the tests never need it (they
generate their own small fixtures with tools/gen_msu1.py).

The loop point is found, not typed: the recording is long enough to hold
the song's own loop twice, the loop period is the peak of the spectra's
self-similarity, refined to the sample by waveform correlation, and the PCM
is cut one period past the loop point with its last 80 ms crossfaded into
the audio just before the loop point — so the chip's jump back continues the
waveform it leaves. (A real-time recording is not sample-exact from one pass
to the next — the repeat correlates ~0.7-0.8 at its best lag — so a bare cut
would click.)

Usage: gen_msu1_content.py [--rom build/msu1_demo.sfc] [--seconds 75]
"""
from __future__ import annotations

import argparse
import shutil
import sys
import wave
from pathlib import Path

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))

# The emulator first: importing it preloads MesenCore, which crashes if
# numpy's shared libraries are already in the process; and `machine` before
# `mesen_runner`, so both resolve the same (lockstep) core.
from machine import Machine  # noqa: E402
from mesen_runner import MesenRunner  # noqa: E402
import gen_msu1 as g  # noqa: E402
import numpy as np  # noqa: E402

FPS_DIV = 3                        # 60 Hz / 3 = the stream's 20 fps
# TICK: ok -- source-video frames cut per rail clip; the player paces the
# stream by its own rule, not by this number
CLIP = 75                          # frames per rail: 3.75 s each, 15 s total

# (rail, boot frames, per-capture-step input as a function of step index)
SHOTS = (
    ("mode7_flight", 150, lambda i: {"b": True, "left": 20 <= i % 60 < 32}),
    ("racer", 150, lambda i: {"b": True, "left": 30 <= i % 75 < 38,
                              "right": 55 <= i % 75 < 61}),
    ("platformer_stream", 150, lambda i: {"right": True, "a": i % 24 < 9}),
    ("railshooter", 150, lambda i: {"a": i % 6 < 3, "left": (i // 25) % 2 == 0,
                                    "right": (i // 25) % 2 == 1}),
)


def film(work: Path) -> list[Path]:
    """Screenshot every rail; return the 224x128 frames in order."""
    from PIL import Image
    frames = []
    for rail, boot, pad in SHOTS:
        rom = SUPERFORGE / "build" / f"{rail}.sfc"
        if not rom.exists():
            raise SystemExit(f"{rom} is not built — run `make {rail}` first")
        m = Machine(str(rom)).advance(boot)
        m.advance(2, pad1={"start": True})
        m.advance(30)
        for i in range(CLIP):
            m.advance(FPS_DIV, pad1=pad(i))
            raw = work / "raw.png"
            m.take_screenshot(str(raw))
            pic = Image.open(raw).convert("RGB").crop((0, 7, 256, 231))
            # a 256x146 band (the aspect of 224x128), centred, scaled to fit
            top = (224 - 146) // 2
            pic = pic.crop((0, top, 256, top + 146)).resize(
                (g.WIDTH, g.HEIGHT), Image.LANCZOS)
            out = work / "frames" / f"{len(frames):04d}.png"
            pic.save(out)
            frames.append(out)
        Machine.close_current()
    return frames


def record_song(rom: Path, work: Path, seconds: float) -> Path:
    """The demo ROM with no .msu beside it plays drive_song on the SPC."""
    d = work / "spc"
    d.mkdir(exist_ok=True)
    shutil.copy(rom, d / "msu1_demo.sfc")
    wav = work / "drive_song.wav"
    r = MesenRunner(enable_audio=True)
    try:
        r.boot_rom(str(d / "msu1_demo.sfc"), frames=1)
        r.start_audio_recording(str(wav))
        r.wait_frames(int(seconds * 60))
        r.stop_audio_recording()
    finally:
        r.stop()
    return wav


def _spectra(x: np.ndarray, rate: int, start: int, hop: int) -> np.ndarray:
    """Unit-norm log spectra (2048-point, low 400 bins) every `hop` samples."""
    win = 2048
    rows = []
    for i in range(start, len(x) - win, hop):
        f = np.abs(np.fft.rfft(x[i:i + win] * np.hanning(win)))[:400]
        rows.append(np.log1p(f * 10))
    F = np.array(rows)
    F -= F.mean(0)
    return F / (np.linalg.norm(F, axis=1, keepdims=True) + 1e-9)


def find_loop(x: np.ndarray, rate: int) -> tuple[int, int, int]:
    """-> (onset, loop start, loop period) in samples of x (mono float).

    Period: the lag at which the song's spectra best match themselves (a
    sequenced song repeats its loop exactly). Start: the earliest point from
    which one second of audio matches the audio one period later. Both are
    then refined to the sample by waveform correlation."""
    onset = int(np.argmax(np.abs(x) > 0.01))
    hop = rate // 50
    F = _spectra(x, rate, onset, hop)
    best, lag = -1.0, 0
    for k in range(4 * 50, len(F) // 2):              # periods of 4 s and up
        c = float((F[:-k] * F[k:]).sum(1).mean())
        if c > best:
            best, lag = c, k
    if best < 0.85:
        raise SystemExit(f"no clear loop in the recording (best {best:.2f}); "
                         f"record longer with --seconds")
    sim = (F[:-lag] * F[lag:]).sum(1)
    run = np.convolve(sim, np.ones(50) / 50, mode="valid")
    first = int(np.argmax(run > 0.9))
    start, period = onset + first * hop, lag * hop
    # sample refinement: the median best lag over several 2 s windows
    n, r = 2 * rate, hop
    fixes = []
    for t in range(start, len(x) - period - r - n, 5 * rate):
        c = _xcorr_norm(x[t:t + n], x[t + period - r:t + period + r + n])
        fixes.append(int(np.argmax(c)) - r)
    if fixes:
        period += int(np.median(fixes))
    return onset, start, period


def _xcorr_norm(ref: np.ndarray, seg: np.ndarray) -> np.ndarray:
    """Normalised correlation of ref at every offset inside seg (FFT)."""
    n, L = len(ref), len(seg)
    N = 1 << int(np.ceil(np.log2(n + L)))
    c = np.fft.irfft(np.fft.rfft(seg, N) * np.conj(np.fft.rfft(ref, N)),
                     N)[:L - n + 1]
    cs = np.concatenate([[0.0], np.cumsum(seg * seg)])
    return c / np.sqrt((cs[n:] - cs[:-n]) * (ref @ ref) + 1e-12)


SEAM_S = 0.08                       # the loop crossfade


def crossfade_loop(y: np.ndarray, loop: int, n: int) -> np.ndarray:
    """Blend the last n samples into the n before the loop point, so the
    chip's jump from the end to `loop` continues the waveform it was
    playing. Needed because a REAL-TIME recording is not sample-exact from
    one pass of the song to the next (measured: the repeat correlates
    ~0.7-0.8 at its best lag), so a bare cut clicks."""
    y = y.copy()
    w = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n)))[:, None]
    y[-n:] = y[-n:] * (1 - w) + y[loop - n:loop] * w
    return y


def make_pcm(wav: Path, out: Path) -> tuple[float, float]:
    x, rate = g.read_wav(wav)
    onset, start, period = find_loop(x.mean(1), rate)
    clip = x[onset:start + period]
    y = g.resample(clip, rate, g.PCM_RATE)
    loop = int(round((start - onset) * g.PCM_RATE / rate))
    y = crossfade_loop(y, loop, int(SEAM_S * g.PCM_RATE))
    g.write_pcm(out, g.to_int16(y), loop)
    return loop / g.PCM_RATE, len(y) / g.PCM_RATE


def make_msu(frames_dir: Path, out: Path, jobs: int) -> None:
    """In a child process: its spawned encode workers must not re-import
    this module, which loads the emulator core."""
    import subprocess
    subprocess.run([sys.executable, str(SUPERFORGE / "tools" / "gen_msu1.py"),
                    "video", str(frames_dir), str(out), "--jobs", str(jobs)],
                   check=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", type=Path, default=SUPERFORGE / "build" / "msu1_demo.sfc")
    ap.add_argument("--seconds", type=float, default=75.0,
                    help="SPC recording length; must hold the loop twice")
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args(argv)
    base = args.rom.with_suffix("")
    work = args.rom.parent / "msu1_content"
    (work / "frames").mkdir(parents=True, exist_ok=True)
    frames = film(work)
    print(f"gen_msu1_content: filmed {len(frames)} frames")
    wav = record_song(args.rom, work, args.seconds)
    loop_s, total_s = make_pcm(wav, Path(f"{base}-1.pcm"))
    print(f"gen_msu1_content: {base}-1.pcm  {total_s:.2f} s, loop at {loop_s:.2f} s")
    make_msu(work / "frames", Path(f"{base}.msu"), args.jobs)
    print(f"gen_msu1_content: {base}.msu  {len(frames)} frames")
    return 0


if __name__ == "__main__":
    sys.exit(main())
