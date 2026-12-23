#!/usr/bin/env python3
"""film_sound.py - the racing film's soundtrack, synthesised at 44.1 kHz stereo.

An original piece for the film, E minor, 172 BPM. Every sound is computed here from oscillators, plucked strings and noise; no recording.

    film_sound.py test OUT.wav       the moving test's 20 beats (7.0 s), with its effects
    film_sound.py full OUT.wav       the film (film_cut.py's list)
"""
import sys

import numpy as np
from scipy.signal import butter, lfilter, sosfilt

SR = 44100
BPM = 172.0
BEAT = 60 / BPM
R = np.random.RandomState(11)
N = {n: i for i, n in enumerate(["c", "c+", "d", "e-", "e", "f", "f+", "g", "a-", "a", "b-", "b"])}


def hz(n):
    """'g4' -> Hz (the song's octaves: o4 c = middle C)."""
    return 440 * 2 ** ((N[n[:-1]] + 12 * int(n[-1]) - 57) / 12)


def bp(x, lo, hi, o=2):
    return sosfilt(butter(o, [lo / (SR / 2), min(.98, hi / (SR / 2))], "band", output="sos"), x)


def lp(x, f, o=2):
    return sosfilt(butter(o, min(.98, f / (SR / 2)), output="sos"), x)


def hp(x, f, o=2):
    return sosfilt(butter(o, f / (SR / 2), "high", output="sos"), x)


def saw(f, n, ph=0.0):
    """band-limited (polyBLEP) saw; f a number or an array."""
    dt = np.broadcast_to(np.asarray(f, float) / SR, (n,))
    p = (np.cumsum(dt) + ph) % 1
    y = 2 * p - 1
    a = p < dt
    t = p[a] / dt[a]
    y[a] -= 2 * t - t * t - 1
    b = p > 1 - dt
    t = (p[b] - 1) / dt[b]
    y[b] -= t * t + 2 * t + 1
    return y


def env(n, a, d, s, r):
    """seconds; the release is inside n."""
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4)) * (s + (1 - s) * np.exp(-np.maximum(0, t - a) / d))
    k = int(r * SR)
    e[-k:] *= np.linspace(1, 0, k) if k < n else 1
    return e


class Mix:
    def __init__(self, sec):
        self.x = np.zeros((int(sec * SR) + SR * 3, 2))
        self.send = np.zeros_like(self.x)

    def add(self, y, t, vol=1.0, pan=0.0, rev=0.0):
        i = int(round(t * SR))
        if i < 0:
            y, i = y[-i:], 0
        n = min(len(y), len(self.x) - i)
        g = np.array([np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)]) * 1.414 * vol
        z = (y[:n, None] if y.ndim == 1 else y[:n]) * g
        self.x[i:i + n] += z
        self.send[i:i + n] += z * rev


def pluck(f, n, bright, damp, pick=.18):
    """a plucked string (Karplus-Strong), tuned by a fractional all-pass."""
    p = SR / f - .5
    L = int(p)
    fr = p - L
    e = lp(R.uniform(-1, 1, L), bright, 1)
    k = max(1, int(L * pick))
    e = e - np.roll(e, k)
    x = np.zeros(n)
    x[:L] = e
    g = .5 ** (1 / (f * damp))
    b = np.zeros(L + 3)
    # y[n] = x[n] + g * lowpassed y[n - L - fr]
    a = np.zeros(L + 3)
    a[0] = 1
    a[L] -= g * .5 * (1 - fr)
    a[L + 1] -= g * .5
    a[L + 2] -= g * .5 * fr
    b = [1.0]
    return lfilter(b, a, x)


# ---------------------------------------------------------------- the band
def bass(m, note, t, d, v=1.0):
    n = int((d + .05) * SR)
    f = hz(note)
    y = pluck(f, n, 5200, .9) * .9 + lp(saw(f, n), 520 + 900 * 1) * .42 + .35 * np.sin(2 * np.pi * f * np.arange(n) / SR)
    y = np.tanh(1.7 * y) * env(n, .002, .35, .55, .03)
    m.add(hp(y, 45), t, .33 * v)


def guitar(m, note, t, d, v=1.0, mute=False):
    n = int((d + .06) * SR)
    f = hz(note)
    for side, det in ((-1, .9975), (1, 1.0028)):
        y = sum(pluck(f * det * r, n, 7000, .16 if mute else 2.2) * w for r, w in ((1, 1), (1.4983, .8), (2, .55)))
        y = np.tanh((9 if not mute else 6) * hp(y, 110))
        y = lp(bp(y, 95, 4300, 1), 4600, 2)
        y = y + .6 * bp(y, 500, 1100, 1)
        m.add(y * env(n, .002, .8 if not mute else .09, .75 if not mute else .1, .03), t, .135 * v, side * .72, .06)


def lead(m, note, t, d, v=1.0, vib=1.0, rev=.30):
    """the saxophone's part: two soft saws through a warm, moving low-pass; nothing sharp above 4 kHz."""
    n = int((d + .10) * SR)
    s = np.arange(n) / SR
    f = hz(note) * 2 ** ((-.45 * np.exp(-s / .022) + vib * .16 * np.sin(2 * np.pi * 5.6 * s) * np.clip((s - .16) / .22, 0, 1)) / 12)
    y = saw(f, n) * .6 + saw(f * 1.004, n, .3) * .5 + saw(f * .5, n, .1) * .18
    y = np.tanh(1.3 * y)
    e = env(n, .014, .5, .78, .09)
    y = lp(y, 1500, 2) * (1 - e * .55) + lp(y, 3100, 2) * e * .55 + .30 * bp(y, 600, 1000, 1) + .16 * bp(y, 1300, 1900, 1)
    y += .025 * bp(R.normal(size=n), 900, 3500, 1) * e
    m.add(y * e, t, .235 * v, .04, rev)


def organ(m, notes, t, d, v=1.0, pan=-.25):
    n = int((d + .04) * SR)
    s = np.arange(n) / SR
    y = 0
    for q in notes:
        f = hz(q)
        for h, w in ((.5, .5), (1, 1), (1.5, .55), (2, .5), (3, .25), (4, .18)):
            y = y + w * np.sin(2 * np.pi * f * h * s + .35 * np.sin(2 * np.pi * 6.4 * s))
    y = np.tanh(.55 * y / len(notes) ** .5) * env(n, .004, 1, .95, .03)
    m.add(lp(y, 4200), t, .10 * v, pan, .18)


def kick(m, t, v=1.0):
    n = int(.30 * SR)
    s = np.arange(n) / SR
    y = np.sin(2 * np.pi * (47 * s + 105 * .028 * (1 - np.exp(-s / .028)))) * np.exp(-s / .115)
    y += .35 * hp(R.normal(size=n), 1800) * np.exp(-s / .004)
    m.add(np.tanh(1.9 * y), t, .54 * v)


def snare(m, t, v=1.0):
    n = int(.34 * SR)
    s = np.arange(n) / SR
    y = .8 * np.sin(2 * np.pi * (182 * s + 3 * (1 - np.exp(-s / .012)))) * np.exp(-s / .07)
    y += .75 * bp(R.normal(size=n), 700, 9000, 1) * np.exp(-s / .095) + .4 * hp(R.normal(size=n), 2500) * np.exp(-s / .012)
    m.add(np.tanh(1.5 * y), t, .40 * v, .03, .20)


def tom(m, t, f, v=1.0, pan=0):
    n = int(.36 * SR)
    s = np.arange(n) / SR
    y = np.sin(2 * np.pi * (f * s + f * .012 * (1 - np.exp(-s / .03)))) * np.exp(-s / .13) + .1 * hp(R.normal(size=n), 900) * np.exp(-s / .01)
    m.add(np.tanh(1.5 * y), t, .42 * v, pan, .15)


def hat(m, t, v=1.0, o=False):
    n = int((.26 if o else .06) * SR)
    s = np.arange(n) / SR
    m.add(lp(hp(R.normal(size=n), 6800), 13500) * np.exp(-s / (.085 if o else .017)), t, .105 * v, .32)


def crash(m, t, v=1.0):
    n = int(1.9 * SR)
    s = np.arange(n) / SR
    y = sum(np.sin(2 * np.pi * f * s + 4 * np.sin(2 * np.pi * f * .37 * s)) for f in (3120, 4270, 5333, 6810)) * .12
    y = (y + bp(R.normal(size=n), 2600, 12500, 1)) * np.exp(-s / .52)
    for p in (-.6, .6):
        m.add(np.roll(y, int(p * 90)), t, .155 * v, p, .15)


# ---------------------------------------------------------------- the tune, in beats
def seq(s):
    """'c2:.5 r:.25' -> [(note, beat, beats)]"""
    out, b = [], 0
    for w in s.split():
        n, d = w.split(":")
        if n != "r":
            out.append((n, b, float(d)))
        b += float(d)
    return out


RX = "e2:.5 e2:.25 e2:.25 g2:.25 e2:.25 a2:.5 e2:.25 b-2:.25 a2:.5 g2:.25 e2:.25 d2:.5"
HOOK = ["e5:1.5 g5:.5 b5:1 a5:.5 g5:.5", "e5:1.5 d5:.5 e5:1 g5:1", "d5:1.5 g5:.5 b5:.5 a5:.5 g5:1", "a5:2 f+5:.5 g5:.5 a5:1"]
CHORD = ["e", "c", "g", "d"]


def shift(n, k):
    i = N[n[:-1]] + 12 * int(n[-1]) + k
    return [q for q, v in N.items() if v == i % 12][0] + str(i // 12)


def drums(m, b, fill=False, top=False):
    T = b * BEAT
    for q in (0, .75, 2, 2.5, 3.75) if not fill else (0, .75, 2, 2.5):
        kick(m, T + q * BEAT)
    for q in (1, 3):
        if not (fill and q == 3):
            snare(m, T + q * BEAT)
    for i in range(16 if not fill else 10):
        hat(m, T + i * .25 * BEAT, .95 if i % 4 == 0 else .7 if i % 2 == 0 else .42, o=i == 14)
    if fill:
        for i, (f, p) in enumerate(((210, -.5), (210, -.4), (160, 0), (160, .1), (118, .4), (118, .5))):
            tom(m, T + (2.5 + i * .25) * BEAT, f, .9, p)
    if top:
        crash(m, T)


def riff(m, b, which, g=True):
    for n, q, d in seq(which):
        bass(m, n, (b + q) * BEAT, d * BEAT * .92)
        if g:
            guitar(m, shift(n, 0), (b + q) * BEAT, d * BEAT * .85, .95, mute=d < .4)


def verse(m, b, k, hook=True, top=False, fill=False):
    """bar k (0..3) of the hook over its chord."""
    root = CHORD[k]
    o = "2" if root != "g" else "1"
    for i, n in enumerate([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 12, 0]):
        q, d = [(0, .5), (.5, .25), (.75, .25), (1, .5), (1.5, .25), (1.75, .25), (2, .5), (2.5, .25), (2.75, .25), (3, .25), (3.25, .5), (3.75, .25)][i]
        bass(m, shift(root + o, n), (b + q) * BEAT, d * BEAT * .9)
    for q, d in ((0, 1.5), (1.5, 1.5), (3, 1)) if k % 2 == 0 else ((0, 1), (1, 1.5), (2.5, 1.5)):
        guitar(m, root + "2", (b + q) * BEAT, d * BEAT * .92)
    if hook:
        for n, q, d in seq(HOOK[k]):
            lead(m, n, (b + q) * BEAT, d * BEAT * .96)
            if d >= 1:
                lead(m, shift(n, -5), (b + q) * BEAT, d * BEAT * .96, .34)
    if k == 0:
        for q in (3, 3.25, 3.5):
            organ(m, ["e4", "g4", "b4"], (b + q) * BEAT, .22 * BEAT)
    drums(m, b, fill, top)


# ---------------------------------------------------------------- effects
def engine(sec, rpm, load, cyl=8, seed=1, tone=1.0):
    """an engine by its firing pulses: rpm(t), load(t) arrays; exhaust resonances, induction noise."""
    r = np.random.RandomState(seed)
    n = int(sec * SR)
    f = np.interp(np.arange(n), np.linspace(0, n, len(rpm)), rpm) / 60
    ld = np.interp(np.arange(n), np.linspace(0, n, len(load)), load)
    ph = np.cumsum(f / SR)                                            # crank turns
    fire = (ph * cyl / 2) % 1
    k = (ph * cyl / 2).astype(int) % cyl
    amp = (1 + .22 * r.normal(size=cyl))[k]
    y = amp * (np.exp(-fire * 7) - .14) + .5 * np.sin(2 * np.pi * ph) + .3 * np.sin(2 * np.pi * ph * .5)
    y += .22 * r.normal(size=n) * np.exp(-fire * 5)
    z = .8 * lp(y, 900 * tone) + 1.1 * bp(y, 140 * tone, 330 * tone, 1) + .8 * bp(y, 620 * tone, 1150 * tone, 1) + .30 * bp(y, 1900, 3300, 1)
    z = np.tanh(1.6 * z) + .10 * ld * bp(r.normal(size=n), 700, 4200, 1)
    return hp(z, 55) * (.35 + .65 * ld)


def scrape(sec, seed=3):
    r = np.random.RandomState(seed)
    n = int(sec * SR)
    s = np.arange(n) / SR
    y = bp(r.normal(size=n), 1500, 6200, 1) * (.6 + .4 * np.sin(2 * np.pi * 43 * s)) + sum(np.sin(2 * np.pi * f * s + 2 * np.sin(2 * np.pi * 31 * s)) for f in (2130, 2890, 3710)) * .12
    return y * np.minimum(1, s / .004) * np.exp(-s / (sec * .35))


def thump():
    n = int(.4 * SR)
    s = np.arange(n) / SR
    return np.tanh(2 * (np.sin(2 * np.pi * (62 * s + 1.2 * (1 - np.exp(-s / .02)))) * np.exp(-s / .09) + .5 * bp(R.normal(size=n), 300, 2600, 1) * np.exp(-s / .03)))


def whoosh(sec, peak, seed=5):
    n = int(sec * SR)
    s = np.arange(n) / SR
    y = np.random.RandomState(seed).normal(size=n)
    e = np.exp(-((s - peak) / (.16 * sec)) ** 2)
    return (bp(y, 180, 900, 1) * 1.0 + bp(y, 900, 3200, 1) * .5 * e) * e


def finish(m, sec, peak=.89):
    """a short bright room on the sends, gentle bus compression, a soft ceiling."""
    n = int(sec * SR)
    out = m.x.copy()
    for c in range(2):
        s = m.send[:, c]
        w = np.zeros_like(s)
        for d, g in ((1557, .80), (1777, .79), (1999, .77), (2311, .76)):
            a = np.zeros(d + 24 * c + 1)
            a[0], a[-1] = 1, -g
            w += lfilter([1.0], a, lp(s, 5200, 1)) * .22
        out[:, c] += hp(w, 220)
    out = out[:n]
    e = np.sqrt(lfilter([.0006], [1, -.9994], (out ** 2).sum(1) / 2))
    out = out / (1 + np.maximum(0, e - .14) * 1.9)[:, None]
    out = np.tanh(out * 1.12)
    k = int(.03 * SR)
    out[-k:] *= np.linspace(1, 0, k)[:, None]
    return out / np.abs(out).max() * peak


def test():
    sec = 210 * 2 / 60.0988
    m = Mix(sec)
    crash(m, 0, .9)
    riff(m, 0, RX)
    drums(m, 0)
    for k in range(4):
        verse(m, 4 + 4 * k, k, top=k == 0, fill=k == 3)
    fx = Mix(sec)
    t = np.linspace(0, 1, 60)
    hero = engine(sec, 6900 + 350 * np.sin(t * 14) + 900 * np.clip((t * sec - 4.2) / 2.5, 0, 1), .85 + .15 * np.sin(t * 30), 8, 1, 1.15)
    biso = engine(sec, 5200 + 260 * np.sin(t * 11 + 1), .8 + .1 * np.sin(t * 20), 8, 2, .78)
    s = np.arange(len(hero)) / SR
    a = np.interp(s, [0, 2.79, 2.80, 4.18, 4.20, sec], [.62, .72, .95, .80, .85, .62])
    b = np.interp(s, [0, 1.5, 2.79, 2.80, 4.0, 4.2, sec], [.66, .8, .6, .55, .12, .2, .06])
    fx.add(hero * a, 0, .165, -.25)
    fx.add(biso * b, 0, .185, .35)
    fx.add(thump(), 1.50, .55, .05)
    fx.add(scrape(.55), 1.50, .16, .1, .3)
    fx.add(scrape(.30, 8), 1.60, .13, .5, .3)
    for q, p in ((2.80, -.7), (4.22, .3)):
        fx.add(whoosh(.7, .10), q - .07, .22, p)
    for q in (4.193 + .55, 4.193 + 1.95):
        fx.add(whoosh(.45, .22), q, .20, 0)
    m.x, m.send = m.x * .92 + fx.x, m.send + fx.send
    return finish(m, sec), sec


# ================================================================ the whole film
def pad(m, notes, t, d, v=1.0, bright=1500, a=.5):
    n = int((d + .5) * SR)
    s = np.arange(n) / SR
    e = np.minimum(1, s / a) * np.minimum(1, np.maximum(0, (d + .5 - s) / .5))
    for i, q in enumerate(notes):
        f = hz(q)
        for side, det in ((-1, .996), (1, 1.004)):
            y = lp(saw(f * det, n, .37 * i) * .5 + saw(f * det * 1.003, n, .6) * .5, bright * (1 + .2 * np.sin(i)), 2)
            m.add(y * e, t, .085 * v, side * .7, .35)


def bell(m, note, t, v=1.0, pan=0.0):
    n = int(2.2 * SR)
    s = np.arange(n) / SR
    f = hz(note)
    y = sum(w * np.sin(2 * np.pi * f * r * s) * np.exp(-s / d) for r, w, d in ((1, 1, .9), (2.0, .45, .5), (2.76, .22, .28), (5.4, .06, .1)))
    m.add(y * np.minimum(1, s / .003), t, .16 * v, pan, .5)


def riser(m, t, d, v=1.0):
    n = int(d * SR)
    u = np.linspace(0, 1, n)
    y = np.random.RandomState(9).normal(size=n)
    y = bp(y, 300, 1200, 1) * (1 - u) + bp(y, 1200, 5200, 1) * u
    m.add(y * u ** 2.2, t, .22 * v, 0, .15)


def squeal(sec, f=880, seed=2):
    """tyres: three close, wandering tones over a scrub of noise."""
    r = np.random.RandomState(seed)
    n = int(sec * SR)
    w = np.interp(np.arange(n), np.linspace(0, n, 14), r.uniform(.94, 1.06, 14))
    y = sum(np.sin(2 * np.pi * np.cumsum(f * k * w) / SR + 1.4 * np.sin(2 * np.pi * np.cumsum(f * k * .5 * w) / SR)) for k in (1, 1.19, 1.52)) * .3
    y = lp(y, 2600) + .7 * bp(r.normal(size=n), 500, 2200, 1)
    s = np.arange(n) / SR
    return y * np.minimum(1, s / .05) * np.minimum(1, np.maximum(0, (sec - s) / .18))


def hiss(sec, lo, hi, seed=4):
    n = int(sec * SR)
    s = np.arange(n) / SR
    y = bp(np.random.RandomState(seed).normal(size=n), lo, hi, 1)
    return y * np.minimum(1, s / .04) * np.minimum(1, np.maximum(0, (sec - s) / .08))


def rails(sec, seed=8):
    """the train beside us: rumble, rail song, the beat of the joints."""
    n = int(sec * SR)
    s = np.arange(n) / SR
    r = np.random.RandomState(seed)
    y = 1.3 * lp(r.normal(size=n), 160) * 3 + .5 * bp(r.normal(size=n), 700, 1700, 1) * (.7 + .3 * np.sin(2 * np.pi * 9 * s))
    for k in range(int(sec / .169)):
        for q in (0, .034):
            i = int((k * .169 + q) * SR)
            z = np.exp(-np.arange(1800) / 330) * r.normal(size=1800)
            y[i:i + 1800] += (lp(z, 900) * 3)[: max(0, n - i)]
    return y * np.minimum(1, s / .12) * np.minimum(1, np.maximum(0, (sec - s) / .12))


LIFT = [("c", "g5:1.5 e5:.5 g5:1 a5:1"), ("g", "b5:1.5 a5:.5 g5:1 d5:1"), ("d", "f+5:1 g5:.5 a5:1.5 f+5:1"), ("e", "g5:2 e5:.5 f+5:.5 g5:1"), ("c", "e5:1 g5:.5 b5:1.5 a5:1")]
TRIAD = {"e": ("e3", "g3", "b3"), "c": ("c3", "e3", "g3"), "g": ("g3", "b3", "d4"), "d": ("d3", "f+3", "a3"), "a": ("a3", "c4", "e4"), "b": ("b2", "f+3", "b3")}


def lift(m, b, k, fill=False, top=False):
    """the old town: the same band in the sun, major chords, the lead singing over open guitars."""
    root, tune = LIFT[k]
    o = "2" if root in "cde" else "1"
    for i in range(8):
        bass(m, shift(root + o, 12 if i in (3, 6) else 0), (b + i * .5) * BEAT, .44 * BEAT)
    for q, d in ((0, 1), (1.5, .5), (2, 1.5), (3.5, .5)):
        guitar(m, root + "2", (b + q) * BEAT, d * BEAT * .92, .9)
    organ(m, [shift(n, 12) for n in TRIAD[root]], b * BEAT, 3.6 * BEAT, .8)
    for n, q, d in seq(tune):
        lead(m, n, (b + q) * BEAT, d * BEAT * .96)
        if d >= 1:
            lead(m, shift(n, -5), (b + q) * BEAT, d * BEAT * .96, .30)
    drums(m, b, fill, top)


def chorus(m, b, k, key, top=False, fill=False):
    """the hook again, a tone up, doubled below, the organ holding the chord: the sunset."""
    root = CHORD[k]
    r = shift(root + "2", key)
    o = r if int(r[-1]) < 3 and N[r[:-1]] <= 6 else shift(r, -12)
    for i in range(8):
        for q, d in ((i * .5, .25), (i * .5 + .25, .25)):
            bass(m, shift(o, 12 if i == 7 else 0), (b + q) * BEAT, d * BEAT * .9)
    for q, d in ((0, 1.5), (1.5, 1), (2.5, 1.5)):
        guitar(m, r, (b + q) * BEAT, d * BEAT * .95, 1.05)
    organ(m, [shift(n, 12 + key) for n in TRIAD[root]], b * BEAT, 3.8 * BEAT, 1.0)
    for n, q, d in seq(HOOK[k]):
        lead(m, shift(n, key), (b + q) * BEAT, d * BEAT * .96, 1.05)
        lead(m, shift(n, key - 12), (b + q) * BEAT, d * BEAT * .96, .40)
        if d >= 1:
            lead(m, shift(n, key - 5), (b + q) * BEAT, d * BEAT * .96, .34)
    drums(m, b, fill, top)


def lights(m, t, f=660, v=1.0, d=.16):
    n = int(d * SR)
    s = np.arange(n) / SR
    m.add(np.sin(2 * np.pi * f * s) * env(n, .003, 1, 1, .05), t, .16 * v, 0, .2)


def full():
    import film_cut as C
    sec = C.SECONDS
    m, fx = Mix(sec), Mix(sec)
    B0 = {s: b for s, a, n, k, b in C.frames()}
    T = lambda shot, s=0.0: B0[shot] * BEAT + s          # noqa: E731  seconds into the film
    # --- dark: a drone, the lamp, then the pulse gathers
    pad(m, ["e2", "b2"], 0, 12 * BEAT, 1.2, 420, 1.2)
    pad(m, ["g3"], 4 * BEAT, 8 * BEAT, .5, 800, 1.5)
    for i in range(16, 48):
        bass(m, "e2", i * .25 * BEAT, .2 * BEAT, .12 + .55 * ((i - 16) / 32) ** 1.4)
    for i in range(8, 12):
        kick(m, i * BEAT, .8)
    for i in range(16):
        snare(m, (8 + i * .25) * BEAT, .10 + .034 * i)
    riser(m, 6 * BEAT, 6 * BEAT)
    # --- the name
    crash(m, 12 * BEAT)
    verse(m, 12, 0, top=True)
    verse(m, 16, 3, fill=True)
    # --- the grid: held breath
    for b in range(20, 28):
        bass(m, "e2", b * BEAT, .3 * BEAT, .75)
        guitar(m, "e2", (b + .5) * BEAT, .2 * BEAT, .55, mute=True)
        hat(m, b * BEAT, .7)
        hat(m, (b + .5) * BEAT, .5)
        if b < 26:
            kick(m, b * BEAT, .6)
    for i in range(4):
        lights(fx, (20 + 2 * i) * BEAT, 440, .8)
    for i in range(8):
        snare(m, (26 + i * .25) * BEAT, .25 + .07 * i)
    riser(m, 24 * BEAT, 4 * BEAT, 1.2)
    lights(fx, 28 * BEAT, 880, 1.2, .5)
    # --- green
    for b in (28, 32, 36):
        riff(m, b, RX)
        drums(m, b, fill=b == 32, top=b != 32)
    # --- the fight, exactly as the approved test
    for k in range(4):
        verse(m, 40 + 4 * k, k, top=k == 0, fill=k == 3)
    # --- its mirrors, the towers: the riff again, the tune only answers
    riff(m, 56, RX)
    drums(m, 56, top=True)
    riff(m, 60, RX)
    drums(m, 60)
    for b in (58, 62):
        for n, q, d in seq("b4:.5 d5:.5 e5:1"):
            lead(m, n, (b + q) * BEAT, d * BEAT * .95, .9)
    # --- the tunnel: drums and bass alone, then everything climbs
    for b in (64, 68):
        for n, q, d in seq(RX):
            bass(m, n, (b + q) * BEAT, d * BEAT * .9, 1.1)
        drums(m, b, fill=b == 68)
    pad(m, ["e3", "b3", "e4"], 66 * BEAT, 6 * BEAT, .9, 1800, 1.8)
    riser(m, 67 * BEAT, 5 * BEAT, 1.3)
    # --- the old town, in the sun: five bars
    for k in range(5):
        lift(m, 72 + 4 * k, k, fill=k == 4, top=k == 0)
    # --- the ice: the floor drops away
    crash(m, 92 * BEAT, .8)
    pad(m, ["e3", "b3", "f+4"], 92 * BEAT, 8 * BEAT, 1.2, 1300)
    pad(m, ["c3", "g3", "e4"], 100 * BEAT, 4 * BEAT, 1.2, 1500)
    pad(m, ["d3", "a3", "f+4"], 104 * BEAT, 4 * BEAT, 1.2, 1900)
    for i, n in enumerate("b5 g5 e5 f+5 b5 g5 d5 e5 g5 e5 c5 d5 a5 f+5 d5 e5".split()):
        bell(m, n, (92 + i) * BEAT, .9, -.5 if i % 2 else .5)
    for b in (92, 94.5, 96, 98.5, 100, 102.5, 104, 105, 106, 107):
        kick(m, b * BEAT, .9)
    for b in (94, 98, 102, 106):
        snare(m, b * BEAT, .8)
    for i in range(32, 64):
        bass(m, "e2" if i < 32 else "c2" if i < 48 else "d2", (92 + i * .25) * BEAT, .2 * BEAT, .25 + .55 * (i - 32) / 32)
    for i in range(8):
        snare(m, (106 + i * .25) * BEAT, .3 + .07 * i)
    riser(m, 103 * BEAT, 5 * BEAT)
    # --- the dam: the riff, heavier; the shove stops the band dead
    riff(m, 108, RX)
    drums(m, 108, top=True)
    for n, q, d in seq("e2:.5 e2:.25 e2:.25 g2:.25 e2:.25 a2:.5 b-2:.5 b2:.5"):
        bass(m, n, (112 + q) * BEAT, d * BEAT * .9)
        guitar(m, n, (112 + q) * BEAT, d * BEAT * .85, .95, mute=d < .4)
    for q in (0, .75, 2):
        kick(m, (112 + q) * BEAT)
    snare(m, 113 * BEAT)
    for i in range(12):
        hat(m, (112 + i * .25) * BEAT, .8 if i % 2 == 0 else .4)
    t = T("s29_edge", .33)
    m.add(thump(), t, .9)
    pad(m, ["e2", "b-2", "e4"], t, 4.4 * BEAT, 1.1, 2200, .9)
    for i in range(5):                                       # a heart, faster
        for q in (0, .15):
            kick(m, t + .32 + i * .31 + q, .5)
    for k in range(2):                                       # the drop: the band comes back in a rush
        for i in range(8):
            snare(m, (120 + k * 2 + i * .25) * BEAT, .22 + .05 * (i + 8 * k))
    pad(m, ["b2", "f+3", "b3", "e-4"], 120 * BEAT, 3.6 * BEAT, 1.5, 2600, .8)
    for i in range(16):
        bass(m, "b1", (120 + i * .25) * BEAT, .2 * BEAT, .6 + .02 * i)
    riser(m, 119 * BEAT, 5 * BEAT, 1.5)
    # --- the sunset: the hook a tone up, twice round
    for k in range(8):
        chorus(m, 124 + 4 * k, k % 4, 2, top=k in (0, 4), fill=k in (3, 7))
    # --- it stops: one long major chord, the band lets go
    crash(m, 156 * BEAT, 1.1)
    kick(m, 156 * BEAT)
    guitar(m, "f+2", 156 * BEAT, 9 * BEAT, 1.0)
    bass(m, "f+1", 156 * BEAT, 6 * BEAT, 1.0)
    pad(m, ["f+2", "c+3", "f+3", "b-3"], 156 * BEAT, 12 * BEAT, 1.4, 1700, .1)
    # --- the last of the light: the tune alone, slowly, over held chords
    for b, ch in ((168, ("d3", "a3", "f+4")), (172, ("a2", "e3", "c+4")), (176, ("e3", "b3", "a-4")), (180, ("f+2", "c+3", "a3")), (184, ("d3", "a3", "f+4")), (188, ("e3", "b3", "e4")), (192, ("f+2", "c+3", "f+3", "b-3"))):
        pad(m, ch, b * BEAT, (8 if b == 192 else 4) * BEAT, 1.15, 1250, .7)
        bass(m, {"d": "d2", "a": "a1", "e": "e2", "f": "f+1"}[ch[0][0]], b * BEAT, 3.4 * BEAT, .42)
    for n, q, d in seq("f+5:3 a5:1 c+6:2 b5:1 a5:1 a-5:2 e5:1 f+5:1 f+5:4 r:1 f+5:1 a5:1 c+6:1 b5:3 a5:1 b-5:6"):
        lead(m, shift(n, -12), (168 + q) * BEAT, d * BEAT * .97, .85, .8, .5)
    for i, n in enumerate("f+5 b-5 c+6 f+6".split()):
        bell(m, n, (193 + i * .5) * BEAT, .55, -.4 + .25 * i)

    # ================================================ effects
    def eng(shot, dur, rpm, vol, pan=0.0, who=0, start=0.0, load=(.9, 1)):
        y = engine(dur + .04, rpm, load, 8, 1 + who, (1.15, .78, .95, 1.3)[who])
        k = int(.02 * SR)
        y[:k] *= np.linspace(0, 1, k)
        y[-k:] *= np.linspace(1, 0, k)
        v = np.interp(np.arange(len(y)), np.linspace(0, len(y), len(vol)), vol) if isinstance(vol, tuple) else vol
        fx.add(y * v, T(shot, start), .165, pan, .04)
    D = {s: n * BEAT for s, a, n in C.CUT}
    eng("s01_ignite", D["s01_ignite"] - 1.0, (300, 1500, 1050, 1000, 1020, 1000, 2600, 1300, 1100), (.2, .8, .5, .5, .5, .5, .9, .6, .5), 0, 0, 1.0, (.3, .6, .3, .3, .3, .3, .8, .3, .3))
    for t, v in ((22 / C.FPS, .5), (30 / C.FPS, .8)):          # the lamp strikes
        fx.add(hiss(.05, 1500, 5000), T("s01_ignite", t), .5 * v, 0, .3)
        fx.add(thump(), T("s01_ignite", t), .35 * v)
    eng("s02_wheel", D["s02_wheel"], (1500, 4200, 6400, 7600), (.7, 1.1), -.1, 0)
    fx.add(squeal(1.1, 760), T("s02_wheel", .25), .13, -.2, .2)
    eng("s00_title", D["s00_title"], (4200, 6800, 7300, 5200, 6700), (.45, .75, .8), .1, 0)
    eng("s03_grid", D["s03_grid"], (1500, 3600, 1700, 1500, 4100, 1800), .55, -.4, 1)
    eng("s03_grid", D["s03_grid"], (1300, 1300, 3900, 1600, 1500, 3000), .5, .4, 0)
    eng("s20_rivals", D["s20_rivals"], (3200, 5600), .8, -.4, 0)
    eng("s20_rivals", D["s20_rivals"], (2800, 5000), .8, .4, 1)
    eng("s04_launch", D["s04_launch"], (4800, 5600, 7400), (.9, 1.25), -.2, 0)
    eng("s04_launch", D["s04_launch"], (4200, 5000, 6400), (.8, 1.1), .3, 1)
    fx.add(squeal(1.0, 820, 5), T("s04_launch", .05), .15, 0, .2)
    eng("s21_side", D["s21_side"], (5200, 7500, 5600, 6900), (.8, .9), -.2, 0)
    eng("s21_side", D["s21_side"], (4600, 6100), (.9, .7), .35, 1)
    t0 = T("s05a_fight")                                       # the approved seven seconds
    sec7 = 20 * BEAT
    u = np.linspace(0, 1, 60)
    hero = engine(sec7, 6900 + 350 * np.sin(u * 14) + 900 * np.clip((u * sec7 - 4.2) / 2.5, 0, 1), .85 + .15 * np.sin(u * 30), 8, 1, 1.15)
    biso = engine(sec7, 5200 + 260 * np.sin(u * 11 + 1), .8 + .1 * np.sin(u * 20), 8, 2, .78)
    s = np.arange(len(hero)) / SR
    fx.add(hero * np.interp(s, [0, 2.79, 2.80, 4.18, 4.20, sec7], [.62, .72, .95, .80, .85, .62]), t0, .165, -.25)
    fx.add(biso * np.interp(s, [0, 1.5, 2.79, 2.80, 4.0, 4.2, sec7], [.66, .8, .6, .55, .35, .6, .55]), t0, .185, .35)
    fx.add(thump(), t0 + 1.50, .55, .05)
    fx.add(scrape(.55), t0 + 1.50, .16, .1, .3)
    fx.add(scrape(.30, 8), t0 + 1.60, .13, .5, .3)
    eng("s22_tail", D["s22_tail"], (5000, 5900), (1.0, 1.2), 0, 1)
    eng("s22_tail", D["s22_tail"], (7200, 7000, 7500), .4, 0, 0)
    eng("s06_crane", D["s06_crane"], (6800, 6300), (.35, .6, .45), .2, 0)
    for sh in ("s23_tunnel", "s24_tunnel"):                    # the tube rings
        eng(sh, D[sh], (6400, 7600), (.9, 1.05), -.25, 0)
        eng(sh, D[sh], (5000, 5900), (.95, .95), .3, 1)
        y = engine(D[sh], (6400, 7600), (1, 1), 8, 9, 1.0)
        fx.add(bp(y, 240, 620, 1), T(sh), .13, 0, .9)
    fx.add(thump(), T("s24_tunnel", .84), .5, .1)
    fx.add(scrape(.4, 14), T("s24_tunnel", .84), .15, .2, .7)
    for sh, r in (("s07_arches", (5200, 6700, 4700, 6100)), ("s25_market", (5600, 6800, 5900, 6900))):
        eng(sh, D[sh], r, .7, -.2, 0)
        eng(sh, D[sh], tuple(q * .97 for q in r), .55, .3, 2)
        fx.add(hiss(D[sh], 90, 420) * (.7 + .3 * np.sign(np.sin(2 * np.pi * 27 * np.arange(int(D[sh] * SR)) / SR))), T(sh), .22)
    eng("s26_jump", .18, (6200, 6600), .9, 0, 0)
    eng("s26_jump", .74, (8300, 8700, 8500), .6, 0, 0, .18, (.4, .4))
    for t, v, side in ((.88, .75, -.2), (1.23, .55, .3)):       # the red car lands, then the orange one
        fx.add(thump(), T("s26_jump", t), v)
        fx.add(scrape(.30, 6), T("s26_jump", t + .01), .16 * v, side, .2)
    eng("s26_jump", D["s26_jump"] - .92, (5800, 6700), 1.0, 0, 0, .92)
    eng("s08_cobbles", D["s08_cobbles"], (6200, 6000, 4600), (.4, 1.3, .8), .1, 0)
    for sh in ("s27_moon", "s09_ice", "s28_fan"):
        eng(sh, D[sh], (4600, 6900, 5200, 6600), .34 if sh == "s27_moon" else .55, -.1, 0)
        fx.add(hiss(D[sh], 1400, 4200, 6), T(sh), .055 if sh == "s27_moon" else .09, .2, .2)
        fx.add(scrape(min(1.4, D[sh]), 12) * .6, T(sh, .1), .07, -.3, .4)
    eng("s10_dam", D["s10_dam"], (6500, 7100), .7, -.25, 0)
    eng("s10_dam", D["s10_dam"], (7400, 8000), .5, .35, 3)
    for sh in ("s10_dam", "s29_edge"):
        fx.add(hiss(D[sh], 900, 5200, 3), T(sh), .10, 0, .1)
    eng("s29_edge", .4, (6800, 7000), .8, -.1, 0)
    eng("s29_edge", D["s29_edge"] - .4, (7600, 5200, 4300, 6400, 7000), (.7, .4, .35, .9), .1, 0, .4)
    fx.add(scrape(.5, 4), T("s29_edge", .33), .20, -.2, .3)
    fx.add(scrape(.95, 5), T("s29_edge", .62), .24, .2, .3)
    fx.add(squeal(.8, 700, 7), T("s29_edge", .95), .15, 0, .3)
    eng("s11_drop", D["s11_drop"], (6400, 6700), (.45, .25), 0, 0)
    fx.add(lp(np.random.RandomState(5).normal(size=int(D["s11_drop"] * SR)), 300) * 2, T("s11_drop"), .10, 0, .3)
    eng("s14_sun", D["s14_sun"], (6600, 7300), .75, 0, 0)
    for sh, v in (("s12_train", .30), ("s31_duel", .17), ("s30_nose", .28), ("s32_past", .30)):
        fx.add(rails(D[sh]), T(sh), v * .55, .45, .1)
    eng("s12_train", D["s12_train"], (6500, 7300, 5900, 6900), .7, -.3, 0)
    eng("s13_pack", D["s13_pack"], (5800, 6500), (.5, .9), .3, 1)
    eng("s13_pack", D["s13_pack"], (6200, 7600), (.5, 1.1), -.1, 0)
    eng("s31_duel", D["s31_duel"], (6700, 7600), .75, .1, 0)
    eng("s31_duel", D["s31_duel"], (5400, 5800, 5200), (.95, .9, .6), -.4, 1)
    eng("s30_nose", D["s30_nose"], (7100, 7700), .9, -.2, 0)
    eng("s32_past", D["s32_past"], (7500, 8100), (.7, .8), -.2, 0)
    eng("s15_stop", 1.9, (7000, 5200, 2600, 1300), (.8, .6, .4), 0, 0, 0, (.5, .3))
    fx.add(squeal(1.85, 790, 9), T("s15_stop", .15), .20, .1, .35)
    eng("s15_stop", 1.7, (1300, 1100, 1050, 1000), (.35, .3, .28, .25), 0, 0, 1.9, (.2, .2))
    eng("s16_end", 1.2, (1000, 950, 420, 60), (.25, .22, .12, 0.0), 0, 0, 0, (.2, .05))
    fx.add(rails(5.0, 3) * np.interp(np.arange(int(5 * SR)), [0, 1.6 * SR, 5 * SR], [0, 1, 0]), T("s16_end", .5), .11, .5, .5)
    for f, v in ((4, .5), (14, .5), (35, .25)):                # the sign: three tubes strike, two go, the last one goes
        fx.add(hiss(.06, 1200, 5000, f), T("s40_card", f / C.FPS), .22 * v, 0, .3)
    n40 = round(16 * BEAT * C.FPS)
    for f in (n40 - 34, n40 - 16):
        fx.add(hiss(.05, 900, 3600, f), T("s40_card", f / C.FPS), .14, 0, .4)
        fx.add(thump(), T("s40_card", f / C.FPS), .16)
    for a, _, n, k, b in C.frames():                           # air on the cuts that jump
        if a in ("s05b_fight", "s05c_fight", "s06_crane", "s23_tunnel", "s07_arches", "s27_moon", "s10_dam", "s11_drop", "s14_sun", "s30_nose", "s32_past"):
            fx.add(whoosh(.7, .10), b * BEAT - .07, .20, -.4 if b % 8 else .4)
    m.x, m.send = m.x * .92 + fx.x, m.send + fx.send
    y = finish(m, sec)
    g = np.interp(np.arange(len(y)) / SR, [0, T("s15_stop", 1.9), T("s16_end", 1.5), sec - 1.6, sec - .05], [1, 1, .72, .72, 0])
    return np.clip(y * g[:, None], -.98, .98), sec


if __name__ == "__main__":
    from scipy.io import wavfile
    x, sec = full() if sys.argv[1] == "full" else test()
    wavfile.write(sys.argv[2], SR, (x * 32767).astype(np.int16))
    f = np.abs(np.fft.rfft(x.mean(1))) ** 2
    q = np.fft.rfftfreq(len(x), 1 / SR)
    print(f"{sec:.3f} s, peak {np.abs(x).max():.2f}, rms {20 * np.log10(np.sqrt((x ** 2).mean())):.1f} dB;",
          " ".join(f"{a}-{b}:{100 * f[(q >= a) & (q < b)].sum() / f.sum():.1f}%" for a, b in ((20, 120), (120, 500), (500, 2000), (2000, 4000), (4000, 8000), (8000, 20000))))
