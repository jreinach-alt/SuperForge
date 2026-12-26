#!/usr/bin/env python3
"""finish.py - the last build step of a SuperForge FX image (docs/notes/sffx.md).

    python3 tools/sffx/finish.py ROM.sfc [--tail FILE]

Appends FILE at image offset $400000 (data only the chip can read), pads the
image to the next power of two (to 12 MB above 8 MB) and writes the header's
size byte. tools/fix_checksum.py runs after it. An image whose header says
FastROM is refused: programs for this chip are SlowROM (docs/notes/sffx.md, section 1).
"""
import argparse
import sys
from pathlib import Path

TAIL_AT, MAX = 4 << 20, 12 << 20


def finish(image: bytes, tail: bytes = b"") -> bytes:
    if len(image) < 0x80000:
        raise SystemExit(f"finish: {len(image)} B is not a program linked with sffx.cfg")
    if image[0x7FD5] & 0x10:
        raise SystemExit(f"finish: map byte ${image[0x7FD5]:02X} says FastROM; a program for this chip is "
                         "SlowROM, always (docs/notes/sffx.md, section 1)")
    b = bytearray(image)
    if tail:
        if len(b) > TAIL_AT:
            raise SystemExit("finish: the linked part runs past 4 MB")
        b += bytes(TAIL_AT - len(b)) + tail
    if len(b) > MAX:
        raise SystemExit(f"finish: {len(b)} B; an image holds at most 12 MB")
    # sizes a mapper mirrors without a gap; the header names the power of two
    n = (len(b) - 1).bit_length()
    b += bytes(min(1 << n, MAX) - len(b))
    b[0x7FD7] = n - 10
    return bytes(b)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom", type=Path)
    ap.add_argument("--tail", type=Path)
    a = ap.parse_args(argv)
    out = finish(a.rom.read_bytes(), a.tail.read_bytes() if a.tail else b"")
    a.rom.write_bytes(out)
    print(f"  {a.rom.name}: {len(out)} B, size byte ${out[0x7FD7]:02X}")


if __name__ == "__main__":
    sys.exit(main())
