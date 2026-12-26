#!/usr/bin/env python3
"""NEON HARBOR's acid-techno voices (`race_m`): one synth tone at two filter
settings, a chord stab of the same tone, and a harder kick, all derived from
the instrument library's samples.

    python3 tools/audio_library/acid_voices.py assets/audio/library

Provenance.  The inputs are `assets/audio/library/synth_bass.brr` and
`kick.brr`: samples of the project's synthesised instrument library (every one
computed from numbers by that library's recipes; nothing is sampled, recorded,
downloaded or ripped -- `assets/audio/library/NOTES.md` has the list and
the md5s).  This script decodes them (tools/audio_library/library_voices.py's decoder)
and writes 16-bit mono wavs that tad-compiler encodes like every other sample
in the project.  numpy + the standard library, no random source: re-running
reproduces the wavs byte for byte (on the numpy they were made with; the FFT,
tanh and cos are floating point).

What is made, and why
---------------------
The song wants ONE synth tone that can be played "muted" or "bright", note by
note, the way a single-oscillator bass synthesiser sounds with its low-pass
filter nearly shut or snapped open on an accent.  The S-DSP has no filter a
voice can move (an envelope or a gain changes a note's level, never its
colour), so the two filter settings are two samples of the same tone, and a
note picks one.

* The tone.  One cycle of the library's `synth_bass` loop (its four cycles
  averaged: what differs between them is BRR noise), overdriven hard (`tanh`,
  as library_voices.py overdrives the organ, with a bias so that even
  harmonics appear as well as odd ones).  The library's tone is mellow (its
  fourth harmonic is 23 dB under its first); driven this hard it is nearly a
  pulse wave, which is what a filter needs to have something to open on.  The
  overdrive is computed on the cycle 32x oversampled and only its first TOP
  harmonics are kept, so nothing it adds can alias.
* The filter.  A resonant low-pass (two poles with a resonance Q, and a third
  pole), applied as a gain on each harmonic.  Its cutoff is given in
  HARMONICS of the note, so it follows the keyboard: the tone's colour is the
  same on every note.
    - `acid_muted`: the filter nearly shut (cutoff at harmonic 3.3, a little
      resonance), with a 16 ms pluck from harmonic 7 so that a note has an
      edge.  It is also the bass.
    - `acid_bright`: the filter snapped open: it starts at harmonic 10.5 and
      falls to harmonic 4.4 in 96 ms, a resonance ringing on the way down,
      and stays there.  This is the accent.
    - `acid_stab`: a minor-seventh chord of the tone (four notes at
      10 : 12 : 15 : 18, the ratios of the library's own `chord_m7`), the
      filter falling from harmonic 7 to 3.4 in 60 ms: a short bright chord
      stab that one channel can play.  Each note starts at its own point of
      its cycle (SPREAD), which costs nothing and gives 3.7 dB more level
      under the same peak.
  The attack is synthesised harmonic by harmonic with the cutoff moving, and
  ends on the loop's own cutoff and phase, so the loop joins it exactly.
* The grid.  Each loop is a whole number of 64-sample cycles (500 Hz, an
  octave of the 250 Hz every instrument of the project shares in the pitch
  table), so each ends on a BRR block and costs no pitch-table run.
* `acid_kick`: the library's kick is a clean 60 Hz sine with nothing above
  250 Hz, under the band where the race's engines are loudest (100 to
  250 Hz) and with no edge above it.  It is read a quarter faster (75 Hz, a
  shorter drum), overdriven (`tanh`: the sine squared off, 5 dB more level
  under the same peak and odd harmonics up through the engine's band),
  band-limited to 25 Hz .. 6 kHz, and stored at 16 kHz.
"""
from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import library_voices as LV  # noqa: E402

RATE = LV.RATE
PEAK = LV.PEAK
PERIOD = 64                  # samples a cycle: 500 Hz at 32 kHz
SRC_PERIOD = 128             # the library's synth_bass: 250 Hz, a 4-cycle loop
OVER = 32                    # the overdrive's oversampling
TOP = 20                     # harmonics kept: 10 kHz at the stored pitch (the highest note played, the win's A5, is 1.76x)
# where in its cycle each note of a chord starts: the lowest crest factor of
# 400 fixed-seed draws (7.0 dB; 10.6 dB with all four starting together)
SPREAD = (0.0, 0.54, 0.37, 0.75)
DRIVE = 14.0                 # tanh(DRIVE * (x + BIAS)), x at +-1 full scale
BIAS = 0.20

# name -> how.  Cutoffs are in harmonics of the note; ms at the stored pitch.
VOICES = {
    "acid_muted": dict(kind="tone", ratios=(1,), cycles=1, start=7.0, end=3.3, q=1.7,
                       attack_ms=16, tau_ms=7),
    "acid_bright": dict(kind="tone", ratios=(1,), cycles=1, start=10.5, end=4.4, q=3.4,
                        attack_ms=96, tau_ms=30),
    "acid_stab": dict(kind="tone", ratios=(10, 12, 15, 18), cycles=10, start=7.0, end=3.4, q=1.8,
                      attack_ms=60, tau_ms=20),
    "acid_kick": dict(kind="kick", src="kick", rate=16000, speed=1.25, drive=8.0, top=6000.0),
}


def tone_harmonics(lib: Path) -> np.ndarray:
    """The overdriven tone: complex harmonics 0..TOP of one cycle (unit peak)."""
    x, pre, loop = LV.load("synth_bass", lib, True)
    assert loop % SRC_PERIOD == 0, "synth_bass: the loop is not whole 128-sample cycles"
    cyc = x[pre:pre + loop].reshape(-1, SRC_PERIOD).mean(axis=0)
    cyc = cyc / np.abs(cyc).max()
    # oversample (exact for a periodic signal: zero-padded spectrum), drive
    spec = np.fft.rfft(cyc)
    n = SRC_PERIOD * OVER
    big = np.zeros(n // 2 + 1, dtype=complex)
    big[:len(spec) - 1] = spec[:-1]
    fine = np.fft.irfft(big, n) * OVER
    fine = fine / np.abs(fine).max()
    y = np.tanh(DRIVE * (fine + BIAS))
    h = np.fft.rfft(y)[:TOP + 1] / (n / 2)
    h[0] = 0.0
    return h


def lowpass(h: np.ndarray, cutoff: np.ndarray, q: float) -> np.ndarray:
    """Gain of the resonant low-pass at harmonic numbers h (array), for a
    cutoff (in harmonics; scalar or one per sample): |H| of two poles with
    resonance q, times one more pole."""
    r = h[:, None] / np.atleast_1d(cutoff)[None, :]
    two = 1.0 / np.sqrt((1.0 - r * r) ** 2 + (r / q) ** 2)
    one = 1.0 / np.sqrt(1.0 + r * r)
    return two * one


def tone(v: dict, harm: np.ndarray) -> tuple[np.ndarray, int]:
    """(samples, loop point): the attack with the cutoff falling, then the loop."""
    base = v["cycles"]                      # the loop is `cycles` cycles of ratio `cycles`
    loop = PERIOD * v["cycles"]
    pre = int(round(v["attack_ms"] * RATE / 1000 / loop)) * loop
    n = np.arange(pre + loop, dtype=np.float64)
    t = np.minimum(n, pre) / RATE * 1000.0
    T, tau = v["attack_ms"], v["tau_ms"]
    fall = (np.exp(-t / tau) - np.exp(-T / tau)) / (1.0 - np.exp(-T / tau))
    cutoff = v["end"] + (v["start"] - v["end"]) * np.maximum(fall, 0.0)
    y = np.zeros(len(n))
    k = np.arange(1, TOP + 1, dtype=np.float64)
    for i, ratio in enumerate(v["ratios"]):
        # a note at `ratio / base` of the 500 Hz cycle; its harmonics kept
        # under the same absolute limit as the single tone's. Each note of a
        # chord starts at its own point of its cycle (SPREAD): four notes
        # starting together put their edges on one sample, and the chord
        # would be all peak and little level.
        top = int(TOP * base / ratio)
        kk = k[:top]
        g = lowpass(kk, cutoff, v["q"])
        ph = 2.0 * np.pi * kk[:, None] * ((ratio / base) * n[None, :] / PERIOD + SPREAD[i])
        a = harm[1:top + 1]
        y += (g * (a.real[:, None] * np.cos(ph) - a.imag[:, None] * np.sin(ph))).sum(axis=0)
    assert pre % 16 == 0 and loop % 16 == 0
    return y, pre


def kick(v: dict, lib: Path) -> tuple[np.ndarray, int]:
    x, _, _ = LV.load(v["src"], lib, False)
    x = x / np.abs(x).max()
    # read `speed` times faster (a higher, shorter drum), 8x oversampled;
    # overdrive; keep 25 Hz .. top; store at the lower rate
    over = 8
    n = int(len(x) / v["speed"]) * over
    fine = LV.sinc_read(x, np.arange(n, dtype=np.float64) * v["speed"] / over, 1.0)
    y = np.tanh(v["drive"] * fine)
    pad = np.concatenate([y, np.zeros(len(y))])
    spec = np.fft.rfft(pad)
    f = np.fft.rfftfreq(len(pad), 1.0 / (RATE * over))
    y = np.fft.irfft(spec * ((f <= v["top"]) & (f >= 25.0)), len(pad))[:len(y)]
    step = RATE * over // v["rate"]
    m = (len(y) // step) // 16 * 16
    out = y[np.arange(m) * step]
    k = int(0.006 * v["rate"])
    out[-k:] *= np.cos(np.linspace(0, np.pi / 2, k)) ** 2
    return out, -1


def build(name: str, lib: Path) -> tuple[np.ndarray, int]:
    v = VOICES[name]
    y, pre = tone(v, tone_harmonics(lib)) if v["kind"] == "tone" else kick(v, lib)
    y = y * (PEAK / np.abs(y).max())
    return np.round(y).astype("<i2"), pre


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("assets/audio/library")
    for name, v in VOICES.items():
        y, pre = build(name, out)
        with wave.open(str(out / f"{name}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(v.get("rate", RATE))
            w.writeframes(y.tobytes())
        brr = len(y) // 16 * 9
        if v["kind"] == "tone":
            print(f"{name:12s} {len(y):5d} samples, loop at {pre:5d} ({len(y) - pre} long), "
                  f"freq {RATE / PERIOD:g} Hz, {brr} B of BRR")
        else:
            print(f"{name:12s} {len(y):5d} samples at {v['rate']} Hz, {brr} B of BRR")
    return 0


if __name__ == "__main__":
    sys.exit(main())
