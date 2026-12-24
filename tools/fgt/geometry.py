#!/usr/bin/env python3
"""geometry.py — SUPERFORGE GT: the one source of truth for the race camera.

Every number the engine, the asset generators and the artists share about the
race view lives here: the pinhole camera, the scanline bands, the sprite size
tiers and the world scale. Nothing else may restate one of these numbers — the
generators import this module, and the engine reads the `.inc` it emits.

THE CAMERA (a true pinhole over a flat ground plane)

    screen is 256 x 224. Lines 0..SEAM-1 are the Mode 1 sky band, lines
    SEAM..223 are the Mode 7 floor band.

    A ground point at forward distance v (texels, measured along the view
    direction from the point directly below the camera) and lateral offset u
    (texels, + = right) lands on

        sy = Y_H + H_CAM * FOCAL / v
        sx = 128 + u * FOCAL / v

    so scanline sy shows ground distance  v(sy) = H_CAM * FOCAL / (sy - Y_H)
    at a horizontal scale of             S(sy) = H_CAM / (sy - Y_H)   texels/px.

    The Mode 7 matrix for camera heading theta (0 = north = -y, clockwise +):
        A =  S cos    B = -S sin
        C =  S sin    D =  S cos
    rotating about the PIVOT — the ground point PIVOT_FWD texels ahead of the
    camera's ground point, which is the world point that would appear at screen
    (128, PIVOT_LINE). PIVOT_LINE is below the picture; that is fine, it is a
    register value and not a visible row.

WORLD SCALE
    1 texel = 1 world px. The world is a 4096 x 4096 texel torus (512 x 512
    Mode 7 tiles). A car is CAR_W texels wide and CAR_L long. Speeds are in
    texels per frame; the HUD shows  km/h = speed * KMH_PER_PXF.
"""
from __future__ import annotations

import math

# --- the picture -------------------------------------------------------------
# The race camera is "camera d" (the owner's choice, 2026-11-22; docs/fgt/
# design.md 2.1): a 72-line sky band, a 60-degree lens and a far clip of 556
# texels, with the streamed window centred STREAM_AHEAD texels ahead of the
# Mode 7 pivot so the far corners of the view stay inside it.
SCREEN_W = 256
SCREEN_H = 224
SEAM = 72                 # first Mode 7 scanline; the sky band is lines 0..71
FLOOR_LINES = SCREEN_H - SEAM          # 152
HUD_LINES = 24            # the BG3 HUD strip occupies lines 0..23 of the sky
SKY_SPLIT = 24            # sky parallax seam: lines 0..23 "far" (behind the HUD:
                          # nothing is drawn there), lines 24..71 "near" (the
                          # horizon panorama, its clouds and moon included)
POSE_ROWS = 128           # matrix rows stored per heading (512 B a pose)
POSE_UNIQUE = 2 * POSE_ROWS - FLOOR_LINES   # 104 lines with a row of their own;
POSE_PAIRS = POSE_ROWS - POSE_UNIQUE        # the 48 below share a row in 24 pairs

# --- the camera --------------------------------------------------------------
Y_H = 57.0                # geometric horizon scanline (15 lines above SEAM)
FOCAL = 224.0             # focal length in screen px (hFOV = 59.5 deg)
H_CAM = 37.2              # camera height above the ground, texels
PIVOT_LINE = int(Y_H + FOCAL)          # 281
assert PIVOT_LINE == Y_H + FOCAL, "the pivot line must be a whole scanline"
PIVOT_FWD = H_CAM         # the pivot's forward distance from the camera
CAR_LINE = 202            # scanline of the player car's ground contact point
CAR_FWD = H_CAM * FOCAL / (CAR_LINE - Y_H)   # 57.5 texels ahead of the camera
CAR_AHEAD_OF_PIVOT = CAR_FWD - PIVOT_FWD      # 20.3 texels
FAR_FWD = H_CAM * FOCAL / (SEAM - Y_H)        # 556 texels: the far clip
STREAM_AHEAD = 160        # the streamed 128 x 128-tile window's centre, texels
                          # ahead of the pivot along the view (0 = on the pivot)

# --- the art's camera --------------------------------------------------------
# The car frames were rendered for the camera before camera d (30.5 texels
# up, focal 192): each tier from atan(30.5 / (CAR_W * 192 / body_px)). Camera
# d sees each tier 0.3..1.1 degrees steeper, which a 30-px sprite does not
# resolve, so the frames were kept. render_depression_deg is what the renders
# used and what a re-render must use to reproduce the shipped frames.
RENDER_H_CAM = 30.5
RENDER_FOCAL = 192.0

# --- the world ---------------------------------------------------------------
WORLD_PX = 4096
WORLD_TILES = 512
CAR_W = 7.7               # car body width, texels   (~1.8 m)
CAR_L = 14.6              # car body length, texels  (~4.2 m, slightly short)
ROAD_W = 48               # nominal road width, texels (6 tiles, ~11 m)
KMH_PER_PXF = 60.0        # HUD km/h per texel/frame (NTSC)

# --- headings ----------------------------------------------------------------
POSES = 512               # camera headings baked into the pose table
POSE_STRIDE = 512         # bytes per pose: POSE_ROWS * 4
SPRITE_ANGLES = 64        # car view angles around the full circle
SPRITE_UNIQUE = SPRITE_ANGLES // 2 + 1        # 33 stored (0..180 deg), rest H-flip

# --- sprite size tiers -------------------------------------------------------
# (name, box_w, box_h, body_width_px). The body width is the car's rear-view
# width on screen at the tier's nominal distance; box sizes are built from
# 16x16 and 32x32 OBJ (OBSEL size pair 3).
TIERS = [
    # box_w, box_h, body_w
    (64, 48, 30.0),
    (64, 48, 24.0),
    (48, 32, 19.0),
    (32, 32, 15.0),
    (32, 16, 11.0),
    (16, 16, 7.5),
    (16, 16, 5.0),
]
N_TIERS = len(TIERS)


def scale_at(sy: float) -> float:
    """texels per screen pixel on scanline sy (sy > Y_H)."""
    return H_CAM / (sy - Y_H)


def fwd_at(sy: float) -> float:
    """forward ground distance from the camera shown on scanline sy."""
    return H_CAM * FOCAL / (sy - Y_H)


def line_of(v: float) -> float:
    """scanline a ground point at forward distance v lands on."""
    return Y_H + H_CAM * FOCAL / v


def body_px(v: float) -> float:
    """on-screen width of a car's rear view at forward distance v."""
    return CAR_W * FOCAL / v


def tier_distance(t: int) -> float:
    """the forward distance at which tier t's body width is exact."""
    return CAR_W * FOCAL / TIERS[t][2]


def tier_depression_deg(t: int) -> float:
    """camera depression angle to a car at tier t's nominal distance — the
    elevation the car artist renders that tier from."""
    return math.degrees(math.atan2(H_CAM, tier_distance(t)))


def render_depression_deg(t: int) -> float:
    """the elevation tier t's car frames were rendered from (the art's camera)."""
    return math.degrees(math.atan2(RENDER_H_CAM, CAR_W * RENDER_FOCAL / TIERS[t][2]))


def pose_row_of(line: int) -> int:
    """the pose row floor line `line` reads (pair-shared below POSE_UNIQUE)."""
    k = line - SEAM
    return k if k < POSE_UNIQUE else POSE_UNIQUE + (k - POSE_UNIQUE) // 2


def pose_row_line(r: int) -> float:
    """the scanline whose scale pose row r holds (a shared row: its pair's middle)."""
    return SEAM + (r if r < POSE_UNIQUE else POSE_UNIQUE + 2 * (r - POSE_UNIQUE) + 0.5)


def drawn_scale(sy: float) -> float:
    """texels per pixel the PPU draws on line sy: its pose row's scale."""
    return scale_at(pose_row_line(pose_row_of(int(math.floor(sy)))))


def drawn_fwd(sy: float) -> float:
    """forward ground distance the PPU draws at (fractional) line sy: the
    Mode 7 rows are (sy - PIVOT_LINE) from the pivot at the row's scale, so
    a pair-shared row is off the pinhole by up to a quarter of a line."""
    return PIVOT_FWD + drawn_scale(sy) * (PIVOT_LINE - sy)


# --- the finish orbit ----------------------------------------------------------
# After the player's flag the camera orbits the car once (design.md 2.1 "The
# finish orbit"). The camera keeps its height and distance — only the heading
# turns, and the pivot follows from it — so the orbit radius and elevation are
# the race camera's. ORBIT_OFFSET[t] is the heading offset (65536 = a turn)
# added to the chase heading t race ticks after the flag: nothing for the
# first ORBIT_FROM ticks, then a turn whose angular speed rises and falls on
# a half-cosine over ORBIT_EASE ticks at each end, complete at ORBIT_TO,
# behind the car again for the rest of the hold. Ticks, not frames: the hold
# is 330 race ticks on either console (scenes/race.asm runs a sixth tick in
# every fifth PAL frame).
ORBIT_HOLD = 330          # = forge_gt.inc FGT_FINISH_HOLD (asserted there)
ORBIT_FROM = 12           # ticks after the flag the camera holds the chase view
ORBIT_TO = 318            # ...and the tick the turn is complete
ORBIT_EASE = 72           # ticks the angular speed takes to rise, and to fall
ORBIT_CULL = 112          # texels: a rival this close to the player's car on
                          # both world axes is not drawn while the orbit runs
                          # (112 - CAR_FWD: none is ever nearer the camera
                          # than the player's car)


def orbit_offsets() -> list[int]:
    """ORBIT_HOLD + 1 heading offsets, unwrapped: 0 .. 65536, monotonic."""
    n = ORBIT_TO - ORBIT_FROM
    w = []
    for k in range(n):
        e = min(k + 0.5, n - k - 0.5)
        w.append(0.5 - 0.5 * math.cos(math.pi * e / ORBIT_EASE) if e < ORBIT_EASE else 1.0)
    total = sum(w)
    out, acc = [], 0.0
    for t in range(ORBIT_HOLD + 1):
        if ORBIT_FROM < t <= ORBIT_TO:
            acc += w[t - ORBIT_FROM - 1]
        out.append(int(round(65536 * acc / total)))
    assert out[0] == 0 and out[ORBIT_TO] == 65536 and out[-1] == 65536
    assert all(b >= a for a, b in zip(out, out[1:]))
    return out


def tier_for(v: float) -> int:
    """the tier drawn for a car at forward distance v: thresholds sit at the
    geometric mean of neighbouring nominal distances."""
    for t in range(N_TIERS - 1):
        if v < math.sqrt(tier_distance(t) * tier_distance(t + 1)):
            return t
    return N_TIERS - 1


if __name__ == "__main__":
    print(f"hFOV            {2 * math.degrees(math.atan(128 / FOCAL)):.1f} deg")
    print(f"far clip        {FAR_FWD:.1f} texels at line {SEAM}"
          f"  (scale {scale_at(SEAM):.3f} tex/px)")
    print(f"bottom line     {fwd_at(223):.1f} texels  (scale {scale_at(223):.3f})")
    print(f"car line {CAR_LINE}    {CAR_FWD:.1f} texels ahead of the camera,"
          f" {CAR_AHEAD_OF_PIVOT:.1f} ahead of the pivot")
    print(f"car on screen   {body_px(CAR_FWD):.1f} px wide at the car line")
    for t, (bw, bh, w) in enumerate(TIERS):
        print(f"tier {t}: box {bw}x{bh}  body {w:4.1f} px  at {tier_distance(t):6.1f} tex"
              f"  line {line_of(tier_distance(t)):5.1f}  depression {tier_depression_deg(t):4.1f} deg"
              f" (rendered {render_depression_deg(t):4.1f})")
