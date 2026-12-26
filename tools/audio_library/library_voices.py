#!/usr/bin/env python3
"""The title theme's library voices: re-pitch / re-rate the instrument
library's BRR samples onto SUPERFORGE GT's sample grid.

    python3 tools/audio_library/library_voices.py assets/audio/library

Provenance.  The inputs are `assets/audio/library/src/*.brr`: byte copies
of samples from the project's synthesised instrument library (every one
computed from numbers by that library's recipes; nothing is sampled, recorded,
downloaded or ripped -- `assets/audio/library/NOTES.md` has the list and
the md5s).  This script decodes them and writes 16-bit mono wavs that
tad-compiler encodes like every other sample in the project.  numpy + the
standard library, no random source: re-running reproduces the wavs byte for
byte (on the numpy they were made with; the sinc and the FFT are floating
point).

Why they are not used as they are
---------------------------------
* The pitch table.  The driver has ONE 256-entry pitch table for every
  instrument in the project, and an instrument whose `freq` is not an octave
  of 250 Hz needs a run of its own (12 entries an octave).  The library's
  loops close on whole cycles at whatever pitch that gives (262.295 Hz,
  220.690 Hz, 82.192 Hz); 123 entries are in use and three such runs do not
  fit.  Each pitched voice is therefore re-pitched, band-limited, so that one
  cycle of its loop is exactly 128 (250 Hz) or 64 (500 Hz) or 256 (125 Hz)
  samples: it shares the run every other instrument uses, and costs nothing.
* The saxophone keeps its formant: a straight re-pitch from 220.69 to 500 Hz
  would carry its spectral envelope up 2.27x with it (at G5, 38 % of the
  energy above 3 kHz); the envelope is put back where the library's sample has
  it (`formant`), which is what a reed does and what keeps the lead round.
* The organ is overdriven (`drive`): the library's sample is the clean
  drawbar tone, and this voice is the one played hard through a valve amp.
* One cycle.  At its own pitch a library loop is 3 to 16 cycles long, because
  it has to end on a 16-sample block; nothing but BRR noise differs between
  the cycles (40 to 45 dB under the tone, measured).  On the grid a cycle IS a
  whole number of blocks, so each loop here is one cycle (the organ's two: its
  lowest drawbar is an octave under the note), the average of the library's.
* The S-DSP plays a sample at up to 4x its stored rate, so a voice's `freq`
  also has to sit under the notes it plays (the lead reaches C6: 500 Hz).
* Audio RAM.  Every sample of the project is in memory under every song, and
  the tightest song left 9,048 B.  The two drums are one-shots stored at
  32 kHz in the library; they are stored here at a lower rate: the kick at
  12 kHz (0.01 % of its energy is above 6 kHz), the snare at 24 kHz (0.1 %
  above 12 kHz) and closed at 112 ms, where it is 40 dB under its strike.

The loop is resampled so it stays EXACTLY periodic: output sample n reads the
source at  t = pre + (n - pre') * (loop / loop'),  through a Kaiser-windowed
sinc whose cutoff is the lower of the two Nyquist limits, over the source with
its loop unrolled.  n = pre' lands on the loop's first sample, and loop'
output samples span exactly one source loop.
"""
from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

RATE = 32000
PEAK = 0.72 * 32767          # gen_audio_samples.py's ceiling (the Gaussian interpolator)

DRIVE = 2.2                  # the organ's overdrive: tanh(DRIVE * x), x at +-1 full scale
TOP = 4000.0                 # ...and the limit of what it adds, at the stored pitch
SAX_TOP = 6600.0             # the saxophone's last partial at the stored pitch (D6 is 2.35x)
CLARINET_SOFT = (1200.0, 2)  # the soft clarinet: 1/sqrt(1 + (f/1200)^4) at the stored pitch

# name -> the library sample it is made from, and how.
#   pitched: base_hz and cycles are the library manifest's (loop_samples *
#            base_hz / 32000 = cycles); period is the new cycle in samples;
#            keep is how many cycles the new loop holds (see "One cycle").
#   drum:    rate is the rate the wav is stored at (the project's
#            sample_rates[0] plays it at its own pitch); keep_ms / fade_ms
#            close the tail.
VOICES = {
    "lib_organ": dict(src="rock_organ", base_hz=262.295, cycles=8, period=128, keep=2, drive=DRIVE, top=TOP),
    "lib_sax": dict(src="saxophone", base_hz=220.690, cycles=16, period=64, keep=1, formant=True),
    # the garage's lead and arpeggio: the clarinet PLAYED SOFTLY (`soft`).
    # The same straight re-pitch 233.577 -> 500 Hz as the swap's clarinet.brr
    # (keeping its formant would make it reedier: the library's clarinet is
    # strongest at 2-3 kHz), then a gentle low-pass at the stored pitch.
    "lib_clarinet": dict(src="clarinet", base_hz=233.577, cycles=16, period=64, keep=1,
                         soft=CLARINET_SOFT),
    "lib_slap": dict(src="slap_bass", base_hz=82.192, cycles=3, period=256, keep=1),
    "lib_gtr": dict(src="distortion_guitar", base_hz=196.319, cycles=16, period=128, keep=1),
    "lib_kick": dict(src="kick", rate=12000, keep_ms=None, fade_ms=0),
    "lib_snare": dict(src="snare", rate=24000, keep_ms=112, fade_ms=20),
}


def brr_decode(blocks: bytes, p1: int = 0, p2: int = 0) -> tuple[np.ndarray, int, int]:
    """Decode BRR blocks as the S-DSP does. Returns (samples, p1, p2): the
    samples as the DSP holds them (15-bit, doubled) and the filter state."""
    out = []
    for b in range(0, len(blocks), 9):
        head = blocks[b]
        shift, filt = head >> 4, (head >> 2) & 3
        for i in range(16):
            byte = blocks[b + 1 + i // 2]
            s = (byte >> 4) if i % 2 == 0 else (byte & 15)
            if s >= 8:
                s -= 16
            if shift <= 12:
                s = (s << shift) >> 1
            else:
                s = -2048 if s < 0 else 0
            q2 = p2 >> 1
            if filt == 1:
                s += (p1 >> 1) + ((-p1) >> 5)
            elif filt == 2:
                s += p1 - q2 + (q2 >> 4) + ((p1 * -3) >> 6)
            elif filt == 3:
                s += p1 - q2 + ((p1 * -13) >> 7) + ((q2 * 3) >> 4)
            s = max(-32768, min(32767, s))
            s = ((s << 1) & 0xFFFF)
            if s >= 0x8000:
                s -= 0x10000
            p2, p1 = p1, s
            out.append(s)
    return np.array(out, dtype=np.float64), p1, p2


def load(name: str, src_dir: Path, looped: bool) -> tuple[np.ndarray, int, int]:
    """(pcm with the loop unrolled three more times, pre, loop) of a library
    sample; pre = loop = 0 for a one-shot."""
    data = (src_dir / f"{name}.brr").read_bytes()
    if not looped:
        assert len(data) % 9 == 0, name
        return brr_decode(data)[0], 0, 0
    lp = data[0] | (data[1] << 8)
    body = data[2:]
    assert len(body) % 9 == 0 and lp % 9 == 0, name
    x, p1, p2 = brr_decode(body)
    pre = lp // 9 * 16
    loop = len(x) - pre
    parts = [x]
    for _ in range(3):
        y, p1, p2 = brr_decode(body[lp:], p1, p2)
        parts.append(y)
    # the loop as it REPEATS (its first pass can differ: the filter state
    # that enters it from the attack is not the state that re-enters it)
    assert np.abs(parts[-1] - parts[-2]).max() <= 2, f"{name}: the loop is not periodic"
    return np.concatenate(parts), pre, loop


def sinc_read(x: np.ndarray, t: np.ndarray, cutoff: float, half: int = 24) -> np.ndarray:
    """x at the (fractional) positions t, low-passed at cutoff (1.0 = the
    source's Nyquist). Zero outside x."""
    width = int(np.ceil(half / cutoff))
    base = np.floor(t).astype(int)
    k = np.arange(-width + 1, width + 1)
    idx = base[:, None] + k[None, :]
    d = t[:, None] - idx
    w = np.kaiser(2 * width + 1, 9.0)
    win = np.interp(d, np.linspace(-width, width, 2 * width + 1), w, left=0.0, right=0.0)
    h = cutoff * np.sinc(cutoff * d) * win
    ok = (idx >= 0) & (idx < len(x))
    return (h * np.where(ok, x[np.clip(idx, 0, len(x) - 1)], 0.0)).sum(axis=1)


def envelope(x: np.ndarray, pre: int, loop: int, cycles: int, base_hz: float):
    """The loop's spectral envelope: f -> level, through its harmonics
    (log level, linear in frequency; flat under the fundamental and past the
    last harmonic that is above the BRR noise)."""
    spec = np.abs(np.fft.rfft(x[pre:pre + loop]))[cycles::cycles]
    keep = spec > spec.max() * 10 ** (-50 / 20)
    last = int(np.nonzero(keep)[0].max()) + 1
    f = base_hz * np.arange(1, last + 1)
    lv = np.log(spec[:last])
    return lambda q: np.exp(np.interp(q, f, lv))


def unrolled_filter(y: np.ndarray, pre: int, loop: int, gain) -> np.ndarray:
    """A zero-phase filter (gain: Hz -> factor) over attack + loop, the loop
    left exactly periodic: the loop is filtered on its own harmonics, and the
    attack as the head of the attack followed by the loop unrolled."""
    u = np.concatenate([y[:pre]] + [y[pre:pre + loop]] * max(4, -(-4096 // loop)))
    pad = 2048
    spec = np.fft.rfft(np.concatenate([np.zeros(pad), u, np.zeros(pad)]))
    f = np.fft.rfftfreq(len(u) + 2 * pad, 1.0 / RATE)
    z = np.fft.irfft(spec * gain(f), len(u) + 2 * pad)[pad:pad + len(u)]
    lp = np.fft.irfft(np.fft.rfft(y[pre:pre + loop]) * gain(np.fft.rfftfreq(loop, 1.0 / RATE)), loop)
    return np.concatenate([z[:pre], lp])


def pitched(v: dict, src_dir: Path) -> tuple[np.ndarray, int]:
    x, pre, loop = load(v["src"], src_dir, True)
    assert abs(loop * v["base_hz"] / RATE - v["cycles"]) < 0.01, v["src"]
    loop2 = v["cycles"] * v["period"]
    step = loop / loop2                             # source samples per output sample
    pre2 = int(np.ceil(pre / step / 16)) * 16
    n = np.arange(pre2 + loop2, dtype=np.float64)
    y = sinc_read(x, pre + (n - pre2) * step, min(1.0, 1.0 / step))
    # One cycle. The library's loop is `cycles` cycles long only so that it
    # ends on a 16-sample block at its own pitch; on the grid one cycle does
    # (two for the organ, whose lowest drawbar is an octave under the note).
    # The cycles are averaged: what differs between them is BRR noise.
    loop2 = v["keep"] * v["period"]
    y = np.concatenate([y[:pre2], y[pre2:].reshape(-1, loop2).mean(axis=0)])
    ratio = (RATE / v["period"]) / v["base_hz"]
    if v.get("formant"):
        # Re-pitching moves the whole spectrum up with the note; a reed's
        # formant does not move. Put the envelope back where the library's
        # sample has it: every frequency f gets  E(f) / E(f / ratio), never
        # more than 1 (nothing is boosted).
        env = envelope(x, pre, loop, v["cycles"], v["base_hz"])
        y = unrolled_filter(y, pre2, loop2,
                            lambda f: np.minimum(1.0, env(f) / env(f / ratio)) * (f <= SAX_TOP))
    if v.get("soft"):
        # A reed played softly: the fundamental as it was, the overtones
        # lower the higher they are. The garage plays with no sound effects
        # over it, so its lead sits back (2-5 kHz: 2 % of the tone at C5,
        # 12 % at G5, where the swap's clarinet had 32 %). A single cycle
        # carries its spectrum up with the note, so the corner is at the
        # stored pitch: 1.2 kHz there is 2.4x the fundamental at every note.
        fc, order = v["soft"]
        y = unrolled_filter(y, pre2, loop2, lambda f: 1.0 / np.sqrt(1.0 + (f / fc) ** (2 * order)))
    if v.get("drive"):
        # A rock organ is played through an overdriven valve amplifier. A
        # memoryless tanh keeps the loop periodic; what it adds is cut at
        # `top` so the highest note (3.95x) stays under the 16 kHz limit.
        g = v["drive"]
        y = np.tanh(g * y / 32768.0) / np.tanh(g) * 32768.0
        y = unrolled_filter(y, pre2, loop2, lambda f: (f <= v["top"]).astype(float))
    return y, pre2


def drum(v: dict, src_dir: Path) -> tuple[np.ndarray, int]:
    x, _, _ = load(v["src"], src_dir, False)
    step = RATE / v["rate"]
    n = int(len(x) / step)
    if v["keep_ms"]:
        n = min(n, int(v["keep_ms"] * v["rate"] / 1000))
    n = (n + 15) // 16 * 16
    y = sinc_read(x, np.arange(n, dtype=np.float64) * step, min(1.0, 1.0 / step))
    k = int(v["fade_ms"] * v["rate"] / 1000)
    if k:
        y[-k:] *= np.cos(np.linspace(0, np.pi / 2, k)) ** 2
    return y, -1


def build(name: str, src_dir: Path) -> tuple[np.ndarray, int]:
    v = VOICES[name]
    y, pre = pitched(v, src_dir) if "period" in v else drum(v, src_dir)
    y = y * (PEAK / np.abs(y).max())
    return np.round(y).astype("<i2"), pre


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("assets/audio/library")
    for name, v in VOICES.items():
        y, pre = build(name, out / "src")
        with wave.open(str(out / f"{name}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(v.get("rate", RATE))
            w.writeframes(y.tobytes())
        brr = len(y) // 16 * 9
        if "period" in v:
            print(f"{name:10s} {v['src']:12s} {len(y):5d} samples, loop at {pre:5d}, "
                  f"freq {RATE / v['period']:g} Hz, {brr} B of BRR")
        else:
            print(f"{name:10s} {v['src']:12s} {len(y):5d} samples at {v['rate']} Hz, {brr} B of BRR")
    return 0


if __name__ == "__main__":
    sys.exit(main())
