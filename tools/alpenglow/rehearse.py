#!/usr/bin/env python3
"""rehearse.py - the film on paper: what each picture costs the chip, and how it looks.
    rehearse.py ART_DIR FROM TO EVERY [SHEET.png PICTURE ...]
Solids, sprites and tiles are scene_ref's (the ROM's arithmetic), the line the chip is done on cost.py's."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

import cast as K
import color as C
import cost as CO
import film_pano as FP
import ground as G
import haze as HZ
import light as L
import scene_ref as S
import sprites as SP
import view as VW


STEPS = 128                             # build.py's, of the palettes


def K_LIT(f, p):
    """Is light added in this picture? (build.lit_steps)"""
    return f.picture(f.lit) // 40 <= p // 40 < f.picture(f.gone) // 40


class Stage:
    def __init__(self, art, world=False):
        self.c = K.Cast()
        self.f = self.c.f
        self.pano = np.load(Path(art) / "film_pano.npz")
        self.world = self.c.g.paint() if world else None
        self.tape = None
        self.last_sheet = SP.end_sheet().reshape(-1, 8, 16, 8).swapaxes(1, 2).reshape(-1, 8, 8)
        self.sheet = K.sheet().reshape(8, 8, 16, 8).swapaxes(1, 2).reshape(-1, 8, 8)

    def cam(self, p):
        f = self.f
        alt = round(f.alt[p] * 16) / 16
        return int(f.x[p]) & 1023, int(f.y[p]) & 1023, round(-f.heading[p] * 1024 / 360) & 1023, S.inverse(int(alt)), alt

    def light(self, p):
        """As the ROM's table has it: by the palettes' step, and by 64 headings."""
        f = self.f
        return L.vector(float(f.hour[min(p // 40, STEPS - 1) * 40]), (round(-(f.heading[p] + f.north) * 65536 / 360) & 65535) // 1024 * 1024 + 512)

    def solids(self, p):
        x, y, h, inv, alt = self.cam(p)
        f = self.f
        recs = self.c.plane(p) + [r for _, r in self.c.solids(p)]               # in the order of the stage's slots
        lv, amb = self.light(p)
        S.BARS[:], S.LEAN[:] = (5 + f.bars[p], 186 - f.bars[p]), S.leaning(f.lean[p])
        objs = S.view(recs, (x, y, h, inv), 700 * 4)
        S.PATH[:], S.LATE[:] = self.c.path(p), [p in self.c.light_plan]
        pix, mask, st = S.paint(objs, lv, amb, round(f.nose[p]), True)
        st["objects"] = len(objs)
        self.pix = pix.copy()
        spr = S.sprites_in(self.c.lists(p), (x, y, h, inv), round(f.nose[p]), most=70, seen=K.VIEW * 4)
        tiles, ents, units = S.pack(pix, mask, self.heaven(p) + spr, st)
        glow = self.c.light_plan.get(p, (0, None))[1]
        if glow is not None:                                     # the cells of light: OBJ palette 4
            for i, (ex, ey, w, big) in enumerate(ents):
                for cells, pal in zip(glow, (4, 3)):             # (added light; and what stands in it)
                    if w >> 9 & 7 == 0 and cells[(ey - S.TOP_BAR + 1) >> 4, ex >> 4]:
                        ents[i] = ex, ey, w | pal << 9, big
        st["listed"] = sum(len(q[0]) for q in self.c.lists(p))
        st["line"] = round(CO.line(st, S.COST))
        return tiles, ents, st

    def heaven_at(self, p):
        """Sun or moon: where on the canvas, which."""
        f = self.f
        t = float(f.hour[p])
        w, az, y = (K.SUN, 270, 57 - 30 + 24 * t) if t < 1 else (K.MOON, 62, float(f.moon[p]))
        x = 128 + ((az - f.heading[p] - f.north + 180) % 360 - 180) * 1024 / 360 - 16
        if t >= 1 and f.moon[p] > 57:       # (not yet: it comes up behind the ranges)
            x = -999
        y -= np.clip(x + 16 - 128, -160, 160) * np.tan(np.radians(f.lean[p]))
        return round(x), round(y) - 16 + round(f.nose[p]), w

    def tilt(self, p):
        """The panorama's lean: how much farther up each of the screen's 33 tile columns shows, px. Two words tell
        the console: the first column's and a column's step, 8.8."""
        px, st = VW.pano_x(round(-(self.f.heading[p] + self.f.north) * 65536 / 360) & 65535), round(np.tan(np.radians(self.f.lean[p])) * 8 * 256)
        first = round(-16 * st + (4 - (px & 7)) * st / 8) + 128
        return first, st, px

    def heaven(self, p):
        """Its four raw sprites, behind the ranges."""
        x, y, w = self.heaven_at(p)
        g = p - self.f.picture(self.f.good)
        words = K.FAREWELL[:2 * min((g >> K.GOOD_PACE) + 1, len(K.FAREWELL) // 2)] if g >= 0 else []
        return words + [(x + 16 * (k & 1), y + 16 * (k >> 1), w + 2 * (k & 1) + 32 * (k >> 1)) for k in range(4) if -32 < x < 256]

    def colours(self, p):
        q = min(p // 40, STEPS - 1) * 40
        t = float(self.f.hour[q])
        fog = G.colours(t)[G.ID["sea"]].astype(float) if K_LIT(self.f, p) else self.f.haze[q]
        ob = C.mix(SP.palettes(), t)
        lab, i = C.to_lab(L.solid_palettes()), min(int(t), 1)
        ob[:16] = C.snap(C.from_lab(lab[i] + (lab[i + 1] - lab[i]) * (t - i)))
        ob[9], ob[10] = C.snap(fog * .82), C.snap(fog * .95)
        ob[2:4] = L.hills(ob[2:4], t, K.in_hills(self.f, q))
        ob[16:32], ob[32:48] = ob[80:96], ob[96:112]
        if K_LIT(self.f, p):
            ob[48:64] = K.shine(ob[:16], fog)
        return ob

    def picture(self, p, bare=False):
        """As the screen has it. bare: ground, ranges and sky alone, and which of it is ground."""
        f = self.f
        q = min(p // 40, STEPS - 1) * 40                      # colours and haze go by the palettes' step
        t, lit = float(f.hour[q]), K_LIT(f, p)
        fog = G.colours(t)[G.ID["sea"]].astype(float) if lit else f.haze[q]
        veil = HZ.on_lines(HZ.haze_table(fog, lit, t)) + [(False, False, (0, 0, 0))] * 200
        x, y, h, inv, alt = self.cam(p)
        out = np.zeros((224, 256, 3), np.uint8)
        top = S.SEAM + round(f.nose[p]) + FP.LATE
        first, st, px = self.tilt(p)
        rise, mask = S.land_edge(st)
        land = top - rise                                      # the floor's first line, where it reaches highest
        cols, X = (np.arange(256) + px) % 1024, np.arange(256)
        up = (first + (X + (px & 7) >> 3) * st) >> 8
        rows = np.arange(top)[:, None] + 120 - top + up[None]
        foot = np.minimum(rows, 119)                                             # (its last row goes on below: the haze)
        sky = C.mix(self.pano["sky_pal"], t)[self.pano["sky"]][foot, cols[None]]
        ran = self.pano["picture"][foot, cols[None]]
        rc = FP.ink_colours(t, fog, float(f.fire[q])).reshape(32, 3)
        out[:land] = np.where((ran > 0)[..., None], rc[ran], sky)[:land]
        behind = ran > 0
        taped = self.c.taped[0] <= p < self.c.taped[1] and not bare
        if taped:                                                # the sky is the backdrop, the rock a recorded picture on BG1
            if self.tape is None:
                import tape
                self.tape = tape.Tape(f)
            _, on, _ = self.tape.sky(self.pano, p // 40)
            five = lambda c: np.asarray(c) << 3 | np.asarray(c) >> 2      # noqa: E731
            rows = np.minimum(np.arange(49, 173) + 120 - top, 119)
            ran = self.pano["picture"][rows][:, cols]
            sky = five(on[np.minimum(np.arange(124), len(on) - 1)])[:, None]
            rock, pal = self.tape.shown(p - self.tape.a)
            rock, rc = rock[1:125], self.tape.inks(p - self.tape.a)
            out[49:173] = np.where((rock > 0)[..., None], five(pal)[rock], np.where((ran > 0)[..., None], rc[ran], sky))
            behind = np.zeros((224, 256), bool)
            land = 0
        col = G.colours(t, p // 40)
        S.LEAN[:] = S.leaning(f.lean[p])
        rr = S.rows(S.scales(-rise, 201 - S.SEAM + 16), h, alt, 500)
        low = 223 + round(f.nose[p])
        six = lambda v: v & ~63      # noqa: E731
        fx, fy = int(f.x[p]), int(f.y[p])
        for ln in range(land, 201) if not taped else ():
            k = ln - S.SEAM - round(f.nose[p]) + rise
            j = ln - land + 4                                   # the haze's row: its eighth lasts longer
            j = j if j < 7 else max(7, j - rise)
            A, B_, C_, D_ = rr[k]
            wx = (six(A * -128) + six(B_ * (ln + 1)) + six(B_ * -low) + (fx << 8) + A * X) >> 8
            wy = (six(C_ * -128) + six(D_ * (ln + 1)) + six(D_ * -low) + (fy << 8) + C_ * X) >> 8
            c = col[self.world[np.clip(wy, 0, f.h - 1), np.clip(wx, 0, f.w - 1)]].astype(int) >> 3
            add, half, v5 = veil[j]
            if add:
                c = (c + v5) >> 1 if half else np.minimum(31, c + np.array(v5))
            out[ln] = c << 3 | c >> 2
            if ln - land < 26 and mask[ln - land]:
                a, b = mask[ln - land]
                out[ln, a:b + 1] = C.snap(np.array(fog))
        if bare:
            return out, land
        tiles, ents, st = self.solids(p)
        ob = self.colours(p)
        vram = np.zeros((512, 8, 8), np.uint8)
        vram[:len(tiles)] = tiles
        vram[384:] = self.sheet if p < self.f.picture(K.GOOD_SHEET) else self.last_sheet
        shown = np.zeros((224, 256), bool)
        ob4 = ob[:16].astype(int).copy()
        if lit:
            ob4 = K.added(ob[:16]).astype(int)
        for sx, sy, w, big in ents:
            sx = sx - 512 if sx >= 256 else sx
            sy = sy - 256 if sy > 240 else sy
            n = 16 if big else 8
            for j in range(n):
                for k in range(n):
                    if 0 <= sx + k < 256 and 0 <= sy + j < 224 and not shown[sy + j, sx + k]:
                        v = vram[(w & 511) + (j >> 3) * 16 + (k >> 3), j & 7, k & 7]
                        if v:
                            shown[sy + j, sx + k] = True
                            if w >> 12 & 3 == 1 and sy + j < land and behind[sy + j, sx + k]:
                                continue
                            if w >> 9 & 7 == 4:
                                out[sy + j, sx + k] = np.minimum(255, out[sy + j, sx + k] + ob4[v])
                                continue
                            out[sy + j, sx + k] = ob[(w >> 9 & 7) * 16 + v]
        out[:21 + f.bars[p]] = out[201 - f.bars[p]:] = 0
        return out, st


def main():
    a, b, step = map(int, sys.argv[2:5])
    s = Stage(sys.argv[1], len(sys.argv) > 5)
    if len(sys.argv) > 5:
        ps = [int(v) for v in sys.argv[6:]]
        W = Image.new("RGB", (4 * 512, -(-len(ps) // 4) * 448))
        for i, p in enumerate(ps):
            im, st = s.picture(p)
            print(p, {k: st[k] for k in ("units", "tris", "entries", "slivers", "dropped", "lost", "line")}, flush=True)
            W.paste(Image.fromarray(im).resize((512, 448), 0), (i % 4 * 512, i // 4 * 448))
        W.save(sys.argv[5])
        return
    worst = []
    for p in range(a, b, step):
        st = s.solids(p)[2]
        worst.append((st["line"], p, st["units"], st["tris"], st["slivers"], st["dropped"], st["lost"]))
    q = np.array(worst)
    print(len(q), "pictures; line mean", q[:, 0].mean().round(), "most", q[:, 0].max(), "; units most", q[:, 2].max(), "; polygons most", q[:, 3].max(), "; slivers most", q[:, 4].max(), "; sprites left out", q[:, 5].sum(), "in", (q[:, 5] > 0).sum())
    print("dearest (line, picture, units, polygons, slivers, left out, lost):", *sorted(worst)[-6:], sep="\n  ")


if __name__ == "__main__":
    main()
