#!/usr/bin/env python3
"""gen_colossus_assets.py — pack vendor/art/colossus into the colossus rail's ROM blobs.

    gen_colossus_assets.py OUTDIR

The pictures are converted Blender renders (vendor/art/colossus/README.md). This
tool only packs them and computes the tables the SA-1 and the S-CPU read. No
randomness, no numpy: the same bytes on every machine.
"""
import math
import sys
from pathlib import Path

from PIL import Image

ART = Path(__file__).resolve().parent.parent / "vendor" / "art" / "colossus"
W, H = 256, 200                 # the picture
HUB = (112, 104)                # the wheel's hub on it
R = 96                          # the wheel's radius, lines, when docked
UP, DN = 12, 8                  # tile rows above / below the hub
ASPECT = 7 / 8                  # pixels across per line down (pixels are 8:7)
DEPTH = 30.0                    # camera to the docked wheel, scene units
FAR = 0.36                      # the wheel's scale at the bore's far stop
WHEEL_SET = 384
LIGHTS = 3                      # BG palettes 0-2: the wheel lit, half lit, in shade


def rgb555(c):
    r, g, b = (int(v) >> 3 for v in c)
    return r | g << 5 | b << 10


def words(ws):
    return b"".join(int(w & 0xFFFF).to_bytes(2, "little") for w in ws)


def tile4(px):
    """64 palette indices -> one 4bpp planar tile"""
    out = bytearray(32)
    for y in range(8):
        for x in range(8):
            v, bit = px[y * 8 + x], 0x80 >> x
            for p in range(4):
                if v >> p & 1:
                    out[y * 2 + (p & 1) + (p >> 1) * 16] |= bit
    return bytes(out)


def cut(im, x, y):
    return [im.getpixel((x + i, y + j)) for j in range(8) for i in range(8)]


def palette(im, n):
    p = im.getpalette()[:n * 3]
    p += [0] * (n * 3 - len(p))
    return [tuple(p[i * 3:i * 3 + 3]) for i in range(n)]


def sheet(parts):
    """a 256-texel-wide texture sheet, texels 0-15: the low and the high nibble copy"""
    rows = max(y + im.size[1] for im, x, y in parts)
    lo = bytearray(256 * rows)
    for im, x0, y0 in parts:
        d = im.tobytes()
        w, h = im.size
        for y in range(h):
            lo[(y0 + y) * 256 + x0:(y0 + y) * 256 + x0 + w] = d[y * w:y * w + w]
    return bytes(lo), bytes(v << 4 for v in lo)


def body(im, pri):
    """BG2: tiles (0 = blank), map with palette, flips and the before-the-wheel bit"""
    tiles, seen, tmap = [bytes(32)], {bytes(64): (0, 0)}, []
    for r in range(32):
        for c in range(32):
            if r * 8 >= H:
                tmap.append(0)
                continue
            px = cut(im, c * 8, r * 8)
            pal = max(v >> 4 for v in px)
            t = bytes(v & 15 for v in px)
            if t not in seen:
                n = len(tiles)
                tiles.append(tile4(t))
                fh = b"".join(t[y * 8:y * 8 + 8][::-1] for y in range(8))
                fv = b"".join(t[(7 - y) * 8:(7 - y) * 8 + 8] for y in range(8))
                fb = t[::-1]
                for k, f in ((fb, 0xC000), (fv, 0x8000), (fh, 0x4000), (t, 0)):
                    seen.setdefault(k, (n, f))
            n, f = seen[t]
            front = 0x2000 if pri.getpixel((c, r)) else 0
            tmap.append((n | f | pal << 10 | front) if n else front)
    assert len(tiles) <= 768, f"{len(tiles)} body tiles"
    return b"".join(tiles).ljust(768 * 32, b"\0"), words(tmap)


def dim(c, k, lamp):
    """a colour at brightness step k of 15; lamps stay dark until the rest has begun"""
    t = max(0.0, (k - 5) / 10) if lamp else k / 15
    lo = 0.16 if lamp else 0.13
    f = lo + (1 - lo) * t ** 1.15
    cold = (1 - t) * 0.35
    return (c[0] * f * (1 - cold), c[1] * f * (1 - cold * 0.45), c[2] * f)


def is_lamp(c):
    return 0.35 * c[0] + 0.5 * c[1] + 0.15 * c[2] > 176 and c[0] >= c[2]


def half_widths():
    out = bytearray()
    for r in range(97):
        for band in range(-UP, DN):
            near = min(abs(band), abs(band + 1)) * 8
            out.append(0 if near >= r else
                       min(12, math.ceil(ASPECT * math.sqrt(r * r - near * near) / 8)))
    return bytes(out + b"\4" * 8).ljust(1980, b"\0")


def light():
    out = bytearray()
    for r in range(UP + DN):
        for c in range(32):
            y, x = (r - UP + .5) * 8, (c - HUB[0] // 8 + .5) * 8 / ASPECT
            t = (x * 0.80 + y * 0.60) / R
            out.append((0 if t < -0.38 else 1 if t < 0.30 else 2) << 2)
    return bytes(out)


def zoom():
    """256 places in the bore: texels per pixel across and down (8.8), radius, sheet"""
    out, far = [], DEPTH / FAR - DEPTH
    for i in range(256):
        s = DEPTH / (DEPTH + far * (1 - i / 255))
        small = s <= 0.5
        t = s * 2 if small else s
        out += [round(256 / (t * ASPECT)), round(256 / t), min(R, math.ceil(R * s)), int(small)]
    return words(out)


def shade(step):
    """COLDATA by line: what the dark takes from the wheel. The light falls from above."""
    out = bytearray([12, 0x60 | step, 0x80 | step])
    for e in range(50):
        t = min(1.0, max(0.0, (e * 4 - 30) / 140))
        a = min(31, round(t * 4 + step * 0.9))
        b = min(31, round(t * 3 + step * 0.72))
        out += bytes([4, 0x60 | a, 0x80 | b])
    return bytes(out + b"\0").ljust(160, b"\0")


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)

    def img(n):
        return Image.open(ART / f"{n}.png")
    b, pri, w0, w1, pin, spr = (img(n) for n in ("body", "front", "wheel_256", "wheel_128",
                                                 "pinion_128", "sprites"))
    lo, hi = sheet([(w0, 0, 0)])
    assert len(lo) == 65536
    slo, shi = sheet([(w1, 0, 0), (pin.crop((16, 0, 112, 128)), 144, 0)])
    assert len(slo) == 32768
    blobs = {f"colo_{n}{h}": d[h * 32768:h * 32768 + 32768] for n, d in (("wlo", lo), ("whi", hi)) for h in (0, 1)}
    blobs |= {"colo_slo0": slo, "colo_shi0": shi}
    blobs["colo_bchr"], blobs["colo_bmap"] = body(b, pri)
    blobs["colo_ochr"] = b"".join(tile4(cut(spr, (n & 15) * 8, (n >> 4) * 8)) for n in range(128, 320))
    pal = palette(b, 128) + palette(spr, 128)       # the wheel's three sit in the body's 0-2
    lamp = [is_lamp(c) and 48 <= i < 128 for i, c in enumerate(pal)]
    keep = set(range(128, 144)) | set(range(160, 176))  # sparks and the keeper have their own light
    blobs["colo_pals"] = b"".join(
        words(rgb555(c) if i in keep else rgb555(dim(c, k, lamp[i])) for i, c in enumerate(pal))
        for k in range(16))
    blobs["colo_cold"] = b"".join(shade(k) for k in range(16))
    blobs["colo_sin"] = words(round(32767 * math.sin(2 * math.pi * i / 1024)) for i in range(1280))
    blobs["colo_hw"] = half_widths()
    blobs["colo_light"] = light()
    blobs["colo_zoom"] = zoom()
    for n, d in blobs.items():
        (out / f"{n}.bin").write_bytes(d)


if __name__ == "__main__":
    main()
