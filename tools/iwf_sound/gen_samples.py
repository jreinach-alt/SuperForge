"""gen_samples.py OUTDIR: every sample of the IRONWORKS sound bank, made from arithmetic.

Nothing here is recorded or taken from anywhere: sines, shaped noise, FM and a
room made of random reflections (kit.py, our gated drum kit, lends its tools and
three of its drums). Each sample is made at 64 kHz and brought down to its own
rate, mono 16-bit. gen_tones.py adds the instruments of the music.
"""
import json, sys, wave
from pathlib import Path
import numpy as np
import kit
from kit import SRM, TAU, conv, eq, gate, gated, norm, resample, rms, rng


def noise(key, n):
    return rng(key).standard_normal(n)


def fit(x, n):
    return np.pad(x, (0, max(0, n - len(x))))[:n]


def at(x, seconds, n):
    """x, started late, in a buffer of n."""
    return fit(np.concatenate([np.zeros(int(seconds * SRM)), x]), n)


def unit(x):
    return x / np.abs(x).max()


def sweep(f0, f1, tau, n, phase=0.0):
    t = np.arange(n) / SRM
    return np.sin(TAU * np.cumsum(f1 + (f0 - f1) * np.exp(-t / tau)) / SRM + phase)


def modes(rows, n):
    """Struck metal: (Hz, level, decay seconds) rows."""
    t = np.arange(n) / SRM
    return sum(a * np.sin(TAU * f * t + rng("mode", f).uniform(0, TAU)) * np.exp(-t / tau) for f, a, tau in rows)


def moving(x, points, step=0.010):
    """A filter that moves: points(seconds) -> eq points, cross-faded in slices."""
    n, h = len(x), int(step * SRM)
    w = np.sin(np.pi * (np.arange(2 * h) + .5) / (2 * h)) ** 2      # two overlapped add up to one
    src, out = np.pad(x, (h, 3 * h)), np.zeros(n + 5 * h)
    for k in range(0, n + h, h):
        y = eq(np.pad(src[k:k + 2 * h] * w, (0, h)), *points(max(0, k - h) / SRM))
        out[k:k + len(y)] += y
    return out[h:h + n]


def bumps(*humps, floor=-30, width=0.22, top=6000):
    """An eq curve with a hump at each (Hz, dB): a throat."""
    g = np.geomspace(60, 20000, 60)
    db = np.full(60, float(floor))
    for f, a in humps:
        db = np.maximum(db, a - 14 * (np.log(g / f) / width / 2) ** 2)
    db -= np.maximum(0, 18 * np.log2(g / top))
    return tuple(zip(g, db))


# ---- weapons -------------------------------------------------------------------

def tack():
    """The tacker: compressed air, a tack, a bolt sliding home. Under 0.12 s."""
    s = 0.112
    n = int(s * SRM); t = np.arange(n) / SRM
    crack = eq(noise("lc", n), (120, -30), (500, -7), (1100, 0), (2600, 0), (5000, -5), (9000, -20))
    crack *= 0.8 * np.exp(-t / 0.007) + 0.2 * np.exp(-t / 0.028)
    body = sweep(430, 125, 0.011, n) * np.exp(-t / 0.028)
    dry = np.tanh(3.0 * (1.35 * unit(crack) + 0.85 * body))
    bolt = unit(modes(((1480, 1, .010), (2310, .8, .008), (3270, .5, .006)), int(.05 * SRM)))
    dry += 0.20 * at(bolt, 0.062, n)
    x = gated(dry, "light", s, -18, droop=-14, tilt=((100, -20), (250, 0), (2000, -3), (6000, -20)))[:, 0]
    return norm(np.tanh(2 * norm(x, 1)))


def breech():
    """The breaker: the same family an octave down, with the hall in it."""
    s = 0.360
    n = int(s * SRM); t = np.arange(n) / SRM
    crack = eq(noise("hc", n), (100, -20), (350, -4), (900, 0), (2400, 0), (4200, -5), (8000, -26))
    crack *= 0.6 * np.exp(-t / 0.018) + 0.4 * np.exp(-t / 0.080)
    low = eq(noise("hl", n), (60, -14), (130, 0), (420, 0), (900, -8), (2500, -30)) * np.exp(-t / 0.12)
    dry = np.tanh(0.9 * crack / rms(crack[:3000]) + 0.63 * low / rms(low[:3000])
                  + 1.8 * sweep(260, 52, 0.022, n) * np.exp(-t / 0.10))
    x = gated(dry, "heavy", s, -11, droop=-20, tilt=((80, -20), (220, -2), (700, 0), (1800, 0), (4000, -10)),
              dark=(7000, 1800))[:, 0]
    return norm(np.tanh(3 * norm(x, 1)))             # all the level the chip has: this is the loudest gun


def clank():
    """Two pieces of steel meeting: a latch, a breech, a lever."""
    n = int(0.062 * SRM)
    one = modes(((980, .8, .016), (1710, 1, .013), (2450, .8, .010), (3380, .5, .008), (4690, .3, .005)), n)
    tick = eq(noise("ck", n) * np.exp(-np.arange(n) / SRM / .0012), (700, -25), (2500, 0), (7000, -4), (12000, -24))
    one = unit(one) + .8 * unit(tick)
    return norm(np.tanh(1.5 * (.55 * one + at(one, 0.021, n))))


# ---- the world -----------------------------------------------------------------

def brick():
    """A tack in masonry: a dull smack, then grit falling."""
    n = int(0.100 * SRM); t = np.arange(n) / SRM
    x = eq(noise("br", n), (150, -18), (420, -2), (1300, 0), (3200, -5), (7000, -22)) * np.exp(-t / 0.011)
    x = unit(x) + 0.7 * sweep(300, 150, .008, n) * np.exp(-t / .016)
    g = rng("grit")
    for _ in range(13):
        m = int(.012 * SRM)
        c = 1500 * 2 ** g.uniform(-.8, .9)
        grain = eq(g.standard_normal(m) * np.exp(-np.arange(m) / SRM / .0022), (c / 3, -30), (c, 0), (c * 3, -26))
        when = .016 + .072 * g.random() ** 1.3
        x += at(.42 * g.uniform(.4, 1) * np.exp(-when / .06) * unit(grain), when, n)
    return norm(np.tanh(1.5 * x))


PLATE = ((655, .55, .10), (1093, .8, .12), (1640, 1, .10), (2390, .8, .07), (3281, .55, .05), (4453, .3, .03))


def plate():
    """Steel struck: 30 ms of the blow, then a loop of the plate ringing. The
    loop's partials sit on its own grid (24000 / 1024 Hz), so it has no seam."""
    rate, head, loop = 24000, 720, 1024
    t = (np.arange(head + loop) - head) / rate
    x = np.zeros(head + loop)
    for f, a, tau in PLATE:
        f = round(f * loop / rate) * rate / loop
        fall = 1 + 2 * np.exp(-(t + head / rate) / .008) * np.clip(-t * rate / head, 0, 1)
        x += .5 * a * fall * np.sin(TAU * f * t + rng("pl", round(f)).uniform(0, TAU))
    m = int(.030 * SRM)
    hit = eq(noise("pk", m) * np.exp(-np.arange(m) / SRM / .0016), (500, -20), (2200, 0), (6500, -2), (11000, -20))
    hit = resample(unit(hit), rate)
    x[:len(hit)] += 1.2 * hit * np.linspace(1, 0, len(hit))
    return norm(x), rate, head


def step():
    """A boot on a steel floor: the heel, then the sole."""
    n = int(0.105 * SRM); t = np.arange(n) / SRM
    heel = sweep(190, 82, .010, n) * np.exp(-t / .020)
    pad = eq(noise("st", n), (100, -12), (300, 0), (900, -4), (2600, -14), (6000, -34)) * np.exp(-t / .009)
    sole = eq(noise("so", n), (200, -14), (700, 0), (2000, -3), (5000, -20)) * np.exp(-((t - .058) / .013) ** 2)
    pan = modes(((410, 1, .018), (690, .7, .014)), n)
    return norm(np.tanh(1.2 * (heel + .8 * unit(pad) + .30 * unit(sole) + .16 * unit(pan))))


def boom():
    """Something heavy coming apart."""
    s = 0.46
    n = int(s * SRM); t = np.arange(n) / SRM
    x = moving(noise("bo", n), lambda u: ((30, -20), (90, -4), (300, 0), (750 + 2200 * np.exp(-u / .08), 0),
                                          (2200 + 4200 * np.exp(-u / .08), -20), (12000, -55)))
    x = unit(x) * (.6 * np.exp(-t / .055) + .4 * np.exp(-t / .22))
    x = 1.5 * x + .65 * sweep(170, 42, .05, n) * np.exp(-t / .17)
    g = rng("shards")
    for _ in range(9):
        when, f = .05 + .36 * g.random(), 500 * 2 ** g.uniform(0, 1.8)
        x += at(.20 * np.exp(-when / .25) * modes(((f, 1, .012), (f * 1.53, .7, .010), (f * 2.31, .4, .007)),
                                                   int(.05 * SRM)), when, n)
    return norm(gate(np.tanh(3.4 * x), s, .10))


# ---- voices --------------------------------------------------------------------

def grunt():
    """The player struck: a blow, and the breath it drives out of him."""
    s = 0.25
    n = int(s * SRM); t = np.arange(n) / SRM
    wander = np.cumsum(noise("jit", n)) / np.sqrt(SRM) * 5
    ph = np.cumsum(118 + 52 * np.exp(-t / .035) - 60 * t + wander) / SRM
    glot = eq(2 * (ph % 1) - 1, (60, -6), (130, 0), (500, -3), (2000, -14), (6000, -28))
    air = eq(noise("air", n), (300, -14), (1000, 0), (4000, -4), (8000, -20))
    src = glot / rms(glot) * (.4 + .6 * np.minimum(1, t / .012))
    src += .55 * air / rms(air) * (np.exp(-t / .020) + .25 + .7 * np.clip((t - .13) / .1, 0, 1))
    v = moving(src, lambda u: bumps((560 - 500 * u, 0), (1080 - 500 * u, -4), (2350, -13), (3300, -19), floor=-34))
    env = np.minimum(1, t / .006) * np.interp(t, (0, .03, .12, s), (1, .9, .55, 0))
    x = unit(v) * env + .55 * sweep(210, 75, .012, n) * np.exp(-t / .025)
    return norm(gate(np.tanh(1.8 * x), s, .03))


def bark():
    """The riveter's voice: a thin relay chatter that opens like a mouth."""
    s = 0.27
    n = int(s * SRM); t = np.arange(n) / SRM
    hump = np.exp(-((t - .09) / .06) ** 2)
    ph = TAU * np.cumsum(205 * (1 + .55 * hump - .5 * t)) / SRM
    idx = 1.2 + 4.2 * hump
    x = np.sin(ph + idx * np.sin(1.414 * ph)) + .5 * np.sin(2.02 * ph + idx * .7 * np.sin(.5 * ph))
    chat = .35 + .65 * (np.sin(TAU * np.cumsum(46 - 40 * t) / SRM) > -.2)
    w = np.hanning(200)
    chat = conv(chat, w / w.sum(), n)
    mouth = lambda u: np.exp(-((u - .09) / .065) ** 2)
    x = moving(x * chat, lambda u: bumps((420 + 900 * mouth(u), 0), (1500 + 1300 * mouth(u), -4), (3600, -14), floor=-26))
    x = unit(x) + .12 * unit(eq(noise("bk", n), (800, -20), (2400, 0), (6000, -10))) * chat
    env = np.minimum(1, t / .008) * np.interp(t, (0, .10, .2, s), (.8, 1, .75, 0))
    return norm(gate(np.tanh(2.2 * x * env), s, .03))


def roar():
    """The big machines' voice: a bearing with no oil and a chest behind it."""
    s = 0.56
    n = int(s * SRM); t = np.arange(n) / SRM
    hump = np.exp(-((t - .17) / .12) ** 2)
    f0 = 66 * (1 + .30 * hump - .25 * t)
    x = np.zeros(n)
    for det, lvl in ((1, 1), (1.031, .9), (1.52, .55)):
        x += lvl * (2 * ((np.cumsum(f0 * det) / SRM + .3 * det) % 1) - 1)
    rough = .55 + .45 * np.sin(TAU * np.cumsum(27 + 16 * hump) / SRM)
    grit = eq(noise("ro", n), (150, -10), (500, 0), (1800, -2), (5000, -18)) * rough ** 2
    x = np.tanh(1.6 * x * rough) + .18 * grit / rms(grit)
    mouth = lambda u: np.exp(-((u - .19) / .13) ** 2)
    x = moving(x, lambda u: bumps((120, -2), (330 + 420 * mouth(u), 0), (980 + 760 * mouth(u), -5), (2500, -15), floor=-28))
    x = unit(x) + .05 * modes(((1190, 1, .3), (1873, .7, .22), (2711, .5, .15)), n) * rough ** 3
    env = np.minimum(1, t / .03) * np.interp(t, (0, .16, .36, s), (.65, 1, .7, 0))
    return norm(gate(np.tanh(2.0 * x * env), s, .06))


def zap():
    """An arc let go: a tear, a falling buzz, no whistle."""
    s = 0.20
    n = int(s * SRM); t = np.arange(n) / SRM
    ph = np.cumsum(95 + 330 * np.exp(-t / .045)) / SRM
    buzz = (2 * (ph % 1) - 1) + .6 * np.sign(np.sin(TAU * 1.498 * ph))
    x = .55 * buzz + .8 * noise("za", n) * (.3 + .7 * ((ph * 2) % 1 < .4)) * np.exp(-t / .05)
    x = moving(x, lambda u: ((60, -10), (160, 0), (500 + 2300 * np.exp(-u / .05), 0),
                             (1300 + 5200 * np.exp(-u / .05), -22), (12000, -60)))
    x = unit(x) + .7 * sweep(260, 60, .02, n) * np.exp(-t / .05)
    return norm(gate(np.tanh(2.4 * x * np.interp(t, (0, .05, s), (1, .8, .12))), s, .05))


# ---- loops ---------------------------------------------------------------------

def loop_of(rows, size):
    """A loop from (cycles in the loop, level) rows: seamless by construction."""
    t = np.arange(size) / size
    return norm(sum(a * np.sin(TAU * k * t + rng("lp", k, size).uniform(0, TAU)) for k, a in rows if k < .45 * size))


def motor():
    """Gears turning under load: 16 cycles of a buzz, each tooth a little different."""
    rows = [(16 * h, 1 / h ** 1.15) for h in range(1, 13)]
    rows += [(16 * h + d, .45 / h ** 1.1) for h in range(1, 10) for d in (-3, -1, 2, 5)]
    return loop_of(rows + [(8, .4), (4, .25)], 1024), 16000, 0


def coil():
    """A transformer at one pitch, odd harmonics over a rounded top: the charge."""
    rows = [(4 * h, 1 / h ** 1.3 * (1 if h % 2 else .45)) for h in range(1, 14)] + [(5, .25), (13, .12), (11, .10)]
    return loop_of(rows, 256), 32000, 0


def chime():
    """A struck brass-and-glass note, round: the good news."""
    rate, head, loop = 16000, 1024, 64               # the loop is 2 cycles: 500 Hz at the stored rate
    f = 2 * rate / loop
    t = np.arange(head + loop) / rate
    d = np.clip(1 - t / (head / rate), 0, 1) ** 2
    x = .8 * np.sin(TAU * f * t) + .28 * np.sin(TAU * 2 * f * t)
    x += d * (.5 * np.sin(TAU * 3 * f * t) * np.exp(-t / .03) + .35 * np.sin(TAU * 5.4 * f * t) * np.exp(-t / .009)
              + .25 * np.sin(TAU * 4 * f * t) * np.exp(-t / .02))
    return norm(x * np.minimum(1, t / .0015)), rate, head


ONE_SHOTS = {"tack": (tack, 22000), "breech": (breech, 14000), "clank": (clank, 24000), "brick": (brick, 16000),
             "step": (step, 12000), "boom": (boom, 10000), "grunt": (grunt, 12000), "bark": (bark, 14000),
             "roar": (roar, 10000), "zap": (zap, 14000)}
LOOPED = {"plate": plate, "motor": motor, "coil": coil, "chime": chime}
KIT = ("kick", "snare", "hat")
BRIGHT = ("tack", "clank", "brick")                  # treble put back for the chip's interpolation


def build(extra=None):
    """name -> (samples, rate, loop start or None)."""
    out = {}
    for name, (fn, rate) in ONE_SHOTS.items():
        x = fn()
        n = int(len(x) * rate / SRM)
        x = np.pad(x, (0, 512 + -len(x) % 64))
        rate_grid = np.pad(x, (0, -len(x) % (SRM // np.gcd(SRM, rate))))
        x = resample(rate_grid, rate, top=.92 * rate / 2)[:n]
        if name in BRIGHT:
            x = kit.lift(np.pad(x, (0, 64)), 4.0)[:n]
        out[name] = (norm(kit._blocks(x), 1.0), rate, None)
    for name, fn in LOOPED.items():
        x, rate, loop = fn()
        out[name] = (norm(x, 1.0), rate, loop)
    out.update((name, kit.chip(name)) for name in KIT)
    out.update(extra() if extra else {})
    return out


def save(path, x, rate):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 0.92 * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    d = Path(sys.argv[1]); d.mkdir(parents=True, exist_ok=True)
    from gen_tones import tones
    total = 0
    for name, (x, rate, loop) in build(tones).items():
        assert len(x) % 16 == 0 and (loop or 0) % 16 == 0, name
        save(d / f"{name}.wav", x, rate)
        total += len(x) // 16 * 9
        print(f"{name:9s} {rate:6d} Hz {len(x):6d} samples {len(x)//16*9:5d} B  loop {loop}")
    print("total", total, "B")
