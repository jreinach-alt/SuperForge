#!/usr/bin/env python3
"""sprites.py - alpenglow's sprite art and the OBJ palettes at every hour.

Sheet: name table 1, 128 x 64 px (128 tiles), then the 128 x 32 px behind the
atlas in name table 0 (tiles 192-255). World sprites that G3_F_LOD steps come
as three sizes side by side.
"""
from __future__ import annotations

import math

import numpy as np

import color as C

# ---- palettes: (golden, dusk, night) ----------------------------------------
# solids: three ramps [dark, light] of four shades at entries 2..13
SOLID = [
    # 0 the plane: red, cream, glass
    [[((86, 14, 40), (255, 92, 44)), ((52, 10, 44), (206, 52, 62)), ((16, 10, 40), (104, 48, 84))],
     [((104, 72, 120), (255, 226, 172)), ((62, 44, 100), (232, 150, 160)), ((24, 30, 72), (140, 164, 216))],
     [((24, 20, 56), (150, 116, 150)), ((18, 14, 44), (110, 72, 120)), ((120, 72, 20), (255, 196, 96))]],
    # 1 balloons: two gores and a basket; from dusk they burn from inside
    [[((116, 20, 44), (255, 104, 48)), ((150, 24, 30), (255, 96, 44)), ((150, 26, 14), (255, 112, 40))],
     [((140, 84, 100), (255, 232, 170)), ((190, 84, 40), (255, 206, 110)), ((196, 92, 24), (255, 222, 120))],
     [((52, 28, 34), (150, 92, 62)), ((60, 26, 24), (170, 84, 40)), ((70, 32, 16), (190, 100, 40))]],
    # 2 stone and lamp
    [[((96, 76, 124), (255, 226, 184)), ((60, 46, 100), (214, 146, 160)), ((26, 34, 78), (132, 158, 212))],
     [((104, 20, 40), (244, 84, 52)), ((66, 14, 44), (190, 54, 66)), ((26, 14, 46), (108, 56, 96))],
     [((120, 90, 80), (255, 236, 170)), ((190, 110, 40), (255, 230, 130)), ((230, 150, 50), (255, 246, 190))]],
    # 3 rock and snow
    [[((92, 84, 160), (255, 196, 150)), ((52, 50, 120), (226, 128, 156)), ((18, 30, 82), (128, 158, 220))],
     [((40, 34, 78), (140, 92, 104)), ((24, 22, 60), (92, 60, 98)), ((8, 14, 42), (46, 62, 108))],
     [((14, 34, 44), (72, 84, 76)), ((10, 22, 42), (44, 50, 74)), ((4, 12, 28), (20, 38, 66))]],
]


def ramp(lo, hi, n):
    a, b = C.to_lab(np.array([lo], float))[0], C.to_lab(np.array([hi], float))[0]
    return C.from_lab(np.array([a + (b - a) * i / (n - 1) for i in range(n)]))


CAR = [((44, 34, 70), (98, 74, 112), (214, 160, 140)), ((34, 26, 62), (78, 58, 104), (170, 116, 140)), ((12, 16, 40), (34, 44, 86), (92, 116, 170))]      # its body, its roof, its panes
MOON = [((228, 96, 60), (255, 206, 150)), ((224, 150, 120), (255, 226, 190)), ((168, 184, 214), (255, 255, 246))]
LAMP = [((255, 150, 50), (255, 246, 206))] * 3
TITLE = [(255, 255, 246), (255, 246, 214), (255, 230, 176), (255, 206, 146), (255, 178, 132), (246, 148, 132), (222, 120, 142)]
SIGNAL = [((200, 30, 20), (255, 150, 120)), ((20, 160, 70), (180, 255, 190))]


def palettes():
    """-> (3, 128, 3) uint8: CGRAM 128-255 at each hour."""
    out = np.zeros((3, 128, 3), np.uint8)
    for t in range(3):
        for p, ramps in enumerate(SOLID):
            for r, hours in enumerate(ramps):
                out[t, p * 16 + 2 + r * 4:p * 16 + 6 + r * 4] = ramp(*hours[t], 4)
        out[t, 81:88] = ramp(*MOON[t], 7)                       # palette 5: moon 1-7, sun 8-11
        out[t, 88:92] = ramp(*(((255, 170, 70), (255, 252, 222)), ((255, 96, 58), (255, 206, 138)), ((255, 96, 58), (255, 206, 138)))[t], 4)      # it reddens as it sinks
        out[t, 97:101] = ramp(*LAMP[t], 4)                      # palette 6: lamps 1-4, signals
        out[t, 101:103] = ramp(*SIGNAL[0], 2)
        out[t, 103:105] = ramp(*SIGNAL[1], 2)
        out[t, 105:107] = ramp((150, 160, 200), (255, 255, 255), 2)
        out[t, 107:110] = CAR[t]                                #   a car 11-13
        out[t, 113:120] = TITLE                                 # palette 7: the title 1-7, its edge 8, small words 9,
        out[t, 120:122] = [(44, 26, 74), (255, 250, 230)]       #   a chair of the lift 10, its lamp 11
        out[t, 122:124] = [[(64, 40, 78), (120, 70, 80)], [(24, 18, 54), (255, 196, 96)], [(10, 14, 36), (255, 206, 110)]][t]
    return C.snap(out)


# ---- art ---------------------------------------------------------------------
B4 = C.BAYER


def disc(n, r, cols, power=1.0):
    y, x = np.mgrid[0:n, 0:n] + .5 - n / 2
    d = np.hypot(x, y) / r
    a = np.zeros((n, n), int)
    m = d < 1
    a[m] = np.array(cols)[np.minimum((d[m] ** power * len(cols)).astype(int), len(cols) - 1)]
    return a


def halo(n, r, core, cols):
    """A lamp: a hard core and a halo thinned by a checkerboard."""
    a = disc(n, r, cols)
    y, x = np.mgrid[0:n, 0:n]
    a[((x + y) & 1 == 0) & (disc(n, core, [1]) == 0)] = 0
    k = disc(n, core, [4])
    a[k > 0] = 4
    return a


def moon():
    n, r = 32, 11.5
    y, x = np.mgrid[0:n, 0:n] + .5 - n / 2
    d = np.hypot(x, y)
    lum = np.full((n, n), 6.3)
    for cx, cy, cr, k in ((-4, -3, 4.2, 1.7), (2.5, -5, 3.0, 1.3), (3.4, 2.4, 3.8, 1.5), (-3, 4.6, 2.6, 1.1), (6.8, -1.4, 1.8, .9)):
        lum -= k * np.clip(1.25 - np.hypot(x - cx, y - cy) / cr, 0, 1)
    lum -= 1.6 * np.clip((d - 9) / 3, 0, 1)
    a = np.clip(np.floor(lum + np.tile(B4, (8, 8)) * .8), 1, 7).astype(int)
    a[d > r] = 0
    return a


def sheets2():
    """Stage 2's sheet: 128 x 64 px, tiles 384-511. All sprites are 16 x 16
    but moon and sun, which are four each."""
    s = np.zeros((64, 128), int)

    def lod(x, y, *arts):
        for i, a in enumerate(arts):
            s[y:y + 16, x + 16 * i:x + 16 * i + 16] = a

    lod(48, 0, halo(16, 5.2, 1.6, [2, 1]), halo(16, 3.0, 1.2, [2]))
    s[0:8, 80:88], s[0:8, 88:96] = halo(8, 2.4, 1.1, [2]), disc(8, 1.1, [4])
    for k, (x, y) in enumerate(CARS):
        s[y:y + 16, x:x + 48] = car(*((5, 6), (9, 10))[k & 1], CAR_ART[k >> 1])
    s[0:32, 96:128] = moon()
    s[32:64, 0:32] = disc(32, 12.5, [11, 11, 11, 10, 9], 2.2)
    for i, c in enumerate((6, 8, 10)):
        a = halo(16, 2.9, 1.2, [c - 1])
        a[a == 4] = c
        s[16:32, 48 + 16 * i:64 + 16 * i] = a
    for k, base in ((0, 8), (1, 4)):                            # light on water, near / far: sun, then moon
        for f in range(2):
            g = np.zeros((16, 16), int)
            w = (1.0, .6)[f]
            for y, x0, x1, c in ((4, 3, 12, 1), (7, 1, 15, 1), (7, 4, 12, 2), (10, 5, 14, 1), (10, 7, 12, 2), (13, 2, 8, 1)):
                g[y, int(8 + (x0 - 8) * w):int(8 + (x1 - 8) * w)] = c
            s[32:48, 32 + 32 * k + 16 * f:48 + 32 * k + 16 * f] = np.where(g == 2, base + 3 - k, np.where(g == 1, base + 1 + k, 0))
    return s


# A car: near, half as large, two lamps, one dot. First from behind (or in front), then askew, its side to the right.
# o its lamps, + their glow, d body, m roof, w panes
CARS = [(0, 0), (0, 16), (32, 48), (80, 48)]                 # going away, coming; the same askew
CAR_ART = [["""
................|................|........|........
................|................|........|........
................|................|........|........
....mmmmmmmm....|................|...mm...|........
...mwwwwwwwwm...|................|..dddd..|...++...
...mwwwwwwwwm...|.....mmmmmm.....|.+o..o+.|...oo...
..dddddddddddd..|....mwwwwwwm....|..+..+..|........
.+oodddddddoo+..|....dddddddd....|........|........
.+oodddddddoo+..|...+oddddddo+...|
..+dddddddd++...|....+dddddd+....|
...dd......dd...|....d......d....|"""], ["""
................|................|........|........
................|................|........|........
......mmmmmm....|................|........|........
....mwwmwwwwm...|................|...mmm..|........
...mwwwmwwwwwm..|......mmmmm.....|..ddddd.|...++...
..ddddddddddddd.|....mwwmwwwm....|.+oo.dd.|...oo...
.+ooddodddddddd.|....dddddddd....|..+.....|........
.+ooddoddddddd..|...+ododdddd....|........|........
..+dd+d.dd..dd..|....+dd.d..d....|"""]]


def car(glow, lamp, art):
    a, ink = np.zeros((16, 48), int), {"o": lamp, "+": glow, "d": 11, "m": 12, "w": 13}
    for y, ln in enumerate(art[0].strip().split("\n")):
        for x, c in zip((0, 16, 32, 40), ln.split("|")):
            for i, q in enumerate(c):
                a[y + (2 if x < 32 else 0), x + i] = ink.get(q, 0)
    return a


def letter(c):
    """One of the title's capitals, 16 x 32: strokes of one weight, drawn eight
    times as large; the A is a mountain. Lit from above, with a dark edge."""
    from PIL import Image, ImageDraw
    k, w = 8, 23
    im = Image.new("L", (16 * k, 32 * k))
    d = ImageDraw.Draw(im)
    p = lambda *q: [(x * k, y * k) for x, y in q]                 # noqa: E731
    line = lambda *q: d.line(p(*q), 255, w, "curve")               # noqa: E731
    l, r, t, b = 3.0, 13.0, 3.6, 28.4
    if c == "A":
        line((2.4, 29.6), (8, 3.4), (13.6, 29.6))
        line((4.2, 22.4), (11.8, 22.4))
    elif c == "L":
        line((l, 2.2), (l, b), (14, b))
    elif c == "P":
        line((l, 29.8), (l, t), (8.6, t))
        d.arc([4.2 * k, 2.2 * k, 14.4 * k, 17.4 * k], -92, 92, 255, w)
        line((l, 16), (8.6, 16))
    elif c == "E":
        line((14, t), (l, t), (l, b), (14, b))
        line((l, 15.6), (12, 15.6))
    elif c == "N":
        line((l, 29.8), (l, 2.2))
        line((r, 29.8), (r, 2.2))
        d.polygon(p((1.6, 2.2), (4.9, 2.2), (14.4, 29.8), (11.1, 29.8)), 255)
    elif c in "GO":
        d.arc([1.4 * k, 2.2 * k, 14.6 * k, 18 * k], *((180, 335) if c == "G" else (180, 360)), 255, w)
        d.arc([1.4 * k, 14 * k, 14.6 * k, 29.8 * k], 0, 180, 255, w)
        line((2.85, 10), (2.85, 22))
        line((13.15, 10 if c == "O" else 17), (13.15, 22))
        if c == "G":
            line((8.6, 17.2), (14.5, 17.2))
    elif c == "D":
        line((l, 29.8), (l, 2.2))
        d.polygon(p((1.6, 2.2), (6, 2.2), (6, 5.1), (1.6, 5.1)), 255)
        d.polygon(p((1.6, 26.9), (6, 26.9), (6, 29.8), (1.6, 29.8)), 255)
        d.arc([-2.4 * k, 2.2 * k, 14.6 * k, 20 * k], -90, 0, 255, w)
        d.arc([-2.4 * k, 12 * k, 14.6 * k, 29.8 * k], 0, 90, 255, w)
        line((13.15, 11), (13.15, 21))
    elif c == "I":
        line((8, 29.8), (8, 2.2))
    elif c == "H":
        line((l, 29.8), (l, 2.2))
        line((r, 29.8), (r, 2.2))
        line((l, 15.6), (r, 15.6))
    elif c == "T":
        line((1.6, t), (14.4, t))
        line((8, 29.8), (8, 2.2))
    elif c == "W":
        d.line(p((1.9, 2.4), (4.5, 28.6), (8, 9.5), (11.5, 28.6), (14.1, 2.4)), 255, 19, "curve")
    on = np.asarray(im.resize((16, 32), Image.BOX)) > 118
    q = np.pad(on, 1)
    edge = (q[:-2, 1:-1] | q[2:, 1:-1] | q[1:-1, :-2] | q[1:-1, 2:]) & ~on
    shade = np.clip((np.arange(32) - 2) * 7 // 27, 0, 6)[:, None] + 1
    return np.where(on, shade, np.where(edge, 8, 0))


SMALL = {"P": "####.#...##...#####.#....#....#....", "R": "####.#...##...#####.#.#..#..#.#...#", "E": "######....#....####.#....#....#####",
         "S": ".#####....#.....###.....#....#####.", "T": "#####..#....#....#....#....#....#..", "A": ".###.#...##...#######...##...##...#", "U": "#...##...##...##...##...##...#.###.", "O": ".###.#...##...##...##...##...#.###.", "I": "###...#....#....#....#....#...###..", "L": "#....#....#....#....#....#....#####", " ": "." * 35}


def words(text, width):
    """A line of 5 x 7 capitals in colour 9 with a dark edge, 16 high, a gap of 3."""
    a, x = np.zeros((16, width), bool), 1
    for c in text:
        g = np.array(list(SMALL[c])).reshape(7, 5) == "#"
        if c != " ":
            a[4:11, x:x + 5] = g
        x += 6 if c != " " else 3
    assert x <= width + 1, (text, x)
    q = np.pad(a, 1)
    edge = (q[:-2, 1:-1] | q[1:-1, :-2] | q[:-2, :-2]) & ~a      # only below and to the right: it stays open
    return np.where(a, 9, np.where(edge, 8, 0))


# The title's art stands in the sheet where the night's will be: the moon, signals, moonlight, near and slanted
# cars; the lamps along the strip and the far cars stay: (x, y) of each
SPOTS = [(0, 0), (48, 16), (64, 16), (80, 16), (32, 32), (48, 32), (64, 32), (80, 32), (32, 48), (48, 48), (64, 48), (80, 48), (96, 48), (112, 48), (96, 32), (112, 32)]
PROMPT = [(96, 0), (112, 0), (96, 16), (112, 16)]
LETTERS = "ALPENGOW"


def title_sheet():
    s = sheets2()
    for i, c in enumerate(LETTERS):
        a = letter(c)
        for j in range(2):
            x, y = SPOTS[2 * i + j]
            s[y:y + 16, x:x + 16] = a[16 * j:16 * j + 16]
    a = words("PRESS START", 64)
    for i, (x, y) in enumerate(PROMPT):
        s[y:y + 16, x:x + 16] = a[:, 16 * i:16 * i + 16]
    return s


# The farewell, in the last sheet: moon, sun, lamps and the light on the water stay; the
# clouds and what is free make room.
END_LETTERS = "GODNIHT"
END_SPOTS = [(32, 48), (48, 48), (64, 48), (80, 48), (96, 48), (112, 48), (96, 32), (112, 32), (0, 0), (16, 0), (32, 0), (0, 16), (16, 16), (32, 16)]
END_AT = [(26 + 20 * i + 12 * (i > 3), c) for i, c in enumerate("GOODNIGHT")]


def end_sheet():
    s = sheets2()
    for i, c in enumerate(END_LETTERS):
        a = letter(c)
        for j in range(2):
            x, y = END_SPOTS[2 * i + j]
            s[y:y + 16, x:x + 16] = a[16 * j:16 * j + 16]
    return s


# tile words: number | name table << 8 | palette << 9 | priority 3 << 12
def word(tile, pal, table=1, prio=3):
    return tile | table << 8 | pal << 9 | prio << 12


MOON_T, SUN_T = word(12, 5, prio=1), word(192, 5, 0, prio=1)
LAMP_LOD = word(196, 6, 0)
RED_T, GREEN_T, WHITE_T = (word(192 + 32 + 4 + 2 * i, 6, 0) for i in range(3))


def w2(x, y, pal, prio=3):
    """A stage 2 word: the art at (x, y) of sheets2()."""
    t = 384 + (y >> 3) * 16 + (x >> 3)
    return t & 255 | (t >> 8) << 8 | pal << 9 | prio << 12


LAMP2 = w2(48, 0, 6)
RED2, GREEN2, WHITE2 = w2(48, 16, 6), w2(64, 16, 6), w2(80, 16, 6)
SUN2, MOON2 = w2(0, 32, 5, 1), w2(96, 0, 5, 1)
GLINT2 = (w2(32, 32, 5), w2(64, 32, 5))                          # sun, moon; + 2 = the far one


def planar(t, bpp):
    t = np.asarray(t).reshape(-1, 8, 8)
    b = [np.packbits((t >> p & 1).astype(np.uint8), axis=2)[..., 0] for p in range(bpp)]
    out = np.zeros((len(t), bpp * 8), np.uint8)
    for p in range(bpp):
        out[:, (p >> 1) * 16 + (p & 1):(p >> 1) * 16 + 16:2] = b[p]
    return out.tobytes()
