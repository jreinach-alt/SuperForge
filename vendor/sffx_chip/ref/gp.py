# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The geometry processor and its clock (docs/SPEC_GP.md). The contract, in plain Python."""
from __future__ import annotations

from bisect import bisect_left

PROG_WORDS = 1024
LINE_CLK = 5456                    # chip clocks in a console scanline
FRAME_LINES = 262
FRAME_CLK = LINE_CLK * FRAME_LINES
# the start of each console bus cycle in a line: 165 cycles of 32 clocks around the refresh pause
CYCLES = (*range(0, 2144, 32), *range(2304, 5440, 32))
ROM_CLK, RAM_CLK = 10, 8
PATIENCE = 1 << 21                 # an access not over this long after its request: error 6


class Broken(Exception):
    """The program broke a rule of SPEC_GP section 5."""


class Stalled(Exception):
    """An access is not over PATIENCE clocks after its request; .t is when the chip gives
    up, .slot the slot it was still to get (None: none ever)."""

    def __init__(self, t: int, slot=None):
        super().__init__(t)
        self.t, self.slot = t, slot


def s32(v: int) -> int:
    return ((v + 0x80000000) & 0xFFFFFFFF) - 0x80000000


# ---- memory slots (SPEC_GP section 8) ----------------------------------------
# slots a console bus cycle by what the console does: (ROM, cart RAM)
CODE_ROM, CODE_WRAM, DMA_RAM = (1, 2), (2, 2), (2, 1)
# the mode-A upload: DMA from cart RAM, (first line, bytes); a byte is a bus cycle
WINDOWS = ((1, 5632), (185, 5632), (226, 5120))
PATTERNS = ("console", "console-wram", "floor", "floor-2", "floor-no-dma")
_made = {}


def pattern(name: str):
    """-> (ROM slot times, cart RAM slot times, period), times in one period, ascending."""
    if name in _made:
        return _made[name]
    if name not in PATTERNS:
        raise ValueError(f"no slot pattern '{name}': {PATTERNS}")
    out = ([], [])
    for line in range(FRAME_LINES):
        for k, c in enumerate(CYCLES):
            t = line * LINE_CLK + c
            if name == "floor":
                n = (1, 1)
            elif name == "floor-2":
                n = (2, 2)
            elif name == "floor-no-dma":
                n = (0, 0) if t < int(96.1 * LINE_CLK) else (1, 1)
            elif any(0 <= (line - first) * len(CYCLES) + k < size for first, size in WINDOWS):
                n = DMA_RAM
            else:
                n = CODE_ROM if name == "console" else CODE_WRAM
            for mem in (0, 1):
                out[mem].extend(t + 16 * i for i in range(n[mem]))
    _made[name] = (*out, FRAME_CLK)
    return _made[name]


class Grants:
    """One memory's slots during a job. slots: a pattern's name, or (ROM times, cart RAM
    times, period) for a recorded or made-up one. mem: 0 ROM, 1 cart RAM. go: the clock
    within the period at which the job starts."""

    def __init__(self, slots="console", mem: int = 0, go: int = 0):
        p = pattern(slots) if isinstance(slots, str) else slots
        self.times, self.period, self.go = p[mem], p[2], go
        self.length = RAM_CLK if mem else ROM_CLK
        self.last = -1
        self.used = 0

    def take(self, t: int, write: bool = False) -> int:
        """The time of the slot that a request made at t gets; it is now used. A read takes
        a slot that opens in the clock of its request, a write only a later one: the shell
        starts a write from the request it latched the clock before."""
        asked = t
        t += write
        if t <= self.last:
            t = self.last + 1
        if not self.times:
            raise Stalled(asked + PATIENCE)
        n, o = divmod(t + self.go, self.period)
        i = bisect_left(self.times, o)
        if i == len(self.times):
            n, i = n + 1, 0
        g = n * self.period + self.times[i] - self.go
        if g + self.length > asked + PATIENCE:
            raise Stalled(asked + PATIENCE, g)
        self.last = g
        self.used += 1
        return g


MULK = (0, 4, 8, 14, 16, 24)
DIVK = (0, 16, 24, 30)
DIVT = (36, 52, 60, 66)


def div(a: int, b: int, k: int) -> int:
    if b == 0:
        return 0x7FFFFFFF if a >= 0 else -0x80000000
    n = abs(a) << k
    q = n // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return max(-0x80000000, min(0x7FFFFFFF, q))


def decode(w: int):
    op, d, a, b, m = w >> 30 & 63, w >> 21 & 511, w >> 12 & 511, w >> 3 & 511, w & 7
    simm = b - 512 if b & 256 else b
    return op, d, a, b, m, simm, d | (m & 4) << 7


class GP:
    """bus: the rest of the chip (ref/chip.py): rom, ram, port_in, port_out, span."""

    def __init__(self, program: list[int], bus):
        self.load(program)
        self.bus = bus
        self.data = [0] * 512
        self.t = 0
        self.reset_profile()

    def load(self, program):
        words = list(program) + [0] * (PROG_WORDS - len(program))
        self.prog = [decode(w) for w in words]

    def reset_profile(self):
        self.count = [0] * PROG_WORDS          # executions and clocks by address
        self.clocks = [0] * PROG_WORDS

    def run(self, max_instr: int = 50_000_000):
        """From pc 0 to HALT, or until a memory gives no slot; self.t is the clock."""
        try:
            self._run(max_instr)
        except Stalled as e:
            self.bus.error(6)
            self.t = e.t
            self.bus.outlive(e.slot)

    def _run(self, max_instr: int):
        D, bus, count, clocks = self.data, self.bus, self.count, self.clocks
        D[0] = 0
        D[511] = 0
        pc, stack, t = 0, [], self.t
        prog = self.prog
        for _ in range(max_instr):
            op, d, a, b, m, simm, target = prog[pc]
            at, t0 = pc, t
            count[pc] += 1
            pc = (pc + 1) & 1023
            t += 3
            A = D[a]
            if 0x03 <= op <= 0x0D:
                B = simm if m & 1 else D[b]
                if op == 0x03: v = A + B
                elif op == 0x04: v = A - B
                elif op == 0x05: v = A & B
                elif op == 0x06: v = A | B
                elif op == 0x07: v = A ^ B
                elif op == 0x08: v = A if A < B else B
                elif op == 0x09: v = A if A > B else B
                elif op == 0x0A: v = A << (B & 31)
                elif op == 0x0B: v = (A & 0xFFFFFFFF) >> (B & 31)
                elif op == 0x0C: v = A >> (B & 31)
                else:
                    n = B & 63
                    v = A << (64 - n) if n & 32 else A >> n
                if d:
                    D[d] = ((v + 0x80000000) & 0xFFFFFFFF) - 0x80000000
            elif op == 0x11:
                t += 2
                if m == 7: v = A * simm
                elif m == 6:
                    bus.error(1)
                    break
                else: v = (A * D[b]) >> MULK[m]
                if d:
                    D[d] = ((v + 0x80000000) & 0xFFFFFFFF) - 0x80000000
            elif 0x15 <= op <= 0x18:
                B = simm if m & 1 else D[b]
                if (A == B if op == 0x15 else A != B if op == 0x16 else
                        A < B if op == 0x17 else A >= B):
                    pc = target
            elif op == 0x22:
                self.t = t + 1
                v = bus.port_in(b, (A & 0xFFFFFFFF) >> (10 * (m & 3)))
                t = self.t
                if d:
                    D[d] = s32(v)
            elif op == 0x23:
                self.t = t
                bus.port_out(d, (A & 0xFFFFFFFF) >> (10 * (m & 3)), simm if m & 4 else D[b])
                t = self.t
                if bus.reload is not None:
                    self.load(bus.reload)
                    prog, bus.reload = self.prog, None
                    pc, stack = 0, []
                    D[511] = 1
            elif op == 0x24:
                self.t = t + 11
                bus.span(A)
                t = self.t
            elif op == 0x13:
                t += 1
                if d:
                    D[d] = D[(a + D[b]) & 511]
            elif op == 0x14:
                t += 1
                i = (d + D[b]) & 511
                if i:
                    D[i] = A
            elif op == 0x0E or op == 0x0F:
                ln = (b >> 5) + 1
                v = (A & 0xFFFFFFFF) >> (b & 31) & ((1 << ln) - 1)
                if op == 0x0F and v >> (ln - 1):
                    v -= 1 << ln
                if d:
                    D[d] = v
            elif op == 0x01:
                v = a << 9 | b
                if d:
                    D[d] = v - 0x40000 if v & 0x20000 else v
            elif op == 0x02:
                if d:
                    D[d] = s32((a << 9 | b) << 14)
            elif op == 0x10:
                if d:
                    D[d] = 32 - (A & 0xFFFFFFFF).bit_length()
            elif op == 0x12:
                t += DIVT[m & 3] - 3
                if d:
                    D[d] = div(A, D[b], DIVK[m & 3])
            elif op == 0x19:
                pc = target
            elif op == 0x1A:
                if len(stack) == 8:
                    bus.error(1)
                    break
                stack.append(pc)
                pc = target
            elif op == 0x1B:
                if not stack:
                    bus.error(1)
                    break
                pc = stack.pop()
            elif op == 0x1C:
                pc = (target + A) & 1023
            elif 0x1D <= op <= 0x1F:
                v = bus.rom16(A & 0xFFFFFE)
                t = bus.rom_grants.take(t) + ROM_CLK
                step = 2
                if op == 0x1E and v & 0x8000:
                    v -= 0x10000
                elif op == 0x1F:
                    v |= bus.rom16((A & 0xFFFFFE) + 2) << 16
                    t = bus.rom_grants.take(t) + ROM_CLK
                    step = 4
                if m & 1 and a:
                    D[a] = s32(A + step)
                if d:
                    D[d] = s32(v)
            elif op == 0x20:
                t = bus.ram_grants.take(t)
                v = bus.ram_read(A & 0x7FFFF, t)
                t += RAM_CLK
                if m & 1 and a:
                    D[a] = s32(A + 1)
                if d:
                    D[d] = v
            elif op == 0x21:
                bus.asked = A & 0x7FFFF, D[b] & 255
                t = bus.ram_grants.take(t, True)
                bus.ram_write(*bus.asked, t)
                bus.asked = None
                t += RAM_CLK
                if m & 1 and a:
                    D[a] = s32(A + 1)
            elif op == 0x00:
                clocks[at] += t - t0
                break
            else:
                bus.error(1)
                break
            clocks[at] += t - t0
        else:
            raise Broken("the program does not end")
        self.t = t
