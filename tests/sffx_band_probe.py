#!/usr/bin/env python3
"""sffx_band_probe.py - what the 65816 does with the screen and with DMA, store by store.
A helper for tests/test_sffx_bands.py, not a test module: it binds the chip's core.

    python3 tests/sffx_band_probe.py ROM [EVENTS] [BOOT]

Breaks on every store to $2100 (INIDISP) and $420C (HDMAEN) and on every `sta $420B`
(MDMAEN) in the ROM, and prints a JSON list of [register, value, line, frame].
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "tools")]


def main():
    from mesen_runner import MemoryType as MT, MesenRunner
    from sm_nmi_cost import _fire_sites
    rom = sys.argv[1]
    want = int(sys.argv[2]) if len(sys.argv) > 2 else 400
    boot = int(sys.argv[3]) if len(sys.argv) > 3 else 60
    fires = _fire_sites(Path(rom).read_bytes()[:0x80000])       # the program; behind it is the chip's data
    pcs = {a & 0xFFFF for a in fires}
    r = MesenRunner()
    r.boot_rom(rom, frames=boot)
    out = []
    try:
        r.debug_break()
        with r.breakpoints([(MT.SnesMemory, 0x2100, "write"), (MT.SnesMemory, 0x420C, "write")]
                           + [(MT.SnesMemory, a, "exec") for a in fires]):
            while len(out) < want and r.run_to_break(max_frames=30):
                st = r.snes_state_snapshot()
                pc = st.cpu_pc & 0xFFFF
                if pc in pcs:
                    reg = 0x420B
                else:                                           # past the store: which one was it?
                    reg = int.from_bytes(r.read_bytes(MT.SnesMemory, st.cpu_k << 16 | (pc - 2), 2), "little")
                out.append([reg, st.cpu_a & 0xFF, r._ppu_scanline(), r.ppu_frame_count()])
    finally:
        r.stop()
    print(json.dumps(out))


if __name__ == "__main__":
    main()
