"""rig_const.py — SUPERFORGE GT cars: numbers shared by the Blender rig and
the pixel pipeline.

Pure standard library, so both Blender's bundled Python and the project venv
can import it. Every race-camera number comes from tools/fgt/geometry.py; this
file only adds what is specific to the car sprites (supersampling, the palette
role layout, the per-tier anchor row).
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "tools" / "fgt"))
import geometry as G  # noqa: E402

N_MODELS = 8
N_ANGLES = G.SPRITE_UNIQUE            # 33 stored view angles, a = 0..32
ANGLE_STEP_DEG = 360.0 / G.SPRITE_ANGLES      # 5.625
TIERS = G.TIERS                       # (box_w, box_h, body_px)
N_TIERS = G.N_TIERS

# --- model space -------------------------------------------------------------
# Every car is built 2.0 units wide and 3.8 long (length = 1.9 x width, the
# engine's 7.7 x 14.6 texel car), nose towards +Y, wheels on z = 0.
HALF_W = 1.0
HALF_L = HALF_W * G.CAR_L / G.CAR_W   # 1.896
UNITS_PER_TEXEL = 2.0 * HALF_W / G.CAR_W


def px_per_unit(t: int) -> float:
    """sprite pixels per model unit in tier t (body width = TIERS[t][2] px)."""
    return TIERS[t][2] / (2.0 * HALF_W)


# --- the render ----------------------------------------------------------------
MARGIN = 6                            # spare sprite pixels rendered round the box
SUPERSAMPLE = [6, 6, 8, 10, 12, 16, 16]      # raw pixels per sprite pixel, per tier
SHOW_W, SHOW_H, SHOW_SS = 128, 80, 6
SHOW_FRAME = 40                       # timeline frame holding the showroom pose
SHOW_YAW_DEG = -146.0                 # nose towards the viewer, turned to the right

# --- anchors -------------------------------------------------------------------
# The ground point under the car's centre, as a sprite pixel. X is always the
# box centre line (the car is symmetric about x = box_w / 2, the seam between
# pixel box_w/2 - 1 and pixel box_w/2). Y is the ROW whose centre is the ground
# point. The art bible asks for box_h - 4 in every tier; that cannot hold in
# the near tiers (at 31.8 degrees a 57 px long car puts its rear ground edge
# 15 px below its centre), so the row is per tier and is published in
# anchors.json and fgt_car_meta.inc. See docs/fgt/dx_paper_cuts_cars.md.
ANCHOR_Y = [31, 35, 23, 25, 12, 12, 12]


def anchor(t: int) -> tuple[int, int]:
    return TIERS[t][0] // 2, ANCHOR_Y[t]


# --- the palette role layout (art bible section 2) ---------------------------
IDX_TRANSPARENT = 0
IDX_BODY = (1, 2, 3, 4, 5)
IDX_GLASS = (6, 7, 8)
IDX_TYRE = 9
IDX_SPOKE_A = 10
IDX_SPOKE_B = 11
IDX_LAMP = 12
IDX_TAIL = 13
IDX_TRIM = 14
IDX_OUTLINE = 15
# the SPARRA RS (model 1) only: its driver sits on the units' side, and the
# engine draws half the angles mirrored, which carries him into the other
# seat. So the model is rendered as TWO frame sets: "L", the driver in the
# car's left seat (x < 0), and "R", in its right. The engine picks the set per
# draw (docs/fgt/design.md §2.2, "The SPARRA RS's driver"). Set L keeps the
# model's own file names (car1_t<t>.png ...); set R's carry an "r" (car1r_...).
SEAT_MODEL = 1
SEATS = ("L", "R")


def tag(model, seat="L"):
    """The file-name stem of a model's frame set: car1 for set L, car1r for
    the SPARRA RS's set R."""
    if seat not in SEATS or (seat == "R" and model != SEAT_MODEL):
        raise SystemExit(f"model {model} has no seat set {seat!r}")
    return f"{model}r" if seat == "R" else f"{model}"


def seat_mirror_of(frame):
    """Set R's end-on view (a = 0 or 32) from set L's: the same car seen
    end-on with the driver in the other seat is exactly its mirror image, so
    it is not rendered again (a second render would differ by sampling)."""
    return frame[:, ::-1].copy()


# material pass indices written by the rig into the green channel
MAT_ID = {
    "body": 1, "glass": 2, "tyre": 3, "spokeA": 4, "spokeB": 5,
    "lamp": 6, "tail": 7, "trim": 8, "shadow": 9, "bodydk": 10,
}
