#!/usr/bin/env python3
"""gen_gsu_msu_proof — the files beside game/gsu_msu_proof's ROM.

    fixtures <dir> [base]   the test pack: 16 generated pictures a stream,
                            the tones, and msu1_fmv2's sync-mark soundtrack
    content  [--rom ROM]    the real pack beside build/: 5 s of this tree's
                            own rails, the tones, and this tree's own
                            circuit_song (recorded from microzero) under the
                            film

    <rom>.msu     msu1_fmv2's four streams (tools/msu1_video8.py), then the
                  64 KB block the ROM loads and checks. The block's offset is
                  in the part of the film's header its player leaves alone:
                  +40 "SFGM", u16 version 2, u16 0, u32 offset.
    <rom>-1.pcm   eight soft tones, left and right in turn, looping
    <rom>-2.pcm   the film's soundtrack

The block is a sequence the ROM can regenerate word by word (gmp.inc):
word 0 = SEED, word n+1 = word n * 5 + STEP mod 65536. The step is odd and
the multiplier is 1 mod 4, so its 32,768 words are all different and a
dropped, doubled or misplaced byte cannot pass.
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))

HDR_AT, VERSION = 40, 2             # gmp.inc GMP_HDR / GMP_VERSION
BLOCK_BYTES = 0x10000
SEED, STEP = 0x5346, 0x3619         # gmp.inc GMP_SEED / GMP_STEP
FILM_S = 5.0
# the tones: a major pentatonic from A3, up and back down
TONES = (220.0, 246.9, 277.2, 329.6, 370.0, 329.6, 277.2, 246.9)
TONE_S = 0.25


def block() -> bytes:
    w, out = SEED, bytearray()
    for _ in range(BLOCK_BYTES // 2):
        out += struct.pack("<H", w)
        w = (w * 5 + STEP) & 0xFFFF
    return bytes(out)


def add_block(msu: Path) -> int:
    """Append the block to a film file and point its header at it."""
    data = bytearray(msu.read_bytes())
    assert data[:4] == b"SFMV" and not any(data[HDR_AT:64]), "not a film file"
    data += b"\0" * (-len(data) % 512)
    at = len(data)
    data[HDR_AT:HDR_AT + 12] = b"SFGM" + struct.pack("<HHI", VERSION, 0, at)
    msu.write_bytes(bytes(data) + block())
    return at


def block_offset(msu: bytes) -> int:
    assert msu[HDR_AT:HDR_AT + 4] == b"SFGM"
    return struct.unpack_from("<I", msu, HDR_AT + 8)[0]


def tones():
    """-> (int16 stereo at 44.1 kHz, loop sample 0). Tone k sounds in the left
    channel when k is even, the right when it is odd."""
    import gen_msu1 as g
    import numpy as np
    n = int(TONE_S * g.PCM_RATE)
    t = np.arange(n) / g.PCM_RATE
    env = np.minimum(1, t / 0.01) * np.minimum(1, (TONE_S - t) / 0.08)
    out = np.zeros((n * len(TONES), 2))
    for k, f in enumerate(TONES):
        out[k * n:(k + 1) * n, k & 1] = 0.35 * env * np.sin(2 * np.pi * f * t)
    return g.to_int16(out), 0


def fixtures(out: Path, base: str = "gsu_msu_proof") -> None:
    # gen_msu1 needs numpy, which must load after MesenCore: a caller that
    # drives the emulator imports it first
    import gen_msu1 as g
    out.mkdir(parents=True, exist_ok=True)
    g.write_fixtures8(out, base)
    (out / f"{base}-1.pcm").replace(out / f"{base}-2.pcm")
    s, loop = tones()
    g.write_pcm(out / f"{base}-1.pcm", s, loop)
    add_block(out / f"{base}.msu")


def content(rom: Path, song_rom: Path, rails: Path) -> None:
    import gen_msu1_fmv_content as c    # loads the emulator, then numpy
    g, v8, np = c.g, c.v8, c.np
    base = rom.with_suffix("")
    work = rom.parent / "gsu_msu_proof_content"
    work.mkdir(parents=True, exist_ok=True)
    s, loop = tones()
    g.write_pcm(Path(f"{base}-1.pcm"), s, loop)
    x, rate = c.record_song(song_rom, work, FILM_S + 3.0)
    g.write_pcm(Path(f"{base}-2.pcm"),
                g.to_int16(c.soundtrack(x, rate, FILM_S + 1.0)), 0)
    font = c.load_font(rails / "assets" / "font_2bpp.bin")
    c.SHOTS = tuple(sh for sh in c.SHOTS if sh[0] in ("microzero", "railshooter"))
    cut = FILM_S / len(c.SHOTS)
    footage = c.film(rails, work, int(cut * v8.NTSC_HZ) + 4)

    def picture(t):
        i = min(int(t / cut), len(c.SHOTS) - 1)
        lt = t - i * cut
        src = footage[c.SHOTS[i][0]]
        img = src[min(len(src) - 1, int(round(lt * v8.NTSC_HZ)))].astype(np.float64)
        c.caption(img, font, "MSU-1 FILM ON SUPERFX", lt)
        return np.clip(np.round(img), 0, 255).astype(np.uint8), (i, int(lt * 2))

    streams = []
    for hz, per in ((v8.NTSC_HZ, v8.PER_FRAME), (v8.PAL_HZ, v8.PER_FRAME),
                    (v8.NTSC_HZ, v8.PER_SLOW), (v8.PAL_HZ, v8.PER_SLOW)):
        n = v8.frames_for(FILM_S, hz, per)
        pics, groups = zip(*(picture(t) for t in v8.frame_times(hz, n, per)))
        streams.append(v8.encode_stream(list(pics), list(groups)))
        print(f"{hz:.0f} Hz, {per} display frames a picture: {n} pictures", flush=True)
    v8.write_file(Path(f"{base}.msu"), *streams)
    print(f"{base}.msu: block at {add_block(Path(f'{base}.msu')):#x}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fixtures")
    p.add_argument("dir", type=Path)
    p.add_argument("base", nargs="?", default="gsu_msu_proof")
    p = sub.add_parser("content")
    p.add_argument("--rom", type=Path,
                   default=SUPERFORGE / "build" / "gsu_msu_proof.sfc")
    p.add_argument("--song-rom", type=Path,
                   default=SUPERFORGE / "build" / "microzero.sfc")
    p.add_argument("--rails-dir", type=Path, default=SUPERFORGE / "build")
    a = ap.parse_args(argv)
    if a.cmd == "fixtures":
        fixtures(a.dir, a.base)
    else:
        content(a.rom, a.song_rom, a.rails_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
