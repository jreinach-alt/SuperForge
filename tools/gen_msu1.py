#!/usr/bin/env python3
"""gen_msu1 — build the MSU-1 files that sit beside a ROM (docs/104).

    <rom>.msu      the data file: here, an msu1_fmv video stream
    <rom>-<N>.pcm  audio track N: "MSU1" + u32 loop point (in SAMPLE FRAMES,
                   4 bytes each) + 44.1 kHz stereo SIGNED 16-bit little-endian

Usage:
    gen_msu1.py pcm   IN.wav OUT.pcm [--loop-sample N | --loop-seconds S]
    gen_msu1.py video FRAMES_DIR OUT.msu [--jobs N]  (PNG frames, by name)
    gen_msu1.py fixtures OUT_DIR BASENAME       (the small test pack)
    gen_msu1.py stub OUT.msu                    (a music-only game's .msu)
    gen_msu1.py fixtures8 OUT_DIR BASENAME [--frames N]
                                                (msu1_fmv2's test pack, docs/105)

The 8bpp v2 stream msu1_fmv2 plays (docs/105) is tools/msu1_video8.py's; the
v2 film itself is rendered by tools/gen_msu1_fmv_content.py.

The video format is msu1_fmv's (engine/features/msu1_fmv/msu1_fmv.asm header
block is the consumer and validates the header at boot): a 64-byte header,
then per frame [CHR 14336][TILEMAP ROWS 1024][PALETTES 192]. A frame is a
224x128 picture as 448 4bpp tiles, each tile choosing one of six 15-colour
palettes (BG1 palettes 2-7; colour 0 is transparent and stays black).

Deterministic: the same inputs give the same bytes (k-means seeded from the
data, no randomness), so a test can regenerate a fixture and compare VRAM
against it byte for byte.
"""
from __future__ import annotations

import argparse
import struct
import sys
import wave
from pathlib import Path

import numpy as np

# ---- the format: must match msu1_fmv.asm's constants ----------------------
W_TILES, H_TILES = 28, 16
TILES = W_TILES * H_TILES                 # 448
WIDTH, HEIGHT = W_TILES * 8, H_TILES * 8  # 224 x 128
CHR_BYTES = TILES * 32                    # 14336
MAP_BYTES = H_TILES * 32 * 2              # 1024 (whole 32-wide rows)
N_PAL = 6
FIRST_PAL = 2                             # BG1 palettes 2..7
PAL_BYTES = N_PAL * 16 * 2                # 192
REC_BYTES = CHR_BYTES + MAP_BYTES + PAL_BYTES
HDR_BYTES = 64
VERSION = 1
VBLANKS = 3
BLANK_TILE = TILES                        # 448: zero, outside the window
LEFT_COL = (32 - W_TILES) // 2            # 2

# TICK: ok -- the MSU-1's fixed PCM sample rate (44.1 kHz), not a frame rate
PCM_RATE = 44100


# =============================================================================
# audio
# =============================================================================

def write_pcm(path: Path, stereo: np.ndarray, loop_sample: int) -> None:
    """stereo: int16 array (N, 2). loop_sample in sample frames."""
    stereo = np.asarray(stereo, dtype="<i2")
    assert stereo.ndim == 2 and stereo.shape[1] == 2
    if not 0 <= loop_sample < len(stereo):
        raise ValueError(f"loop point {loop_sample} outside 0..{len(stereo) - 1}")
    with open(path, "wb") as f:
        f.write(b"MSU1")
        f.write(struct.pack("<I", loop_sample))
        f.write(stereo.tobytes())


def read_pcm(path: Path) -> tuple[np.ndarray, int]:
    data = Path(path).read_bytes()
    assert data[:4] == b"MSU1", f"{path}: no MSU1 magic"
    loop = struct.unpack_from("<I", data, 4)[0]
    s = np.frombuffer(data, dtype="<i2", offset=8).reshape(-1, 2)
    return s, loop


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    """-> (float64 (N, 2) in [-1, 1], rate). 16-bit PCM WAV, mono or stereo."""
    with wave.open(str(path)) as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"{path}: 16-bit WAV required")
        rate, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        raw = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch)
    x = raw.astype(np.float64) / 32768.0
    if ch == 1:
        x = np.repeat(x, 2, axis=1)
    return x[:, :2], rate


def resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    """Band-limited resample (windowed sinc, 32 zero crossings), per channel.
    Exact for src == dst. Deterministic and dependency-free beyond numpy."""
    if src == dst:
        return x.copy()
    n_out = int(round(len(x) * dst / src))
    t = np.arange(n_out) * (src / dst)          # output positions in input samples
    cutoff = min(1.0, dst / src)
    half = 32
    out = np.zeros((n_out, x.shape[1]))
    base = np.floor(t).astype(np.int64)
    frac = t - base
    for k in range(-half + 1, half + 1):
        idx = base + k
        d = frac - k
        wnd = 0.5 + 0.5 * np.cos(np.pi * d / half)
        h = cutoff * np.sinc(cutoff * d) * wnd
        ok = (idx >= 0) & (idx < len(x))
        out[ok] += x[idx[ok]] * h[ok, None]
    return out


def to_int16(x: np.ndarray) -> np.ndarray:
    return np.clip(np.round(x * 32767.0), -32768, 32767).astype("<i2")


def wav_to_pcm(wav: Path, out: Path, loop_sample: int = 0,
               loop_seconds: float | None = None,
               end_sample: int | None = None) -> None:
    x, rate = read_wav(wav)
    y = resample(x, rate, PCM_RATE)
    if end_sample is not None:
        y = y[:end_sample]
    if loop_seconds is not None:
        loop_sample = int(round(loop_seconds * PCM_RATE))
    write_pcm(out, to_int16(y), loop_sample)


# =============================================================================
# video
# =============================================================================

def snes_rgb(rgb: np.ndarray) -> np.ndarray:
    """0..255 floats -> the BGR555 grid (still in 0..255 units, 5-bit steps)."""
    return np.clip(np.round(rgb / 255.0 * 31.0), 0, 31) * (255.0 / 31.0)


def _kmeans(pts: np.ndarray, k: int, iters: int = 12) -> np.ndarray:
    """Deterministic k-means: seeds = k points spread along the sorted
    luminance order. Returns (k, 3) centres (duplicates allowed if few pts)."""
    if len(pts) == 0:
        return np.zeros((k, 3))
    order = np.argsort(pts @ np.array([0.299, 0.587, 0.114]), kind="stable")
    seeds = pts[order[np.linspace(0, len(pts) - 1, k).round().astype(int)]]
    c = seeds.astype(np.float64).copy()
    for _ in range(iters):
        d = ((pts[:, None, :] - c[None, :, :]) ** 2).sum(-1)
        lab = d.argmin(1)
        for j in range(k):
            m = lab == j
            if m.any():
                c[j] = pts[m].mean(0)
    return c


def _bgr555(rgb255: np.ndarray) -> int:
    r, g, b = (int(round(v / 255.0 * 31.0)) for v in rgb255)
    return r | (g << 5) | (b << 10)


def encode_frame(img) -> tuple[bytes, bytes, bytes, np.ndarray]:
    """PIL image (any size; resized to 224x128 if needed) -> (chr, map, pal,
    the picture as decoded (H, W, 3) uint8 in BGR555-rounded RGB)."""
    from PIL import Image
    if img.size != (WIDTH, HEIGHT):
        img = img.resize((WIDTH, HEIGHT), Image.LANCZOS)
    a = np.asarray(img.convert("RGB"), dtype=np.float64)
    tiles = (a.reshape(H_TILES, 8, W_TILES, 8, 3).transpose(0, 2, 1, 3, 4)
             .reshape(TILES, 64, 3))
    # ---- 1. group the tiles: k-means on (mean colour, per-tile spread) ------
    feat = tiles.mean(1)
    group = (((feat[:, None, :] - _kmeans(feat, N_PAL)[None]) ** 2)
             .sum(-1).argmin(1))
    # ---- 2. alternate: fit 15 colours per group, re-pick each tile's group --
    pals = np.zeros((N_PAL, 15, 3))
    for _ in range(3):
        for g in range(N_PAL):
            px = tiles[group == g].reshape(-1, 3)
            if len(px) == 0:
                px = tiles.reshape(-1, 3)[:64]
            sub = px[:: max(1, len(px) // 4096)]
            pals[g] = snes_rgb(_kmeans(sub, 15))
        # error of each tile under each palette (nearest colour per pixel)
        d = ((tiles[:, None, :, None, :] - pals[None, :, None, :, :]) ** 2).sum(-1)
        err = d.min(-1).sum(-1)              # (TILES, N_PAL)
        group = err.argmin(1)
    # ---- 3. map pixels ------------------------------------------------------
    dist = ((tiles[:, :, None, :] - pals[group][:, None, :, :]) ** 2).sum(-1)
    idx = dist.argmin(-1) + 1                # 1..15 (0 = transparent)
    # ---- 4. CHR: 4bpp planar, 32 B a tile ----------------------------------
    chr_ = bytearray()
    px = idx.reshape(TILES, 8, 8)
    for t in range(TILES):
        lo = bytearray(16)
        hi = bytearray(16)
        for y in range(8):
            row = px[t, y]
            for p in range(4):
                v = 0
                for x in range(8):
                    v |= ((int(row[x]) >> p) & 1) << (7 - x)
                (lo if p < 2 else hi)[y * 2 + (p & 1)] = v
        chr_ += lo + hi
    # ---- 5. tilemap rows: 16 x 32 words -------------------------------------
    mp = bytearray()
    for r in range(H_TILES):
        for c in range(32):
            cc = c - LEFT_COL
            if 0 <= cc < W_TILES:
                t = r * W_TILES + cc
                w = t | ((FIRST_PAL + int(group[t])) << 10)
            else:
                w = BLANK_TILE
            mp += struct.pack("<H", w)
    # ---- 6. palettes: colour 0 black, then the 15 ---------------------------
    pal = bytearray()
    for g in range(N_PAL):
        pal += struct.pack("<H", 0)
        for c in pals[g]:
            pal += struct.pack("<H", _bgr555(c))
    # the picture the console will show, for the visual + test oracle
    shown = pals[group][np.arange(TILES)[:, None], idx - 1]   # (TILES, 64, 3)
    pic = (shown.reshape(H_TILES, W_TILES, 8, 8, 3).transpose(0, 2, 1, 3, 4)
           .reshape(HEIGHT, WIDTH, 3))
    return bytes(chr_), bytes(mp), bytes(pal), pic.round().astype(np.uint8)


def header(n_frames: int) -> bytes:
    h = b"SFMV" + struct.pack("<HH", VERSION, n_frames)
    h += bytes([W_TILES, H_TILES, VBLANKS, 4])
    return h + bytes(HDR_BYTES - len(h))


def _encode_file(path) -> bytes:
    from PIL import Image
    c, m, p, _ = encode_frame(Image.open(path))
    return c + m + p


def write_video(frames, out: Path) -> list[np.ndarray]:
    """frames: iterable of PIL images. Returns the decoded pictures."""
    pics = []
    recs = []
    for im in frames:
        c, m, p, pic = encode_frame(im)
        recs.append(c + m + p)
        pics.append(pic)
    with open(out, "wb") as f:
        f.write(header(len(recs)))
        for r in recs:
            f.write(r)
    return pics


def write_video_files(paths, out: Path, jobs: int = 1) -> int:
    """PNG paths -> the .msu, encoding `jobs` frames at a time."""
    paths = list(paths)
    if jobs > 1:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(jobs) as pool:
            recs = pool.map(_encode_file, paths, chunksize=4)
    else:
        recs = [_encode_file(p) for p in paths]
    with open(out, "wb") as f:
        f.write(header(len(recs)))
        for r in recs:
            f.write(r)
    return len(recs)


def read_video(path: Path) -> tuple[int, list[tuple[bytes, bytes, bytes]]]:
    data = Path(path).read_bytes()
    assert data[:4] == b"SFMV"
    n = struct.unpack_from("<H", data, 6)[0]
    out = []
    for i in range(n):
        o = HDR_BYTES + i * REC_BYTES
        out.append((data[o:o + CHR_BYTES],
                    data[o + CHR_BYTES:o + CHR_BYTES + MAP_BYTES],
                    data[o + CHR_BYTES + MAP_BYTES:o + REC_BYTES]))
    return n, out


# =============================================================================
# the small test pack (tests/test_msu1_demo.py)
# =============================================================================

FIX_BLOCK = 4410                 # 0.1 s blocks at 44.1 kHz
FIX_FREQS = [440.0, 554.4, 659.3, 784.0, 880.0, 987.8, 1108.7, 1318.5]
FIX_LOOP_BLOCK = 3               # the loop point: block 3's first sample


def fixture_track() -> tuple[np.ndarray, int]:
    """Eight 0.1 s blocks, block i a pure tone FIX_FREQS[i] (left) and the
    same tone an octave down (right), at -6 dBFS; loop point = block 3. A
    recording identifies which block is playing from its pitch alone."""
    n = np.arange(FIX_BLOCK)
    parts = []
    for f in FIX_FREQS:
        ph = 2 * np.pi * f * n / PCM_RATE
        parts.append(np.stack([0.5 * np.sin(ph), 0.5 * np.sin(ph / 2)], 1))
    return to_int16(np.concatenate(parts)), FIX_LOOP_BLOCK * FIX_BLOCK


def fixture_frames(n: int = 8):
    """n generated 224x128 pictures, each unmistakably itself: a diagonal
    colour sweep whose phase moves per frame, a bright bar at x = 24*i, and
    the frame number in 3x5 block digits."""
    from PIL import Image, ImageDraw
    out = []
    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
    for i in range(n):
        ph = i / n * 2 * np.pi
        r = 128 + 100 * np.sin(xx / 37.0 + ph)
        g = 128 + 100 * np.sin(yy / 23.0 - ph)
        b = 128 + 100 * np.sin((xx + yy) / 51.0 + 2 * ph)
        a = np.stack([r, g, b], -1).clip(0, 255).astype(np.uint8)
        im = Image.fromarray(a)
        d = ImageDraw.Draw(im)
        d.rectangle([24 * i, 0, 24 * i + 15, HEIGHT - 1], fill=(250, 250, 250))
        d.rectangle([100, 50, 100 + 30, 50 + 30], fill=(i * 30 % 256, 20, 200))
        out.append(im)
    return out


def write_fixtures(out_dir: Path, base: str, n_frames: int = 8) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    write_video(fixture_frames(n_frames), out_dir / f"{base}.msu")
    s, loop = fixture_track()
    write_pcm(out_dir / f"{base}-1.pcm", s, loop)


DRIFT_S = 62                     # fixtures8's drift marks run this long


def write_fixtures8(out_dir: Path, base: str, n_frames: int = 16) -> None:
    """msu1_fmv2's test pack (docs/105 §7): n_frames lossless distinct-palette
    pictures in each of the four streams (normal and slow, per region; all
    but the NTSC normal one tagged, so a test knows which stream it is
    watching), and a soundtrack of silence with a 1 kHz
    sync mark at the instant each NTSC frame 4j is due, then one every 60
    NTSC display frames out to DRIFT_S (the 60 s drift measure)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import msu1_video8 as v8
    out_dir.mkdir(parents=True, exist_ok=True)
    ntsc = v8.encode_stream([v8.fixture_picture(k, n_frames) for k in range(n_frames)])
    pal = v8.encode_stream([v8.fixture_picture(k, n_frames, tag=0x80)
                            for k in range(n_frames)])
    # the slow streams (3 display frames a video frame), tagged too
    ntsc_s = v8.encode_stream([v8.fixture_picture(k, n_frames, tag=0x40)
                               for k in range(n_frames)])
    pal_s = v8.encode_stream([v8.fixture_picture(k, n_frames, tag=0xC0)
                              for k in range(n_frames)])
    v8.write_file(out_dir / f"{base}.msu", ntsc, pal, ntsc_s, pal_s)
    marks = list(v8.frame_times(v8.NTSC_HZ, n_frames)[::4])
    marks += [60 * j / v8.NTSC_HZ for j in range(1, DRIFT_S + 1)]
    s, loop = v8.fixture_track(DRIFT_S + 1.0, marks)
    write_pcm(out_dir / f"{base}-1.pcm", s, loop)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("pcm")
    a.add_argument("wav", type=Path)
    a.add_argument("out", type=Path)
    a.add_argument("--loop-sample", type=int, default=0)
    a.add_argument("--loop-seconds", type=float)
    v = sub.add_parser("video")
    v.add_argument("frames", type=Path)
    v.add_argument("out", type=Path)
    v.add_argument("--jobs", type=int, default=1)
    fx = sub.add_parser("fixtures")
    fx.add_argument("out_dir", type=Path)
    fx.add_argument("base")
    st = sub.add_parser("stub")
    st.add_argument("out", type=Path)
    f8 = sub.add_parser("fixtures8")
    f8.add_argument("out_dir", type=Path)
    f8.add_argument("base")
    f8.add_argument("--frames", type=int, default=16)
    args = ap.parse_args(argv)
    if args.cmd == "pcm":
        wav_to_pcm(args.wav, args.out, args.loop_sample, args.loop_seconds)
    elif args.cmd == "video":
        files = sorted(p for p in args.frames.iterdir() if p.suffix == ".png")
        n = write_video_files(files, args.out, args.jobs)
        print(f"gen_msu1: {n} frames -> {args.out}")
    elif args.cmd == "stub":
        # The emulator and the FXPak attach the chip only when <rom>.msu
        # exists; its content is the game's to define. A header-only video
        # file with zero frames is still a valid file for every reader.
        args.out.write_bytes(header(0))
    elif args.cmd == "fixtures8":
        write_fixtures8(args.out_dir, args.base, args.frames)
    else:
        write_fixtures(args.out_dir, args.base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
