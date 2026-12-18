#!/usr/bin/env python3
"""gen_msu1_fmv_content — render msu1_fmv_demo's film and soundtrack (docs/105 §8).

    build/msu1_fmv_demo.msu     ~40 s of 8bpp video, NTSC (30 fps) + PAL (25 fps),
                                and the slow fallback streams (20 / 16.7 fps)
    build/msu1_fmv_demo-1.pcm   its soundtrack, played once

Everything is this tree's own: the soundtrack is `drive_song` as msu1_demo
plays it on the SPC when no chip is present, recorded from the emulator; the
picture is a title card and an end card drawn in the tree's own 8x8 font,
and eight of the tree's rails, played by fixed input scripts and filmed
every frame, each cropped 1:1 to 224x144 (no scaling: a rail's pixels are
the film's pixels).

THE CUT IS ON THE MUSIC. The recording's beat period comes from the
autocorrelation of its spectral flux, the downbeat phase from where that
flux peaks on the beat grid; every clip is a whole number of bars, so cuts
land on bar lines.

ONE TIMELINE, TWO STREAMS. The film is a function of time; the NTSC stream
samples it every 2 / 60.0988 s and the PAL stream every 2 / 50.007 s
(msu1_video8.frame_times). Clip footage is filmed at the NTSC frame rate
(the rails run NTSC in the emulator) and each sample takes the nearest
filmed frame — so PAL shows the same moment of the same footage.

Outputs are large and generated: never committed (build/ is outside git).
`make msu1-fmv-content` runs this. The tests never need it.

Usage: gen_msu1_fmv_content.py [--rom build/msu1_fmv_demo.sfc]
                               [--song-rom build/msu1_demo.sfc]
                               [--rails-dir build]
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))

# The emulator first (MesenCore must load before numpy's libraries), and
# `machine` before `mesen_runner` so both resolve the lockstep core.
from machine import Machine  # noqa: E402
from mesen_runner import MesenRunner  # noqa: E402
import gen_msu1 as g  # noqa: E402
import msu1_video8 as v8  # noqa: E402
import numpy as np  # noqa: E402

W, H = v8.WIDTH, v8.HEIGHT
SHOT_TOP = 7                         # screenshot row of content line 0
TITLE_S = 3.5                        # title card (rounded to bars)
END_S = 4.0                          # end card
CLIP_S = 4.2                         # target clip length (rounded to bars)
XFADE_S = 0.2                        # dissolve between shots
CAPTION_S = 1.6                      # the rail's name, lower left

# (rail, caption, boot frames, crop top (content line), input by frame)
SHOTS = (
    ("mode7_flight", "MODE 7 FLIGHT", 150, 40,
     lambda i: {"b": True, "left": 40 <= i % 120 < 64}),
    ("microzero", "MICROZERO", 150, 40,
     lambda i: {"b": True, "right": 90 <= i % 180 < 120}),
    ("heathaze", "HEAT HAZE", 150, 44,
     lambda i: {"b": True, "a": i % 40 < 4}),
    ("railshooter", "RAIL SHOOTER", 150, 64,
     lambda i: {"a": i % 12 < 6, "left": (i // 50) % 2 == 0,
                "right": (i // 50) % 2 == 1}),
    ("aurora", "AURORA", 150, 16, lambda i: {}),
    ("platformer_stream", "STREAMING PLATFORMER", 150, 72,
     lambda i: {"right": True, "a": i % 48 < 14}),
    ("mill", "THE MILL", 150, 72,
     lambda i: {"right": (i // 90) % 2 == 0, "left": (i // 90) % 2 == 1}),
    ("lakeside", "LAKESIDE", 150, 26, lambda i: {"b": i % 90 < 30}),
)


# =============================================================================
# the font (the tree's own 8x8, 2bpp, ASCII 32..127)
# =============================================================================

def load_font(path: Path) -> np.ndarray:
    raw = np.frombuffer(path.read_bytes(), dtype=np.uint8).reshape(96, 8, 2)
    bits = np.unpackbits(raw, axis=-1).reshape(96, 8, 2, 8)
    return (bits[:, :, 0, :] | bits[:, :, 1, :]).astype(bool)   # (96, 8, 8)


def text_mask(font: np.ndarray, s: str, scale: int) -> np.ndarray:
    m = np.zeros((8, 8 * len(s)), dtype=bool)
    for i, ch in enumerate(s):
        c = ord(ch) - 32
        if 0 <= c < 96:
            m[:, 8 * i:8 * i + 8] = font[c]
    return np.kron(m, np.ones((scale, scale), dtype=bool))


def stamp(img: np.ndarray, mask: np.ndarray, x: int, y: int, colour,
          shadow: bool = True) -> None:
    h, w = mask.shape
    if shadow:
        sub = img[y + 1:y + 1 + h, x + 1:x + 1 + w]
        sub[mask[:sub.shape[0], :sub.shape[1]]] = (0, 0, 0)
    sub = img[y:y + h, x:x + w]
    m = mask[:sub.shape[0], :sub.shape[1]]
    col = np.broadcast_to(np.asarray(colour, dtype=np.float64), sub.shape)
    sub[m] = col[m]


def centred(img, font, s, scale, y, colour):
    m = text_mask(font, s, scale)
    stamp(img, m, (W - m.shape[1]) // 2, y, colour)


# =============================================================================
# the cards
# =============================================================================

def title_card(font, t: float) -> np.ndarray:
    """SUPERFORGE in a moving sheen over a slow starfield-ish gradient."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    img = np.zeros((H, W, 3))
    img[..., 2] = 40 + 50 * (1 - yy / H)
    img[..., 0] = 10 + 30 * (yy / H)
    big = text_mask(font, "SUPERFORGE", 2)
    big = np.kron(big, np.ones((1, 1), dtype=bool))
    x0, y0 = (W - big.shape[1]) // 2, 36
    sheen = np.clip(1 - np.abs((xx[y0:y0 + big.shape[0], x0:x0 + big.shape[1]]
                                - x0 - (t / TITLE_S) * 260 + 30) / 24), 0, 1)
    base = np.stack([255 - 0 * sheen, 190 + 65 * sheen, 60 + 195 * sheen], -1)
    sub = img[y0:y0 + big.shape[0], x0:x0 + big.shape[1]]
    shadow = img[y0 + 2:y0 + 2 + big.shape[0], x0 + 2:x0 + 2 + big.shape[1]]
    shadow[big] = (0, 0, 0)
    sub[big] = base[big]
    centred(img, font, "MSU-1  FULL-MOTION VIDEO", 1, 72, (230, 230, 255))
    centred(img, font, "224X144 256 COLOURS 30 FPS", 1, 92, (150, 200, 255))
    centred(img, font, "IN SYNC WITH ITS SOUNDTRACK", 1, 104, (150, 200, 255))
    a = min(1.0, t / 0.5)                               # fade in from black
    return img * a


def end_card(font, t: float, dur: float) -> np.ndarray:
    img = np.zeros((H, W, 3))
    yy = np.mgrid[0:H, 0:W][0].astype(np.float64)
    img[..., 2] = 30 + 30 * (yy / H)
    centred(img, font, "FILMED ON SUPERFORGE RAILS", 1, 40, (255, 220, 120))
    centred(img, font, "STREAMED FROM THE MSU-1", 1, 60, (220, 230, 255))
    centred(img, font, "DATA PORT IN A LETTERBOX", 1, 72, (220, 230, 255))
    centred(img, font, "SUPERFORGE", 2, 100, (255, 255, 255))
    a = min(1.0, max(0.0, (dur - t) / 1.2))            # fade out to black
    return img * a


def caption(img: np.ndarray, font, s: str, t: float) -> None:
    """The rail's name on a plate, lower left, sliding in."""
    if t >= CAPTION_S:
        return
    m = text_mask(font, s, 1)
    w = m.shape[1] + 8
    slide = int(max(0.0, 1 - t / 0.25) * -(w + 8))
    x, y = 8 + slide, H - 20
    lo, hi = max(0, x), min(W, x + w)
    if hi > lo:
        img[y:y + 13, lo:hi] = img[y:y + 13, lo:hi] * 0.35
    if x + 4 >= 0:
        stamp(img, m, x + 4, y + 3, (255, 230, 120))


# =============================================================================
# footage + music
# =============================================================================

def film(rails_dir: Path, work: Path, frames: int) -> dict[str, list[np.ndarray]]:
    from PIL import Image
    out = {}
    for rail, _, boot, top, pad in SHOTS:
        rom = rails_dir / f"{rail}.sfc"
        if not rom.exists():
            raise SystemExit(f"{rom} is not built — run `make {rail}` first")
        m = Machine(str(rom)).advance(boot)
        m.advance(2, pad1={"start": True})
        m.advance(30)
        shots = []
        raw = work / "raw.png"
        for i in range(frames):
            m.advance(1, pad1=pad(i))
            m.take_screenshot(str(raw))
            a = np.asarray(Image.open(raw).convert("RGB"))
            y = SHOT_TOP + top
            shots.append(a[y:y + H, 16:16 + W].copy())
        Machine.close_current()
        out[rail] = shots
        print(f"gen_msu1_fmv_content: filmed {rail} ({frames} frames)", flush=True)
    return out


def record_song(rom: Path, work: Path, seconds: float) -> tuple[np.ndarray, int]:
    """msu1_demo with no .msu beside it plays drive_song on the SPC."""
    d = work / "spc"
    d.mkdir(exist_ok=True)
    shutil.copy(rom, d / "msu1_demo.sfc")
    wav = work / "drive_song.wav"
    r = MesenRunner(enable_audio=True)
    try:
        r.boot_rom(str(d / "msu1_demo.sfc"), frames=1)
        r.start_audio_recording(str(wav))
        r.wait_frames(int(seconds * 60))
        r.stop_audio_recording()
    finally:
        r.stop()
    x, rate = g.read_wav(wav)
    onset = int(np.argmax(np.abs(x.mean(1)) > 0.01))
    return x[onset:], rate


def beat_grid(x: np.ndarray, rate: int) -> tuple[float, float]:
    """-> (beat period s, first downbeat s): spectral-flux autocorrelation,
    beats of 0.3-1.0 s; the bar phase maximises flux on a 4-beat grid."""
    hop = rate // 100
    win = 1024
    mono = x.mean(1)
    rows = [np.abs(np.fft.rfft(mono[i:i + win] * np.hanning(win)))
            for i in range(0, len(mono) - win, hop)]
    S = np.log1p(np.array(rows))
    flux = np.maximum(np.diff(S, axis=0), 0).sum(1)
    flux -= flux.mean()
    ac = np.correlate(flux, flux, "full")[len(flux) - 1:]
    lo, hi = 30, 100
    beat = lo + int(np.argmax(ac[lo:hi]))
    bar = 4 * beat
    phase = max(range(bar), key=lambda p: flux[p::bar].sum())
    return beat / 100.0, phase / 100.0


def soundtrack(x: np.ndarray, rate: int, seconds: float) -> np.ndarray:
    """The first `seconds` at 44.1 kHz, a 2 s fade at the end (played once)."""
    y = g.resample(x[:int(seconds * rate)], rate, g.PCM_RATE)
    n = int(2.0 * g.PCM_RATE)
    y[-n:] *= np.linspace(1, 0, n)[:, None]
    return y


# =============================================================================
# the timeline
# =============================================================================

def build_timeline(bar_s: float, downbeat_s: float):
    """-> (segments, total s). A segment: (start, end, kind, key)."""
    def bars(s):
        return max(1, round(s / bar_s)) * bar_s
    t = 0.0
    segs = []
    title = downbeat_s + bars(TITLE_S - downbeat_s) if downbeat_s < TITLE_S else downbeat_s
    segs.append((0.0, title, "title", None))
    t = title
    for i, shot in enumerate(SHOTS):
        d = bars(CLIP_S)
        segs.append((t, t + d, "clip", i))
        t += d
    segs.append((t, t + END_S, "end", None))
    return segs, t + END_S


def picture(segs, total, t: float, font, footage) -> tuple[np.ndarray, object]:
    """The film at time t -> (image uint8, palette group key)."""
    for si, (a, b, kind, key) in enumerate(segs):
        if a <= t < b or si == len(segs) - 1:
            break
    lt = t - a

    def shot_img(si2, lt2):
        a2, b2, kind2, key2 = segs[si2]
        if kind2 == "title":
            return title_card(font, lt2)
        if kind2 == "end":
            return end_card(font, lt2, b2 - a2)
        rail, cap = SHOTS[key2][0], SHOTS[key2][1]
        src = footage[rail]
        img = src[min(len(src) - 1, int(round(lt2 * v8.NTSC_HZ)))].astype(np.float64)
        caption(img, font, cap, lt2)
        return img

    img = shot_img(si, lt)
    group = (si, int(lt))                     # a palette a second per shot
    if si > 0 and lt < XFADE_S:              # dissolve from the shot before
        pa, pb = segs[si - 1][0], segs[si - 1][1]
        w = lt / XFADE_S
        img = img * w + shot_img(si - 1, pb - pa + lt) * (1 - w)
        group = ("x", round(t * 1000))       # dissolves get their own palette
    if kind == "title" and lt < 0.5:
        group = ("t", round(t * 1000))       # the fade-in too
    if kind == "end" and lt > (b - a) - 1.2:
        group = ("e", round(t * 1000))       # and the fade-out
    return np.clip(np.round(img), 0, 255).astype(np.uint8), group


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", type=Path,
                    default=SUPERFORGE / "build" / "msu1_fmv_demo.sfc")
    ap.add_argument("--song-rom", type=Path,
                    default=SUPERFORGE / "build" / "msu1_demo.sfc")
    ap.add_argument("--rails-dir", type=Path, default=SUPERFORGE / "build")
    ap.add_argument("--frames-out", type=Path,
                    help="also write the NTSC source pictures here (PNG)")
    args = ap.parse_args(argv)
    base = args.rom.with_suffix("")
    work = args.rom.parent / "msu1_fmv_content"
    work.mkdir(parents=True, exist_ok=True)
    font = load_font(SUPERFORGE / "build" / "assets" / "font_2bpp.bin")

    x, rate = record_song(args.song_rom, work, 52.0)
    beat_s, down_s = beat_grid(x, rate)
    segs, total = build_timeline(4 * beat_s, down_s)
    print(f"gen_msu1_fmv_content: beat {beat_s:.2f} s, downbeat {down_s:.2f} s, "
          f"film {total:.2f} s", flush=True)
    longest = max(b - a for a, b, k, _ in segs if k == "clip")
    footage = film(args.rails_dir, work, int((longest + XFADE_S) * v8.NTSC_HZ) + 4)

    y = soundtrack(x, rate, total + 0.5)
    g.write_pcm(Path(f"{base}-1.pcm"), g.to_int16(y), 0)

    streams = {}
    for region, hz, per in (("ntsc", v8.NTSC_HZ, v8.PER_FRAME),
                            ("pal", v8.PAL_HZ, v8.PER_FRAME),
                            ("ntsc_slow", v8.NTSC_HZ, v8.PER_SLOW),
                            ("pal_slow", v8.PAL_HZ, v8.PER_SLOW)):
        n = v8.frames_for(total, hz, per)
        pics, groups = zip(*(picture(segs, total, t, font, footage)
                             for t in v8.frame_times(hz, n, per)))
        if region == "ntsc" and args.frames_out:
            from PIL import Image
            args.frames_out.mkdir(parents=True, exist_ok=True)
            for k, p in enumerate(pics):
                Image.fromarray(p).save(args.frames_out / f"{k:04d}.png")
        streams[region] = v8.encode_stream(list(pics), list(groups))
        print(f"gen_msu1_fmv_content: {region} {n} frames encoded", flush=True)
    v8.write_file(Path(f"{base}.msu"), streams["ntsc"], streams["pal"],
                  streams["ntsc_slow"], streams["pal_slow"])
    print(f"gen_msu1_fmv_content: {base}.msu + {base}-1.pcm ({total:.2f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
