#!/usr/bin/env python3
"""Read what a NIGHTWHEEL check left in its save file: a table and a verdict.

    python3 tools/nightwheel_decode.py FILE.srm

The ROM (build/nightwheel_check_usb.sfc) writes one block twice into the cart's saved
RAM, at file offsets $3900 and $7900; the layout is in game/nightwheel/save.asm.
Exit 0: a whole result, and the board and the cure are as expected. 1: a whole result
that is not. 2: no result to read (never ran, cut off, or damaged).
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

COPIES = (0x3900, 0x7900)
SAVE_BYTES = 32768
MAGIC, BUSY = b"NWCHECK1", b"NWBUSY-1"
FORMAT, BLOCK, PASSES = 1, 100, 8
WAYS = ("AS THE SHOW DID IT (BANK 0)", "BANK 0, CHIP ASLEEP", "BANK 0, ASLEEP, WINDOW SET",
        "FULL ADDRESS ($40): THE FIX", "FULL ADDRESS, CHIP ASLEEP", "PLAIN COPY")
ENDS = {0: "ran to its end", 1: "THE SA-1 NEVER ANSWERED AT BOOT", 2: "THE SA-1 STOPPED ANSWERING"}


class NoResult(Exception):
    pass


def word(b: bytes, at: int) -> int:
    return int.from_bytes(b[at:at + 2], "little")


def sums(b: bytes) -> tuple[int, int]:
    one = two = 0
    for x in b:
        one = one + x & 0xFFFF
        two = two + one & 0xFFFF
    return one, two


@dataclass
class Way:
    wrong: int
    first: int
    rows: int
    got: int
    place: int


@dataclass
class Check:
    end: int
    run: int
    rom: int
    passes: int
    pal: int
    cpu: int
    ppu: int
    tiles: int
    ways: list
    sa1: list


def known(n: int = 416 * 16) -> list[int]:
    """the words the ROM sends, in order: each is 5 times the last and 4951 more"""
    out, w = [], 1
    for _ in range(n):
        out.append(w)
        w = (w * 5 + 4951) & 0xFFFF
    return out


def block(b: bytes) -> Check:
    if b[:8] == BUSY:
        raise NoResult(f"run {word(b, 10)} began and did not finish ({b[16]} of {PASSES} passes done)")
    if b[:8] != MAGIC:
        raise NoResult("nothing written here" if len(set(b)) == 1 else "not a block of this check")
    if b[8] != FORMAT or word(b, 12) != BLOCK:
        raise NoResult(f"format {b[8]}, {word(b, 12)} bytes: not the layout this script knows")
    if (word(b, 96), word(b, 98)) != sums(b[:96]):
        raise NoResult("damaged: the sums do not fit the bytes")
    return Check(b[9], word(b, 10), word(b, 14), b[16], b[17], b[18], b[19], word(b, 20),
                 [Way(*(word(b, 24 + 10 * k + 2 * i) for i in range(5))) for k in range(6)],
                 [word(b, 84 + 2 * i) for i in range(6)])


def read(save: bytes) -> tuple[Check, list[str]]:
    """the result, and what is wrong beside it"""
    if len(save) < SAVE_BYTES:
        raise NoResult(f"{len(save)} bytes: the cart saves {SAVE_BYTES}")
    good, notes = [], []
    for at in COPIES:
        raw = save[at:at + BLOCK]
        try:
            good.append((block(raw), raw))
        except NoResult as why:
            notes.append(f"copy at ${at:04X}: {why}")
    if not good:
        raise NoResult("; ".join(notes))
    if len(good) == 2 and good[0][1] != good[1][1]:
        notes.append("the two copies are whole but differ")
    return good[0][0], notes


def verdict(c: Check) -> tuple[bool, str]:
    if c.end:
        return False, ENDS.get(c.end, f"unknown end {c.end}")
    bad = [w.wrong > 0 for w in c.ways]
    if not any(bad):
        return False, "NO FAULT: this board takes a bank-0 address too, so the show broke for another reason"
    if bad[3]:
        if not bad[4]:
            return False, "FAULT, AND $40 DOES NOT CURE IT WHILE THE CHIP DRAWS: the converter cannot keep up"
        return False, "FAULT, AND $40 DOES NOT CURE IT" + ("" if bad[5] else ": only the plain copy is right")
    if bad[4] or bad[5]:
        return False, "FAULT; way 4 is right but another that should be is not: look at the table"
    if all(bad[:3]) and all(w.first == 256 and w.wrong == 160 * c.passes for w in c.ways[:3]):
        return True, "FAULT FOUND AS PREDICTED, AND $40 CURES IT (13 address bits kept for bank 0)"
    if bad[0]:
        return False, "FAULT FOUND, $40 CURES IT, but not in the predicted pattern: look at the table"
    return False, "way 1 is right and another bank-0 way is not: look at the table"


def report(c: Check, notes: list[str]) -> str:
    place = {w: i for i, w in enumerate(known())}
    ok, says = verdict(c)
    out = [says, f"run {c.run}, ROM checksum ${c.rom:04X}, {c.passes} of {PASSES} passes, {ENDS.get(c.end, c.end)}; "
           f"{'50' if c.pal else '60'} Hz, CPU ${c.cpu:02X}, PPU ${c.ppu:02X}", "",
           f"way  {'':30}  wrong of {c.tiles * c.passes}  first  rows that had one  what came instead"]
    for k, w in enumerate(c.ways):
        line = f" {k + 1}   {WAYS[k]:30}"
        if not w.wrong:
            out.append(line + ("     NOT KNOWN" if c.end else "        CLEAN"))
            continue
        rows = "".join(str(r % 10) if w.rows >> r & 1 else "." for r in range(13))
        want, got = divmod(w.place, 16), place.get(w.got)
        came = f"tile {want[0]} word {want[1]}: ${w.got:04X}, " + (
            f"which is tile {got // 16} word {got % 16}" if got is not None and k != 5 else "not a word that was sent")
        out.append(f"{line}  {w.wrong:11}  {w.first:5}  {rows:17}  {came}")
    out += ["", "the chip's record: flags ${:04X}, boot polls {}, wait polls {}, most polls for a first tile {}, "
            "conversions that never said ready {}, refused calls {}".format(*c.sa1)]
    return "\n".join(out + [f"NOTE {n}" for n in notes])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("save", type=Path)
    save = ap.parse_args(argv).save.read_bytes()
    try:
        c, notes = read(save)
    except NoResult as why:
        print(f"NO RESULT: {why}")
        return 2
    print(report(c, notes))
    return 0 if verdict(c)[0] and not notes else 1


if __name__ == "__main__":
    sys.exit(main())
