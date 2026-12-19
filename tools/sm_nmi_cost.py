"""Measure scene_mgr's own NMI time on a built ROM, from the master clock.

The VBlank budget (allocator/substrate.toml `vblank_usable_bytes`, 5,952 B)
is ONE GP-DMA timed from NMI entry; it never saw scene_mgr's own NMI time.
The allocator now charges that time (`[measured.vblank] sm_*`), and this is
the tool that measures it — and that tests/test_hdma_rearm.py re-runs, so a
change to sm_nmi_core's shape that moves the cost turns a test red instead
of silently invalidating the pin.

Four breakpoints, from the ROM's own bytes (no labels needed):
  A  exec  sm_nmi_core            (the NMI vector, through one `jmp`)
  B  exec  sm_nmi_hook            (the `jsr` after the INIDISP commit)
  C  exec  the hook's return      (that `jsr` + 3: the re-arm block)
  D  write $420C                  (HDMAEN: the last thing that must beat
                                   line 0 — what follows may run past it)
core_pre = B - A; rearm_tail = D - C; hook = C - B (the game's own NMI
work, which a feature declares as `vblank_cpu_mc`). The re-arm block's word and byte
copies are decoded from the bytes between C and D.

    python tools/sm_nmi_cost.py build/mill.sfc
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _off(a: int) -> int:                         # LoROM
    return ((a >> 16) & 0x7F) * 0x8000 + (a & 0x7FFF)


def shape(data: bytes) -> dict:
    """Addresses and the re-arm block's shape, from the ROM bytes."""
    vec = data[0x7FEA] | data[0x7FEB] << 8
    o = _off(vec)
    core = data[o + 1] | data[o + 2] << 8 if data[o] == 0x4C else vec
    o0 = _off(core)
    if data[o0:o0 + 2] != bytes([0xC2, 0x30]):
        raise ValueError(f"no sm_nmi_core (rep #$30) at ${core:04X}")
    i = data.index(bytes([0x8D, 0x00, 0x21]), o0)        # sta a:$2100
    j = i + 3
    while data[j] == 0x85:                               # sta z: (gate pair)
        j += 2
    if data[j] != 0x20:
        raise ValueError("no jsr sm_nmi_hook after the INIDISP commit")
    hook = data[j + 1] | data[j + 2] << 8
    k = data.index(bytes([0x8D, 0x0C, 0x42]), j)        # sta a:$420C
    block = data[j + 3:k]
    words = nbytes = 0
    p, a16 = 0, False
    while p < len(block):
        op = block[p]
        if op in (0xC2, 0xE2):
            if block[p + 1] & 0x20:
                a16 = op == 0xC2
            p += 2
        elif op == 0xAF:                                 # lda f:
            p += 4
        elif op == 0x8D:                                 # sta a:
            words, nbytes = (words + 1, nbytes) if a16 else (words, nbytes + 1)
            p += 3
        elif op == 0xA5:                                 # lda z: (HDMAEN shadow)
            p += 2
        else:
            raise ValueError(f"unexpected opcode ${op:02X} in the re-arm block")
    return dict(core=core, hook=hook, ret=core + (j - o0) + 3,
                words=words, bytes=nbytes)


def measure(rom: Path, frames: int = 300, samples: int = 8) -> dict:
    sys.path.insert(0, str(ROOT / "vendor"))
    from mesen_runner import MemoryType as MT, MesenRunner
    rom = Path(rom).resolve()
    s = shape(rom.read_bytes())
    r = MesenRunner()
    r.boot_rom(str(rom), frames=frames)
    hits = []
    try:
        r.debug_break()
        with r.breakpoints([(MT.SnesMemory, s["core"], "exec"),
                            (MT.SnesMemory, s["hook"], "exec"),
                            (MT.SnesMemory, s["ret"], "exec"),
                            (MT.SnesMemory, 0x420C, "write")]):
            while len(hits) < 4 * samples + 8:
                if not r.run_to_break(max_frames=30):
                    break
                st = r.snes_state_snapshot()
                hits.append((st.cpu_pc & 0xFFFF, st.master_clock))
    finally:
        r.stop()
    name = {s["core"]: "A", s["hook"]: "B", s["ret"]: "C"}
    runs, cur = [], None
    for pc, mc in hits:
        n = name.get(pc, "D")
        if n == "A":
            cur = {"A": mc}
        elif cur is not None and n not in cur:
            cur[n] = mc
            if n == "D" and len(cur) == 4:
                runs.append((cur["B"] - cur["A"], cur["D"] - cur["C"],
                             cur["C"] - cur["B"]))
                cur = None
    if not runs:
        raise RuntimeError("no complete armed NMI observed")
    return dict(rom=rom.name, runs=len(runs),
                core_pre=sorted({a for a, _, _ in runs}),
                rearm_tail=sorted({b for _, b, _ in runs}),
                hook_max=max(h for _, _, h in runs),
                words=s["words"], bytes=s["bytes"])


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(json.dumps(measure(Path(arg))))
