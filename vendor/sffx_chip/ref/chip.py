# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The chip: stores, span engine, resolve, output, and their clock (docs/SPEC_PIXEL.md).

    chip = Chip(rom)                       # the default GP program
    job = chip.run(list_pointer)           # job.status, job.error, job.perf ...
    chip.ram                               # 512 KB of cart RAM
"""
from __future__ import annotations

import struct
from pathlib import Path

from .gp import GP, Broken, Grants, LINE_CLK, RAM_CLK, ROM_CLK, s32

M32 = 0xFFFFFFFF
BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
VERTICES = 768
CUT_BASE, CUT_MAX = 384, 32
ADDR_CLK, RUN_CLK, SPAN_CLK, QUEUE = 16, 14, 3, 4
TAIL_CLK = 20                                  # last texel of a cutout line to its first byte
CHIP_HZ = 8_000_000 * 161 / 15
# Chip clocks the 65816 waits before it writes cart RAM after it wrote ABORT or RESET, or after
# it first read a STATUS that reports an error, whatever the code (SPEC_GP section 7).
ABORT_WAIT = 256
ROOT = Path(__file__).resolve().parent.parent
_default = None


def default_program() -> list[int]:
    global _default
    if _default is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("gpasm", ROOT / "tools" / "gpasm.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _default = mod.assemble((ROOT / "gp" / "default.gp").read_text())
    return _default.words


class Job:
    """What one GO did."""


class Chip:
    def __init__(self, rom: bytes, program=None, slots="console", go_line: int = 0):
        """slots: the memory slot pattern (ref/gp.py); go_line: the console line of GO."""
        self.rom = rom
        self.ram = bytearray(512 * 1024)
        self.act = [0] * 2048
        self.vtx = [[0, 0, 0] for _ in range(VERTICES)]
        self.tri = [0] * 512
        self.lnk = [0] * 512
        self.cmap = bytearray(4096)
        self.slots, self.go_line = slots, go_line
        self.reload = None
        self.gp = GP(program or default_program(), self)
        self.cache = -1                        # texel word cache: ROM word address
        self.err = self.done = 0
        self.asked = self.late = None          # a cart RAM write: asked for; outliving its job
        self.trace = None                      # a dict: (x, y) -> (base, si, ti, D, light)

    def reset(self):
        """The RESET bit: data and status are cleared, the loaded program stays. Only a new
        Chip (power-on) has the default program again."""
        self.gp.data = [0] * 512
        self.err = self.done = 0

    # ---- a job ----------------------------------------------------------
    def run(self, list_ptr: int, cpu_writes=(), status_read: int | None = None) -> Job:
        """cpu_writes: (clock since GO, cart RAM offset, byte), what the 65816 writes to
        cart RAM. Writing while BUSY breaks a rule (SPEC_GP section 5): job.busy_writes
        counts those, and what the picture then holds is not specified. status_read:
        the clock at which the 65816 first read STATUS after the job. After an error
        job.early_writes counts the writes made since the job stopped and less than
        ABORT_WAIT after that read (section 7; None when status_read is not given: not
        checked). The counts change nothing else."""
        self.cpu = sorted(cpu_writes, key=lambda w: w[0])
        self.cpu_at = 0
        if self.late:                          # lands before anything the new job asks for
            self.ram[self.late[0]] = self.late[1]
        self.asked = self.late = None
        self.list_ptr = list_ptr
        self.err = 0
        self.done = 0
        self.perf = {}
        go = self.go_line * LINE_CLK
        self.rom_grants = Grants(self.slots, 0, go)
        self.ram_grants = Grants(self.slots, 1, go)
        self.rendering = False
        self.st = dict(spans=0, span_pixels=0, covered=0, textured=0, fetches=0, cut_spans=0,
                       cut_pixels=0, cut_waits=0, cut_tails=0, runs=0, scene_clk=0, render_clk=0, resolve_busy=0,
                       gp_wait=0, max_line_active=0)
        self.gp.t = 0
        self.gp.reset_profile()
        self.gp.run()
        self.rendering = False
        self._cpu(self.gp.t - 1)
        j = Job()
        j.busy_writes = self.cpu_at
        j.late_write = self.late               # (offset, byte) that has still to land, or None
        self._cpu(1 << 62)
        j.error, j.status = self.err, self.done << 1 | (64 if self.err else 0)
        j.clocks = self.gp.t
        j.early_writes = None if status_read is None else 0
        if self.err and status_read is not None:
            j.early_writes = sum(j.clocks <= w[0] < status_read + ABORT_WAIT for w in self.cpu)
        j.ms = j.clocks / CHIP_HZ * 1000
        j.perf, j.stats = self.perf, self.st
        j.rom_grants, j.ram_grants = self.rom_grants.used, self.ram_grants.used
        return j

    def error(self, code: int):
        if not self.err:
            self.err = code & 15

    # ---- memories -------------------------------------------------------
    def rom16(self, a: int) -> int:
        if self.rendering:
            raise Broken("ROM read by the GP while rendering")
        r = self.rom
        return r[a] | r[a + 1] << 8 if a + 1 < len(r) else (r[a] if a < len(r) else 0)

    def ram_read(self, a: int, t: int) -> int:
        if self.rendering:
            raise Broken("cart RAM read by the GP while rendering")
        self._cpu(t)
        return self.ram[a]

    def ram_write(self, a: int, v: int, t: int):
        if self.rendering:
            raise Broken("cart RAM write by the GP while rendering")
        self._cpu(t)
        self.ram[a] = v

    def outlive(self, slot):
        """Error 6 ended the job while the write self.asked waited. The shell cannot be told to
        drop it: it lands with its slot, before the job's end or after it."""
        if self.asked and slot is not None and slot < self.gp.t:
            self._cpu(slot)
            self.ram[self.asked[0]] = self.asked[1]
        else:
            self.late = self.asked

    def _cpu(self, t: int):
        """The 65816's cart RAM writes up to clock t."""
        while self.cpu_at < len(self.cpu) and self.cpu[self.cpu_at][0] <= t:
            _, a, v = self.cpu[self.cpu_at]
            self.ram[a & 0x7FFFF] = v & 255
            self.cpu_at += 1

    # ---- ports ----------------------------------------------------------
    def port_in(self, port: int, i: int) -> int:
        sp, w = port >> 4, port & 15
        if sp == 0:
            return self.act[(i & 127) << 4 | w]
        if sp == 1 and w < 3:
            return self.vtx[i & 1023][w] if i & 1023 < VERTICES else 0
        if sp == 2:
            return self.tri[i & 511]
        if sp == 3:
            return self.lnk[i & 511]
        if sp == 6:
            return self.act[i & 2047]
        if port == 81:
            return self.list_ptr
        if port == 86:
            self._wait(self.t_store)
            self.st["render_clk"] = self.gp.t - self.st["scene_clk"]
            self.rendering = False
        return 0

    def port_out(self, port: int, i: int, v: int):
        sp, w = port >> 4, port & 15
        if sp == 0:
            self._act_write((i & 127) << 4 | w, v)
        elif sp == 6:
            self._act_write(i & 2047, v)
        elif sp == 1:
            if w < 3 and i & 1023 < VERTICES:
                self.vtx[i & 1023][w] = v
        elif sp == 2:
            self.tri[i & 511] = v
        elif sp == 3:
            self.lnk[i & 511] = v & 0x3FFFF
        elif sp == 4:
            self.cmap[i & 4095] = v & 255
        elif sp == 5:
            if w == 0:
                self.error(v & 15)
            elif w == 2:
                self._lbeg(v)
            elif w == 3:
                self._lend()
            elif w == 4:
                self.W, self.H, self.layout = (v & 63) * 8, (v >> 8 & 63) * 8, v >> 16 & 3
            elif w == 5:
                self.fbase = v & 0x7FFFF
            elif w == 7:
                self.done |= v & 3
            elif 8 <= w <= 11:
                self.perf[("submitted", "kept", "dropped", "peak_active")[w - 8]] = v
            elif w == 12:
                p, r = v & 0xFFFFFF, []
                for k in range(1024):
                    w0, w1, w2 = (self.rom16(p + 6 * k + 2 * j) for j in range(3))
                    r.append(w0 | w1 << 16 | (w2 & 15) << 32)
                for _ in range(3072):
                    self.gp.t = self.rom_grants.take(self.gp.t) + ROM_CLK
                self.reload = r

    def _act_write(self, a: int, v: int):
        if self.rendering and (a & 15) <= 9 and self.last_use[a >> 4] > self.y - 2:
            raise Broken(f"slot {a >> 4} rewritten on line {self.y}, in use on "
                         f"line {self.last_use[a >> 4]}")
        self.act[a] = v

    def _wait(self, t: int):
        if t > self.gp.t:
            self.st["gp_wait"] += t - self.gp.t
            self.gp.t = t

    # ---- lines ----------------------------------------------------------
    def _lbeg(self, y: int):
        if y == 0:
            self.st["scene_clk"] = self.gp.t
            self.rendering = True
            self.last_use = [-9] * 128
            self.t_res = [0, 0]                # line y-2, y-1 resolved
            self.t_sto = [0, 0]                # stored
            self.t_store = 0
            self.t_span = self.gp.t
            self.starts = [0] * QUEUE
            self.y = -1
        if y != self.y + 1:
            raise Broken("LBEG out of order")
        self._wait(self.t_res[0])
        self.y = y
        self.depth = [0] * 256
        self.slot = [0] * 256
        self.cuts = []

    def span(self, V: int):
        T, s = self.act, (V & 127) << 4
        xl, xr, q = T[s + 12], T[s + 14], T[s + 10]
        T[s + 12] = s32(xl + T[s + 13])
        T[s + 14] = s32(xr + T[s + 15])
        T[s + 10] = s32(q + T[s + 11])
        xs, xe = max(0, xl >> 16), min(self.W, xr >> 16)
        if xs >= xe:
            return
        qx = T[s + 9]
        self.st["spans"] += 1
        self.st["span_pixels"] += xe - xs
        self.last_use[V & 127] = self.y
        q = s32(q + xs * qx)
        if V >> 9 & 1:
            if len(self.cuts) == CUT_MAX:
                self.error(5)
                return
            n = CUT_BASE + 64 * (self.y & 1) + 2 * len(self.cuts)
            self.tri[n] = V & 127 | xs << 8 | (xe - 1) << 16
            self.tri[n + 1] = q
            self.cuts.append(n)
            self.st["cut_spans"] += 1
            return
        self._wait(self.starts[0])             # a free queue entry
        start = max(self.gp.t, self.t_span)
        self.starts = self.starts[1:] + [start]
        self.t_span = start + (xe - xs) + SPAN_CLK
        depth, slot, k = self.depth, self.slot, V & 127
        a = q
        for x in range(xs, xe):
            z = 0 if a < 0 else a >> 7
            if z > depth[x]:
                depth[x], slot[x] = z, k
            a = ((a + qx + 0x80000000) & M32) - 0x80000000

    def _lend(self):
        y, W = self.y, self.W
        start = max(self.gp.t, self.t_span, self.t_res[1], self.t_sto[0])
        out, t = self._resolve(y, W, start)
        self.st["resolve_busy"] += t - start
        self.t_res = [self.t_res[1], t]
        s = self._store(y, W, out, max(t, self.t_sto[1]))
        self.t_sto = [self.t_sto[1], s]
        self.t_store = s

    # ---- one pixel's texel address; the planes of a slot -------------------
    def _planes(self, k: int, y: int):
        T, s = self.act, k << 4
        b = T[s + 8]
        lx, ly = (T[s + 6] & 0xFFFF), (T[s + 6] >> 16)
        lx = lx - 65536 if lx & 32768 else lx
        return (T[s] + y * T[s + 2], T[s + 1], T[s + 3] + y * T[s + 5], T[s + 4],
                (b >> 14) + y * ly, lx, T[s + 7] & 0xFFFFFF, T[s + 7] >> 24 & 255,
                b & 15, b >> 4 & 15, b >> 8 & 1, b >> 9 & 1, b >> 10 & 3)

    @staticmethod
    def _coord(P: int, D: int, lg: int, clamp: int) -> int:
        P = ((P + 0x80000000) & M32) - 0x80000000
        c = 0 if P < 0 else min(4095, (P << 3) // D)
        size = 1 << lg
        return min(c, size - 1) if clamp else c & (size - 1)

    @staticmethod
    def _row(L: int, bay: int) -> int:
        v = (((L + 0x20000) & 0x3FFFF) - 0x20000) >> 8
        v = 0 if v < 0 else 255 if v > 255 else v
        r = (v + bay) >> 4
        return 15 if r > 15 else r

    def _resolve(self, y: int, W: int, t: int):
        depth, slot, rom, cmap, st = self.depth, self.slot, self.rom, self.cmap, self.st
        out = bytearray(W)
        bay = BAYER[y & 3]
        nrom = len(rom)
        prev = -1
        ta = tf = t                            # address step free, fetch step free
        coord, rowf, take = self._coord, self._row, self.rom_grants.take
        cache = self.cache
        fetches = textured = 0
        trace = self.trace
        for x in range(W):
            D = depth[x]
            if D == 0:
                ta += 1
                if ta < tf: ta = tf
                tf = ta + 1
                prev = -1
                continue
            k = slot[x]
            if k != prev:
                S0, Sx, T0, Tx, L0, Lx, base, flat, lw, lh, cs, ct, kind = self._planes(k, y)
                prev = k
                ta += RUN_CLK
                st["runs"] += 1
            st["covered"] += 1
            if kind == 1:
                texel = flat
                ta += 1
                if ta < tf: ta = tf
                tf = ta + 1
            else:
                textured += 1
                ta += ADDR_CLK
                if ta < tf: ta = tf            # enters the fetch step
                si, ti = coord(S0 + x * Sx, D, lw, cs), coord(T0 + x * Tx, D, lh, ct)
                adr = (base + (ti << lw) + si) & 0xFFFFFF
                if adr >> 1 == cache:
                    tf = ta + 1
                else:
                    cache = adr >> 1
                    fetches += 1
                    tf = take(ta) + ROM_CLK
                texel = rom[adr] if adr < nrom else 0
            out[x] = cmap[rowf(L0 + x * Lx, bay[x & 3]) << 8 | texel]
            if trace is not None:
                trace[x, y] = (base, *((si, ti) if kind != 1 else (0, 0)), D,
                               s32((L0 + x * Lx) << 14) / 4194304)
        over = None                            # the cutout pixel that entered the fetch step
        # last: x, its depth, the depth it was tested against
        for n in self.cuts:                    # the cutout pass
            w0, a = self.tri[n], self.tri[n + 1]
            k, xs, xe = w0 & 127, w0 >> 8 & 255, w0 >> 16 & 255
            S0, Sx, T0, Tx, L0, Lx, base, flat, lw, lh, cs, ct, kind = self._planes(k, y)
            qx = self.act[k << 4 | 9]
            ta += RUN_CLK
            known = 0                          # when a depth test that hangs on over's texel is made
            for x in range(xs, xe + 1):
                D = 0 if a < 0 else a >> 7
                a = s32(a + qx)
                if known:
                    known += 1
                if over and over[0] == x and over[2] < D <= over[1]:
                    known = tf + 1             # hidden if that texel is opaque, else visible
                    st["cut_waits"] += known > ta + 1
                if D <= depth[x]:
                    ta = max(ta + 1, known)
                    continue
                over = x, D, depth[x]
                st["cut_pixels"] += 1
                textured += 1
                ta = max(ta, known) + ADDR_CLK
                known = 0
                if ta < tf: ta = tf
                si, ti = coord(S0 + x * Sx, D, lw, cs), coord(T0 + x * Tx, D, lh, ct)
                adr = (base + (ti << lw) + si) & 0xFFFFFF
                if adr >> 1 == cache:
                    tf = ta + 1
                else:
                    cache = adr >> 1
                    fetches += 1
                    tf = take(ta) + ROM_CLK
                texel = rom[adr] if adr < nrom else 0
                if texel:
                    out[x] = cmap[rowf(L0 + x * Lx, bay[x & 3]) << 8 | texel]
                    depth[x] = D
                    if trace is not None:
                        trace[x, y] = (base, si, ti, D, s32((L0 + x * Lx) << 14) / 4194304)
        if self.cuts:
            ta += W
            tf += TAIL_CLK
            st["cut_tails"] += tf > ta
        self.cache = cache
        st["fetches"] += fetches
        st["textured"] += textured
        return out, max(ta, tf)

    def _store(self, y: int, W: int, out: bytearray, t: int) -> int:
        ram, base, r = self.ram, self.fbase, y & 7
        first = (y >> 3) * (W >> 3)
        put = []                               # (cart RAM address, byte), in order
        for c in range(W >> 3):
            px = out[c * 8:c * 8 + 8]
            tile = first + c
            if self.layout == 2:
                o = base + tile * 64 + r * 8
                put += [(o + i, px[i]) for i in range(8)]
                continue
            planes = 4 if self.layout == 1 else 8
            o = base + tile * planes * 8 + r * 2
            for b in range(planes):
                v = 0
                for p in px:
                    v = v << 1 | (p >> b & 1)
                put.append((o + (b >> 1) * 16 + (b & 1), v))
        take, cpu = self.ram_grants.take, self.cpu
        for a, v in put:
            self.asked = a & 0x7FFFF, v
            t = take(t, True)
            if cpu:
                self._cpu(t)
            ram[a & 0x7FFFF] = v
            t += RAM_CLK
        self.asked = None
        return t


def picture(ram, base: int, W: int, H: int, layout: int = 0) -> list[bytearray]:
    """The frame store back to rows of colour indices."""
    rows = [bytearray(W) for _ in range(H)]
    for y in range(H):
        for c in range(W >> 3):
            t = (y >> 3) * (W >> 3) + c
            if layout == 2:
                o = base + t * 64 + (y & 7) * 8
                rows[y][c * 8:c * 8 + 8] = ram[o:o + 8]
                continue
            planes = 4 if layout == 1 else 8
            o = base + t * planes * 8 + (y & 7) * 2
            bs = [ram[o + (b >> 1) * 16 + (b & 1)] for b in range(planes)]
            for i in range(8):
                rows[y][c * 8 + i] = sum((bs[b] >> (7 - i) & 1) << b for b in range(planes))
    return rows
