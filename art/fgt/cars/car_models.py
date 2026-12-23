"""car_models.py — SUPERFORGE GT: the eight cars, as numbers.

Each function builds one original car out of carlib parts. Lengths are model
units: the car is 2.0 wide, 2 * HL long, nose towards +Y, standing on z = 0.
One unit is about 0.9 m.

None of these is a real car. They are archetypes drawn from scratch, and the
names are invented for this game.
"""
from __future__ import annotations

import math

import carlib as CL
from carlib import HL, arch_flare, box, cyl, ellipsoid, hoop, prism, stripe, wing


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


def _ovoid(kit, name, c, r, role, rot=(0.0, 0.0, 0.0), seg=12, rings=8):
    """An ellipsoid built from explicit rings (a lathe about Z), so its faces
    come out in the same order in every Blender process — unlike
    bmesh.ops.create_uvsphere (see showroom/det_mesh.py)."""
    pts = []
    for i in range(1, rings):
        th = math.pi * i / rings                    # from the top down
        z, rr = math.cos(th), math.sin(th)
        pts.append([(r[0] * rr * math.cos(2 * math.pi * k / seg),
                     r[1] * rr * math.sin(2 * math.pi * k / seg), r[2] * z)
                    for k in range(seg)])
    pts.reverse()                                   # bottom ring first
    verts, faces, roles = CL.loft(pts, lambda i, j: role, cap0=role, cap1=role)
    ob = CL.make_obj(kit, name, verts, faces, roles, smooth=60.0)
    ob.location = c
    ob.rotation_euler = rot
    return ob


def _limb(kit, name, p0, p1, radius, role, sym=False, seg=8):
    """A round-ended rod from p0 to p1 (an arm). sym: also its mirror in X."""
    from mathutils import Vector
    out = []
    for sx in ((1, -1) if sym else (1,)):
        a = Vector((p0[0] * sx, p0[1], p0[2]))
        b = Vector((p1[0] * sx, p1[1], p1[2]))
        d = b - a
        q = d.to_track_quat("Z", "Y")
        L = d.length
        rings = []
        for zz, rr in ((-radius * 0.7, radius * 0.6), (0.0, radius), (L, radius),
                       (L + radius * 0.7, radius * 0.6)):
            rings.append([(rr * math.cos(2 * math.pi * k / seg),
                           rr * math.sin(2 * math.pi * k / seg), zz) for k in range(seg)])
        verts, faces, roles = CL.loft(rings, lambda i, j: role, cap0=role, cap1=role)
        ob = CL.make_obj(kit, name, verts, faces, roles, smooth=60.0)
        ob.location = a
        ob.rotation_euler = q.to_euler()
        out.append(ob)
    return out


def driver(kit, x, hip_yz=(-0.56, 0.66)):
    """An original racing driver for an open car, seated at x (the SPARRA RS's
    driver's seat; see `sparra_rs`).

    The look is a stock-car racing firesuit: a one-piece suit in the car's own
    paint (palette ramp 1..5, so a paint swap dresses the driver too) with
    darker side panels and a dark band across the back, a black collar, a
    white full-face helmet with a smoked (glass) visor and a paint-coloured
    crest stripe, white gloves at ten-to-two on a black wheel. Proportions are
    a little heroic (big helmet, broad shoulders, big gloves) so the figure
    reads at 15 px a unit.

    He is modelled in ONE seat; the other is empty (`sparra_rs`). The engine
    mirrors half the angles, which would carry him into the other seat, so the
    model is rendered twice, once with him in each seat, and the engine picks
    the set that puts him on the units' side (docs/fgt/design.md §2.2, "The
    SPARRA RS's driver"). Every part is symmetric about the figure's own
    centre line x, so the two renders are mirror images of each other."""
    hy, hz = hip_yz
    sh_y, sh_z = hy - 0.10, hz + 0.50               # shoulder line, leaning back a touch
    # legs, under the scuttle: mostly hidden
    box(kit, "drv_thigh", (x, hy + 0.32, hz + 0.04), (0.36, 0.62, 0.17), "body", bevel=0.05)
    # torso: wider at the shoulders, leaning back with the seat
    box(kit, "drv_torso", (x, hy - 0.05, hz + 0.27), (0.40, 0.28, 0.50), "body",
        rot=(0.16, 0, 0), taper=(1.20, 0.95), bevel=0.06)
    # the dark band across the back, and the dark side panels
    box(kit, "drv_backband", (x, hy - 0.195, hz + 0.29), (0.44, 0.04, 0.10), "bodydk",
        rot=(0.16, 0, 0), taper=(1.10, 1.0))
    for sx in (1, -1):
        box(kit, "drv_flank", (x + sx * 0.222, hy - 0.05, hz + 0.25), (0.03, 0.22, 0.40),
            "bodydk", rot=(0.16, 0, 0))
        # shoulders: round caps in the suit colour
        _ovoid(kit, "drv_shoulder", (x + sx * 0.20, sh_y, sh_z - 0.03), (0.095, 0.12, 0.085),
               "body")
    # the collar
    box(kit, "drv_collar", (x, sh_y, sh_z + 0.03), (0.20, 0.18, 0.07), "tyre", bevel=0.03)
    # the helmet: white, a smoked visor across its face, a paint-colour crest
    # stripe over the top
    head = (x, sh_y + 0.01, sh_z + 0.19)
    _ovoid(kit, "drv_helmet", head, (0.155, 0.175, 0.155), "lamp", seg=16, rings=10)
    _ovoid(kit, "drv_visor", (x, head[1] + 0.03, head[2] + 0.02), (0.140, 0.170, 0.095),
           "glass", seg=16, rings=10)
    _ovoid(kit, "drv_crest", (x, head[1], head[2] + 0.006), (0.045, 0.186, 0.166),
           "body", seg=16, rings=10)
    # the wheel: a black rim on its column, in front of the chest, its top
    # leaning back towards him
    wr, tilt = 0.18, 0.35
    wc = (x, hy + 0.42, hz + 0.20)                  # the rim's centre
    ring = hoop(kit, "drv_wheel", (0.0, 0.0, 0.0), wr, 0.032, "tyre", sweep=2 * math.pi,
                seg=16)[0]
    ring.location = wc
    ring.rotation_euler = (tilt, 0, 0)
    _limb(kit, "drv_column", (x, wc[1] + 0.02, wc[2]), (x, wc[1] + 0.40, wc[2] + 0.02),
          0.03, "tyre")
    # arms: shoulder -> elbow -> a white glove at ten-to-two ON the rim
    gx, gz = wr * math.sin(math.radians(60)), wr * math.cos(math.radians(60))
    for sx in (1, -1):
        glove = (x + sx * gx, wc[1] - gz * math.sin(tilt), wc[2] + gz * math.cos(tilt))
        elbow = (x + sx * 0.29, hy + 0.10, hz + 0.24)
        _limb(kit, "drv_upper", (x + sx * 0.23, sh_y + 0.02, sh_z - 0.05), elbow, 0.062, "body")
        _limb(kit, "drv_fore", elbow, (glove[0] + sx * 0.02, glove[1] - 0.05, glove[2] - 0.01),
              0.054, "body")
        _ovoid(kit, "drv_glove", glove, (0.072, 0.075, 0.072), "lamp")


def sparra_rs(kit, seat="L"):
    """1 — SPARRA RS: small light open roadster. Long bonnet, an open tub set
    well back, a framed windscreen, two seats, a roll hoop behind each
    headrest, and its driver (see `driver`) in the car's LEFT seat (seat "L",
    x < 0) or its RIGHT (seat "R"). The other seat is empty: its back and
    headrest show. The two renders are the SPARRA RS's two frame sets, the
    engine picking one per draw (docs/fgt/design.md §2.2)."""
    CL.build_body(kit, dict(
        plan=[(-HL, 0.93), (-1.0, 1.0), (0.3, 0.98), (HL, 0.90)],
        rc_r=0.30, cl_r=0.40, rc_f=0.42, cl_f=0.60,
        z0=[(-HL, 0.36), (-1.6, 0.19), (1.5, 0.19), (HL, 0.34)],
        zs=[(-HL, 0.76), (-1.3, 0.88), (-0.3, 0.86), (0.9, 0.82), (1.5, 0.72), (HL, 0.54)],
        zd=[(-HL, 0.79), (-1.3, 0.93), (-0.3, 0.91), (0.9, 0.90), (1.5, 0.78), (HL, 0.57)],
        shoulder=0.92))
    tub = box(kit, "tub", (0, -0.42, 1.00), (1.42, 1.02, 0.66), "tyre", bevel=0.06)[0]
    CL.cut(kit, kit.body, tub)
    CL.add_wheels(kit, [-1.18, 1.22], radius=0.33, width=0.28, outer=0.985, wedges=4)
    # two seats, each a back, a cushion and a headrest (the driver's helmet
    # stands in front of his)
    box(kit, "seat", (0.34, -0.84, 0.88), (0.46, 0.16, 0.56), "trim", sym=True, bevel=0.05,
        rot=(0.16, 0, 0))
    box(kit, "squab", (0.34, -0.50, 0.62), (0.46, 0.46, 0.10), "trim", sym=True, bevel=0.03)
    box(kit, "headrest", (0.34, -0.90, 1.27), (0.30, 0.12, 0.22), "trim", sym=True,
        bevel=0.05, rot=(0.16, 0, 0))
    if seat not in ("L", "R"):
        raise ValueError(f"sparra_rs: seat {seat!r} is not L or R")
    driver(kit, -0.34 if seat == "L" else 0.34)
    box(kit, "dash", (0, 0.04, 0.86), (1.30, 0.14, 0.12), "trim", bevel=0.03)
    hoop(kit, "hoop", (0.34, -0.92, 0.90), 0.17, 0.04, "trim", sym=True, squash=1.15)
    # the windscreen: a body-colour frame with the glass standing just proud of it
    box(kit, "wsframe", (0, 0.16, 1.05), (1.58, 0.05, 0.41), "body", rot=(0.62, 0, 0),
        taper=(0.90, 1.0), bevel=0.01)
    box(kit, "ws", (0, 0.16, 1.05), (1.44, 0.11, 0.30), "glass", rot=(0.62, 0, 0),
        taper=(0.90, 1.0))
    cyl(kit, "tail", (0.50, -HL + 0.02, 0.60), 0.105, 0.09, "tail", sym=True)
    cyl(kit, "tail_in", (0.26, -HL + 0.02, 0.60), 0.07, 0.08, "lamp", sym=True)
    box(kit, "rbump", (0, -HL + 0.03, 0.36), (1.00, 0.10, 0.10), "trim")
    cyl(kit, "exhaust", (0.10, -HL - 0.02, 0.33), 0.045, 0.10, "trim", sym=True)
    ellipsoid(kit, "head", (0.60, HL - 0.30, 0.66), (0.14, 0.17, 0.08), "lamp", sym=True)
    box(kit, "mouth", (0, HL - 0.005, 0.42), (0.56, 0.05, 0.11), "tyre", bevel=0.02)
    box(kit, "bulge", (0, 0.98, 0.90), (0.42, 0.90, 0.07), "body", taper=(0.7, 0.9), bevel=0.02)


def halcyon_c(kit):
    """2 — HALCYON C: 2+2 sport coupe. Long bonnet, a fastback roof falling to
    a short tail with a ducktail lip."""
    CL.build_body(kit, dict(
        plan=[(-HL, 0.96), (-1.1, 1.0), (0.5, 0.97), (HL, 0.91)],
        rc_r=0.24, cl_r=0.34, rc_f=0.38, cl_f=0.55,
        z0=[(-HL, 0.36), (-1.6, 0.18), (1.5, 0.18), (HL, 0.33)],
        zs=[(-HL, 0.88), (-1.3, 0.94), (0.6, 0.88), (1.45, 0.76), (HL, 0.58)],
        zd=[(-HL, 0.93), (-1.3, 1.00), (0.75, 0.95), (1.45, 0.82), (HL, 0.61)],
        shoulder=0.93))
    CL.add_wheels(kit, [-1.16, 1.20], radius=0.35, width=0.30, outer=0.985, wedges=6)
    CL.build_cabin(kit, dict(
        roof=[(-1.60, None), (-0.70, 1.36), (-0.28, 1.42), (0.12, 1.38), (0.80, None)],
        gb=0.90, gr=0.66, side=(-0.95, 0.9), frame=0.05, crown=0.06))
    box(kit, "ducktail", (0, -HL + 0.13, 1.00), (1.52, 0.24, 0.07), "body", rot=(-0.30, 0, 0),
        bevel=0.02)
    box(kit, "tail", (0.50, -HL + 0.03, 0.74), (0.46, 0.10, 0.12), "tail", sym=True, bevel=0.02)
    box(kit, "plate", (0, -HL - 0.005, 0.54), (0.44, 0.04, 0.13), "lamp")
    box(kit, "rbump", (0, -HL + 0.02, 0.35), (1.24, 0.10, 0.13), "trim")
    cyl(kit, "exhaust", (0.44, -HL - 0.02, 0.31), 0.05, 0.10, "trim", sym=True)
    box(kit, "head", (0.58, HL - 0.16, 0.615), (0.30, 0.20, 0.09), "lamp", sym=True, bevel=0.03)
    box(kit, "grille", (0, HL - 0.01, 0.47), (0.84, 0.06, 0.13), "trim", bevel=0.02)


def bison_v8(kit):
    """3 — BISON V8: heavy muscle coupe. Square, long flat bonnet with a scoop,
    upright cabin set back, pedestal spoiler, a full-width tail-lamp bar,
    fat rear tyres and twin stripes."""
    CL.build_body(kit, dict(
        plan=[(-HL, 0.99), (-1.0, 1.0), (0.8, 1.0), (HL, 0.97)],
        rc_r=0.25, cl_r=0.34, rc_f=0.30, cl_f=0.40,
        z0=[(-HL, 0.38), (-1.6, 0.20), (1.5, 0.20), (HL, 0.36)],
        zs=[(-HL, 0.92), (-1.2, 0.98), (0.8, 0.94), (1.6, 0.88), (HL, 0.76)],
        zd=[(-HL, 0.96), (-1.2, 1.02), (0.8, 1.00), (1.6, 0.93), (HL, 0.80)],
        shoulder=0.97, tuck=0.86))
    CL.add_wheels(kit, [(-1.16, 0.38, 0.38), (1.22, 0.35, 0.30)], outer=0.99, wedges=4)
    CL.build_cabin(kit, dict(
        roof=[(-1.40, None), (-0.92, 1.40), (-0.48, 1.44), (-0.02, 1.42), (0.52, None)],
        gb=0.90, gr=0.72, side=(-0.85, 0.5), frame=0.055, crown=0.05))
    fn = kit.fn
    stripe(kit, 0.56, HL - 0.10, 0.06, 0.26, fn["zd"])
    stripe(kit, -HL + 0.06, -1.42, 0.06, 0.26, fn["zd"])
    stripe(kit, fn["roof_span"][0] + 0.02, fn["roof_span"][1] - 0.02, 0.06, 0.26,
           lambda y: fn["roofz"](y) - 0.012, lift=0.014)
    box(kit, "scoop", (0, 1.02, 1.05), (0.50, 0.66, 0.13), "body", taper=(0.84, 0.86),
        bevel=0.02, roles={"front": "tyre"})
    wing(kit, -HL + 0.21, 1.13, 1.64, 0.26, role="body", struts=(0.60,), strut_role="body",
         angle=-0.12)
    box(kit, "tailbar", (0, -HL + 0.02, 0.80), (1.38, 0.08, 0.13), "tail", bevel=0.02)
    box(kit, "plate", (0, -HL - 0.005, 0.60), (0.42, 0.04, 0.12), "lamp")
    box(kit, "rbump", (0, -HL + 0.0, 0.46), (1.50, 0.10, 0.08), "trim", bevel=0.02)
    cyl(kit, "exhaust", (0.56, -HL - 0.01, 0.32), 0.045, 0.10, "trim", sym=True)
    box(kit, "grille", (0, HL - 0.01, 0.62), (1.30, 0.06, 0.17), "tyre", bevel=0.02)
    cyl(kit, "head", (0.56, HL + 0.01, 0.62), 0.085, 0.06, "lamp", sym=True)
    cyl(kit, "head2", (0.36, HL + 0.01, 0.62), 0.075, 0.06, "lamp", sym=True)
    box(kit, "fbump", (0, HL + 0.0, 0.44), (1.44, 0.10, 0.08), "trim", bevel=0.02)


def glacier_x4(kit):
    """4 — GLACIER X4: all-wheel-drive rally saloon. Three-box, tall on its
    springs, flared arches, a roof scoop, a lamp pod on the bonnet and a wing
    as high as the roof."""
    CL.build_body(kit, dict(
        plan=[(-HL, 0.97), (-1.0, 0.985), (0.7, 0.985), (HL, 0.94)], wmax=0.955,
        rc_r=0.27, cl_r=0.36, rc_f=0.32, cl_f=0.45,
        z0=[(-HL, 0.44), (-1.6, 0.25), (1.5, 0.25), (HL, 0.42)],
        zs=[(-HL, 0.98), (-1.2, 1.02), (0.7, 0.98), (1.5, 0.88), (HL, 0.70)],
        zd=[(-HL, 1.02), (-1.2, 1.07), (0.8, 1.05), (1.5, 0.94), (HL, 0.74)],
        shoulder=0.95))
    CL.add_wheels(kit, [-1.15, 1.18], radius=0.36, width=0.28, outer=0.975, wedges=6,
                  arch_gap=0.07, hub="lamp")
    CL.build_cabin(kit, dict(
        roof=[(-1.30, None), (-0.86, 1.50), (-0.30, 1.55), (0.24, 1.51), (0.86, None)],
        gb=0.91, gr=0.72, side=(-0.80, 0.9), frame=0.05, crown=0.05))
    for y in (-1.15, 1.18):
        arch_flare(kit, y, 0.36 + 0.07, 0.86, 1.0, thick=0.09)
        box(kit, "flap", (0.86, y - 0.50, 0.24), (0.24, 0.03, 0.30), "trim", sym=True)
    box(kit, "scoop", (0, 0.10, 1.61), (0.42, 0.40, 0.10), "body", taper=(0.85, 0.8),
        bevel=0.02, roles={"front": "tyre"})
    wing(kit, -1.38, 1.30, 1.62, 0.30, role="body", plates=0.16, struts=(0.50,),
         strut_role="body", angle=-0.10, strut_w=0.07)
    # the rally lamp pod: four lamps in a black housing on the bonnet's leading edge
    box(kit, "pod", (0, HL - 0.42, 0.98), (1.14, 0.14, 0.22), "tyre", bevel=0.03)
    for x in (0.14, 0.42):
        cyl(kit, "podlamp", (x, HL - 0.34, 0.985), 0.10, 0.06, "tyre", sym=True, cap_role="lamp")
    box(kit, "vent", (0.40, 0.98, kit.fn["zd"](0.98) - 0.03), (0.24, 0.30, 0.03), "tyre", sym=True)
    box(kit, "tail", (0.50, -HL + 0.04, 0.84), (0.34, 0.10, 0.17), "tail", sym=True, bevel=0.02)
    box(kit, "plate", (0, -HL - 0.005, 0.82), (0.40, 0.04, 0.12), "lamp")
    box(kit, "rbump", (0, -HL + 0.02, 0.50), (1.30, 0.10, 0.14), "trim")
    cyl(kit, "exhaust", (0.52, -HL - 0.03, 0.40), 0.07, 0.12, "trim")
    box(kit, "head", (0.60, HL - 0.12, 0.70), (0.32, 0.16, 0.12), "lamp", sym=True, bevel=0.03)
    box(kit, "grille", (0, HL - 0.01, 0.60), (0.70, 0.06, 0.11), "tyre")
    box(kit, "intake", (0, HL - 0.02, 0.46), (1.00, 0.06, 0.09), "trim")


def meridian_gt(kit):
    """5 — MERIDIAN GT: mid-engine sports car. Cab-forward, short falling
    nose, a long engine deck under a glass cover, side intakes ahead of the
    rear wheels, four round tail lamps."""
    CL.build_body(kit, dict(
        plan=[(-HL, 0.98), (-1.05, 1.0), (0.4, 0.975), (1.2, 0.955), (HL, 0.86)],
        rc_r=0.24, cl_r=0.34, rc_f=0.44, cl_f=0.62,
        z0=[(-HL, 0.36), (-1.6, 0.16), (1.5, 0.16), (HL, 0.28)],
        zs=[(-HL, 0.84), (-1.2, 0.90), (0.4, 0.78), (1.3, 0.62), (HL, 0.44)],
        zd=[(-HL, 0.90), (-1.1, 0.98), (0.4, 0.84), (1.3, 0.66), (HL, 0.46)],
        shoulder=0.93))
    CL.add_wheels(kit, [(-1.14, 0.37, 0.36), (1.20, 0.34, 0.28, 0.945)], outer=0.985, wedges=6)
    CL.build_cabin(kit, dict(
        roof=[(-1.32, None), (-0.22, 1.22), (0.12, 1.25), (0.42, 1.21), (1.12, None)],
        gb=0.88, gr=0.64, side=(-0.20, 1.0), rear="body", frame=0.05, crown=0.05))
    # the engine cover: a glass panel crossed by one slat, lying on the rear slope
    slope = math.atan2(1.22 - 0.99, 1.10)
    box(kit, "cover", (0, -0.74, 1.118), (0.80, 0.78, 0.03), "glass", rot=(slope, 0, 0),
        taper=(0.92, 1.0))
    for y in (-0.74,):
        box(kit, "slat", (0, y, 1.135 + (y + 0.74) * math.tan(slope)), (0.84, 0.11, 0.03),
            "body", rot=(slope, 0, 0))
    box(kit, "sidein", (0.965, -0.52, 0.62), (0.07, 0.36, 0.22), "tyre", sym=True, bevel=0.02)
    box(kit, "lip", (0, -HL + 0.10, 0.955), (1.52, 0.18, 0.05), "body", rot=(-0.22, 0, 0),
        bevel=0.015)
    box(kit, "rpanel", (0, -HL + 0.005, 0.70), (1.34, 0.04, 0.20), "tyre")
    cyl(kit, "tail", (0.56, -HL + 0.0, 0.70), 0.095, 0.08, "tail", sym=True)
    cyl(kit, "tail2", (0.33, -HL + 0.0, 0.70), 0.085, 0.08, "tail", sym=True)
    box(kit, "plate", (0, -HL - 0.005, 0.70), (0.30, 0.05, 0.11), "lamp")
    box(kit, "rbump", (0, -HL + 0.02, 0.40), (1.20, 0.10, 0.12), "trim")
    cyl(kit, "exhaust", (0.10, -HL - 0.02, 0.40), 0.05, 0.10, "trim", sym=True)
    box(kit, "head", (0.54, HL - 0.30, 0.545), (0.26, 0.26, 0.05), "lamp", sym=True,
        rot=(-0.28, 0, 0), bevel=0.015)
    box(kit, "intake", (0, HL - 0.01, 0.34), (0.74, 0.06, 0.09), "tyre", bevel=0.02)


def novalux_s(kit):
    """6 — NOVALUX S: low wide supercar. A wedge: nose on the ground, a very
    raked screen, wide square haunches, a light bar the full width of the
    tail and a wing over it."""
    CL.build_body(kit, dict(
        plan=[(-HL, 1.0), (-1.1, 1.0), (0.2, 0.975), (1.22, 0.945), (HL, 0.84)],
        rc_r=0.24, cl_r=0.32, rc_f=0.46, cl_f=0.66,
        z0=[(-HL, 0.34), (-1.6, 0.14), (1.5, 0.14), (HL, 0.22)],
        zs=[(-HL, 0.86), (-1.2, 0.88), (0.3, 0.70), (1.3, 0.50), (HL, 0.36)],
        zd=[(-HL, 0.90), (-1.1, 0.94), (0.3, 0.74), (1.3, 0.53), (HL, 0.38)],
        shoulder=0.95, tuck=0.84))
    CL.add_wheels(kit, [(-1.14, 0.385, 0.40), (1.22, 0.35, 0.30, 0.935)], outer=0.99, wedges=6)
    CL.build_cabin(kit, dict(
        roof=[(-1.06, None), (-0.26, 1.10), (0.08, 1.12), (0.34, 1.09), (1.26, None)],
        gb=0.84, gr=0.60, side=(-0.30, 1.1), frame=0.045, crown=0.04))
    wing(kit, -1.62, 1.05, 1.80, 0.30, role="bodydk", plates=0.14, plate_role="body", struts=(0.62,),
         strut_role="tyre", angle=-0.10)
    box(kit, "lightbar", (0, -HL + 0.02, 0.775), (1.52, 0.08, 0.075), "tail")
    box(kit, "rpanel", (0, -HL + 0.01, 0.62), (1.40, 0.05, 0.20), "tyre")
    box(kit, "diffuser", (0, -HL + 0.04, 0.36), (1.44, 0.14, 0.22), "tyre")
    for x in (0.0, 0.34):
        box(kit, "fin", (x, -HL + 0.0, 0.36), (0.045, 0.16, 0.22), "trim", sym=x > 0)
    cyl(kit, "exhaust", (0.13, -HL - 0.03, 0.60), 0.065, 0.10, "trim", sym=True)
    box(kit, "deckvent", (0.56, -1.32, kit.fn["zd"](-1.32) - 0.045), (0.30, 0.42, 0.03),
        "tyre", sym=True)
    box(kit, "sidein", (0.965, -0.44, 0.50), (0.08, 0.52, 0.24), "tyre", sym=True, bevel=0.02)
    box(kit, "head", (0.50, HL - 0.40, 0.475), (0.22, 0.30, 0.04), "lamp", sym=True,
        rot=(-0.20, 0, 0))
    box(kit, "splitter", (0, HL - 0.14, 0.17), (1.46, 0.34, 0.035), "tyre")
    box(kit, "intake", (0, HL - 0.01, 0.29), (0.80, 0.06, 0.07), "tyre")


def aegir_lm(kit):
    """7 — AEGIR LM: closed-cockpit endurance prototype. A flat floor-hugging
    body, four fender humps taller than the deck between them, a narrow
    bubble canopy on the centre line, a dorsal fin and a full-width wing."""
    CL.build_body(kit, dict(
        plan=[(-HL, 1.0), (0.9, 1.0), (HL, 0.94)],
        rc_r=0.28, cl_r=0.38, rc_f=0.38, cl_f=0.52,
        z0=[(-HL, 0.28), (-1.6, 0.10), (1.6, 0.10), (HL, 0.14)],
        zs=[(-HL, 0.60), (-1.0, 0.62), (0.9, 0.56), (1.5, 0.44), (HL, 0.26)],
        zd=[(-HL, 0.63), (-1.0, 0.66), (0.9, 0.60), (1.5, 0.46), (HL, 0.28)],
        shoulder=0.96, tuck=0.88))
    humps = ellipsoid(kit, "fhump", (0.72, 1.20, 0.50), (0.265, 0.58, 0.32), "body", sym=True)
    humps += ellipsoid(kit, "rhump", (0.71, -1.10, 0.54), (0.275, 0.66, 0.36), "body", sym=True)
    CL.add_wheels(kit, [(-1.12, 0.37, 0.36), (1.20, 0.35, 0.32)], outer=0.985, wedges=4,
                  also=humps)
    CL.build_cabin(kit, dict(
        roof=[(-0.80, None), (-0.18, 1.02), (0.14, 1.05), (0.40, 1.02), (1.06, None)],
        wbase=[(-0.8, 0.40), (0.2, 0.50), (1.06, 0.42)],
        wroof=[(-0.8, 0.26), (0.2, 0.36), (1.06, 0.30)],
        side=(-0.20, 1.0), rear="body", frame=0.04, crown=0.08, sink=0.10))
    box(kit, "spine", (0, -1.00, 0.76), (0.56, 1.50, 0.30), "body", taper=(0.5, 1.0), bevel=0.04)
    prism(kit, "fin", [(-0.30, 0.90), (-0.30, 1.04), (-1.66, 1.16), (-1.74, 0.90)],
          -0.025, 0.025, "body")
    box(kit, "snorkel", (0, -0.26, 1.10), (0.22, 0.34, 0.11), "body", taper=(0.8, 0.8),
        bevel=0.02, roles={"front": "tyre"})
    wing(kit, -1.63, 1.04, 1.84, 0.32, role="tyre", plates=0.30, plate_role="body", struts=(0.26,),
         strut_role="tyre", strut_z0=0.62, angle=-0.08)
    cyl(kit, "roundel", (0, 1.22, kit.fn["zd"](1.22) + 0.004), 0.20, 0.02, "lamp", axis="Z", seg=20)
    box(kit, "rmesh", (0, -HL + 0.01, 0.46), (1.12, 0.05, 0.24), "tyre")
    box(kit, "tail", (0.63, -HL + 0.035, 0.50), (0.11, 0.08, 0.28), "tail", sym=True)
    box(kit, "diffuser", (0, -HL + 0.06, 0.22), (1.30, 0.12, 0.14), "trim")
    ellipsoid(kit, "head", (0.72, HL - 0.36, 0.52), (0.13, 0.20, 0.10), "lamp", sym=True)
    box(kit, "splitter", (0, HL - 0.17, 0.11), (1.50, 0.30, 0.03), "tyre")
    box(kit, "intake", (0, HL - 0.03, 0.20), (0.90, 0.08, 0.07), "tyre")


MODELS = {0: pico_13, 1: sparra_rs, 2: halcyon_c, 3: bison_v8,
          4: glacier_x4, 5: meridian_gt, 6: novalux_s, 7: aegir_lm}


def build(kit, model, seat="L"):
    """Build model `model`; the SPARRA RS (1) with its driver in seat `seat`
    ("L": the car's left, "R": its right). Every other model has one set."""
    if model == 1:
        sparra_rs(kit, seat)
    elif seat != "L":
        raise SystemExit(f"model {model} has no seat set {seat!r}")
    else:
        MODELS[model](kit)


NAMES = ["PICO 13", "SPARRA RS", "HALCYON C", "BISON V8",
         "GLACIER X4", "MERIDIAN GT", "NOVALUX S", "AEGIR LM"]
