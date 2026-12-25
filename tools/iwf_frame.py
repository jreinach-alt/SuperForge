"""iwf_frame.py - the frame round the picture of game/ironworks_fps, and its figures: in a bar of 8
lines under the picture (sffx_cockpit, SFV_COCKPIT = 8), or over the picture's last lines (0).

The pillars, the glass and the iron are Warden's (tools/gen_warden_frame.py).
"""
from pathlib import Path

import numpy as np

import gen_warden_frame as base
from sffx.cockpit import MAX_TILES, Frame

COLOURS = base.COLOURS
HOT, AMBER, TEXT, GLASS, UNLIT, TEAL = base.HOT, base.AMBER, base.TEXT, base.GLASS, base.UNLIT, base.TEAL
FONT = Path(__file__).resolve().parent.parent / "vendor/fonts/unscii-8.hex"
IRON = (6, 8, 21, 24, 29)                   # the bar's columns that part its fields
LAMPS = range(9, 21)                        # the Warden's health


def strokes(ch):
    """The font's figure: 7 rows of 7."""
    line = next(x for x in FONT.read_text().splitlines() if int(x.split(":")[0], 16) == ord(ch))
    rows = bytes.fromhex(line.split(":")[1])
    return np.array([[rows[r] >> (7 - c) & 1 for c in range(7)] for r in range(7)], bool)


def tall(ch, colour):
    """A figure twice as high, with a dark edge, for over the picture: its upper and lower tile."""
    a = np.zeros((16, 8), int)
    a[1:15, :7] = np.where(np.repeat(strokes(ch), 2, 0), colour, 0)
    ink = np.pad(a > 0, 1)
    near = np.zeros_like(a, bool)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            near |= ink[dy:dy + 16, dx:dx + 8]
    a = np.where(a > 0, a, np.where(near, GLASS, 0))
    return a[:8], a[8:]


def flat(ch, colour):
    """The same in the bar."""
    t = np.full((8, 8), GLASS)
    t[:7, 1:] = np.where(strokes(ch), colour, GLASS)
    t[7] = base.EDGE - 1
    return t


def on_glass(icon):
    icon = np.asarray(icon, int)
    return np.where(icon > 0, icon, base.slot())


def draw(icons, bar):
    """-> the packed frame, its colours, the map words by name."""
    f = Frame()
    whole = np.zeros((144 + bar, 256), int)
    base.pillars(whole, 144, 144)
    clear = f.cell(np.zeros((8, 8), int))
    if bar:
        whole[144:, :16], whole[144:, 240:] = base.corner(8), base.corner(8)[:, ::-1]
        for c in range(2, 30):
            whole[144:, c * 8:c * 8 + 8] = base.bolt() if c in IRON else base.slot()
    cells = f.map(whole)
    show = (lambda t: f.cell(on_glass(t))) if bar else (lambda t: f.cell(base.outlined(np.asarray(t, int))))
    figure = (lambda ch, c: (clear, f.cell(flat(ch, c)))) if bar else (lambda ch, c: [f.cell(half) for half in tall(ch, c)])
    lamp = (lambda c: f.cell(base.lamp(c))) if bar else (lambda c: f.cell(base.bead(c, 0, 7, 3)))
    w = {"ROW": [int(v) for v in cells[18]] if bar else [0, 0] + [clear] * 28 + [0, 0],         # the live row when nothing is on it
         "CLEAR": [clear],
         "DIGIT": [v for c in (TEXT, HOT) for d in range(10) for v in figure(str(d), c)],     # upper, lower; amber, then red
         "BEAD": [lamp(c) for c in (UNLIT, AMBER, HOT)]}
    if not bar:
        w["ROW"][0:2], w["ROW"][30:] = [int(v) for v in cells[17, :2]], [int(v) for v in cells[17, 30:]]
    for name in ("health", "tacks", "charges", "key"):
        w["ICON_" + name.upper()] = [show(icons[name])]
    for name in ("gun_t", "gun_b"):
        a = np.asarray(icons.get(name, np.zeros((8, 16), int)), int)
        w["ICON_" + name.upper()] = [show(a[:, :8]), show(a[:, 8:16])]
    print(f"the frame: a bar of {bar} lines, {len(f.tiles)} of {MAX_TILES} tiles")
    return f.pack(cells, COLOURS), COLOURS, w


redder = base.redder
