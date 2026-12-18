#!/usr/bin/env python3
"""sa1_cc_timeout_probe.py — boot a COPY of sa1_demo whose conversion-ready
wait can never succeed, and report what the demo did about it. A helper for
`tests/test_sa1_demo.py::test_a_conversion_ready_timeout_still_presents`.

The copy is the built ROM with ONE byte changed: sa1_cc1_open's `and #$20`
(the SFR bit 5 test) becomes `and #$00`, so the flag can never be seen —
the flag-gated-on-SIE.5 hardware case. The conversion itself still runs
(the SA-1 armed it, CDMA/DDA are written), so a DMA that runs anyway must
deliver the right tiles.

    SF_REGION=ntsc python3 tests/sa1_cc_timeout_probe.py '<json spec>'

Spec keys: rom, lbl, map, frames. Prints one `SFCCTO {json}` line:
  patched     the byte offset patched
  diag        the sa1 diagnostic record (12 bytes, hex)
  hud_diag    HUD row 3 (the diag fields) as read back from the BG3 tilemap
  hud_check   HUD row 5 (the self-check line), likewise
  check       the WRAM tallies (runs, fails, tiles)
  hook_end/nmi_end  [min, max] scanline the present's hook / the whole NMI
                    ended on, over `n` present VBlanks (exec breakpoints on
                    sm_nmi_hook's entry and final rts; a read breakpoint on
                    the core's RDNMI ack)
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))

HUD_ROW_DG, HUD_ROW_CK = 3, 5


def main() -> int:
    from mesen_runner import MesenRunner, MemoryType as MT

    spec = json.loads(sys.argv[1])
    lbl = {}
    for line in (SUPERFORGE / spec["lbl"]).read_text().splitlines():
        _, a, n = line.split()
        lbl.setdefault(n.lstrip("."), int(a, 16))
    jm = json.loads((SUPERFORGE / spec["map"]).read_text())
    syms = {p["sym"]: p["start"] for pool in [jm["globals"]] + [
        s["placements"] for s in jm["scenes"].values()] for p in pool}

    rom = bytearray((SUPERFORGE / spec["rom"]).read_bytes())
    at = (lbl["sa1_cc1_open"] & 0xFFFF) - 0x8000      # bank-0 CODE offset
    window = bytes(rom[at:at + 40])
    i = window.index(bytes([0xAD, 0x00, 0x23, 0x29, 0x20]))  # lda $2300; and #$20
    rom[at + i + 4] = 0x00
    tmp = Path(tempfile.mkdtemp(prefix="sa1_ccto_")) / "sa1_demo_ccto.sfc"
    tmp.write_bytes(rom)

    hook = lbl["sm_nmi_hook"] & 0xFFFF
    assert rom[hook - 0x8000 + 6] == 0x60, "sm_nmi_hook is no longer jsr;jsr;rts"
    hook_end = hook + 6

    r = MesenRunner()
    r.boot_rom(str(tmp), frames=150)

    def w(sym):
        return r.read_u16(MT.SnesWorkRam, syms[sym])

    r.debug_resume()
    r.wait_frames(spec["frames"])

    def hud_row(row):
        cells = r.read_bytes(MT.SnesVideoRam,
                             (syms["ES_V_TEXT_MAP"] + row * 32) * 2, 64)
        return "".join(chr(32 + (cells[2 * c] | (cells[2 * c + 1] & 3) << 8)
                           % 96) for c in range(32))

    out = dict(patched=at + i + 4,
               diag=r.read_bytes(MT.SnesWorkRam, syms["ES_SA1_DIAG"], 12).hex(),
               hud_diag=hud_row(HUD_ROW_DG), hud_check=hud_row(HUD_ROW_CK),
               check=dict(runs=w("US_CHK_RUNS"), fails=w("US_CHK_FAILS"),
                          tiles=w("US_CHK_TILES")),
               skips=w("US_SKIPS"))

    r.set_breakpoints([(MT.SnesMemory, hook, "exec"),
                       (MT.SnesMemory, hook_end, "exec"),
                       (MT.SnesMemory, 0x4210, "read")])
    present, he, ne = None, [], []
    while len(ne) < 12:
        if not r.run_to_break(max_frames=120):
            break
        pc = r.snes_state_snapshot().cpu_pc
        line = r._ppu_scanline()
        if pc == hook:
            present = w("US_PHASE") in (1, 2)
        elif pc == hook_end:
            if present:
                he.append(line)
        else:
            if present:
                ne.append(line)
            present = None
    r.set_breakpoints([])
    out["n"] = len(ne)
    out["hook_end"] = [min(he), max(he)] if he else None
    out["nmi_end"] = [min(ne), max(ne)] if ne else None
    r.stop()
    print("SFCCTO " + json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
