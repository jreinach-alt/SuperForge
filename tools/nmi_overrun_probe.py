"""Add work to a RUNNING ROM's NMI, so a test can push the NMI past line 0.

Why: scene_mgr's NMI re-arms the HDMA channel registers from a shadow and
HDMA initialises at line 0. A composition's VBlank work is budgeted in bytes,
not stopped by the hardware, so the NMI can end after line 0 — and anything
it writes to a running HDMA channel then lands mid-frame (audit-3 R1 of the
MSU-1 FMV v2 lane: the short re-arm wrote $0000 over an indirect INIDISP
gate's live data address, and the picture tore). The only honest test of
"safe at every line the re-arm can land on" is to make the NMI land there:
sweep the extra work across line 0 and look at the screen.

The probe is a small 65816 stub, assembled here with ca65 against the ROM it
goes into, written into the zero fill that ld65 leaves at the end of bank 0
(just below the cartridge header) and installed by repointing the native NMI
vector at it. Nothing in the source tree or the built ROM file changes; the
patch lives only in the running Machine's PRG-ROM image.

  NMI head   an optional GP-DMA of N bytes BEFORE the game's NMI runs (the
             "extra VBlank work" a composition might add: a 544-byte OAM
             table is the usual example). It moves B-bus $21FF (unmapped:
             open bus) into bank-$00 ROM at $8000 (a write the cart
             ignores), so it costs exactly a DMA of N bytes (8 master clocks
             a byte, the same in either direction) and changes no PPU, OAM,
             WRAM or cart state: the screen is the game's own.
  NMI tail   an optional CPU delay AFTER the game's NMI returns (holds off
             whatever IRQ follows, without touching the NMI itself).
  latch      the H/V counters at the end of the game's NMI, so a sweep can
             prove where the NMI ended (needs WRIO bit 7 = 1, its reset
             value: $2137 latches only then).
  late re-arm  (scene_mgr ROMs) `set_rearm_line(L)`: sm_nmi_core's `jsr
             sm_nmi_hook` is repointed at a trampoline that runs the hook,
             then spins to picture line L — so the HDMA re-arm and the
             HDMAEN write land on line L and nothing else moves. Its
             control, `set_spin_after_line(L)`, spins to L after the whole
             NMI instead (re-arm on time, the same time lost to the main
             thread and IRQs). tests/test_hdma_rearm_late.py compares the
             two pictures per HDMA family.

Use (lockstep `Machine`):

    probe = NmiOverrunProbe(m, channel=7, rec=0x7FFFF0)
    probe.install()
    probe.set_work(544)          # bytes of extra NMI-head DMA
    m.advance(1)
    v, h = probe.nmi_end()       # where the game's NMI ended last frame

The DMA channel must be one the composition never uses (the stub writes its
registers) and `rec` four bytes of WRAM nothing else uses; the caller picks
both (a symbol map names the claimed ones). LoROM only (the vector and fill
search assume bank 0 = file $0000-$7FFF). `install()` assembles the stub, so
ca65 and ld65 must be on PATH when the probe RUNS, not only when the ROM is
built; without them it raises "ca65 not on PATH".
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

_STUB = r"""
.p816
.smart
.segment "STUB"
head_n: .word 0             ; +0  bytes of NMI-head DMA (0: none)
tail_n: .word 0             ; +2  delay passes after the NMI (0: none)
nmi_stub:
    php
    rep #$30
    .a16
    .i16
    pha
    lda f:head_n
    beq @nohead
    sta f:DMA_REGS + 5          ; DAS = N
    lda #$8000
    sta f:DMA_REGS + 2          ; A1T = $8000 (bank-$00 ROM: writes ignored)
    sep #$20
    .a8
    lda #$80
    sta f:DMA_REGS + 0          ; DMAP: B-bus -> A-bus, increment, 1 byte
    lda #$FF
    sta f:DMA_REGS + 1          ; BBAD = $21FF (unmapped: open bus)
    lda #$00
    sta f:DMA_REGS + 4          ; A1B = $00
    lda #(1 << CH)
    sta f:$00420B               ; MDMAEN: the CPU waits N x 8 master clocks
    rep #$20
    .a16
@nohead:
    pla
    plp
    phk                         ; an RTI frame for the game's NMI to return
    pea tail_stub               ; through: PB, PC, then P
    php
    jml ORIG_NMI
tail_stub:
    php
    rep #$30
    .a16
    .i16
    pha
    phx
    lda f:tail_n
    beq @done
    tax
@loop:
    dex
    bne @loop
@done:
    lda f:tail_line             ; the CONTROL for set_rearm_line: the same
    beq @tdone                  ;   spin, after the whole NMI instead
@tspin:
    sep #$20
    .a8
    lda f:$00213F
    lda f:$002137
    lda f:$00213D
    xba
    lda f:$00213D
    and #1
    xba
    rep #$20
    .a16
    cmp #225
    bcs @tspin
    cmp f:tail_line
    bcc @tspin
@tdone:
    sep #$20
    .a8
    lda f:$002137               ; SLHV: latch H/V now (WRIO.7 = 1)
    lda f:$00213F               ; STAT78: reset the OPHCT/OPVCT flip-flops
    lda f:$00213D
    sta f:REC + 0               ; V low
    lda f:$00213D
    and #1
    sta f:REC + 1               ; V high
    lda f:$00213C
    sta f:REC + 2               ; H low
    lda f:$00213C
    and #1
    sta f:REC + 3               ; H high
    rep #$30
    .a16
    .i16
    plx
    pla
    plp
    rti

; ---- the LATE RE-ARM: sm_nmi_core's `jsr sm_nmi_hook` is repointed here,
; so the game's hook runs in VBlank as always and then the NMI spins until
; the V counter reads line `hook_line` of the picture (0 = no spin). What
; follows the hook in sm_nmi_core — the HDMA re-arm and the HDMAEN write —
; therefore lands on that line, and nothing else moves.
tail_line: .word 0
hook_line: .word 0
hook_tramp:                     ; entered A8/I16, DB=0 (the hook's contract)
    jsr ORIG_HOOK
    php
    rep #$20
    .a16
    pha
    lda f:hook_line
    beq @hdone
@spin:
    sep #$20
    .a8
    lda f:$00213F               ; reset the OPVCT flip-flop
    lda f:$002137               ; SLHV: latch
    lda f:$00213D
    xba
    lda f:$00213D
    and #1
    xba
    rep #$20
    .a16
    cmp #225                    ; still in VBlank (or past the picture)
    bcs @spin
    cmp f:hook_line             ; ...or above the target line
    bcc @spin
@hdone:
    pla
    plp
    rts
"""

_HEADER = 0x7FB0          # LoROM: the cartridge header starts here (file)
_NMI_VEC = 0x7FEA         # LoROM: the native NMI vector (file offset)


def _tool(name: str) -> str:
    p = shutil.which(name)
    if p is None:
        raise RuntimeError(f"{name} not on PATH (the cc65 toolchain)")
    return p


def find_free_tail(rom: bytes, size: int) -> int:
    """The file offset of `size` bytes of zero fill ending at the LoROM
    header — ld65's fill after bank 0's last segment. Refuses if the run
    just below the header is shorter (then bank 0 is full or the fill is
    not zero, and the stub would overwrite something)."""
    end = _HEADER
    start = end
    while start > 0 and rom[start - 1] == 0:
        start -= 1
    if end - start < size + 16:
        raise RuntimeError(f"only {end - start} B of zero fill below the "
                           f"header; the probe stub needs {size + 16}")
    return (end - size - 8) & ~0x0F


def find_hook_site(rom: bytes, nmi_vec: int) -> tuple[int, int] | None:
    """(file offset of the `jsr sm_nmi_hook` operand, the hook's address) in
    scene_mgr's sm_nmi_core, found from the bytes: the native NMI vector
    (through one `jmp`), sm_nmi_core's `rep #$30` head, the INIDISP commit
    `sta a:$2100`, an optional `sta z:` pair (the gate pair), then `jsr`.
    None if the ROM's NMI is not that shape."""
    o = nmi_vec & 0x7FFF
    if rom[o] == 0x4C:
        o = (rom[o + 1] | rom[o + 2] << 8) & 0x7FFF
    if rom[o:o + 2] != bytes([0xC2, 0x30]):
        return None
    i = rom.find(bytes([0x8D, 0x00, 0x21]), o, o + 64)
    if i < 0:
        return None
    j = i + 3
    while rom[j] == 0x85:
        j += 2
    if rom[j] != 0x20:
        return None
    return j + 1, rom[j + 1] | rom[j + 2] << 8


def assemble(base: int, orig_nmi: int, channel: int, rec: int,
             orig_hook: int = 0) -> bytes:
    """The stub, linked at bank-$00 address `base`."""
    with tempfile.TemporaryDirectory(prefix="nmiprobe_") as td:
        d = Path(td)
        (d / "stub.asm").write_text(_STUB)
        (d / "stub.cfg").write_text(
            f"MEMORY {{ ROM: start = ${base:04X}, size = $200, fill = no; }}\n"
            "SEGMENTS { STUB: load = ROM, type = ro; }\n")
        defs = [f"ORIG_NMI=${orig_nmi:06X}", f"CH={channel}",
                f"DMA_REGS=${0x4300 + 16 * channel:06X}", f"REC=${rec:06X}",
                f"ORIG_HOOK=${orig_hook:04X}"]
        cmd = [_tool("ca65"), "-o", str(d / "stub.o")]
        for x in defs:
            cmd += ["-D", x]
        subprocess.run(cmd + [str(d / "stub.asm")], check=True,
                       capture_output=True, text=True)
        subprocess.run([_tool("ld65"), "-C", str(d / "stub.cfg"), "-o",
                        str(d / "stub.bin"), str(d / "stub.o")],
                       check=True, capture_output=True, text=True)
        return (d / "stub.bin").read_bytes()


class NmiOverrunProbe:
    def __init__(self, machine, channel: int = 7, rec: int = 0x7FFFF0):
        from machine import MemoryType
        self.m = machine
        self.PRG = MemoryType.SnesPrgRom
        self.W = MemoryType.SnesWorkRam
        if not 0 <= channel <= 7:
            raise ValueError(channel)
        if not 0x7E0000 <= rec <= 0x7FFFFC:
            raise ValueError(f"rec ${rec:06X} is not WRAM")
        self.channel, self.rec = channel, rec
        rom = bytes(machine.read_bytes(self.PRG, 0, 0x8000))
        self.orig_nmi = rom[_NMI_VEC] | rom[_NMI_VEC + 1] << 8
        self.hook_site = find_hook_site(rom, self.orig_nmi)
        hook = self.hook_site[1] if self.hook_site else 0
        probe = assemble(0x8000, self.orig_nmi, channel, rec, hook)
        self.ofs = find_free_tail(rom, len(probe))
        self.base = 0x8000 + self.ofs
        self.stub = assemble(self.base, self.orig_nmi, channel, rec, hook)
        assert len(self.stub) == len(probe)
        # hook_line / hook_tramp sit after everything else: find them by
        # assembling once more with a marker-free layout (their offsets are
        # the stub's last 2 + len(tramp) bytes)
        self._tramp_ofs = self.stub.rfind(bytes([0x20, hook & 0xFF, hook >> 8]))
        self._line_ofs = self._tramp_ofs - 2
        self._tail_line_ofs = self._tramp_ofs - 4
        self.installed = False

    def install(self) -> None:
        self.m.write_bytes(self.PRG, self.ofs, self.stub)
        self.m.write_bytes(self.PRG, _NMI_VEC,
                           (self.base + 4).to_bytes(2, "little"))
        self.installed = True

    def uninstall(self) -> None:
        self.m.write_bytes(self.PRG, _NMI_VEC,
                           self.orig_nmi.to_bytes(2, "little"))
        if self.hook_site:
            self.m.write_bytes(self.PRG, self.hook_site[0],
                               self.hook_site[1].to_bytes(2, "little"))
        self.installed = False

    def set_rearm_line(self, line: int) -> None:
        """Land scene_mgr's HDMA re-arm (and its HDMAEN write) on picture
        line `line` (1..224; 0 = back to normal): the game's hook still runs
        in VBlank, then the NMI spins until the V counter reads `line`. Only
        for a scene_mgr ROM (refuses otherwise). Installs the probe."""
        if not self.hook_site:
            raise RuntimeError("no scene_mgr `jsr sm_nmi_hook` in this ROM's NMI")
        if not 0 <= line < 225:
            raise ValueError(line)
        if not self.installed:
            self.install()
        self.m.write_bytes(self.PRG, self.ofs + self._line_ofs,
                           line.to_bytes(2, "little"))
        self.m.write_bytes(self.PRG, self.hook_site[0],
                           (self.base + self._tramp_ofs).to_bytes(2, "little"))

    def set_spin_after_line(self, line: int) -> None:
        """The control for set_rearm_line: the same spin to picture line
        `line`, but AFTER the whole NMI (re-arm and HDMAEN on time), so the
        main thread and any IRQ lose exactly the same time. 0 = off."""
        if not 0 <= line < 225:
            raise ValueError(line)
        if not self.installed:
            self.install()
        self.m.write_bytes(self.PRG, self.ofs + self._tail_line_ofs,
                           line.to_bytes(2, "little"))

    def set_work(self, nbytes: int) -> None:
        """Extra NMI-head DMA, in bytes (0 = none; at most $FFFF)."""
        if not 0 <= nbytes <= 0xFFFF:
            raise ValueError(nbytes)
        self.m.write_bytes(self.PRG, self.ofs, nbytes.to_bytes(2, "little"))

    def set_tail(self, passes: int) -> None:
        if not 0 <= passes <= 0xFFFF:
            raise ValueError(passes)
        self.m.write_bytes(self.PRG, self.ofs + 2,
                           passes.to_bytes(2, "little"))

    def nmi_end(self) -> tuple[int, int]:
        """(V, H) latched as the game's NMI returned, last frame."""
        r = self.m.read_bytes(self.W, self.rec - 0x7E0000, 4)
        return r[0] | r[1] << 8, r[2] | r[3] << 8


def lines_after_vblank_start(v: int, total: int = 262, first: int = 225) -> int:
    """V counter -> lines since VBlank began (NTSC by default), so an NMI
    end on line 3 of the NEXT frame compares above one on line 260."""
    return (v - first) % total


def sweep(machine, probe: NmiOverrunProbe, values, classify,
          work_parks: int = 6, rec_parks: int = 6, between=None,
          stats=None) -> list[dict]:
    """For each value: `work_parks` parks with that much NMI-head work, then
    `rec_parks` with none. `classify(machine, tag) -> str` must advance one
    frame (a screenshot does) and name what that frame showed — by this
    module's convention "E" (exactly the expected picture), "H" (hidden:
    the composition's fail-closed blank) or "M" (anything else: torn or
    mixed). `between(machine)` runs before each value (e.g. restart a film
    near its end); `stats(machine) -> dict` of counters, sampled before and
    after the work parks (the dict carries their differences). -> one dict
    per value: the class string ("work|rec"), the latest NMI end seen under
    work (in lines since VBlank began) and the counters' differences."""
    if not probe.installed:
        probe.install()
    out = []
    for val in values:
        if between is not None:
            between(machine)
        s0 = stats(machine) if stats else {}
        probe.set_work(val)
        work, ends = [], []
        for i in range(work_parks):
            work.append(classify(machine, f"w{val}_{i}"))
            ends.append(probe.nmi_end())
        s1 = stats(machine) if stats else {}
        probe.set_work(0)
        rec = [classify(machine, f"r{val}_{i}") for i in range(rec_parks)]
        late = max(lines_after_vblank_start(v) for v, _ in ends)
        out.append(dict(val=val, seq="".join(work) + "|" + "".join(rec),
                        nmi_end_lines=late,
                        nmi_end=max(ends, key=lambda e: (
                            lines_after_vblank_start(e[0]), e[1])),
                        stats={k: s1[k] - s0[k] for k in s1}))
    return out
