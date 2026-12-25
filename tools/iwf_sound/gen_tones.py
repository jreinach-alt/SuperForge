"""The music's own instruments: a bass, a horn for the tunes, a choir of fans.

freq is the note's frequency when the sample plays at 32,000 Hz. Loops hold whole
cycles, so they are seamless; a loop of several cycles carries partials beside
the harmonics, which beat against them and keep a held note alive."""
import numpy as np
from kit import TAU, norm, rng

C4 = 261.6256
INSTRUMENTS = {
    "kick": dict(freq=C4 * 32000 / 16000, first_octave=3, last_octave=4, envelope="gain F127"),
    "snare": dict(freq=C4 * 32000 / 24000, first_octave=4, last_octave=4, envelope="gain F127"),
    "hat": dict(freq=C4, first_octave=4, last_octave=4, envelope="adsr 15 7 0 28"),
    "bass": dict(freq=250.0, first_octave=1, last_octave=3, loop="loop_filter_2", loop_setting=1024, envelope="adsr 15 2 5 12"),
    "horn": dict(freq=500.0, first_octave=2, last_octave=5, loop="loop_filter_1", loop_setting=1536, envelope="adsr 13 2 5 9"),
    "choir": dict(freq=250.0, first_octave=2, last_octave=4, loop="loop_filter_1", loop_setting=0, envelope="adsr 6 0 7 0"),
    "bell": dict(freq=1000.0, first_octave=3, last_octave=5, source="samples/chime.wav", loop="loop_reset_filter", loop_setting=1024,
                 envelope="adsr 15 2 4 17"),
    "spark": dict(freq=500.0, first_octave=3, last_octave=5, source="samples/coil.wav", loop="loop_reset_filter", loop_setting=0,
                  envelope="adsr 15 5 2 21"),
}


def partials(n, cycles, level, top, size=None):
    """A saw-like tone: level(h, t 0..1) gives each harmonic's strength as it runs."""
    t = np.arange(n)
    size = size or n
    u = t / n
    x = np.zeros(n)
    for h in range(1, top + 1):
        x += level(h, u) * np.sin(TAU * h * cycles * t / size + rng("ph", h).uniform(0, .9))
    return x


def bass():
    """Heavy, hollow and a little dirty; the filter shuts in 60 ms. 128 samples a cycle."""
    head, loop = 1024, 256
    n = head + loop
    fall = lambda u: np.clip(1 - u * n / head, 0, 1) ** 2

    def level(h, u):
        corner = 4.5 + 17 * fall(u)
        return (1.0 if h % 2 else .62) / h ** .75 / np.sqrt(1 + (h / corner) ** 6)
    x = partials(n, 1, level, 40, 128)
    return norm(np.tanh(1.3 * norm(x, 1))), 16000, head


def horn():
    """Warm brass: opens in 40 ms, settles round. 64 samples a cycle, 8 cycles in the loop."""
    head, loop = 1536, 512
    n = head + loop
    t = np.arange(n) / 16000

    def level(h, u):
        corner = 2.6 + 3.4 * (1 - np.exp(-t / .022)) * (.45 + .55 * np.exp(-t / .07))
        return 1 / h ** .8 / np.sqrt(1 + (h / corner) ** 5)
    x = partials(n, 1, level, 20, 64)
    for h in range(1, 7):                            # the second player, a shade off: one beat a loop
        x += .30 / h / (1 + (h / 3.5) ** 3) * np.sin(TAU * (8 * h + 1) * np.arange(n) / 512 + rng("b", h).uniform(0, 6))
    return norm(x * np.minimum(1, t / .004)), 16000, head


def choir():
    """Fans in a hall: a dark vowel, many at once. 16 cycles in 2,048 samples."""
    size = 2048
    t = np.arange(size) / size
    x = np.zeros(size)
    for h in range(1, 15):
        f = h * C4
        a = h ** -1.1 * (.35 + np.exp(-((f - 520) / 260) ** 2) + .55 * np.exp(-((f - 1050) / 260) ** 2)
                         + .10 * np.exp(-((f - 2700) / 500) ** 2))
        for d, lvl in ((0, 1), (-1, .5), (1, .45), (2, .18)):
            x += a * lvl * np.sin(TAU * (16 * h + d) * t + rng("ch", h, d).uniform(0, TAU))
    return norm(x), 32000, 0


def tones():
    return {"bass": bass(), "horn": horn(), "choir": choir()}
