#!/usr/bin/env python3
"""`race_m`'s hook voices: the library's clean electric guitar picked hard,
bright, damped, and bright with a softened start.

    python3 tools/audio_library/guitar_voices.py assets/audio/library

Provenance.  The input is `assets/audio/library/electric_guitar.brr`, a
sample of the project's synthesised instrument library (computed from numbers
by that library's recipes; nothing is sampled, recorded, downloaded or ripped
-- `assets/audio/library/NOTES.md` has the list and the md5s).  This
script decodes it (tools/audio_library/library_voices.py's decoder and resampler) and
writes 16-bit mono wavs that tad-compiler encodes like every other sample in
the project.  numpy + the standard library, no random source: re-running
reproduces the wavs byte for byte (on the numpy they were made with; the
sinc, the FFT and tanh are floating point).

What is made, and why
---------------------
The song's hook was an acid synth whose bright accent the owner found too
sharp.  This is the hook on another instrument: an electric guitar, chosen
by measurement against the race's engines and effects (the song's
CHANGES.md).  The song's form is the hook's colour (which notes are bright),
so, as before, there are two samples of ONE tone and a note picks one (and a
third, `gtr_ring`, that is the bright one with its start softened).

* The tone.  The library's sample, with its 94 ms picked attack, moved onto
  the 500 Hz grid (one cycle of the loop is 64 samples: an octave of the
  250 Hz every instrument shares in the pitch table, so it costs no
  pitch-table run), its five-cycle loop averaged to one cycle (what differs
  between the cycles is BRR noise), and put through a soft saturation
  (`tanh`, as library_voices.py overdrives the organ): the string picked hard
  into a warm amplifier.  The library's guitar is mellow (three harmonics and
  a pick); the saturation adds the fourth to the ninth, 13 to 31 dB under the
  second.  That is all the brightness this instrument has: there is no filter
  sweep and no resonance in it, and what it adds lies along the harmonic
  series and falls with it.  The saturation is computed 8x oversampled and
  only what is under TOP is kept, so nothing it adds can alias; the loop is
  saturated on its own harmonics, so it stays exactly periodic and joins the
  attack.
    - `gtr_bright`: the tone as it is.  The hook's bright notes (plucks) and,
      on a slower envelope, its slides, which ring on.
    - `gtr_ring`: `gtr_bright` with the top of its attack softened, for a
      HIGH note that rings on (the hook's accent, the win's held notes).  The
      library's attack carries upper partials for all of its 47 ms (4 to
      8 kHz at the stored pitch, 24 dB under the sample's peak) and the loop
      that follows has almost none (31 and 44 dB under): the top is there,
      and then within a cycle it is not.  On a short note that is the pluck.
      On a held accent an octave and a third above the stored pitch it was
      30 ms of 5 to 12 kHz and then a round tone: the owner heard the note
      "start a bit harsh".  Here what the attack has over the loop above
      SOFT_HI is cut to SOFT_START at the first instant and falls to nothing
      by the loop point (`soften`), so the note starts a little bright and
      settles instead of switching.  Under SOFT_LO nothing changes, the loop
      is the same loop, and the level is the same.  Lower notes that ring on
      (the slide, from E4) keep `gtr_bright`: down there the same partials
      lie at 2.5 to 5 kHz, where a listener finds the note under an engine.
    - `gtr_muted`: the same samples through one low-pass pole at MUTE_HZ (at
      the stored pitch: the note's third harmonic), zero-phase: the string
      damped with the heel of the hand.  The top of the pick's click and the
      upper harmonics are turned down, the note stays.  What makes it short
      is the instrument's envelope, not the sample.
* The levels.  `gtr_bright` is stored LEVEL_DB under the ceiling, so that at
  one volume setting a note is as loud on either sample (measured through the
  driver with the song's envelopes): a note changes colour without getting
  louder.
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
SRC = dict(src="electric_guitar", base_hz=250.0, cycles=5, period=PERIOD, keep=1)
OVER = 8                     # the saturation's oversampling
TOP = 8000.0                 # what the saturation may add, at the stored pitch (the highest note played, the win's A5, is 1.76x)

DRIVE = 3.0                  # tanh(DRIVE * x), x at +-1 full scale
MUTE_HZ = 1500.0             # the damped sample's low-pass pole, at the stored pitch
LEVEL_DB = -4.0              # gtr_bright's stored peak against the project's sample ceiling

SOFT_LO, SOFT_HI = 3200.0, 4200.0   # gtr_ring: the attack is left alone under SOFT_LO and softened above SOFT_HI (stored pitch)
SOFT_START = 0.15            # ...to this share of what it has over the loop at the note's first instant, falling to none at the loop
SOFT_N, SOFT_HOP = 128, 16   # the short-time transform it is done in (two cycles; 0.5 ms steps)

# name -> how.
VOICES = {
    "gtr_muted": dict(drive=DRIVE, mute=MUTE_HZ, level_db=0.0, soften=False),
    "gtr_bright": dict(drive=DRIVE, mute=None, level_db=LEVEL_DB, soften=False),
    "gtr_ring": dict(drive=DRIVE, mute=None, level_db=LEVEL_DB, soften=True),
}


def _upsampled(x: np.ndarray) -> np.ndarray:
    """x read OVER times finer (zero-padded spectrum)."""
    n = len(x)
    spec = np.fft.rfft(x)
    big = np.zeros(n * OVER // 2 + 1, dtype=complex)
    big[:len(spec) - 1] = spec[:-1]
    return np.fft.irfft(big, n * OVER) * OVER


def saturate(y: np.ndarray, pre: int, loop: int, g: float) -> np.ndarray:
    """tanh(g * y) over attack + loop (y at +-1), band-limited to TOP."""
    # the loop on its own harmonics: exactly periodic
    fine = np.tanh(g * _upsampled(y[pre:pre + loop]))
    h = np.fft.rfft(fine) / OVER
    keep = np.zeros(loop // 2 + 1, dtype=complex)
    k = int(TOP / (RATE / loop))
    keep[:k + 1] = h[:k + 1]
    lp = np.fft.irfft(keep, loop)
    # the attack: its head followed by the loop unrolled, so it ends on the loop
    u = np.concatenate([y[:pre]] + [y[pre:pre + loop]] * max(4, -(-4096 // loop)))
    pad = 2048
    v = np.concatenate([np.zeros(pad), u, np.zeros(pad)])
    spec = np.fft.rfft(np.tanh(g * _upsampled(v)))
    f = np.fft.rfftfreq(len(v) * OVER, 1.0 / (RATE * OVER))
    spec[f > TOP] = 0.0
    z = np.fft.irfft(spec, len(v) * OVER)[::OVER][pad:pad + pre]
    return np.concatenate([z, lp])


def soften(y: np.ndarray, pre: int, loop: int) -> np.ndarray:
    """The attack's top brought down onto the loop's.  Above SOFT_HI the
    attack keeps SOFT_START of what it has over the loop's own level at the
    first instant, and none of it by the loop point (a raised cosine in
    time); under SOFT_LO nothing changes.  Nothing is ever raised.  The loop
    is returned as it came, so it stays exactly periodic."""
    n, hop = SOFT_N, SOFT_HOP
    u = np.concatenate([np.zeros(n), y[:pre]] + [y[pre:pre + loop]] * (4 * n // loop))
    win = np.hanning(n + 1)[:n]
    starts = range(0, len(u) - n + 1, hop)
    frames = np.array([np.fft.rfft(u[i:i + n] * win) for i in starts])
    f = np.fft.rfftfreq(n, 1.0 / RATE)
    centre = np.array([i + n / 2 - n for i in starts])          # in samples of y
    level = np.abs(frames[centre >= pre + n]).mean(axis=0)      # the loop's own spectrum
    x = np.clip((f - SOFT_LO) / (SOFT_HI - SOFT_LO), 0.0, 1.0)
    cross = x * x * (3.0 - 2.0 * x)                             # 0 under SOFT_LO .. 1 above SOFT_HI
    out, norm = np.zeros(len(u)), np.zeros(len(u))
    for k, i in enumerate(starts):
        t = min(max(centre[k] / pre, 0.0), 1.0)
        keep = SOFT_START * 0.5 * (1.0 + np.cos(np.pi * t))
        mag = np.abs(frames[k])
        want = level + np.maximum(mag - level, 0.0) * keep
        gain = np.where(mag > level, want / np.maximum(mag, 1e-12), 1.0)
        gain = 1.0 + cross * (gain - 1.0)
        out[i:i + n] += np.fft.irfft(frames[k] * gain, n) * win
        norm[i:i + n] += win * win
    z = out[n:n + pre] / norm[n:n + pre]
    return np.concatenate([z, y[pre:pre + loop]])


def build(name: str, lib: Path, **over) -> tuple[np.ndarray, int]:
    """(samples, loop point)."""
    v = dict(VOICES[name], **over)
    y, pre = LV.pitched(SRC, lib)
    loop = len(y) - pre
    assert pre % 16 == 0 and loop == PERIOD
    y = y / np.abs(y).max()
    if v["drive"]:
        y = saturate(y, pre, loop, v["drive"])
    if v["mute"]:
        fc = v["mute"]
        y = LV.unrolled_filter(y, pre, loop, lambda f: 1.0 / np.sqrt(1.0 + (f / fc) ** 2))
    scale = PEAK * 10.0 ** (v["level_db"] / 20.0) / np.abs(y).max()
    if v["soften"]:
        # (scaled as the unsoftened tone is, so that a note is as loud on it)
        y = soften(y, pre, loop)
        assert np.abs(y).max() * scale <= PEAK
    y = y * scale
    return np.round(y).astype("<i2"), pre


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("assets/audio/library")
    for name in VOICES:
        y, pre = build(name, out)
        with wave.open(str(out / f"{name}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(y.tobytes())
        print(f"{name:10s} {len(y):5d} samples, loop at {pre:5d} ({len(y) - pre} long), "
              f"freq {RATE / PERIOD:g} Hz, {len(y) // 16 * 9} B of BRR")
    return 0


if __name__ == "__main__":
    sys.exit(main())
