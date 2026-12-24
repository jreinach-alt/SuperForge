#!/usr/bin/env python3
"""Read what a NIGHTWHEEL ROM left in its save file: a table and a verdict.

    python3 tools/nightwheel_decode.py FILE.srm

Two ROMs write one block twice into the cart's saved RAM, at file offsets $3900 and
$7900: the check (build/nightwheel_check_usb.sfc; layout in game/nightwheel/save.asm) and
the show (build/nightwheel_show_usb.sfc; snap.asm). The script sees which by itself.
Exit 0: a whole result, and all as it should be. 1: a whole result that is not. 2: no
result to read (never ran, cut off, or damaged).
The show's live tiles are compared with nightwheel_known.json, beside this file: what the
emulator drew. A console is a frame or two off the emulator's beat, and then the wheel
stands a step further on; the file holds several beats, and --learn adds the pictures of
one more save to it. A picture nobody has drawn before is OTHER MOMENT: no fault, its
tiles were still compared with their own bitmap by the ROM.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

COPIES = (0x3900, 0x7900)
SAVE_BYTES = 32768
MAGIC, BUSY = b"NWCHECK1", b"NWBUSY-1"
FORMAT, BLOCK, PASSES = 1, 100, 8
WAYS = ("AS THE SHOW DID IT (BANK 0)", "BANK 0, CHIP ASLEEP", "BANK 0, ASLEEP, WINDOW SET",
        "FULL ADDRESS ($40): THE FIX", "FULL ADDRESS, CHIP ASLEEP", "PLAIN COPY")
ENDS = {0: "ran to its end", 1: "THE SA-1 NEVER ANSWERED AT BOOT", 2: "THE SA-1 STOPPED ANSWERING",
        3: "THE ROUND DID NOT END IN TIME"}
SHOW, SHOW_BUSY = b"NWSHOW-1", b"NWBUSY-2"
SNAPS, SNAP_AT, SNAP_BYTES = 12, 64, 32
SHOW_BLOCK = SNAP_AT + SNAPS * SNAP_BYTES + 4
PLACES = ("small, far down the bore", "coming forward", "the next picture", "docked, with the gear",
          "the next picture", "the moon, small", "the next picture", "the moon, large", "the next picture",
          "the moon, hanging", "back in the hall", "the wheel going back")
KNOWN = Path(__file__).resolve().parent / "nightwheel_known.json"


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


@dataclass
class Snap:
    buffer: int
    angle: int
    step_y: int
    centre: int
    bank: int
    gear_angle: int
    drawn: int
    wrong: int
    first: int
    sum1: int
    sum2: int
    gear_wrong: int                     # $FFFF: this picture did not bring the gear
    gear_first: int
    gear_sum1: int
    gear_sum2: int
    mode: int

    def picture(self) -> list[int]:
        """what was asked for. Which of the two buffers held it does not change a pixel"""
        return [self.buffer >> 8, self.angle, self.step_y, self.centre, self.bank, self.gear_angle, self.drawn]

    def tiles(self) -> list[int]:
        return [self.sum1, self.sum2, self.gear_sum1, self.gear_sum2]


@dataclass
class Show:
    end: int
    run: int
    rom: int
    passes: int                         # places done
    pal: int
    cpu: int
    ppu: int
    lines: int
    diag: list                          # NW_D_*, engine/features/nw_scr/nw_scr.asm
    sa1: list
    snaps: list

    late = property(lambda s: s.diag[8])
    pictures = property(lambda s: s.diag[7])
    again = property(lambda s: s.diag[10])
    used = property(lambda s: s.diag[11])
    ends = property(lambda s: (s.diag[1], s.diag[2]))


def block(b: bytes) -> Check | Show:
    show = b[:8] in (SHOW, SHOW_BUSY)
    if b[:8] in (BUSY, SHOW_BUSY):
        raise NoResult(f"run {word(b, 10)} began and did not finish ({b[16]} of "
                       f"{f'{SNAPS} places' if show else f'{PASSES} passes'} done)")
    if b[:8] not in (MAGIC, SHOW):
        raise NoResult("nothing written here" if len(set(b)) == 1 else "not a block of these ROMs")
    size = SHOW_BLOCK if show else BLOCK
    if b[8] != FORMAT or word(b, 12) != size:
        raise NoResult(f"format {b[8]}, {word(b, 12)} bytes: not the layout this script knows")
    if (word(b, size - 4), word(b, size - 2)) != sums(b[:size - 4]):
        raise NoResult("damaged: the sums do not fit the bytes")
    if show:
        return Show(b[9], word(b, 10), word(b, 14), b[16], b[17], b[18], b[19], word(b, 20),
                    [word(b, 24 + 2 * i) for i in range(12)], [word(b, 48 + 2 * i) for i in range(6)],
                    [Snap(*(word(b, SNAP_AT + SNAP_BYTES * k + 2 * i) for i in range(16)))
                     for k in range(min(b[16], SNAPS))])
    return Check(b[9], word(b, 10), word(b, 14), b[16], b[17], b[18], b[19], word(b, 20),
                 [Way(*(word(b, 24 + 10 * k + 2 * i) for i in range(5))) for k in range(6)],
                 [word(b, 84 + 2 * i) for i in range(6)])


def read(save: bytes) -> tuple[Check | Show, list[str]]:
    """the result, and what is wrong beside it"""
    if len(save) < SAVE_BYTES:
        raise NoResult(f"{len(save)} bytes: the cart saves {SAVE_BYTES}")
    good, notes = [], []
    for at in COPIES:
        raw = save[at:at + (SHOW_BLOCK if save[at:at + 8] in (SHOW, SHOW_BUSY) else BLOCK)]
        try:
            good.append((block(raw), raw))
        except NoResult as why:
            notes.append(f"copy at ${at:04X}: {why}")
    if not good:
        raise NoResult("; ".join(notes))
    if len(good) == 2 and good[0][1] != good[1][1]:
        notes.append("the two copies are whole but differ")
    return good[0][0], notes


def against_known(c: Show, known: list) -> list[str]:
    """per place: SAME, OTHER MOMENT (nothing to compare it with), PIXELS DIFFER or, if
    only the gear does, GEAR DIFFERS"""
    drawn = {tuple(k["picture"]): k["tiles"] for k in known}
    out = []
    for s in c.snaps:
        want = drawn.get(tuple(s.picture()))
        out.append("OTHER MOMENT" if want is None else "SAME" if want == s.tiles() else
                   "GEAR DIFFERS" if want[:2] == s.tiles()[:2] else "PIXELS DIFFER")
    return out


def known_pictures(pal: int) -> list:
    return json.loads(KNOWN.read_text()).get("pal" if pal else "ntsc", []) if KNOWN.exists() else []


def show_verdict(c: Show, same: list[str]) -> tuple[bool, str]:
    if c.end:
        return False, ENDS.get(c.end, f"unknown end {c.end}")
    live = [k + 1 for k, s in enumerate(c.snaps) if s.wrong]
    gear = [k + 1 for k, s in enumerate(c.snaps) if s.gear_wrong not in (0, 0xFFFF)]
    if live or gear:
        return False, (f"BROKEN PICTURES: wheel or moon wrong at places {live or 'none'}, gear at {gear or 'none'}")
    if "PIXELS DIFFER" in same or "GEAR DIFFERS" in same:
        return False, "THE TILES ARRIVE, BUT THE SA-1 DREW SOMETHING ELSE THAN IN THE EMULATOR"
    if c.passes < SNAPS:
        return False, f"only {c.passes} of {SNAPS} places were looked at"
    late = f"{c.late} OF {c.pictures} PICTURES LATE"
    if c.late * 50 > c.pictures:
        return False, f"THE PICTURE IS RIGHT, BUT {late}"
    other = same.count("OTHER MOMENT")
    return True, f"THE PICTURE IS RIGHT, {late}" + (
        f" ({other} of {len(same)} places at another moment than any the emulator drew: their tiles are right, "
        "their pixels have nothing to be compared with)" if other else "")


def show_report(c: Show, notes: list[str], same: list[str]) -> str:
    out = [show_verdict(c, same)[1], f"run {c.run}, ROM checksum ${c.rom:04X}, {ENDS.get(c.end, c.end)}; "
           f"{'50' if c.pal else '60'} Hz, CPU ${c.cpu:02X}, PPU ${c.ppu:02X}", "",
           f"LATE {c.late} OF {c.pictures}    USED {c.used} OF {c.lines}    AGAIN {c.again}    "
           f"WAIT {c.sa1[3]} (and {c.sa1[4]} never ready)    ENDS {c.ends[0]} AND {c.ends[1]}",
           f"the longest a picture took: {c.diag[9]} frames; top bands that came late: {c.diag[4]}", "",
           "place                            buffer  tiles  wrong  gear wrong   pixels against the emulator's"]
    for k, s in enumerate(c.snaps):
        gear = "not sent" if s.gear_wrong == 0xFFFF else f"{s.gear_wrong} of 64"
        out.append(f"{k + 1:3}  {PLACES[k]:26}  {s.buffer & 255:6}  {s.drawn:5}  {s.wrong:5}  {gear:>10}   {same[k]}"
                   + (f" (first wrong tile {s.first})" if s.wrong else ""))
    return "\n".join(out + [f"NOTE {n}" for n in notes])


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
    ap.add_argument("--learn", action="store_true", help="add this save's pictures to nightwheel_known.json")
    args = ap.parse_args(argv)
    save = args.save.read_bytes()
    try:
        c, notes = read(save)
    except NoResult as why:
        print(f"NO RESULT: {why}")
        return 2
    if isinstance(c, Show):
        if args.learn:
            table = json.loads(KNOWN.read_text()) if KNOWN.exists() else {}
            rows = table.setdefault("pal" if c.pal else "ntsc", [])
            rows += [dict(picture=s.picture(), tiles=s.tiles()) for s in c.snaps
                     if s.picture() not in [k["picture"] for k in rows]]
            lines = ",\n".join(f' "{k}": [\n' + ",\n".join("  " + json.dumps(x) for x in v) + "\n ]"
                              for k, v in sorted(table.items()))
            KNOWN.write_text("{\n" + lines + "\n}\n")
        same = against_known(c, known_pictures(c.pal))
        print(show_report(c, notes, same))
        return 0 if show_verdict(c, same)[0] and not notes else 1
    print(report(c, notes))
    return 0 if verdict(c)[0] and not notes else 1


if __name__ == "__main__":
    sys.exit(main())
