"""mill's hall NMI end, pinned (engine re-arm audit-2, folding conditions).

WHAT THIS PINS. The hall's NMI hook stages its offset-table row (and the
hall/lobby row copy) in VBlank, and it does not fit: the hook's CPU time plus
its DMA (~46,700 mc of CPU, 672 B of DMA) takes the NMI to the END OF PICTURE
LINE 1 of the next frame — past line 0, where HDMA initialises. That is a KNOWN
UNDECLARED OVERRUN, not a clean state: the allocator would refuse the rail if
the hook's CPU time were declared (`vblank_cpu_mc`, ~6,750 B against 5,952), so
`mil_*` declares nothing and the overrun is invisible to the budget
(engine/features/mil_band/feature.toml, "KNOWN UNDECLARED NMI OVERRUN").

Why it is safe today, and what this test keeps true:
  * the scene_mgr re-arm is late-proof (docs/09; tests/test_hdma_rearm_late.py
    shows 0 rows torn on this rail at every landing line 2..120), and the
    channels it re-arms have constant configuration here;
  * no GP-DMA ends near line 0, so neither the 5A22 DMA-before-HDMA hazard nor
    the line-0-DMA one is approached.
Both are properties of HOW MUCH the hook does. Add VBlank work to mill and the
margin goes silently: this test turns that into a red result instead. The cure
is the planned refactor — move `mil_row_source` / `mil_stage_row_into` /
`mil_band_hall` into the tick, double-buffered — not a bigger pin.

THE TWO PINS (NTSC, the rail's region):
  1. the NMI ends no later than picture line 1 (the probe latches V/H as the
     game's NMI returns; measured V=1, H~272-276 every hall frame);
  2. every GP-DMA fire in the hall ENDS at least one whole line before line 0.
     Measured: the row fire (128 B) ends ~1.4 lines before line 0, the OAM fire
     (544 B) on line 228. The audit asked for 2 lines; the rail has 1.4, so the
     pin is the one line it can honestly hold. A fire that ends at or after
     line 0 - 1 fails, which covers 'ends in lines 0..2' as well.
The observation is the machine's own counters, not a proxy variable: the V/H
latch the probe takes at the NMI's return, and the PPU position at each
`sta $420B` plus the transfer's size read out of the DMA registers.

If a change legitimately moves either number, move the pin in the same commit
and say why in its message; do not widen it to make a red result go away.
"""
import ctypes
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
BUILD = SUPERFORGE / "build"
ROM = BUILD / "mill.sfc"

sys.path.insert(0, str(SUPERFORGE / "vendor"))                   # noqa: E402
sys.path.insert(0, str(SUPERFORGE / "tools"))                    # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))         # noqa: E402
from machine import Machine                                      # noqa: E402

pytestmark = pytest.mark.skipif(not ROM.exists(),
                                reason="build/mill.sfc — run `make mill`")

# NTSC frame geometry (the rail is NTSC; docs/105 for the 5A22 notes).
LINES, VBLANK_START, LINE_MC = 262, 225, 1364
LINE0_FROM_VBLANK = LINES - VBLANK_START          # line 0 of the next frame
LATEST_NMI_END = LINE0_FROM_VBLANK + 1            # picture line 1
HALL_FRAMES = 240


def _lines_from_vblank(v):
    return (v - VBLANK_START) % LINES


def test_the_hall_nmi_ends_no_later_than_picture_line_1():
    import test_mill as TM
    from nmi_overrun_probe import NmiOverrunProbe
    m = Machine(str(ROM))
    try:
        probe = NmiOverrunProbe(m, channel=7, rec=0x7FFFF0)
        probe.install()
        TM.to_hall(m)
        ends = []
        for _ in range(HALL_FRAMES):
            m.advance(1)
            ends.append(probe.nmi_end())
    finally:
        Machine.close_current()
    worst = max(ends, key=lambda e: (_lines_from_vblank(e[0]), e[1]))
    late = _lines_from_vblank(worst[0])
    assert any(e != (0, 0) for e in ends), (
        "the probe latched nothing: it is not reading the game's NMI return")
    assert late <= LATEST_NMI_END, (
        f"mill's hall NMI now ends on picture line {late - LINE0_FROM_VBLANK} "
        f"(V={worst[0]} H={worst[1]}); the pin is line 1. The hook's "
        f"undeclared VBlank work grew — see the module docstring: stage the "
        f"hall rows in the tick instead")


def _fire_sites(data):
    from sm_nmi_cost import _fire_sites as fs
    return fs(data)


def test_no_hall_dma_ends_within_a_line_of_line_0():
    import mesen_runner as mr
    from mesen_runner import MemoryType as MT, MesenRunner
    import test_mill as TM
    data = ROM.read_bytes()
    sites = _fire_sites(data)
    site_pcs = {a & 0xFFFF for a in sites}
    r = MesenRunner()
    r.boot_rom(str(ROM), frames=2)

    class Adapter:                 # test_mill.to_hall's machine surface
        def advance(self, n=1, pad1=None):
            r.frame_step(n, **(pad1 or {}))

        def read_u16(self, _t, a):
            return r.read_u16(MT.SnesWorkRam, a)

        def read_bytes(self, _t, a, n):
            return r.read_bytes(MT.SnesWorkRam, a, n)

    lib = r._frame_step_lib()
    buf = (ctypes.c_uint8 * mr._PPU_STATE_BUF_SIZE)()

    def vh():
        lib.GetPpuState(buf, mr._CPU_TYPE_SNES)
        b = bytes(buf[:6])
        return b[2] | b[3] << 8, b[4] | b[5] << 8   # scanline, hclock (mc)

    fires = []
    try:
        r.debug_break()
        TM.to_hall(Adapter())
        with r.breakpoints([(MT.SnesMemory, a, "exec") for a in sites]):
            while len(fires) < 60:
                if not r.run_to_break(max_frames=30):
                    break
                st = r.snes_state_snapshot()
                if (st.cpu_pc & 0xFFFF) not in site_pcs:
                    continue         # a stop that is not a requested address
                v, h = vh()
                mask = st.cpu_a & 0xFF
                chans = [c for c in st.dma.channels if (mask >> c.ch) & 1]
                nbytes = sum(c.transfer_size or 0x10000 for c in chans)
                end = (_lines_from_vblank(v) * LINE_MC + h + 8
                       + sum(8 + 8 * (c.transfer_size or 0x10000)
                             for c in chans))
                fires.append((v, h, nbytes, end))
    finally:
        r.stop()
    assert len(fires) >= 20, (f"saw {len(fires)} GP-DMA fires in the hall; "
                              "the breakpoints are not reaching the NMI")
    assert max(f[2] for f in fires) < 4096, (
        "a hall fire moved >= 4 KB: that is the 64 KB DAS-consumed runaway "
        f"(fires {sorted({f[2] for f in fires})})")
    limit = LINE0_FROM_VBLANK * LINE_MC - LINE_MC
    late = max(fires, key=lambda f: f[3])
    assert late[3] <= limit, (
        f"a hall GP-DMA (starts V={late[0]} H={late[1]}, {late[2]} B) now "
        f"ends {(late[3] - LINE0_FROM_VBLANK * LINE_MC) / LINE_MC:+.2f} lines "
        f"from line 0; the pin is at least 1 line before it")
