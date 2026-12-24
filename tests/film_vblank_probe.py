#!/usr/bin/env python3
"""film_vblank_probe.py - how late alpenglow's VBlank work ends, at given pictures of the
film, under ONE console region. A helper for tests/test_alpenglow.py, not a test.

    SF_REGION=ntsc python3 tests/film_vblank_probe.py '{"pictures": [...], "frames": n}'

Runs the film to each picture and breaks there on every write to $420B and $420C (or to "ports" alone: with
[16908], $420C, {"pictures": [4], "frames": 10160} is the whole film, every VBlank's end).
Prints one `SFVBL {json}` line: per picture every hit [line, hclock, pc, A]."""
from __future__ import annotations

import ctypes
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))


def main() -> int:
    import mesen_runner as mr
    from mesen_runner import MemoryType as MT, MesenRunner

    if os.environ.get("SF_REGION", "") not in ("ntsc", "pal"):
        raise SystemExit("film_vblank_probe: SF_REGION must be ntsc or pal")
    spec = json.loads(sys.argv[1])
    build = Path(os.environ.get("AG_BUILD", ROOT / "build"))
    jm = json.loads((build / "ag/symbol_map.json").read_text())
    sym = {p["sym"]: p["start"] for p in [*jm["globals"], *jm["scenes"]["film"]["placements"]]}
    W = MT.SnesWorkRam
    r = MesenRunner()
    r.boot_rom(str(build / "alpenglow.sfc"), frames=60)
    lib = r._frame_step_lib()
    buf = (ctypes.c_uint8 * mr._PPU_STATE_BUF_SIZE)()

    def pos():
        lib.GetPpuState(buf, mr._CPU_TYPE_SNES)
        return int.from_bytes(bytes(buf[8:12]), "little"), buf[2] | buf[3] << 8, buf[4] | buf[5] << 8

    def u16(name, off=0):
        return int.from_bytes(r.read_bytes(W, sym[name] + off, 2), "little")
    out = []
    try:
        r.debug_break()
        r.write_bytes(W, sym["US_TITLE"], b"\x02\x00")            # as Start would: the title goes, the clock runs
        r.write_bytes(W, sym["US_HOLD"], b"\x00\x00")
        for want in sorted(spec["pictures"]):
            while (left := want - 3 - u16("US_SHOWN")) > 0:
                r.frame_step(min(2 * left, 60) if left > 3 else 1)
            hits, f0, frames = [], None, set()
            with r.breakpoints([(MT.SnesMemory, q, "write") for q in spec.get("ports", (0x420C, 0x420B))]):
                while r.run_to_break(max_frames=200):
                    st = r.snes_state_snapshot()
                    fc, sl, hc = pos()
                    f0 = fc if f0 is None else f0
                    if fc - f0 >= spec["frames"]:
                        break
                    frames.add(fc)
                    hits.append((sl, hc, st.cpu_pc, st.cpu_a & 0xFF))
            out.append(dict(picture=want, now=u16("US_SHOWN"), hits=hits, frames=len(frames), late=u16("ES_FS_CTL", 26), behind=u16("ES_FG_CTL", 8), skips=u16("US_SKIPS")))
    finally:
        r.stop()
    print("SFVBL " + json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
