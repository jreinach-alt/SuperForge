#!/usr/bin/env python3
"""msu1_video8 — the 8bpp video stream msu1_fmv2 plays (docs/105).

A picture is 224x144 (28x18 tiles, 16:9 through the SNES's 8:7 pixels), 504
8bpp tiles under a 256-colour palette sent with EVERY frame. Colour 0 is
black (the backdrop, and the letterbox); colours 1..255 are the picture's.
The record's palette WORD 0 is not a colour: it is the record's SEQUENCE
WORD, its index in its stream (15 bits, CGRAM words are 15 bits). The
console reads it back at the flip (a mismatch = stale or underrun data from
the cart) and writes CGRAM word 0 black again before the picture is drawn
(docs/105 §5, §9).

File layout (the consumer is engine/features/msu1_fmv2/msu1_fmv2.asm, whose
mfv2_probe validates the header):

    header, 64 B:
      +0  "SFMV"   +4 u16 version = 2   +6 u16 0
      +8  u8 28 (width tiles)  +9 u8 18 (height tiles)
      +10 u8 2 (display frames per video frame)  +11 u8 8 (bpp)
      +12 u16 NTSC frame count  +14 u32 NTSC stream offset
      +18 u16 PAL frame count   +20 u32 PAL stream offset
      +24 u16 record bytes / 256 (= 128)
      +26 u8 3 (the SLOW streams' display frames per video frame; 0 = none)
      +27 u8 0
      +28 u16 NTSC slow count  +30 u32 offset
      +34 u16 PAL slow count   +36 u32 offset   +40..63 zero
    a stream = its records back to back, 32,768 B each:
      [tiles 0-343: 22,016 B][tiles 344-503: 10,240 B][palette: 512 B]

FOUR STREAMS, ONE TIMELINE. The NTSC stream holds a frame every 2 / 60.0988 s
(30.05 fps), the PAL one every 2 / 50.007 s (25.00 fps): the console starts
the soundtrack on frame 0's flip and puts frame k up exactly 2k display
frames later, so sampling the timeline at those instants keeps the picture
on the music whatever the region. The SLOW streams (the console's fallback
for a cart that cannot sustain the normal rate, docs/105 §4) are the same
timeline sampled every 3 display frames (20.03 / 16.67 fps). Streams start
on 512-byte boundaries (SD sectors).

THE ENCODER, deterministic end to end (a test re-encodes a fixture and
compares VRAM to it byte for byte):
  * palette: weighted k-means over the BGR555 colours actually present in a
    PALETTE GROUP (a scene: the caller says which frames share one, so a
    shot does not shimmer from per-frame palette jitter); seeds spread over
    the weight-sorted luminance order, fixed iteration count, no randomness.
    A group with <= 255 distinct BGR555 colours is coded losslessly.
  * dither: 8x8 ordered (Bayer) dither, amplitude scaled to the palette's
    own spacing — ordered, not error diffusion, because diffusion noise
    crawls from frame to frame in motion and ordered noise stands still.
  * mapping: a 32,768-entry nearest-colour table over BGR555 per group.
"""
from __future__ import annotations

import struct
from pathlib import Path

import numpy as np

W_TILES, H_TILES = 28, 18
WIDTH, HEIGHT = W_TILES * 8, H_TILES * 8         # 224 x 144
TILES = W_TILES * H_TILES                        # 504
TILE_BYTES = 64
P1_TILES = 344                                   # the exclusive part
P1_BYTES = P1_TILES * TILE_BYTES                 # 22016
P2_BYTES = (TILES - P1_TILES) * TILE_BYTES       # 10240
PAL_BYTES = 512
REC_BYTES = P1_BYTES + P2_BYTES + PAL_BYTES      # 32768
HDR_BYTES = 64
VERSION = 2
PER_FRAME = 2
PER_SLOW = 3
SEQ_MASK = 0x7FFF
ALIGN = 512

# The display rates (master clock / dots a frame): NTSC 21.47727 MHz over
# 341 x 262 dots of 4 master cycles less the short line's 4 = 357,366 cycles
# (60.0988 Hz); PAL 21.28137 MHz over 341 x 312 x 4 = 425,568 (50.0070 Hz).
NTSC_HZ = 21477272.7 / 357366.0
PAL_HZ = 21281370.0 / 425568.0

_W = np.array([3.0, 4.0, 2.0])                   # R, G, B distance weights
_SW = np.sqrt(_W)


def frame_times(rate_hz: float, n: int, per: int = PER_FRAME) -> np.ndarray:
    """The instants (s, from the soundtrack's start) frame k is sampled."""
    return np.arange(n) * per / rate_hz


def frames_for(seconds: float, rate_hz: float, per: int = PER_FRAME) -> int:
    return int(seconds * rate_hz / per)


# =============================================================================
# colour
# =============================================================================

def to555(rgb: np.ndarray) -> np.ndarray:
    """uint8 (...,3) -> int (...) BGR555 by rounding."""
    q = np.clip(np.round(rgb.astype(np.float64) * (31.0 / 255.0)), 0, 31).astype(np.int32)
    return q[..., 0] | (q[..., 1] << 5) | (q[..., 2] << 10)


def expand555(c: np.ndarray) -> np.ndarray:
    """BGR555 (...) -> uint8 RGB (...,3), as the PPU output reads (v<<3|v>>2)."""
    c = np.asarray(c, dtype=np.int32)
    ch = np.stack([c & 31, (c >> 5) & 31, (c >> 10) & 31], -1)
    return ((ch << 3) | (ch >> 2)).astype(np.uint8)


_ALL555 = np.arange(32768, dtype=np.int32)
_ALL_RGB = expand555(_ALL555).astype(np.float64) * _SW


def _kmeans_w(pts: np.ndarray, w: np.ndarray, k: int, iters: int = 14) -> np.ndarray:
    """Weighted k-means, deterministic. pts (n,3) in weighted space."""
    lum = (pts / _SW) @ np.array([0.30, 0.59, 0.11])
    order = np.lexsort((np.arange(len(pts)), lum))
    cw = np.cumsum(w[order])
    targets = (np.arange(k) + 0.5) / k * cw[-1]
    seeds = order[np.searchsorted(cw, targets).clip(0, len(order) - 1)]
    c = pts[seeds].copy()
    for _ in range(iters):
        lab = _nearest(pts, c)
        sw = np.bincount(lab, weights=w, minlength=k)
        for d in range(3):
            s = np.bincount(lab, weights=w * pts[:, d], minlength=k)
            np.divide(s, sw, out=c[:, d], where=sw > 0)
    return c


def _nearest(pts: np.ndarray, c: np.ndarray, chunk: int = 4096) -> np.ndarray:
    out = np.empty(len(pts), dtype=np.int32)
    c2 = (c * c).sum(1)
    for i in range(0, len(pts), chunk):
        p = pts[i:i + chunk]
        d = c2[None, :] - 2.0 * p @ c.T
        out[i:i + chunk] = d.argmin(1)
    return out


class Palette:
    """A group's palette: words[256] (BGR555, word 0 black) + its LUT."""

    def __init__(self, frames: list[np.ndarray]):
        c555 = np.concatenate([to555(f).ravel() for f in frames])
        cnt = np.bincount(c555, minlength=32768)
        cnt[0] = 0                                   # black is index 0
        present = np.nonzero(cnt)[0]
        lossless = len(present) <= 255
        if lossless:
            cols = present
        else:
            pts = _ALL_RGB[present]
            cen = _kmeans_w(pts, cnt[present].astype(np.float64), 255)
            rgb = np.clip(np.round(cen / _SW), 0, 255)
            cols = np.unique(to555(rgb))
            cols = cols[cols != 0]
        cols = np.sort(cols)[:255]
        self.words = np.zeros(256, dtype=np.int32)
        self.words[1:1 + len(cols)] = cols
        used = 1 + len(cols)
        cen = expand555(self.words[:used]).astype(np.float64) * _SW
        self.lut = _nearest(_ALL_RGB, cen).astype(np.uint8)
        # the dither amplitude: the palette's median nearest-neighbour gap
        # (0..255 units), clamped so flat areas stay flat
        if used > 2 and not lossless:            # exact colours: no dither
            d = ((cen[:, None, :] - cen[None, :, :]) ** 2).sum(-1)
            np.fill_diagonal(d, np.inf)
            gap = float(np.median(np.sqrt(d.min(1)))) / np.sqrt(_W.mean())
        else:
            gap = 0.0
        self.amp = float(np.clip(gap, 0.0, 24.0))

    def bytes(self) -> bytes:
        return self.words.astype("<u2").tobytes()


_B2 = np.array([[0, 2], [3, 1]])
_B8 = _B2
for _ in range(2):
    _B8 = np.block([[4 * _B8 + 0, 4 * _B8 + 2], [4 * _B8 + 3, 4 * _B8 + 1]])
_BAYER = ((_B8 + 0.5) / 64.0 - 0.5)              # 8x8, -0.5..0.5


def quantize(img: np.ndarray, pal: Palette) -> np.ndarray:
    """uint8 (144,224,3) -> palette indices (144,224) uint8."""
    t = np.tile(_BAYER, (HEIGHT // 8, WIDTH // 8))[..., None]
    f = img.astype(np.float64) + t * pal.amp
    return pal.lut[to555(np.clip(f, 0, 255))]


# =============================================================================
# tiles
# =============================================================================

def pack_tiles(idx: np.ndarray) -> bytes:
    """(144,224) indices -> 504 8bpp tiles, row-major cells, 64 B each: the
    SNES layout, bitplane pairs (0,1)(2,3)(4,5)(6,7) of 16 B, row by row."""
    t = idx.reshape(H_TILES, 8, W_TILES, 8).transpose(0, 2, 1, 3).reshape(TILES, 8, 8)
    planes = [np.packbits((t >> p) & 1, axis=-1)[..., 0] for p in range(8)]  # (504,8)
    out = np.empty((TILES, 4, 8, 2), dtype=np.uint8)
    for pair in range(4):
        out[:, pair, :, 0] = planes[2 * pair]
        out[:, pair, :, 1] = planes[2 * pair + 1]
    return out.tobytes()


def unpack_tiles(chr_bytes: bytes) -> np.ndarray:
    """The inverse of pack_tiles -> (144,224) indices."""
    a = np.frombuffer(chr_bytes, dtype=np.uint8).reshape(TILES, 4, 8, 2)
    t = np.zeros((TILES, 8, 8), dtype=np.uint8)
    for pair in range(4):
        for hi in range(2):
            bits = np.unpackbits(a[:, pair, :, hi][..., None], axis=-1)
            t |= (bits << (2 * pair + hi)).astype(np.uint8)
    return t.reshape(H_TILES, W_TILES, 8, 8).transpose(0, 2, 1, 3).reshape(HEIGHT, WIDTH)


def encode(img: np.ndarray, pal: Palette, seq: int = 0) -> bytes:
    """seq: the record's index in its stream -> palette word 0."""
    words = pal.words.copy()
    words[0] = seq & SEQ_MASK
    rec = pack_tiles(quantize(img, pal)) + words.astype("<u2").tobytes()
    assert len(rec) == REC_BYTES
    return rec


def seq_of(rec: bytes) -> int:
    """The record's sequence word (palette word 0)."""
    return struct.unpack_from("<H", rec, P1_BYTES + P2_BYTES)[0]


def cgram_of(rec: bytes) -> bytes:
    """The 512 B CGRAM holds while the record is shown: its palette with
    word 0 black (the console overwrites the sequence word at the flip)."""
    return b"\0\0" + rec[P1_BYTES + P2_BYTES + 2:]


def render(rec: bytes) -> np.ndarray:
    """A record -> the (144,224,3) uint8 picture the PPU draws from it."""
    idx = unpack_tiles(rec[:P1_BYTES + P2_BYTES])
    words = np.frombuffer(cgram_of(rec), dtype="<u2").astype(np.int32)
    return expand555(words)[idx]


# =============================================================================
# the file
# =============================================================================

def _as_array(f) -> np.ndarray:
    a = np.asarray(f.convert("RGB") if hasattr(f, "convert") else f, dtype=np.uint8)
    if a.shape != (HEIGHT, WIDTH, 3):
        raise ValueError(f"frame is {a.shape}, want ({HEIGHT}, {WIDTH}, 3)")
    return a


def encode_stream(frames, groups=None) -> list[bytes]:
    """frames: list of images; groups: a palette-group key per frame (frames
    sharing a key share a palette; None = a palette per frame)."""
    arr = [_as_array(f) for f in frames]
    keys = list(range(len(arr))) if groups is None else list(groups)
    assert len(keys) == len(arr)
    pals: dict = {}
    for k in dict.fromkeys(keys):
        members = [a for a, g in zip(arr, keys) if g == k]
        step = max(1, len(members) // 12)            # pool <= ~12 frames
        pals[k] = Palette(members[::step])
    return [encode(a, pals[g], k) for k, (a, g) in enumerate(zip(arr, keys))]


def _aligned(n: int) -> int:
    return (n + ALIGN - 1) // ALIGN * ALIGN


def header(n_ntsc: int, off_ntsc: int, n_pal: int, off_pal: int,
           slow: tuple | None = None) -> bytes:
    """slow: (n_ntsc, off_ntsc, n_pal, off_pal) of the slow streams."""
    h = b"SFMV" + struct.pack("<HH", VERSION, 0)
    h += bytes([W_TILES, H_TILES, PER_FRAME, 8])
    h += struct.pack("<HI", n_ntsc, off_ntsc) + struct.pack("<HI", n_pal, off_pal)
    h += struct.pack("<H", REC_BYTES // 256)
    if slow:
        h += bytes([PER_SLOW, 0])
        h += struct.pack("<HI", slow[0], slow[1]) + struct.pack("<HI", slow[2], slow[3])
    return h.ljust(HDR_BYTES, b"\0")


def write_file(out: Path, ntsc: list[bytes], pal: list[bytes],
               ntsc_slow: list[bytes] | None = None,
               pal_slow: list[bytes] | None = None) -> None:
    streams = [ntsc, pal] + ([ntsc_slow or [], pal_slow or []]
                             if ntsc_slow or pal_slow else [])
    offs, at = [], _aligned(HDR_BYTES)
    for s in streams:
        offs.append(at)
        at = _aligned(at + len(s) * REC_BYTES)
    slow = ((len(streams[2]), offs[2], len(streams[3]), offs[3])
            if len(streams) > 2 else None)
    with open(out, "wb") as f:
        f.write(header(len(ntsc), offs[0], len(pal), offs[1], slow))
        for s, o in zip(streams, offs):
            f.write(b"\0" * (o - f.tell()))
            for r in s:
                f.write(r)


def read_file(path: Path) -> dict:
    """-> {"ntsc": [record, ...], "pal": [...], "ntsc_slow": [...],
    "pal_slow": [...], "off_*"} (the slow lists empty without them)."""
    data = Path(path).read_bytes()
    if data[:4] != b"SFMV" or struct.unpack_from("<H", data, 4)[0] != VERSION:
        raise ValueError(f"{path}: not a v2 SFMV file")
    n_n, o_n = struct.unpack_from("<HI", data, 12)
    n_p, o_p = struct.unpack_from("<HI", data, 18)
    n_ns = o_ns = n_ps = o_ps = 0
    if data[26] == PER_SLOW:
        n_ns, o_ns = struct.unpack_from("<HI", data, 28)
        n_ps, o_ps = struct.unpack_from("<HI", data, 34)
    rec = lambda o, i: data[o + i * REC_BYTES:o + (i + 1) * REC_BYTES]
    return {"ntsc": [rec(o_n, i) for i in range(n_n)],
            "pal": [rec(o_p, i) for i in range(n_p)],
            "ntsc_slow": [rec(o_ns, i) for i in range(n_ns)],
            "pal_slow": [rec(o_ps, i) for i in range(n_ps)],
            "off_ntsc": o_n, "off_pal": o_p,
            "off_ntsc_slow": o_ns, "off_pal_slow": o_ps}


# =============================================================================
# the test pack
# =============================================================================

FIX_TONE_MS = 40                 # the sync mark: a 40 ms 1 kHz burst


def fixture_picture(k: int, n: int, tag: int = 0) -> np.ndarray:
    """Frame k of n: a colour field on a 6x6x6 BGR555 lattice whose levels
    are offset per frame (<= 255 colours, so the encoder codes it LOSSLESSLY
    — the screen must then equal this picture — and the palette differs
    from frame to frame), a white bar at x = 8 + 13k (mod), and k | tag as a
    binary strip of 8 cells across the bottom rows (tag tells streams apart)."""
    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH].astype(np.float64)
    ph = k / max(1, n) * 2 * np.pi
    f = [0.5 + 0.5 * np.sin(xx / 29.0 + ph),
         0.5 + 0.5 * np.sin(yy / 17.0 - 1.7 * ph),
         0.5 + 0.5 * np.sin((xx - yy) / 41.0 + 2.3 * ph)]
    off = [k % 5, (k // 5) % 5, (k // 25 + tag // 64) % 5]
    lv = [np.minimum(np.floor(c * 6), 5) * 5 + o + 1 for c, o in zip(f, off)]
    a = expand555(lv[0].astype(int) | (lv[1].astype(int) << 5) | (lv[2].astype(int) << 10))
    x0 = (8 + 13 * k) % (WIDTH - 8)
    a[:, x0:x0 + 8] = 255
    v = k | tag
    for bit in range(8):
        a[HEIGHT - 16:, bit * 28:bit * 28 + 24] = (255, 255, 0) if (v >> bit) & 1 else (0, 0, 132)
    return a


def fixture_track(seconds: float, marks_s: list[float], rate: int = 44100):
    """Silence with a 1 kHz FIX_TONE_MS burst starting at each mark time
    (stereo int16), and loop point 0."""
    n = int(seconds * rate)
    x = np.zeros(n)
    m = int(FIX_TONE_MS * rate / 1000)
    tt = np.arange(m) / rate
    burst = 0.5 * np.sin(2 * np.pi * 1000.0 * tt)
    for t in marks_s:
        i = int(round(t * rate))
        x[i:i + m] += burst[:max(0, min(m, n - i))]
    s = (np.clip(x, -1, 1) * 32767).astype("<i2")
    return np.stack([s, s], 1), 0
