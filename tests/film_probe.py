"""film_probe.py - alpenglow under the lockstep Machine, and what way.py says each picture
shows. A helper for tests/test_alpenglow.py and the measuring scripts."""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT), str(ROOT / "tools/alpenglow")]

from machine import Machine, MemoryType  # noqa: E402  (before numpy: the core needs its TLS slots)
import numpy as np  # noqa: E402

import film  # noqa: E402
import way as WAY  # noqa: E402

BUILD = Path(os.environ.get("AG_BUILD", ROOT / "build"))
W, V, CG, OAM = MemoryType.SnesWorkRam, MemoryType.SnesVideoRam, MemoryType.SnesCgRam, MemoryType.SnesSpriteRam


FLOOR_AT = 32                                       # sky.py: the floor's first entry in CGRAM


class Probe:
    def __init__(self, rom=None, **kw):
        jm = json.loads((BUILD / "ag/symbol_map.json").read_text())
        at = [*jm["globals"], *jm["scenes"]["film"]["placements"]]
        self.sym, self.size = {p["sym"]: p["start"] for p in at}, {p["sym"]: p.get("size", 0) for p in at}
        inc = (BUILD / "ag/engine_state_film.inc").read_text() if (BUILD / "ag/engine_state_film.inc").exists() else ""
        num = lambda n: int(re.search(rf"^{n} = \$([0-9A-F]+)", inc, re.M)[1], 16)      # noqa: E731
        self.chr, self.floor_cg = 2 * num("ES_V_FS_CHR"), 2 * FLOOR_AT          # bytes: the solids' tiles, the floor's colours
        z = np.load(BUILD / f"ag/gen/way.npz")
        self.z = {k: z[k] for k in z}
        self.f = film.Film(film.TOML)
        self.p0 = int(self.z["first"])
        self.m = Machine(str(rom or BUILD / "alpenglow.sfc"), **kw)

    def begin(self):
        """The title has come up; somebody presses Start."""
        self.m.advance(60)
        self.m.advance(4, pad1=dict(start=True))
        assert self.u16("US_HOLD") == 0, "Start does not begin the film"

    def go_to(self, p):
        while (n := p - self.u16("US_SHOWN")) > 0:
            assert self.u16("US_CARD") == 0, "the film has stopped"
            self.m.advance(2 * n - 1 if n > 1 else 1)
        return self.u16("US_SHOWN")

    def u16(self, name, off=0):
        return int.from_bytes(self.m.read_bytes(W, self.sym[name] + off, 2), "little")


class Expect:
    """Which tile every visible cell of a picture has to show, as colour entries."""
    def __init__(self, pr):
        z, self.f, self.p0 = pr.z, pr.f, pr.p0
        self.W, self.H = map(int, z["world"])
        sp = z["span"]
        o = np.argsort(sp[:, 0], kind="stable")
        self.cell, self.shows, self.own = sp[o, 0], z["shows"][o], z["own"][o]
        self.tile_of = np.full(self.W * self.H, -1, np.int32)
        self.tile_of[self.cell] = self.shows
        self.is_own = np.zeros(self.W * self.H, bool)
        self.is_own[self.cell] = self.own
        self.tiles, self.ink = z["tiles"], z["ink"]

    def lut(self, p):
        """ink -> its entry in CGRAM at picture p."""
        out = np.zeros(256, np.uint8)
        for k, a, b, e in self.ink:
            if a <= p <= b:
                out[k] = 32 + e
        return out

    def check(self, p, vram):
        """vram: the Mode 7 32 KB. -> cells seen, cells whose picture is not the one planned."""
        y, x = WAY.seen(WAY.corners(self.f, p), self.W, self.H, margin=0.0)
        c = y * self.W + x
        t = self.tile_of[c]
        v = np.frombuffer(vram, np.uint8).reshape(16384, 2)
        name = v[(y & 127) * 128 + (x & 127), 0]
        have = v[:, 1].reshape(256, 64)[name]
        want = self.lut(p)[self.tiles[t]]
        bad = (have != want).any(1)
        return c, bad


def view_on_screen(pr, p):
    """Is the slot on screen picture p's: its matrix on the first, a middle and the last line, its
    centre and scroll? -> what is wrong, as text."""
    import scene_ref as S
    import view as VW
    x, y, h, alt, nose = (int(v) for v in pr.z["camera"][p - pr.p0])
    n = pr.size["ES_FS_SLOTS"] // 2
    live = pr.m.read_bytes(W, pr.sym["ES_FS_CTL"] + 4, 1)[0]
    b = pr.m.read_bytes(W, pr.sym["ES_FS_SLOTS"] + live * n, n)
    ab, cd = (np.frombuffer(b[k:k + 544], "<i2").reshape(-1, 2) for k in (0, 544))
    S.LEAN[:] = S.leaning(pr.f.lean[p])
    rise = S.land_edge(round(np.tan(np.radians(pr.f.lean[p])) * 8 * 256))[0]       # leaning, it begins higher
    want = S.rows(S.scales(-rise, 113), round(-pr.f.heading[p] * 1024 / 360) & 1023, alt / 16, 160)
    # the first line, a middle one, the last in view: a sunken horizon has fewer
    out = [f"line {k}: {ab[k].tolist()}, {cd[k].tolist()}, not {want[k]}" for k in (0, 56, 112 - max(nose, 0) + rise) if (*ab[k], *cd[k]) != want[k]]
    at = 136 * 8 + 10 + 10 + 6 + 20 + 24                    # fly_scene.asm: FS_REGS; its scroll lies in FS_IBG's second entry
    regs = np.frombuffer(b[at:at + 4] + b[at + 20:at + 24], "<i2").tolist()
    if regs != [x & 1023, y & 1023, (x & 1023) - 128, (y & 1023) - 223 - nose]:
        out.append(f"centre {regs}, not {[x & 1023, y & 1023]}")
    return "; ".join(out)


def packets(z):
    """The stream, read as the ROM reads it -> per picture [(VMAIN, port, VRAM word, bytes)]."""
    s, at, out = z["stream"].tobytes(), 0, []
    for _ in range(len(z["camera"])):
        if s[at] == 0xFF:
            at = (at // 32768 + 1) * 32768
        n, q = s[at], []
        at += 1
        for _ in range(n):
            ln = s[at + 4] | s[at + 5] << 8
            q.append((s[at], s[at + 1], s[at + 2] | s[at + 3] << 8, ln))
            at += 6 + ln
        out.append(q)
    return out


def dearest(z, n=12, apart=60, with_palettes=False):
    """The pictures with the dearest packets, no two close together."""
    c = np.array([sum(40 + q[3] for q in p) for p in packets(z)])
    if with_palettes:
        c[(np.arange(len(c)) + 1) % 40 > 9] = 0
    got = []
    for p in np.argsort(-c):
        if all(abs(int(p) - g) > apart for g in got) and 20 < p < len(c) - 10:
            got.append(int(p))
        if len(got) == n:
            break
    return sorted(got)
