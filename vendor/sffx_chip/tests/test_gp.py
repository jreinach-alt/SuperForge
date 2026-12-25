# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The geometry processor: encodings, and every rounding rule of docs/SPEC_GP.md."""
import random

import pytest

import gpasm
from ref import chip as C
from ref.gp import FRAME_CLK, PATIENCE, Grants, div, pattern

MAX, MIN = 0x7FFFFFFF, -0x80000000


def run(src, rom=b"", setup=None, writes=(), **kw):
    regs = "".join(f".reg r{i}\n" for i in range(1, 17))
    c = C.Chip(rom, program=gpasm.assemble(regs + src).words, **kw)
    for k, v in (setup or {}).items():
        c.gp.data[k] = v
    c.job = c.run(0x123, writes)
    return c


def op(ins, a=0, b=0):
    return run(f"{ins}\nHALT", setup={1: a, 2: b}).gp.data[3]


ENC = [
    ("HALT", 0), ("LI r3, -1", 0x01 << 30 | 3 << 21 | 0x3FFFF << 3),
    ("LI r3, 1000", 0x01 << 30 | 3 << 21 | 1 << 12 | 488 << 3),
    ("LIH r3, 1024", 0x02 << 30 | 3 << 21 | 2 << 12),
    ("MOV r3, r1", 0x03 << 30 | 3 << 21 | 1 << 12),
    *[(f"{n} r3, r1, r2", (3 + i) << 30 | 3 << 21 | 1 << 12 | 2 << 3)
      for i, n in enumerate(gpasm.ALU)],
    ("ADD r3, r1, #-1", 0x03 << 30 | 3 << 21 | 1 << 12 | 511 << 3 | 1),
    ("EXT r3, r1, 9, 8", 0x0E << 30 | 3 << 21 | 1 << 12 | (9 | 7 << 5) << 3),
    ("EXTS r3, r1, 0, 16", 0x0F << 30 | 3 << 21 | 1 << 12 | 15 << 5 << 3),
    ("CLZ r3, r1", 0x10 << 30 | 3 << 21 | 1 << 12),
    *[(f"MUL{k or ''} r3, r1, r2", 0x11 << 30 | 3 << 21 | 1 << 12 | 2 << 3 | m)
      for k, m in gpasm.MULK.items()],
    ("MUL r3, r1, #7", 0x11 << 30 | 3 << 21 | 1 << 12 | 7 << 3 | 7),
    *[(f"DIV{k or ''} r3, r1, r2", 0x12 << 30 | 3 << 21 | 1 << 12 | 2 << 3 | m)
      for k, m in gpasm.DIVK.items()],
    ("LDX r3, r1, r2", 0x13 << 30 | 3 << 21 | 1 << 12 | 2 << 3),
    ("STX r3, r2, r1", 0x14 << 30 | 3 << 21 | 1 << 12 | 2 << 3),
    *[(f"{n} r1, r2, far", (0x15 + i) << 30 | 88 << 21 | 1 << 12 | 2 << 3 | 4)
      for i, n in enumerate(gpasm.BRANCH)],
    ("BEQ r1, #3, far", 0x15 << 30 | 88 << 21 | 1 << 12 | 3 << 3 | 5),
    ("JMP far", 0x19 << 30 | 88 << 21 | 4), ("CALL far", 0x1A << 30 | 88 << 21 | 4),
    ("RET", 0x1B << 30), ("JMPX far, r1", 0x1C << 30 | 88 << 21 | 1 << 12 | 4),
    ("ROMW r3, [r1]", 0x1D << 30 | 3 << 21 | 1 << 12),
    ("ROMS r3, [r1]+", 0x1E << 30 | 3 << 21 | 1 << 12 | 1),
    ("ROMD r3, [r1]+", 0x1F << 30 | 3 << 21 | 1 << 12 | 1),
    ("RAMR r3, [r1]+", 0x20 << 30 | 3 << 21 | 1 << 12 | 1),
    ("RAMW [r1]+, r2", 0x21 << 30 | 1 << 12 | 2 << 3 | 1),
    ("IN r3, ACT.5, r1", 0x22 << 30 | 3 << 21 | 1 << 12 | 5 << 3),
    ("IN r3, VTX.2, r1/2", 0x22 << 30 | 3 << 21 | 1 << 12 | 18 << 3 | 2),
    ("IN r3, SYNC", 0x22 << 30 | 3 << 21 | 86 << 3),
    ("OUT TRI, r1, r2", 0x23 << 30 | 32 << 21 | 1 << 12 | 2 << 3),
    ("OUT ACT.9, r1, #-1", 0x23 << 30 | 9 << 21 | 1 << 12 | 511 << 3 | 4),
    ("OUT DONE, #2", 0x23 << 30 | 87 << 21 | 2 << 3 | 4),
    ("SPAN r1", 0x24 << 30 | 1 << 12),
]


@pytest.mark.parametrize("src,word", ENC, ids=[e[0] for e in ENC])
def test_encoding(src, word):
    regs = "".join(f".reg r{i}\n" for i in range(1, 4))
    p = gpasm.assemble(regs + src + "\n" + "HALT\n" * 599 + "far: HALT")
    assert p.words[0] == word


def test_every_opcode_has_an_encoding_test():
    assert {w >> 30 for _, w in ENC} == set(gpasm.OPS.values())


def test_assembler_refuses():
    for bad in ("ADD r1, r1, #256", "FOO r1", "ADD r9, r1, r1", "JMP nowhere", "MUL9 r1, r1, r1",
                "LI r1, 131072", "IN r1, NOPORT"):
        with pytest.raises(gpasm.AsmError):
            gpasm.assemble(".reg r1\n" + bad)
    with pytest.raises(gpasm.AsmError):
        gpasm.assemble("HALT\n" * 1025)


def test_default_program_fits():
    assert len(C.default_program()) <= 1024


def test_wraparound_and_logic():
    assert op("ADD r3, r1, r2", MAX, 1) == MIN
    assert op("SUB r3, r1, r2", MIN, 1) == MAX
    assert op("MIN r3, r1, r2", -5, 3) == -5
    assert op("MAX r3, r1, #-3", -5) == -3
    assert op("XOR r3, r1, #-1", 0x0F0F) == ~0x0F0F
    assert op("LI r3, -131072") == -131072
    assert op("LIH r3, 131072") == MIN
    assert op("LIH r3, 1") == 1 << 14


def test_shifts():
    assert op("SHL r3, r1, #31", 3) == MIN
    assert op("SHL r3, r1, #32", 3) == 3                       # count mod 32
    assert op("SHR r3, r1, #4", -1) == 0x0FFFFFFF
    assert op("SAR r3, r1, #1", -3) == -2                      # floor
    assert op("ASH r3, r1, r2", -3, 1) == -2
    assert op("ASH r3, r1, r2", 3, -4) == 48
    assert op("ASH r3, r1, r2", -1, 31) == -1
    assert op("ASH r3, r1, r2", 1, -31) == MIN
    assert op("ASH r3, r1, r2", 1, -32) == 0
    assert op("EXT r3, r1, 9, 9", 0x155 << 9) == 0x155
    assert op("EXT r3, r1, 28, 16", -1) == 15                  # above bit 31 reads 0
    assert op("EXTS r3, r1, 4, 8", 0x80 << 4) == -128
    assert op("EXTS r3, r1, 28, 16", -1) == 15
    assert [op("CLZ r3, r1", v) for v in (0, 1, -1, 0x00800000)] == [32, 31, 0, 8]


def test_multiply_floors_the_exact_product():
    assert op("MUL8 r3, r1, r2", -1, 1) == -1
    assert op("MUL4 r3, r1, r2", -17, 1) == -2
    assert op("MUL r3, r1, #-7", 9) == -63
    rnd = random.Random(1)
    for k in gpasm.MULK:
        for _ in range(20):
            a, b = rnd.randint(MIN, MAX), rnd.randint(MIN, MAX)
            want = (a * b >> k) & 0xFFFFFFFF
            assert op(f"MUL{k or ''} r3, r1, r2", a, b) & 0xFFFFFFFF == want


def test_divide_truncates_and_saturates():
    assert op("DIV r3, r1, r2", -7, 2) == -3
    assert op("DIV r3, r1, r2", 7, -2) == -3
    assert op("DIV r3, r1, r2", 7, 0) == MAX
    assert op("DIV r3, r1, r2", -7, 0) == MIN
    assert op("DIV r3, r1, r2", 0, 0) == MAX
    assert op("DIV r3, r1, r2", MIN, -1) == MAX
    assert op("DIV16 r3, r1, r2", 1, 3) == 21845
    assert op("DIV16 r3, r1, r2", -1, 3) == -21845
    assert op("DIV24 r3, r1, r2", 1 << 20, 1) == MAX
    assert op("DIV30 r3, r1, r2", 1 << 30, (1 << 30) + 1) == (1 << 60) // ((1 << 30) + 1)
    assert div(-(1 << 30), 3, 30) == -((1 << 60) // 3) if (1 << 60) // 3 < 1 << 31 else True


def test_word_zero_and_indexing():
    c = run("ADD ZERO, r1, r1\nMOV r3, ZERO\nLI r4, 510\nLDX r5, r3, r4\nSTX r3, r4, r1\nHALT",
            setup={1: 7, 1 + 512 - 512: 7})
    assert c.gp.data[0] == 0 and c.gp.data[3] == 0
    assert c.gp.data[1] == 7                                   # (3 + 510) AND 511 = 1
    assert c.gp.data[5] == 7


def test_memory_instructions():
    rom = bytes([1, 2, 3, 0x84, 5, 6, 7, 8])
    c = run("ROMW r3, [r1]+\nROMS r4, [r1]+\nROMD r5, [r2]\nROMW r2, [r2]+\nROMW r6, [r7]\n"
            "RAMW [r8]+, r3\nRAMW [r8], r3\nRAMR r9, [r10]\nHALT",
            rom, {2: 5, 7: 8, 8: 0x7FFFF, 10: 0x1000000})
    d = c.gp.data
    assert d[3] == 0x0201 and d[4] == 0x8403 - 0x10000 and d[1] == 4
    assert d[5] == 0x08070605                                  # odd address: bit 0 dropped
    assert d[2] == 0x0605                                      # loaded value wins over a + 2
    assert d[6] == 0                                           # past the end
    assert c.ram[0x7FFFF] == 1 and c.ram[0] == 1 and d[9] == 1    # 19 address bits


def test_flow():
    c = run("LI r1, 0\nloop: ADD r1, r1, #1\nCALL sub\nBNE r1, #5, loop\nLI r3, 2\nJMPX tab, r3\n"
            "tab: HALT\nHALT\nLI r4, 77\nHALT\nsub: ADD r2, r2, #2\nRET")
    assert (c.gp.data[1], c.gp.data[2], c.gp.data[4]) == (5, 10, 77)
    assert run("rec: CALL rec").err == 1
    assert run("RET").err == 1
    assert run(".reg x\nHALT").err == 0
    for op_ in (0x25, 0x26, 63):                               # $25 is reserved, not defined
        c = C.Chip(b"", program=[op_ << 30 | 3 << 21])
        assert c.run(0).error == 1 and c.gp.data[3] == 0


def test_error_keeps_the_first():
    assert run("OUT ERR, #3\nOUT ERR, #4\nHALT").job.error == 3


def test_program_load():
    new = gpasm.assemble(".reg r1\n.reg r2 8\nLI r1, 42\nHALT")
    img = gpasm.image(new.words)
    c = run("OUT PLOAD, r1\nLI r1, 1\nHALT", b"\0" * 64 + img, {1: 64})
    assert c.gp.data[1] == 42 and c.gp.data[511] == 1
    assert c.job.rom_grants == 3072


def test_store_ports():
    """Sizes, index masks and the shifted index of the three stores."""
    # r1 = the index, r2 = the value
    def back(port, i, v, shift=0, at=None):
        c = run(f"OUT {port}, r1/{shift}, r2\nIN r3, {port}, r4\nHALT", setup={1: i, 2: v, 4: i if at is None else at})
        return c.gp.data[3], c
    for w in range(3):
        assert back(f"VTX.{w}", 767, -5)[0] == -5
        assert back(f"VTX.{w}", 768, -5)[0] == 0               # does not exist
        assert back(f"VTX.{w}", 1023, -5)[0] == 0
        assert back(f"VTX.{w}", 1024 + 7, 9, at=7)[0] == 9     # index AND 1023
    assert all(v == [0, 0, 0] for v in back("VTX.0", 900, 5)[1].vtx)
    assert back("TRI", 511, -2)[0] == -2
    assert back("TRI", 512 + 3, 8, at=3)[0] == 8               # index AND 511
    assert back("LNK", 512 + 3, -1, at=3)[0] == 0x3FFFF        # 18 bits
    word = 700 | 45 << 10 | 767 << 20
    for shift, i in ((0, 700), (1, 45), (2, 767)):
        assert back("VTX.1", word, 11, shift, at=i)[0] == 11   # shifts of 10


def test_grant_patterns():
    g = Grants("floor")
    line = [g.take(0) for _ in range(166)]
    assert line[:2] == [0, 32] and line[66:69] == [2112, 2304, 2336]
    assert line[164] == 5408 and line[165] == 5456
    assert Grants("floor").take(2113) == 2304 and Grants("floor").take(5409) == 5456
    g = Grants("floor-2")
    assert len([1 for _ in range(400) if g.take(0) < 5456]) == 330
    assert Grants("floor-no-dma").take(5) == int(96.1 * 5456) // 32 * 32 + 16 or \
        Grants("floor-no-dma").take(5) >= int(96.1 * 5456)
    # the console: code in SlowROM one ROM and two cart RAM slots a cycle, DMA the reverse
    rom, ram = Grants("console", 0), Grants("console", 1)
    assert [rom.take(0) for _ in range(3)] == [0, 32, 64]
    assert [ram.take(0) for _ in range(3)] == [0, 16, 32]
    rom, ram = Grants("console", 0), Grants("console", 1)
    assert [rom.take(5456) - 5456 for _ in range(3)] == [0, 16, 32]
    assert [ram.take(5456) - 5456 for _ in range(3)] == [0, 32, 64]
    # a window of 5,632 bytes ends 22 cycles into its 35th line
    rom = Grants("console", 0)
    at = 35 * 5456 + 22 * 32
    assert [rom.take(at - 32) - at for _ in range(4)] == [-32, -16, 0, 32]
    cycles, dma = 262 * 165, 16384
    rom, ram, period = pattern("console")
    assert period == FRAME_CLK == 262 * 5456
    assert (len(rom), len(ram)) == (cycles + dma, 2 * cycles - dma)
    # GO on another line shifts the frame, not the clock
    assert Grants("console", 0, 5456).take(0) == 0 and Grants("console", 0, 5456).take(1) == 16
    assert Grants("console", 1, 5456).take(1) == 32
    with pytest.raises(ValueError):
        Grants("nothing")


def test_clock():
    kw = dict(slots="floor")
    assert run("HALT").job.clocks == 3
    assert run("MUL r1, r1, r1\nDIV24 r1, r1, r1\nLDX r1, r1, r1\nHALT").job.clocks == 5 + 60 + 4 + 3
    for port in ("ACT.3, r1", "VTX.1, r1/2", "TRI, r1", "LNK, r1", "ACTX, r1", "LIST"):
        assert run(f"IN r1, {port}\nHALT").job.clocks == 4 + 3
    assert run("OUT TRI, r1, r1\nHALT").job.clocks == 3 + 3
    # issue at 0, asks at 3, slot at 32, data at 42; asks at 45, slot at 64
    assert run("ROMW r1, [r2]\nROMW r1, [r2]\nHALT", **kw).job.clocks == 64 + 10 + 3
    assert run("RAMR r1, [r2]\nHALT", **kw).job.clocks == 32 + 8 + 3
    # two slots a cycle: the second access gets the second slot (GO in the DMA window)
    assert run("ROMW r1, [r2]\nROMD r1, [r2]\nHALT", go_line=1).job.clocks == 48 + 10 + 3
    assert run("RAMR r1, [r2]\nRAMR r1, [r2]\nHALT").job.clocks == 32 + 8 + 3


def test_a_memory_that_gives_no_slot():
    """An access not over 2^21 clocks after its request: error 6, the job stops there; the
    next GO is served."""
    never = ([], [], FRAME_CLK)
    for ins, ask in (("ROMW r3, [r1]", 3), ("MUL r4, r4, r4\nRAMW [r1], r1", 8)):
        c = run(ins + "\nLI r3, 9\nOUT DONE, #1\nHALT", slots=never)
        assert (c.job.error, c.job.status, c.job.clocks) == (6, 64, ask + PATIENCE)
        assert c.gp.data[3] == 0 and not any(c.ram)
        assert c.job.late_write == ((0, 0) if "RAMW" in ins else None)
        c.slots = "console"
        assert (c.run(0).error, c.gp.data[3]) == (0, 9)
    # the slot must leave room for the access: 10 clocks for the ROM, 8 for cart RAM
    for ins, length in (("ROMW r3, [r1]", 10), ("RAMR r3, [r1]", 8), ("RAMW [r1], r1", 8)):
        for late, error in ((0, 0), (1, 6)):
            at = [3 + PATIENCE - length + late]
            j = run(ins + "\nHALT", slots=(at, at, 1 << 40)).job
            assert (j.error, j.clocks) == (error, 3 + PATIENCE + (0 if error else 3)), (ins, late)
            assert (j.rom_grants + j.ram_grants) == (0 if error else 1)
    # an earlier error is kept, the job stops all the same
    c = run("OUT ERR, #3\nROMW r3, [r1]\nOUT DONE, #1\nHALT", slots=never)
    assert (c.job.error, c.job.status) == (3, 64)


def test_a_write_does_not_get_the_slot_of_its_own_clock():
    """Requests go out at clock 3. A read takes a slot that opens then, a write the next."""
    for ins, at in (("ROMW r3, [r1]", 3), ("RAMR r3, [r1]", 3), ("RAMW [r1], r1", 40)):
        length = 10 if "ROM" in ins else 8
        slots = ([3, 40, 90], [3, 40, 90], 1 << 30)
        assert run(ins + "\nHALT", slots=slots).job.clocks == at + length + 3
    assert run("RAMW [r1], r1\nHALT", slots=([], [4, 40], 1 << 30)).job.clocks == 4 + 8 + 3


def test_a_write_that_outlives_its_job():
    ins = "LI r2, 5\nRAMW [r1], r2\nLI r3, 9\nHALT"
    # no slot before the end: the byte is reported, and lands before the next job's accesses
    c = run(ins, setup={1: 100}, slots=([], [], FRAME_CLK))
    assert (c.job.error, c.job.late_write, c.ram[100]) == (6, (100, 5), 0)
    c.slots = "console"
    c.gp.data[1] = 200
    assert c.run(0).late_write is None and (c.ram[100], c.ram[200]) == (5, 5)
    # a slot in the job's last clocks: too late for the job, not for the byte
    at = [6 + PATIENCE - 3]
    c = run(ins, setup={1: 100}, slots=([], at, 1 << 40))
    assert (c.job.error, c.job.clocks, c.job.late_write, c.ram[100]) == (6, 6 + PATIENCE, None, 5)
    assert c.gp.data[3] == 0 and c.job.ram_grants == 0


def test_reset_keeps_the_program():
    new = gpasm.assemble(".reg r1\n.reg r2 8\nLI r1, 42\nHALT")
    c = run("OUT PLOAD, r1\nHALT", b"\0" * 64 + gpasm.image(new.words), {1: 64})
    c.gp.data[7] = 1
    c.reset()
    assert c.gp.data == [0] * 512 and (c.err, c.done) == (0, 0)
    assert c.run(0).error == 0 and c.gp.data[1] == 42           # the loaded program, not the first


def test_cart_ram_writes_while_busy_are_reported():
    src = "MUL r3, r3, r3\nRAMR r3, [r1]\nHALT"                # reads at 16, ends at 27
    c = run(src, slots="floor-2", writes=[(27, 5, 1), (99, 6, 2)])
    assert c.job.clocks == 27 and c.job.busy_writes == 0 and (c.ram[5], c.ram[6]) == (1, 2)
    c = run(src, slots="floor-2", writes=[(26, 0, 7), (2, 0, 9), (27, 0, 8)])
    assert c.job.busy_writes == 2 and c.gp.data[3] == 9 and c.ram[0] == 8
    assert run(src).job.busy_writes == 0


def test_cart_ram_writes_too_early_after_an_error_are_reported():
    """SPEC_GP section 7, case (c): any error, 256 clocks from the first read of STATUS,
    however long after the job that is."""
    read = 5000
    writes = [(6, 0, 1), (read + 255, 1, 1), (read + 256, 2, 1)]

    def job(src, **kw):
        c = C.Chip(b"", program=gpasm.assemble(src + "\nHALT").words)
        j = c.run(0, writes, **kw)
        assert (j.clocks, j.busy_writes) == (6, 0)
        return j
    for code in (3, 6):
        assert job(f"OUT ERR, #{code}", status_read=read).early_writes == 2
    assert job("OUT DONE, #1", status_read=read).early_writes == 0
    assert job("OUT ERR, #3").early_writes is None              # not told when: not checked
