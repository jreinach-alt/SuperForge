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


# ---- the one nobody looks at: its result in the save RAM ------------------------------------------------
USB = BUILD / "gsu_rom2m_usb.sfc"


@pytest.fixture(scope="module")
def usb():
    r = run_make("gsu_rom2m_usb")
    assert r.returncode == 0, r.stdout + r.stderr
    return USB


def saved(rom, frames=60, before=bytes(32768)):                          # (the emulator keeps a battery, too)
    """The cart RAM as the loader writes it to a .srm: 32 KB."""
    from machine import Machine
    m = Machine(str(rom))
    try:
        m.write_bytes(28, 0, before)
        m.advance(frames)
        return bytes(m.read_bytes(28, 0, 32768))
    finally:
        Machine.close_current()


def test_the_save_of_a_good_run(usb):
    from tools.gsu.save_decode import decode
    head = usb.read_bytes()[0x7FB0:0x7FE0]
    assert head[0x26] == 0x15 and head[0x0D] == 0x05 and head[0x27] == 0x0B and head[0x28] == 0, "battery, 32 KB, 2 MB"
    save = saved(usb)
    text, code = decode(save)
    assert code == 0 and text[-1] == "ALL PASS" and "run 1," in text[0] and sum(t.endswith("OK") for t in text) == 5, text
    text, code = decode(saved(usb, before=save))                          # the same cart again
    assert code == 0 and "run 2," in text[0], text


def test_the_save_of_a_bad_image(usb, tmp_path):
    from tools.gsu.save_decode import decode
    rom = bytearray(usb.read_bytes())
    rom[63 * 0x8000 + gen.AT[3]] ^= 1
    (tmp_path / "bad.sfc").write_bytes(rom)
    text, code = decode(saved(tmp_path / "bad.sfc"))
    said = "\n".join(text)
    got = gen.word(63, gen.AT[3]) ^ 1
    assert code == 1 and text[-1] == "FAILED" and said.count(f"WRONG, first in bank $3F: it read ${got:04X}") == 5, text
    assert said.count("251 of 252 words") == 2, text


def test_a_save_that_is_no_result(usb):
    from tools.gsu.save_decode import decode
    save = bytearray(saved(usb))
    save[0x2000 + 500] ^= 4                                               # one copy damaged: the other tells, and it is said
    text, code = decode(save)
    assert code == 1 and "ALL PASS" in text and "sum is wrong" in text[-1], text
    save[0x4000 + 12] ^= 1
    assert decode(save)[1] == 2
    for at in (0x2000, 0x4000):
        save[at:at + 8] = b"R2MSTART"
    text, code = decode(save)
    assert code == 2 and "did not finish" in text[1], text
    assert decode(bytes(32768))[1] == 2 and decode(b"")[1] == 2


def test_the_start_is_marked_before_anything_is_read(usb):
    """Cut off at any moment there is a mark, or nothing of ours: never an old result."""
    from tools.gsu.save_decode import decode
    old = saved(usb)
    seen = {decode(saved(usb, n, before=old))[1] for n in range(1, 24, 2)}
    assert seen <= {0, 2} and 0 in seen
