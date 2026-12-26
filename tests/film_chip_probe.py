#!/usr/bin/env python3
"""film_chip_probe.py - how long the SuperFX works on each picture of alpenglow, both its jobs, by the emulator's
clock. (The cart's chip is slower: docs/notes/alpenglow.md, section 1.) A helper, not a test.

    film_chip_probe.py run ROM ROWS.npy [FROM TO [EVERY DIR]]     breaks on the chip's own first and last instructions;
                                       into DIR, of each EVERYth picture, the cart's RAM before and after its jobs
    film_chip_probe.py table ROWS.npy [UNTIL ...]    which pictures are late, were the band on that line (201; a
                                       recorded picture's is 28 lines earlier)

A row: the picture, view begins, view ends, draw begins, draw ends (clocks), the line `view` began on."""
from __future__ import annotations

import ctypes
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT)]
BUILD = Path(os.environ.get("AG_BUILD", ROOT / "build"))
LINE, FRAME = 1364, 262
GSU = 4                                                 # Mesen's number for this CPU, and for its address space


R15 = 902                                               # in Mesen's SnesState: the GSU's sixteenth register
GSU_RAM = 28                                            # MemoryType::GsuWorkRam


def run(rom, out, first=0, last=1 << 30, every=0, keep=None, look=None):
    """`every`, `keep`: beside each such picture the cart's RAM before and after it, 2 x 128 KB, into this directory.
    `look`: or it is handed to look(picture, the RAM after it) instead. `out` None: no file."""
    import mesen_runner as mr
    from mesen_runner import MemoryType as MT, MesenRunner
    import numpy as np
    gen = BUILD / "ag/gen"
    lst = (gen / "scene.lst").read_text()
    view, draw = (int(re.search(rf"^FSJ_{n} = \$([0-9A-F]+)", (gen / "scene.inc").read_text(), re.M)[1], 16) for n in ("VIEW", "DRAW"))
    stops = [int(a, 16) for a in re.findall(r"^([0-9A-F]{6}) 00 +stop\b", lst, re.M)]
    assert len(stops) == 3, stops
    jm = json.loads((BUILD / "ag/symbol_map.json").read_text())
    sym = {p["sym"]: p["start"] for p in [*jm["globals"], *jm["scenes"]["film"]["placements"]]}
    r = MesenRunner()
    r.boot_rom(str(rom), frames=60)
    lib, W = r._frame_step_lib(), MT.SnesWorkRam
    buf = (ctypes.c_uint8 * mr._PPU_STATE_BUF_SIZE)()
    u16 = lambda n: int.from_bytes(r.read_bytes(W, sym[n], 2), "little")      # noqa: E731

    def ram():
        b = (ctypes.c_uint8 * (1 << 17))()
        lib.GetMemoryState(GSU_RAM, ctypes.cast(b, ctypes.c_void_p))
        return np.frombuffer(b, np.uint8).copy()
    rows = []
    try:
        r._require_breakpoint_api()
        r.debug_break()
        r.write_bytes(W, sym["US_TITLE"], b"\x02\x00")            # as Start would: the title goes, the clock runs
        r.write_bytes(W, sym["US_HOLD"], b"\x00\x00")
        while (left := first - 2 - u16("US_SHOWN")) > 0:
            r.frame_step(min(2 * left, 60) if left > 3 else 1)
        at = [view, draw, *stops]
        arr = (mr._Breakpoint * len(at))()
        for i, a in enumerate(at):
            b = arr[i]
            b.Id, b.CpuType, b.MemType, b.Type = i + 1, GSU, GSU, mr._BP_TYPE_EXECUTE
            b.StartAddr = b.EndAddr = 0x700000 | a
            b.Enabled, b.IgnoreDummyOperations, b.Condition = True, True, b""
        with r.breakpoints([]):
            lib.SetBreakpoints(ctypes.cast(arr, ctypes.c_void_p), len(at))
            got = []
            while r.run_to_break(max_frames=200):
                st = r.snes_console_state()
                pc, clock = int.from_bytes(st[R15:R15 + 2], "little"), int.from_bytes(st[:8], "little")
                if pc == view:
                    lib.GetPpuState(buf, mr._CPU_TYPE_SNES)
                    got, line, p = [clock], buf[2] | buf[3] << 8, u16("US_DRAWN")
                    before = (ram() if keep else 1) if every and p % every == 0 else None
                elif (pc, len(got)) in ((stops[0], 1), (draw, 2)):
                    got.append(clock)
                elif pc in stops[1:] and len(got) == 3:
                    rows.append((p, *got, clock, line))
                    got = []
                    if before is not None and look:
                        look(p, ram())
                    elif before is not None:
                        np.save(Path(keep) / f"{p:04}.npy", np.stack([before, ram()]))
                    if p >= min(last, 5080):
                        break
                elif pc not in at:                                  # (a stop of the debugger's own)
                    continue
    finally:
        r.stop()
    if out:
        np.save(out, np.array(rows, np.int64))
    return rows


def lines(q):
    """The line of its second frame each picture is done on: numpy rows -> lines."""
    return q[:, 5] + (q[:, 4] - q[:, 1]) / LINE - FRAME


def runs(v, apart=3):
    """[1, 2, 3, 9] -> "1-3, 9"."""
    out = []
    for p in v:
        if out and p - out[-1][1] <= apart:
            out[-1][1] = p
        else:
            out.append([p, p])
    return ", ".join(f"{a}-{b}" if b > a else str(a) for a, b in out)


def table(q, untils, a=3108, b=3458):
    """a .. b: the recorded ones, and the first live one behind them, have a shorter frame."""
    short, at = 28 * ((q[:, 0] >= a) & (q[:, 0] <= b)), lines(q)
    for x in untils:
        over = at + short - x
        bad = q[over >= 0, 0].tolist()
        k = int(over.argmax())
        print(f"SFCHIP until line {x}: {len(bad)} of {len(q)} late: {runs(bad) or 'none'}; the tightest {q[k, 0]}, done on line {at[k]:.0f} (of {x - short[k]})")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(sys.argv[2], sys.argv[3], *map(int, sys.argv[4:7]), *sys.argv[7:])
    else:
        import numpy as np
        table(np.load(sys.argv[2]), [int(x) for x in sys.argv[3:]] or [201, 185])
