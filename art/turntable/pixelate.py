#!/usr/bin/env python3
"""pixelate.py: raw Blender data frames -> indexed sprites.

    python3 art/turntable/pixelate.py --model pico --work build/turntable

Input is what render.py writes: supersampled RGB PNGs whose channels are R = sunlight,
G = material id, B = ambient occlusion. Output is the art you check in:

    art/turntable/frames/<model>_t<t>.png    33 frames side by side, indexed

How a sprite pixel is decided (no colour matching anywhere):

  1. ROLE. Each sprite pixel covers ss x ss raw samples. The samples vote by
     material id; small important parts (lamps, glass) get a heavier vote so
     they survive at 15 px. If under half the samples hit the car, the pixel
     is empty (or drop shadow, if the shadow mesh fills it).
  2. STEP. The winning material's samples are averaged for brightness
     (sunlight plus a share of open sky), and that picks the step on the
     role's ramp: five body steps; glass dark or lit.
  3. CLEAN-UP. Lone pixels that disagree with everything round them are
     folded into their neighbours; the top edge of each sunlit pane gets the
     glass highlight (near tiers only); the two mirror-symmetric views (a = 0
     and a = 32) are forced exactly symmetric.
  4. OUTLINE. Every empty pixel 4-adjacent to the car becomes index 15, as
     does the drop shadow. Tiers 5 and 6 get the shadow but no outline ring:
     a 14 px car in a 16 px box has no room for one, and a 5 px car ringed in
     black reads as a black dot.
  5. FIT. Each frame is rendered with a margin; a pixel outside the box is an
     error, never a silent crop.

"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rig as RC  # noqa: E402

M = RC.MAT_ID
CAR_IDS = [M["body"], M["glass"], M["tyre"], M["spokeA"], M["spokeB"],
           M["lamp"], M["tail"], M["trim"], M["bodydk"]]

# vote weight per material, per tier group: small features must not vanish
VOTE = {
    "near": {"body": 1.0, "bodydk": 1.0, "glass": 1.15, "tyre": 1.0, "spokeA": 1.3,
             "spokeB": 1.3, "lamp": 1.7, "tail": 1.9, "trim": 0.9},
    "far": {"body": 1.0, "bodydk": 1.0, "glass": 1.3, "tyre": 1.1, "spokeA": 1.2,
            "spokeB": 1.2, "lamp": 1.6, "tail": 2.6, "trim": 0.7},
    # at 5..7 px the paint has to win: black parts only where they fill the pixel
    "tiny": {"body": 1.0, "bodydk": 1.0, "glass": 1.1, "tyre": 0.55, "spokeA": 0.6,
             "spokeB": 0.6, "lamp": 1.2, "tail": 2.6, "trim": 0.45},
}
# brightness = SUN * sunlight + SKY * open-sky fraction; thresholds between
# ramp steps. With these, a roof lands on body step 4, a face square to the
# camera on 3, a face edge-on to the sun on 2, anything shadowed or buried on
# 1, and step 5 is left for the sun's glint.
SUN, SKY = 1.02, 0.22
BODY_T = [0.15, 0.42, 0.68, 0.86]       # -> body steps 1..5
GLASS_T = [0.50]                        # -> glass steps 6..7; 8 is the glint (below)


def tier_cfg(t):
    """Per-tier pixel rules. t = -1 is the showroom still."""
    if t in (0, 1, 2, 3, -1):
        return dict(vote=VOTE["near"], cover=0.5, outline=True, despeckle=True,
                    glint=t in (0, 1, -1), gain=1.12 if t == -1 else 1.0)
    # Far tiers are seen from a shallow angle: little roof, mostly shaded flank.
    # Left alone they come out a step too dark to carry the car's colour, so the
    # brightness is lifted with distance.
    if t == 4:
        return dict(vote=VOTE["far"], cover=0.5, outline=True, despeckle=False, gain=1.12)
    return dict(vote=VOTE["tiny"], cover=0.45, outline=False, despeckle=False,
                gain=1.36 if t == 5 else 1.50, top_step=4)     # no glint: it reads as pink


def load_palette(model):
    """palette.json: the model's five body colors, and the ten every model shares."""
    doc = json.loads((HERE / "palette.json").read_text())
    return [(255, 0, 255)] + [tuple(c) for c in doc["body"][model]] + [tuple(c) for c in doc["shared"]]


def block_view(a, ss):
    h, w = a.shape[0] // ss, a.shape[1] // ss
    return a.reshape(h, ss, w, ss).transpose(0, 2, 1, 3).reshape(h, w, ss * ss)


def quantise(raw, ss, cfg):
    """raw: HxWx3 uint8 data frame -> (index image, car mask) at sprite size."""
    shade = block_view(SUN * raw[..., 0].astype(np.float32) / 255.0
                       + SKY * raw[..., 2].astype(np.float32) / 255.0, ss)
    shade = shade * cfg.get("gain", 1.0)
    ids = block_view(raw[..., 1], ss)
    n = ss * ss
    h, w = ids.shape[:2]
    names = {v: k for k, v in M.items()}
    counts = {k: (ids == k).sum(-1) for k in CAR_IDS + [M["shadow"]]}
    car_cov = sum(counts[k] for k in CAR_IDS) / n
    sh_cov = counts[M["shadow"]] / n
    score = np.stack([counts[k] * cfg["vote"][names[k]] for k in CAR_IDS], -1)
    win = np.array(CAR_IDS)[score.argmax(-1)]
    is_car = car_cov >= cfg["cover"]
    # brightness of the winning material inside each pixel
    wmask = ids == win[..., None]
    lum = (shade * wmask).sum(-1) / np.maximum(wmask.sum(-1), 1)
    out = np.zeros((h, w), np.uint8)
    body = np.minimum(np.digitize(lum, BODY_T) + 1, cfg.get("top_step", 5))
    glass = np.digitize(lum, GLASS_T) + 6
    fixed = {M["tyre"]: RC.IDX_TYRE, M["spokeA"]: RC.IDX_SPOKE_A, M["spokeB"]: RC.IDX_SPOKE_B,
             M["lamp"]: RC.IDX_LAMP, M["tail"]: RC.IDX_TAIL, M["trim"]: RC.IDX_TRIM}
    out = np.where(win == M["body"], body, out)
    out = np.where(win == M["bodydk"], np.maximum(body - 1, 1), out)
    out = np.where(win == M["glass"], glass, out)
    for k, idx in fixed.items():
        out = np.where(win == k, idx, out)
    out = np.where(is_car, out, 0).astype(np.uint8)
    shadow = (~is_car) & ((car_cov + sh_cov) >= 0.5)
    return out, is_car, shadow


def neighbours4(a):
    """Stack of the four 4-neighbours of each cell (edges repeat)."""
    p = np.pad(a, 1, mode="edge")
    return np.stack([p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]], 0)


def despeckle(img, car):
    """Fold a body or glass pixel into its neighbours when it is a lone step:
    different from all four neighbours while at least three of them agree."""
    out = img.copy()
    nb = neighbours4(img)
    for lo, hi in ((1, 5), (6, 8)):
        inr = (img >= lo) & (img <= hi)
        nb_in = (nb >= lo) & (nb <= hi)
        for v in range(lo, hi + 1):
            agree = ((nb == v) & nb_in).sum(0)
            fix = inr & (img != v) & (agree >= 3) & ~(nb == img).any(0)
            out[fix] = v
    return out


def glint(img):
    """The glass highlight: the top edge of every sunlit pane (a step-7 pixel
    with no glass above it) becomes step 8, when the pane is at least three
    pixels deep there."""
    g = (img >= 6) & (img <= 8)
    up = np.zeros_like(g)
    up[1:] = g[:-1]
    d1 = np.zeros_like(g)
    d1[:-1] = g[1:]
    d2 = np.zeros_like(g)
    d2[:-2] = g[2:]
    out = img.copy()
    out[(img == 7) & ~up & d1 & d2] = 8
    return out


def finish(img, car, shadow, cfg):
    if cfg["despeckle"]:
        img = despeckle(img, car)
    if cfg.get("glint"):
        img = glint(img)
    out = img.copy()
    out[shadow & ~car] = RC.IDX_OUTLINE
    if cfg["outline"]:
        near = neighbours4(car).any(0) & ~car
        out[near] = RC.IDX_OUTLINE
    return out


def symmetrise(img):
    """Force left-right symmetry (the a = 0 and a = 32 views)."""
    w = img.shape[1]
    out = img.copy()
    out[:, w // 2:] = img[:, :w // 2][:, ::-1]
    return out


def crop(img, solid, box_w, box_h, label, strict=True):
    """Cut the box out of the rendered canvas. A CAR or SHADOW pixel outside
    the box is an error. An outline-only pixel outside it is dropped and
    counted: the car still fits, its outline just meets the box edge there."""
    m = RC.MARGIN
    inner = img[m:m + box_h, m:m + box_w]
    spill = img.copy()
    spill[m:m + box_h, m:m + box_w] = 0
    lost = 0
    if spill.any():
        hard = spill.astype(bool) & solid
        ys, xs = np.nonzero(spill)
        msg = (f"{label}: {len(ys)} px outside the {box_w}x{box_h} box "
               f"(x {xs.min() - m}..{xs.max() - m}, y {ys.min() - m}..{ys.max() - m})")
        if hard.any():
            if strict:
                raise SystemExit("pixelate: car pixels do not fit — " + msg)
            print("  WARN " + msg)
        else:
            lost = len(ys)
    return inner, lost


def extent(img):
    ys, xs = np.nonzero(img)
    m = RC.MARGIN
    return xs.min() - m, xs.max() - m, ys.min() - m, ys.max() - m


def save_indexed(arr, pal, path):
    im = Image.fromarray(arr, "P")
    flat = []
    for c in pal:
        flat.extend(c)
    im.putpalette(flat)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, transparency=0, optimize=False)


def do_tier(model, t, work, strict=True):
    bw, bh, _ = RC.TIERS[t]
    ss = RC.SUPERSAMPLE[t]
    cfg = tier_cfg(t)
    strip = np.zeros((bh, bw * RC.N_ANGLES), np.uint8)
    ext = [99, -99, 99, -99]
    clipped = []
    for a in range(RC.N_ANGLES):
        raw = np.asarray(Image.open(work / f"{model}_t{t}_a{a:02d}.png").convert("RGB"))
        img, car, shadow = quantise(raw, ss, cfg)
        if a in (0, RC.N_ANGLES - 1):
            img, car, shadow = symmetrise(img), symmetrise(car), symmetrise(shadow)
        img = finish(img, car, shadow, cfg)
        e = extent(img)
        ext = [min(ext[0], e[0]), max(ext[1], e[1]), min(ext[2], e[2]), max(ext[3], e[3])]
        strip[:, a * bw:(a + 1) * bw], lost = crop(img, car | shadow, bw, bh,
                                                   f"{model} t{t} a{a}", strict)
        if lost:
            clipped.append(f"a{a}:{lost}")
    print(f"  {model} t{t}: x {ext[0]}..{ext[1]} of 0..{bw - 1},  "
          f"y {ext[2]}..{ext[3]} of 0..{bh - 1}  (anchor row {RC.ANCHOR_Y[t]})"
          + (f"   OUTLINE CLIPPED at the box edge: {' '.join(clipped)}" if clipped else ""))
    return strip


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--tiers", default=",".join(str(t) for t in range(RC.N_TIERS)))
    ap.add_argument("--work", type=Path, default=HERE.parents[1] / "build" / "turntable")
    ap.add_argument("--out", type=Path, default=HERE / "frames")
    ap.add_argument("--lenient", action="store_true", help="warn instead of failing on overflow")
    a = ap.parse_args()
    pal = load_palette(a.model)
    for t in (int(x) for x in a.tiers.split(",")):
        save_indexed(do_tier(a.model, t, a.work, strict=not a.lenient), pal, a.out / f"{a.model}_t{t}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
