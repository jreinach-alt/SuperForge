# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""Full pictures of ordinary content: hall pictures drawn with more detail in the distance,
chosen because they fill the triangle store of mode A exactly (368 kept, none dropped).

    python -m demo.full search           prints pictures and settings that do
    python -m demo.full [OUT_DIR]        renders FULL under every slot pattern, with a profile
"""
from __future__ import annotations

import sys
from itertools import accumulate
from pathlib import Path

from ref import build as B
from ref import chip as C
from ref import profile
from ref.gp import PATTERNS
from . import hall as H

KEPT = 368
# (hall picture, near, far, posts, flames): found by search()
FULL = ((60, 2.6, 5.6, 240, 420), (91, 2.6, 5.6, 480, 550), (127, 4.1, 8.0, 240, 250))
# these fill it too, but want more than 128 active triangles on a line: error 5, some missing
DEEP = ((41, 2.6, 5.6, 360, 550), (64, 2.6, 5.6, 100, 250), (69, 2.6, 5.6, 360, 550),
        (73, 2.6, 5.6, 700, 550), (78, 2.6, 5.6, 240, 250))


def run(hall, rom, args, draw=True, **kw):
    c = C.Chip(rom, **kw)
    i, *detail = args
    blob = hall.picture_list(i, 0, True, *detail, draw=draw)
    c.ram[H.LIST:H.LIST + len(blob)] = blob
    c.job = c.run(B.RAM_SPACE | H.LIST)
    return c


def peak_active(c, count):
    """The most slots the stored triangles would want at once: a triangle holds one from its
    first line to the line after its last."""
    want = [0] * (H.H + 2)
    for t in c.tri[:count]:
        top, bottom = (c.vtx[t >> s & 1023][0] >> 16 for s in (0, 20))
        want[max(0, top + 7 >> 4)] += 1
        want[min(H.H, bottom + 7 >> 4) + 1] -= 1
    return max(accumulate(want[:H.H]))


def search(hall, rom):
    ntri, nvtx, ndrop = H.reg("ntri"), H.reg("nvtx"), H.reg("ndrop")

    def scene(*a):
        c = run(hall, rom, a, False)
        d = c.gp.data
        return d[ntri] + d[ndrop], d[nvtx], d[ndrop], peak_active(c, d[ntri])
    hits = full = 0
    for k in range(240):
        i = k * 77 % 240                          # all over the flight
        for near, far in ((2.6, 5.6), (1.6, 5.6), (4.1, 8.0), (8.0, 8.0)):
            least = scene(i, near, far, 100, 100)[0]
            if not KEPT - 90 < least <= KEPT:
                continue                          # the lamps cannot make up the difference
            got = [((i, near, far, p, f), *scene(i, near, far, p, f))
                   for p in (100, 240, 360, 480, 700) for f in (100, 250, 420, 550, 700)]
            got = [g for g in got if g[1] == KEPT and g[3] == 0]
            if not got:
                continue
            full += 1
            g = min(got, key=lambda g: g[4])
            fits = g[4] <= 128
            print("fits" if fits else "too deep", g[0], g[2], "vertices", g[4], "active", flush=True)
            hits += fits
            break
        if hits == 5:
            break
    print(f"{full} pictures of {k + 1} looked at can be drawn with {KEPT} triangles, "
          f"{hits} of them within 128 active")


def main(argv):
    hall = H.Hall()
    rom = hall.rom.bytes()
    if argv[:1] == ["search"]:
        search(hall, rom)
        return
    out = Path(argv[0]) if argv else None
    ms = {p: [] for p in PATTERNS}
    for n, args in enumerate(FULL):
        for p in PATTERNS:
            for line in (0, 41, 185) if p.startswith("console") else (0,):
                c = run(hall, rom, args, slots=p, go_line=line)
                j = c.job
                assert (j.error, j.perf["kept"], j.perf["dropped"]) == (0, KEPT, 0), (args, j.perf)
                ms[p].append(j.ms)
                if (p, line) == ("console", 0):
                    print(args, j.perf, j.stats["covered"], "covered", c.gp.data[H.reg("nvtx")], "vertices", f"{j.ms:.2f} ms,",
                          f"scene {j.stats['scene_clk'] / C.CHIP_HZ * 1000:.2f}, GP waits "
                          f"{j.stats['gp_wait'] / C.CHIP_HZ * 1000:.2f}")
                    if n == 0:
                        print(profile.show(c))
                    if out:
                        out.mkdir(parents=True, exist_ok=True)
                        H.png(C.picture(c.ram, 0x8000, H.W, H.H), hall.rgb).save(out / f"full{n}.png")
    for args in DEEP:
        c = run(hall, rom, args)
        print("too deep", args, "error", c.job.error, c.job.perf, f"{c.job.ms:.2f} ms")
    for p, v in ms.items():
        print(f"{p}: {len(v)} runs, mean {sum(v) / len(v):.2f}, worst {max(v):.2f} ms")


if __name__ == "__main__":
    main(sys.argv[1:])
