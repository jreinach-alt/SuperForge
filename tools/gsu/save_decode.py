#!/usr/bin/env python3
"""Read what one of our SuperFX ROMs left in its save file, and say what it means.

    python3 tools/gsu/save_decode.py FILE.srm

Which ROM it was, the block says: R2MPROBE (tests/fixtures/gsu_rom2m/save.asm) or AGLOWRUN, alpenglow (game/alpenglow/
save.asm). Each writes its block twice. Until all is done something else stands there: the probe's other magic in both
places, the film's mark, 8 bytes at $FFF8.
Exit 0: a whole result, and it is good. 1: a whole result, and something in it is not good. 2: no whole result.
"""
from __future__ import annotations

import importlib.util
import json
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


# ---- the film --------------------------------------------------------------------------------------------
MARK, SEEN_NOT = 0xFFF8, -32768
SCENES = "city", "highway", "harbour", "farms", "foothills", "valley", "arch", "village", "home"
STARTS = 0, 858, 1320, 1914, 2508, 3102, 3696, 3960, 4686       # their first pictures
RECORDED = 3108, 3458                                           # .. the first live one behind them: a frame 28 lines shorter
KNOWN = ROOT / "tests/fixtures/alpenglow_usb.json"              # the cart core's lines (simulated), the last picture's sums


def signed(v):
    return v - 65536 if v & 0x8000 else v


def film(b):
    """-> (lines, good)"""
    n = [word(b, 26 + 2 * i) for i in range(28)]
    shown, late, canyon, scenes = n[0], n[1], n[2], n[3:12]
    known = json.loads(KNOWN.read_text())
    out = [f"ALPENGLOW, run {word(b, 10)}, chip version {b[9]}, {50 if word(b, 18) > 300 else 60} Hz, ROM checksum ${word(b, 16):04X}"]
    if word(b, 16) != known["rom"]:
        out.append(f"NOTE: the figures of comparison are for the ROM with checksum ${known['rom']:04X}")
    if (why := word(b, 14)):
        reason = {2: "THE CHIP DID NOT ANSWER, or stopped", 4: "A MULTITAP IS PLUGGED IN"}.get(why, f"it ended for reason {why}")
        return [*out, "", f"{reason}. Last picture shown: {word(b, 22)} of {word(b, 20) - 1}"], False
    all_ = shown == word(b, 20) - 2 and n[22] == 0 and word(b, 22) == word(b, 20) - 1
    good = late == 0 and all_
    out += ["", "IT RAN SMOOTHLY" if good else f"{late} PICTURE{'S' * (late != 1)} CAME LATE" + (", AND NOT ALL WERE SHOWN" if not all_ else ""), "",
            f"pictures shown            {shown} of {word(b, 20) - 2}, in {word(b, 24)} frames (10156 if none is late)",
            f"came late                 {late}, {canyon} of them recorded ones",
            "  scene by scene          " + ", ".join(f"{s} {k}" for s, k in zip(SCENES, scenes)),
            f"chip not done in time     {n[18]}", f"copy began too late       {n[19]}", f"held back, left out       {n[20]}, {n[22]}",
            f"ground came late          {n[21]}", f"chip did not answer       {n[17]}",
            f"chip done, latest line    {n[12]} of 201 (picture {n[13]}); recorded {n[14]} of 173 (picture {n[15]})",
            f"VBlank's work done, line  {n[16]} of 262 (and 3 lines more for the HDMA re-arm)"]
    noted = [(word(b, 104 + 4 * i), word(b, 106 + 4 * i)) for i in range(word(b, 102))]
    if noted:
        out.append("late: " + ", ".join(str(p) if f == 3 else f"{p} ({f} frames)" for p, f in noted) + (" ..." if late > len(noted) else ""))
    # ---- the chip, picture by picture, beside the cart core
    lines = [signed(word(b, 232 + 2 * p)) for p in range(word(b, 20))]
    bench = known["lines"]
    both = [(p, lines[p], bench[p]) for p in range(min(len(lines), len(bench))) if lines[p] != SEEN_NOT and bench[p] is not None]
    if both:
        d = sorted(v - w for _, v, w in both)
        short = lambda p: 28 * (RECORDED[0] <= p <= RECORDED[1])      # noqa: E731
        out += ["", f"the chip's line against the cart core's (simulated), {len(both)} pictures of {len(lines)}:",
                f"  difference: middle {d[len(d) // 2]}, 98 of 100 within {d[len(d) // 100]} .. {d[-1 - len(d) // 100]}, all within {d[0]} .. {d[-1]}",
                "  the tightest here: " + ", ".join(f"{p}: {v} ({w})" for p, v, w in sorted(both, key=lambda q: -q[1] - short(q[0]))[:8])]
        for i, name in enumerate(SCENES):
            q = [v + short(p) for p, v, _ in both if STARTS[i] <= p < (*STARTS, 99999)[i + 1]]
            out.append(f"  {name:<10} latest {max(q)}" if q else f"  {name:<10} nobody saw")
    # (in two eighths of VRAM lie solids' tiles no picture ever used: they hold whatever the power-on left)
    sums = [word(b, 82 + 2 * i) for i in range(10)]
    off = [k for k, v, w in zip([*(f"VRAM ${i:X}000" for i in range(8)), "CGRAM", "OAM"], sums, known["sums"]) if w is not None and v != w]
    out += ["", "the last picture in the PPU's memories: " + ("the emulator's, in the 8 parts of 10 that can be compared" if not off else "other sums than the emulator's in " + ", ".join(off) + (" (some may be, when pictures came late)" if late else ""))]
    return out, good and not off


KINDS = {b"R2MPROBE": (b"R2MSTART", 1, (0x2000, 0x4000), 2048, probe), b"AGLOWRUN": (b"-none-", 1, (0x5C00, 0x8C00), 0x3000, film)}


def decode(data):
    """-> (lines, exit code)"""
    if len(data) > MARK and data[MARK:MARK + 6] == b"AGLOWS":            # (what else stands there may be an earlier run's)
        return [f"NO RESULT: the film's run {word(data, MARK + 6)} began and did not finish: stopped too early, or it hangs"], 2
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
