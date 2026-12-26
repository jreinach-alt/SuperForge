"""rig.py: the numbers the Blender rig, the pixel step and the ROM converter share.

Standard library only, so Blender's own Python can import it. From SUPERFORGE GT,
where they were the race camera's. For another game change the camera (H_CAM,
FOCAL), the model's width and length, and the ROLES: which palette entries are what.
The TIERS' boxes are also the engine's (engine/features/big_sprites): change both.
"""
from __future__ import annotations

import math

# --- the camera and the model, in the game's units ----------------------------
H_CAM = 30.5                          # camera height
FOCAL = 192                           # pixels: a thing d ahead is FOCAL * width / d wide
CAR_W, CAR_L = 7.7, 14.6              # the model's width and length
# (box_w, box_h, the model's width in pixels), near to far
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


def render_depression_deg(t: int) -> float:
    """How far down the camera looks at a model tier t's size."""
    return math.degrees(math.atan2(H_CAM, CAR_W * FOCAL / TIERS[t][2]))


N_ANGLES = 33                         # stored view angles, a = 0..32: half a circle, the rest is mirrored
ANGLE_STEP_DEG = 360.0 / 64           # 5.625

# --- model space -------------------------------------------------------------
# Every car is built 2.0 units wide and 3.8 long (length = 1.9 x width, the
# engine's 7.7 x 14.6 texel car), nose towards +Y, wheels on z = 0.
HALF_W = 1.0
HALF_L = HALF_W * CAR_L / CAR_W   # 1.896
UNITS_PER_TEXEL = 2.0 * HALF_W / CAR_W


def px_per_unit(t: int) -> float:
    """sprite pixels per model unit in tier t (body width = TIERS[t][2] px)."""
    return TIERS[t][2] / (2.0 * HALF_W)


# --- the render ----------------------------------------------------------------
MARGIN = 6                            # spare sprite pixels rendered round the box
SUPERSAMPLE = [6, 6, 8, 10, 12, 16, 16]      # raw pixels per sprite pixel, per tier
SHOW_FRAME = 40                       # timeline frame holding the showroom pose
SHOW_YAW_DEG = -146.0                 # nose towards the viewer, turned to the right

# --- anchors -------------------------------------------------------------------
# The ground point under the model's centre, as a sprite pixel. X is the box's
# centre line; Y is the row whose centre is the ground point, per tier: seen from
# above, a long model reaches well below its centre.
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

# material pass indices written by the rig into the green channel
MAT_ID = {
    "body": 1, "glass": 2, "tyre": 3, "spokeA": 4, "spokeB": 5,
    "lamp": 6, "tail": 7, "trim": 8, "shadow": 9, "bodydk": 10,
}
