#!/usr/bin/env python3
"""big_sprites.py: pre-rendered sprite strips -> what engine/features/big_sprites streams.

    python3 tools/big_sprites.py --models pico [more ...] --out build/assets
    python3 tools/big_sprites.py --models pico --out build/assets --check

INPUT   --src (art/turntable/frames unless you say so): <model>_t<t>.png, 33 frames side
        by side, each box_w x box_h (art/turntable/rig.py TIERS), indexed, 16 colors,
        index 0 clear. They come from Blender (art/turntable) or from your own hand:
        nothing here knows the difference.
OUTPUT  bsp_frames.bin  every frame's 4bpp tiles, end to end. A frame never straddles a
                        32 KB window, because the DMA that copies it cannot cross a
                        bank. Padded to whole windows.
        bsp_dir.bin     where each frame is: for model m, tier t, angle a, 4 B at
                        ((m * 7 + t) * 33 + a) * 4: offset in its window (u16), window (u8), 0
        bsp_pal.bin     16 BGR555 words a model
        big_sprites.inc the numbers the engine code asserts and uses

and prints the two sizes your ROM claims need. Every input is checked: size, indexed
mode, palette, no empty frame, the end-on views symmetric (the engine meets them from
both sides, mirrored and not). A violation is one clear line and a non-zero exit.
From SUPERFORGE GT's car converter.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "art" / "turntable"))
import rig  # noqa: E402

N_ANGLES, TIERS, WINDOW = rig.N_ANGLES, rig.TIERS, 32768


class Bad(Exception):
    """An input that breaks the contract."""


def bgr555(rgb) -> int:
    r, g, b = (int(v) for v in rgb)
    for v in (r, g, b):
        if not 0 <= v <= 255:
            raise Bad(f"colour {rgb} has a channel outside 0..255")
        if ((v >> 3) << 3 | (v >> 5)) != v:
            raise Bad(f"colour {tuple(rgb)} is not an SNES colour: channel {v} is not "
                      f"a 5-bit value expanded to 8 (expected {(v >> 3) << 3 | (v >> 5)})")
    return (b >> 3) << 10 | (g >> 3) << 5 | (r >> 3)


def words(vals) -> bytes:
    return np.asarray(vals, dtype="<u2").tobytes()


def tiles_4bpp(px: np.ndarray) -> bytes:
    """px: H x W array of indices 0..15, H and W multiples of 8 -> SNES 4bpp
    tiles, row-major."""
    h, w = px.shape
    t = px.reshape(h // 8, 8, w // 8, 8).transpose(0, 2, 1, 3)       # ty, tx, y, x
    weights = (1 << np.arange(7, -1, -1)).astype(np.uint16)
    planes = [(((t >> p) & 1) * weights).sum(-1).astype(np.uint8) for p in range(4)]
    lo = np.stack([planes[0], planes[1]], -1).reshape(h // 8, w // 8, 16)
    hi = np.stack([planes[2], planes[3]], -1).reshape(h // 8, w // 8, 16)
    return np.concatenate([lo, hi], -1).tobytes()


def untile_4bpp(blob: bytes, w: int, h: int) -> np.ndarray:
    """The inverse of tiles_4bpp, written a different way (unpack every byte
    to bits, then weigh the four planes) so --check compares each blob with
    its PNG through a second code path."""
    t = np.frombuffer(blob, np.uint8).reshape(-1, 2, 8, 2)     # tile, lo/hi half, row, plane pair
    bits = np.unpackbits(t[..., None], axis=-1)               # ... , x (bit 7 first)
    px = (bits[:, 0, :, 0] | bits[:, 0, :, 1] << 1 | bits[:, 1, :, 0] << 2
          | bits[:, 1, :, 1] << 3).astype(np.uint8)            # tile, y, x
    return px.reshape(h // 8, w // 8, 8, 8).transpose(0, 2, 1, 3).reshape(h, w)


def load_indexed(path: Path, w: int, h: int):
    """(pixels, palette) of an indexed PNG of exactly w x h whose pixels are all 0..15."""
    if not path.is_file():
        raise Bad(f"{path}: missing")
    im = Image.open(path)
    if im.mode != "P":
        raise Bad(f"{path}: not an indexed (palette) PNG — mode {im.mode}")
    if im.size != (w, h):
        raise Bad(f"{path}: is {im.size[0]}x{im.size[1]}, expected {w}x{h}")
    px = np.asarray(im)
    if px.max() > 15:
        ys, xs = np.nonzero(px > 15)
        raise Bad(f"{path}: pixel ({xs[0]}, {ys[0]}) has index {px[ys[0], xs[0]]}, "
                  f"outside the 16-colour palette ({len(ys)} such pixels)")
    raw = (im.getpalette() or [])[:48]
    raw += [0] * (48 - len(raw))
    return px, [tuple(raw[i * 3:i * 3 + 3]) for i in range(16)]


def check_frames(path: Path, px: np.ndarray, fw: int, n: int, mirror=()):
    """Every frame must touch a pixel; the frames listed in `mirror` must be
    left-right symmetric (a = 0 and a = 32: the engine meets them from both
    sides, flipped and unflipped, so an asymmetric one would visibly pop)."""
    for f in range(n):
        fr = px[:, f * fw:(f + 1) * fw]
        if not fr.any():
            raise Bad(f"{path}: frame {f} touches no pixel (it is entirely transparent)")
        if f in mirror and not np.array_equal(fr, fr[:, ::-1]):
            ys, xs = np.nonzero(fr != fr[:, ::-1])
            raise Bad(f"{path}: frame {f} is not left-right symmetric "
                      f"({len(ys)} pixels differ, first at ({xs[0]}, {ys[0]}))")


def convert(src: Path, models) -> dict[str, bytes]:
    """Everything the converter writes, as {file name: bytes}."""
    blob, where, pals = bytearray(), bytearray(), []
    for m in models:
        pal = None
        for t, (bw, bh, _) in enumerate(TIERS):
            path = src / f"{m}_t{t}.png"
            px, p = load_indexed(path, bw * N_ANGLES, bh)
            if pal is not None and p[1:] != pal[1:]:
                raise Bad(f"{path}: its palette is not {m}_t0.png's; a model has one")
            pal = p
            check_frames(path, px, bw, N_ANGLES, mirror=(0, N_ANGLES - 1))
            size = bw * bh // 2
            for a in range(N_ANGLES):
                if len(blob) % WINDOW + size > WINDOW:
                    blob += bytes(WINDOW - len(blob) % WINDOW)
                where += (len(blob) % WINDOW).to_bytes(2, "little") + bytes([len(blob) // WINDOW, 0])
                blob += tiles_4bpp(px[:, a * bw:(a + 1) * bw])
        pals += [0] + [bgr555(c) for c in pal[1:]]
    blob += bytes(-len(blob) % WINDOW)
    inc = ["; big_sprites.inc -- written by tools/big_sprites.py. Do not edit.",
           f"BSP_MODELS = {len(models)}", *(f"BSP_MODEL_{m.upper()} = {i}" for i, m in enumerate(models)),
           f"BSP_ANGLES = {N_ANGLES}", f"BSP_TIERS = {len(TIERS)}", f"BSP_CHUNKS = {len(blob) // WINDOW}"]
    for t, (bw, bh, _) in enumerate(TIERS):
        ax, ay = rig.anchor(t)
        inc += [f"BSP_T{t}_W = {bw}", f"BSP_T{t}_H = {bh}", f"BSP_T{t}_ANCHOR_X = {ax}", f"BSP_T{t}_ANCHOR_Y = {ay}"]
    return {"bsp_frames.bin": bytes(blob), "bsp_dir.bin": bytes(where), "bsp_pal.bin": words(pals),
            "big_sprites.inc": ("\n".join(inc) + "\n").encode()}


def check(src: Path, models, out: dict[str, bytes]):
    """Every frame, read back through the directory and a second decoder, is its PNG's."""
    for i, m in enumerate(models):
        for t, (bw, bh, _) in enumerate(TIERS):
            px, _ = load_indexed(src / f"{m}_t{t}.png", bw * N_ANGLES, bh)
            for a in range(N_ANGLES):
                d = out["bsp_dir.bin"][((i * len(TIERS) + t) * N_ANGLES + a) * 4:][:4]
                at = d[2] * WINDOW + d[0] + d[1] * 256
                got = untile_4bpp(out["bsp_frames.bin"][at:at + bw * bh // 2], bw, bh)
                if not np.array_equal(got, px[:, a * bw:(a + 1) * bw]):
                    raise Bad(f"{m} tier {t} angle {a}: the blob does not hold the picture")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--src", type=Path, default=ROOT / "art" / "turntable" / "frames")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--check", action="store_true", help="write nothing; compare what is there")
    a = ap.parse_args()
    try:
        out = convert(a.src, a.models)
        check(a.src, a.models, out)
        if a.check:
            for n, b in out.items():
                if not (a.out / n).is_file() or (a.out / n).read_bytes() != b:
                    raise Bad(f"{a.out / n}: missing or out of date")
    except Bad as e:
        print(f"big_sprites: {e}", file=sys.stderr)
        return 1
    if not a.check:
        a.out.mkdir(parents=True, exist_ok=True)
        for n, b in out.items():
            (a.out / n).write_bytes(b)
    print(f"big_sprites: {len(a.models)} model(s). ROM claims: bsp_frames {len(out['bsp_frames.bin'])} B "
          f"(bank_tiled), bsp_dir {len(out['bsp_dir.bin'])} B, bsp_pal {len(out['bsp_pal.bin'])} B")
    return 0


if __name__ == "__main__":
    sys.exit(main())
