"""Warden's cockpit frame, drawn here: two pillars beside the picture, and the figures: over
the picture's edge at its full 144 lines, or in a bar under a lower one.

draw(lines) -> the packed frame, the 32 colours and the map words the game writes in play.
Everything is made from numbers in this file; no picture is read.
"""

import numpy as np

from sffx.cockpit import Frame

# 1-15: iron, rust, amber (the pillars, the beam). 17-31: glass and lights (the panels).
COLOURS = np.array([
    (0, 0, 0), (6, 7, 9), (18, 19, 22), (30, 32, 36), (44, 47, 52), (60, 64, 70), (80, 85, 92), (104, 110, 117),
    (134, 140, 146), (176, 182, 186), (58, 30, 16), (112, 62, 30), (168, 104, 52), (226, 160, 40), (255, 214, 110), (14, 12, 10),
    (0, 0, 0), (8, 12, 13), (18, 27, 29), (128, 112, 72), (240, 212, 140), (62, 12, 8), (184, 30, 12), (255, 92, 40),
    (70, 44, 8), (224, 140, 16), (255, 216, 96), (12, 58, 54), (44, 196, 172), (30, 32, 36), (80, 85, 92), (134, 140, 146),
], float)
GLASS, UNLIT, LABEL, TEXT, RED, HOT, AMBER, TEAL, EDGE, SHINE = 17, 18, 19, 20, 22, 23, 25, 28, 30, 31

FONT = {k: [int(r, 2) for r in v.split()] for k, v in {
    "0": "01110 10011 10101 11001 01110", "1": "00100 01100 00100 00100 01110", "2": "11110 00001 01110 10000 11111",
    "3": "11110 00001 00110 00001 11110", "4": "10010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 11110",
    "6": "01110 10000 11110 10001 01110", "7": "11111 00001 00010 00100 00100", "8": "01110 10001 01110 10001 01110",
    "9": "01110 10001 01111 00001 01110", "A": "01110 10001 11111 10001 10001", "C": "01111 10000 10000 10000 01111",
    "D": "11110 10001 10001 10001 11110", "E": "11111 10000 11110 10000 11111", "G": "01111 10000 10011 10001 01111",
    "H": "10001 10001 11111 10001 10001", "I": "01110 00100 00100 00100 01110", "L": "10000 10000 10000 10000 11111",
    "O": "01110 10001 10001 10001 01110", "P": "11110 10001 11110 10000 10000", "R": "11110 10001 11110 10010 10001",
    "T": "11111 00100 00100 00100 00100", "!": "00100 00100 00100 00000 00100", ".": "00000 00000 00000 00000 00100",
    "m": "00000 11010 10101 10101 10101", "s": "00111 01000 00110 00001 01110", " ": "00000 00000 00000 00000 00000"}.items()}


def glass(low):
    """One tile of a panel: its upper (0) or lower (1) half."""
    t = np.full((8, 8), GLASS)
    t[7 if low else 0] = SHINE if low else EDGE - 1
    return t


def glyph(ch, colour, low=0):
    t = glass(low)
    y = 1 if low else 2
    for r, bits in enumerate(FONT[ch]):
        for c in range(5):
            if bits >> (4 - c) & 1:
                t[y + r, 1 + c] = colour
    return t


def pip(colour, shine, low):
    t = glass(low)
    a = slice(0, 6) if low else slice(2, 8)
    t[a, 1:7] = colour
    t[a, 1] = shine
    if not low:
        t[2, 1:7] = shine
    return t


def segment(colour):
    t = glass(1)
    t[1:5, 0:7] = colour
    return t


PILLAR = np.array([1, 3, 5, 7, 8, 6, 5, 5, 5, 5, 4, 6, 8, 6, 3, 1])


def rivet(a, y, x):
    a[y:y + 2, x:x + 2] = [[9, 7], [6, 3]]
    a[y + 2, x:x + 2] = 2


def pillar(lines):
    """The left one; the right one is its mirror image."""
    a = np.tile(PILLAR, (lines, 1))
    for top in range(8, lines, 32):
        for y in (0, 15):                           # seams between the plates
            if top + y < lines:
                a[top + y, 2:14] = 2
                if top + y + 1 < lines:
                    a[top + y + 1, 3:13] = 8
        if top + 9 < lines:
            rivet(a, top + 6, 7)
        y0, y1 = top + 19, min(top + 29, lines)     # a recess with warning stripes
        for y in range(y0, y1):
            for x in range(4, 12):
                a[y, x] = 13 if (x + y) // 3 % 2 else 15
            a[y, 3], a[y, 12] = 2, 9
        if y1 > y0:
            a[y0, 3:13] = 2
    a[0:8] = np.where(PILLAR > 4, 11, np.where(PILLAR > 1, 10, 1))      # the cap: a rust plate
    a[1, 2:14], a[7, 1:15] = 12, 1
    a[3:5, 7:9] = [[14, 12], [12, 10]]
    return a


def beam(lines, n):
    """n x 256 of plain iron, lit from above: what the panels are let into."""
    a = np.tile(np.array([9, 7, 6, 5, 5, 5, 4, 3] + [5] * 24)[:n, None], (1, 256))
    a[n - 1], a[n - 2] = 1, 3
    return a


def corner(n):
    a = np.full((n, 16), 11)
    a[0], a[1], a[n - 2], a[n - 1] = 1, 12, 10, 1
    a[:, 0], a[:, 1], a[1:n - 1, 15] = 1, 12, 10
    for y in ((3, n - 6) if n > 20 else (n // 2 - 1,)):
        a[y:y + 2, 7:9] = [[14, 12], [12, 10]]
        a[y + 2, 7:9] = 10
    return a


# the panels, by column: health, the warning, hits, the figures
HP, WARN, HITS, TIME = (2, 7), (10, 8), (19, 3), (23, 6)


def draw(lines):
    if lines == 144:
        return draw_over()
    bar = {136: 16, 128: 30}[lines]
    first = 0 if bar == 16 else 8                   # the panels' first line in the bar
    f = Frame(lines)
    b = beam(lines, bar)
    if bar > 16:
        b[8:] = b[7:8]                              # the panels' rows are iron too
        b[8:24], b[24:] = 4, np.array([7, 5, 4, 3, 2, 1])[:, None]
        for x in range(20, 236, 24):
            if not 80 <= x < 144:
                rivet(b, 3, x)
        for y in range(2, 7):                       # stripes over the warning panel
            b[y, 80:144] = np.where((np.arange(64) + y) // 4 % 2, 13, 15)
    for col in (9, 18, 22, 29):                     # the iron between the panels
        x, y = col * 8, first
        b[y:y + 16, x:x + 8] = [2, 4, 6, 7, 6, 5, 3, 2]
        b[y, x:x + 8] = 8
        b[y + 15, x:x + 8] = 1
        b[y + 7:y + 9, x + 3:x + 5] = [[9, 7], [6, 3]]
    b[:, :16] = corner(bar)
    b[:, 240:] = corner(bar)[:, ::-1]
    whole = np.zeros((lines + bar, 256), int)
    whole[:lines, :16] = pillar(lines)
    whole[:lines, 240:] = pillar(lines)[:, ::-1]
    whole[lines:] = b
    for a, w in (HP, WARN, HITS, TIME):
        for c in range(a, a + w):
            whole[lines + first:lines + first + 8, c * 8:c * 8 + 8] = glass(0)
            whole[lines + first + 8:lines + first + 16, c * 8:c * 8 + 8] = glass(1)
    cells = f.map(whole)
    # ---- what the game writes: map words by name ------------------------------------
    w = {}
    for low, name in ((0, "HI"), (1, "LO")):
        w["DIGIT_" + name] = [f.cell(glyph(str(d), TEXT, low)) for d in range(10)]
        w["PIP_" + name] = [f.cell(pip(*c, low)) for c in ((UNLIT, 27), (TEAL, 20), (RED, HOT))]
    w["SEGMENT"] = [f.cell(segment(c)) for c in (UNLIT, AMBER, HOT)]
    w["WARNING"] = [f.cell(glyph(ch, colour)) for text, colour in ((" CLEAR  ", TEAL), (" CHARGE ", AMBER), (" DODGE! ", HOT))
                    for ch in text]
    row = cells[lines // 8 + first // 8:][:2]

    def put(r, col, text, colour):
        for k, ch in enumerate(text):
            row[r, col + k] = f.cell(glyph(ch, colour, r))

    put(0, HP[0], "HP", LABEL)
    put(0, HITS[0], "HIT", LABEL)
    put(0, TIME[0] + 2, ".", TEXT)
    put(0, TIME[0] + 5, "m", LABEL)
    put(1, TIME[0] + 2, "s", LABEL)
    put(1, TIME[0] + 4, "L", LABEL)
    print(f"Warden's frame: {lines} + {bar} lines, {len(f.tiles)} of {f.max} tiles")
    return f.pack(cells, COLOURS), COLOURS, w


def outlined(t):
    """What is drawn over the picture gets a dark edge, and nothing behind it."""
    ink = np.pad(t > 0, 1)
    near = np.zeros((8, 8), bool)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            near |= ink[dy:dy + 8, dx:dx + 8]
    return np.where(t > 0, t, np.where(near, GLASS, 0))


def over(ch, colour):
    t = np.zeros((8, 8), int)
    for r, bits in enumerate(FONT[ch]):
        for c in range(5):
            if bits >> (4 - c) & 1:
                t[2 + r, 1 + c] = colour
    return outlined(t)


def bead(colour, shine, wide, high):
    t = np.zeros((8, 8), int)
    t[7 - high:7, 1:1 + wide] = colour
    if shine:
        t[7 - high, 1:1 + wide] = shine
    return outlined(t)


def draw_over():
    """The whole picture, 144 lines. The pillars carry the figures (hits left; the picture's
    time and pictures a second right); over the picture's last lines lie five beads of
    health and, only while there is one, the warning."""
    f = Frame(144)
    whole = np.zeros((144, 256), int)
    left = pillar(144)
    whole[:, :16], whole[:, 240:] = left, left[:, ::-1]
    for x in (0, 240):
        whole[120:128, x:x + 16] = corner(8) if not x else corner(8)[:, ::-1]
        for c in (x, x + 8):
            whole[128:136, c:c + 8], whole[136:, c:c + 8] = glass(0), glass(1)
    for ch, x in (("H", 0), ("I", 5), ("T", 10)):               # one word across the two tiles
        for r, bits in enumerate(FONT[ch]):
            for c in range(5):
                if bits >> (4 - c) & 1:
                    whole[130 + r, x + 1 + c] = LABEL
    cells = f.map(whole)
    w = {"DIGIT_HI": [f.cell(glyph(str(d), TEXT, 0)) for d in range(10)],
         "DIGIT_LO": [f.cell(glyph(str(d), TEXT, 1)) for d in range(10)],
         "BEAD": [f.cell(bead(*c, 6, 4)) for c in ((UNLIT, 0), (TEAL, 20), (RED, HOT))],
         "SEGMENT": [f.cell(bead(c, 0, 6, 2)) for c in (UNLIT, AMBER, HOT)],
         "WARNING": [f.cell(over(ch, colour) if ch != " " else np.zeros((8, 8), int))
                     for text, colour in (("        ", 0), (" CHARGE ", AMBER), (" DODGE! ", HOT)) for ch in text]}
    edge = np.zeros((8, 8), int)
    edge[6:] = [[5], [3]]
    w["EDGE"] = [f.cell(np.zeros((8, 8), int)), f.cell(edge)]
    print(f"Warden's frame: 144 lines, {len(f.tiles)} of {f.max} tiles")
    return f.pack(cells, COLOURS), COLOURS, w


def redder(level):
    """The frame's colours when hit: 0 as drawn .. 1 fully red. Shapes keep their light."""
    light = COLOURS @ (0.3, 0.6, 0.1)
    red = np.stack([np.minimum(50 + light * 0.95, 235), light * 0.13, light * 0.10], 1)
    out = COLOURS + (red - COLOURS) * level
    out[0] = out[16] = 0
    return out
