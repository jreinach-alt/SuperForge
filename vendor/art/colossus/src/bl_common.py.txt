"""bl_common.py — SUPERFORGE GT interface renders: shared Blender plumbing.

Runs inside Blender 4.2 (`blender -b --factory-startup -P scene_x.py -- ...`).
Everything is generated from numbers: no imported meshes, images or fonts.
Units are metres, +Z up.
"""
from __future__ import annotations

import math
import sys

import bmesh
import bpy
from mathutils import Vector


def args():
    """the script's own arguments (after `--`): out.png [width height samples]"""
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = a[0] if a else "/tmp/render.png"
    w = int(a[1]) if len(a) > 1 else 1024
    h = int(a[2]) if len(a) > 2 else 896
    s = int(a[3]) if len(a) > 3 else 96
    return out, w, h, s


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def setup_render(scene, w, h, samples, look="AgX - Punchy", exposure=0.0, threads=6):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.seed = 7
    scene.cycles.use_animated_seed = False
    scene.cycles.max_bounces = 6
    scene.cycles.sample_clamp_indirect = 8.0
    scene.render.threads_mode = "FIXED"
    scene.render.threads = threads
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = look
    except TypeError:
        pass
    scene.view_settings.exposure = exposure


def render(scene, out):
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("rendered", out)


# --- materials ---------------------------------------------------------------
def mat(name, rgb, rough=0.6, metal=0.0, emit=None, emit_strength=0.0, coat=0.0, spec=0.5, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.05
    b.inputs["Specular IOR Level"].default_value = spec
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
    return m


def emission(name, rgb, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*rgb, 1)
    e.inputs["Strength"].default_value = strength
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs[0])
    return m


def checker_mat(name, rgb_a, rgb_b, scale, rough=0.6):
    """two-colour stripes along the object's generated U — for kerbs."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ck = nt.nodes.new("ShaderNodeTexChecker")
    ck.inputs["Color1"].default_value = (*rgb_a, 1)
    ck.inputs["Color2"].default_value = (*rgb_b, 1)
    ck.inputs["Scale"].default_value = scale
    nt.links.new(tc.outputs["UV"], ck.inputs["Vector"])
    nt.links.new(ck.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    return m


# --- objects -----------------------------------------------------------------
def _finish(obj, material, smooth=False, parent=None):
    if material is not None:
        obj.data.materials.append(material)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
    if parent is not None:
        obj.parent = parent
    return obj


def box(name, loc, size, material, rot=(0, 0, 0), bevel=0.0, parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        md = o.modifiers.new("bevel", "BEVEL")
        md.width = bevel
        md.segments = 2
    return _finish(o, material, parent=parent)


def cyl(name, loc, radius, depth, material, rot=(0, 0, 0), verts=32, smooth=True, parent=None, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    _finish(o, material, parent=parent)
    if smooth:
        sharp_by_angle(o, 40)
    if bevel > 0:
        md = o.modifiers.new("bevel", "BEVEL")
        md.width = bevel
        md.segments = 3
        md.limit_method = "ANGLE"
    return o


def cone(name, loc, radius, depth, material, verts=8, parent=None):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=radius, radius2=0.0, depth=depth, location=loc)
    o = bpy.context.active_object
    o.name = name
    return _finish(o, material, parent=parent)


def ball(name, loc, scale, material, rot=(0, 0, 0), parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = scale
    return _finish(o, material, smooth=True, parent=parent)


def plane(name, loc, size, material, rot=(0, 0, 0), parent=None):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = (size[0], size[1], 1)
    return _finish(o, material, parent=parent)


def mesh_obj(name, verts, faces, material, smooth=False, parent=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    return _finish(o, material, smooth=smooth, parent=parent)


def sharp_by_angle(obj, degrees):
    """smooth shading with hard edges above an angle (4.1+ honours edge sharpness)."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    lim = math.radians(degrees)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            e.smooth = e.calc_face_angle(0.0) < lim
        else:
            e.smooth = False
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()


def apply_modifiers(obj):
    bpy.context.view_layer.objects.active = obj
    for m in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)


def arc_strip(name, cx, cy, r0, r1, a0, a1, z, material, segs=64, uv_len=None):
    """a flat annulus sector (angles in degrees, counter-clockwise from +X);
    UV.x runs along the arc in metres / uv_len so stripe materials repeat."""
    verts, faces, uvs = [], [], []
    for i in range(segs + 1):
        a = math.radians(a0 + (a1 - a0) * i / segs)
        verts.append((cx + r0 * math.cos(a), cy + r0 * math.sin(a), z))
        verts.append((cx + r1 * math.cos(a), cy + r1 * math.sin(a), z))
    for i in range(segs):
        faces.append((i * 2, i * 2 + 1, i * 2 + 3, i * 2 + 2))
    o = mesh_obj(name, verts, faces, material)
    if uv_len:
        me = o.data
        uv = me.uv_layers.new(name="UVMap")
        rm = (r0 + r1) / 2
        for poly in me.polygons:
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                seg = vi // 2
                a = math.radians((a1 - a0) * seg / segs)
                uv.data[li].uv = (abs(a) * rm / uv_len, (vi % 2) * 0.5)
    return o


def straight_strip(name, x0, x1, y0, y1, z, material, uv_len=None):
    verts = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    o = mesh_obj(name, verts, [(0, 1, 2, 3)], material)
    if uv_len:
        uv = o.data.uv_layers.new(name="UVMap")
        coords = {0: (0, 0), 1: (0, 0.5), 2: (abs(y1 - y0) / uv_len, 0.5), 3: (abs(y1 - y0) / uv_len, 0)}
        for poly in o.data.polygons:
            for li in poly.loop_indices:
                uv.data[li].uv = coords[o.data.loops[li].vertex_index]
    return o


# --- camera, lights, world ---------------------------------------------------
def camera(scene, loc, target, lens=35.0, shift_x=0.0, shift_y=0.0):
    cam = bpy.data.cameras.new("cam")
    cam.lens = lens
    cam.sensor_width = 36.0
    cam.shift_x = shift_x
    cam.shift_y = shift_y
    o = bpy.data.objects.new("cam", cam)
    scene.collection.objects.link(o)
    o.location = loc
    d = Vector(target) - Vector(loc)
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    scene.camera = o
    return o


def sun(scene, direction_to_sun, rgb, strength, angle_deg=2.0):
    l = bpy.data.lights.new("sun", "SUN")
    l.color = rgb
    l.energy = strength
    l.angle = math.radians(angle_deg)
    o = bpy.data.objects.new("sun", l)
    scene.collection.objects.link(o)
    d = -Vector(direction_to_sun).normalized()
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return o


def area(scene, name, loc, target, rgb, power, size=2.0, size_y=None):
    l = bpy.data.lights.new(name, "AREA")
    l.color = rgb
    l.energy = power
    l.size = size
    if size_y:
        l.shape = "RECTANGLE"
        l.size_y = size_y
    o = bpy.data.objects.new(name, l)
    scene.collection.objects.link(o)
    o.location = loc
    d = Vector(target) - Vector(loc)
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return o


def spot(scene, name, loc, target, rgb, power, cone_deg=50.0, blend=0.4, radius=0.05):
    l = bpy.data.lights.new(name, "SPOT")
    l.color = rgb
    l.energy = power
    l.spot_size = math.radians(cone_deg)
    l.spot_blend = blend
    l.shadow_soft_size = radius
    o = bpy.data.objects.new(name, l)
    scene.collection.objects.link(o)
    o.location = loc
    d = Vector(target) - Vector(loc)
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return o


def point(scene, name, loc, rgb, power, radius=0.1):
    l = bpy.data.lights.new(name, "POINT")
    l.color = rgb
    l.energy = power
    l.shadow_soft_size = radius
    o = bpy.data.objects.new(name, l)
    scene.collection.objects.link(o)
    o.location = loc
    return o


def world_flat(scene, rgb, strength=1.0):
    w = bpy.data.worlds.new("world")
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*rgb, 1)
    bg.inputs["Strength"].default_value = strength
    scene.world = w
    return w


def world_dusk(scene, stops, sun_dir, glow_rgb, glow_power=24.0, glow_strength=3.0, strength=1.0,
               band_rgb=None, band_strength=0.0, lobes=()):
    """a vertical colour ramp over elevation (stops: [(sin_elevation 0..1, rgb)])
    plus a soft glow around the sun direction and optional streaky cloud bands."""
    w = bpy.data.worlds.new("dusk")
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    bg.inputs["Strength"].default_value = strength
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = stops[0][0], (*stops[0][1], 1)
    els[1].position, els[1].color = stops[-1][0], (*stops[-1][1], 1)
    for pos, rgb in stops[1:-1]:
        e = els.new(pos)
        e.color = (*rgb, 1)
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    # sun glow: pow(max(dot(view, sun), 0), p)
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    nt.links.new(tc.outputs["Generated"], dot.inputs[0])
    dot.inputs[1].default_value = Vector(sun_dir).normalized()
    clamp = nt.nodes.new("ShaderNodeMath")
    clamp.operation = "MAXIMUM"
    clamp.inputs[1].default_value = 0.0
    nt.links.new(dot.outputs["Value"], clamp.inputs[0])
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = glow_power
    nt.links.new(clamp.outputs[0], pw.inputs[0])
    mul = nt.nodes.new("ShaderNodeMixRGB")
    mul.blend_type = "ADD"
    mul.inputs["Color2"].default_value = (*[c * glow_strength for c in glow_rgb], 1)
    nt.links.new(pw.outputs[0], mul.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mul.inputs["Color1"])
    last = mul
    for (l_rgb, l_power, l_strength) in lobes:
        p2 = nt.nodes.new("ShaderNodeMath")
        p2.operation = "POWER"
        p2.inputs[1].default_value = l_power
        nt.links.new(clamp.outputs[0], p2.inputs[0])
        a2 = nt.nodes.new("ShaderNodeMixRGB")
        a2.blend_type = "ADD"
        a2.inputs["Color2"].default_value = (*[c * l_strength for c in l_rgb], 1)
        nt.links.new(p2.outputs[0], a2.inputs["Fac"])
        nt.links.new(last.outputs["Color"], a2.inputs["Color1"])
        last = a2
    if band_rgb is not None and band_strength > 0:
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1.2, 1.2, 14.0)
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 2.2
        nz.inputs["Detail"].default_value = 3.0
        nz.inputs["Roughness"].default_value = 0.55
        nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
        cr = nt.nodes.new("ShaderNodeValToRGB")
        cr.color_ramp.elements[0].position = 0.56
        cr.color_ramp.elements[0].color = (0, 0, 0, 1)
        cr.color_ramp.elements[1].position = 0.70
        cr.color_ramp.elements[1].color = (1, 1, 1, 1)
        nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"])
        # fade the bands out towards the zenith and below the horizon
        fade = nt.nodes.new("ShaderNodeMapRange")
        fade.inputs["From Min"].default_value = 0.02
        fade.inputs["From Max"].default_value = 0.42
        fade.inputs["To Min"].default_value = 1.0
        fade.inputs["To Max"].default_value = 0.0
        nt.links.new(sep.outputs["Z"], fade.inputs["Value"])
        m2 = nt.nodes.new("ShaderNodeMath")
        m2.operation = "MULTIPLY"
        nt.links.new(cr.outputs["Color"], m2.inputs[0])
        nt.links.new(fade.outputs["Result"], m2.inputs[1])
        m3 = nt.nodes.new("ShaderNodeMath")
        m3.operation = "MULTIPLY"
        m3.inputs[1].default_value = band_strength
        nt.links.new(m2.outputs[0], m3.inputs[0])
        add = nt.nodes.new("ShaderNodeMixRGB")
        add.blend_type = "MIX"
        add.inputs["Color2"].default_value = (*band_rgb, 1)
        nt.links.new(m3.outputs[0], add.inputs["Fac"])
        nt.links.new(last.outputs["Color"], add.inputs["Color1"])
        last = add
    nt.links.new(last.outputs["Color"], bg.inputs["Color"])
    scene.world = w
    return w
