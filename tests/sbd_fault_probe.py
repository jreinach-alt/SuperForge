#!/usr/bin/env python3
"""sbd_fault_probe.py — run the BOOSTED sa1_boost_demo, then patch its ROM
while it runs so the SA-1 fails, and report what the game did about it. A
helper for `tests/test_sa1_boost_demo.py::test_a_failed_update_is_never_published`.

Four faults, each patched into PRG ROM (the emulator's copy). The first two
are patched after the game has published a few hundred updates, so a stale
publish would show:

  refuse  boost_frame's `jsr sa1_call` is re-pointed at sa1_call's REFUSAL
          tail (lda #SA1_DF_BUSY / tsb / inc / sec / rts — what sa1_call
          runs when a job is still in flight). The next kick is refused.
  hang    the game update's first instruction becomes `bra *` ($80 $FE):
          the next update the SA-1 starts never finishes, so boost_frame's
          frame bound (BST_TIMEOUT) has to fire.

The other two are patched BEFORE the first frame, so boost never gets going:

  boot    the SA-1 reset handler becomes `bra *`: the SA-1 never signs in,
          sa1_boot times out, boost_init stops boost (BST_STOP_BOOT).
  init    the scene's `init` (the update's one-time setup job on the SA-1)
          becomes `bra *`: sa1_wait times out in boost_run (BST_STOP_RUN).

    SF_REGION=ntsc python3 tests/sbd_fault_probe.py '<json spec>'

Spec keys: rom, lbl, map, fault, warm (frames before the patch), after
(frames after it). Prints one `SFSBDF {json}` line:
  oam_changes  how many frames' OAM differed from the frame before, after
               the patch (one in-flight update may still publish: <= 1)
  oam_is_state the final OAM equals tools/sbd_reference.py's image of the
               spark state read from BW-RAM — the screen shows the last
               update that FINISHED, not an older buffer
  stop, skip   boost's WRAM record (BST_STOP, BST_SKIP)
  diag         the sa1 diagnostic record (12 bytes, hex)
  row4, row5   the HUD's diagnostic rows, read back from the BG3 tilemap
  front        the published-image selector (BST_FRONT): 0 = never published
  parked       every one of the 128 OAM entries is off-screen (Y = $F0):
               nothing was drawn, let alone published
  frames       the S-CPU's frame counter (ES_SM_FRAME) at mid-run and at the
               end: the main loop must keep running after boost stops
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))

MT_IRAM = 27            # Mesen2 MemoryType::Sa1InternalRam
SBD_MAX = 128


def main() -> int:
    import machine as M
    from mesen_runner import MemoryType as MT
    import sbd_reference as R

    spec = json.loads(sys.argv[1])
    if os.environ.get("SF_REGION", "").strip().lower() not in ("ntsc", "pal"):
        raise SystemExit("sbd_fault_probe: SF_REGION must be ntsc or pal")
    lbl: dict[str, list[int]] = {}
    for line in (SUPERFORGE / spec["lbl"]).read_text().splitlines():
        _, a, n = line.split()
        lbl.setdefault(n.lstrip("."), []).append(int(a, 16))

    def label(name):
        (a,) = set(lbl[name])               # one site, or the patch is a guess
        assert a >> 16 == 0, f"{name} is not in bank $00"
        return a & 0xFFFF

    def rom_off(addr):                      # LoROM-style bank $00 CODE
        return addr - 0x8000

    jm = json.loads((SUPERFORGE / spec["map"]).read_text())
    sym = {p["sym"]: p for pool in [jm["globals"]] + [
        s["placements"] for s in jm["scenes"].values()] for p in pool}
    page = sym["ES_I_BOOST_PAGE"]["start"]
    rom = (SUPERFORGE / spec["rom"]).read_bytes()

    # ---- the patch, located and checked against the shipped bytes --------
    if spec["fault"] == "refuse":
        call, frame = label("sa1_call"), label("boost_frame")
        upd, enter = label("update"), label("sa1x_boost_enter")
        # sa1_call: pha / lda CALL / cmp DONE / beq @free / pla / lda #FLAG
        assert rom[rom_off(call)] == 0x48 and rom[rom_off(call) + 7] == 0xF0
        assert rom[rom_off(call) + 9] == 0x68 and rom[rom_off(call) + 10] == 0xA9
        refusal = call + 10
        kick = bytes([0xA2, upd & 0xFF, upd >> 8, 0xA9, enter & 0xFF,
                      enter >> 8, 0x20, call & 0xFF, call >> 8])
        body = rom[rom_off(frame):rom_off(frame) + 256]
        assert body.count(kick) == 1, "boost_frame's kick moved"
        at = rom_off(frame) + body.index(kick) + 7
        patch = bytes([refusal & 0xFF, refusal >> 8])
    elif spec["fault"] == "hang":
        at = rom_off(label("update"))
        patch = bytes([0x80, 0xFE])         # bra * (the SA-1 spins forever)
    elif spec["fault"] in ("boot", "init"):
        # the SA-1's reset handler, or the scene's one-time init job
        at = rom_off(label({"boot": "sa1_reset_handler",
                            "init": "init"}[spec["fault"]]))
        patch = bytes([0x80, 0xFE])         # bra *
    else:
        raise SystemExit(f"unknown fault {spec['fault']!r}")

    m = M.Machine(str(SUPERFORGE / spec["rom"]))
    ctl = sym["ES_BST_CTL"]["start"]

    def wword(a):
        return int.from_bytes(m.read_bytes(MT.SnesWorkRam, a, 2), "little")

    def oam():
        return bytes(m.read_bytes(MT.SnesSpriteRam, 0, 544))

    early = spec["fault"] in ("boot", "init")     # patched before frame 1
    if early:
        m.write_bytes(MT.SnesPrgRom, at, patch)
        assert bytes(m.read_bytes(MT.SnesPrgRom, at, 2)) == patch
    if not early:
        m.advance(spec.get("warm", 300))
    before = dict(stop=wword(ctl + 14), skip=wword(ctl + 12),
                  upd=int.from_bytes(m.read_bytes(
                      MT_IRAM, page + sym["US_UPD"]["start"], 2), "little"))
    if not early:
        m.write_bytes(MT.SnesPrgRom, at, patch)
        assert bytes(m.read_bytes(MT.SnesPrgRom, at, 2)) == patch
    last, changes = oam(), 0
    frames = []
    after = spec.get("after", 150)
    for i in range(after):
        m.advance(1)
        o = oam()
        changes += o != last
        last = o
        if i == after // 2:
            frames.append(wword(sym["ES_SM_FRAME"]["start"]))
    frames.append(wword(sym["ES_SM_FRAME"]["start"]))

    def pword(name):
        return int.from_bytes(m.read_bytes(
            MT_IRAM, page + sym[name]["start"], 2), "little")

    def block(name):
        raw = m.read_bytes(MT.SnesSaveRam, sym[name]["start"], 2 * SBD_MAX)
        return [int.from_bytes(raw[2 * i:2 * i + 2], "little")
                for i in range(SBD_MAX)]

    n = pword("US_N")
    st = dict(px=block("US_PX"), py=block("US_PY"),
              vx=[R.s16(v) for v in block("US_VX")],
              vy=[R.s16(v) for v in block("US_VY")])
    # (an early fault leaves the update state unwritten: there is no image
    # to compare with, and `parked` is the check instead)
    image = None if early else (
        R.oam_image(st, n) + bytes([0, 0xF0, 0, 0]) * (SBD_MAX - n)
        + bytes(32))

    tmap = sym["ES_V_TEXT_MAP"]["start"]

    def hud_row(row):
        cells = m.read_bytes(MT.SnesVideoRam, (tmap + row * 32) * 2, 64)
        return "".join(chr(32 + (cells[2 * c] | (cells[2 * c + 1] & 3) << 8)
                           % 96) for c in range(32))

    out = dict(fault=spec["fault"], patched=at, before=before, n=n,
               upd_after=pword("US_UPD"), oam_changes=changes,
               oam_is_state=last == image,
               stop=wword(ctl + 14), skip=wword(ctl + 12),
               busy=wword(ctl + 2), front=wword(ctl), frames=frames,
               parked=all(last[4 * i + 1] == 0xF0 for i in range(SBD_MAX)),
               diag=m.read_bytes(MT.SnesWorkRam, sym["ES_SA1_DIAG"]["start"],
                                 12).hex(),
               row4=hud_row(4), row5=hud_row(5))
    if spec.get("shot"):
        m.screenshot(spec["shot"])
    m.close()
    print("SFSBDF " + json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
