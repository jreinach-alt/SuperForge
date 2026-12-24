"""carlib.py — SUPERFORGE GT cars: procedural car-building library (Blender).

Runs inside Blender 4.2 (`blender -b --factory-startup -P render_car.py`).
Nothing is imported or downloaded: every mesh is generated here from numbers.

Model space: nose towards +Y, +X is the car's right, wheels stand on z = 0.
Every car is 2.0 units wide (HALF_W = 1) and 2 * HALF_L long.

The body is a LOFT: a ring of points (a cross-section) swept along the length,
its width and heights driven by small key tables, so a car is a page of
numbers. The cabin is a second loft whose faces are sorted into roof / glass.
Wheel arches are boolean cuts. Everything else is boxes, prisms and hoops.
"""
from __future__ import annotations

import bisect
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import rig_const as RC

HW = RC.HALF_W
HL = RC.HALF_L


# ---------------------------------------------------------------------------
# small maths
# ---------------------------------------------------------------------------
def curve(keys):
    """Monotone cubic (PCHIP) through (x, y) keys; flat outside the range."""
    keys = sorted(keys)
    xs = [k[0] for k in keys]
    ys = [k[1] for k in keys]
    n = len(xs)
    if n == 1:
        return lambda x: ys[0]
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
    m = [0.0] * n
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, n - 1):
        if d[i - 1] * d[i] <= 0:
            m[i] = 0.0
        else:
            w1 = 2 * (xs[i + 1] - xs[i]) + (xs[i] - xs[i - 1])
            w2 = (xs[i + 1] - xs[i]) + 2 * (xs[i] - xs[i - 1])
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])

    def f(x):
        if x <= xs[0]:
            return ys[0]
        if x >= xs[-1]:
            return ys[-1]
        i = bisect.bisect_right(xs, x) - 1
        h = xs[i + 1] - xs[i]
        t = (x - xs[i]) / h
        t2, t3 = t * t, t * t * t
        return ((2 * t3 - 3 * t2 + 1) * ys[i] + (t3 - 2 * t2 + t) * h * m[i]
                + (-2 * t3 + 3 * t2) * ys[i + 1] + (t3 - t2) * h * m[i + 1])
    return f


def lin(keys):
    """Piecewise-linear through (x, y) keys; flat outside the range."""
    keys = sorted(keys)
    xs = [k[0] for k in keys]
    ys = [k[1] for k in keys]

    def f(x):
        if x <= xs[0]:
            return ys[0]
        if x >= xs[-1]:
            return ys[-1]
        i = bisect.bisect_right(xs, x) - 1
        t = (x - xs[i]) / (xs[i + 1] - xs[i])
        return ys[i] + t * (ys[i + 1] - ys[i])
    return f


# ---------------------------------------------------------------------------
# materials: one per palette role, tagged with a pass index
# ---------------------------------------------------------------------------
class Kit:
    """The scene's shared state: role materials and the turntable root."""

    def __init__(self):
        self.mats = {}
        for role, pid in RC.MAT_ID.items():
            m = bpy.data.materials.new("role_" + role)
            m.use_nodes = True
            m.pass_index = pid
            self.mats[role] = m
        self.root = bpy.data.objects.new("car_root", None)
        bpy.context.scene.collection.objects.link(self.root)
        self.wheels = []
        self.fn = {}          # body shape functions, filled by build_body

    def set_mode(self, mode, colours=None):
        """'data': neutral clay whose brightness is the shading signal.
        'beauty': the real colours, for looking at the model."""
        for role, m in self.mats.items():
            b = m.node_tree.nodes["Principled BSDF"]
            if mode == "data":
                b.inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1)
                b.inputs["Metallic"].default_value = 0.0
                b.inputs["Roughness"].default_value = {
                    "body": 0.38, "bodydk": 0.38, "glass": 0.24}.get(role, 0.7)
                b.inputs["Specular IOR Level"].default_value = {
                    "body": 0.5, "bodydk": 0.5, "glass": 0.6}.get(role, 0.2)
                b.inputs["Coat Weight"].default_value = 0.0
            else:
                rgb = colours[role]
                b.inputs["Base Color"].default_value = (*rgb, 1)
                b.inputs["Metallic"].default_value = {
                    "spokeA": 0.9, "spokeB": 0.9, "lamp": 0.3}.get(role, 0.0)
                b.inputs["Roughness"].default_value = {
                    "body": 0.3, "bodydk": 0.3, "glass": 0.05, "tyre": 0.85,
                    "trim": 0.6, "spokeA": 0.3, "spokeB": 0.35}.get(role, 0.4)
                b.inputs["Coat Weight"].default_value = 1.0 if role.startswith("body") else 0.0
                if role == "tail":
                    b.inputs["Emission Color"].default_value = (*rgb, 1)
                    b.inputs["Emission Strength"].default_value = 0.6


# ---------------------------------------------------------------------------
# mesh plumbing
# ---------------------------------------------------------------------------
def make_obj(kit, name, verts, faces, roles, smooth=38.0, parent=None):
    """roles: one role name, or a list with one role per face."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if isinstance(roles, str):
        roles = [roles] * len(faces)
    used = []
    for r in roles:
        if r not in used:
            used.append(r)
    for r in used:
        me.materials.append(kit.mats[r])
    for p, r in zip(me.polygons, roles):
        p.material_index = used.index(r)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    finish_mesh(me, smooth)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent if parent is not None else kit.root
    return ob


def finish_mesh(me, smooth=38.0):
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(smooth))
    me.update()


def slot_of(kit, me, role):
    for i, m in enumerate(me.materials):
        if m == kit.mats[role]:
            return i
    me.materials.append(kit.mats[role])
    return len(me.materials) - 1


def loft(rings, matfn, cap0=None, cap1=None):
    """Quads between consecutive closed rings. matfn(i, j) -> role for the
    quad between ring i / i+1 at ring segment j. Returns verts, faces, roles."""
    n = len(rings[0])
    verts = [p for r in rings for p in r]
    faces, roles = [], []
    for i in range(len(rings) - 1):
        for j in range(n):
            a = i * n + j
            b = i * n + (j + 1) % n
            c = (i + 1) * n + (j + 1) % n
            d = (i + 1) * n + j
            faces.append((a, b, c, d))
            roles.append(matfn(i, j))
    if cap0:
        faces.append(tuple(range(n - 1, -1, -1)))
        roles.append(cap0)
    if cap1:
        base = (len(rings) - 1) * n
        faces.append(tuple(base + j for j in range(n)))
        roles.append(cap1)
    return verts, faces, roles


def mirror_ring(half):
    """half: (x, z) points from the bottom centre (x = 0) up over the right
    side to the top centre (x = 0). Returns the full closed (x, z) ring."""
    return list(half) + [(-x, z) for (x, z) in reversed(half[1:-1])]


# ---------------------------------------------------------------------------
# the body
# ---------------------------------------------------------------------------
def build_body(kit, spec):
    """spec keys (all lengths in model units, y from -HL (tail) to +HL (nose)):
       plan   [(y, half-width fraction)]   plan-view taper
       rc_r, cl_r, rc_f, cl_f              corner cut (fraction) and length, rear / front
       z0     [(y, z)]  underside          zs [(y, z)] shoulder line
       zd     [(y, z)]  centre-line top (bonnet, deck)
       shoulder (0.94)  how square the shoulder is; tuck (0.80) underside width
    """
    n = spec.get("stations", 45)
    plan = curve(spec["plan"])
    z0 = curve(spec["z0"])
    zs = curve(spec["zs"])
    zd = curve(spec["zd"])
    rc_r, cl_r = spec.get("rc_r", 0.25), spec.get("cl_r", 0.35)
    rc_f, cl_f = spec.get("rc_f", 0.4), spec.get("cl_f", 0.55)
    sh = spec.get("shoulder", 0.94)
    tuck = spec.get("tuck", 0.80)
    wmax = spec.get("wmax", 1.0) * HW

    def wb(y):
        w = wmax * plan(y)
        tr = (y + HL) / cl_r
        if tr < 1.0:
            tr = max(tr, 0.0)
            w *= (1 - rc_r) + rc_r * math.sqrt(max(0.0, 1 - (1 - tr) ** 2))
        tf = (HL - y) / cl_f
        if tf < 1.0:
            tf = max(tf, 0.0)
            w *= (1 - rc_f) + rc_f * math.sqrt(max(0.0, 1 - (1 - tf) ** 2))
        return w

    def section(y):
        w, a, s, d = wb(y), z0(y), zs(y), zd(y)
        h = s - a
        return mirror_ring([
            (0.0, a),
            (tuck * w, a),
            (0.5 * (tuck + 1.0) * w + 0.04 * w, a + 0.10 * h),
            (1.00 * w, a + 0.40 * h),
            (0.995 * w, a + 0.78 * h),
            (sh * w, s),
            (0.62 * w, s + 0.72 * (d - s)),
            (0.30 * w, s + 0.96 * (d - s)),
            (0.0, d),
        ])

    ys = [-HL * math.cos(math.pi * k / (n - 1)) for k in range(n)]
    rings = [[(x, y, z) for (x, z) in section(y)] for y in ys]
    verts, faces, roles = loft(rings, lambda i, j: "body", cap0="body", cap1="body")
    ob = make_obj(kit, "body", verts, faces, roles, smooth=spec.get("smooth", 40.0))
    kit.fn = dict(wb=wb, z0=z0, zs=zs, zd=zd)
    kit.body = ob
    return ob


def cut(kit, target, cutter, smooth=40.0):
    """Boolean-subtract cutter from target; the cut faces keep the cutter's
    material (so a wheel well comes out black)."""
    mod = target.modifiers.new("cut", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = cutter
    mod.solver = "EXACT"
    mod.material_mode = "TRANSFER"
    bpy.context.view_layer.update()
    with bpy.context.temp_override(object=target, active_object=target,
                                   selected_objects=[target]):
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter)
    finish_mesh(target.data, smooth)


def lathe_x(profile, seg=24):
    """Revolve (x, r) profile points about the X axis. Returns rings."""
    rings = []
    for (x, r) in profile:
        rings.append([(x, r * math.cos(2 * math.pi * k / seg),
                       r * math.sin(2 * math.pi * k / seg)) for k in range(seg)])
    return rings


def add_wheels(kit, axles, radius=0.36, width=0.30, outer=0.99, wedges=6,
               rim=0.64, arch_gap=0.055, arch_depth=0.50, dish=0.05, hub="trim", also=()):
    """axles: list of y positions (or (y, radius, width) tuples). Cuts the four
    arches out of the body and adds four wheels whose outer faces are painted
    as alternating spoke-A / spoke-B wedges with a trim hub."""
    seg = 24
    for ax in axles:
        out_all = outer
        if isinstance(ax, (tuple, list)):
            y, R, w = ax[:3]
            outer = ax[3] if len(ax) > 3 else out_all
        else:
            y, R, w = ax, radius, width
        for side in (1, -1):
            # the arch cutter: a fat cylinder poking in from the flank
            prof = [(-arch_depth, R + arch_gap), (0.6, R + arch_gap)]
            rings = [[(side * (outer + x), y + py, R + pz) for (x, py, pz) in ring]
                     for ring in lathe_x(prof, seg)]
            verts, faces, roles = loft(rings, lambda i, j: "tyre", cap0="tyre", cap1="tyre")
            for target in [kit.body] + list(also):
                cutter = make_obj(kit, "arch_cut", verts, faces, roles)
                cut(kit, target, cutter)
            # the wheel: profile from the hub, over the tread, to the inner face
            prof = [(-dish * 0.6, 0.20 * R), (-dish, rim * R),
                    (0.0, (rim + 0.05) * R), (0.0, 0.93 * R), (-0.06, R),
                    (-w + 0.06, R), (-w, 0.93 * R)]
            rings = lathe_x(prof, seg)

            def role(i, j, wedges=wedges, seg=seg):
                if i == 0:
                    return "spokeA" if (j * wedges // seg) % 2 == 0 else "spokeB"
                return "tyre"
            verts, faces, roles = loft(rings, role, cap0=hub, cap1="tyre")
            verts = [(side * x, py, pz) for (x, py, pz) in verts]
            ob = make_obj(kit, "wheel", verts, faces, roles, smooth=50.0)
            ob.location = (side * outer, y, R)
            kit.wheels.append((ob, side, R))
        outer = out_all


def add_shadow(kit, grow=0.05):
    """The flat drop shadow: the plan outline, on the ground."""
    wb = kit.fn["wb"]
    n = 40
    ys = [-HL * math.cos(math.pi * k / (n - 1)) for k in range(n)]
    pts = [(wb(y) + grow, y * (1 + grow / HL)) for y in ys]
    ring = pts + [(-x, y) for (x, y) in reversed(pts)]
    verts = [(x, y, 0.004) for (x, y) in ring]
    make_obj(kit, "shadow", verts, [tuple(range(len(verts)))], "shadow")


# ---------------------------------------------------------------------------
# the cabin
# ---------------------------------------------------------------------------
def build_cabin(kit, spec):
    """spec:
       roof  [(y, z)] ascending y. First and last keys are the glass BASES
             (rear screen foot, windscreen foot); z None = sit on the deck.
             The keys between are the roof line.
       gb, gr       base / roof half-width as a fraction of the body width there
       wbase, wroof optional absolute half-width tables [(y, w)] (override)
       front, rear  role of the windscreen / rear screen ('glass', 'body', 'trim')
       side         (y0, y1): side glass only between these; body elsewhere
       frame        width of the painted frame round each pane
       crown        roof crown height
    """
    fn = kit.fn
    keys = sorted(spec["roof"])
    yr, yf = keys[0][0], keys[-1][0]
    inner = keys[1:-1]
    roofz = curve(inner)
    gb, gr = spec.get("gb", 0.90), spec.get("gr", 0.70)
    wbase_t = curve(spec["wbase"]) if "wbase" in spec else None
    wroof_t = curve(spec["wroof"]) if "wroof" in spec else None
    crown = spec.get("crown", 0.05)
    sink = spec.get("sink", 0.06)
    nin = spec.get("roof_stations", 9)

    def wbase(y):
        return wbase_t(y) if wbase_t else gb * fn["wb"](y)

    def wroof(y):
        return wroof_t(y) if wroof_t else gr * fn["wb"](y)

    ys = [yr] + [inner[0][0] + (inner[-1][0] - inner[0][0]) * k / (nin - 1)
                 for k in range(nin)] + [yf]
    rings = []
    for k, y in enumerate(ys):
        base_z = min(fn["zs"](y), fn["zd"](y)) - sink
        wbs = wbase(y)
        if k == 0 or k == len(ys) - 1:
            kz = keys[0][1] if k == 0 else keys[-1][1]
            zr = (fn["zd"](y) + 0.012) if kz is None else kz
            wr = wbs * 0.97
            c = 0.004
        else:
            zr = roofz(y)
            wr = wroof(y)
            c = crown
        half = [
            (0.0, base_z),
            (wbs, base_z),
            (0.5 * (wbs + wr) + 0.03 * (zr - base_z), base_z + 0.55 * (zr - base_z)),
            (wr, zr - c),
            (0.55 * wr, zr - 0.2 * c),
            (0.0, zr),
        ]
        rings.append([(x, y, z) for (x, z) in mirror_ring(half)])
    nseg = len(rings[0])       # 10: 0 floor, 1-2 right side, 3-4 roof R, 5-6 roof L, 7-8 left side, 9 floor
    last = len(ys) - 2
    side = spec.get("side", (yr, yf))
    front, rear = spec.get("front", "glass"), spec.get("rear", "glass")
    group = {}

    def role(i, j):
        ymid = 0.5 * (ys[i] + ys[i + 1])
        fi = len(group_order)
        group_order.append(None)
        if j in (0, 9):
            return "body"
        if j in (3, 4, 5, 6):
            if i == 0:
                r, g = rear, "rear"
            elif i == last:
                r, g = front, "front"
            else:
                return "body"
        else:
            if not (side[0] <= ymid <= side[1]):
                return "body"
            r, g = "glass", ("sideR" if j in (1, 2) else "sideL")
            if i == 0 and spec.get("rear_quarter", "glass") != "glass":
                return spec["rear_quarter"]
        if r == "glass":
            group.setdefault(g, []).append(fi)
        return r

    group_order = []
    verts, faces, roles = loft(rings, role, cap0="body", cap1="body")
    ob = make_obj(kit, "cabin", verts, faces, roles, smooth=spec.get("smooth", 35.0))
    frame = spec.get("frame", 0.05)
    if frame > 0 and group:
        me = ob.data
        bslot = slot_of(kit, me, "body")
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        sets = {g: [bm.faces[i] for i in idx] for g, idx in group.items()}
        for g, fs in sets.items():
            fs = [f for f in fs if f.is_valid and f.calc_area() > 1e-5]
            if not fs:
                continue
            res = bmesh.ops.inset_region(bm, faces=fs, thickness=frame,
                                         use_boundary=True, use_even_offset=True)
            for f in res["faces"]:
                f.material_index = bslot
        bm.to_mesh(me)
        bm.free()
        finish_mesh(me, spec.get("smooth", 35.0))
    kit.cabin = ob
    kit.fn["roofz"] = roofz
    kit.fn["roof_span"] = (inner[0][0], inner[-1][0])
    return ob


# ---------------------------------------------------------------------------
# primitives
# ---------------------------------------------------------------------------
def box(kit, name, c, s, role, rot=(0, 0, 0), bevel=0.0, taper=(1.0, 1.0),
        shear=0.0, sym=False, smooth=40.0, roles=None):
    """A box of full size s centred on c. taper = (x, y) scale of the top face,
    shear = how far the top face is pushed along +Y. sym: also mirror in X.
    roles: optional dict {'top'|'bottom'|'front'|'back'|'left'|'right': role}."""
    out = []
    for sx in ((1, -1) if sym else (1,)):
        bm = bmesh.new()
        hx, hy, hz = s[0] / 2, s[1] / 2, s[2] / 2
        tx, ty = taper
        pts = [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
               (-hx * tx, -hy * ty + shear, hz), (hx * tx, -hy * ty + shear, hz),
               (hx * tx, hy * ty + shear, hz), (-hx * tx, hy * ty + shear, hz)]
        vs = [bm.verts.new(p) for p in pts]
        quads = {"bottom": (3, 2, 1, 0), "top": (4, 5, 6, 7), "back": (0, 1, 5, 4),
                 "right": (1, 2, 6, 5), "front": (2, 3, 7, 6), "left": (3, 0, 4, 7)}
        fmap = {}
        for k, q in quads.items():
            fmap[k] = bm.faces.new([vs[i] for i in q])
        used = [role]
        for k, r in (roles or {}).items():
            if r not in used:
                used.append(r)
            fmap[k].material_index = used.index(r)
        if bevel > 0:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=2,
                            affect="EDGES", profile=0.5)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for r in used:
            me.materials.append(kit.mats[r])
        finish_mesh(me, smooth)
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = kit.root
        ob.location = (c[0] * sx, c[1], c[2])
        ob.rotation_euler = (rot[0], rot[1] * sx, rot[2] * sx)
        out.append(ob)
    return out


def ellipsoid(kit, name, c, r, role, sym=False, rot=(0, 0, 0), zcut=None):
    out = []
    for sx in ((1, -1) if sym else (1,)):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1.0)
        bmesh.ops.scale(bm, vec=Vector(r), verts=bm.verts[:])
        if zcut is not None:
            for v in bm.verts:
                if v.co.z < zcut:
                    v.co.z = zcut
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(kit.mats[role])
        finish_mesh(me, 60.0)
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = kit.root
        ob.location = (c[0] * sx, c[1], c[2])
        ob.rotation_euler = (rot[0], rot[1] * sx, rot[2] * sx)
        out.append(ob)
    return out


def cyl(kit, name, c, radius, depth, role, axis="Y", sym=False, seg=14, cap_role=None):
    """A cylinder centred on c along the given axis."""
    out = []
    for sx in ((1, -1) if sym else (1,)):
        ring0, ring1 = [], []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            u, v = radius * math.cos(a), radius * math.sin(a)
            if axis == "Y":
                ring0.append((u, -depth / 2, v))
                ring1.append((u, depth / 2, v))
            elif axis == "X":
                ring0.append((-depth / 2, u, v))
                ring1.append((depth / 2, u, v))
            else:
                ring0.append((u, v, -depth / 2))
                ring1.append((u, v, depth / 2))
        verts, faces, roles = loft([ring0, ring1], lambda i, j: role,
                                   cap0=cap_role or role, cap1=cap_role or role)
        ob = make_obj(kit, name, verts, faces, roles, smooth=50.0)
        ob.location = (c[0] * sx, c[1], c[2])
        out.append(ob)
    return out


def prism(kit, name, poly, t0, t1, role, plane="YZ", sym=False, offset=0.0, smooth=30.0):
    """Extrude a 2D polygon. plane 'YZ': points are (y, z), extruded in x from
    t0 to t1. plane 'XY': points are (x, y), extruded in z. plane 'XZ': points
    are (x, z), extruded in y. sym mirrors in X about the centre line."""
    out = []
    for sx in ((1, -1) if sym else (1,)):
        r0, r1 = [], []
        for (a, b) in poly:
            if plane == "YZ":
                r0.append((sx * (offset + t0), a, b))
                r1.append((sx * (offset + t1), a, b))
            elif plane == "XY":
                r0.append((sx * a, b, t0))
                r1.append((sx * a, b, t1))
            else:
                r0.append((sx * a, t0, b))
                r1.append((sx * a, t1, b))
        verts, faces, roles = loft([r0, r1], lambda i, j: role, cap0=role, cap1=role)
        out.append(make_obj(kit, name, verts, faces, roles, smooth=smooth))
    return out


def hoop(kit, name, c, R, tube, role, sym=False, sweep=math.pi, seg=12, squash=1.0):
    """A half-ring standing in the XZ plane (a roll hoop), feet on z = c.z."""
    out = []
    for sx in ((1, -1) if sym else (1,)):
        rings = []
        for k in range(seg + 1):
            a = sweep * k / seg + (math.pi - sweep) / 2
            cx, cz = R * math.cos(a), R * math.sin(a) * squash
            ring = []
            for q in range(8):
                b = 2 * math.pi * q / 8
                rr = tube * math.cos(b)
                ring.append((cx + rr * math.cos(a), tube * math.sin(b),
                             cz + rr * math.sin(a) * squash))
            rings.append(ring)
        verts, faces, roles = loft(rings, lambda i, j: role, cap0=role, cap1=role)
        ob = make_obj(kit, name, verts, faces, roles, smooth=60.0)
        ob.location = (c[0] * sx, c[1], c[2])
        out.append(ob)
    return out


def wing(kit, y, z, span, chord, role="body", thick=0.05, plates=0.0, plate_role=None,
         struts=(), strut_z0=None, strut_role="trim", angle=0.10, strut_w=0.06):
    """A rear wing: a blade at height z, optional end plates (height `plates`),
    and struts at the given |x| positions reaching down to strut_z0."""
    box(kit, "wing", (0, y, z), (span, chord, thick), role, rot=(angle, 0, 0), bevel=0.012)
    if plates > 0:
        box(kit, "wing_plate", (span / 2, y, z - plates * 0.25), (0.04, chord * 1.15, plates),
            plate_role or role, sym=True)
    for sx in struts:
        z0 = strut_z0 if strut_z0 is not None else kit.fn["zd"](y)
        h = z - z0
        if sx == 0:
            box(kit, "wing_strut", (0, y, z0 + h / 2), (strut_w, chord * 0.5, h), strut_role)
        else:
            box(kit, "wing_strut", (sx, y, z0 + h / 2), (strut_w, chord * 0.5, h),
                strut_role, sym=True)


def arch_flare(kit, y, R, x0, x1, thick=0.08, a0=12.0, a1=168.0, role="body", zc=None):
    """A wheel-arch flare: a ring sector over the wheel at axle y, standing out
    from x0 to x1 on both flanks."""
    n = 14
    outer, inner = [], []
    zc = R if zc is None else zc
    for k in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * k / n)
        outer.append((y + (R + thick) * math.cos(a), zc + (R + thick) * math.sin(a)))
        inner.append((y + R * math.cos(a), zc + R * math.sin(a)))
    return prism(kit, "flare", outer + inner[::-1], x0, x1, role, plane="YZ", sym=True, smooth=50.0)


def stripe(kit, y0, y1, x0, x1, zfn, role="lamp", lift=0.012, n=12):
    """A painted stripe: a thin ribbon riding `lift` above the surface zfn(y),
    from y0 to y1, between |x| = x0 and x1, on both sides of the centre line."""
    ys = [y0 + (y1 - y0) * k / n for k in range(n + 1)]
    poly = [(y, zfn(y) + lift) for y in ys] + [(y, zfn(y) - 0.05) for y in reversed(ys)]
    return prism(kit, "stripe", poly, x0, x1, role, plane="YZ", sym=True, smooth=60.0)


def add_ground():
    """A dull ground plane: stops light coming up from below; pass index 0, so
    the pixel pipeline treats it as empty."""
    me = bpy.data.meshes.new("ground")
    s = 40.0
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    m = bpy.data.materials.new("ground")
    m.use_nodes = True
    m.pass_index = 0
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.22, 0.22, 0.22, 1)
    b.inputs["Roughness"].default_value = 0.9
    me.materials.append(m)
    ob = bpy.data.objects.new("ground", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# ---------------------------------------------------------------------------
# animation: the turntable
# ---------------------------------------------------------------------------
def key_turntable(kit, n_angles=RC.N_ANGLES, step_deg=RC.ANGLE_STEP_DEG,
                  show_frame=RC.SHOW_FRAME, show_yaw=RC.SHOW_YAW_DEG):
    """Yaw keyed over frames 0..32: frame a shows view angle a, the nose
    swinging to the viewer's right (clockwise from above = negative Z). The
    wheels are keyed to roll as it turns. One more key holds the showroom pose."""
    last = n_angles - 1
    root = kit.root
    root.rotation_euler = (0, 0, 0)
    root.keyframe_insert("rotation_euler", index=2, frame=0)
    root.rotation_euler = (0, 0, -math.radians(step_deg * last))
    root.keyframe_insert("rotation_euler", index=2, frame=last)
    root.rotation_euler = (0, 0, math.radians(show_yaw))
    root.keyframe_insert("rotation_euler", index=2, frame=show_frame)
    for fc in root.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    for (ob, side, R) in kit.wheels:
        # roll forwards: a quarter turn across the turntable
        ob.rotation_euler = (0, 0, 0)
        ob.keyframe_insert("rotation_euler", index=0, frame=0)
        ob.rotation_euler = (-math.pi / 2, 0, 0)
        ob.keyframe_insert("rotation_euler", index=0, frame=last)
        ob.rotation_euler = (-math.pi / 12, 0, 0)
        ob.keyframe_insert("rotation_euler", index=0, frame=show_frame)
        for fc in ob.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
