#!/usr/bin/env python3
"""gen_nightwheel_samples.py — nightwheel's instruments, made from numbers.

    gen_nightwheel_samples.py assets/audio/nightwheel/samples

Every byte is synthesised here (stdlib, one seeded random source), so the wavs
come out the same every time. Loops are one or two cycles long; the struck things
are short one-shots. The peak stays under 3/4 of full scale, as in
gen_audio_samples.py, for the S-DSP's interpolator.
"""
import math
import random
import struct
import sys
import wave
from pathlib import Path

RATE = 16000
TAU = 2 * math.pi


def write(path, xs, peak=0.70):
    m = max(abs(x) for x in xs)
    n = len(xs) // 16 * 16
    data = [int(round(x / m * peak * 32767)) for x in xs[:n]]
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack(f"<{n}h", *data))


def loop(partials, n=64):
    return [sum(a * math.sin(TAU * k * i / n + p) for k, a, p in partials) for i in range(n)]


def struck(secs, partials, noise=0.0, noise_t=0.004, seed=1, attack=0.0008):
    """decaying partials (hz, level, seconds to 1/e) and a breath of noise at the blow"""
    r, out = random.Random(seed), []
    last = 0.0
    for i in range(int(secs * RATE)):
        t = i / RATE
        last = 0.55 * last + 0.45 * r.uniform(-1, 1)
        x = sum(a * math.sin(TAU * f * t) * math.exp(-t / d) for f, a, d in partials)
        x += noise * last * math.exp(-t / noise_t)
        out.append(x * min(1.0, t / attack) * min(1.0, (secs - t) / 0.01))
    return out


def boom(secs, f0, f1, fall, d, knock):
    r, out, ph, last = random.Random(3), [], 0.0, 0.0
    for i in range(int(secs * RATE)):
        t = i / RATE
        ph += TAU * (f1 + (f0 - f1) * math.exp(-t / fall)) / RATE
        last = 0.8 * last + 0.2 * r.uniform(-1, 1)
        out.append((math.sin(ph) * math.exp(-t / d) + knock * last * math.exp(-t / 0.012)) * min(1, t / .001) * min(1, (secs - t) / .02))
    return out


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    # held: a warm reed-organ pad, a round bass
    write(out / "pad.wav", loop([(1, 1, 0), (2, .42, .7), (3, .20, 1.9), (4, .10, .4), (6, .03, 0)]), .62)
    write(out / "bass.wav", loop([(1, 1, 0), (2, .55, .3), (3, .22, .9), (5, .06, 0)]))
    # struck: a small soft bell for the moon; iron on iron; a clock's tick; a link of chain;
    # the weight of the wheel
    write(out / "celesta.wav", struck(.34, [(500, 1, .16), (1500.6, .30, .06), (2004, .16, .09), (3260, .07, .02)], .03, .002))
    write(out / "anvil.wav", struck(.20, [(412, .8, .07), (987, .6, .055), (1433, .5, .04), (2251, .34, .03), (3307, .2, .02)], .5, .004, 7))
    write(out / "tick.wav", struck(.032, [(1900, .7, .006), (3100, .5, .004), (840, .5, .008)], .5, .003, 5), .6)
    write(out / "link.wav", struck(.075, [(1310, .7, .018), (2170, .6, .016), (3490, .4, .010), (700, .3, .02)], .35, .004, 9), .6)
    write(out / "boom.wav", boom(.30, 150, 47, .035, .11, .7))


if __name__ == "__main__":
    main()
