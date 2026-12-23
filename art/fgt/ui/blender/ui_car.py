"""ui_car.py — SUPERFORGE GT title art: the hero car (NOVALUX S, the low wide
supercar of the art bible's car list), built procedurally for a close-up.

This is a key-art model, not the in-game sprite model (the vehicle artist owns
those); it only has to read as the same archetype — low, wide, mid-engined.
Nothing here is a real car: the proportions are tables of numbers below.

Model space: nose towards +Y, +X is the car's right, wheels on z = 0, metres.
The body and the cabin are LOFTS (a cross-section ring swept along the length,
its dimensions driven by smooth key tables), subdivided, with wheel arches cut
by booleans.
"""
from __future__ import annotations

import math

import bpy

import bl_common as B

L2 = 2.25            # half length
WHEEL_R = 0.345
WHEEL_W = 0.30
AXLE_F, AXLE_R = 1.36, -1.30


def smooth(keys):
    """piecewise smoothstep through (x, y) keys (flat tangents at the keys)."""
    keys = sorted(keys)

    def f(x):
        if x <= keys[0][0]:
            return keys[0][1]
        if x >= keys[-1][0]:
            return keys[-1][1]
        for (x0, y0), (x1, y1) in zip(keys, keys[1:]):
            if x0 <= x <= x1:
                t = (x - x0) / (x1 - x0)
                t = t * t * (3 - 2 * t)
                return y0 + (y1 - y0) * t
    return f


# the body, as key tables over y (tail -2.25 .. nose +2.25)
W_ = smooth([(-2.25, 0.86), (-1.9, 0.97), (-1.3, 1.01), (-0.2, 0.95), (0.6, 0.95), (1.36, 0.99),
             (1.95, 0.90), (2.25, 0.64)])
Z0 = smooth([(-2.25, 0.36), (-1.85, 0.19), (1.85, 0.15), (2.25, 0.21)])
Z1 = smooth([(-2.25, 0.80), (-1.6, 0.89), (-1.25, 0.90), (-0.3, 0.80), (0.6, 0.76), (1.36, 0.71),
             (1.9, 0.57), (2.25, 0.43)])
ZC = smooth([(-2.25, 0.78), (-1.3, 0.84), (-0.3, 0.80), (0.6, 0.72), (1.36, 0.61), (1.9, 0.50),
             (2.25, 0.41)])
# the cabin
ROOF = smooth([(1.02, 0.70), (0.30, 1.07), (-0.25, 1.13), (-0.75, 1.09), (-1.60, 0.84)])
CAB_W = smooth([(1.02, 0.74), (0.30, 0.66), (-0.25, 0.63), (-0.75, 0.62), (-1.60, 0.58)])


def body_ring(y):
    w, z0, z1, zc = W_(y), Z0(y), Z1(y), ZC(y)
    half = [
        (0.0, z0), (0.55 * w, z0), (0.92 * w, z0 + 0.03), (w, z0 + 0.15),
        (w, 0.5 * (z0 + z1) + 0.05), (0.975 * w, z1 - 0.07), (0.87 * w, z1),
        (0.56 * w, zc + 0.55 * (z1 - zc)), (0.26 * w, zc + 0.12 * (z1 - zc)), (0.0, zc),
    ]
    return half + [(-x, z) for (x, z) in reversed(half[1:-1])]


def cabin_ring(y):
    zr = ROOF(y)
    zb = Z1(y) - 0.14
    wb = W_(y) * 0.86
    wt = CAB_W(y)
    half = [
        (0.0, zb), (wb, zb), (wb * 0.99, zb + 0.10), (wt * 1.02, zr - 0.07), (wt * 0.86, zr - 0.01),
        (wt * 0.45, zr + 0.015), (0.0, zr + 0.02),
    ]
    return half + [(-x, z) for (x, z) in reversed(half[1:-1])]


def loft(name, ys, ring_fn, material):
    verts, faces = [], []
    n = None
    for y in ys:
        ring = ring_fn(y)
        n = len(ring)
        verts += [(x, y, z) for (x, z) in ring]
    for i in range(len(ys) - 1):
        for j in range(n):
            a, b = i * n + j, i * n + (j + 1) % n
            faces.append((a, b, b + n, a + n))
    faces.append(tuple(range(n)))
    faces.append(tuple(range((len(ys) - 1) * n, len(ys) * n)))
    return B.mesh_obj(name, verts, faces, material, smooth=True)


def linspace(a, b, n):
    return [a + (b - a) * i / (n - 1) for i in range(n)]


def build(scene, paint=(0.62, 0.02, 0.03)):
    root = bpy.data.objects.new("car", None)
    scene.collection.objects.link(root)
    m_paint = B.mat("paint", paint, rough=0.22, metal=0.35, coat=1.0)
    m_glass = B.mat("glass", (0.012, 0.014, 0.02), rough=0.04, metal=0.0, spec=1.0, coat=1.0)
    m_black = B.mat("black", (0.012, 0.012, 0.014), rough=0.55)
    m_tyre = B.mat("tyre", (0.015, 0.015, 0.017), rough=0.8)
    m_rim = B.mat("rim", (0.75, 0.76, 0.80), rough=0.22, metal=1.0)
    m_rimdk = B.mat("rimdk", (0.03, 0.03, 0.035), rough=0.4, metal=0.6)
    m_carbon = B.mat("carbon", (0.02, 0.02, 0.024), rough=0.35, coat=0.6)
    m_lamp = B.emission("lamp", (0.85, 0.93, 1.0), 9.0)
    m_drl = B.emission("drl", (1.0, 0.72, 0.35), 6.0)
    m_tail = B.emission("tail", (1.0, 0.05, 0.03), 8.0)
    m_caliper = B.mat("caliper", (0.9, 0.55, 0.02), rough=0.4)

    # ---- body
    body = loft("body", linspace(-L2, L2, 37), body_ring, m_paint)
    sub = body.modifiers.new("sub", "SUBSURF")
    sub.levels = sub.render_levels = 2
    B.apply_modifiers(body)
    for i, (ya, side) in enumerate([(AXLE_F, 1), (AXLE_F, -1), (AXLE_R, 1), (AXLE_R, -1)]):
        r = WHEEL_R + (0.075 if ya > 0 else 0.085)
        cut = B.cyl(f"cut{i}", (side * 0.95, ya, WHEEL_R - 0.01), r, 0.9, None,
                    rot=(0, math.pi / 2, 0), verts=40, smooth=False)
        bo = body.modifiers.new(f"arch{i}", "BOOLEAN")
        bo.operation = "DIFFERENCE"
        bo.solver = "EXACT"
        bo.object = cut
        B.apply_modifiers(body)
        bpy.data.objects.remove(cut, do_unlink=True)
        # the wheel well: a dark drum just inside the cut
        B.cyl(f"well{i}", (side * 0.40, ya, WHEEL_R - 0.01), r - 0.004, 0.50, m_black,
              rot=(0, math.pi / 2, 0), parent=root)
    B.sharp_by_angle(body, 38)
    body.parent = root
    # the bonnet and the tops of the front wings in a SATIN version of the
    # paint: the full clear coat mirrored the dusk sky there, so at 256 px the
    # nose was dark red mottled with dark purple — a hue-only difference at
    # one luma, which a composite set smears into mush. Satin takes the key
    # light (below) as one even mid red instead.
    m_hood = B.mat("hoodpaint", paint, rough=0.42, metal=0.20, coat=0.25)
    body.data.materials.append(m_hood)
    for p in body.data.polygons:
        if p.center.y > 0.95 and p.normal.z > 0.45:
            p.material_index = 1

    # ---- cabin: glass canopy with a painted roof panel
    cab = loft("cabin", linspace(-1.60, 1.02, 22), cabin_ring, m_glass)
    cab.data.materials.append(m_paint)
    for p in cab.data.polygons:
        c = p.center
        if -1.05 < c.y < 0.22 and abs(c.x) < CAB_W(c.y) * 0.80 and c.z > ROOF(c.y) - 0.04:
            p.material_index = 1
        if c.y < -0.95 and abs(c.x) < CAB_W(c.y) * 0.9 and p.normal.z > 0.5:
            p.material_index = 1          # engine cover
    sub = cab.modifiers.new("sub", "SUBSURF")
    sub.levels = sub.render_levels = 2
    B.apply_modifiers(cab)
    B.sharp_by_angle(cab, 50)
    cab.parent = root

    # ---- wheels
    for i, (ya, side) in enumerate([(AXLE_F, 1), (AXLE_F, -1), (AXLE_R, 1), (AXLE_R, -1)]):
        x = side * (W_(ya) - WHEEL_W / 2 - 0.035)
        rot = (0, math.pi / 2, 0)
        B.cyl(f"tyre{i}", (x, ya, WHEEL_R), WHEEL_R, WHEEL_W, m_tyre, rot=rot, verts=48, bevel=0.05, parent=root)
        xo = x + side * (WHEEL_W / 2 - 0.012)
        B.cyl(f"rimlip{i}", (xo, ya, WHEEL_R), 0.255, 0.03, m_rim, rot=rot, verts=40, parent=root)
        B.cyl(f"rimwell{i}", (xo + side * 0.004, ya, WHEEL_R), 0.225, 0.03, m_rimdk, rot=rot, verts=40, parent=root)
        B.cyl(f"disc{i}", (xo - side * 0.03, ya, WHEEL_R), 0.19, 0.02, m_rim, rot=rot, verts=32, parent=root)
        B.box(f"caliper{i}", (xo - side * 0.02, ya - 0.13, WHEEL_R + 0.09), (0.03, 0.10, 0.13), m_caliper,
              rot=(0.6, 0, 0), parent=root)
        for k in range(5):                          # five twin spokes
            a = k * 2 * math.pi / 5 + 0.3
            cy_, cz_ = math.cos(a) * 0.125, math.sin(a) * 0.125
            B.box(f"spoke{i}_{k}", (xo + side * 0.012, ya + cy_, WHEEL_R + cz_), (0.022, 0.235, 0.05), m_rim,
                  rot=(a, 0, 0), parent=root)
        B.cyl(f"hub{i}", (xo + side * 0.016, ya, WHEEL_R), 0.055, 0.03, m_rim, rot=rot, verts=20, parent=root)

    # ---- face: lamps, intakes, splitter
    for side in (1, -1):
        B.ball("lamp", (side * 0.60, 1.92, 0.572), (0.17, 0.085, 0.022), m_lamp,
               rot=(math.radians(-13), math.radians(side * -6), math.radians(side * -24)), parent=root)
        B.ball("drl", (side * 0.66, 2.085, 0.455), (0.16, 0.05, 0.018), m_drl,
               rot=(math.radians(-25), 0, math.radians(side * -30)), parent=root)
        B.ball("sideintake", (side * 0.60, 2.17, 0.30), (0.20, 0.10, 0.075), m_black,
               rot=(0, 0, math.radians(side * -22)), parent=root)
        B.ball("flankintake", (side * 0.965, -0.62, 0.53), (0.05, 0.42, 0.13), m_black, parent=root)
        B.ball("mirror", (side * 0.95, 0.52, 0.90), (0.10, 0.07, 0.05), m_paint, parent=root)
        B.box("mirrorarm", (side * 0.84, 0.52, 0.86), (0.18, 0.04, 0.025), m_black, parent=root)
        B.box("skirt", (side * 0.94, 0.0, 0.17), (0.06, 2.1, 0.05), m_carbon, bevel=0.01, parent=root)
        B.box("wingpost", (side * 0.55, -1.98, 0.93), (0.04, 0.16, 0.20), m_carbon, parent=root)
        B.ball("tail", (side * 0.55, -2.22, 0.72), (0.26, 0.05, 0.03), m_tail, parent=root)
    # ---- the nose as the title draws it (composite-proof): LARGE dark shapes
    # against the satin paint, each several pixels across at 256 px — a black
    # bezel under each headlamp (set just below the lamp, so the lamp still
    # stands proud of it and lights the road, and the low camera sees it as a
    # dark line along the lamp's lower edge), and a black cowl where the
    # bonnet meets the windscreen (black glass on dark paint had no edge at
    # all). The camera sits level
    # with the bonnet, so its top is seen edge-on: vents or a badge there would
    # be under a pixel tall — the nose's face is where the shapes go.
    for side in (1, -1):
        B.ball("lampbezel", (side * 0.60, 1.917, 0.556), (0.215, 0.118, 0.020), m_black,
               rot=(math.radians(-13), math.radians(side * -6), math.radians(side * -24)), parent=root)
    B.ball("cowl", (0.0, 0.99, ZC(0.99) + 0.012), (0.66, 0.075, 0.04), m_black, parent=root)
    B.ball("mouth", (0.0, 2.235, 0.285), (0.34, 0.08, 0.07), m_black, parent=root)
    B.box("splitter", (0.0, 2.08, 0.135), (1.66, 0.46, 0.03), m_carbon, bevel=0.01, parent=root)
    B.box("wing", (0.0, -2.02, 1.04), (1.74, 0.34, 0.035), m_carbon, rot=(math.radians(-7), 0, 0),
          bevel=0.012, parent=root)
    B.box("diffuser", (0.0, -2.05, 0.24), (1.5, 0.4, 0.12), m_black, parent=root)
    return root
