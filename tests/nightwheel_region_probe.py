#!/usr/bin/env python3
"""nightwheel_region_probe.py — how long the show takes on ONE console region.

A helper for tests/test_nightwheel.py: the region is set once per process, so NTSC
and PAL each need their own.

    SF_REGION=pal python3 tests/nightwheel_region_probe.py ROM

Prints `NWREGION {json}`: the real second, off the master clock, at which the camera
first leaves the hall (the wheel has come, docked and run by then), how far the
wheel turned in the two seconds before, the pictures shown and late, and the lines
the blank windows ended on.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "tests")]
HZ = {"ntsc": 21_477_270, "pal": 21_281_370}


def main():
    import machine as M
    import mesen_runner as R
    from mesen_runner import MemoryType as T
    import nightwheel_reference as C
    hz, sym, m = HZ[os.environ["SF_REGION"]], C.symbols(), M.Machine(sys.argv[1])

    def clock():
        buf = (ctypes.c_uint8 * R._SNES_STATE_BUF_BYTES)()
        m._lib.GetConsoleState(ctypes.cast(buf, ctypes.c_void_p), R._CONSOLE_TYPE_SNES)
        return int.from_bytes(bytes(buf)[0:8], "little") / hz
    m.advance(1)
    start, turns = clock(), []
    m.advance(20)                   # the ROM sets its variables up in the first of these
    for _ in range(2400):
        m.advance(1)
        r = C.record(m, sym, T)
        turns.append((clock() - start, C.u16(r["job"], 2)))
        if r["cam"] != 464:
            break
    end = turns[-1][0]
    span = [a for t, a in turns if t >= end - 2]
    turned = sum((b - a) % 1024 for a, b in zip(span, span[1:]))
    d = r["diag"]
    print("NWREGION " + json.dumps(dict(
        leaves=end, turned=turned, cam=r["cam"], pictures=C.u16(d, 14), late=C.u16(d, 16), again=C.u16(d, 20),
        used=C.u16(d, 22), vblank=C.u16(d, 2), top=C.u16(d, 4))))
    m.close()


if __name__ == "__main__":
    main()
