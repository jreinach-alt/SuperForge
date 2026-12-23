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
WHEEL_SET = 352                 # tiles set aside for a wheel: 11 rows of 32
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


def pair(im, du, dv):
    """each texel with the one (du, dv) beside it in the high nibble: where a turned
    line steps by exactly that, one read fetches both pixels"""
    n, d = im.size[0], im.tobytes()
    return bytes(d[v * n + u] | (d[(v + dv) * n + u + du] << 4 if 0 <= u + du < n and 0 <= v + dv < n else 0)
                 for v in range(n) for u in range(n))


PAIRS = [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)]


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
    out += bytes([2, 3, 3, 3, 3, 3, 3, 2])      # the pinion, 26 lines in radius, in its 8x8 box
    return bytes(out).ljust(1980, b"\0")


def hidden(b, pri):
    """20 bands x (first column, one past the last) of the 24-column box that the
    bearing post covers whole: nobody can see them, so nobody draws them"""
    out = bytearray()
    for r in range(1, 1 + UP + DN):
        h = [c for c in range(24) if pri.getpixel((c + 2, r)) and all(v & 15 for v in cut(b, (c + 2) * 8, r * 8))]
        a, z = (h[0], h[-1] + 1) if h else (24, 24)
        assert h == list(range(a, z)) if h else True, "the post is one block"
        out += bytes([a, z])
    return bytes(out)


def light():
    """20 x 32 tilemap words, tile number 0: the wheel palette the light gives each cell"""
    out = []
    for r in range(UP + DN):
        for c in range(32):
            y, x = (r - UP + .5) * 8, (c - HUB[0] // 8 + .5) * 8 / ASPECT
            t = (x * 0.80 + y * 0.60) / R
            out.append((0 if t < -0.38 else 1 if t < 0.30 else 2) << 10)
    return words(out)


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
    out = bytearray([12, 0x60, 0x80])
    for e in range(50):
        t = min(1.0, max(0.0, (e * 4 - 30) / 140))
        a = min(31, round(t * 4 + step * 0.62))
        b = min(31, round(t * 3 + step * 0.5))
        out += bytes([4, 0x60 | a, 0x80 | b])
    return bytes(out + b"\0").ljust(160, b"\0")


GLYPHS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,'-"
SLOTS = [*range(268, 272), *range(276, 288), *range(292, 304), *range(308, 320)]


def lettering(spr):
    """the words' letters, into the OBJ names nothing else uses: brass, lit from above,
    with a dark edge below and to the right. The face is vendor/fonts/unscii-8"""
    face = {}
    for line in (ART.parent.parent / "fonts" / "unscii-8.hex").read_text().split():
        code, bits = line.split(":")
        if len(bits) == 16:
            face[int(code, 16)] = bytes.fromhex(bits)
    table = bytearray(64)
    for ch, slot in zip(GLYPHS, SLOTS):
        g = face[ord(ch)]

        def on(x, y):
            return 0 <= x < 8 and 0 <= y < 8 and g[y] >> (7 - x) & 1
        for y in range(8):
            for x in range(8):
                v = (3 if y < 3 else 2) if on(x, y) else 1 if on(x - 1, y - 1) or on(x, y - 1) or on(x - 1, y) else 0
                spr.putpixel(((slot & 15) * 8 + x, (slot >> 4) * 8 + y), v)
        table[ord(ch) - 32] = slot - 256
    return bytes(table)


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
    for k, (du, dv) in enumerate(PAIRS):
        p = pair(w0, du, dv)
        blobs |= {f"colo_p{k}{h}": p[h * 32768:h * 32768 + 32768] for h in (0, 1)}
    blobs["colo_bchr"], blobs["colo_bmap"] = body(b, pri)
    blobs["colo_glyph"] = lettering(spr)
    blobs["colo_ochr"] = b"".join(tile4(cut(spr, (n & 15) * 8, (n >> 4) * 8)) for n in range(128, 320))
    pal = palette(b, 128) + palette(spr, 128)
    pal[177:180] = [(20, 10, 8), (208, 132, 48), (255, 222, 140)]   # the words
    #      # the wheel's three sit in the body's 0-2
    lamp = [is_lamp(c) and 48 <= i < 128 for i, c in enumerate(pal)]
    keep = set(range(128, 144)) | set(range(160, 192))  # sparks and the keeper have their own light
    blobs["colo_pals"] = b"".join(
        words(rgb555(c) if i in keep else rgb555(dim(c, k, lamp[i])) for i, c in enumerate(pal))
        for k in range(16))
    blobs["colo_cold"] = b"".join(shade(k) for k in range(16))
    blobs["colo_sin"] = words(round(32767 * math.sin(2 * math.pi * i / 1024)) for i in range(1280))
    blobs["colo_hw"] = half_widths()
    blobs["colo_light"] = light()
    blobs["colo_hid"] = hidden(b, pri)
    cov, hid = half_widths()[R * 20:R * 20 + 20], blobs["colo_hid"]
    need = sum(1 for k in range(20) for c in range(12 - cov[k], 12 + cov[k])
               if not hid[k * 2] <= c < hid[k * 2 + 1])
    assert need <= WHEEL_SET, f"the docked wheel needs {need} tiles"
    blobs["colo_zoom"] = zoom()
    for n, d in blobs.items():
        (out / f"{n}.bin").write_bytes(d)


if __name__ == "__main__":
    main()
