#!/usr/bin/env python3
"""mdmaen_probe.py — every GP-DMA a ROM fires, as the DMA controller saw it.
A helper for tests/test_gp_dma_seen.py, not a test.

Breaks on every write to $420B (MDMAEN) and reports, from ONE console-state
snapshot per hit: the mask written, and for each channel in it the registers
the controller holds ($43x0 DMAP, $43x1 BBAD, the A-bus address and bank).
Declarations and source text play no part: a mask that is computed, or loaded
from memory, is seen like any other.

A separate process because the free-running MesenRunner shares its core with
the lockstep Machine, and because the ROM must sit beside its MSU-1 files.

    python3 tests/mdmaen_probe.py '{"rom": ..., "fires": N, "max_frames": M}'

Prints one `SFMDM {json}` line: {"[mask, [[ch, dmap, bbad, bank, addr], ...]]": count}
as a list, plus the frames covered.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))


def main() -> int:
    from mesen_runner import MemoryType as MT, MesenRunner
    spec = json.loads(sys.argv[1])
    r = MesenRunner()
    seen, fired = Counter(), 0
    try:
        r.boot_rom(spec["rom"], frames=1)
        r.debug_break()
        f0 = r.ppu_frame_count()
        with r.breakpoints([(MT.SnesMemory, 0x420B, "write")]):
            while (fired < spec["fires"]
                   and r.ppu_frame_count() - f0 < spec["max_frames"]
                   and r.run_to_break(max_frames=300)):
                s = r.snes_state_snapshot()
                # a stop that no store to $420B made (run_to_break's
                # docstring) is not a fire: the instruction before the PC
                # must be one
                pc = s.cpu_k << 16 | s.cpu_pc
                op = bytes(r.read_bytes(MT.SnesMemory, pc - 4, 4))
                # MAP: ok — the bytes of the code that just ran, at the CPU's own PC
                if op[1:] not in (b"\x8d\x0b\x42", b"\x8e\x0b\x42",
                                  b"\x8c\x0b\x42") and op != b"\x8f\x0b\x42\x00":
                    continue
                store = op[0] if op == b"\x8f\x0b\x42\x00" else op[1]
                if store not in (0x8D, 0x8F):
                    raise SystemExit(f"MDMAEN written from X or Y at ${pc:06X}: "
                                     f"teach the probe to read that register")
                mask = s.cpu_a & 0xFF
                chans = tuple((c, s.dma.channels[c].dmap, s.dma.channels[c].bbad,
                               s.dma.channels[c].src_bank,
                               s.dma.channels[c].src_address if s.dma.channels[c].fixed
                               else -1)
                              for c in range(8) if mask >> c & 1)
                seen[(mask, chans)] += 1
                fired += 1
                if "until" in spec and mask >> spec["until"] & 1:
                    break
        frames = r.ppu_frame_count() - f0
    finally:
        r.stop()
    print("SFMDM " + json.dumps(dict(
        fired=fired, frames=frames,
        seen=[[mask, chans, n] for (mask, chans), n in sorted(seen.items())])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
