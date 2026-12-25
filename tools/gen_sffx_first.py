#!/usr/bin/env python3
"""sffx_first's data: its display lists, its path, and what the chip has to produce.

    python3 tools/gen_sffx_first.py data OUT_DIR      the build's
    python3 tools/gen_sffx_first.py stamp ROM.sfc     the build's last step
    SF_SFFX_REF=DIR python3 tools/gen_sffx_first.py expect

The expected values are the chip's reference model's. That model is in the chip's
repository and is not needed to build: `expect` runs it (about a minute) and writes
game/sffx_first/expect.json, which is committed. It holds a hash of everything the
values depend on; `data` refuses a file whose hash is another.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_sffx_hall as hall  # noqa: E402
from sffx import dl  # noqa: E402

EXPECT = ROOT / "game/sffx_first/expect.json"
MAGIC, STAMP, BLOB = b"SFXSTAMP", 32, 2112

# stage 6: the pad, up to which picture. 600 pictures, 20 s: down the nave past the
# crystal, turn, back, up, turn, forward, a look to the left. It keeps to the middle, so
# that no picture is a few large blocks of a wall somebody could take for a fault.
PATH = [(24, ""), (29, "up r"), (112, "up"), (170, "left"), (196, ""), (262, "up"), (272, "up x"),
        (330, "right"), (346, "a"), (360, "y"), (380, ""), (440, "up"), (452, "up b"), (482, "left"),
        (512, "right"), (530, "up"), (552, "left"), (600, "")]
# The stops: summed, and read back off the screen's memory. Both frame stores (a picture's
# is its number AND 1); the last has to be the path's last picture.
CHECKS = [98, 199, 298, 399, 498, 599]
# More late pictures than this is a PROBLEM (docs/sffx.md, section 8)
LATE_MAX = 60
FIRST = dict(z=300 << 8, x=40 << 8, yaw=0xE000)                     # stage 5
AFTER = dict(z=640 << 8, yaw=0x8800, y=30 << 8, pitch=0x400)        # stage 7
TAB_LINES = 4
TAB_PARAMS = (0x00018000, 0x00001234, 0x00A00000, -0x00000765, 40, 0x00B504F3, 0x005A8279)  # A0 A1 B0 B1 M C S


def pads():
    """The pad of every picture of stage 6."""
    out = []
    for end, names in PATH:
        out += [sum(hall.BUTTONS[n] for n in names.split())] * (end - len(out))
    return out


class RomList(dl.List):
    """A display list whose matrices are in ROM too."""

    def __init__(self, img):
        super().__init__(0, 0)
        self.img = img

    def mtx(self, m):
        return self.img.add(m)


def rom_picture(w, state, n):
    """picture_list for one picture, without FRAME, PALETTE and DRAW, as a list to CALL."""
    was, dl.List = dl.List, lambda *_: RomList(w.img)
    try:
        c = hall.picture_list(w.at, hall.Fly(**state), n, 0).commands
    finally:
        dl.List = was
    assert c[0] == dl.FRAME and c[8] == dl.PALETTE and c[-8] == dl.DRAW
    return w.img.add_list(c[16:-8])


def world():
    """sffx_hall's chip data and, behind it, the two lists."""
    w = hall.World()
    w.first, w.after = rom_picture(w, FIRST, 5), rom_picture(w, AFTER, 9)
    return w


def table_params(at):
    return struct.pack("<8i", at | TAB_LINES << 24, *TAB_PARAMS)


def fr_sum(data: bytes, s=(0, 0)):
    """status.asm's sum_blocks."""
    a, b = s
    words = struct.unpack(f"<{len(data) // 2}H", data)
    for i in range(0, len(words), 16):
        for v in words[i:i + 16]:
            a = (2 * a + (a >> 15) + v) & 0xFFFF
        b = (b + a) & 0xFFFF
    return a, b


def image_banks(chip_bytes):
    n = dl.DATA_AT + chip_bytes
    return (1 << (n - 1).bit_length()) // 0x8000


def inputs_hash(w):
    h = hashlib.sha256(bytes(w.img.b))
    h.update(json.dumps([PATH, CHECKS, FIRST, AFTER, TAB_LINES, TAB_PARAMS, w.first, w.after], sort_keys=True).encode())
    return h.hexdigest()


# ---- what the chip has to produce ------------------------------------------------------


def expect():
    ref = os.environ.get("SF_SFFX_REF", "").strip()
    if not ref:
        raise SystemExit("SF_SFFX_REF must name a checkout of the chip's repository")
    sys.path.insert(0, ref)
    chip = importlib.import_module("ref.chip")      # a checkout, not an installable package
    w = world()
    c = chip.Chip(w.img.rom())
    pal = dl.cmd(dl.PALETTE, v=w.at["pal"])

    def job(commands, matrices=b""):
        """Runs a list; returns frame store 0 or 1 by the FRAME in it."""
        c.ram[0:len(commands)] = commands
        c.ram[dl.MTX_AT:dl.MTX_AT + len(matrices)] = matrices
        j = c.run(dl.RAM)
        assert j.error == 0 and not j.perf.get("dropped"), (j.error, j.perf)

    def store(k):
        return list(fr_sum(bytes(c.ram[0x8000 * (k + 1):0x8000 * (k + 2)])))

    def alone(where):
        a = dl.List(0, 0)
        a.frame(hall.W, hall.H)
        a.put(pal, dl.cmd(dl.CALL, v=w.at["setup"]), dl.cmd(dl.CALL, v=where), dl.cmd(dl.DRAW))
        job(*a.close())
        return store(0)

    at = 0x18000
    c.ram[at:at + 2048] = bytes(2048)
    job(dl.cmd(dl.TABLES, v=dl.RAM | dl.MTX_AT) + dl.cmd(dl.END), table_params(at))
    out = dict(inputs=inputs_hash(w), tables=bytes(c.ram[at:at + 2048]).hex(), picture=alone(w.first), after=alone(w.after))
    fly, checks = hall.Fly(), []
    for n, pad in enumerate(pads()):
        fly.step(pad)
        if n == 0 or n in CHECKS:
            job(*hall.picture_list(w.at, fly, n, 0).close())
        if n in CHECKS:
            checks.append(store(n & 1))
            print(f"  picture {n}: {checks[-1][0]:04X}{checks[-1][1]:04X}", flush=True)
    out["checks"] = checks
    EXPECT.write_text(json.dumps(out, indent=1) + "\n")


# ---- the build ------------------------------------------------------------------------------


def blob(e) -> bytes:
    b = MAGIC + b"\0\0\0\0\xFF\xFF\xFF\xFF" + bytes(16)
    b += b"".join(struct.pack("<2H", *s) for s in (e["picture"], e["after"], *e["checks"]))
    b += bytes.fromhex(e["tables"])
    assert len(b) == BLOB
    return b


def data(out: Path):
    hall.write(out)                                 # sffx_hall.inc, for its scene
    w = world()
    base = (out / "sffx_hall.bin").read_bytes()
    assert bytes(w.img.b[:len(base)]) == base
    e = json.loads(EXPECT.read_text())
    if e["inputs"] != inputs_hash(w):
        raise SystemExit(f"{EXPECT} is of other pictures than this build draws: run "
                         f"SF_SFFX_REF=... python3 tools/gen_sffx_first.py expect")
    (out / "sffx_first.bin").write_bytes(w.img.b)
    (out / "first_exp.bin").write_bytes(blob(e))
    p, steps = pads(), []
    assert CHECKS[-1] == len(p) - 1 and {c & 1 for c in CHECKS} == {0, 1}
    for n in range(1, len(p) + 1):
        if n == len(p) or p[n] != p[n - 1]:
            steps.append((n, p[n - 1]))
    lines = ["; GENERATED by tools/gen_sffx_first.py", f"HALL_FIRST = ${w.first:06X}", f"HALL_AFTER = ${w.after:06X}",
             f"HALL_ROM_BANKS = {image_banks(len(w.img.b))}", f"HALL_LATE_MAX = {LATE_MAX}",
             f"HALL_CHECK_BYTES = {2 * len(CHECKS)}", f"HALL_TAB_LINES = {TAB_LINES}", f"HALL_TAB_BYTES = {4 * TAB_LINES + 2}", ".macro HALL_TAB_PARAMS",
             "    .dword " + ", ".join(f"${v & 0xFFFFFFFF:08X}" for v in TAB_PARAMS), ".endmacro", ".macro HALL_PATH_TABLES",
             "hall_checks:", "    .word " + ", ".join(map(str, CHECKS)) + ", $FFFE", "hall_path:"]
    lines += [f"    .word {n}, ${v:04X}" for n, v in steps] + [".endmacro"]
    (out / "sffx_first.inc").write_text("\n".join(lines) + "\n")
    print(f"  sffx_first.bin: {len(w.img.b)} B of chip data")


def rom_sum(image: bytes):
    """status.asm's sum_rom: all of it but the stamp's 32 bytes."""
    at = image.index(MAGIC)
    assert at % 0x8000 == 0 and image.find(MAGIC, at + 1) < 0
    return at, fr_sum(image[at + STAMP:], fr_sum(image[:at]))


def stamp(rom: Path):
    """After fix_checksum: a sum and its complement add up to the same bytes as the
    four 0 and four $FF they replace, so the header's checksum stays right."""
    b = bytearray(rom.read_bytes())
    at, s = rom_sum(bytes(b))
    b[at + 8:at + 16] = struct.pack("<4H", *s, *(v ^ 0xFFFF for v in s))
    rom.write_bytes(b)
    print(f"  {rom.name}: ROM sum {s[0]:04X}{s[1]:04X} stamped")


if __name__ == "__main__":
    what, *rest = sys.argv[1:] or [""]
    if what == "expect" and not rest:
        expect()
    elif what in ("data", "stamp") and len(rest) == 1:
        dict(data=data, stamp=stamp)[what](Path(rest[0]))
    else:
        raise SystemExit(__doc__)
