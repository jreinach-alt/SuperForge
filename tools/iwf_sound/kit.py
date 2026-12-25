"""kit.py — the drum kit: big, gated, and made of the drum itself.

Everything is made at 64 kHz from sines, shaped noise and convolution, and only
then brought down: to 44.1 kHz stereo for the CD master (cd), and to each drum's
own rate, mono, for the sound chip (chip). So nothing aliases on the way and
both versions are the same drum.

The gated sound, done the way the studios did it: the DRY hit (head modes, wires,
stick) is sent through a room (dense reflections that grow duller), the room is
compressed flat, and a gate shuts it just short of the next eighth note (gate_for(bpm)). The
tail is therefore a reverberation of that drum, with the drum's own pitch in it,
and not a burst of fresh noise. The room is darker than the hit and the high
noise dies fastest, so no drum is left holding the 2-10 kHz band alone.

Metal (hats, crash) is six square waves at unrelated pitches, summed from their
own odd harmonics: pitched shimmer where filtered noise would be hiss.

"""
from __future__ import annotations

import zlib
from functools import lru_cache

import numpy as np

SRM = 64000                          # the masters' rate
TAU = 2 * np.pi


def rng(*key):
    return np.random.default_rng(zlib.crc32(repr(key).encode()))


def tm(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * SRM)) / SRM


def eq(x, *points, sr=SRM):
    """A drawn curve, (Hz, dB) points on a log axis; minimum phase, no pre-ring."""
    size = 1 << int(np.ceil(np.log2(len(x) + 4096)))
    f = np.maximum(np.fft.rfftfreq(size, 1 / sr), 1)
    db = np.interp(np.log(f), np.log([p[0] for p in points]), [p[1] for p in points])
    cep = np.fft.irfft(db * np.log(10) / 20, size)
    cep[1:size // 2] *= 2
    cep[size // 2 + 1:] = 0
    return np.fft.irfft(np.fft.rfft(x, size) * np.exp(np.fft.rfft(cep)), size)[:len(x)]


def conv(x, h, n):
    size = 1 << int(np.ceil(np.log2(len(x) + len(h))))
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(h, size), size)[:n]


def rms(x):
    return np.sqrt((x ** 2).mean() + 1e-20)


def tone(f, tau, drop=0.0, drop_tau=0.02, seconds=0.4, phase=0.0):
    """One drumhead mode: a sine that starts (1 + drop) sharp and settles."""
    t = tm(seconds)
    return np.sin(TAU * np.cumsum(f * (1 + drop * np.exp(-t / drop_tau))) / SRM + phase) * np.exp(-t / tau)


def room_ir(key, side, seconds=0.30, t60=0.9, dark=(9000, 2600)):
    """Dense reflections: one random +-1 a slot, 1200 growing to 5000 a second,
    in four slices, each duller than the one before."""
    r, n = rng("room", key, side), int(seconds * SRM)
    x, at = np.zeros(n), 0.0015 * SRM
    while at < n:
        x[int(at)] = r.choice((-1.0, 1.0))
        at += (0.3 + 1.4 * r.random()) * SRM / np.interp(at / SRM, (0, 0.03), (1200, 5000))
    t, out, edges = tm(seconds), np.zeros(n), np.linspace(0, seconds, 5)
    for k in range(4):
        win = np.interp(t, (edges[k] - 0.02, edges[k] + 0.02, edges[k + 1] - 0.02, edges[k + 1] + 0.02),
                        (0 if k else 1, 1, 1, 0))
        top = dark[0] * (dark[1] / dark[0]) ** (k / 3)
        out += eq(x * win, (60, -30), (140, -4), (250, 0), (900, 0), (top, -10), (3 * top, -40))
    return out * 10 ** (-3 * t / t60)


def squash(x, slope_db, seconds, look=0.012):
    """The compressor on the room: divide out the level, leave a set droop."""
    n = len(x)
    w = np.hanning(int(2 * look * SRM))
    level = np.sqrt(conv(x ** 2, w / w.sum(), n + len(w) // 2)[len(w) // 2:][:n].clip(0)
                    + (3e-3 * np.abs(x).max()) ** 2)
    return x / level * 10 ** (slope_db * np.arange(n) / SRM / seconds / 20)


def gate(x, seconds, release=0.012):
    """Open, then shut on a cosine, then exactly nothing."""
    n, m = int(seconds * SRM), int(release * SRM)
    x = np.pad(x, (0, max(0, n - len(x))))[:n].copy()
    x[-m:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, m))
    return x


def gated(dry, key, seconds, wet_db, droop=-6.0, send=None, tilt=((60, 0), (20000, 0)), swell=0.006,
          **room):
    """dry (mono) -> stereo; the room's level sits wet_db under the dry hit's peak."""
    n, out = int(seconds * SRM), []
    dry = np.pad(dry, (0, max(0, n - len(dry))))[:n]
    send = dry if send is None else send             # what the room microphones hear
    for side in "LR":
        w = eq(conv(send, room_ir(key, side, seconds + 0.05, **room), n), *tilt)
        w = squash(w, droop, seconds) * (1 - np.exp(-tm(seconds)[:n] / swell))
        w *= np.abs(dry).max() * 10 ** (wet_db / 20) / rms(w[int(0.02 * SRM):int(0.8 * n)])
        out.append(gate(dry + w, seconds))
    return np.stack(out, 1)


def norm(x, peak=0.9):
    return x / np.abs(x).max() * peak


# ---- the drums -----------------------------------------------------------------

def snare(seconds=0.185, wet_db=-12.5):
    t = tm(0.4)
    # the head's coupled pair near 182 and 330 Hz, loud and short; three quiet higher modes
    body = 1.00 * tone(182, 0.050, 0.35, 0.007) + 0.55 * tone(330, 0.032, 0.20, 0.006)
    for f, a, tau in ((280, .16, .045), (403, .12, .032), (512, .10, .026)):
        body += a * tone(f, tau, phase=1.0)
    # the wires: noise with a shape, a millisecond late, fast then slow
    w = rng("wires").standard_normal(len(t))
    w = eq(w, (150, -40), (400, -16), (900, -8), (1800, -3), (3200, 0), (5500, -3), (9000, -11),
           (14000, -28), (20000, -60))
    w *= (1 - np.exp(-t / 0.0008)) * (0.65 * np.exp(-t / 0.010) + 0.35 * np.exp(-t / 0.045))
    stick = eq(rng("stick").standard_normal(len(t)) * np.exp(-t / 0.0012),
               (500, -30), (2500, 0), (6000, -3), (14000, -30))
    w, stick = w / np.abs(w).max(), stick / np.abs(stick).max()
    dry = np.tanh(1.3 * (0.65 * body + 1.9 * w + 0.8 * stick))
    return norm(gated(dry, "snare", seconds, wet_db, send=0.30 * body + 2.1 * w + 0.5 * stick,
                      tilt=((80, -14), (170, 0), (700, 0), (3000, -2), (9000, -12))))


def tom(f0=110.0, seconds=0.185, wet_db=-13.0):
    t = tm(0.5)
    k = 110 / f0                                     # a bigger drum rings longer
    x = tone(f0, 0.150 * k ** .5, 0.22, 0.030, .5)
    for ratio, a, tau in ((1.59, .38, .070), (2.14, .20, .045), (2.30, .14, .035), (2.92, .08, .025)):
        x += a * tone(f0 * ratio, tau * k ** .5, 0.18, 0.025, .5, 0.7)
    stick = eq(rng("tomstick").standard_normal(len(t)) * np.exp(-t / 0.003),
               (300, -24), (1400, 0), (3500, -4), (9000, -30))
    stick /= np.abs(stick).max()
    dry = np.tanh(1.4 * (x + 0.8 * stick))
    return norm(gated(dry, "tom", seconds, wet_db, droop=-5, send=x + 2.5 * stick,
                      tilt=((50, -30), (f0, -9), (f0 * 2.2, 0), (1200, 0), (3500, -10), (9000, -40)),
                      dark=(6000, 2000)))


def kick(seconds=0.150, drive=1.8, tau=0.070, click_level=0.8, knock=0.0, release=0.030):
    """Dry: a hard knock on a short boom, and out of the bass's way in 150 ms.
    The defaults are the kit's kick. drive, tau and knock give it more body at the
    same peak; the click says where the beat is."""
    t = tm(seconds)
    f = 52 + 75 * np.exp(-t / 0.018) + 260 * np.exp(-t / 0.0030)
    ph = TAU * np.cumsum(f) / SRM
    x = np.tanh(drive * np.sin(ph) * np.exp(-t / tau)) + knock * np.sin(2 * ph) * np.exp(-t / 0.045)
    click = eq(rng("beater").standard_normal(len(t)) * np.exp(-t / 0.0022),
               (500, -30), (2500, 0), (4000, -2), (9000, -36))
    x = gate(x + click_level * click / np.abs(click).max(), seconds, release)
    return norm(np.stack([x, x], 1))


SIX = (205.3, 304.4, 369.6, 522.7, 540.0, 800.0)     # a classic drum machine's six oscillators


def metal(seconds, top=20000, scale=1.0, grid=None, sr=SRM, floor=2500):
    """Six square waves by adding their odd harmonics: no aliasing, ever.
    grid (Hz): every partial snapped to a multiple, so the sound loops seamlessly."""
    n = int(round(seconds * sr))
    t, x = np.arange(n) / sr, np.zeros(n)
    for f in SIX:
        for h in range(1, int(top / (f * scale)) + 1, 2):
            p = f * scale * h
            if p < floor:
                continue
            if grid:
                p = round(p / grid) * grid
            x += np.sin(TAU * p * t + rng("ph", f, h).uniform(0, TAU)) / h
    return x


def hat(kind="closed", seconds=None):
    tau, seconds = {"closed": (0.016, seconds or 0.060), "open": (0.110, seconds or 0.185)}[kind]
    t = tm(seconds)
    out = []
    for scale in (1.0, 1.0133):                      # the right side: a hair bigger cymbal
        m = metal(seconds, scale=scale)
        lo = eq(m, (1500, -50), (2800, -8), (3440, 0), (4200, -8), (8000, -40))
        hi = eq(m, (3000, -50), (5500, -10), (7100, 0), (10000, -2), (13000, -10), (18000, -40))
        x = hi / rms(hi) * np.exp(-t / tau) + 0.25 * lo / rms(lo) * np.exp(-t / (tau * .5))
        chiff = eq(rng("chiff").standard_normal(len(t)) * np.exp(-t / 0.002),
                   (3000, -40), (7000, 0), (12000, -6), (18000, -40))
        out.append(gate(x + 1.2 * chiff / np.abs(chiff).max(), seconds, 0.008))
    return norm(np.stack(out, 1))


def crash(seconds=1.5):
    """Three sizes of the same metal struck together: the top dies first, the
    body rings. A stick's worth of noise at the very start and no more."""
    t = tm(seconds)
    out = []
    for side in (1.0, 1.0133):
        body, air = np.zeros(len(t)), np.zeros(len(t))
        for sc, lvl in ((0.82, 1.0), (1.13, 0.85), (1.51, 0.7)):
            m = metal(seconds, scale=sc * side, floor=1800)
            b = eq(m, (1200, -50), (2400, -8), (3800, 0), (6000, -3), (9000, -14), (16000, -40))
            a = eq(m, (4000, -50), (7000, -4), (9500, 0), (13000, -3), (18000, -30))
            body += lvl * b / rms(b)
            air += lvl * a / rms(a)
        x = body * np.exp(-t / 0.42) + 0.8 * air * (0.7 * np.exp(-t / 0.16) + 0.3 * np.exp(-t / 0.05))
        stick = eq(rng("crashstick").standard_normal(len(t)) * np.exp(-t / 0.004),
                   (1500, -30), (5000, 0), (10000, -3), (18000, -30))
        x = x / np.abs(x).max() + 0.5 * stick / np.abs(stick).max()
        out.append(gate(x * (1 - np.exp(-t / 0.0006)), seconds, 0.25))
    return norm(np.stack(out, 1))


def gate_for(bpm: float) -> float:
    """Seconds a snare or tom stays open: an eighth note less 15 ms.
    0.185 at 150 BPM, 0.1725 at 160, 0.1594 at 172."""
    return 30 / bpm - 0.015


def fill_gate_for(bpm: float) -> float:
    """The same in a fill of sixteenths: a sixteenth less 10 ms (90, 84, 77 ms)."""
    return 15 / bpm - 0.010


GATE = gate_for(150)                 # the longest gate of the game's mission tempos: the chip stores this one
TOM_HZ = 110.0                       # the tom at the note the chip calls o4c


@lru_cache(maxsize=None)
def master(name: str, pitch: float = 1.0, gate_s: float = GATE) -> np.ndarray:
    """A drum at 64 kHz, stereo."""
    if name == "kick":
        return kick()
    if name == "snare":
        return snare(gate_s)
    if name == "tom":
        return tom(TOM_HZ * pitch, gate_s)
    if name == "hat":
        return hat("closed")
    if name == "ohat":
        return hat("open")
    if name == "crash":
        return crash()
    raise KeyError(name)


def resample(x: np.ndarray, sr: int, top: float | None = None) -> np.ndarray:
    """From 64 kHz to sr, band-limited in one step. top: a lower corner, Hz."""
    n = len(x)
    m = int(round(n * sr / SRM))
    X = np.fft.rfft(x, axis=0)[:m // 2 + 1]
    if top:
        f = np.arange(len(X)) * SRM / n
        g = 0.5 + 0.5 * np.cos(np.pi * np.clip((f - top) / (sr / 2 - top), 0, 1))
        X = X * (g if x.ndim == 1 else g[:, None])
    return np.fft.irfft(X, m, axis=0) * (m / n)


@lru_cache(maxsize=None)
def cd(name: str, midi: float = 60.0, variant: int = 0, gate_s: float = GATE) -> np.ndarray:
    """A drum for the CD master: stereo at 44.1 kHz. A tom is made at its pitch.
    gate_s: what gate_for(bpm) says; it matters to snare and tom only."""
    pitch = 2 ** ((midi - 60) / 12) if name == "tom" else 1.0
    m = master(name, pitch, gate_s)
    x = resample(np.pad(m, ((0, 256), (0, 0))), 44100)[:round(len(m) * 44100 / SRM)]
    return norm(x, 1.0).astype(np.float32)


# =============================================================================
# the sound chip's copies
# =============================================================================
# what the chip's four-point interpolation takes away, by frequency over the stored rate
_DROOP = ((0.0, 0.0), (0.10, 0.6), (0.20, 2.5), (0.25, 4.0), (0.30, 5.8), (0.35, 8.0), (0.40, 10.6),
          (0.45, 13.7), (0.50, 17.3))
#        name: (rate, seconds stored, treble lift?)
CHIP = {"kick": (16000, 0.150, False), "snare": (24000, 0.185, True), "tom": (16000, 0.250, False)}
HAT_LOOP, CRASH_HEAD, CRASH_LOOP = 2048, 1440, 4096


def lift(x: np.ndarray, most_db: float = 5.0) -> np.ndarray:
    """Treble put back before coding, for bright drums only: the interpolation's
    droop undone, by 5 dB at most (more would feed the coding noise)."""
    f = np.fft.rfftfreq(len(x), 1.0)
    db = np.minimum(np.interp(f, [p[0] for p in _DROOP], [p[1] for p in _DROOP]), most_db)
    return np.fft.irfft(np.fft.rfft(x) * 10 ** (db / 20), len(x))


def _blocks(x: np.ndarray) -> np.ndarray:
    """Whole 16-sample blocks, the last one faded to nothing."""
    x = np.pad(x, (0, -len(x) % 16)).copy()
    x[-16:] *= np.linspace(1, 0, 16)
    return x


@lru_cache(maxsize=None)
def chip(name: str) -> tuple:
    """-> (samples at the drum's own rate, rate, loop start or None). Mono: one side
    of the master, never the sum (the two rooms would half cancel)."""
    if name in CHIP:
        rate, seconds, bright = CHIP[name]
        src = tom(TOM_HZ, seconds) if name == "tom" else master(name)
        x = resample(np.pad(src[:, 0], (0, 256)), rate, top=0.92 * rate / 2)[:int(seconds * rate)]
        if bright:
            x = lift(np.pad(x, (0, 64)))[:len(x)]
        return norm(_blocks(x), 1.0), rate, None
    if name == "hat":                                # one seamless loop for both hats; the envelope decays it
        rate = 32000
        x = metal(HAT_LOOP / rate, top=14000, grid=rate / HAT_LOOP, sr=rate)
        X, f = np.fft.rfft(x), np.maximum(np.fft.rfftfreq(HAT_LOOP, 1 / rate), 1)
        pts = (3000, -50), (5500, -10), (7100, 0), (10000, -2), (13000, -10), (16000, -40)
        X *= 10 ** (np.interp(np.log(f), np.log([p[0] for p in pts]), [p[1] for p in pts]) / 20)
        return norm(np.fft.irfft(X, HAT_LOOP), 1.0), rate, 0
    if name == "crash":                              # the struck front, then a loop of the same metal
        rate = 24000
        head = resample(np.pad(master("crash")[:, 0], (0, 256)), rate, top=0.92 * rate / 2)[:CRASH_HEAD + 480]
        loop = np.zeros(CRASH_LOOP)
        for sc, lvl in ((0.82, 1.0), (1.13, 0.85), (1.51, 0.7)):
            loop += lvl * metal(CRASH_LOOP / rate, top=11000, scale=sc, grid=rate / CRASH_LOOP, sr=rate, floor=1800)
        X, f = np.fft.rfft(loop), np.maximum(np.fft.rfftfreq(CRASH_LOOP, 1 / rate), 1)
        pts = (1200, -50), (2400, -8), (3800, 0), (6000, -3), (9000, -12), (12000, -40)
        loop = np.fft.irfft(X * 10 ** (np.interp(np.log(f), np.log([p[0] for p in pts]), [p[1] for p in pts]) / 20),
                            CRASH_LOOP)
        loop *= rms(head[CRASH_HEAD - 240:CRASH_HEAD + 240]) / rms(loop)
        x = np.concatenate([head[:CRASH_HEAD], loop])
        fade = np.linspace(0, 1, 480)                # the front hands over to the loop in 20 ms
        x[CRASH_HEAD - 480:CRASH_HEAD] = head[CRASH_HEAD - 480:CRASH_HEAD] * (1 - fade) + loop[-480:] * fade
        return norm(x, 1.0), rate, CRASH_HEAD
    raise KeyError(name)
