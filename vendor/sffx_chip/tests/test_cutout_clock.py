# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The clocks of cutout lines (SPEC_PIXEL section 8): the depth test under a texel that is
still being fetched, and the end of the line. First by hand on single lines, then on random
slots of the active table (random and directed)."""
import random

import pytest

import gpasm
from ref import chip as C
from ref.gp import Grants, s32

TRANSPARENT, OPAQUE = 0, 4                             # ROM words for A; B's is word 8


def line(cuts, slots, W=32, t=0):
    """Resolves one line without opaque pixels. cuts: (x first, x last, depth, texel's ROM
    offset). -> (the clock it is resolved at, colours, the chip)"""
    rom = bytes([0, 0, 0, 0, 7, 7, 0, 0, 9, 9, 0, 0])
    c = C.Chip(rom)
    c.st = dict.fromkeys(("covered", "runs", "cut_pixels", "cut_waits", "cut_tails", "fetches", "textured"), 0)
    c.rom_grants = Grants((slots, [], 1 << 40), 0)
    c.cmap[:] = bytes(range(256)) * 16
    c.depth, c.slot, c.cuts = [0] * 256, [0] * 256, []
    for k, (x0, x1, depth, texel) in enumerate(cuts):
        s = 16 * (k + 1)
        c.act[s:s + 16] = [0] * 16
        c.act[s + 7], c.act[s + 8] = texel, 2 << 10    # a 1 x 1 cutout texture
        c.tri[C.CUT_BASE + 2 * k] = k + 1 | x0 << 8 | x1 << 16
        c.tri[C.CUT_BASE + 2 * k + 1] = depth << 7
        c.cuts.append(C.CUT_BASE + 2 * k)
    out, end = c._resolve(0, W, t)
    return end, out, c


# The 32 empty pixels end at 32 (address) and 33 (fetch). The first span costs 14, its first
# pixel 16: it asks at 62 and gets the slot at 200, so its texel is there at 210.
SLOTS = [200, 215, 300, 1000]


def test_a_hidden_pixel_waits_for_the_texel_above_it():
    """A at x = 5, then B under it over 5 to 7. The span costs B 14: 76. Its first pixel is
    known to be hidden at 211; the second passes, tested at 212, and asks at 228: the slot at
    215 is gone. Texel at 310, the third pixel (same word) enters at 310; 32 to clear."""
    end, out, c = line([(5, 5, 100, OPAQUE), (5, 7, 50, 8)], SLOTS)
    assert list(out[5:8]) == [7, 9, 9]
    assert end == 310 + 32 and c.st["cut_waits"] == 1


def test_a_visible_pixel_waits_too():
    """The same with A transparent: B's first pixel passes, tested at 211: it asks at 227 and
    has its texel at 310. The second enters then, the third 16 later."""
    end, out, c = line([(5, 5, 100, TRANSPARENT), (5, 7, 50, 8)], SLOTS)
    assert list(out[5:8]) == [9, 9, 9]
    assert end == 310 + 16 + 32 and c.st["cut_waits"] == 1


def test_a_run_of_failing_pixels_keeps_the_bound():
    """Opaque A over 5 to 6 with depth 100: only its last pixel is still being fetched when B
    comes. B's pixels at 6, 7, 8 are tested at 211 + k: 7 and 8 lie under an older cutout."""
    end, out, c = line([(7, 8, 200, OPAQUE), (6, 6, 100, 8), (6, 9, 50, OPAQUE)], [70, 400, 500])
    # first span: asks at 62, slot 70, texel 80; its second pixel hits, enters at 80, done 81.
    # second: 80 + 14 + 16 = 110, slot 400, texel 410. third: 124, hidden at 411, then 412, 413;
    # the fourth passes, tested at 414: asks at 430, slot 500, texel 510.
    assert list(out[6:10]) == [9, 7, 7, 7]
    assert end == max(430 + 32, 510 + 20)


@pytest.mark.parametrize("depth", [100 + 1, 20])
def test_no_wait_when_the_texel_does_not_decide(depth):
    """B in front of A passes whatever A's texel is. (20: behind what A was tested against.)"""
    cuts = [(5, 5, 20, OPAQUE), (5, 5, 100, 8), (5, 5, depth, OPAQUE)]
    end, out, c = line(cuts, [70, 200, 215, 300])
    # first: slot 70, texel 80; second: enters 92, slot 200, texel 210; third: 106
    if depth > 100:                                    # passes: 122, enters when the step is free
        assert end == max(210 + 32, 225 + 20)
    else:                                              # fails at once: 107
        assert end == max(107 + 32, 210 + 20)
    assert c.st["cut_waits"] == 0


def test_no_wait_at_another_place_or_when_the_texel_is_there():
    end, out, c = line([(5, 5, 100, OPAQUE), (6, 6, 50, 8)], SLOTS)
    assert c.st["cut_waits"] == 0 and end == 225 + 20       # 76 + 16, enters at 210, slot 215
    end, out, c = line([(5, 5, 100, OPAQUE), (5, 5, 50, 8)], [62])
    assert c.st["cut_waits"] == 0 and end == 77 + 32        # texel at 72, tested at 77


@pytest.mark.parametrize("W", [32, 128, 224])
def test_the_end_of_a_line_with_cutouts(W):
    """Resolved W clocks after the last address step or 20 after the last texel."""
    asks = W + 14 + 16
    for late in (0, W - 31, W - 30, W - 29, 300):           # the slot's distance from the request
        end, _, c = line([(0, 0, 9, OPAQUE)], [asks + late], W)
        assert end == asks + max(W, late + 10 + 20)
        assert c.st["cut_tails"] == (late + 30 > W)


def test_a_line_without_cutouts_ends_with_its_last_pixel():
    end, _, c = line([], [], 64)
    assert end == 65 and c.st["cut_tails"] == 0


# ---- random slots ------------------------------------------------------------------
PROGRAM = gpasm.assemble(""".reg pic
.reg fb
.reg h
.reg n
.reg y
.reg k
.reg v
.reg list 40
OUT PIC, pic
OUT FBASE, fb
LI y, 0
line: OUT LBEG, y
LI k, 0
loop: LDX v, list, k
SPAN v
ADD k, k, #1
BLT k, n, loop
OUT LEND, #0
ADD y, y, #1
BLT y, h, line
IN v, SYNC
OUT DONE, #1
HALT""").words
LIST = 8


def active_slot(r, W, cut):
    """Sixteen words. Depths from a small set, so that ties and near misses are common."""
    big = lambda: s32(r.getrandbits(32))
    small = lambda n: r.randint(-(1 << n), 1 << n)
    plane = lambda: r.choice((big, lambda: small(24), lambda: small(12), lambda: 0))()
    w = [plane() for _ in range(6)]
    w.append(s32((small(15) & 0xFFFF) << 16 | small(r.choice((4, 9, 15))) & 0xFFFF))
    w.append(s32(r.getrandbits(8) << 24 | r.choice((0x100, 0x102, 0x1235, r.randrange(0x3000)))))
    kind = 2 if cut else r.choice((0, 0, 0, 1))
    w.append(s32(r.getrandbits(18) << 14 | kind << 10 | r.getrandbits(2) << 8 | r.randrange(9) << 4 | r.randrange(9)))
    w.append(r.choice((0, 0, small(8), small(16), small(22), big())))
    w.append(r.choice((0x20000000, 0x20000080, 0x1FFFFF80, 0x40000000, 0x7FFFFFFF, 0x80, 0x7F, -5, r.getrandbits(31))))
    w.append(r.choice((0, 0, small(10), small(24), big())))
    left = r.choice((0, 0, r.randrange(W), r.randrange(W), -r.randrange(300)))
    width = r.choice((1, 1, 2, 3, r.randrange(1, 9), r.randrange(1, 40), r.randrange(1, 300)))
    step = lambda: r.choice((0, 0, small(16), small(18)))
    w += [s32((left << 16) + r.randrange(65536)), step(), s32((left + width << 16) + r.randrange(65536)), step()]
    return w


def random_job(k, slots):
    r = random.Random(1000 + k)
    W, H, layout = r.choice(((224, 24, 0), (128, 16, 2), (128, 24, 1), (72, 32, 0), (32, 40, 1)))
    rom = bytes(r.choice((0, 0, 1, 255, r.getrandbits(8))) for _ in range(0x9800))
    c = C.Chip(rom, program=PROGRAM, slots=slots)
    names = r.sample(range(128), 40)
    lines = []
    for s in names:
        cut = r.random() < .8
        c.act[16 * s:16 * s + 16] = active_slot(r, W, cut)
        lines.append(s | cut << 9)
    c.cmap[:] = r.randbytes(4096)
    c.gp.data[1:5] = [W // 8 | H // 8 << 8 | layout << 16, 0x8000, H, r.choice((3, 8, 20, 40))]
    c.gp.data[LIST:LIST + 40] = lines
    c.job = c.run(0)
    return c


def test_random_cutouts_meet_both_rules_and_keep_their_bytes():
    waits = tails = 0
    for k in range(24):
        a, b = random_job(k, "console"), random_job(k, "floor")
        assert a.job.status == 2 or a.job.error == 5       # a 33rd cutout span on a line
        assert a.ram == b.ram
        for c in (a, b):
            waits += c.job.stats["cut_waits"]
            tails += c.job.stats["cut_tails"]
    assert waits > 20 and tails > 20, (waits, tails)
