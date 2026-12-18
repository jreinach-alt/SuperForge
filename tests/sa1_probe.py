#!/usr/bin/env python3
"""sa1_probe.py — boot sa1_demo under ONE console region and report what both
CPUs did. A helper for `tests/test_sa1_demo.py`, not a test module.

A separate process for the same reason as `tests/region_probe.py`: the region
is applied once per process, so NTSC and PAL cannot share one. Windows are
REAL seconds off the master clock, never frame counts.

    SF_REGION=pal python3 tests/sa1_probe.py '<json spec>'

Spec keys: rom, map, warm_s, seconds, frames (consecutive screenshots per
mode), shots (optional: a directory for the self-check HUD screenshots).
Prints one `SFSA1 {json}` line:

  sig            the SA-1's boot record (hex), read from I-RAM
  iram_sin/rom_sin, iram_code   the bytes the SA-1's DMA put in I-RAM
  diag           the sa1 feature's diagnostic record (WRAM), after the run
  modes.sa1/.cpu per mode: images presented in the window (CHR changes, read
                 from VRAM every frame), frames, real seconds, BUSY frames
                 (sampled every frame: the SA-1's mailbox has a call in
                 flight / the S-CPU's kernel block has rows left to draw),
                 one consistent snapshot (front bitmap, CHR, angle), and
                 `screens`: `frames` CONSECUTIVE frames' 128x128 rotozoom
                 block as palette indices, read off the screenshots
  check          the conversion self-check: its WRAM tallies and the HUD
                 cells it wrote, after the boot-time automatic check, after
                 an X press in S-CPU mode, and after a run whose VRAM and
                 BW-RAM were corrupted on purpose while it was in progress
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))

MASTER_HZ = {"ntsc": 21_477_270, "pal": 21_281_370}
MT_IRAM = 27            # Mesen2 MemoryType::Sa1InternalRam
CHR_BYTES = 8192        # 256 4bpp tiles
HALF = 4096
K_ROWS = 4              # sa1d_rz.asm's kernel-block offset
MB_CALL, MB_DONE = 4, 6  # sa1.asm's mailbox offsets
BLOCK_X, BLOCK_Y = 64, 48   # the bitmap's screen position (sa1d.inc: tile 8, 6)
SHOT_Y0 = 7             # Mesen's 239-line capture: active line 0 is row 7
HUD_ROW_CK, HUD_LBL_C, HUD_CK_C0 = 5, 2, 17   # play.asm's self-check line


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
    from PIL import Image
    import gen_sa1_demo_assets as ref

    spec = json.loads(sys.argv[1])
    region = os.environ.get("SF_REGION", "").strip().lower()
    hz = MASTER_HZ.get(region)
    if hz is None:
        raise SystemExit("sa1_probe: SF_REGION must be ntsc or pal")
    jmap = json.loads((SUPERFORGE / spec["map"]).read_text())
    a = {n: _sym(jmap, n)["start"] for n in (
        "ES_I_SA1_SIG", "ES_I_SA1D_SIN", "ES_I_SA1D_CODE", "ES_I_SA1D_K",
        "ES_I_SA1_MBOX", "ES_SA1D_KC", "ES_SA1_DIAG", "ES_V_TEXT_MAP",
        "ES_B_SA1D_BMP0", "ES_B_SA1D_BMP1", "ES_V_SA1D_CHR0", "ES_V_SA1D_CHR1",
        "US_PHASE", "US_FRONT", "US_ENG", "US_CHK_REQ", "US_CHK_RUNS",
        "US_CHK_FAILS", "US_CHK_TILES")}
    sz_code = _sym(jmap, "ES_I_SA1D_CODE")["size"]
    rom_sin = _sym(jmap, "ES_R_SA1D_SIN_ROM")
    WR, VR, BW = (MemoryType.SnesWorkRam, MemoryType.SnesVideoRam,
                  MemoryType.SnesSaveRam)

    m = M.Machine(str(SUPERFORGE / spec["rom"]))
    lib = m._lib

    def clock():
        buf = (ctypes.c_uint8 * _mr._SNES_STATE_BUF_BYTES)()
        lib.GetConsoleState(ctypes.cast(buf, ctypes.c_void_p),
                            _mr._CONSOLE_TYPE_SNES)
        return int.from_bytes(bytes(buf)[0:8], "little")

    def word(addr):
        return int.from_bytes(m.read_bytes(WR, addr, 2), "little")

    def iword(addr):
        return int.from_bytes(m.read_bytes(MT_IRAM, addr, 2), "little")

    def chr_addr(s):
        return a[f"ES_V_SA1D_CHR{s}"] * 2

    def chr_bytes(s):
        return m.read_bytes(VR, chr_addr(s), CHR_BYTES)

    def run_for(secs, pad=None):
        start = clock()
        while (clock() - start) / hz < secs:
            m.advance(1, pad1=pad)

    def busy_now():
        """Is the CPU now drawing mid-image? SA-1: its mailbox has a call
        the SA-1 has not published done. S-CPU: its kernel block has rows
        left (cpu_slice loads 128 and rz_rows counts it down to 0)."""
        if word(a["US_ENG"]):
            mb = a["ES_I_SA1_MBOX"]
            return iword(mb + MB_CALL) != iword(mb + MB_DONE)
        return word(a["ES_SA1D_KC"] + K_ROWS) != 0

    def window(secs):
        """Count images PRESENTED: each image is converted into one of the
        two CHR sets, so the pair's first halves change once per image."""
        start, f0 = clock(), m.ppu_frame_count()
        last, images, busy = None, 0, 0
        while (clock() - start) / hz < secs:
            m.advance(1)
            busy += busy_now()
            h = hashlib.md5(
                m.read_bytes(VR, chr_addr(0), HALF)
                + m.read_bytes(VR, chr_addr(1), HALF)).digest()
            if last is not None and h != last:
                images += 1
            last = h
        return dict(images=images, frames=m.ppu_frame_count() - f0,
                    busy=busy, real_s=(clock() - start) / hz)

    def snapshot():
        """One consistent instant: no present in flight (so the CHR is the
        whole front bitmap, converted into CHR set `front`, which is the set
        on screen) — the front bitmap is then stable."""
        for _ in range(120):
            m.advance(1)
            if word(a["US_PHASE"]) == 0:
                front = word(a["US_FRONT"])
                bmp = a["ES_B_SA1D_BMP1"] if front else a["ES_B_SA1D_BMP0"]
                bitmap = m.read_bytes(BW, bmp, 8192)
                chr_now = chr_bytes(front)
                if word(a["US_PHASE"]) == 0 and word(a["US_FRONT"]) == front:
                    return dict(front=front, bitmap=bitmap.hex(),
                                chr=chr_now.hex(),
                                k_ang=m.read_bytes(MT_IRAM,
                                                   a["ES_I_SA1D_K"], 1)[0])
        raise SystemExit("sa1_probe: no idle present in 120 frames")

    # The screen's colours -> palette index (Mesen expands 5 bits as
    # c << 3 | c >> 2; nearest colour, cached, absorbs any filter rounding).
    pal_rgb = [tuple((((c >> s) & 31) << 3) | (((c >> s) & 31) >> 2)
                     for s in (0, 5, 10)) for c in ref.palette()]
    near: dict = {}

    def index_of(p):
        if p not in near:
            near[p] = min(range(16), key=lambda i: sum(
                (p[k] - pal_rgb[i][k]) ** 2 for k in range(3)))
        return near[p]

    tmp = Path(tempfile.mkdtemp(prefix="sa1_probe_"))

    def screens(n):
        """n CONSECUTIVE frames (a screenshot costs exactly one frame), each
        the bitmap block as 128x128 palette indices (hex)."""
        out = []
        for i in range(n):
            p = tmp / f"f{i:02d}.png"
            m.take_screenshot(str(p))
            img = Image.open(p).convert("RGB")
            px = img.load()
            out.append(bytes(index_of(px[BLOCK_X + x, SHOT_Y0 + BLOCK_Y + y])
                             for y in range(128) for x in range(128)).hex())
            p.unlink()
        return out

    def check_state():
        cells = m.read_bytes(VR, (a["ES_V_TEXT_MAP"] + HUD_ROW_CK * 32) * 2,
                             64)
        line = "".join(chr(32 + (cells[2 * c] | (cells[2 * c + 1] & 3) << 8)
                           % 96) for c in range(32))
        return dict(runs=word(a["US_CHK_RUNS"]),
                    fails=word(a["US_CHK_FAILS"]),
                    tiles=word(a["US_CHK_TILES"]), hud=line)

    def shot(name):
        # a check lifts its forced blank mid-frame: let a whole frame pass
        # (always, so the run is the same with or without screenshots)
        m.advance(3)
        if spec.get("shots"):
            m.take_screenshot(str(Path(spec["shots"]) / f"{region}_{name}.png"))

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
               modes={}, check={})
    run_for(spec["warm_s"])
    # the automatic check (the 8th image) has run by now, in SA-1 mode
    out["check"]["auto"] = check_state()
    shot("hud_sa1")
    out["modes"]["sa1"] = dict(eng=word(a["US_ENG"]),
                               **window(spec["seconds"]), **snapshot(),
                               screens=screens(spec["frames"]))
    m.advance(2, pad1={"a": True})              # switch at the next image
    run_for(spec["warm_s"])
    out["modes"]["cpu"] = dict(eng=word(a["US_ENG"]),
                               **window(spec["seconds"]), **snapshot(),
                               screens=screens(spec["frames"]))

    # ---- the self-check on demand, in S-CPU mode: X held past one tick ----
    runs0 = word(a["US_CHK_RUNS"])
    m.advance(30, pad1={"x": True})
    for _ in range(120):
        if word(a["US_CHK_RUNS"]) != runs0:
            break
        m.advance(1)
    out["check"]["x"] = check_state()
    shot("hud_match")

    # ---- the self-check must SEE a difference: corrupt mid-check --------
    # Request a check, then wait until it is IN PROGRESS (the request is
    # consumed at its start; the run count moves at its end). It walks the
    # tiles in order, 256 in 16 frames, so tiles 200, 201 and 250 are still
    # ahead of it: flip a word in two on-screen CHR tiles and one byte of
    # the front bitmap under tile 250. Exactly 3 tiles must then differ.
    runs0 = word(a["US_CHK_RUNS"])
    m.write_bytes(WR, a["US_CHK_REQ"], b"\x01\x00")
    for _ in range(120):
        m.advance(1)
        if word(a["US_CHK_REQ"]) == 0 and word(a["US_CHK_RUNS"]) == runs0:
            break
    else:
        raise SystemExit("sa1_probe: the requested check never started")
    front = word(a["US_FRONT"])
    for t in (200, 201):
        at = chr_addr(front) + t * 32 + 6
        v = m.read_bytes(VR, at, 2)
        m.write_bytes(VR, at, bytes(b ^ 0xFF for b in v))
    bmp = a["ES_B_SA1D_BMP1"] if front else a["ES_B_SA1D_BMP0"]
    at = bmp + 15 * 512 + 3 * 64 + 10 * 4 + 1     # tile (10, 15), row 3
    m.write_bytes(BW, at, bytes([m.read_bytes(BW, at, 1)[0] ^ 0x21]))
    for _ in range(120):
        m.advance(1)
        if word(a["US_CHK_RUNS"]) != runs0:
            break
    out["check"]["corrupt"] = check_state()
    shot("hud_mismatch")
    out["diag"] = m.read_bytes(WR, a["ES_SA1_DIAG"], 12).hex()
    m.close()
    print("SFSA1 " + json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
