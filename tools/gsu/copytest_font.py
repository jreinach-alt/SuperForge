"""gsu_copytest's big font: font_2bpp.bin's glyphs doubled to 16 x 16 with a
one-pixel outline, so a word reads on any card colour over composite.

    python3 tools/gsu/copytest_font.py font_2bpp.bin out.bin

Glyphs ' '..'Z' (59), four 2bpp tiles each: top-left, top-right, bottom-left,
bottom-right. Colour 3 = ink, colour 1 = outline, 0 = the card."""
import sys

FIRST, LAST = 32, 90


def glyph(font: bytes, ch: int):
    o = (ch - 32) * 16
    return [[1 if ((font[o + 2 * r] | font[o + 2 * r + 1]) >> (7 - c)) & 1 else 0
             for c in range(8)] for r in range(8)]


def big(font: bytes, ch: int):
    g = glyph(font, ch)
    ink = [[0] * 16 for _ in range(16)]
    for r in range(8):
        for c in range(8):
            if g[r][c]:
                for y in (2 * r + 1, 2 * r + 2):
                    for x in (2 * c, 2 * c + 1):
                        if y < 16:
                            ink[y][x] = 3
    out = [row[:] for row in ink]
    for y in range(16):
        for x in range(16):
            if not ink[y][x] and any(
                    0 <= y + dy < 16 and 0 <= x + dx < 16 and ink[y + dy][x + dx]
                    for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                out[y][x] = 1
    return out


def encode(px) -> bytes:
    b = bytearray()
    for ty, tx in ((0, 0), (0, 8), (8, 0), (8, 8)):
        for y in range(8):
            row = px[ty + y][tx:tx + 8]
            if any(p not in (0, 1, 2, 3) for p in row):
                raise ValueError(f"colour outside 2bpp: {row}")
            b.append(sum((p & 1) << (7 - i) for i, p in enumerate(row)))
            b.append(sum((p >> 1) << (7 - i) for i, p in enumerate(row)))
    return bytes(b)


def main(src, dst):
    font = open(src, "rb").read()
    data = b"".join(encode(big(font, c)) for c in range(FIRST, LAST + 1))
    assert len(data) == 59 * 64
    open(dst, "wb").write(data)


if __name__ == "__main__":
    main(*sys.argv[1:3])
