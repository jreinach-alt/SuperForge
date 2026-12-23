"""film_sets.py - the racing film: cars, sets and helpers (Blender 4.2, Cycles).

Built from the project's own models: the title's hero car (art/fgt/ui/blender/ui_car.py) and the eight race
cars (art/fgt/cars/car_models.py). Everything is made from numbers. Metres, +Z up, cars drive towards +Y.
"""
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[3]
for p in ("art/fgt/ui/blender", "art/fgt/cars"):
    sys.path.insert(0, str(ROOT / p))
import bl_common as B   # noqa: E402
import car_models       # noqa: E402
import carlib           # noqa: E402
import ui_car           # noqa: E402

import bmesh   # noqa: E402
from mathutils import Matrix   # noqa: E402


def _obj(name, bm, loc, rot, material, parent, smooth=None):
    """a mesh object straight from data: bpy.ops walks the whole scene for each one, minutes for a set."""
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.location, o.rotation_euler = loc, rot
    if material is not None:
        me.materials.append(material)
    if smooth is not None:
        for q in me.polygons:
            q.use_smooth = True
        if smooth < 180:
            me.set_sharp_from_angle(angle=math.radians(smooth))
    if parent is not None:
        o.parent = parent
    return o


def _box(name, loc, size, material, rot=(0, 0, 0), bevel=0.0, parent=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Diagonal((*size, 1)))
    o = _obj(name, bm, loc, rot, material, parent)
    if bevel > 0:
        md = o.modifiers.new("bevel", "BEVEL")
        md.width, md.segments = bevel, 2
    return o


def _cyl(name, loc, radius, depth, material, rot=(0, 0, 0), verts=32, smooth=True, parent=None, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=radius, radius2=radius, depth=depth)
    o = _obj(name, bm, loc, rot, material, parent, 40 if smooth else None)
    if bevel > 0:
        md = o.modifiers.new("bevel", "BEVEL")
        md.width, md.segments, md.limit_method = bevel, 3, "ANGLE"
    return o


def _cone(name, loc, radius, depth, material, verts=8, parent=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=verts, radius1=radius, radius2=0, depth=depth)
    return _obj(name, bm, loc, (0, 0, 0), material, parent)


def _ball(name, loc, scale, material, rot=(0, 0, 0), parent=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1)
    o = _obj(name, bm, loc, rot, material, parent, 180)
    o.scale = scale
    return o


B.box, B.cyl, B.cone, B.ball = _box, _cyl, _cone, _ball
FPS = 30.0494            # the console's film rate (msu1_video8.NTSC_HZ / 2)
PAINTS = json.loads((ROOT / "art/fgt/cars/paints.json").read_text())


def lin(c):
    return tuple(((v / 255) / 12.92 if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4) for v in c)


# ---------------------------------------------------------------- the picture
def setup(w, h, samples, exposure=0.0, blur=0.5, look="AgX - Punchy", threads=5):
    s = B.reset()
    B.setup_render(s, w, h, samples, look=look, exposure=exposure, threads=threads)
    gpu()
    s.render.pixel_aspect_x, s.render.pixel_aspect_y = 8, 7      # the SNES's 8:7 pixels: 224x144 is 16:9
    s.render.fps, s.render.fps_base = 30, 30 / FPS
    s.render.use_motion_blur = blur > 0
    s.render.motion_blur_shutter = blur
    s.render.use_persistent_data = True
    s.cycles.max_bounces, s.cycles.diffuse_bounces, s.cycles.glossy_bounces = 4, 2, 3
    s.cycles.transparent_max_bounces = 64                         # smoke is many clear layers: at the default 8 it turns black
    s.cycles.sample_clamp_indirect = 3.0
    s.cycles.sample_clamp_direct = 12.0
    s.cycles.use_animated_seed = True
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.05
    return s


def gpu():
    """Cycles on the graphics card when there is one (set after the factory reset, which forgets it)."""
    p = bpy.context.preferences.addons["cycles"].preferences
    try:
        p.compute_device_type = "CUDA"
        p.get_devices()
    except TypeError:
        return
    for d in p.devices:
        d.use = d.type == "CUDA"
    if any(d.use for d in p.devices):
        bpy.context.scene.cycles.device = "GPU"
        bpy.context.scene.cycles.denoiser = "OPENIMAGEDENOISE"


def key(o, frame, loc=None, rot=None):
    if loc is not None:
        o.location = loc
        o.keyframe_insert("location", frame=frame)
    if rot is not None:
        o.rotation_euler = rot
        o.keyframe_insert("rotation_euler", frame=frame)


def linear(o):
    for f in o.animation_data.action.fcurves:
        for k in f.keyframe_points:
            k.interpolation = "LINEAR"


# ---------------------------------------------------------------- the cars
CARS = []


class Car:
    """root: move it. drive(n, path): keys frames -1..n from path(t) -> (x, y, yaw, roll, steer)."""

    def __init__(self, which, paint=None, lamps=True, seed=0):
        self.wheels = []
        if which == "hero":
            before = set(bpy.data.objects)
            self.root = ui_car.build(bpy.context.scene, paint=paint or (0.60, 0.015, 0.02))
            new = [o for o in bpy.data.objects if o not in before]
            for i, (ya, side) in enumerate([(ui_car.AXLE_F, 1), (ui_car.AXLE_F, -1), (ui_car.AXLE_R, 1), (ui_car.AXLE_R, -1)]):
                x = side * (ui_car.W_(ya) - ui_car.WHEEL_W / 2 - 0.035)
                hub = bpy.data.objects.new(f"axle{i}", None)
                bpy.context.scene.collection.objects.link(hub)
                hub.parent = self.root
                hub.location = (x, ya, ui_car.WHEEL_R)
                for o in new:
                    n = o.name.split(".")[0]
                    if n in (f"tyre{i}", f"rimlip{i}", f"rimwell{i}", f"disc{i}", f"hub{i}") or n.startswith(f"spoke{i}_"):
                        o.parent = hub
                        o.location = o.location - hub.location
                self.wheels.append((hub, ui_car.WHEEL_R, i < 2))
            self.half = 2.25
        else:
            kit = carlib.Kit()
            car_models.build(kit, which)
            m = PAINTS["models"][which]
            body = paint or lin(m["ramp"][3])
            real = dict(body=(body, .24, .25, 1.0), bodydk=(tuple(v * .35 for v in body), .3, .2, .6), glass=((.01, .013, .02), .05, 0, 1),
                        tyre=((.014, .014, .016), .8, 0, 0), trim=((.03, .03, .035), .5, .2, 0),
                        spokeA=((.75, .76, .8), .25, 1, 0), spokeB=((.04, .04, .05), .4, .6, 0), lamp=((.8, .85, .9), .1, 0, 1),
                        tail=((.6, .01, .01), .3, 0, 1))
            for role, mt in kit.mats.items():
                b = mt.node_tree.nodes["Principled BSDF"]
                c, r, me, co = real.get(role, ((.05, .05, .06), .5, 0, 0))
                b.inputs["Base Color"].default_value = (*c, 1)
                b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = r, me
                b.inputs["Coat Weight"].default_value = co
                if role in ("lamp", "tail"):
                    b.inputs["Emission Color"].default_value = (.85, .93, 1, 1) if role == "lamp" else (1, .04, .02, 1)
                    b.inputs["Emission Strength"].default_value = 9.0
            self.root = kit.root
            k = 4.45 / (2 * carlib.HL)
            self.root.scale = (k * .93, k, k * .93)
            self.wheels = [(o, r * k * .93, o.location.y > 0) for o, side, r in kit.wheels]
            self.half = 2.2
            lamps_only(kit)
        self.name = str(which)
        CARS.append(self)
        self.k = self.root.scale.y
        for o in list(self.root.children_recursive):
            if o.name.startswith("shadow"):
                bpy.data.objects.remove(o)
        if lamps:
            for sx in (-1, 1):
                l = B.spot(bpy.context.scene, "beam", (sx * .6, 2.3, .55), (sx * .8, 22, -.2), (.86, .93, 1), 2600.0, cone_deg=58, blend=.7)
                l.parent = self.root
            t = B.area(bpy.context.scene, "tailglow", (0, -2.4, .6), (0, -6, 0), (1, .05, .03), 26.0, size=1.2, size_y=.2)
            t.parent = self.root

    def drive(self, n, path, bump=.006):
        """path(t) may add z and pitch (nose up > 0): (x, y, yaw, roll, steer, z, pitch)."""
        self.path = path
        sc = self.root.scale.copy()
        a = 0.0
        px, py = path(-1 / FPS)[:2]
        for f in range(-1, n + 2):
            t = f / FPS
            x, y, yaw, roll, steer, up, pitch = (*path(t), 0, 0)[:7]
            z = bump * math.sin(t * 61 + self.half) + bump * .6 * math.sin(t * 97)
            key(self.root, f, (x, y, up + max(0, z)), (pitch, roll, yaw))
            a -= math.hypot(x - px, y - py)
            px, py = x, y
            for hub, r, front in self.wheels:
                key(hub, f, rot=(a / r, 0, steer if front else 0))
        for o in [self.root] + [w[0] for w in self.wheels]:
            linear(o)
        self.root.scale = sc


def lamps_only(kit):
    """the race kit paints everything white with its lamp colour (stripes, plates, helmets, reversing lamps); on film
    the lamp colour shines, so only headlamps keep it: the rest is white paint, and what faces back is red."""
    white = B.mat("whitepaint", (.80, .80, .78), rough=.35, coat=.6)
    lamp, tail = kit.mats["lamp"], kit.mats["tail"]
    for o in kit.root.children_recursive:
        if o.type != "MESH":
            continue
        n = o.name.split(".")[0]
        for i, m in enumerate(o.data.materials):
            if m == lamp and not n.startswith(("head", "podlamp")):
                o.data.materials[i] = tail if n.startswith("tail") else white


def overlaps(n):
    """cars through each other: (frame, a, b, depth) wherever two footprints cross by more than a hand."""
    import itertools
    out = []

    def quad(c, t):
        x, y, yaw = c.path(t)[:3]
        k, q = math.cos(yaw), math.sin(yaw)
        return [(x + a * k - b * q, y + a * q + b * k) for a, b in ((-.95, -2.2), (.95, -2.2), (.95, 2.2), (-.95, 2.2))]
    for f in range(n):
        for a, b in itertools.combinations(CARS, 2):
            pa, pb = quad(a, f / FPS), quad(b, f / FPS)
            depth = 9
            for p in (pa, pb):
                for i in range(4):
                    ex, ey = p[(i + 1) % 4][0] - p[i][0], p[(i + 1) % 4][1] - p[i][1]
                    m = math.hypot(ex, ey)
                    ax, ay = -ey / m, ex / m
                    ua, ub = [ax * u + ay * v for u, v in pa], [ax * u + ay * v for u, v in pb]
                    depth = min(depth, min(max(ua), max(ub)) - max(min(ua), min(ub)))
            if depth > .06:
                out.append((f, a.name, b.name, round(depth, 2)))
    return out


def scatter(name, places, material, shape="octa"):
    """hundreds of small things as ONE mesh: places (x, y, z, sx, sy, sz[, rz])."""
    vs, fs = [], []
    if shape == "octa":
        u = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
        q = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    elif shape == "flag":
        u, q = [(-1, 0, 0), (1, 0, 0), (0, 0, -1)], [(0, 1, 2)]
    else:
        u = [(a, b, c) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]
        q = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    for p in places:
        k = len(vs)
        c, d = (math.cos(p[6]), math.sin(p[6])) if len(p) > 6 else (1, 0)
        for a, b, e in u:
            a, b = a * p[3], b * p[4]
            vs.append((p[0] + a * c - b * d, p[1] + a * d + b * c, p[2] + e * p[5]))
        fs += [tuple(k + i for i in f) for f in q]
    return B.mesh_obj(name, vs, fs, material)


def camera(n, eye, target, lens=35.0, shake=0.0, roll=None, focus=None, fstop=2.8, light=None):
    """eye(t), target(t) -> points; lens a number or lens(t)."""
    s = bpy.context.scene
    cam = bpy.data.cameras.new("cam")
    cam.sensor_width = 36
    cam.clip_end = 4000
    o = bpy.data.objects.new("cam", cam)
    s.collection.objects.link(o)
    s.camera = o
    for f in range(-1, n + 2):
        t = f / FPS
        e, g = Vector(eye(t)), Vector(target(t))
        sh = Vector((math.sin(t * 53) + math.sin(t * 91 + 1), math.sin(t * 47 + 2) * .5, math.sin(t * 71 + 3) + math.sin(t * 113))) * shake
        q = (g + sh - e).to_track_quat("-Z", "Y")
        rot = q.to_euler("XYZ", o.rotation_euler)
        if roll:
            rot = (q @ __import__("mathutils").Quaternion((0, 0, 1), roll(t))).to_euler("XYZ", o.rotation_euler)
        key(o, f, e, rot)
        cam.lens = lens(t) if callable(lens) else lens
        cam.keyframe_insert("lens", frame=f)
    linear(o)
    for rgb, watts, off, size in light or ():                 # a soft light that rides with the camera
        l = B.area(s, "ride", (0, 0, 0), (0, 0, -1), rgb, watts, size=size)
        l.parent = o
        l.location = off
        l.rotation_euler = (Vector((0, -.3, -7)) - Vector(off)).to_track_quat("-Z", "Y").to_euler()
        l.visible_glossy = False
    if focus:
        cam.dof.use_dof = True
        cam.dof.aperture_fstop = fstop
        cam.dof.focus_distance = focus
    return o


# ---------------------------------------------------------------- shared surfaces
def wet(name, rgb, dry=.42, pool=.06, scale=.35, bump=.02):
    """tarmac with standing water: a noise picks mirror or matt."""
    m = B.mat(name, rgb, rough=dry, spec=.6)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 4
    st = nt.nodes.new("ShaderNodeVectorMath")                # pools run WITH the road: round ones strobe at speed
    st.operation = "MULTIPLY"
    st.inputs[1].default_value = (1, .045, 1)
    nt.links.new(tc.outputs["Object"], st.inputs[0])
    nt.links.new(st.outputs[0], nz.inputs["Vector"])
    r = nt.nodes.new("ShaderNodeMapRange")
    r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = .42, .60
    r.inputs["To Min"].default_value, r.inputs["To Max"].default_value = pool, dry
    nt.links.new(nz.outputs["Fac"], r.inputs["Value"])
    nt.links.new(r.outputs["Result"], b.inputs["Roughness"])
    return m


def windows(name, wall, lit, strength, sx=.62, sz=.50, density=.55):
    """a tower's lit windows, by a cell noise on its own coordinates."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*wall, 1)
    b.inputs["Roughness"].default_value = .5
    g = nt.nodes.new("ShaderNodeNewGeometry")
    sc = nt.nodes.new("ShaderNodeVectorMath")
    sc.operation = "MULTIPLY"
    sc.inputs[1].default_value = (sx, sx, sz)
    nt.links.new(g.outputs["Position"], sc.inputs[0])
    fl = nt.nodes.new("ShaderNodeVectorMath")
    fl.operation = "FLOOR"
    nt.links.new(sc.outputs[0], fl.inputs[0])
    wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
    nt.links.new(fl.outputs[0], wn.inputs["Vector"])
    gt = nt.nodes.new("ShaderNodeMath")
    gt.operation = "GREATER_THAN"
    gt.inputs[1].default_value = density
    nt.links.new(wn.outputs["Value"], gt.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = strength
    nt.links.new(gt.outputs[0], mul.inputs[0])
    add = nt.nodes.new("ShaderNodeMath")                    # the unlit wall still shows a little of the city's glow
    add.inputs[1].default_value = strength * .055
    nt.links.new(mul.outputs[0], add.inputs[0])
    b.inputs["Emission Color"].default_value = (*lit, 1)
    nt.links.new(add.outputs[0], b.inputs["Emission Strength"])
    return m


def many(proto, places):
    """linked copies of an object at (x, y, z[, rz])."""
    for p in places:
        o = proto.copy()
        o.location = p[:3]
        if len(p) > 3:
            o.rotation_euler = (0, 0, p[3])
        bpy.context.scene.collection.objects.link(o)
    bpy.data.objects.remove(proto)


def ridge(cx, cy, dist, lo, hi, material, seed, a0=0.0, a1=360.0, n=900, rough=.56):
    """a mountain skyline round (cx, cy): midpoint-displaced heights, a wall of facets with a sloping foot."""
    r = random.Random(seed)
    h = [r.uniform(.2, 1) for _ in range(9)]
    amp = .55
    while len(h) < n:
        amp *= rough
        h = [v for a, b in zip(h, h[1:]) for v in (a, (a + b) / 2 + r.uniform(-amp, amp))] + [h[-1]]
    vs, fs = [], []
    for i, u in enumerate(h):
        a = math.radians(a0 + (a1 - a0) * i / (len(h) - 1))
        z = lo + (hi - lo) * max(0, min(1.2, u))
        c, q = math.cos(a), math.sin(a)
        j = r.uniform(.985, 1.0)
        vs += [(cx + c * dist, cy + q * dist, z), (cx + c * dist * .93 * j, cy + q * dist * .93 * j, z * r.uniform(.44, .50)), (cx + c * dist * .84, cy + q * dist * .84, -30)]
        if i:
            k = 3 * i
            fs += [(k - 3, k, k + 1, k - 2), (k - 2, k + 1, k + 2, k - 1)]
    return B.mesh_obj("ridge", vs, fs, material, smooth=True)


def haze(name, rgb, air, much):
    """far ground: its own colour drowned in the air's."""
    return B.mat(name, rgb, rough=.95, emit=air, emit_strength=much)


def sky(top, mid, low, strength=1.0, sun=None, sun_rgb=(1, .5, .2), sun_pow=120.0, sun_str=1.5):
    sd = sun or (0, 1, -.5)
    B.world_dusk(bpy.context.scene, [(0.0, low), (.10, mid), (.45, top), (1.0, tuple(v * .5 for v in top))], sd, glow_rgb=sun_rgb,
                 glow_power=sun_pow, glow_strength=sun_str if sun else 0.0, strength=strength)


# ---------------------------------------------------------------- the sets (each long enough for its shots, along +Y)
def neon_bridge(y0=-80, y1=720, seed=3):
    """NEON HARBOR's bridge at night: wet deck, neon rails, a cable-hung span, the city on the water."""
    r = random.Random(seed)
    L, C = y1 - y0, (y0 + y1) / 2
    sky((.010, .006, .045), (.060, .014, .13), (.30, .045, .24), 1.3)
    B.sun(bpy.context.scene, (-.4, .3, 1), (.42, .45, 1), .55, angle_deg=20)
    road = wet("deck", (.020, .019, .026), dry=.34, pool=.05, scale=.22)
    B.box("deck", (0, C, -.25), (17, L, .5), road)
    line = B.mat("line", (.8, .8, .78), rough=.45)
    for x in (-6.6, 6.6):
        B.box("edge", (x, C, .004), (.16, L, .008), line)
    many(B.box("dash", (0, 0, 0), (.16, 3.4, .008), line), [(x, y, .004) for y in range(int(y0), int(y1), 9) for x in (-2.2, 2.2)])
    conc = B.mat("conc", (.10, .09, .13), rough=.6)
    mag, cy = B.emission("mag", (1, .03, .38), 9), B.emission("cy", (.02, .45, 1), 8)
    for s, m in ((-1, mag), (1, cy)):
        B.box("wall", (s * 8.0, C, .45), (.4, L, .9), conc)
        B.box("strip", (s * 7.78, C, .78), (.05, L, .10), m)
        B.box("strip2", (s * 7.78, C, .28), (.05, L, .05), m)
    steel = B.mat("steel", (.12, .06, .17), rough=.4, metal=.6)
    lamp = B.emission("lampw", (1, .78, .50), 26)
    many(B.box("post", (0, 0, 0), (.16, .16, 7), steel), [(s * 8.6, y, 3.5) for y in range(int(y0), int(y1), 24) for s in (-1, 1)])
    many(B.box("arm", (0, 0, 0), (2.6, .14, .12), steel), [(s * 7.4, y, 7) for y in range(int(y0), int(y1), 24) for s in (-1, 1)])
    many(B.box("head", (0, 0, 0), (1.3, .34, .08), lamp), [(s * 6.6, y, 6.92) for y in range(int(y0), int(y1), 24) for s in (-1, 1)])
    # portal towers and their cables
    for y in range(int(y0) + 110, int(y1), 170):
        for s in (-1, 1):
            B.box("tower", (s * 10.4, y, 24), (1.8, 2.6, 62), steel)
            B.box("towerneon", (s * 9.46, y - 1.0, 26), (.06, .3, 48), mag if s < 0 else cy)
        for z in (14, 34, 52):
            B.box("cross", (0, y, z), (20, 1.8, 1.8), steel)
        B.box("crossneon", (0, y - .95, 14), (18, .08, .34), mag)
        for s in (-1, 1):
            for k in range(1, 9):
                for d in (-1, 1):
                    p0, p1 = Vector((s * 9.6, y, 12 + k * 5)), Vector((s * 8.7, y + d * k * 10, .9))
                    c = B.cyl("cable", (p0 + p1) / 2, .055, (p1 - p0).length, steel, verts=6)
                    c.rotation_euler = (p1 - p0).to_track_quat("Z", "Y").to_euler()
    water = B.mat("water", (.004, .005, .014), rough=.10, spec=.8)
    B.plane("water", (0, C, -30), (5000, 5000), water)
    mats = [windows(f"win{i}", (.030, .022, .060), c, .50, sx=.085, sz=.19, density=d + .06) for i, (c, d) in enumerate(
        [((1, .72, .38), .62), ((.45, .72, 1), .66), ((1, .35, .75), .72), ((1, .85, .6), .58)])]
    for i in range(170):
        s = r.choice((-1, 1))
        x, y = s * r.uniform(240, 620), r.uniform(y0 - 900, y1 + 900)
        w, h = r.uniform(18, 46), r.uniform(40, 215)
        B.box("bldg", (x, y, h / 2 - 30), (w, w * r.uniform(.7, 1.4), h), mats[i % 4])
    for i in range(40):                                                # the far shore, straight ahead
        x = r.uniform(-420, 420)
        h = r.uniform(60, 210)
        B.box("far", (x, y1 + r.uniform(900, 1200), h / 2 - 30), (r.uniform(25, 55), 40, h), mats[i % 4])
        B.box("far", (r.uniform(-420, 420), y0 - r.uniform(400, 700), h / 2 - 30), (r.uniform(25, 55), 40, h), mats[(i + 1) % 4])


def gantry(y, green=False):
    st = B.mat("gant", (.05, .05, .07), rough=.5, metal=.5)
    for s in (-1, 1):
        B.box("gleg", (s * 7.9, y, 3), (.4, .4, 6), st)
    B.box("gbeam", (0, y, 6.1), (16.4, .7, 1.1), st)
    on = B.emission("gl", (.1, 1, .25) if green else (1, .03, .02), 22)
    for i in range(5):
        B.cyl("gl", (-3.2 + i * 1.6, y - .40, 6.1), .36, .1, on, rot=(math.pi / 2, 0, 0))


def dam(y0=-60, y1=560, towers=True):
    """GREYWALL DAM: the crest road in rain, the reservoir at its lip, the wall falling away."""
    L, C = y1 - y0, (y0 + y1) / 2
    sky((.11, .17, .28), (.26, .34, .46), (.55, .62, .70), 1.0, sun=(.5, .8, .25), sun_rgb=(1, .95, .85), sun_pow=22, sun_str=.6)
    B.sun(bpy.context.scene, (.5, .8, .35), (1, .93, .82), 2.2, angle_deg=8)
    B.box("crest", (0, C, -.5), (13, L, 1), wet("crestm", (.075, .08, .088), dry=.30, pool=.04, scale=.3))
    conc = B.mat("dconc", (.38, .40, .42), rough=.75)
    yel, blk = B.mat("yel", (.85, .52, .02), rough=.5), B.mat("blk", (.02, .02, .02), rough=.6)
    many(B.box("kerb", (0, 0, 0), (.5, 2, .22), yel), [(s * 6.4, y, .1) for y in range(int(y0), int(y1), 4) for s in (-1, 1)])
    many(B.box("kerb2", (0, 0, 0), (.5, 2, .22), blk), [(s * 6.4, y + 2, .1) for y in range(int(y0), int(y1), 4) for s in (-1, 1)])
    B.box("wall", (4.4, C, -55.2), (5, L, 110), conc)
    B.plane("valley", (1010, C, -108), (2000, 4000), haze("valley", (.05, .09, .07), (.30, .37, .45), .22))
    B.box("river", (60, C, -107.8), (26, 4000, .2), B.mat("river", (.02, .05, .07), rough=.1, spec=.8))
    for y in range(int(y0), int(y1), 40):                             # ribs that spread as they fall: they draw the eye down
        vs = [(6.8, y - 2, -7), (6.8, y + 2, -7), (8.6, y + 2, -7), (8.6, y - 2, -7), (6.8, y - 2, -108), (6.8, y + 2, -108), (38, y + 2, -108), (38, y - 2, -108)]
        B.mesh_obj("rib", vs, [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)], conc)
    r = random.Random(4)
    scatter("woods", [(r.uniform(52, 400), r.uniform(y0 - 200, y1 + 500), -103, w, w, r.uniform(4, 8)) for w in (r.uniform(1.1, 2.0) for _ in range(5200))
                      ], haze("woods", (.012, .045, .028), (.16, .27, .28), .17))
    B.box("track", (47, C, -107.7), (3.2, 4000, .1), haze("track", (.4, .38, .33), (.5, .5, .5), .15))
    scatter("vans", [(47 + r.choice((-.8, .8)), y + r.uniform(-20, 20), -106.6, .9, 2.4, .9) for y in range(int(y0), int(y1) + 300, 60)], B.mat("van", (.8, .1, .06), rough=.5), "box")
    jet = B.mat("jet", (.85, .90, .95), rough=.9, emit=(.7, .8, .9), emit_strength=.35)
    for y in range(int(y0) + 60, int(y1), 120):                       # the outlets, white water far below
        scatter("jet", [(20 + 34 * u ** 1.1 + r.uniform(-1, 1), y + r.gauss(0, .7) * (1 + 3 * u), -70 - 37 * u * u, *([r.uniform(.25, .5) * (1 + 1.4 * u)] * 3)) for u in (r.random() ** .8 for k in range(700))], jet)
    w = B.mat("lake", (.012, .05, .085), rough=.08, spec=.8)
    nt = w.node_tree
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 260
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = .35
    nt.links.new(n.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], nt.nodes["Principled BSDF"].inputs["Normal"])
    B.plane("lake", (-1507, C, -.9), (3000, 4000), w)
    rock = B.mat("rock", (.045, .055, .085), rough=.9)
    ridge(0, C, 1900, 40, 330, haze("rock3", (.05, .06, .09), (.36, .44, .56), .42), 5)
    ridge(0, C, 1300, 5, 130, haze("rock2", (.04, .05, .07), (.26, .33, .44), .26), 9)
    if towers:
        many(B.box("tower", (0, 0, 0), (5, 5, 9), conc), [(9.5, y, -1.5) for y in range(int(y0) + 45, int(y1), 160)])


def arches(y0=-60, y1=420, unlit=0):
    """SEVEN ARCHES: a cobbled street under the aqueduct, low gold sun ahead.
    unlit: the side (-1, 1) whose windows stay dark, for a camera close to it (a lit one flashes the street)."""
    L, C = y1 - y0, (y0 + y1) / 2
    sd = (.10, 1, .13)
    sky((.16, .22, .44), (.75, .46, .26), (1, .62, .26), .9, sun=sd, sun_rgb=(1, .70, .36), sun_pow=90, sun_str=3)
    B.sun(bpy.context.scene, (.22, 1, .30), (1, .74, .42), 7, angle_deg=2)
    m = B.mat("cob", (.20, .17, .14), rough=.42)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    g = nt.nodes.new("ShaderNodeNewGeometry")
    v = nt.nodes.new("ShaderNodeTexVoronoi")
    v.feature = "DISTANCE_TO_EDGE"
    v.inputs["Scale"].default_value = 4.6
    nt.links.new(g.outputs["Position"], v.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value, bp.inputs["Distance"].default_value = .55, .03
    nt.links.new(v.outputs["Distance"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    B.box("street", (0, C, -.25), (11, L, .5), m)
    stone, plaster = B.mat("stone", (.42, .33, .24), rough=.85), [B.mat(f"pl{i}", c, rough=.85) for i, c in enumerate(
        [(.62, .36, .20), (.70, .52, .32), (.52, .28, .20), (.66, .58, .46)])]
    tile, dark, warm = B.mat("tile", (.42, .13, .06), rough=.8), B.mat("dk", (.02, .025, .03), rough=.3), B.emission("warm", (1, .6, .25), 3)
    r = random.Random(8)
    y = y0
    while y < y1:
        w = r.uniform(8, 15)
        for s in (-1, 1):
            h, st = r.uniform(7, 13), r.uniform(0, 1.2)
            x = s * (10.2 + st)
            B.box("house", (x, y + w / 2, h / 2), (8, w - .1, h), r.choice(plaster))
            B.box("roof", (x, y + w / 2, h + .2), (9.2, w + .3, .5), tile, rot=(0, s * .12, 0))
            for k in range(int(w // 3)):
                for z in range(int(h // 3)):
                    B.box("win", (x - s * 4.0, y + 1.8 + k * 3, 1.9 + z * 3), (.14, 1.0, 1.5), warm if r.random() < .16 and s != unlit else dark)
        y += w
    cloth = [B.mat(f"cl{i}", c, rough=.9) for i, c in enumerate([(.72, .08, .06), (.86, .80, .68), (.10, .26, .42), (.82, .48, .08), (.16, .36, .16)])]
    iron, leaf = B.mat("iron", (.03, .03, .035), rough=.5), B.mat("leaf", (.07, .16, .04), rough=.9)
    flag = [[] for _ in cloth]
    for k, yy in enumerate(range(int(y0) + 6, int(y1), 17)):           # pennants across the street
        B.box("string", (0, yy, 6.6), (12.6, .03, .03), iron)
        for i in range(17):
            u = i / 16 * 2 - 1
            flag[(i + k) % 5].append((u * 6.1, yy, 6.58 - .5 * (1 - u * u), .26, 1, .52))
    for f, m in zip(flag, cloth):
        scatter("pennant", f, m, "flag")
    awn = [[] for _ in cloth]
    pots, blooms, shut, lamps, tables = [], [[], []], [], [], []
    for s in (-1, 1):
        yy = y0 + 4
        while yy < y1:
            awn[r.randrange(5)].append((s * 5.75, yy, 2.75, .75, r.uniform(1.1, 1.9), .07))
            for d in (-1.2, 1.2):
                pots.append((s * 5.35, yy + d + 3.4, .28, .26, .26, .28))
                blooms[r.randrange(2)].append((s * 5.35, yy + d + 3.4, .74, .36, .36, .30))
            shut.append((s * 6.1, yy + 2.6, 4.9, .06, .32, .75))
            shut.append((s * 6.1, yy + 4.4, 4.9, .06, .32, .75))
            if r.random() < .6:
                tables.append((s * 5.0, yy + 6, .74, .42, .42, .03))
                tables.append((s * 5.0, yy + 6, .36, .04, .04, .36))
                awn[r.randrange(5)].append((s * 5.0, yy + 6, 2.35, .95, .95, .10))
                tables.append((s * 5.0, yy + 6, 1.2, .03, .03, 1.2))
            lamps.append((s * 5.9, yy + 8.6, 3.5, .16, .16, .24))
            yy += r.uniform(9, 13)
    for f, m in zip(awn, cloth):
        scatter("awning", f, m, "box")
    scatter("pots", pots, B.mat("clay", (.45, .17, .08), rough=.9), "box")
    scatter("leaves", blooms[0] + blooms[1], leaf)
    scatter("red", [(a, b, z + .16, .24, .24, .16) for a, b, z, *_ in blooms[0]], cloth[0])
    scatter("white", [(a, b, z + .16, .24, .24, .16) for a, b, z, *_ in blooms[1]], cloth[1])
    scatter("shutters", shut, cloth[2], "box")
    scatter("tables", tables, iron, "box")
    scatter("lanterns", lamps, warm, "box")
    for ya in range(int(y0) + 60, int(y1), 90):                       # the aqueduct, across the street
        for k in range(-5, 6):
            B.box("pier", (k * 13 + 6.5, ya, 7.5), (3, 4, 15), stone)
        n = 12
        for k in range(-5, 5):
            cx = k * 13 + 13
            for a in range(n):
                t = math.pi * (a + .5) / n
                B.box("vous", (cx + math.cos(t) * 5.9, ya, 15 + math.sin(t) * 5.9), (1.8, 4, 1.7), stone, rot=(0, -t, 0))
        B.box("water", (0, ya, 23), (150, 4.4, 4), stone)
        B.box("cap", (0, ya, 25.2), (150, 5, .5), stone)


def ice(y0=-80, y1=420, drifts=True):
    """ICE MIRROR: a frozen lake under the moon."""
    C = (y0 + y1) / 2
    md = (-.35, 1, .22)
    sky((.008, .014, .055), (.045, .06, .17), (.30, .20, .38), 1.0, sun=md, sun_rgb=(.5, .6, 1), sun_pow=300, sun_str=1)
    B.ball("moon", (md[0] * 1500, md[1] * 1500, 340), (120, 120, 120), B.emission("moon", (1, .93, .78), 3.2))
    B.sun(bpy.context.scene, (-.35, 1, .5), (.55, .68, 1), 2.4, angle_deg=1.5)
    m = wet("icem", (.10, .19, .32), dry=.24, pool=.03, scale=.16)
    B.plane("ice", (0, C, 0), (900, 900), m)
    snow = B.mat("snow", (.72, .78, .92), rough=.9)
    r = random.Random(2)
    for i in range(170):
        s = r.choice((-1, 1))
        B.ball("bank", (s * r.uniform(12, 17), r.uniform(y0, y1), -.2), (r.uniform(2, 4), r.uniform(2, 5), r.uniform(.6, 1.6)), snow)
    for s in (-1, 1):
        B.box("field", (s * 214, C, .02), (400, 900, .10), snow)
        if drifts:
            scatter("drift", [(s * (13.5 + r.uniform(0, 26)), r.uniform(y0, y1), 0, r.uniform(1.5, 5), r.uniform(2, 8), r.uniform(.3, 1.3)) for _ in range(160)], snow)
    many(B.box("pole", (0, 0, 0), (.12, .12, 1.8), B.emission("pole", (1, .16, .04), 6)), [(s * 9.6, y, .9) for y in range(int(y0), int(y1), 14) for s in (-1, 1)])
    pine = B.mat("pine", (.02, .04, .06), rough=.9)
    for i in range(260):
        a, d = r.uniform(0, 2 * math.pi), r.uniform(150, 420)
        h = r.uniform(12, 26)
        B.cone("tree", (math.cos(a) * d, C + math.sin(a) * d, h / 2), h * r.uniform(.12, .17), h, pine, verts=9)
    rock = B.mat("peak", (.20, .24, .38), rough=.9)
    ridge(0, C, 1900, 40, 300, haze("peak3", (.10, .12, .2), (.16, .15, .32), .5), 3)
    ridge(0, C, 1200, 5, 95, haze("peak2", (.06, .08, .14), (.08, .09, .2), .45), 7)


def snowfall(n, ya, yb, xa=-16, xb=16, count=2600, seed=3, fall=1.6, eye=None):
    """flakes hanging in the air the camera drives through; the whole cloud sinks and drifts; none passes within 1.6 m of eye(t)."""
    r = random.Random(seed)
    m = B.mat("flake", (.95, .97, 1), rough=.9, emit=(.75, .85, 1), emit_strength=.55)
    q = [(r.uniform(xa, xb), r.uniform(ya, yb), r.uniform(0, 11), *([r.uniform(.014, .040)] * 3)) for _ in range(count)]
    drift = lambda f: Vector((.8 * math.sin(f / 30 * 1.1), 0, -fall * f / FPS))   # noqa: E731
    if eye:
        at = [Vector(eye(f / FPS)) - drift(f) for f in range(0, n + 1)]
        q = [k for k in q if min((Vector(k[:3]) - e).length for e in at) > 1.6]
    o = scatter("flakes", q, m)
    for f in range(-1, n + 2):
        key(o, f, drift(f))
    linear(o)


def tunnel(y0=-60, y1=420):
    """out of the bridge, under the hill: a tiled tube with amber lamps, daylight at its end."""
    L, C, R0 = y1 - y0, (y0 + y1) / 2, 7.6
    sky((.5, .45, .4), (1, .8, .5), (1, .8, .5), 1.0)
    B.box("road", (0, C, -.25), (14.6, L, .5), wet("troad", (.022, .021, .024), dry=.30, pool=.05, scale=.25))
    line = B.mat("line", (.8, .8, .76), rough=.45)
    many(B.box("dash", (0, 0, 0), (.16, 3.4, .008), line), [(0, y, .004) for y in range(int(y0), int(y1), 9)])
    tile, dark = B.mat("ttile", (.34, .30, .27), rough=.22, spec=.6), B.mat("tdark", (.04, .035, .035), rough=.6)
    n = 16
    for i in range(n):
        a0, a1 = math.pi * i / n, math.pi * (i + 1) / n
        p = [(R0 * math.cos(a), R0 * .86 * math.sin(a) + .4) for a in (a0, a1)]
        vs = [(p[0][0], y0, p[0][1]), (p[1][0], y0, p[1][1]), (p[1][0], y1, p[1][1]), (p[0][0], y1, p[0][1])]
        B.mesh_obj("tube", vs, [(0, 1, 2, 3)], tile if i in (0, 1, 2, n - 3, n - 2, n - 1) else dark)
    amber = B.emission("amber", (1, .60, .28), 14)
    many(B.box("tlamp", (0, 0, 0), (.5, 2.6, .10), amber), [(s * 4.2, y, 5.55) for y in range(int(y0), int(y1), 8) for s in (-1, 1)])
    for s in (-1, 1):
        B.box("kerb", (s * 6.9, C, .15), (.6, L, .3), B.mat("tk", (.5, .48, .44), rough=.6))
        B.box("guide", (s * 7.36, C, 1.25), (.05, L, .09), B.emission("guide", (.35, .75, 1), 3))
    many(B.box("rib", (0, 0, 0), (.14, .5, 4.2), dark), [(s * 7.3, y, 2.2) for y in range(int(y0), int(y1), 24) for s in (-1, 1)])
    B.box("day", (0, y1 + 14, 4), (40, .1, 24), B.emission("day", (1, .86, .62), 14))


def evening(y0=-120, y1=700):
    """the title's sunset road: the elevated line on the right, the sun ahead and low."""
    L, C = y1 - y0, (y0 + y1) / 2
    sd = (.30, 1, .045)
    sky((.05, .018, .15), (.42, .07, .17), (1, .34, .06), 1.0, sun=sd, sun_rgb=(1, .42, .10), sun_pow=160, sun_str=3)
    B.sun(bpy.context.scene, (.30, 1, .15), (1, .50, .22), 6, angle_deg=2)
    B.ball("sun", (sd[0] * 1500, 1500, 66), (56, 56, 56), B.emission("sunb", (1, .62, .22), 26))
    B.plane("grass", (0, C, -.04), (4000, 4000), B.mat("grass", (.012, .03, .02), rough=.9))
    B.box("road", (0, C, -.02), (15, L, .04), wet("eroad", (.022, .021, .026), dry=.36, pool=.10, scale=.12))
    line = B.mat("eline", (.8, .8, .78), rough=.5)
    for x in (-6.9, 6.9):
        B.box("edge", (x, C, .006), (.18, L, .01), line)
    many(B.box("dash", (0, 0, 0), (.16, 3.4, .01), line), [(0, y, .006) for y in range(int(y0), int(y1), 9)])
    arm, dark = B.mat("armco", (.38, .39, .43), rough=.35, metal=.8), B.mat("edark", (.01, .008, .016), rough=.9)
    for s in (-1, 1):
        B.box("rail", (s * 9, C, .62), (.12, L, .34), arm)
        many(B.box("rpost", (0, 0, 0), (.1, .1, .8), dark), [(s * 9.1, y, .4) for y in range(int(y0), int(y1), 4)])
    conc = B.mat("vconc", (.16, .15, .19), rough=.8)
    X = 17
    B.box("deck", (X, C, 5.2), (7, L, .9), conc)
    B.box("para", (X - 3.4, C, 5.9), (.25, L, 1.0), conc)
    B.box("strip", (X - 3.56, C, 5.3), (.06, L, .36), B.emission("strip", (1, .7, .4), 3))
    many(B.box("pier", (0, 0, 0), (3, 1.9, 5), conc), [(X, y, 2.4) for y in range(int(y0), int(y1), 16)])
    many(B.box("mast", (0, 0, 0), (.2, .2, 6.4), dark), [(X + 3, y, 8.8) for y in range(int(y0), int(y1), 26)])
    many(B.box("marm", (0, 0, 0), (4, .14, .14), dark), [(X + 1.4, y, 11.6) for y in range(int(y0), int(y1), 26)])
    r = random.Random(11)
    pine = B.mat("epine", (.012, .006, .02), rough=1)
    for i in range(260):
        s = r.choice((-1, 1))
        h = r.uniform(8, 17)
        B.cone("tree", (s * r.uniform(34, 120), r.uniform(y0, y1 + 500), h / 2), h * r.uniform(.13, .19), h, pine, verts=9)
    for i in range(14):
        B.ball("hill", (r.uniform(-900, 900), y1 + r.uniform(500, 900), -8), (r.uniform(160, 330), 120, r.uniform(26, 60)), pine)
    return X


def train(cars=6, X=17):
    """the title's train (scene_title_night.py), nose towards +Y; returns its root."""
    white = B.mat("tw", (.86, .90, .95), rough=.3, coat=.4)
    blue, glass = B.mat("tb", (.015, .06, .42), rough=.3), B.emission("tg", (1, .80, .50), 3)
    root = bpy.data.objects.new("train", None)
    bpy.context.scene.collection.objects.link(root)
    LT, nose = 25 * cars, 11.0

    def ring(y, w, h, z0):
        return [(w / 2 * math.copysign(abs(math.cos(a)) ** .45, math.cos(a)), y, z0 + h / 2 + h / 2 * math.copysign(abs(math.sin(a)) ** .45, math.sin(a)))
                for a in (2 * math.pi * k / 20 for k in range(20))]
    sec = [(-nose * (1 - k / 10), .9 + 2.4 * (k / 10) ** .55, .75 + 2.95 * (k / 10) ** 1.25, .35) for k in range(11)]
    rings = [ring(*s) for s in sec] + [ring(LT - 2 * nose - y, w, h, z) for y, w, h, z in reversed(sec)]
    v = [p for q in rings for p in q]
    f = [(i * 20 + k, i * 20 + (k + 1) % 20, (i + 1) * 20 + (k + 1) % 20, (i + 1) * 20 + k) for i in range(len(rings) - 1) for k in range(20)]
    f += [tuple(range(20)), tuple((len(rings) - 1) * 20 + k for k in range(20))]
    B.mesh_obj("tbody", v, f, white, smooth=True, parent=root)
    LB = LT - 2 * nose
    for sx in (-1, 1):
        B.box("tstripe", (sx * 1.67, LB / 2, 1.45), (.06, LB, .42), blue, parent=root)
        for k in range(int(LB // 2) - 2):
            if k % 12 not in (0, 11):
                B.box("tw", (sx * 1.67, 3 + k * 2, 2.35), (.07, 1.35, .72), glass, parent=root)
    B.box("tcab", (0, LB + 2.9, 2.62), (2.9, 2.6, .75), B.mat("tk", (.01, .01, .015), rough=.1), rot=(-math.radians(17), 0, 0), parent=root)
    for sx in (-1, 1):
        B.ball("tl", (sx * 1.05, LB + 6, 1.55), (.45, 1.0, .34), B.emission("tl", (1, .95, .85), 40), parent=root)
    return root, LT


def sparks(n, t0, pos, vel, count=46, seed=1, life=.55, rgb=(1, .20, .02), floor=.03, spread=.45, hot=26):
    """a burst: count streaks from pos(t0), thrown with vel, falling and bouncing out."""
    r = random.Random(seed)
    m = B.emission("spark", rgb, hot)
    for i in range(count):
        t1 = t0 + r.uniform(0, spread)
        p = Vector(pos(t1))
        v = Vector(vel) + Vector((r.gauss(0, 2.2), r.gauss(-6, 5), abs(r.gauss(4.0, 1.9))))
        o = B.box("spark", p, (.017, .045, .017), m)
        lf = life * r.uniform(.4, 1)
        for f in range(-1, n + 2):
            u = f / FPS - t1
            q = p + v * max(-.04, min(u, lf + .04)) + Vector((0, 0, -4.9 * u * u if 0 < u < lf else 0))
            q.z = max(q.z, floor)
            key(o, f, q)
            o.hide_render = not 0 <= u <= lf
            o.keyframe_insert("hide_render", frame=f)
        for c in o.animation_data.action.fcurves:
            if c.data_path == "location":
                for k in c.keyframe_points:
                    k.interpolation = "LINEAR"
