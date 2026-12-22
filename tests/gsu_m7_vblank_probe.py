#!/usr/bin/env python3
"""gsu_m7_vblank_probe.py — where the NMI core's HDMAEN write lands, per load,
under ONE console region. A helper for tests/test_gsu_m7_demo.py, not a test.

A separate process for the same reason as tests/region_probe.py: the region
is applied once per process (mesen_runner._apply_region), so NTSC and PAL
cannot share one.

The HDMAEN ($420C) write is the NMI core's last act: everything the VBlank
carries (the atlas copy, the OAM image, the floor's pose and origin, the HUD
text, the engine's HDMA re-arm) is behind it. HDMA initialises at line 0,
hclock ~12; the write must land before that with room to spare. The probe
breaks on every $420C write over each load's window and reports the line and
hclock, PC and frame of each stop, plus the runtime's late-guard counter and copy counter.

    SF_REGION=pal python3 tests/gsu_m7_vblank_probe.py '<json spec>'

Spec: rom, map, frames, loads [[mset, nobj, clsr, pipe, fly], ...].
Prints one `SFVBL {json}` line.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
from pathlib import Path

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))

LATE_OFF, SHOWN_OFF = 32, 6       # gsu_obj ctl: GOBJ_LATE, GOBJ_SHOWN
CLSR_OFF, PIPE_OFF = 3, 5


def main() -> int:
    import mesen_runner as mr
    from mesen_runner import MemoryType as MT, MesenRunner

    region = os.environ.get("SF_REGION", "").strip().lower()
    if region not in ("ntsc", "pal"):
        raise SystemExit("gsu_m7_vblank_probe: SF_REGION must be ntsc or pal")
    spec = json.loads(sys.argv[1])
    jm = json.loads((SUPERFORGE / spec["map"]).read_text())

    def sym(n):
        for p in [*jm["globals"], *jm["scenes"]["fly"]["placements"]]:
            if p["sym"] == n:
                return p["start"]
        raise KeyError(n)

    W = MT.SnesWorkRam
    ctl = sym("ES_GOBJ_CTL")
    r = MesenRunner()
    r.boot_rom(str(SUPERFORGE / spec["rom"]), frames=90)
    lib = r._frame_step_lib()
    buf = (ctypes.c_uint8 * mr._PPU_STATE_BUF_SIZE)()

    def pos():
        lib.GetPpuState(buf, mr._CPU_TYPE_SNES)
        return (int.from_bytes(bytes(buf[8:12]), "little"),
                buf[2] | buf[3] << 8, buf[4] | buf[5] << 8)

    def u16(a):
        return int.from_bytes(r.read_bytes(W, a, 2), "little")

    out = []
    try:
        # MesenRunner boots in real time: under load, 90 frames may not reach
        # the scene. Wait until pictures flow (scene enter writes its own
        # $420C on a displayed line; that is not the NMI core's write)
        # (power-on RAM is random: wait for the copy counter to ADVANCE)
        for _ in range(60):
            s0 = u16(ctl + SHOWN_OFF)
            r.wait_frames(10)
            if 3 <= (u16(ctl + SHOWN_OFF) - s0) & 0xFFFF <= 12:
                break
        else:
            raise SystemExit("gsu_m7_vblank_probe: the scene never showed a picture")
        for mset, nobj, clsr, pipe, fly in spec["loads"]:
            r.debug_break()
            r.write_bytes(W, sym("US_MSET"), mset.to_bytes(2, "little"))
            r.write_bytes(W, sym("US_NOBJ"), nobj.to_bytes(2, "little"))
            r.write_bytes(W, ctl + CLSR_OFF, bytes([clsr]))
            r.write_bytes(W, ctl + PIPE_OFF, bytes([pipe]))
            if fly:
                r.set_input(0, up=True, left=True)
            else:
                r.set_input(0)
            late0, shown0 = u16(ctl + LATE_OFF), u16(ctl + SHOWN_OFF)
            hits = []
            with r.breakpoints([(MT.SnesMemory, 0x420C, "write")]):
                f0 = None
                while True:
                    if not r.run_to_break(max_frames=200):
                        break
                    st = r.snes_state_snapshot()
                    fc, sl, hc = pos()
                    f0 = fc if f0 is None else f0
                    if fc - f0 >= spec["frames"]:
                        break
                    hits.append((sl, hc, st.cpu_pc, fc))
            out.append(dict(load=[mset, nobj, clsr, pipe, fly], hits=hits, f0=f0,
                            late=u16(ctl + LATE_OFF) - late0,
                            copies=u16(ctl + SHOWN_OFF) - shown0))
    finally:
        r.stop()
    print("SFVBL " + json.dumps(dict(region=region, loads=out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
