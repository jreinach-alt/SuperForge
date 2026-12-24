"""gsu_rom2m - a 2 MB SuperFX image: the header says so, and both chips reach every bank.

What each word has to be comes from the fixture's generator, not from the ROM. The cartridge's
own core (sd2snes v3.0.1, verilog/sd2snes_gsu) computes the same places: address.v for the
65816, gsu.v ST_PRF_MEMORY for GETB, `& ROM_MASK`, and the mask is the header's size - 1."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT)]
from conftest import run_make  # noqa: E402

BUILD = ROOT / "build"
ROM = BUILD / "gsu_rom2m.sfc"
spec = importlib.util.spec_from_file_location("rom2m_gen", ROOT / "tests/fixtures/gsu_rom2m/gen.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)


@pytest.fixture(scope="module", autouse=True)
def built():
    r = run_make("gsu_rom2m")
    assert r.returncode == 0, r.stdout + r.stderr


def cart_address(rom, bank, addr):
    """The place in the file as address.v and gsu.v compute it, with the mask the firmware takes from the header."""
    mask = (1024 << rom[0x7FD7]) - 1
    return ((bank << 16 | addr) & 0x3FFFFF if bank & 0x40 else bank << 15 | addr & 0x7FFF) & mask


def test_the_image_and_its_header():
    rom = ROM.read_bytes()
    assert len(rom) == 1 << 21 and rom[0x7FD7] == 0x0B and rom[0x7FD5] == 0x20 and rom[0x7FD6] in (0x13, 0x14, 0x15, 0x1A)
    for b in range(gen.FIRST, gen.FIRST + gen.BANKS):
        for a in gen.AT:
            want = gen.word(b, a).to_bytes(2, "little")
            at = cart_address(rom, b, 0x8000 + a)
            line = cart_address(rom, 0x40 + (b >> 1), (b & 1) << 15 | a)
            assert at == line and rom[at:at + 2] == want, (b, a)
    words = [gen.word(b, a) for b in range(gen.FIRST, gen.FIRST + gen.BANKS) for a in gen.AT]
    assert len(set(words)) > .99 * len(words), "a bank in another's place would not be noticed"


def run(rom):
    from machine import Machine, MemoryType
    jm = json.loads((BUILD / "rom2m/symbol_map.json").read_text())
    at = {p["sym"]: p["start"] for p in [*jm["globals"], *jm["scenes"]["proof"]["placements"]]}
    m = Machine(str(rom))
    try:
        m.advance(60)
        dp = m.read_bytes(MemoryType.SnesWorkRam, at["ES_R2M_DP"], 24)
        vram = m.read_bytes(MemoryType.SnesVideoRam, 2 * at["ES_V_R2M_MAP"], 2048)
        out = m.read_bytes(28, at["ES_G_R2M_OUT"], 1024)
    finally:
        Machine.close_current()
    rows = ["".join(chr(vram[2 * (r * 32 + c)] + 32) for c in range(32)).strip() for r in range(32)]
    return [dp[10 + 2 * k] | dp[11 + 2 * k] << 8 for k in range(5)], [r for r in rows if r], out


def test_both_chips_read_every_bank_through_every_window():
    bad, rows, out = run(ROM)
    want = b"".join(gen.word(b, a).to_bytes(2, "little") for b in range(gen.FIRST, gen.FIRST + gen.BANKS) for a in gen.AT)
    assert bytes(out[:504]) == want and bytes(out[504:1008]) == want, "what the GSU wrote"
    assert bad == [0] * 5 and rows[-1] == "ALL PASS" and sum(r.endswith("OK") for r in rows) == 5, rows


@pytest.mark.parametrize("bank,at", [(63, 3), (32, 0)])
def test_a_wrong_word_is_noticed_by_all_five(tmp_path, bank, at):
    rom = bytearray(ROM.read_bytes())
    rom[bank * 0x8000 + gen.AT[at]] ^= 1
    p = tmp_path / "bad.sfc"
    p.write_bytes(rom)
    bad, rows, _ = run(p)
    assert bad == [0x8000 + bank] * 5 and rows[-1] == "FAILED" and sum(r.endswith(f"WRONG AT ${bank:02X}") for r in rows) == 5, (bad, rows)
