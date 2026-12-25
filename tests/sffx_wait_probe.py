#!/usr/bin/env python3
"""sffx_wait_probe.py - how long the 65816 stays off cart RAM, in master clocks.
A helper for tests/test_sffx_hall.py, not a test module: it binds the chip's core.

    python3 tests/sffx_wait_probe.py ROM LBL FROM SAFE [FRAMES]

Breaks on the execution of the labels FROM (the first instruction after the write
of ABORT, or after the read of STATUS that shows an error) and SAFE (the first one
that may write cart RAM) and prints a JSON list: SAFE minus FROM, off the
emulator's master clock, for every pair seen in FRAMES frames without a hit at most
(default 120), 40 at most.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))


def main():
    from mesen_runner import MemoryType as MT, MesenRunner
    rom, lbl, *names = sys.argv[1:5]
    quiet = int(sys.argv[5]) if len(sys.argv) > 5 else 120
    at = [int(re.search(rf"^al (\w+) \.{n}$", Path(lbl).read_text(), re.M)[1], 16) for n in names]
    r = MesenRunner()
    out, start = [], None
    r.boot_rom(rom, frames=2)
    try:
        r.debug_break()
        with r.breakpoints([(MT.SnesMemory, a, "exec") for a in at]):
            while len(out) < 40 and r.run_to_break(max_frames=quiet):
                st = r.snes_state_snapshot()
                if st.cpu_pc & 0xFFFF == at[0]:
                    start = st.master_clock
                elif start is not None:
                    out.append(st.master_clock - start)
                    start = None
    finally:
        r.stop()
    print(json.dumps(out))


if __name__ == "__main__":
    main()
