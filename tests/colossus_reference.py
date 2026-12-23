"""colossus_reference.py — the machine's screen, drawn without the ROM's code.

Not a test module: tests/test_colossus.py and docs/colossus.md's whole-loop
check use it. A picture's angle and size are read from the job the S-CPU wrote
for it; the part is then drawn straight from the rotation, in floating point,
nearest texel, from the PNG it was made from — none of the ROM's tables or
steps. The light is taken off, the body laid around it, and the result is
compared with the SCREENSHOT, so one check covers the turning, the scaling, the
conversion to tiles, the delivery and the flip.

The ROM rounds a pixel's place twice (once along the line, once down it), so
it may take the texel beside the exact one. A pixel is RIGHT when it has the
colour of the exact texel or of one of its 8 neighbours; `exact` counts those
that match the nearest texel itself. A torn or stale picture fails at every
edge: neighbouring pictures differ by up to 5 texels at the rim.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_colossus_assets as G  # noqa: E402

ART = ROOT / "vendor" / "art" / "colossus"
SHOT_Y = 7                      # Mesen's 239-line capture: line 0 is row 7
BAND = 12                       # forced-blank lines above the picture
WHEEL = (16, 8, 192, 160)       # x, y, w, h on the picture
PIN = (203 - 32, 54 - 32, 64, 64)
MT_IRAM = 27                    # Mesen2 MemoryType::Sa1InternalRam
JOB = dict(buf=0, wang=2, wsx=4, wsy=6, wr=8, wtex=10, pang=14, pon=16)


def u16(b, o):
    return int.from_bytes(b[o:o + 2], "little")


def s16(v):
    return v - 65536 if v > 32767 else v


def symbols():
    m = json.loads((ROOT / "build/colossus/symbol_map.json").read_text())
    return {p["sym"]: (p["start"], p["size"])
            for p in m["globals"] + m["scenes"]["show"]["placements"]}


def record(m, sym, T):
    """what the ROM was doing at this park, for the frame the next shot shows"""
    def w(n, k=None):
        a, size = sym[n]
        return m.read_bytes(T.SnesWorkRam, a, k or size)

    def i(n):
        a, size = sym[n]
        return m.read_bytes(MT_IRAM, a & 0x7FF, size)
    return dict(job=i("ES_I_COLO_JOB"), mbox=i("ES_I_SA1_MBOX"), diag=w("ES_COLO_DIAG"),
                sa1=w("ES_SA1_DIAG"), pal=u16(w("ES_COLO_PALN"), 0),
                shake=s16(u16(w("ES_COLO_SHAKE"), 0)), z=u16(w("US_ZPOS"), 0),
                om=s16(u16(w("US_OM"), 0)), step=u16(w("US_STEP"), 0),
                oam=m.read_bytes(T.SnesSpriteRam, 0, 544))


class Reference:
    def __init__(self):
        def a(n):
            return np.asarray(Image.open(ART / f"{n}.png")).astype(int)
        self.body, self.front = a("body"), a("front")
        self.tex = {0: a("wheel_256"), 1: a("wheel_128"), 2: a("pinion_128")}
        b = ROOT / "build/assets"
        p = np.frombuffer((b / "colo_pals.bin").read_bytes(), "<u2").reshape(16, 256)
        self.pals = np.stack([p & 31, p >> 5 & 31, p >> 10 & 31], -1).astype(int)
        self.cold = (b / "colo_cold.bin").read_bytes()
        cells = np.frombuffer(G.light(), np.uint8).reshape(20, 32)[:, 2:26] >> 2
        self.lit = np.kron(cells.astype(int), np.ones((8, 8), int))

    @staticmethod
    def turned(tex, angle, step_y, w, h, up):
        """the part's texel at each pixel, then the 8 beside it (index pictures)"""
        a, n = angle * 2 * math.pi / 1024, tex.shape[0]
        ys, xs = np.mgrid[0:h, 0:w]
        x, y = (xs + .5 - w / 2) * 8 / 7 * step_y, (ys + .5 - up) * step_y
        u = np.floor(n / 2 + x * math.cos(a) - y * math.sin(a)).astype(int)
        v = np.floor(n / 2 + x * math.sin(a) + y * math.cos(a)).astype(int)
        for dv in (0, -1, 1):
            for du in (0, -1, 1):
                p, q = u + du, v + dv
                ok = (p >= 0) & (q >= 0) & (p < n) & (q < n)
                yield np.where(ok, tex[q.clip(0, n - 1), p.clip(0, n - 1)], 0)

    def shade(self, r):
        """per picture line, what the dark takes: the table the lamps' tick picked"""
        k = ((((r["z"] >> 8) >> 4) + r["pal"]) >> 1) ^ 15
        t = self.cold[k * 160:k * 160 + 160]
        return np.array([x for e in range(50)
                         for x in [[t[4 + e * 3] & 31] * 2 + [t[5 + e * 3] & 31]] * 4])

    @staticmethod
    def clear_of_sprites(oams, box, entries, pad=0):
        x0, y0, w, h = box
        m = np.ones((h, w), bool)
        for o in oams:
            for e in entries:
                x, y = o[e * 4], o[e * 4 + 1]
                if y < 224:
                    z = 32 if 32 <= e < 48 else 8
                    yy, xx = y + 1 - BAND - y0, x - x0
                    m[max(0, yy - pad):max(0, yy + z + pad), max(0, xx):max(0, xx + z)] = False
        return m

    def view(self, shot, box, shake):
        x, y, w, h = box
        y += SHOT_Y + BAND - shake
        return shot[y:y + h, x:x + w] >> 3

    def wheel(self, shot, job, light, pal, shake, oams):
        """(wrong pixels, share that is the exact texel, pixels compared)"""
        x, y, w, h = WHEEL
        small = u16(job, JOB["wtex"]) == 64 * 257
        c = self.pals[pal]
        take = self.shade(light)[np.clip(np.arange(y - shake, y - shake + h), 0, 199)][:, None]
        body = self.body[y:y + h, x:x + w]
        clear = (body & 15) == 0
        before = (np.kron(self.front[1:21, 2:26], np.ones((8, 8), int)) > 0) & ~clear
        under = np.where(clear[..., None], c[0], c[body])
        got, good, exact = self.view(shot, WHEEL, shake), np.zeros((h, w), bool), None
        for ix in self.turned(self.tex[int(small)], u16(job, JOB["wang"]), u16(job, JOB["wsy"]) / 256, w, h, 96):
            p = np.where((ix > 0)[..., None], (c[self.lit * 16 + ix] - take).clip(0, 31), under)
            p = np.where(before[..., None], under, p)
            same = np.abs(p - got).max(-1) == 0
            good |= same
            exact = same if exact is None else exact
        m = self.clear_of_sprites(oams, WHEEL, range(46), pad=1)
        return int((~good & m).sum()), float((exact & m).sum() / m.sum()), int(m.sum())

    def pinion(self, shot, job, pal, shake, oams):
        c = self.pals[pal][192:208]
        x, y, w, h = PIN
        got, good, exact = self.view(shot, PIN, shake), np.zeros((h, w), bool), None
        for ix in self.turned(self.tex[2], u16(job, JOB["pang"]), 1.0, w, h, 32):
            same = (ix == 0) | (np.abs(c[ix] - got).max(-1) == 0)   # clear: whatever is behind
            good |= same
            exact = same if exact is None else exact
        m = self.clear_of_sprites(oams, PIN, [*range(34), *range(38, 46)], pad=1)
        return int((~good & m).sum()), float((exact & m).sum() / m.sum()), int(m.sum())
