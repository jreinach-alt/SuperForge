"""sa1_demo — a second CPU on the cart (docs/notes/sa1.md), verified from emulator
state on BOTH console regions.

Every assertion reads an output region:
  * I-RAM       the SA-1's boot record (a maths-unit product the S-CPU has no
                way to compute in hardware: the maths unit is an SA-1-side
                port) and the bytes its DMA unit copied from ROM
  * BW-RAM      the front bitmap, compared EXACTLY with an independent Python
                re-render of the kernel (tools/gen_sa1_demo_assets.py)
  * VRAM        the CHR the character-conversion DMA produced, compared with
                Python's planar encoding of that re-render — written from the
                PPU's tile format, not from the SA-1's conversion algorithm
  * VRAM again  images presented per REAL second, counted off the CHR, in
                each mode — the speed-up is measured, never a constant; and
                the pure-compute ratio from per-frame busy samples (the
                SA-1's mailbox, the S-CPU's kernel block)
  * the SCREEN  16 consecutive frames per CPU per region: every frame's
                128x128 block is exactly ONE angle's render — no frame ever
                shows half of one image over half of another
  * ROM/I-RAM   the SA-1's copy of the kernel equals the ROM bytes between
                the rz_rows / rz_rows_end labels (build/sa1_demo.lbl)
  * WRAM, VRAM  the self-check (the console run's decisive readout): MATCH
                on an honest run; on a run corrupted on purpose, exactly the
                corrupted tiles counted and MISMATCH on the HUD; and the
                diagnostic record: no bounded wait ever timed out

The probe runs as a subprocess per region (tests/sa1_probe.py).

BUILD FIRST: `make sa1_demo` (AGENTS.md).
"""
from __future__ import annotations

import functools
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "tools"))
import gen_sa1_demo_assets as ref  # noqa: E402

ROM = SUPERFORGE / "build" / "sa1_demo.sfc"
LBL = SUPERFORGE / "build" / "sa1_demo.lbl"
PROBE = SUPERFORGE / "tests" / "sa1_probe.py"
CCTO_PROBE = SUPERFORGE / "tests" / "sa1_cc_timeout_probe.py"
SPEC = dict(rom="build/sa1_demo.sfc", map="build/sa1d/symbol_map.json",
            warm_s=1.5, seconds=4.0, frames=16,
            shots=os.environ.get("SA1_PROBE_SHOTS", ""))
SIG_A, SIG_B, BOOT_MSG = -123, 77, 0x05


def _probe(region: str) -> dict:
    if not ROM.exists():
        pytest.fail(f"{ROM} is not built — run `make sa1_demo` first")
    r = subprocess.run(
        [sys.executable, str(PROBE), json.dumps(SPEC)],
        capture_output=True, text=True, cwd=str(SUPERFORGE), timeout=900,
        env=dict(os.environ, SF_REGION=region))
    line = next((x for x in r.stdout.splitlines() if x.startswith("SFSA1 ")),
                None)
    if line is None:
        pytest.fail(f"{region} probe failed:\n{r.stdout}\n{r.stderr}")
    return json.loads(line[len("SFSA1 "):])


@pytest.fixture(scope="module")
def runs():
    return {r: _probe(r) for r in ("ntsc", "pal")}


@functools.lru_cache(maxsize=None)
def _render(angle: int) -> bytes:
    return ref.render(angle)


def _match_angle(bitmap: bytes, hint: int) -> int | None:
    """The angle whose Python render equals the bitmap EXACTLY, searching
    back from the angle now in flight (the front image is a few steps
    older), then the whole circle."""
    order = [(hint - d) & 255 for d in range(64)] + list(range(256))
    for a in order:
        if _render(a) == bitmap:
            return a
    return None


REGIONS = ("ntsc", "pal")


@pytest.mark.parametrize("region", REGIONS)
def test_the_sa1_signed_in_with_a_product_only_its_maths_unit_made(runs,
                                                                   region):
    sig = bytes.fromhex(runs[region]["sig"])
    assert sig[0:2] == b"S1", sig.hex()
    product = int.from_bytes(sig[2:6], "little")
    assert product == (SIG_A * SIG_B) & 0xFFFFFFFF, hex(product)
    assert sig[6] & 0x0F == BOOT_MSG        # CFR: the S-CPU's CCNT message
    assert sig[7] == 0xA5


@pytest.mark.parametrize("region", REGIONS)
def test_the_sa1_dma_copied_the_sine_table_and_the_kernel_into_iram(runs,
                                                                    region):
    rom = ROM.read_bytes()
    run = runs[region]
    ofs = run["rom_sin_ofs"]
    assert bytes.fromhex(run["iram_sin"]) == rom[ofs:ofs + 512]
    assert bytes.fromhex(run["iram_sin"]) == bytes(
        b for v in ref.sin_lut() for b in (v & 0xFFFF).to_bytes(2, "little"))
    code = bytes.fromhex(run["iram_code"])
    # the copy is EXACTLY the ROM bytes of rz_rows .. rz_rows_end, located by
    # the labelled twin (whose `cmp` proved it describes this ROM): bank $00,
    # LoROM, so file offset = address - $8000
    lbl = _labels()
    start, end = lbl["rz_rows"], lbl["rz_rows_end"]
    assert start >> 16 == 0 and 0x8000 <= start < end <= 0x10000
    n = end - start
    assert 32 <= n <= len(code), n
    assert code[:n] == rom[start - 0x8000:end - 0x8000]


def _labels() -> dict:
    if not LBL.exists():
        pytest.fail(f"{LBL} is not built — run `make sa1_demo` first")
    out = {}
    for line in LBL.read_text().splitlines():
        _, addr, name = line.split()
        out.setdefault(name.lstrip("."), int(addr, 16))
    return out


@pytest.mark.parametrize("region", REGIONS)
@pytest.mark.parametrize("mode", ("sa1", "cpu"))
def test_the_front_bitmap_is_the_kernels_exact_render(runs, region, mode):
    snap = runs[region]["modes"][mode]
    assert snap["eng"] == (1 if mode == "sa1" else 0)
    angle = _match_angle(bytes.fromhex(snap["bitmap"]), snap["k_ang"])
    assert angle is not None, (
        f"{region}/{mode}: the BW-RAM bitmap matches no angle's reference")


@pytest.mark.parametrize("region", REGIONS)
@pytest.mark.parametrize("mode", ("sa1", "cpu"))
def test_vram_holds_character_converted_tiles_of_the_render(runs, region,
                                                            mode):
    snap = runs[region]["modes"][mode]
    bitmap = bytes.fromhex(snap["bitmap"])
    angle = _match_angle(bitmap, snap["k_ang"])
    assert angle is not None
    want = ref.planar_4bpp(_render(angle))
    got = bytes.fromhex(snap["chr"])
    bad = [t for t in range(256) if got[t * 32:t * 32 + 32]
           != want[t * 32:t * 32 + 32]]
    assert not bad, f"{region}/{mode}: {len(bad)} tiles differ, first {bad[:8]}"
    # and the tiles are not the linear bitmap smuggled through
    assert got != bitmap
    # SENSITIVE to pixel order inside a byte: the texture's half-texel
    # samples leave many bytes with two different pixels, so a conversion
    # that took the left pixel from the HIGH nibble would not match
    mixed = sum(1 for b in bitmap if b >> 4 != b & 15)
    assert mixed >= 256, f"only {mixed} bytes carry two different pixels"
    swapped = bytes(((b & 15) << 4) | (b >> 4) for b in bitmap)
    assert ref.planar_4bpp(swapped) != want


@pytest.mark.parametrize("region", REGIONS)
def test_the_speed_up_is_measured_from_vram(runs, region):
    m = runs[region]["modes"]
    rate = {k: m[k]["images"] / m[k]["real_s"] for k in ("sa1", "cpu")}
    fpi = {k: m[k]["frames"] / max(1, m[k]["images"]) for k in ("sa1", "cpu")}
    print(f"\n{region}: SA-1 {rate['sa1']:.2f} images/s "
          f"({fpi['sa1']:.2f} frames/image), S-CPU {rate['cpu']:.2f} "
          f"images/s ({fpi['cpu']:.2f} frames/image), "
          f"speed-up {rate['sa1'] / rate['cpu']:.2f}x")
    assert m["cpu"]["images"] >= 3, "too few S-CPU images to time"
    assert rate["sa1"] > 2.5 * rate["cpu"], rate


@pytest.mark.parametrize("region", REGIONS)
def test_the_pure_compute_ratio_is_measured_from_the_busy_samples(runs,
                                                                  region):
    """The images/s figure is the PIPELINE's: S-CPU mode also holds off
    while each present runs, and the SA-1 idles from its job's end until
    the next poll. The compute alone: frames spent drawing per image,
    sampled every frame — the SA-1's mailbox has a call in flight, the
    S-CPU's kernel block has rows left."""
    m = runs[region]["modes"]
    bpi = {k: m[k]["busy"] / max(1, m[k]["images"]) for k in ("sa1", "cpu")}
    fpi = {k: m[k]["frames"] / max(1, m[k]["images"]) for k in ("sa1", "cpu")}
    print(f"\n{region}: compute frames/image SA-1 {bpi['sa1']:.2f} "
          f"(of {fpi['sa1']:.2f}), S-CPU {bpi['cpu']:.2f} "
          f"(of {fpi['cpu']:.2f}), compute ratio "
          f"{bpi['cpu'] / bpi['sa1']:.2f}x")
    assert 0 < bpi["sa1"] < fpi["sa1"]          # the SA-1 has idle frames
    assert 0 < bpi["cpu"] <= fpi["cpu"]
    assert bpi["cpu"] > 3 * bpi["sa1"], bpi


def _indices(bitmap: bytes) -> bytes:
    """A packed bitmap as one palette index per pixel, left pixel first."""
    return bytes(v for b in bitmap for v in (b & 15, b >> 4))


@functools.lru_cache(maxsize=None)
def _render_px(angle: int) -> bytes:
    return _indices(_render(angle))


@pytest.mark.parametrize("region", REGIONS)
@pytest.mark.parametrize("mode", ("sa1", "cpu"))
def test_no_frame_shows_a_torn_or_half_converted_image(runs, region, mode):
    """The user-visible invariant of the double-buffered present: every
    frame on screen is ONE whole image. 16 consecutive frames' 128x128
    block, read off the screenshots, must each equal exactly one angle's
    full render; a frame showing half of one image over half of another, or
    a half-converted set, matches none."""
    frames = runs[region]["modes"][mode]["screens"]
    assert len(frames) == 16
    seen = []
    for i, f in enumerate(frames):
        px = bytes.fromhex(f)
        hits = [a for a in range(256) if _render_px(a) == px]
        if not hits:
            top = [a for a in range(256) if _render_px(a)[:8192] == px[:8192]]
            bot = [a for a in range(256) if _render_px(a)[8192:] == px[8192:]]
            pytest.fail(f"{region}/{mode} frame {i}: matches no whole image "
                        f"(top half = angles {top[:4]}, bottom {bot[:4]})")
        seen.append(hits[0])
    # and the window saw the image change (not one frozen picture)
    assert len(set(seen)) >= 2, seen


@pytest.mark.parametrize("region", REGIONS)
def test_the_self_check_reports_match_and_catches_corruption(runs, region):
    """The console run's readout (docs/notes/sa1.md §9, H2). On an honest run it
    says MATCH: the automatic check (the 8th image, the SA-1 drawing) and
    one on an X press (the S-CPU drawing). Then a check corrupted on purpose
    while in progress — two on-screen CHR tiles, and one bitmap byte under
    a third — must count EXACTLY those 3 tiles and put MISMATCH on the HUD
    (read back from the BG3 tilemap in VRAM)."""
    c = runs[region]["check"]
    a, x, k = c["auto"], c["x"], c["corrupt"]
    assert a["runs"] >= 1 and a["fails"] == 0 and a["tiles"] == 0, a
    assert a["hud"][2:13] == "MATCH      ", a["hud"]
    assert x["runs"] == a["runs"] + 1, (a, x)
    assert x["fails"] == 0 and x["tiles"] == 0, x
    assert x["hud"][2:13] == "MATCH      ", x["hud"]
    assert x["hud"][17:31] == f"{x['runs']:04d} 0000 0000", x["hud"]
    assert k["runs"] == x["runs"] + 1, k
    assert k["tiles"] == 3 and k["fails"] == 1, k
    assert k["hud"][2:13] == "MISMATCH   ", k["hud"]
    assert k["hud"][17:31] == f"{k['runs']:04d} 0001 0003", k["hud"]


@pytest.mark.parametrize("region", REGIONS)
def test_no_hardware_wait_timed_out(runs, region):
    """The diagnostic record (the sa1 feature's WRAM): every bounded wait
    came in under its bound, no call was refused, no conversion abandoned —
    and the poll counts are the emulator's baseline for the console's."""
    d = bytes.fromhex(runs[region]["diag"])
    flags, boot, wait, peak, ccto, busy = (
        int.from_bytes(d[i:i + 2], "little") for i in range(0, 12, 2))
    print(f"\n{region}: diag flags {flags:04X}, READY polls {boot}, init-job "
          f"polls {wait}, first-tile peak {peak}, cc timeouts {ccto}, "
          f"refused {busy}")
    assert flags == 0 and ccto == 0 and busy == 0, d.hex()
    assert boot < 0xFFFF and wait < 0xFFFF and peak < 24, d.hex()


def test_both_regions_ran_the_same_rom_on_two_machines(runs):
    assert runs["ntsc"]["rom_md5"] == runs["pal"]["rom_md5"]
    f = {r: runs[r]["modes"]["sa1"]["frames"] / runs[r]["modes"]["sa1"]["real_s"]
         for r in REGIONS}
    assert 58 < f["ntsc"] < 62 and 48 < f["pal"] < 52, f


# the last scanline of VBlank: 224-line picture, so 261 on NTSC; PAL's is 311
LAST_VBLANK_LINE = {"ntsc": 261, "pal": 311}


def _ccto_probe(region: str) -> dict:
    if not ROM.exists():
        pytest.fail(f"{ROM} is not built — run `make sa1_demo` first")
    spec = dict(rom="build/sa1_demo.sfc", lbl="build/sa1_demo.lbl",
                map="build/sa1d/symbol_map.json", frames=600)
    r = subprocess.run(
        [sys.executable, str(CCTO_PROBE), json.dumps(spec)],
        capture_output=True, text=True, cwd=str(SUPERFORGE), timeout=600,
        env=dict(os.environ, SF_REGION=region))
    line = next((x for x in r.stdout.splitlines() if x.startswith("SFCCTO ")),
                None)
    if line is None:
        pytest.fail(f"{region} timeout probe failed:\n{r.stdout}\n{r.stderr}")
    return json.loads(line[len("SFCCTO "):])


@pytest.mark.parametrize("region", REGIONS)
def test_a_conversion_ready_timeout_still_presents(region):
    """O1 (audit-2): with the conversion-ready flag forced never to rise
    (`and #$20` -> `and #$00` in sa1_cc1_open), the present must still run
    its DMA, so one console pass can tell "flag never rises, conversion
    works" (CCTO up, MATCH) from "conversion dead" (CCTO up, MISMATCH).
    Read from the screen's own tilemap in VRAM: the HUD's CCTO field is > 0
    AND the self-check line says MATCH with 0 differing tiles — MATCH is
    only possible if the DMA ran and the tiles landed in VRAM. And the whole
    NMI, timeout path included, must end inside VBlank (a present that
    spills past it drops VRAM writes)."""
    o = _ccto_probe(region)
    d = bytes.fromhex(o["diag"])
    flags, ccpk, ccto = (int.from_bytes(d[i:i + 2], "little")
                         for i in (0, 6, 8))
    hud_ccto = int(o["hud_diag"][27:31], 16)          # HUD row 3, col 27
    print(f"\n{region}: CCTO {hud_ccto} (diag {ccto}), flags {flags:04X}, "
          f"check {o['check']}, hook end {o['hook_end']}, "
          f"NMI end {o['nmi_end']} over {o['n']} presents")
    assert flags & 0x04 and ccpk == 0, d.hex()        # DF_CC raised, no arrival
    assert hud_ccto > 0, o["hud_diag"]                # the HUD shows it
    assert abs(hud_ccto - ccto) < 64, (hud_ccto, ccto)  # (a live counter)
    assert o["check"]["runs"] >= 1, o["check"]
    assert o["check"]["tiles"] == 0 and o["check"]["fails"] == 0, o["check"]
    assert o["hud_check"][2:13] == "MATCH      ", o["hud_check"]
    assert o["skips"] == 0, o
    assert o["n"] >= 8, o
    assert o["nmi_end"][1] <= LAST_VBLANK_LINE[region], o
