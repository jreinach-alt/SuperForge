"""test_sa1_source_bank.py — a character conversion's source address must name bank $40.

The FXPak core (sd2snes+ 3.0.1) takes the SA-1 DMA unit's BW-RAM source address whole
only if it names bank $40; otherwise it keeps 13 bits and every conversion reads the
first 8 KiB (docs/notes/sa1.md section 5, docs/notes/nightwheel.md section 10). Mesen reads the
right bytes either way, so no picture test on it can see the mistake. Two things can:

  * the machine code. Every store to $2234 in the built ROMs is found and what it
    stores is read off the instruction before it.
  * an emulator that plays the board's rule: vendor/mesen_patches/sa1_cart_rule.patch,
    switched on with SF_SA1_CART. It is a build of its own, so this half is skipped,
    by name, where it has not been made.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
CART_CORE = Path(os.environ.get("SF_SA1_CART_CORE", ROOT / "tools/Mesen/MesenCore-sa1cart.so"))

# sta/stx/sty/stz $2234, absolute or long
STORE = re.compile(rb"(?:[\x8D\x8E\x8C\x9C]\x34\x22|\x8F\x34\x22[\x00-\x3F\x80-\xBF])", re.S)
BANK_40 = b"\xA9\x40"           # lda #$40
FROM_DESCRIPTOR = b"\xBD\x02\x00"  # lda a:2, x — sa1x_dma_rom_iram, whose source is ROM


def wrong_stores(image: bytes) -> tuple[int, list[int]]:
    """(stores to SDA's top byte that name bank $40, offsets of those that may not)"""
    good, bad = 0, []
    code = image[:0x8000]       # both features live in bank 0's CODE
    for hit in STORE.finditer(code):
        before = code[:hit.start()]
        if hit.group()[0] in (0x8D, 0x8F) and before.endswith(BANK_40):
            good += 1
        elif not before.endswith(FROM_DESCRIPTOR):
            bad.append(hit.start())
    return good, bad


@pytest.mark.parametrize("rom", ["nightwheel", "nightwheel_strain", "sa1_demo"])
def test_every_conversion_names_bank_40(rom):
    path = BUILD / f"{rom}.sfc"
    assert path.exists(), f"{path} is not built — run `make nightwheel sa1_demo` first"
    good, bad = wrong_stores(path.read_bytes())
    assert good >= 1, "no store to $2234 was found: this test is looking at the wrong thing"
    assert not bad, f"{rom}: $2234 is given something else than #$40 at ROM offset(s) {[hex(b) for b in bad]}"


def test_the_scan_sees_the_mistake():
    """the shipped mistake (stz a:$2234) and its relatives, planted"""
    fill = b"\xEA" * 64
    for wrong in (b"\x9C\x34\x22", b"\xA9\x00\x8D\x34\x22", b"\xA9\x00\x8F\x34\x22\x00"):
        assert wrong_stores(fill + wrong + fill)[1], wrong.hex()
    assert wrong_stores(fill + b"\xA9\x40\x8D\x34\x22" + fill) == (1, [])


PROBE = """
import sys
sys.path[:0] = [sys.argv[1] + "/vendor", sys.argv[1] + "/tests"]
import json
import machine as M
from mesen_runner import MemoryType as T
m = M.Machine(sys.argv[2])
m.advance(780)
v = bytes(m.read_region(T.SnesVideoRam)[0x7000:0x7800])
print("PAGE " + json.dumps(list(v)))
m.close()
"""


def test_the_boards_rule_in_the_emulator():
    """the check ROM on an emulator that plays the board: the three ways that name bank
    0 go wrong from tile 256 on, the one that names bank $40 is clean"""
    if not CART_CORE.exists():
        pytest.skip(f"{CART_CORE} is not built (vendor/mesen_patches/README.md, 'The SA-1 cart rule')")
    env = dict(os.environ, SF_MESEN_CORE=str(CART_CORE), SF_SA1_CART="3")
    r = subprocess.run([sys.executable, "-c", PROBE, str(ROOT), str(BUILD / "nightwheel_diag.sfc")],
                       capture_output=True, text=True, timeout=1800, env=env)
    line = next((x for x in r.stdout.splitlines() if x.startswith("PAGE ")), None)
    assert line, r.stdout[-500:] + r.stderr[-500:]
    page = json.loads(line[5:])
    glyph = {b: chr(32 + i) for i, b in enumerate((BUILD / "assets/nw_glyph.bin").read_bytes()) if b}
    got = ["".join(glyph.get(page[(10 + 2 * k) * 64 + c * 2], " ") for c in range(20, 25)).strip() for k in range(6)]
    assert got == ["1280", "1280", "1280", "CLEAN", "CLEAN", "CLEAN"], got
