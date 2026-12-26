#!/usr/bin/env python3
"""exhirom_post.py — an ExHiROM image, after ld65: the ROM0 mirror.

    python3 tools/exhirom_post.py ROM...        (before tools/fix_checksum.py)
    python3 tools/exhirom_post.py --check ROM...

The CPU reads bank $00 for three things: the vectors and the header
($00:FFC0-$FFFF), the code the vectors enter (RESET and the NMI stub run in
bank $00 before their long jump into $80), and every DB = 0 absolute read of
a label in ROM0 (`lda table, x` with DB = 0 reads $00:xxxx). On the LoROM
image that was the same 32 KB as $80:8000 — LoROM mirrors banks $00 and $80.
On ExHiROM, $00:8000-$FFFF is the upper half of the first SLOW bank, file
$408000 (fullsnes, "ExHiROM Files": "the header and exception vectors are in
upper 32K of the first Slow HiROM bank"), not ROM0 (file $8000). So this copies
ROM0 there: the cartridge's bank $00 is ROM0 again, byte for byte, as it was.
The emulator and the FXPak both find the header at $40FFC0 (Mesen2's ExHiROM
candidate, sd2snes smc.c's 0x40ffb0 candidate); the copy at $FFC0 is the same
bytes.

The window is the allocator's ROMMIRROR area (vendor/rom/exhirom_6m.cfg,
allocator/rom_maps.py EXHIROM_MIRROR), linked empty: anything but zeros or an
earlier copy there means a segment landed in it, and the tool refuses.
Idempotent; tools/fix_checksum.py then patches both header copies.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "allocator"))
import rom_maps  # noqa: E402

M = rom_maps.EXHIROM_6M
SRC = M.window(rom_maps.EXHIROM_ROM0).file          # $8000
DST = M.window(rom_maps.EXHIROM_MIRROR).file        # $408000
N = rom_maps.WINDOW


def process(path: Path, check: bool) -> bool:
    img = bytearray(path.read_bytes())
    if len(img) != M.image_bytes:
        raise SystemExit(f"{path}: {len(img)} B, not the {M.name} image's "
                         f"{M.image_bytes} B")
    src, dst = bytes(img[SRC:SRC + N]), bytes(img[DST:DST + N])
    if dst == src:
        print(f"  {path.name}: ROM0 mirror at ${DST:06X} OK")
        return True
    if check:
        print(f"  {path.name}: ROM0 mirror at ${DST:06X} is not ROM0 (${SRC:04X})",
              file=sys.stderr)
        return False
    # an earlier copy may differ only in the checksum pair fix_checksum wrote
    stale = (dst[:0x7FDC] == src[:0x7FDC] and dst[0x7FE0:] == src[0x7FE0:])
    if any(dst) and not stale:
        first = next(i for i, b in enumerate(dst) if b)
        raise SystemExit(f"{path}: the ROM0 mirror window (${DST:06X}) holds "
                         f"linked bytes at +${first:04X} — a segment was placed "
                         f"in it")
    img[DST:DST + N] = src
    path.write_bytes(bytes(img))
    print(f"  {path.name}: ROM0 (${SRC:06X}) mirrored to ${DST:06X} (bank $00)")
    return True


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    check = "--check" in argv
    roms = [Path(a) for a in argv if a != "--check"]
    if not roms:
        print(__doc__, file=sys.stderr)
        return 2
    return 0 if all([process(r, check) for r in roms]) else 1


if __name__ == "__main__":
    sys.exit(main())
