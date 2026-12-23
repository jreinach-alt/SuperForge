#!/usr/bin/env python3
"""gen_nightwheel_assets.py — pack vendor/art/nightwheel into the nightwheel rail's ROM blobs.

    gen_nightwheel_assets.py OUTDIR

The pictures are converted Blender renders (vendor/art/nightwheel/README.md). This
tool only packs them and computes the tables the SA-1 and the S-CPU read. No
randomness, no numpy: the same bytes on every machine.
"""
import math
import sys
from pathlib import Path

from PIL import Image

ART = Path(__file__).resolve().parent.parent / "vendor" / "art" / "nightwheel"
W, H = 256, 200                 # the picture
HUB = (112, 104)                # the wheel's hub on it
R = 96                          # the wheel's radius, lines, when docked
UP, DN = 12, 8                  # tile rows above / below the hub
ASPECT = 7 / 8                  # pixels across per line down (pixels are 8:7)
DEPTH = 30.0                    # camera to the docked wheel, scene units
FAR = 0.36                      # the wheel's scale at the bore's far stop
ROWS = 83                       # the tower: 83 tile rows, the roof first
HALL_ROW = 58                   # the hall's first; its picture is rows 58-82
MOON_R = 68                     # the moon's radius, lines, when it hangs
MOON_UP = 10                    # its tile rows above and below its middle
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


# BG2's tiles that are no row's own, numbered from its CHR base (nightwheel.inc)
T_DOWN, T_UP, T_BLANK = 186, 188, 191
LITERAL = 0x8000                # a cell that names one of those (V-flip is never used)
CLEAR = 0xFFFF                  # a cell with nothing in it
CHAIN_PAL = 4
# the chain's channels: columns, tower rows, which way it runs
CHAINS = [((29, 30), range(4, 21), T_DOWN), ((1, 2), range(4, 21), T_UP),
          ((29, 30), range(27, 48), T_DOWN), ((29, 30), range(50, 79), T_DOWN)]


def tower(roof, low, pri):
    """83 rows x (32 tiles, 32 cells). A row's tiles always land in one block of 32 VRAM
    tiles, column by column, so a cell is only a palette and a priority; the S-CPU adds
    the block. Cells that name a tile of their own (the chain) are marked"""
    tiles, cells = bytearray(), []
    for r in range(ROWS):
        im, y = (roof, r * 8) if r < 25 else (low, r * 8 - 200)
        for c in range(32):
            px = cut(im, c * 8, y)
            tiles += tile4([v & 15 for v in px])
            pal = max(v >> 4 for v in px)
            w = pal << 10 | (0x2000 if pri.getpixel((c, r)) else 0)
            cells.append(w if any(v & 15 for v in px) else CLEAR)
    for cols, rows, t in CHAINS:
        for r in rows:
            for k, c in enumerate(cols):
                cells[r * 32 + c] = LITERAL | k << 14 | CHAIN_PAL << 10 | (t + (r & 1))
    return bytes(tiles), words(cells)


def chain(im, pal):
    """16 places of the chain x (2 tiles running down, 2 running up); the right half of
    the channel is their mirror. Its greys are the nearest in the palette it shares"""
    want = {0: (10, 10, 14), 1: (22, 22, 28), 2: (58, 62, 70), 3: (104, 110, 118), 4: (160, 166, 172), 5: (216, 220, 224)}
    own = pal[CHAIN_PAL * 16 + 1:CHAIN_PAL * 16 + 16]
    near = {k: 1 + min(range(15), key=lambda i: sum((a - b) ** 2 for a, b in zip(own[i], c))) for k, c in want.items()}
    out = b""
    for p in range(16):
        for way in (-p, p):
            px = [near[im.getpixel((x, (y + way) % 16))] for y in range(16) for x in range(8)]
            out += tile4(px[:64]) + tile4(px[64:])
    return out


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


def moon_widths():
    """as above for the moon, whose middle is on a tile edge: 20 bands x radii 0-68"""
    out = bytearray()
    for r in range(MOON_R + 1):
        for band in range(-MOON_UP, MOON_UP):
            near = min(abs(band), abs(band + 1)) * 8
            out.append(0 if near >= r else
                       min(12, math.ceil(ASPECT * math.sqrt(r * r - near * near) / 8)))
    return bytes(out).ljust(1620, b"\0")


def hidden(b, pri):
    """20 bands x (first column, one past the last) of the 24-column box that the
    bearing post covers whole: nobody can see them, so nobody draws them"""
    out = bytearray()
    for r in range(1, 1 + UP + DN):
        h = [c for c in range(24) if pri.getpixel((c + 2, r + HALL_ROW)) and all(v & 15 for v in cut(b, (c + 2) * 8, (r + HALL_ROW) * 8 - 200))]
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


def moon_light():
    """the moon is full: one palette. (A shadowed side by cells was tried: its edge is a
    staircase of 8-line steps on so large and smooth a thing)"""
    return bytes(1280)


def moon_zoom():
    """256 sizes as the moon comes up: steps, radius, sheet; then its height above its last place"""
    out = []
    for i in range(256):
        t = i / 255
        s = 0.30 + 0.70 * t ** 1.15
        small = s <= 0.5
        k = s * 2 if small else s
        out += [round(256 / (k * ASPECT)), round(256 / k), min(MOON_R, math.ceil(MOON_R * s)), int(small)]
    return words(out)


def moon_path():
    """256 heights: lines below its last place. It clears the gantry early, then climbs slower"""
    return words(round(98 * (1 - i / 255) ** 1.35) for i in range(256))


NIGHT = (48, 88, 176)           # the sky at its brightest, before the table takes from it


def night(k, y):
    """what is taken from the sky on picture line y at night k of 15 (dark .. moonlit): (r and g, b)"""
    up, dark = max(0.0, 1 - y / 176), 1 - k / 15
    return min(31.0, up * 5 + dark * 9), min(31.0, up * 9 + dark * 11)


def sky():
    """16 nights x a 408-B COLDATA table with an entry for every line. The console has 32
    levels, far too few for so slow a slope: between two of them the lines alternate in a
    pattern of four, so there is no edge to see"""
    out, order = bytearray(), (0.125, 0.625, 0.375, 0.875)
    for k in range(16):
        lines = bytearray()
        for y in range(200):
            a, b = night(k, y)
            lines += bytes([0x60 | int(a + order[y % 4]), 0x80 | int(b + order[(y + 1) % 4])])
        t = bytes([12, 0x60, 0x80, 0x80 | 100]) + lines[:200] + bytes([0x80 | 100]) + lines[200:] + b"\0"
        out += t.ljust(408, b"\0")
    return bytes(out)


def star(i, k):
    """a star's colour i of 16 at brightness step k: it drowns in the sky as that brightens"""
    t = min(1.0, max(0.0, (k - 8) / 4))
    a, b = night(min(15, max(0, (k - 8) * 2)), 90)
    at = [max(0, NIGHT[c] - 8 * (a, a, b)[c]) for c in range(3)]
    own = (150 + i * 6, 160 + i * 6, 185 + i * 4)
    return tuple(own[c] * (1 - t) + at[c] * t for c in range(3))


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
        t = min(1.0, max(0.0, (e * 4 - 20) / 150))
        a = min(31, round(t * 5 + step * 0.62))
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


TITLE = "NIGHTWEL"              # the title's letters, in the order of its tiles


def title():
    """the title's 8 letters, 16x16, as two 32x32 blocks of four: the face doubled with
    its corners cut, brass, lit from above, a dark edge below"""
    face = {}
    for line in (ART.parent.parent / "fonts" / "unscii-8.hex").read_text().split():
        code, bits = line.split(":")
        if len(bits) == 16:
            face[int(code, 16)] = bytes.fromhex(bits)
    out = b""
    for block in (TITLE[:4], TITLE[4:]):
        px = [[0] * 32 for _ in range(32)]
        for k, ch in enumerate(block):
            g = face[ord(ch)]

            def on(x, y):
                return bool(0 <= x < 8 and 0 <= y < 8 and g[y] >> (7 - x) & 1)
            big = set()
            for y in range(8):
                for x in range(8):
                    p, a, b, c, d = on(x, y), on(x, y - 1), on(x + 1, y), on(x - 1, y), on(x, y + 1)
                    q = [p, p, p, p]
                    if c == a and c != d and a != b:
                        q[0] = a
                    if a == b and a != c and b != d:
                        q[1] = b
                    if d == c and d != b and c != a:
                        q[2] = c
                    if b == d and b != a and d != c:
                        q[3] = d
                    big |= {(x * 2 + i % 2, y * 2 + i // 2) for i in range(4) if q[i]}
            ox, oy = k % 2 * 16, k // 2 * 16
            for y in range(16):
                for x in range(16):
                    near = {(x - 1, y - 1), (x, y - 1), (x - 1, y)} & big
                    px[oy + y][ox + x] = (3 if y < 6 else 2) if (x, y) in big else 1 if near else 0
        out += b"".join(tile4([px[r * 8 + y][c * 8 + x] for y in range(8) for x in range(8)])
                        for r in range(4) for c in range(4))
    return out


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)

    def img(n):
        return Image.open(ART / f"{n}.png")
    names = "tower_roof tower_low front wheel_256 wheel_128 pinion_128 moon_256 moon_128 chain sprites"
    roof, low, pri, w0, w1, pin, m0, m1, links, spr = (img(n) for n in names.split())
    blobs = {}

    def halves(n, d):
        for h in range(0, len(d), 32768):
            blobs[f"nw_{n}{h // 32768}"] = d[h:h + 32768]
    lo, hi = sheet([(w0, 0, 0)])
    halves("wlo", lo)
    halves("whi", hi)
    slo, shi = sheet([(w1, 0, 0), (pin.crop((16, 0, 112, 128)), 144, 0), (m1, 0, 128)])
    halves("slo", slo)
    halves("shi", shi)
    mlo, mhi = sheet([(m0, 0, 0)])
    halves("mlo", mlo)
    halves("mhi", mhi)
    for k, (du, dv) in enumerate(PAIRS):
        halves(f"p{k}", pair(w0, du, dv))
    tiles, blobs["nw_cells"] = tower(roof, low, pri)
    halves("rows", tiles.ljust(98304, b"\0"))
    words_pal = {177: (20, 10, 8), 178: (208, 132, 48), 179: (255, 222, 140)}
    blobs["nw_glyph"] = lettering(spr)
    blobs["nw_ochr"] = b"".join(tile4(cut(spr, (n & 15) * 8, (n >> 4) * 8)) for n in range(128, 320))
    keep = img("keeper")
    blobs["nw_keep"] = b"".join(tile4(cut(keep, c * 8, r * 8)) for r in range(keep.size[1] // 8) for c in range(4))
    # ...then the four ages of steam, and the title's letters, which take turns in VRAM
    blobs["nw_keep"] += b"".join(tile4(cut(spr, (f * 4 + c) * 8, (8 + r) * 8))
                                 for f in range(4) for r in range(4) for c in range(4)) + title()
    obj = palette(spr, 128)
    own = set(range(128, 144)) | set(range(160, 192))  # sparks, the keeper and the words have their own light
    for place, back in (("hall", low), ("roof", roof)):
        pal = palette(back, 128) + obj                  # the live part's three sit in 0-2
        for i, c in words_pal.items():
            pal[i] = c
        lamp = [is_lamp(c) and 48 <= i < 128 for i, c in enumerate(pal)]
        blobs[f"nw_{place}"] = b"".join(
            words(rgb555(c) if i in own or (place == "roof" and i < 48) else rgb555(star(i - 208, k)) if place == "roof" and 208 <= i < 224 else rgb555(dim(c, k, lamp[i]))
                  for i, c in enumerate(pal)) for k in range(16))
    blobs["nw_chain"] = chain(links, palette(low, 128))
    blobs["nw_cold"] = b"".join(shade(k) for k in range(16))
    blobs["nw_sky"] = sky()
    blobs["nw_sin"] = words(round(32767 * math.sin(2 * math.pi * i / 1024)) for i in range(1280))
    blobs["nw_hw"] = half_widths() + moon_widths()
    blobs["nw_light"] = light() + moon_light()
    blobs["nw_hid"] = hidden(low, pri)
    cov, hid = half_widths()[R * 20:R * 20 + 20], blobs["nw_hid"]
    need = sum(1 for k in range(20) for c in range(12 - cov[k], 12 + cov[k])
               if not hid[k * 2] <= c < hid[k * 2 + 1])
    assert need <= WHEEL_SET - 6, f"the docked wheel needs {need} tiles"
    assert 2 * sum(moon_widths()[MOON_R * 20:MOON_R * 20 + 20]) <= WHEEL_SET - 6
    blobs["nw_zoom"] = zoom() + moon_zoom() + moon_path()
    for n, d in blobs.items():
        (out / f"{n}.bin").write_bytes(d)


if __name__ == "__main__":
    main()
