#!/usr/bin/env python3
"""Read what one of our SuperFX ROMs left in its save file, and say what it means.

    python3 tools/gsu/save_decode.py FILE.srm

Which ROM it was, the block says: R2MPROBE (tests/fixtures/gsu_rom2m/save.asm). Each writes its block twice;
from power-on until all is done there is another magic in both places.
Exit 0: a whole result, and it is good. 1: a whole result, and something in it is not good. 2: no whole result.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class NoResult(Exception):
    pass


def word(b, at, n=2):
    return int.from_bytes(b[at:at + n], "little")


def whole(b, magic, start, form):
    """The block at the beginning of b, checked."""
    if b[:8] == start:
        raise NoResult(f"run {word(b, 10)} began and did not finish: it was stopped too early, or it hangs")
    if b[:8] != magic:
        raise NoResult(f"no block here (it starts {bytes(b[:8])!r})")
    n = word(b, 12)
    if b[8] != form or not 16 < n <= len(b):
        raise NoResult(f"format {b[8]}, {n} bytes: this decoder is for format {form}")
    if sum(b[:n - 2]) & 0xFFFF != word(b, n - 2):
        raise NoResult("the sum is wrong")
    return bytes(b[:n])


# ---- the 2 MB proof ------------------------------------------------------------------------------------
WAYS = "65816 $01-$3F", "65816 $40-$5F", "DMA to WRAM", "GSU $01-$3F", "GSU $40-$5F"


def probe(b):
    """-> (lines, good)"""
    spec = importlib.util.spec_from_file_location("rom2m_gen", ROOT / "tests/fixtures/gsu_rom2m/gen.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    places = [(k, a) for k in range(gen.FIRST, gen.FIRST + gen.BANKS) for a in gen.AT]
    out, good = [f"2 MB PROOF, run {word(b, 10)}, chip version {b[9]}", ""], word(b, 14) == 0
    for i, name in enumerate(WAYS):
        bad = word(b, 16 + 2 * i)
        out.append(f"{name:<14} " + ("OK" if not bad else f"WRONG, first in bank ${bad & 0xFF:02X}: it read ${word(b, 26 + 2 * i):04X}"))
        good &= not bad
    for i, name in enumerate(WAYS[3:]):                     # the chip's own words again, by this program and not by the ROM
        got = [word(b, 36 + 1008 // 2 * i + 2 * k) for k in range(len(places))]
        off = [(p, g) for p, g in zip(places, got) if g != gen.word(*p)]
        out.append(f"{name:<14} {len(places) - len(off)} of {len(places)} words are what the file holds" + "".join(f"\n               ${k:02X}:{a:04X} read ${g:04X}, not ${gen.word(k, a):04X}" for (k, a), g in off[:6]))
        good &= not off
    return [*out, "", "ALL PASS" if good else "FAILED"], good


KINDS = {b"R2MPROBE": (b"R2MSTART", 1, (0x2000, 0x4000), 2048, probe)}


def decode(data):
    """-> (lines, exit code)"""
    kinds = [k for k, (start, _, places, _, _) in KINDS.items() if any(data[at:at + 8] in (k, start) for at in places)]
    if len(kinds) != 1:
        return ["NO RESULT: none of our blocks is in this file"], 2
    start, form, places, size, tell = KINDS[kinds[0]]
    good, trouble = [], []
    for n, at in enumerate(places):
        try:
            good.append(whole(data[at:at + size], kinds[0], start, form))
        except NoResult as e:
            trouble.append(f"copy {n + 1} at ${at:04X}: {e}")
    if not good:
        return ["NO RESULT", *trouble], 2
    lines, fine = tell(good[0])
    if len(good) == 2 and good[0] != good[1]:
        trouble.append("the two copies differ")
    return lines + ["NOTE: " + t for t in trouble], 0 if fine and not trouble else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    text, code = decode(Path(sys.argv[1]).read_bytes())
    print("\n".join(text))
    sys.exit(code)
