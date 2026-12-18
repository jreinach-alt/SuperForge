#!/usr/bin/env python3
"""sa1_probe.py — boot sa1_demo under ONE console region and report what both
CPUs did. A helper for `tests/test_sa1_demo.py`, not a test module.

A separate process for the same reason as `tests/region_probe.py`: the region
is applied once per process, so NTSC and PAL cannot share one. Windows are
REAL seconds off the master clock, never frame counts.

    SF_REGION=pal python3 tests/sa1_probe.py '<json spec>'

Spec keys: rom, map, warm_s, seconds. Prints one `SFSA1 {json}` line:

  sig            the SA-1's boot record (hex), read from I-RAM
  iram_sin/rom_sin, iram_code   the bytes the SA-1's DMA put in I-RAM
  modes.sa1/.cpu per mode: images presented in the window (CHR changes, read
                 from VRAM every frame), frames, real seconds, and one
                 consistent snapshot: the front bitmap (BW-RAM), the CHR
                 (VRAM), the angle in flight
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import sys
from pathlib import Path

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))

MASTER_HZ = {"ntsc": 21_477_270, "pal": 21_281_370}
MT_IRAM = 27            # Mesen2 MemoryType::Sa1InternalRam
CHR_BYTES = 8192        # 256 4bpp tiles
HALF = 4096


def _sym(jmap, name):
    for pool in [jmap["globals"]] + [s["placements"]
                                     for s in jmap["scenes"].values()]:
        for p in pool:
            if p["sym"] == name:
                return p
    raise KeyError(f"{name} is not in the emitted map")


def main() -> int:
    import machine as M
    import mesen_runner as _mr
    from mesen_runner import MemoryType

    spec = json.loads(sys.argv[1])
    region = os.environ.get("SF_REGION", "").strip().lower()
    hz = MASTER_HZ.get(region)
    if hz is None:
        raise SystemExit("sa1_probe: SF_REGION must be ntsc or pal")
    jmap = json.loads((SUPERFORGE / spec["map"]).read_text())
    a = {n: _sym(jmap, n)["start"] for n in (
        "ES_I_SA1_SIG", "ES_I_SA1D_SIN", "ES_I_SA1D_CODE", "ES_I_SA1D_K",
        "ES_B_SA1D_BMP0", "ES_B_SA1D_BMP1", "ES_V_SA1D_CHR0", "ES_V_SA1D_CHR1",
        "US_PHASE", "US_FRONT", "US_ENG")}
    sz_code = _sym(jmap, "ES_I_SA1D_CODE")["size"]
    rom_sin = _sym(jmap, "ES_R_SA1D_SIN_ROM")

    m = M.Machine(str(SUPERFORGE / spec["rom"]))
    lib = m._lib

    def clock():
        buf = (ctypes.c_uint8 * _mr._SNES_STATE_BUF_BYTES)()
        lib.GetConsoleState(ctypes.cast(buf, ctypes.c_void_p),
                            _mr._CONSOLE_TYPE_SNES)
        return int.from_bytes(bytes(buf)[0:8], "little")

    def word(addr):
        return int.from_bytes(m.read_bytes(MemoryType.SnesWorkRam, addr, 2),
                              "little")

    def chr_bytes(s):
        return m.read_bytes(MemoryType.SnesVideoRam,
                            a[f"ES_V_SA1D_CHR{s}"] * 2, CHR_BYTES)

    def run_for(secs, pad=None):
        start = clock()
        while (clock() - start) / hz < secs:
            m.advance(1, pad1=pad)

    def window(secs):
        """Count images PRESENTED: each image is converted into one of the
        two CHR sets, so the pair's first halves change once per image."""
        start, f0 = clock(), m.ppu_frame_count()
        last, images = None, 0
        while (clock() - start) / hz < secs:
            m.advance(1)
            h = hashlib.md5(
                m.read_bytes(MemoryType.SnesVideoRam,
                             a["ES_V_SA1D_CHR0"] * 2, HALF)
                + m.read_bytes(MemoryType.SnesVideoRam,
                               a["ES_V_SA1D_CHR1"] * 2, HALF)).digest()
            if last is not None and h != last:
                images += 1
            last = h
        return dict(images=images, frames=m.ppu_frame_count() - f0,
                    real_s=(clock() - start) / hz)

    def snapshot():
        """One consistent instant: no present in flight (so the CHR is the
        whole front bitmap, converted into CHR set `front`, which is the set
        on screen) — the front bitmap is then stable."""
        for _ in range(120):
            m.advance(1)
            if word(a["US_PHASE"]) == 0:
                front = word(a["US_FRONT"])
                bmp = a["ES_B_SA1D_BMP1"] if front else a["ES_B_SA1D_BMP0"]
                bitmap = m.read_bytes(MemoryType.SnesSaveRam, bmp, 8192)
                chr_now = chr_bytes(front)
                if word(a["US_PHASE"]) == 0 and word(a["US_FRONT"]) == front:
                    return dict(front=front, bitmap=bitmap.hex(),
                                chr=chr_now.hex(),
                                k_ang=m.read_bytes(MT_IRAM,
                                                   a["ES_I_SA1D_K"], 1)[0])
        raise SystemExit("sa1_probe: no idle present in 120 frames")

    # boot: the SA-1 signs in before the scene is entered
    for _ in range(60):
        m.advance(1)
        sig = m.read_bytes(MT_IRAM, a["ES_I_SA1_SIG"], 8)
        if sig[7] == 0xA5:
            break
    out = dict(region=region, rom_md5=m.rom_md5, sig=sig.hex(),
               iram_sin=m.read_bytes(MT_IRAM, a["ES_I_SA1D_SIN"], 512).hex(),
               rom_sin_ofs=rom_sin["start"],
               iram_code=m.read_bytes(MT_IRAM, a["ES_I_SA1D_CODE"],
                                      sz_code).hex(),
               modes={})
    run_for(spec["warm_s"])
    out["modes"]["sa1"] = dict(eng=word(a["US_ENG"]),
                               **window(spec["seconds"]), **snapshot())
    m.advance(2, pad1={"a": True})              # switch at the next image
    run_for(spec["warm_s"])
    out["modes"]["cpu"] = dict(eng=word(a["US_ENG"]),
                               **window(spec["seconds"]), **snapshot())
    m.close()
    print("SFSA1 " + json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
