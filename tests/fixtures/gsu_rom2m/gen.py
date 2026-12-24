#!/usr/bin/env python3
"""gen.py FONT OUT_DIR - 63 banks of words that say where they lie, the font inside the
first, and the constants the two programs share."""
import sys
from pathlib import Path

FIRST, BANKS, AT, FONT = 1, 63, (0x0000, 0x3FFE, 0x4000, 0x7FFE), 0x0100


def word(bank, off):
    """No two banks, and no two halves or quarters of one, agree anywhere."""
    return (bank * 0x0401 + off * 0x9E37 + (off >> 13) * 0x1111) & 0xFFFF


def fill():
    out = bytearray()
    for b in range(FIRST, FIRST + BANKS):
        for o in range(0, 0x8000, 2):
            out += word(b, o).to_bytes(2, "little")
    return out


def main():
    font, out = Path(sys.argv[1]).read_bytes(), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    f = fill()
    f[FONT:FONT + len(font)] = font
    (out / "rom2m_fill.bin").write_bytes(f)
    (out / "rom2m_const.gsu").write_text(f"R2M_FIRST = {FIRST}\n" + "".join(f"R2M_AT{k} = {a}\n" for k, a in enumerate(AT)))
    (out / "rom2m.inc").write_text(f"R2M_FIRST = {FIRST}\nR2M_BANKS = {BANKS}\nR2M_FONT = {FONT}\nR2M_FONT_SIZE = {len(font)}\n"
                                   "r2m_at:   .word " + ", ".join(map(str, AT)) + "\nr2m_want:\n"
                                   + "".join("    .word " + ", ".join(str(word(b, a)) for a in AT) + "\n" for b in range(FIRST, FIRST + BANKS)))


if __name__ == "__main__":
    main()
