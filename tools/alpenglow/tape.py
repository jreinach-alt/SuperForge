"""tape.py - the recorded valley in the ROM: where each picture's bytes are; the sky over it, which is the backdrop
and one table a step of the palettes; and how the floor comes back into the VRAM that the tape's tiles used, beside
the last pictures, so that the first live one needs no pause."""
from __future__ import annotations

from pathlib import Path

import numpy as np

import color as C
import film_pano as FP
import lz as LZ
import valley as V

ART = Path(__file__).resolve().parents[2] / "art/alpenglow/valley.npz"
STEP = 40
LINES = 96                              # rows of a sky's table: the last one holds
BAND, CHUNK = 9000, 5120              # bytes a band may copy beside its map (valley.TILES of 32 is the most); and of the floor
MAP, READY = 15 << 10, V.SOLID * 16     # VRAM words: the maps, the ready tiles


class Tape:
    def __init__(self, f):
        z = np.load(ART)
        self.a, self.b = (f.picture(q) for q in f.taped)
        self.n = self.b - self.a
        assert len(z["size"]) == self.n and (z["stamp"] == V.stamp(f)).all(), "film.toml has moved on: make the valley again (README of art/alpenglow)"
        s, at = z["stream"].tobytes(), np.cumsum([0, *z["size"]])
        self.packed, self.new = [s[i:j] for i, j in zip(at, at[1:])], z["new"].tolist()
        self.f, self.kept, self.plain, self.wants = f, {}, [b""], {}
        for q in self.packed:                                   # (each copies from the one before it)
            self.plain.append(LZ.unpack(q, self.plain[-1]))

    def banks(self):
        """-> the banks' bytes; a picture: (bank, address in it, bytes, tiles). In any order: the largest first, each where
        it still fits."""
        out, rows = [], [None] * self.n
        for k in sorted(range(self.n), key=lambda k: -len(self.packed[k])):
            q = self.packed[k]
            b = next((i for i, o in enumerate(out) if len(o) + len(q) <= 32768), len(out))
            if b == len(out):
                out.append(bytearray())
            rows[k] = b, len(out[b]), len(q), self.new[k]
            out[b] += q
        return out, rows

    def shown(self, k):
        """Recorded picture k as BG1 shows it: (128, 256) entries of CGRAM 32-95, 0 = nothing; the 64 colours."""
        if k not in self.kept:
            plain = self.plain[k + 1]
            m, tiles = V.decode(plain[128:], k & 1)
            art = [np.zeros((8, 8), np.uint8)] * 0
            for t in tiles:
                b = np.frombuffer(bytes(t), np.uint8)
                art.append(sum(np.unpackbits(b[16 * (p >> 1) + (p & 1):16 * (p >> 1) + 16:2][:, None], axis=1) << p for p in range(4)))
            out = np.zeros((128, 256), np.uint8)
            for i, w in enumerate(m):
                n, p = w & 1023, (w >> 10 & 7) - V.PAL0
                t = np.full((8, 8), n - V.SOLID) if n >= V.SOLID else art[n - V.HALF * (k & 1)]
                t = t[:, ::-1] if w & 0x4000 else t
                t = t[::-1] if w & 0x8000 else t
                y, x = i // 32 * 8, i % 32 * 8
                out[y:y + 8, x:x + 8] = np.where(t > 0, t + 16 * p, 0)
            w = np.frombuffer(plain[:128], "<u2").astype(int)
            self.kept = {k: (out, np.stack([w & 31, w >> 5 & 31, w >> 10 & 31], 1))}
        return self.kept[k]

    # ---- the sky
    def steps(self):
        return range(self.a // STEP, (self.b - 1) // STEP + 1)

    def sky(self, pano, step):
        """-> the backdrop's colour (5 bits), what is added to it on each line, and the HDMA table that does it."""
        f = self.f
        p = min(max(step * STEP + STEP // 2, self.a), self.b - 1)
        t = float(f.hour[step * STEP])
        first = 49 - (90 + round(f.nose[p])) + 120              # the panorama's row on the first line in view
        im = C.mix(pano["sky_pal"], t)[pano["sky"]]
        x = (np.arange(256) + round((f.heading[p] + f.north) / 360 * 1024) - 128) % 1024
        rows = np.clip(np.arange(LINES) + first, 0, 119)
        want = np.stack([np.median(im[r][x], axis=0) for r in rows]) / 255 * 31
        if step not in self.wants:
            self.wants[step] = want
            for q in self.steps():
                if q not in self.wants:
                    self.sky(pano, q)
        # ONE backdrop for the whole recording: the table changes with the picture, the backdrop goes up between two
        # (fw_between), and with one for each step the sky had a wrong shade for a frame
        base = np.floor(np.min([self.wants[q].min(0) for q in self.steps()], 0)).astype(int)
        add = np.clip(np.round(want - base), 0, 31).astype(int)
        now, out, tab = [int(add[0].min())] * 3, [], bytearray()
        for j in range(LINES):
            if j == 0:                                          # the black bar over it was the backdrop minus white
                tab += bytes([0x20, 0xE0 | now[0]])
            else:                                               # one of three parts a line: the one that is farthest off
                q = int(np.abs(add[j] - now).argmax())
                now[q] = int(add[j, q])
                tab += bytes([0x20, 0x20 << q | now[q]])
            out.append(tuple(now))
        return base, np.minimum(31, np.array(out) + base), bytes(tab)

    def inks(self, k, hours=None, hazes=None):
        """The ranges' 32 colours in recorded picture k: every second one has its own, so the light climbs and does not jump."""
        f, p = self.f, self.a + (k & ~1)
        hours, hazes = (f.hour[::STEP], f.haze[::STEP]) if hours is None else (hours, hazes)
        u = np.clip((p / STEP) % 1, 0, 1)
        a, b = p // STEP, min(p // STEP + 1, len(hours) - 1)
        mix = lambda v: v[a] * (1 - u) + v[b] * u      # noqa: E731
        return C.snap(FP.ink_colours(float(mix(hours)), mix(hazes), float(f.fire[p])).reshape(32, 3))

    # ---- the floor's return
    def used(self, k):
        u, h = np.zeros(0x4000, bool), k & 1
        u[h * V.HALF * 16:h * V.HALF * 16 + self.new[k] * 16] = True
        u[MAP + h * 512:MAP + h * 512 + 512] = u[READY:READY + 256] = True
        return u

    def loads(self):
        """[(recorded picture beside which, the first live one = n; VRAM word, words)]"""
        need, out = np.ones(0x4000, bool), []
        later = [None] * (self.n + 1)
        later[self.n] = np.zeros(0x4000, bool)
        for k in range(self.n - 1, max(-1, self.n - 60), -1):
            later[k] = later[k + 1] | self.used(k)
        for k in range(self.n - 24, self.n + 1):
            room = (BAND - self.new[k] * 32 if k < self.n else BAND) // 2
            most = 6 if k == self.n else 2
            free = need & ~later[k]
            for _ in range(most):
                e = np.flatnonzero(np.diff(np.r_[0, free, 0].astype(int)))
                if not len(e) or room <= 0:
                    break
                a, b = max(zip(e[::2], e[1::2]), key=lambda q: q[1] - q[0])
                b = min(b, a + room, a + (CHUNK // 2 if k < self.n else 1 << 20))
                out.append((k, int(a), int(b - a)))
                free[a:b] = need[a:b] = False
                room -= b - a
        assert not need.any(), f"{need.sum() * 2} bytes of the floor find no blank"
        return out
