"""nightwheel_reference.py — the machine's screen, drawn without the ROM's code.

Not a test module: tests/test_nightwheel.py and docs/notes/nightwheel.md's whole-loop
check use it. A picture's angle and size are read from the job the S-CPU wrote
for it; the part is then drawn straight from the rotation, in floating point,
nearest texel, from the PNG it was made from — none of the ROM's tables or
steps. It is laid on the tower where the camera stands, under what stands before
it, the light is taken off, and the result is compared with the SCREENSHOT: the
whole 256 x 200 picture, less the sprites and the running chain. One check covers
the turning, the scaling, the delivery, the flip, the climb and the light.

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
import gen_nightwheel_assets as G  # noqa: E402

ART = ROOT / "vendor" / "art" / "nightwheel"
SHOT_Y = 7                      # Mesen's 239-line capture: line 0 is row 7
BAND = 12                       # forced-blank lines above the picture
HALL = 464                      # the hall's first line in the tower
ROOF_ROWS = 25                  # the roof's palette ends with its last row
WHEEL = (16, HALL + 8, 192, 160)  # x, tower line, w, h
PIN = (203 - 32, HALL + 54 - 32, 64, 64)
MOON = (128, 90)                # its middle, at its last height
LARGE = range(32, 48)           # the 32x32 sprites
MT_IRAM = 27                    # Mesen2 MemoryType::Sa1InternalRam
JOB = dict(buf=0, wang=2, wsx=4, wsy=6, wr=8, wtex=10, pang=14, pon=16)


def u16(b, o):
    return int.from_bytes(b[o:o + 2], "little")


def s16(v):
    return v - 65536 if v > 32767 else v


def symbols():
    m = json.loads((ROOT / "build/nightwheel/symbol_map.json").read_text())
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

    def v(n):
        return u16(w(n), 0)
    return dict(job=i("ES_I_NW_JOB"), mbox=i("ES_I_SA1_MBOX"), diag=w("ES_NW_DIAG"),
                sa1=w("ES_SA1_DIAG"), pal=v("ES_NW_PALN"), shake=s16(v("ES_NW_SHAKE")),
                cam=v("ES_NW_CAM"), place=v("ES_NW_PLACE"), b1v=s16(v("ES_NW_B1V")),
                moon=v("US_MOON"), z=v("US_ZPOS"), palk=v("ES_NW_PALK"), pinset=v("ES_NW_PINSET"),
                om=s16(v("US_OM")), step=v("US_STEP"), oam=m.read_bytes(T.SnesSpriteRam, 0, 544))


class Reference:
    def __init__(self):
        def a(n):
            return np.asarray(Image.open(ART / f"{n}.png")).astype(int)
        self.tower = np.concatenate([a("tower_roof"), a("tower_low")])
        cells = np.kron(a("front"), np.ones((8, 8), int)) > 0
        self.solid = (self.tower & 15) > 0
        self.before = cells & self.solid                # stands before the live part
        self.tex = {n: a(n) for n in ("wheel_256", "wheel_128", "moon_256", "moon_128", "pinion_128")}
        b = ROOT / "build/assets"

        def pals(n):
            p = np.frombuffer((b / f"nw_{n}.bin").read_bytes(), "<u2").reshape(16, 256)
            return np.stack([p & 31, p >> 5 & 31, p >> 10 & 31], -1).astype(int)
        self.pals = pals("hall"), pals("roof")
        self.cold = (b / "nw_cold.bin").read_bytes()
        self.sky = (b / "nw_sky.bin").read_bytes()
        cells = np.frombuffer(G.light(), "<u2").reshape(20, 32)[:, 2:26] >> 10
        self.lit = np.kron(cells.astype(int), np.ones((8, 8), int))
        self.chain = np.zeros(self.solid.shape, bool)
        for cols, rows, _ in G.CHAINS:
            for r in rows:
                self.chain[r * 8:r * 8 + 8, cols[0] * 8:cols[-1] * 8 + 8] = True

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

    def taken(self, r):
        """per picture line, what the light's table takes"""
        if r["place"]:              # the sky's: 100 lines, a count, 100 lines
            t = self.sky[(r["moon"] >> 12) * 408:][:408]
            t = t[4:204] + t[205:405]
            return np.array([[t[y * 2] & 31] * 2 + [t[y * 2 + 1] & 31] for y in range(200)])
        k = ((((r["z"] >> 8) >> 4) + r["palk"]) >> 1) ^ 15
        t = self.cold[k * 160:k * 160 + 160]
        return np.array([x for e in range(50)
                         for x in [[t[4 + e * 3] & 31] * 2 + [t[5 + e * 3] & 31]] * 4])

    def screen(self, shot, job, r, light, oams):
        """(wrong pixels, live pixels that are the exact texel, live pixels, compared)"""
        top = r["cam"] + r["shake"]
        rows = np.arange(top, top + 200)
        inside = (rows >= 0) & (rows < self.tower.shape[0])
        rows = rows.clip(0, self.tower.shape[0] - 1)
        c = self.pals[r["place"]][r["pal"] & 15]
        got = shot[SHOT_Y + BAND:SHOT_Y + BAND + 200] >> 3
        take = self.taken(light)[:, None]
        sky = (c[0] - take).clip(0, 31) if r["place"] else np.broadcast_to(c[0], (200, 1, 3))
        solid, idx = self.solid[rows], self.tower[rows]
        under = np.where(solid[..., None], c[idx], sky)
        good, exact = np.zeros((200, 256), bool), None
        live = np.zeros((200, 256), bool)
        moon = u16(job, 24) == 1
        n, wtex = u16(job, JOB["wtex"]) in (64 * 257, 192 * 256 + 64), "moon" if moon else "wheel"
        tex = self.tex[f"{wtex}_{128 if n else 256}"]
        if moon:
            x, y, w, h, up = MOON[0] - 96, 88 - r["b1v"] - 80 - top, 192, 160, 80
        else:
            x, y, w, h, up = WHEEL[0], WHEEL[1] - top, 192, 160, 96
        for ix in self.turned(tex, u16(job, JOB["wang"]), u16(job, JOB["wsy"]) / 256, w, h, up):
            p = under.copy()
            a, z = max(0, y), min(200, y + h)
            if z > a and bool(r["place"]) == moon:
                part = ix[a - y:z - y]
                lit = 0 if moon else self.lit[a - y:z - y]
                col = c[lit * 16 + part]
                col = col if moon else (col - take[a:z]).clip(0, 31)
                show = (part > 0) & ~self.before[rows][a:z, x:x + w]
                live[a:z, x:x + w] |= show
                p[a:z, x:x + w] = np.where(show[..., None], col, p[a:z, x:x + w])
            same = np.abs(p - got).max(-1) == 0
            good |= same
            exact = same if exact is None else exact
        m = inside[:, None] & ~self.chain[rows]
        for o in oams:
            for e in range(128):
                sx, sy = o[e * 4], o[e * 4 + 1]
                if sy < 224:
                    k = 32 if e in LARGE else 8
                    yy = sy - BAND
                    m[max(0, yy - 2):max(0, yy + k + 2), sx:sx + k] = False
        return int((~good & m).sum()), int((exact & m & live).sum()), int((m & live).sum()), int(m.sum())

    def pinion(self, shot, job, r, oams):
        """(wrong pixels, exact, compared) of the pinion's box, while it is on the picture"""
        c = self.pals[0][r["pal"] & 15][192:208]
        x, y, w, h = PIN
        y -= r["cam"] + r["shake"]
        if y + h > 200:
            return 0, 0, 0
        got = shot[SHOT_Y + BAND + y:SHOT_Y + BAND + y + h, x:x + w] >> 3
        good, exact = np.zeros((h, w), bool), None
        for ix in self.turned(self.tex["pinion_128"], u16(job, JOB["pang"]), 1.0, w, h, 32):
            same = (ix == 0) | (np.abs(c[ix] - got).max(-1) == 0)   # clear: whatever is behind
            good |= same
            exact = same if exact is None else exact
        m = np.ones((h, w), bool)
        for o in oams:
            for e in [*range(32), *range(38, 48)]:
                if o[e * 4 + 1] < 224:
                    k = 32 if e in LARGE else 8
                    yy, xx = o[e * 4 + 1] - BAND - y, o[e * 4] - x
                    m[max(0, yy - 2):max(0, yy + k + 2), max(0, xx):max(0, xx + k)] = False
        return int((~good & m).sum()), int((exact & m).sum()), int(m.sum())

    def best(self, shot, jobs, recs, i):
        """the frame `i` as one whole picture: the park may fall before or after its flip,
        and a value the NMI commits a frame later than the main thread wrote it"""
        r, n, found = recs[i], u16(recs[i]["diag"], 6), None
        oams = [recs[k]["oam"] for k in (i - 1, i, i + 1)]
        for k in (n, n + 1):
            if k not in jobs:
                continue
            tries = [(r, light) for light in (r, recs[i - 1], recs[i - 2])]
            old = recs[i - 1]
            for key in ("b1v", "pal", "shake"):          # committed by the top band before this frame,
                if old[key] != r[key]:          #   or written after it
                    tries += [({**q, key: old[key]}, light) for q, light in tries]
            for q, light in tries:
                s = self.screen(shot, jobs[k], q, light, oams)
                p = self.pinion(shot, jobs[k], q, oams) if u16(jobs[k], JOB["pon"]) and not r["place"] else (0, 0, 0)
                if found is None or s[0] + p[0] < found[0]:
                    found = (s[0] + p[0], s, p, k)
                if found[0] == 0:
                    return found
        return found
