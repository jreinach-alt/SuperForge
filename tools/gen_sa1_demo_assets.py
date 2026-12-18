#!/usr/bin/env python3
"""gen_sa1_demo_assets.py — the sa1_demo rail's ROM blobs, and its REFERENCE.

Writes three blobs (all procedural; nothing here is copied from anywhere):

  sa1d_tex.bin  32,768 B  the rotozoom texture: 256 x 128 texels, one byte
                          each = two half-texel 4-bit colours, left in the
                          low nibble — the kernel writes one byte per two
                          screen pixels, so a texel byte IS a packed bitmap
                          byte (and its two pixels may differ)
  sa1d_pal.bin      32 B  BG1 palette 0 (16 BGR555 words; word 0 = backdrop)
  sa1d_sin.bin     512 B  256-entry sine, signed 8.8 (round(256 sin(2 pi i/256)))

and exposes the reference the tests compare the machine against:

  render(angle)        the bitmap the kernel must produce for one angle —
                       an independent Python model of rz_setup + rz_rows
                       (engine/features/sa1d_rz/sa1d_rz.asm), integer-exact
  planar_4bpp(bitmap)  the 256 SNES 4bpp tiles a 128x128 packed bitmap
                       converts to — written from the PPU's tile format, NOT
                       from the SA-1's character-conversion algorithm, so a
                       VRAM match is a statement about the chip and not a
                       restatement of an emulator's code

    python3 tools/gen_sa1_demo_assets.py <out_dir>
"""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

TEX_W, TEX_H = 256, 128
BMP_W_PX, BMP_H = 128, 128
ROW_BYTES = BMP_W_PX // 2               # 64 packed bytes per bitmap row
CU, CV = 0x8000, 0x4000                 # texture centre (128.0, 64.0), 8.8


def _bgr(r, g, b):
    return (b << 10) | (g << 5) | r


def palette() -> list[int]:
    pal = [_bgr(1, 2, 6)]                                   # 0 backdrop navy
    pal += [_bgr(2 + 2 * i, 6 + 3 * i, 14 + 2 * i) for i in range(7)]   # 1-7 blue
    pal += [_bgr(18 + 2 * i, 6 + 3 * i, 2 + i) for i in range(7)]       # 8-14 amber
    pal += [_bgr(31, 31, 31)]                               # 15 white
    return pal


def _colour(fx: float, y: int) -> int:
    cx, cy = fx % 32, y % 32
    if cx < 0.5 or cy == 0:
        return 15
    d = math.hypot(cx - 16, cy - 16)
    shade = max(0, min(6, 6 - int(d / 3)))
    base = 1 if ((int(fx) // 32) + (y // 32)) & 1 else 8
    return base + shade


def texture() -> bytes:
    """Checker cells of two colour ramps, shaded by distance from each cell's
    centre, with white cell borders — a pattern whose rotation and scale read
    at a glance.

    Each texel byte is TWO half-texel samples, left pixel in the low nibble
    (the packed bitmap's order): the white border is half a texel wide and the
    shading rings fall between the halves, so many bytes carry DIFFERENT
    nibbles. That is what makes the VRAM test sensitive to pixel order inside
    a byte — a conversion that swapped the nibbles would no longer match."""
    out = bytearray()
    for y in range(TEX_H):
        for x in range(TEX_W):
            left, right = _colour(x + 0.25, y), _colour(x + 0.75, y)
            out.append(left | (right << 4))
    return bytes(out)


def sin_lut() -> list[int]:
    return [int(round(256 * math.sin(2 * math.pi * i / 256))) for i in range(256)]


def _s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def _mul(a, b):
    """(a * b) >> 8, low 16 bits — signed 16x16, bits 8..23 of the product."""
    return ((_s16(a) * _s16(b)) >> 8) & 0xFFFF


def matrix(angle: int):
    sn = sin_lut()
    s, c = sn[angle & 255], sn[(angle + 64) & 255]
    scale = (0x140 + (sn[(angle * 3) & 255] >> 2)) & 0xFFFF
    sc, ss = _mul(scale, c), _mul(scale, s)
    dux, dvx = (2 * sc) & 0xFFFF, (2 * ss) & 0xFFFF
    duy, dvy = (-ss) & 0xFFFF, sc
    ru = (CU - 32 * dux - 64 * duy) & 0xFFFF
    rv = (CV - 32 * dvx - 64 * dvy) & 0xFFFF
    return dux, dvx, duy, dvy, ru, rv


def render(angle: int, tex: bytes | None = None) -> bytes:
    tex = tex if tex is not None else texture()
    dux, dvx, duy, dvy, ru, rv = matrix(angle)
    out = bytearray()
    for _ in range(BMP_H):
        uf, ui = ru & 255, ru >> 8
        vf, vi = rv & 255, (rv >> 8) & 127
        for _ in range(ROW_BYTES):
            out.append(tex[vi * 256 + ui])
            t = uf + (dux & 255)
            uf, ui = t & 255, (ui + (dux >> 8) + (t >> 8)) & 255
            t = vf + (dvx & 255)
            vf, vi = t & 255, (vi + (dvx >> 8) + (t >> 8)) & 127
        ru, rv = (ru + duy) & 0xFFFF, (rv + dvy) & 0xFFFF
    return bytes(out)


def planar_4bpp(bitmap: bytes) -> bytes:
    """128x128 packed bitmap (left pixel in the LOW nibble) -> 256 tiles."""
    def px(x, y):
        b = bitmap[y * ROW_BYTES + x // 2]
        return (b >> 4) if x & 1 else (b & 15)
    out = bytearray()
    for ty in range(16):
        for tx in range(16):
            t = bytearray(32)
            for r in range(8):
                for i in range(8):
                    p = px(tx * 8 + i, ty * 8 + r)
                    for plane in range(4):
                        if p >> plane & 1:
                            t[r * 2 + (plane & 1) + (plane >> 1) * 16] |= 0x80 >> i
            out += t
    return bytes(out)


def main(argv) -> int:
    out = Path(argv[1] if len(argv) > 1 else "build/assets")
    out.mkdir(parents=True, exist_ok=True)
    (out / "sa1d_tex.bin").write_bytes(texture())
    (out / "sa1d_pal.bin").write_bytes(struct.pack("<16H", *palette()))
    (out / "sa1d_sin.bin").write_bytes(
        struct.pack("<256h", *sin_lut()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
