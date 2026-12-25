# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The C++ model (mesen/src) against the reference: all 512 KB of cart RAM, status, counts
and clocks, on every scene, under the five slot patterns. No emulator."""
import random

import gpasm
import pytest

import test_cutout_clock
from allscenes import before, catch, check_piles, cutout_piles, first_difference, reference
from mesen.host.model import Model
from ref import build as B
from ref import chip as C
from ref.gp import PATIENCE, PATTERNS, pattern, s32
from scenes import room


@pytest.fixture(scope="module")
def scenes_():
    return catch()


@pytest.mark.parametrize("slots", PATTERNS)
def test_every_scene(scenes_, slots):
    kw = dict(slots=slots)
    bad = []
    for name, rom, ptr, blob in scenes_:
        ram, want = reference(rom, ptr, blob, **kw)
        m = Model(rom, **kw)
        m.ram[:] = before(blob)
        got = m.run(ptr)
        assert got.pop("broken") == 0
        d = first_difference(bytes(m.ram), ram)
        if got != want or d:
            bad.append((name, d, {k: (got[k], want[k]) for k in want if got[k] != want[k]}))
    print(f"{len(scenes_)} scenes, {len(bad)} differ")
    assert len(scenes_) > 50 and not bad, bad[:5]


def random_program(r):
    """Straight-line work with forward branches, on small and extreme numbers."""
    ops = [*range(0x01, 0x19), 0x1D, 0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23]
    words = []
    n = 300
    for at in range(n):
        op = r.choice(ops)
        f = [r.randrange(64) if r.random() < .9 else r.randrange(512) for _ in range(3)]
        m = r.randrange(8)
        if op == 0x11 and m == 6 and r.random() < .95:
            m = 7
        if 0x15 <= op <= 0x18:
            f[0], m = min(n, at + r.randint(1, 6)), m & 1
        if op in (0x0E, 0x0F):
            f[2] = r.randrange(512)
        if op == 0x22:                     # stores and tables, never SYNC
            f[2] = r.choice([r.randrange(19), 32, 48, 81, 96, 99])
        if op == 0x23:
            f[0] = r.choice([r.randrange(19), 32, 48, 64, 80, 87, 88, 89, 90, 91, 96, 99])
        words.append(op << 30 | f[0] << 21 | f[1] << 12 | f[2] << 3 | m)
    return words                           # the rest of the store is HALT


def test_random_programs():
    r = random.Random(5)
    rom = r.randbytes(5001)
    edge = [0, 1, -1, 2 ** 31 - 1, -2 ** 31, 31, 32, 33, 63, 255, 65536, -65536]
    for k in range(400):
        words = random_program(r)
        c, m = C.Chip(rom, program=words), Model(rom)
        m.program(words)
        for i in range(1, 511):
            c.gp.data[i] = m.data[i] = r.choice(edge) if r.random() < .4 else s32(r.getrandbits(32) >> r.randrange(32))
        j = c.run(77)
        got = m.run(77)
        assert (got["error"], got["status"], got["clocks"], got["rom_grants"], got["ram_grants"]) == \
            (j.error, j.status, j.clocks, j.rom_grants, j.ram_grants), k
        assert list(m.data) == c.gp.data, k
        assert bytes(m.ram) == bytes(c.ram), k


def test_a_loaded_program():
    """PROGRAM: a program out of ROM takes over from pc 0 and finds data word 511 set."""
    e = gpasm.enc
    at = 0x9000
    words = [e("LI", 1, at >> 9, at & 511), e("RAMW", 0, 1, 511, 1), e("ADD", 2, 511, 41, 1),
             e("RAMW", 0, 1, 2), e("OUT", gpasm.PORTS["DONE"], 0, 1, 4), e("HALT")]
    s = room()
    prog = s.rom.add(gpasm.image(words))
    first = s.rom.add(B.cmd(B.PROGRAM, 0, 0, prog))
    ram, want = reference(s.rom.bytes(), first, b"")
    m = Model(s.rom.bytes())
    m.ram[:] = before(b"")
    got = m.run(first)
    assert got.pop("broken") == 0 and got == want and (want["error"], want["status"]) == (0, 2)
    assert bytes(m.ram) == ram and ram[at:at + 2] == bytes((1, 42))


def test_go_on_another_line():
    """The pattern's place in the display frame moves the clocks and nothing else."""
    s = room()
    for line in (41, 185, 226, 261):
        ram, want = reference(s.rom.bytes(), s.ptr, b"", go_line=line)
        m = Model(s.rom.bytes(), go_line=line)
        m.ram[:] = before(b"")
        got = m.run(s.ptr)
        assert got.pop("broken") == 0 and got == want and bytes(m.ram) == ram, line


def test_a_memory_that_stops():
    """Error 6 in both phases of a picture, at the reference's clock with its bytes; then GO works."""
    s = room()
    for stop in (0, 100_000, 400_000, 600_000):
        for mem in (0, 1):
            t = [list(range(0, 4_000_000, 16)), list(range(0, 4_000_000, 16))]
            t[mem] = [x for x in t[mem] if x < stop]
            c, m = C.Chip(s.rom.bytes(), slots=(*t, 1 << 40)), Model(s.rom.bytes(), slots=t)
            j, got = c.run(s.ptr), m.run(s.ptr)
            assert (got["error"], got["status"], got["clocks"]) == (j.error, j.status, j.clocks) == \
                (6, 64, j.clocks), (stop, mem)
            assert bytes(m.ram) == bytes(c.ram), (stop, mem)
            assert all(got[k] == j.perf.get(k, 0) for k in ("submitted", "kept", "dropped", "peak_active"))
            assert got["busy_writes"] == 0


def both(words, slots, rom=b"ab", data=()):
    """The same short program in the reference and here -> (Chip, its job, Model, results)."""
    c, m = C.Chip(rom, program=words, slots=(*slots, 1 << 40)), Model(rom, slots=slots)
    m.program(words)
    for k, v in data:
        c.gp.data[k] = m.data[k] = v
    j, got = c.run(0), m.run(0)
    assert (got["error"], got["status"], got["clocks"], got["rom_grants"], got["ram_grants"]) == \
        (j.error, j.status, j.clocks, j.rom_grants, j.ram_grants), slots
    assert m.late_write() == j.late_write and bytes(m.ram) == bytes(c.ram) and list(m.data) == c.gp.data, slots
    return c, j, m, got


E = gpasm.enc
ACCESS = {"ROMW": (E("ROMW", 3, 1), 10), "RAMR": (E("RAMR", 3, 1), 8), "RAMW": (E("RAMW", 0, 1, 2), 8)}


def test_patience_ends_with_the_access():
    for ins, length in ACCESS.values():
        for late, error in ((0, 0), (1, 6), (length - 1, 6), (length, 6)):
            at = [3 + PATIENCE - length + late]
            j = both([ins, E("HALT")], (at, at), data=((1, 100), (2, 5)))[1]
            assert j.error == error, (ins, late)


def test_a_write_does_not_get_the_slot_of_its_own_clock():
    for name, at in (("ROMW", 3), ("RAMR", 3), ("RAMW", 40)):
        ins, length = ACCESS[name]
        assert both([ins, E("HALT")], ([3, 40, 90], [3, 40, 90]))[1].clocks == at + length + 3


def test_a_write_that_outlives_its_job():
    words = [ACCESS["RAMW"][0], E("LI", 3, 0, 9), E("HALT")]
    c, j, m, got = both(words, ([], []), data=((1, 100), (2, 5)))
    assert j.late_write == (100, 5) and m.ram[100] == 0
    m.idle(1)                               # the next slot, no job
    assert m.late_write() is None and m.ram[100] == 5
    c, j, m, got = both(words, ([], []), data=((1, 100), (2, 5)))
    m.data[1] = c.gp.data[1] = 200          # or the next job's first
    c.slots, m.args = "console", (1, 0)
    assert c.run(0).error == m.run(0)["error"] == 0
    assert bytes(m.ram) == bytes(c.ram) and (m.ram[100], m.ram[200]) == (5, 5)


def test_abort_anywhere():
    """At most one byte of cart RAM changes afterwards, where the picture would have put it, and
    the next job is right."""
    s = room(cut=True)
    ram, want = reference(s.rom.bytes(), s.ptr, b"")
    r, late = random.Random(9), 0
    for k in range(150):
        m = Model(s.rom.bytes())
        m.ram[:] = before(b"")
        assert m.run(s.ptr, abort_at=r.randrange(want["clocks"]))["clocks"] == -1
        a, w = bytes(m.ram), m.late_write()
        if k % 2:
            m.idle(3)
            b = bytes(m.ram)
            assert m.late_write() is None
            assert [(i, y) for i, (x, y) in enumerate(zip(a, b)) if x != y] in ([], [w])
            late += w is not None
            if w:
                assert ram[w[0]] == w[1]
        got = m.run(s.ptr)
        assert bytes(m.ram) == ram and m.late_write() is None
        assert all(got[f] == want[f] for f in want if f != "clocks"), k
    assert late > 5


def test_reset_keeps_the_program():
    new = [E("LI", 1, 0, 42), E("HALT")]
    m = Model(bytes(64) + gpasm.image(new))
    m.program([E("OUT", gpasm.PORTS["PLOAD"], 0, 1), E("HALT")])
    m.data[1] = 64
    assert m.run(0)["error"] == 0
    m.data[7] = 1
    m.reset()
    assert not any(m.data)
    assert m.run(0)["error"] == 0 and m.data[1] == 42


def test_writes_of_the_65816():
    """Counted while BUSY, to the clock; seen by a read that comes later."""
    e = gpasm.enc
    words = [e("MUL", 3, 3, 3), e("RAMR", 3, 1), e("HALT")]
    for writes in ([(27, 5, 1), (99, 6, 2)], [(26, 0, 7), (2, 0, 9), (27, 0, 8)], [(23, 9, 1), (24, 9, 2)]):
        m, c = Model(b"", slots="floor-2"), C.Chip(b"", program=words, slots="floor-2")
        m.program(words)
        j, got = c.run(0, writes), m.run(0, writes)
        assert (got["clocks"], got["busy_writes"]) == (j.clocks, j.busy_writes), writes
        assert m.data[3] == c.gp.data[3] and bytes(m.ram) == bytes(c.ram), writes


@pytest.mark.parametrize("slots", PATTERNS)
def test_random_cutouts(monkeypatch, slots):
    """Random slots: clocks of lines that meet the two cutout rules."""
    kept = {}
    real = C.Chip.run

    def run(self, ptr):
        kept.update(act=list(self.act), cmap=bytes(self.cmap), data=list(self.gp.data), rom=self.rom)
        return real(self, ptr)
    monkeypatch.setattr(C.Chip, "run", run)
    waits = tails = 0
    for k in range(60):
        c = test_cutout_clock.random_job(k, slots)
        m = Model(kept["rom"], slots=slots)
        m.program(test_cutout_clock.PROGRAM)
        m.act[:], m.cmap[:], m.data[:] = kept["act"], kept["cmap"], kept["data"]
        got, j = m.run(0), c.job
        assert (got["clocks"], got["status"], got["error"], got["rom_grants"], got["ram_grants"]) == \
            (j.clocks, j.status, j.error, j.rom_grants, j.ram_grants), k
        assert bytes(m.ram) == bytes(c.ram) and list(m.act) == c.act, k
        waits += j.stats["cut_waits"]
        tails += j.stats["cut_tails"]
    print(f"{slots}: 60 jobs, {waits} waits under a texel, {tails} lines that end late")
    assert waits > 20 and tails > 20


@pytest.mark.parametrize("slots", PATTERNS)
def test_cutout_piles(slots):
    waits, tails = check_piles(slots)
    print(f"{slots}: {waits} waits, {tails} tails")
    assert waits > 20 and tails > 20
    for name, rom, ptr in cutout_piles():
        ram, want = reference(rom, ptr, b"", slots=slots)
        m = Model(rom, slots=slots)
        m.ram[:] = before(b"")
        got = m.run(ptr)
        assert got.pop("broken") == 0 and got == want and bytes(m.ram) == ram, name


def edge(m, start=0):
    """Too early until ABORT_WAIT clocks after start, both counted from the last job's end."""
    assert C.ABORT_WAIT == 256
    return m.early(0) and m.early(start + 255) and not m.early(start + 256)


def edge_after_error(m):
    """Case (c) of SPEC_GP section 7: the end of the job gives no bound, the first read does."""
    late = 5_000_000
    open_ended = m.early(0) and m.early(256) and m.early(late + 256)
    m.read_status(late)
    ok = open_ended and edge(m, late)
    m.read_status(late + 100)               # only the first read counts
    return ok and edge(m, late)


def test_abort_wait_after_abort():
    s = room()
    m = Model(s.rom.bytes())
    m.run(s.ptr)
    assert not m.early(0)                   # a job without an error asks for no wait
    assert m.run(s.ptr, abort_at=100_000)["clocks"] == -1
    assert edge(m)
    m.program([E("HALT")])                  # a job in between does not shorten it
    assert m.run(0)["clocks"] == 3
    assert m.early(252) and not m.early(253)


def test_abort_wait_after_reset():
    s = room()
    m = Model(s.rom.bytes())
    m.run(s.ptr)
    m.reset()                               # of an idle chip too
    assert edge(m)


def test_abort_wait_after_any_error():
    for code in range(1, 6):
        m = Model(b"")
        m.program([E("OUT", gpasm.PORTS["ERR"], 0, code, 4), E("HALT")])
        got = m.run(0)
        assert (got["error"], got["clocks"]) == (code, 6) and edge_after_error(m), code
    m = Model(room().rom.bytes(), slots=([], []))
    assert m.run(room().ptr)["error"] == 6 and edge_after_error(m)


def test_early_writes_are_the_references():
    """The same writes and the same read of STATUS, judged by the reference."""
    words = [E("OUT", gpasm.PORTS["ERR"], 0, 3, 4), E("HALT")]
    for read in (6, 7, 300, 5000):
        clocks = [6, 7, 255, 261, 262, read + 254, read + 255, read + 256, read + 9000]
        for code_words, error in ((words, 3), ([E("LI", 1, 0, 1), E("HALT")], 0)):
            j = C.Chip(b"", program=code_words).run(0, [(c, i, 1) for i, c in enumerate(clocks)], status_read=read)
            m = Model(b"")
            m.program(code_words)
            got = m.run(0)
            assert (got["error"], got["clocks"]) == (error, 6) == (j.error, j.clocks)
            before_read = {c: m.early(c - 6) for c in clocks if c < read}
            m.read_status(read - 6)
            assert sum(before_read.get(c, m.early(c - 6)) for c in clocks) == j.early_writes, (read, error)


def test_abort_wait_after_a_timeout_that_keeps_an_earlier_error():
    """STATUS never says 6, and a byte of the chip's may still land."""
    m = Model(b"", slots=([], []))
    m.program([E("OUT", gpasm.PORTS["ERR"], 0, 3, 4), E("RAMW", 0, 1, 2), E("HALT")])
    m.data[1], m.data[2] = 100, 5
    got = m.run(0)
    assert (got["error"], got["status"], got["clocks"]) == (3, 64, 6 + PATIENCE)
    assert m.late_write() == (100, 5) and edge_after_error(m)


def dead(rom, ram):
    """The console pattern's slots for the memories that work, for the reference and for the model."""
    p = pattern("console")
    live = [p[0] if rom else [], p[1] if ram else []]
    return (*live, p[2]), [[k * p[2] + t for k in range(8) for t in x] for x in live]


@pytest.mark.parametrize("rom,ram", [(True, False), (False, True), (False, False)], ids=["no-cart-ram", "no-rom", "neither"])
@pytest.mark.parametrize("what", ["tables", "room", "list-in-cart-ram"])
def test_jobs_in_a_row_without_a_memory(what, rom, ram):
    """Each of three jobs ends with error 6, 2^21 clocks after its request was made, whether or
    not an access of the job before is still in the way. At the reference's clocks."""
    s = room()
    ptr, blob = s.ptr, b""
    if what == "tables":
        name, image, ptr, _ = next(c for c in catch() if c[0].startswith("tables"))
    else:
        image = s.rom.bytes()
    c_slots, m_slots = dead(rom, ram)
    c, m = C.Chip(image, slots=c_slots), Model(image, slots=m_slots)
    if what == "list-in-cart-ram":
        blob = image[ptr:]
        c.ram[0x1C000:0x1C000 + len(blob)] = m.ram[0x1C000:0x1C000 + len(blob)] = blob
        ptr = B.RAM_SPACE | 0x1C000
    clocks = []
    for k in range(3):
        j, got = c.run(ptr), m.run(ptr)
        assert (got["error"], got["status"], got["clocks"]) == (j.error, j.status, j.clocks) == (6, 64, j.clocks), k
        clocks.append(got["clocks"] - PATIENCE)
    print(f"{what}, ROM {rom}, cart RAM {ram}: 2^21 +", clocks)


def test_a_leftover_served_late_does_not_move_the_deadline():
    """The second job asks at 3; the first one's access is served late in that time. A slot that
    then comes in time serves it, one that ends after 3 + 2^21 does not."""
    words = [E("RAMR", 3, 1), E("HALT")]
    for slot, error in ((3 + PATIENCE - 8, 0), (3 + PATIENCE - 7, 6)):
        m = Model(b"", slots=([], []))
        m.program(words)
        assert m.run(0)["error"] == 6
        m.set_slots([], [PATIENCE - 100, slot])
        got = m.run(0)
        assert (got["error"], got["ram_grants"]) == (error, 1 - error // 6)
        assert got["clocks"] == 3 + PATIENCE + (0 if error else 3)


# A job of its own program: 64 x 16, eight opaque textured spans in the program's order.
# Slot of the active table (and submode in bit 8), its sixteen words
SPANS = [
    (30, [-985, 801, -1641, 0, 0, -1809620600, -176750165, 1275074678, -530300664, -3846789, 127, -334, 1809353, 0, 1878983, 0]),
    (16, [0, 0, -1744, 2720, 1427949, -2352, -173241599, -1090514379, 536168211, 0, 127, -686, 32054, 0, 66577, 94018]),
    (76, [-2062680961, 9502001, -2126219269, 0, 735823590, 0, 1932853588, 1375737531, -94633629, 926707, 128, -1812533771,
          -14329307, 0, -11748105, 3092]),
    (19, [0, 1757197524, 607198221, 14144196, -6951116, -192, -1918173654, -1795158638, -1286340333, 52, 1073741824, 10401773,
          14667, 0, 573255, 85394]),
    (69, [8032147, -2210, 12443635, 0, 0, 2685, 1669136371, 1912607285, 1631224164, -1717705032, 536870912, 753759138,
          1366205, -188364, 1381232, 50056]),
    (67, [2389, 0, 1074, 2857, 0, -518, 63307761, 1543504128, -576585592, 0, 536870912, 0, 11535, 0, 67480, 0]),
    (5, [518345122, 3372, -640317848, 0, -1667199, -1714203182, -400228727, -1056964352, -2132423309, 0, 536871040, -15518924,
         42227, 223813, 336600, -14735]),
    (92 | 1 << 8, [-419280250, 0, 0, 13643262, 12683653, -2397, 1534703894, 1260393013, 649363798, 2049402799, 536870784, 613,
                   -10821342, 128900, -10801209, 0]),
]


def spans_only(m):
    m.program(test_cutout_clock.PROGRAM)
    data = [0, 8 | 2 << 8 | 3 << 16, 0x10000, 16, len(SPANS), 0, 0, 0] + [s for s, _ in SPANS]
    m.data[:] = data + [0] * (512 - len(data))
    for s, words in SPANS:
        s &= 127
        m.act[16 * s:16 * s + 16] = words


EVERY = list(range(0, 3_000_000, 16))
CIRCUIT = {("tables", "no-rom"): 55, ("tables", "no-cart-ram"): 619, ("room", "no-rom"): 55, ("room", "no-cart-ram"): 147_642,
           ("spans", "no-rom"): 240, ("spans", "no-cart-ram"): 469}


@pytest.mark.parametrize("without", ["no-rom", "no-cart-ram", "neither"])
@pytest.mark.parametrize("what", ["tables", "room", "spans"])
def test_the_circuits_clocks_without_a_memory(what, without):
    """The circuit's figures, the same for the first job and every later one: the
    working memory gives a slot every 16 clocks."""
    image, ptr = bytes(0x9800), 0
    if what == "tables":
        _, image, ptr, _ = next(c for c in catch() if c[0].startswith("tables"))
    elif what == "room":
        s = room()
        image, ptr = s.rom.bytes(), s.ptr
    late = min(CIRCUIT[what, w] for w in ("no-rom", "no-cart-ram") if without in (w, "neither"))
    m = Model(image, slots=([] if without != "no-cart-ram" else EVERY, [] if without != "no-rom" else EVERY))
    ends = []
    for _ in range(3):
        if what == "spans":
            spans_only(m)
        got = m.run(ptr)
        ends.append((got["status"], got["error"], got["clocks"]))
    print(what, without, ends)
    assert ends == [(0x40, 6, PATIENCE + late)] * 3


# One line with one textured span: the texture stage asks for the ROM or, when that works, the
# frame store for cart RAM. The program asks before the line, or long after its end.
TWO = """.reg pic
.reg fb
.reg y
.reg n
.reg v
.reg one
OUT PIC, pic
OUT FBASE, fb
LI y, 0
LI one, 1
{}
OUT LBEG, y
SPAN one
OUT LEND, #0
wait: SUB n, n, #1
BNE n, #0, wait
{}
IN v, SYNC
OUT DONE, #1
HALT"""


@pytest.mark.parametrize("stage,ask", [("texture", "ROMW v, [y]"), ("texture", "RAMR v, [fb]"), ("frame-store", "RAMR v, [fb]")])
def test_a_later_request_does_not_move_the_deadline(stage, ask):
    """A pixel stage and the program wait at once, for the same memory or for one each: the job
    ends 2^21 clocks after the earlier request, whichever of the two made it."""
    def end(first, last, wait):
        m = Model(bytes(64), slots=([] if stage == "texture" else EVERY, []))
        text = TWO.format(first, last)
        if stage == "frame-store":                     # an empty line: the word kept from the last job's texel would show
            text = text.replace("SPAN one\n", "")
        m.program(gpasm.assemble(text).words)
        ends = []
        for _ in range(3):                             # the later ones behind an access left over
            m.data[:] = [0, 16 | 1 << 8, 0x8000, 0, wait] + [0] * 507
            m.act[16:32] = [0] * 10 + [0x20000000, 0, 0, 0, 8 << 16, 0]
            got = m.run(0)
            assert (got["status"], got["error"]) == (0x40, 6)
            ends.append(got["clocks"] - PATIENCE)
        assert ends[1:] == ends[:1] * 2, ends
        return ends[0]

    nothing = "ADD v, v, #0"
    pixels = end(nothing, nothing, 5000)
    late, between, first = end(nothing, ask, 5000), end(nothing, ask, 1), end(ask, nothing, 5000)
    print(f"{stage}, {ask}: the stage alone {pixels}, the program after it {late}, between the line's end and it {between}, first {first}")
    assert first < between < pixels < 5000
    assert late == pixels


def test_both_memories_stop_in_a_picture():
    """The earliest deadline ends the job: the earlier one of the two ends with one memory
    stopped. (The reference may end it later, SPEC_GP section 7: not compared.)"""
    s = room(cut=True)
    ram, want = reference(s.rom.bytes(), s.ptr, b"")
    r = random.Random(3)
    whole = list(range(0, 5_000_000, 16))
    length = Model(s.rom.bytes(), slots=(whole, whole)).run(s.ptr)["clocks"]
    for _ in range(40):
        stop = r.randrange(200_000, length - 200_000)
        cut = list(range(0, stop, 16))
        ends = []
        for slots in ((cut, whole), (whole, cut), (cut, cut)):
            m = Model(s.rom.bytes(), slots=slots)
            got = m.run(s.ptr)
            assert got["error"] == 6
            ends.append(got["clocks"])
        assert ends[2] == min(ends[:2]), stop
        m.set_slots(whole, whole)
        m.ram[:] = before(b"")
        assert m.run(s.ptr)["error"] == 0
        assert first_difference(bytes(m.ram)[0x8000:0x10000], ram[0x8000:0x10000], base=0) is None
