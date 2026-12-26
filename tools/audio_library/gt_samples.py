#!/usr/bin/env python3
"""Synthesise every instrument / drum / effect sample of the SUPERFORGE GT
audio project -- numpy + the standard library only.

Provenance: every byte of every wav is computed by this script from the
constants below.  Nothing is sampled, recorded, downloaded or ripped.  The
only stochastic source is `numpy.random.RandomState` (the frozen legacy
Mersenne-Twister stream) with fixed seeds, so re-running reproduces the
wavs byte-for-byte:

    python3 tools/audio_library/gt_samples.py assets/audio/library/gt

Output: 16-bit mono PCM wavs.  The header rate is nominal (tad-compiler
reads the sample data only); what matters is the PERIOD in samples, because
an instrument's `freq` in the project file is `32000 / period`.

Design rules that shaped the set
--------------------------------
* BRR stores 16 samples in 9 bytes, and a loop must start and end on a
  16-sample block.  Every pitched wave here has a period of 128, 64 or 32
  samples (250 / 500 / 1000 Hz at 32 kHz).  Those are octaves of each other,
  so every such instrument is in tune with every other AND they all share one
  run of the driver's 256-entry pitch table.
* "Attack + loop": a pitched sample is a short evolving attack (bright
  partials dying away, the way a struck or plucked string behaves) followed
  by a loop of exactly one or two periods.  Each partial's level is FROZEN
  from the loop point on, so the loop is exactly periodic and cannot click.
  The envelope (ADSR) is the driver's job, not the sample's.
* Chord samples: one voice plays a whole four-note jazz voicing.  The four
  tones are in just ratios, written as whole numbers of cycles in the loop
  (major seventh 8:10:12:15, minor seventh 10:12:15:18, half-diminished
  5:6:7:9, quartal 9:12:16:20), with the lowest tone on a 128-sample period.
  Eight voices -- six once the sound effects take theirs -- go a great deal
  further when harmony costs one voice instead of four.
* The string pad is two saws a few cents apart, 64 and 65 cycles in one
  2048-sample loop: the beat between them is the chorus, and it loops.
* Drums are one-shots at a stated native rate (see RATES); the cymbal is a
  4096-sample loop of spectrally shaped noise built in the frequency domain,
  so it is periodic by construction and an envelope turns it into a closed
  hat, an open hat or a crash.
* Peak level is 0.72 of full scale (0.60 for the noisy ones): the S-DSP's
  Gaussian interpolator overflows on hot, fast-moving samples.
* Partials are limited so that the highest note an instrument is meant to
  play stays under the 16 kHz Nyquist limit (the DSP has no anti-alias
  filter when it plays a sample faster than it was stored).
* The three `_round` instruments are the leads of the front-end songs and
  of race_e and race_f.  A single-cycle wave has no fixed filter: its whole
  spectrum moves up with the note, so a saw that is right at 500 Hz has a
  fifth of its energy above 3 kHz an octave higher, where the hooks sit.
  They are the same three voices (saw, 25 % pulse, brass) with every partial
  h scaled by a further h^-0.5 -- half-way from a saw's 1/h to a triangle's
  1/h^2 -- and cut at 12 partials (the saw and pulse: nothing folds back
  below a fundamental of 1.3 kHz) or given a lower filter and 16 partials
  (the brass, which is played up to 1 kHz).
* The `_round` leads have a SOFT FRONT baked into the sample ("attack +
  loop", as above): the note speaks at about 70 % of its level, sags to
  about 60 %, and blooms to full over 16 cycles (12 for the brass), with the
  partials above the second coming in behind the first two.  The shape was
  set from measurements of a reference racing soundtrack's lead -- a sampled
  lead that reaches its level in two cycles, falls to half and is back by
  its sixteenth cycle, with no bright edge at the start -- and made a notch
  softer at the very front.  Envelope and slope were matched; no waveform
  was.  `lead_saw_quick` is the round saw as one bare cycle, for figures too
  fast for a bloom (sixteenths in the octave below the hooks).
"""
import struct
import sys
import wave
from pathlib import Path

import numpy as np

# TICK: ok — an audio sample rate in hertz; nothing here is indexed by video frames
NOMINAL_RATE = 32000
PEAK = 0.72
TAU = 2.0 * np.pi

# Native playback rates of the one-shot drums (Hz) -- the project file's
# `sample_rates` lists start with these.
RATES = {
    "kick": 16000,
    "snare": 18000,
    "tom": 16000,
    "clap": 16000,
    "hat_closed": 32000,
    "rim": 32000,
}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def rng(seed):
    return np.random.RandomState(seed)


def finish(x, peak=PEAK):
    """Scale to `peak` of full scale and quantise to int16."""
    x = np.asarray(x, dtype=np.float64)
    m = np.max(np.abs(x))
    assert m > 0
    q = np.round(x / m * peak * 32767.0)
    return q.astype(np.int16)


def write_wav(outdir, name, x, loop=None, period=None, note=""):
    assert len(x) % 16 == 0, (name, len(x))
    if loop is not None:
        assert loop % 16 == 0, (name, loop)
    path = outdir / f"{name}.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(NOMINAL_RATE)
        w.writeframes(struct.pack(f"<{len(x)}h", *[int(v) for v in x]))
    brr = len(x) // 16 * 9
    lp = "one-shot" if loop is None else f"loop@{loop}"
    pr = "" if period is None else f" period {period}"
    print(f"  {name + '.wav':20s} {len(x):5d} samples {brr:5d} B BRR  {lp}{pr}  {note}")
    return brr


def additive(total, loop_start, period, partials, phases=None):
    """Sum of harmonics with per-harmonic time envelopes.

    partials: list of (harmonic_number, start_level, held_level, tau_samples).
    The level moves exponentially from start to held with time constant tau
    and is frozen from `loop_start` on, which makes [loop_start, total)
    exactly periodic when it is a whole number of periods long.
    """
    assert (total - loop_start) % period == 0
    t = np.arange(total, dtype=np.float64)
    tc = np.minimum(t, float(loop_start))
    x = np.zeros(total)
    for i, (h, a0, a1, tau) in enumerate(partials):
        env = a1 + (a0 - a1) * np.exp(-tc / tau)
        ph = 0.0 if phases is None else phases[i]
        x += env * np.sin(TAU * h * t / period + ph)
    return x


def fade_in(x, n):
    x = x.copy()
    x[:n] *= np.linspace(0.0, 1.0, n, endpoint=False)
    return x


def fade_out(x, n):
    x = x.copy()
    x[-n:] *= np.linspace(1.0, 0.0, n)
    return x


def shaped_noise(n, shape, seed):
    """Periodic noise of length n: random phases under a spectral envelope.

    `shape(k)` gives the magnitude of bin k (cycles per n samples).  Built in
    the frequency domain, so it loops perfectly at n.
    """
    r = rng(seed)
    bins = n // 2 + 1
    k = np.arange(bins, dtype=np.float64)
    mag = shape(k)
    mag[0] = 0.0
    ph = r.uniform(0.0, TAU, bins)
    spec = mag * np.exp(1j * ph)
    spec[-1] = 0.0
    return np.fft.irfft(spec, n)


def rotate_to_zero(x):
    """Rotate a loop so it starts on a rising zero crossing."""
    s = np.sign(x)
    idx = np.where((s[:-1] <= 0) & (s[1:] > 0))[0]
    return np.roll(x, -int(idx[0]) - 1) if len(idx) else x


def one_pole_lp(x, a):
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc += a * (v - acc)
        y[i] = acc
    return y


# --------------------------------------------------------------------------
# single-cycle waves (lead / organ / utility)
# --------------------------------------------------------------------------
def cycle(period, harmonics):
    """One period from (harmonic, amplitude) pairs, all sine-phase, so the
    cycle starts at zero."""
    t = np.arange(period, dtype=np.float64)
    x = np.zeros(period)
    for h, a in harmonics:
        x += a * np.sin(TAU * h * t / period)
    return x


def lead_saw():
    # band-limited saw, 20 harmonics, the top ones rolled off a little
    return cycle(64, [(h, (1.0 / h) * (1.0 if h < 12 else 0.6)) for h in range(1, 21)])


def lead_pulse():
    # band-limited 25% pulse, mean removed (no cosine DC term), 18 harmonics
    t = np.arange(64, dtype=np.float64)
    x = np.zeros(64)
    for h in range(1, 19):
        a = (2.0 / (h * np.pi)) * np.sin(np.pi * h * 0.25)
        x += a * np.cos(TAU * h * (t - 8.0) / 64.0)
    return rotate_to_zero(x)


ROUND_TILT = 0.5        # extra spectral tilt of the `_round` leads: h ** -0.5
ROUND_PARTIALS = 12     # 12 * 1333 Hz = 16 kHz: clean up to E6
BLOOM_CYCLES = 16       # the soft front of the saw and pulse leads, in cycles
# (position in the front 0..1, level): speak, sag, bloom.  Cosine-eased.
BLOOM_SHAPE = ((0.0, 0.0), (0.09, 0.72), (0.40, 0.58), (1.0, 1.0))
BLOOM_UPPER = 0.40      # the partials above the second start this far down


def bloom(pos):
    """Level of the two lowest partials at `pos` (0 = first sample, 1 = the
    loop point, where it is exactly 1 and stays there)."""
    pos = np.clip(np.asarray(pos, dtype=np.float64), 0.0, 1.0)
    out = np.ones_like(pos)
    for (x0, y0), (x1, y1) in zip(BLOOM_SHAPE[:-1], BLOOM_SHAPE[1:]):
        m = (pos >= x0) & (pos < x1)
        u = (pos[m] - x0) / (x1 - x0)
        out[m] = y0 + (y1 - y0) * 0.5 * (1.0 - np.cos(np.pi * u))
    return out


def bloom_upper(pos):
    """Level of partials 3 and up: the bloom, times an opening from
    BLOOM_UPPER to 1 (smoothstep), so the front has no bright edge."""
    pos = np.clip(np.asarray(pos, dtype=np.float64), 0.0, 1.0)
    return bloom(pos) * (BLOOM_UPPER + (1.0 - BLOOM_UPPER) * pos * pos * (3.0 - 2.0 * pos))


def soft_front(period, cycles, partials):
    """`cycles` periods of front followed by one period of loop.
    partials: (harmonic, amplitude, phase offset in samples, cosine?)."""
    total = (cycles + 1) * period
    t = np.arange(total, dtype=np.float64)
    pos = t / float(cycles * period)
    lo, hi = bloom(pos), bloom_upper(pos)
    x = np.zeros(total)
    for h, a, shift, cosine in partials:
        ph = TAU * h * (t - shift) / period
        x += a * (lo if h <= 2 else hi) * (np.cos(ph) if cosine else np.sin(ph))
    return x


def lead_saw_quick():
    # the round saw as a bare cycle: slope 1/h^1.5, 12 partials.  For fast figures.
    return cycle(64, [(h, h ** -(1.0 + ROUND_TILT)) for h in range(1, ROUND_PARTIALS + 1)])


def lead_saw_round():
    # the same wave behind a soft front: 16 cycles of bloom, then one cycle of loop
    return soft_front(64, BLOOM_CYCLES, [(h, h ** -(1.0 + ROUND_TILT), 0.0, False)
                                         for h in range(1, ROUND_PARTIALS + 1)])


def lead_pulse_round():
    # the 25% pulse with the extra tilt and the 12-partial limit, behind the same front
    return soft_front(64, BLOOM_CYCLES, [
        (h, (2.0 / (h * np.pi)) * np.sin(np.pi * h * 0.25) * h ** -ROUND_TILT, 8.0, True)
        for h in range(1, ROUND_PARTIALS + 1)])


def lead_soft():
    # mellow horn-like tone: steep rolloff, a little 3rd for body
    return cycle(64, [(1, 1.0), (2, 0.42), (3, 0.30), (4, 0.12), (5, 0.09),
                      (6, 0.04), (7, 0.03), (8, 0.015)])


def organ():
    # drawbar organ: 16' 8' 5 1/3' 4' 2 2/3' 2'
    return cycle(128, [(1, 0.80), (2, 1.00), (3, 0.55), (4, 0.50),
                       (6, 0.28), (8, 0.22), (12, 0.06)])


def sine():
    return cycle(32, [(1, 1.0)])


# --------------------------------------------------------------------------
# basses (period 128, attack + loop)
# --------------------------------------------------------------------------
def bass_finger():
    # plucked a fifth of the way along the string: comb at every 5th harmonic
    parts = []
    for h in range(1, 15):
        comb = abs(np.sin(np.pi * h / 5.0)) + 0.08
        a0 = comb / h ** 0.9
        a1 = a0 * (1.0 / (1.0 + 0.9 * (h - 1) ** 1.4))
        parts.append((h, a0, a1, 1500.0 / h ** 0.7))
    x = additive(2048, 1792, 128, parts)
    thump = one_pole_lp(rng(11).uniform(-1, 1, 2048), 0.08) * np.exp(-np.arange(2048) / 70.0)
    return fade_in(x + 0.35 * thump * np.max(np.abs(x)), 8)


def bass_slap():
    # bright, percussive: many harmonics that collapse quickly
    parts = []
    for h in range(1, 27):
        a0 = 1.0 / h ** 0.55
        a1 = (1.0 / h ** 1.5) * (1.0 if h < 8 else 0.4)
        parts.append((h, a0, a1, 420.0 / h ** 0.35))
    x = additive(2048, 1792, 128, parts)
    snap = rng(12).uniform(-1, 1, 2048) * np.exp(-np.arange(2048) / 28.0)
    return fade_in(x + 0.22 * snap * np.max(np.abs(x)), 4)


def bass_synth():
    # saw through a resonant low-pass that closes during the attack
    total, loop = 2048, 1920
    t = np.arange(total, dtype=np.float64)
    tc = np.minimum(t, float(loop))
    cutoff = 5.0 + 20.0 * np.exp(-tc / 520.0)
    x = np.zeros(total)
    for h in range(1, 33):
        lp = 1.0 / np.sqrt(1.0 + (h / cutoff) ** 6)
        res = 1.0 + 1.4 * np.exp(-((h - cutoff) / 1.6) ** 2)
        x += (1.0 / h) * lp * res * np.sin(TAU * h * t / 128.0)
    return fade_in(x, 4)


# --------------------------------------------------------------------------
# keys, bell, brass, guitar (attack + loop)
# --------------------------------------------------------------------------
def ep():
    # tine electric piano: sine body, a bell partial that rings off
    parts = [(1, 1.00, 1.00, 1.0), (2, 0.42, 0.16, 600.0), (3, 0.20, 0.05, 420.0),
             (4, 0.10, 0.015, 300.0), (7, 0.34, 0.0, 240.0), (11, 0.16, 0.0, 90.0)]
    return fade_in(additive(1152, 1024, 64, parts), 4)


def bell():
    # vibraphone / glock bar: fundamental, the 4x overtone and a short clang
    parts = [(1, 1.00, 1.00, 1.0), (4, 0.50, 0.035, 330.0), (10, 0.22, 0.0, 100.0),
             (3, 0.10, 0.02, 500.0), (13, 0.08, 0.0, 50.0)]
    return fade_in(additive(1088, 1024, 64, parts), 4)


def brass():
    # the low-pass opens fast, overshoots, settles: the brass "blat"
    total, loop = 1792, 1536
    t = np.arange(total, dtype=np.float64)
    tc = np.minimum(t, float(loop))
    cutoff = 2.5 + 15.0 * (1.0 - np.exp(-tc / 170.0)) - 5.0 * (1.0 - np.exp(-tc / 700.0))
    r = rng(21)
    x = np.zeros(total)
    for h in range(1, 29):
        lp = 1.0 / np.sqrt(1.0 + (h / cutoff) ** 4)
        ph = 0.0 if h < 3 else r.uniform(-0.5, 0.5)
        x += (1.0 / h ** 0.85) * lp * np.sin(TAU * h * t / 128.0 + ph)
    return fade_in(x, 24)


def brass_round():
    # brass() with the extra tilt and 16 partials instead of 28, and a soft
    # front in place of the "blat": the filter opens steadily to where it used
    # to settle (no overshoot) while the level blooms over the 12 cycles
    # before the loop.  Same length and loop point as brass().
    total, loop = 1792, 1536
    t = np.arange(total, dtype=np.float64)
    pos = np.minimum(t, float(loop)) / float(loop)
    held = 2.2 + 9.3 * (1.0 - np.exp(-loop / 170.0)) - 3.5 * (1.0 - np.exp(-loop / 700.0))
    cutoff = 3.0 + (held - 3.0) * pos * pos * (3.0 - 2.0 * pos)
    level = bloom(pos)
    r = rng(21)
    x = np.zeros(total)
    for h in range(1, 17):
        lp = 1.0 / np.sqrt(1.0 + (h / cutoff) ** 4)
        ph = 0.0 if h < 3 else r.uniform(-0.5, 0.5)
        x += (1.0 / h ** (0.85 + ROUND_TILT)) * lp * level * np.sin(TAU * h * t / 128.0 + ph)
    return x


def guitar_mute():
    # palm-muted single note: a bright pick that is nearly a sine 30 ms later
    parts = []
    for h in range(1, 19):
        a0 = (abs(np.sin(np.pi * h / 7.0)) + 0.1) / h ** 0.6
        a1 = a0 * (1.0 if h == 1 else 0.5 / h ** 1.6)
        parts.append((h, a0, a1, 260.0 / h ** 0.5))
    x = additive(1152, 1024, 128, parts)
    pick = rng(31).uniform(-1, 1, 1152) * np.exp(-np.arange(1152) / 18.0)
    return fade_in(x + 0.25 * pick * np.max(np.abs(x)), 4)


def gtr_power():
    """Overdriven root + fifth.  Two saws, 2 and 3 cycles in a 256-sample
    loop, through a soft clipper.  Every distortion product is a multiple of
    1/256, so the result still loops; it is computed 8x oversampled and
    band-limited in the frequency domain so the clipper cannot alias."""
    n, over = 256, 8
    t = np.arange(n * over, dtype=np.float64) / over

    def saw(cycles):
        s = np.zeros(n * over)
        for h in range(1, 17):
            s += np.sin(TAU * h * cycles * t / n) / h
        return s

    clean = saw(2) + 0.8 * saw(3)

    def drive(g):
        y = np.tanh(g * clean / np.max(np.abs(clean)))
        spec = np.fft.rfft(y)
        keep = np.zeros(n // 2 + 1, dtype=complex)
        top = 56                       # cycles per 256: 7 kHz at unity pitch
        keep[:top] = spec[:top] / over
        keep[top - 8:top] *= np.linspace(1.0, 0.0, 8)
        return np.fft.irfft(keep, n)

    attack, loop = drive(6.0), drive(2.6)
    attack *= np.max(np.abs(loop)) / np.max(np.abs(attack)) * 1.15
    w = np.linspace(0.0, 1.0, n) ** 0.5
    first = attack * (1.0 - w) + loop * w      # crossfade attack into the loop
    return fade_in(np.concatenate([first, loop]), 4)


# --------------------------------------------------------------------------
# chord voicings (lowest tone on a 128-sample period)
# --------------------------------------------------------------------------
def chord(cycles, loop_len, seed):
    assert all(loop_len * 1.0 / c == loop_len / c for c in cycles)
    assert loop_len % 16 == 0 and loop_len % cycles[0] == 0
    assert loop_len // cycles[0] == 128, "lowest tone must have a 128-sample period"
    total = loop_len * 2
    t = np.arange(total, dtype=np.float64)
    tc = np.minimum(t, float(loop_len))
    r = rng(seed)
    x = np.zeros(total)
    for i, c in enumerate(cycles):
        level = 1.0 - 0.07 * i                 # upper tones a touch softer
        for h, a0, a1, tau in [(1, 1.00, 1.00, 1.0), (2, 0.36, 0.13, 520.0),
                               (3, 0.15, 0.04, 380.0), (6, 0.20, 0.0, 200.0)]:
            env = a1 + (a0 - a1) * np.exp(-tc / tau)
            x += level * env * np.sin(TAU * h * c * t / loop_len + r.uniform(0.0, TAU))
    return fade_in(x, 12)


# --------------------------------------------------------------------------
# string pad (two detuned saws in one loop)
# --------------------------------------------------------------------------
STRINGS_LOOP = 2048
STRINGS_CYCLES = (64, 65)
STRINGS_FREQ = 32000.0 * (sum(STRINGS_CYCLES) / 2.0) / STRINGS_LOOP      # 1007.8125


def strings():
    t = np.arange(STRINGS_LOOP, dtype=np.float64)
    r = rng(41)
    x = np.zeros(STRINGS_LOOP)
    for c in STRINGS_CYCLES:
        for h in range(1, 13):
            lp = 1.0 / np.sqrt(1.0 + (h / 7.0) ** 4)
            x += (1.0 / h) * lp * np.sin(TAU * h * c * t / STRINGS_LOOP + r.uniform(0.0, TAU))
    return rotate_to_zero(x)


# --------------------------------------------------------------------------
# drums
# --------------------------------------------------------------------------
def kick():
    sr, n = RATES["kick"], 2048
    t = np.arange(n) / sr
    f = 47.0 + 120.0 * np.exp(-t / 0.016)
    ph = TAU * np.cumsum(f) / sr
    body = np.sin(ph) * np.exp(-t / 0.050)
    click = one_pole_lp(rng(51).uniform(-1, 1, n), 0.5) * np.exp(-t / 0.0022)
    x = np.tanh(1.6 * (body + 0.30 * click))
    return fade_out(fade_in(x, 3), 256)


def snare():
    sr, n = RATES["snare"], 2880
    t = np.arange(n) / sr
    tone = (np.sin(TAU * 186.0 * t) + 0.6 * np.sin(TAU * 331.0 * t)) * np.exp(-t / 0.034)
    hz = np.arange(n // 2 + 1) * sr / n
    noise = shaped_noise(n, lambda k: np.clip((hz - 700.0) / 1500.0, 0.0, 1.0)
                         * (1.0 / (1.0 + (hz / 6500.0) ** 4)), 52)
    noise = noise / np.max(np.abs(noise)) * np.exp(-t / 0.050)
    x = 0.75 * tone + 1.0 * noise
    return fade_out(fade_in(x, 3), 400)


def tom():
    sr, n = RATES["tom"], 2560
    t = np.arange(n) / sr
    f = 98.0 + 70.0 * np.exp(-t / 0.028)
    ph = TAU * np.cumsum(f) / sr
    body = (np.sin(ph) + 0.25 * np.sin(1.59 * ph)) * np.exp(-t / 0.060)
    stick = one_pole_lp(rng(53).uniform(-1, 1, n), 0.4) * np.exp(-t / 0.003)
    return fade_out(fade_in(body + 0.3 * stick, 3), 320)


def clap():
    sr, n = RATES["clap"], 1920
    t = np.arange(n) / sr
    hz = np.arange(n // 2 + 1) * sr / n
    noise = shaped_noise(n, lambda k: np.exp(-((hz - 1900.0) / 1300.0) ** 2) + 0.15
                         * (hz > 900.0), 54)
    noise /= np.max(np.abs(noise))
    env = np.zeros(n)
    for start, gain in [(0.0, 0.8), (0.010, 0.9), (0.021, 1.0)]:
        m = t >= start
        env[m] = np.maximum(env[m], gain * np.exp(-(t[m] - start) / 0.006))
    m = t >= 0.021
    env[m] = np.maximum(env[m], 0.8 * np.exp(-(t[m] - 0.021) / 0.035))
    return fade_out(fade_in(noise * env, 3), 256)


def hat_closed():
    n = 768
    t = np.arange(n) / 32000.0
    hz = np.arange(n // 2 + 1) * 32000.0 / n
    noise = shaped_noise(n, lambda k: np.clip((hz - 5000.0) / 3000.0, 0.0, 1.0), 55)
    noise /= np.max(np.abs(noise))
    return fade_out(fade_in(noise * np.exp(-t / 0.0065), 2), 96)


def cymbal():
    """4096-sample loop: shaped noise plus a cluster of inharmonic partials.
    Periodic by construction (everything is a whole number of cycles)."""
    n = 4096
    hz = np.arange(n // 2 + 1) * 32000.0 / n
    x = shaped_noise(n, lambda k: np.clip((hz - 3200.0) / 2500.0, 0.0, 1.0)
                     * (1.0 / (1.0 + (hz / 12500.0) ** 6)), 56)
    x /= np.max(np.abs(x))
    r = rng(57)
    t = np.arange(n, dtype=np.float64)
    ring = np.zeros(n)
    for c in [417, 541, 613, 733, 811, 947, 1069, 1187, 1319, 1433]:
        ring += r.uniform(0.5, 1.0) * np.sin(TAU * c * t / n + r.uniform(0.0, TAU))
    ring /= np.max(np.abs(ring))
    return rotate_to_zero(x + 0.45 * ring)


def rim():
    n = 480
    t = np.arange(n) / 32000.0
    x = (np.sin(TAU * 1720.0 * t) + 0.7 * np.sin(TAU * 2610.0 * t + 0.6)
         + 0.4 * np.sin(TAU * 4180.0 * t)) * np.exp(-t / 0.0032)
    return fade_out(fade_in(x, 2), 64)


# --------------------------------------------------------------------------
# sound-effect sources
# --------------------------------------------------------------------------
# The engine voices (twenty looped samples, five families x four variants)
# are synthesised by tools/fgt/engine_voices.py, which holds them beside the
# per-car data that plays them; main() below writes them with the rest.


def squeal():
    """Tyre squeal: two narrow noise bands (about 1.15 and 2.4 kHz at unity
    pitch) with one dominant partial, so it reads as a pitched screech with
    a rough edge."""
    n = 1024
    k0, k1 = 37.0, 77.0

    def shape(k):
        return (np.exp(-((k - k0) / 2.2) ** 2) + 0.45 * np.exp(-((k - k1) / 4.0) ** 2)
                + 0.03 * (k > 20) * (k < 200))

    x = shaped_noise(n, shape, 63)
    x /= np.max(np.abs(x))
    t = np.arange(n, dtype=np.float64)
    x += 0.7 * np.sin(TAU * 37 * t / n)
    return rotate_to_zero(x)


def rumble():
    """Low rumble for grass, gravel and kerbs: noise that falls off above a
    few hundred hertz, 2048-sample loop."""
    n = 2048
    x = shaped_noise(n, lambda k: (k >= 2) / (1.0 + (k / 14.0) ** 2.2), 64)
    return rotate_to_zero(x)


# --------------------------------------------------------------------------
# the ones the game's songs play. The rest of what this script can make (first
# versions the library replaced, two sound-effect loops) is not kept here:
# add a name to write its file
KEPT = {"bell", "clap", "cymbal", "guitar_mute", "hat_closed", "lead_pulse", "rim", "sine", "strings", "tom"}


def main() -> int:
    outdir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("assets/audio/library/gt")
    outdir.mkdir(parents=True, exist_ok=True)
    print(f"gt_samples -> {outdir}")
    total = 0

    def w(name, x, loop=None, period=None, peak=PEAK, note=""):
        nonlocal total
        if name not in KEPT:
            return
        total += write_wav(outdir, name, finish(x, peak), loop, period, note)

    # single cycles
    w("lead_saw", lead_saw(), 0, 64)
    w("lead_pulse", lead_pulse(), 0, 64)
    w("lead_soft", lead_soft(), 0, 64)
    w("organ", organ(), 0, 128)
    w("sine", sine(), 0, 32)
    # basses
    w("bass_finger", bass_finger(), 1792, 128)
    w("bass_slap", bass_slap(), 1792, 128)
    w("bass_synth", bass_synth(), 1920, 128)
    # keys / bell / brass / guitar
    w("ep", ep(), 1024, 64)
    w("bell", bell(), 1024, 64)
    w("brass", brass(), 1536, 128)
    w("guitar_mute", guitar_mute(), 1024, 128)
    w("gtr_power", gtr_power(), 256, 128, note="root+fifth, loop 256")
    # chords
    w("chord_maj7", chord((8, 10, 12, 15), 1024, 71), 1024, 128, note="8:10:12:15")
    w("chord_m7", chord((10, 12, 15, 18), 1280, 72), 1280, 128, note="10:12:15:18")
    w("chord_m7b5", chord((5, 6, 7, 9), 640, 73), 640, 128, note="5:6:7:9")
    w("chord_quartal", chord((9, 12, 16, 20), 1152, 74), 1152, 128, note="9:12:16:20")
    # pad
    w("strings", strings(), 0, None, peak=0.66, note=f"freq {STRINGS_FREQ}")
    # drums
    w("kick", kick(), note=f"native {RATES['kick']} Hz")
    w("snare", snare(), peak=0.66, note=f"native {RATES['snare']} Hz")
    w("tom", tom(), note=f"native {RATES['tom']} Hz")
    w("clap", clap(), peak=0.62, note=f"native {RATES['clap']} Hz")
    w("hat_closed", hat_closed(), peak=0.55, note="native 32000 Hz")
    w("cymbal", cymbal(), 0, None, peak=0.55, note="noise loop")
    w("rim", rim(), note="native 32000 Hz")
    # sound-effect sources
    w("squeal", squeal(), 0, None, peak=0.62)
    w("rumble", rumble(), 0, None, peak=0.66)
    # the round leads (added after the first 28, which are unchanged)
    w("lead_saw_round", lead_saw_round(), BLOOM_CYCLES * 64, 64, note="saw 1/h^1.5, 12 partials, soft front")
    w("lead_pulse_round", lead_pulse_round(), BLOOM_CYCLES * 64, 64, note="25% pulse, tilted, soft front")
    w("brass_round", brass_round(), 1536, 128, note="brass, lower filter, 16 partials, soft front")
    w("lead_saw_quick", lead_saw_quick(), 0, 64, note="the round saw, one bare cycle")
    print(f"  total {total} B of BRR")
    return 0


if __name__ == "__main__":
    sys.exit(main())
