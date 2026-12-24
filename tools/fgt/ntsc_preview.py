#!/usr/bin/env python3
"""ntsc_preview.py — an approximate NTSC COMPOSITE view of a 256-wide SNES frame.

    python3 tools/fgt/ntsc_preview.py IN.png OUT.png [--scale 3] [--crop x0,y0,x1,y1]
                                      [--merge] [--luma-mhz 3.0] [--i-mhz 1.3] [--q-mhz 0.4]

An emulator screenshot is pixel-sharp; a real console on composite (or RF,
which is worse) is not. The owner judges art on a 1992 SNES through a TV, so
before/after comparisons of fine art (the title car) are made through this.
It is a preview tool, not an emulator filter: it never touches the ROM.

THE MODEL (in the spirit of blargg's snes_ntsc, written from the published
NTSC facts, not from its code):

  * Timing. The SNES master clock is 21.477 MHz (6 x the 3.579545 MHz colour
    subcarrier); a low-resolution dot is 4 master clocks (5.37 MHz), so one
    subcarrier cycle spans 1.5 dots. The signal is simulated at the master
    clock, 4 samples per dot (the PPU's output held for the whole dot).
    A line is 1364 clocks, 1364 mod 6 = 2, so the subcarrier phase steps
    120 degrees from line to line (the SNES's three-phase dot pattern).
    `--merge` averages two frames whose phase differs by 180 degrees (what a
    blended still looks like with dot crawl averaged out); the default is one
    frame, the harsher view.
  * Encoding. RGB (gamma-encoded, as the PPU's DAC outputs it — no
    linearisation) to YIQ with the FCC matrix; composite = Y + I cos(p) +
    Q sin(p). Sync, burst, set-up and the 33-degree I/Q axis rotation are left
    out: they do not change what reaches the eye for a decoded picture.
  * Decoding, as a cheap consumer set does it (no comb filter):
      luma   = composite through a boxcar of one subcarrier period (a notch:
               zero response at 3.58 MHz and its harmonics) and a Gaussian
               low-pass whose -3 dB point is `--luma-mhz` (3.0);
      chroma = composite x 2cos(p) and x 2sin(p), each through a Gaussian
               low-pass at `--i-mhz` (1.3) and `--q-mhz` (0.4) — the narrow
               I/Q bandwidths broadcast NTSC specifies. Fine luma detail near
               3.58 MHz therefore leaks into chroma (cross-colour, rainbowing
               on dithering) and residual chroma into luma (dot crawl).
  * Not modelled: RF modulation noise, ringing/sharpening of real filters,
    the CRT's spot, scanline gaps and phosphor mask, overscan, gamma of the
    tube. Gaussians do not ring, so this is if anything a little KIND to the
    art; anything that does not survive it will not survive a real TV.

Input may be 256 wide (one sample per dot) or 512 wide (a doubled emulator
screenshot: pairs averaged), any height — the emulator's screenshot is 239
lines with the 224-line picture starting at row 7. Rows are handled
independently (composite smear is horizontal). The output is resized to scale x the dot grid (each line
repeated), for viewing.
"""
from __future__ import annotations

import argparse
import sys

import numpy as np
from PIL import Image

MASTER_HZ = 21_477_272.7
FSC_HZ = MASTER_HZ / 6.0
SAMPLES_PER_DOT = 4
LINE_PHASE_STEP = 2            # 1364 mod 6: master clocks of phase gained per line

RGB2YIQ = np.array([[0.299, 0.587, 0.114],
                    [0.596, -0.274, -0.322],
                    [0.211, -0.523, 0.312]])
YIQ2RGB = np.linalg.inv(RGB2YIQ)


def gaussian_taps(cutoff_hz: float, fs: float = MASTER_HZ) -> np.ndarray:
    """a Gaussian FIR whose amplitude response is -3 dB at cutoff_hz."""
    sigma_f = cutoff_hz / np.sqrt(2.0 * np.log(np.sqrt(2.0)))
    sigma_t = fs / (2.0 * np.pi * sigma_f)                 # in samples
    n = int(np.ceil(4.0 * sigma_t))
    x = np.arange(-n, n + 1, dtype=np.float64)
    k = np.exp(-0.5 * (x / sigma_t) ** 2)
    return k / k.sum()


def filt(rows: np.ndarray, taps: np.ndarray) -> np.ndarray:
    """filter each row (edge-extended, so the frame's border is not dimmed)."""
    n = len(taps) // 2
    padded = np.pad(rows, ((0, 0), (n, n)), mode="edge")
    out = np.empty_like(rows)
    for y in range(rows.shape[0]):
        out[y] = np.convolve(padded[y], taps, mode="valid")
    return out


def load_dots(path: str) -> np.ndarray:
    a = np.asarray(Image.open(path).convert("RGB"), dtype=np.float64) / 255.0
    h, w = a.shape[:2]
    if w == 512:
        a = 0.5 * (a[:, 0::2] + a[:, 1::2])
        if h >= 448:
            a = 0.5 * (a[0::2] + a[1::2])
    elif w != 256:
        raise SystemExit(f"{path}: {w} wide — expected a 256- or 512-wide SNES frame")
    return a


def composite_frame(rgb: np.ndarray, frame_phase: int, luma_mhz: float, i_mhz: float,
                    q_mhz: float) -> np.ndarray:
    """rgb (H, 256, 3) in 0..1 -> decoded RGB at the master-clock rate (H, 1024, 3)."""
    h, w = rgb.shape[:2]
    yiq = rgb @ RGB2YIQ.T
    yiq = np.repeat(yiq, SAMPLES_PER_DOT, axis=1)           # the DAC holds each dot
    n = yiq.shape[1]
    t = np.arange(n)[None, :] + (np.arange(h)[:, None] * LINE_PHASE_STEP + frame_phase)
    ph = 2.0 * np.pi * t / 6.0                              # 6 master clocks per cycle
    c, s = np.cos(ph), np.sin(ph)
    sig = yiq[..., 0] + yiq[..., 1] * c + yiq[..., 2] * s

    # a one-cycle boxcar (6 samples) convolved with [1/2, 1/2]: symmetric, so
    # the luma does not shift, and still zero at 3.58 MHz and its harmonics
    notch = np.array([0.5, 1, 1, 1, 1, 1, 0.5]) / 6.0
    luma = filt(filt(sig, notch), gaussian_taps(luma_mhz * 1e6))
    i = filt(2.0 * sig * c, gaussian_taps(i_mhz * 1e6))
    q = filt(2.0 * sig * s, gaussian_taps(q_mhz * 1e6))
    out = np.stack([luma, i, q], axis=-1) @ YIQ2RGB.T
    return out


def ntsc(rgb: np.ndarray, merge: bool = False, luma_mhz: float = 3.0, i_mhz: float = 1.3,
         q_mhz: float = 0.4) -> np.ndarray:
    """rgb (H, 256, 3) 0..1 -> (H, 1024, 3) 0..1, decoded composite."""
    out = composite_frame(rgb, 0, luma_mhz, i_mhz, q_mhz)
    if merge:
        out = 0.5 * (out + composite_frame(rgb, 3, luma_mhz, i_mhz, q_mhz))
    return np.clip(out, 0.0, 1.0)


def to_image(dec: np.ndarray, scale: int) -> Image.Image:
    h = dec.shape[0]
    img = Image.fromarray(np.round(dec * 255).astype(np.uint8))
    # horizontally: area-resample the 1024 samples to 256*scale; vertically: repeat lines
    img = img.resize((256 * scale, h), Image.BOX)
    return img.resize((256 * scale, h * scale), Image.NEAREST)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("--scale", type=int, default=3)
    ap.add_argument("--crop", help="x0,y0,x1,y1 in dots, applied to the output (after filtering)")
    ap.add_argument("--merge", action="store_true", help="average two frames 180 degrees apart")
    ap.add_argument("--luma-mhz", type=float, default=3.0)
    ap.add_argument("--i-mhz", type=float, default=1.3)
    ap.add_argument("--q-mhz", type=float, default=0.4)
    a = ap.parse_args()
    rgb = load_dots(a.inp)
    dec = ntsc(rgb, a.merge, a.luma_mhz, a.i_mhz, a.q_mhz)
    if a.crop:
        x0, y0, x1, y1 = (int(v) for v in a.crop.split(","))
        dec = dec[y0:y1, x0 * SAMPLES_PER_DOT:x1 * SAMPLES_PER_DOT]
        img = Image.fromarray(np.round(dec * 255).astype(np.uint8))
        img = img.resize(((x1 - x0) * a.scale, (y1 - y0)), Image.BOX)
        img = img.resize(((x1 - x0) * a.scale, (y1 - y0) * a.scale), Image.NEAREST)
    else:
        img = to_image(dec, a.scale)
    img.save(a.out)
    print(f"wrote {a.out} ({img.size[0]}x{img.size[1]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
