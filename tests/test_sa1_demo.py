"""sa1_demo — a second CPU on the cart (docs/sa1.md), verified from emulator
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
                each mode — the speed-up is measured, never a constant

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
PROBE = SUPERFORGE / "tests" / "sa1_probe.py"
SPEC = dict(rom="build/sa1_demo.sfc", map="build/sa1d/symbol_map.json",
            warm_s=1.5, seconds=4.0)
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
    # the copy is a verbatim run of the CODE window (bank 0), 64 bytes in
    assert rom[:0x8000].find(code[:64]) >= 0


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


def test_both_regions_ran_the_same_rom_on_two_machines(runs):
    assert runs["ntsc"]["rom_md5"] == runs["pal"]["rom_md5"]
    f = {r: runs[r]["modes"]["sa1"]["frames"] / runs[r]["modes"]["sa1"]["real_s"]
         for r in REGIONS}
    assert 58 < f["ntsc"] < 62 and 48 < f["pal"] < 52, f
