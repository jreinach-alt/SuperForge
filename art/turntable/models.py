"""models.py: what the turntable renders, as numbers. Add yours here.

A model is a function that builds one object out of carlib's parts. Lengths are
model units: 2.0 wide, 2 * HL long, its nose toward +Y, standing on z = 0. The word
beside each part ("body", "glass", "tail"...) is its ROLE: which of the palette's
ramps it wears (rig.py). The example is SUPERFORGE GT's little hatchback.
"""
from __future__ import annotations

import carlib as CL
from carlib import HL, box, cyl, ellipsoid  # noqa: F401  (ellipsoid: det_mesh.py rebuilds it)


def pico_13(kit):
    """0 — PICO 13: compact front-drive hatchback. Tall, short bonnet, long
    roof to an upright tailgate, a lip spoiler over the rear screen."""
    CL.build_body(kit, dict(
        plan=[(-HL, 0.97), (-0.9, 1.0), (0.7, 0.99), (HL, 0.95)],
        rc_r=0.26, cl_r=0.36, rc_f=0.34, cl_f=0.50,
        z0=[(-HL, 0.36), (-1.62, 0.21), (1.45, 0.21), (HL, 0.38)],
        zs=[(-HL, 0.96), (-1.3, 1.00), (0.7, 0.97), (1.45, 0.86), (HL, 0.68)],
        zd=[(-HL, 1.00), (-1.3, 1.05), (0.9, 1.04), (1.5, 0.93), (HL, 0.72)],
        shoulder=0.95))
    CL.add_wheels(kit, [-1.14, 1.16], radius=0.33, width=0.27, outer=0.985, wedges=6)
    CL.build_cabin(kit, dict(
        roof=[(-1.80, None), (-1.34, 1.44), (-0.5, 1.55), (0.42, 1.51), (1.02, None)],
        gb=0.92, gr=0.74, side=(-1.30, 1.10), frame=0.05, crown=0.05))
    box(kit, "spoiler", (0, -1.36, 1.425), (1.12, 0.15, 0.045), "body", rot=(-0.06, 0, 0), bevel=0.012)
    box(kit, "tail", (0.62, -HL + 0.03, 0.80), (0.22, 0.10, 0.34), "tail", sym=True, bevel=0.02)
    box(kit, "plate", (0, -HL - 0.005, 0.62), (0.46, 0.04, 0.14), "lamp")
    box(kit, "rbump", (0, -HL + 0.02, 0.37), (1.30, 0.10, 0.14), "trim")
    cyl(kit, "exhaust", (0.48, -HL - 0.02, 0.30), 0.05, 0.10, "trim")
    box(kit, "head", (0.60, HL - 0.12, 0.69), (0.34, 0.16, 0.14), "lamp", sym=True, bevel=0.03)
    box(kit, "grille", (0, HL - 0.01, 0.57), (0.70, 0.06, 0.10), "trim")
    box(kit, "intake", (0, HL - 0.02, 0.41), (0.90, 0.06, 0.08), "tyre")


MODELS = {"pico": pico_13}
