"""render.py: runs INSIDE Blender. Builds one model, rigs it, renders it from every side.

    blender -b --factory-startup -P art/turntable/render.py -- --model pico --out build/turntable

What it renders is DATA, not a picture: every material is neutral clay, and the
compositor packs three planes into an 8-bit RGB PNG with the view transform set to Raw:

    R = sunlight  (luminance of the clay under one point sun, direct light only)
    G = material  (the material pass index: which palette ROLE the surface is)
    B = ambient occlusion (how much open sky the surface sees)

pixelate.py turns those into indexed sprite frames: the role comes from G by
majority vote (never from color matching), the step along the role's ramp from R.

The turntable is an animation: frames 0..32 are view angles a = 0..32 (5.625 degrees
each, from behind, the nose swinging to the viewer's right). Each size tier is that
animation through its own orthographic camera, at the angle rig.py gives.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rig as RC  # noqa: E402
import carlib as CL  # noqa: E402
import models  # noqa: E402

import det_mesh  # noqa: E402

# carlib.ellipsoid's faces come out in a different order in each Blender
# process; rebuild them canonically so a re-render is reproducible (see
# det_mesh.py).
det_mesh.install()


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=sorted(models.MODELS))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tiers", default=",".join(str(t) for t in range(RC.N_TIERS)))
    ap.add_argument("--frames", default="")
    ap.add_argument("--samples", type=int, default=2)
    ap.add_argument("--threads", type=int, default=2)
    return ap.parse_args(argv)


def setup_scene(samples, threads):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    scene = bpy.context.scene
    r = scene.render
    r.engine = "CYCLES"
    c = scene.cycles
    c.device = "CPU"
    c.samples = samples
    c.use_adaptive_sampling = False
    c.use_denoising = False
    c.max_bounces = 0             # direct light only: no noise to average away
    c.diffuse_bounces = 0
    c.glossy_bounces = 0
    c.transmission_bounces = 0
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.seed = 13
    r.threads_mode = "FIXED"
    r.threads = threads
    r.use_persistent_data = True
    r.dither_intensity = 0.0
    r.resolution_percentage = 100
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "8"
    r.image_settings.compression = 15
    scene.view_settings.view_transform = "Raw"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    bpy.context.view_layer.use_pass_material_index = True
    bpy.context.view_layer.use_pass_ambient_occlusion = True

    # light: a soft sun above and behind the camera, on the centre line, over
    # an even sky. Nothing is off-centre, so a frame and its mirror agree.
    w = bpy.data.worlds.new("sky")
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (1, 1, 1, 1)
    bg.inputs[1].default_value = 0.0      # the sky's share is added from the AO plane
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 2.6
    sun.angle = 0.0                       # a point sun: crisp, repeatable shading
    so = bpy.data.objects.new("sun", sun)
    scene.collection.objects.link(so)
    elev = math.radians(56.0)
    travel = Vector((0.0, math.cos(elev), -math.sin(elev)))   # from behind the camera
    so.rotation_euler = travel.to_track_quat("-Z", "Y").to_euler()

    cam = bpy.data.cameras.new("cam")
    co = bpy.data.objects.new("cam", cam)
    scene.collection.objects.link(co)
    scene.camera = co
    cam.clip_start = 0.5
    cam.clip_end = 200.0
    return scene, co, so


def setup_compositor(scene):
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    bw = nt.nodes.new("CompositorNodeRGBToBW")
    bw2 = nt.nodes.new("CompositorNodeRGBToBW")
    div = nt.nodes.new("CompositorNodeMath")
    div.operation = "DIVIDE"
    div.inputs[1].default_value = 255.0
    comb = nt.nodes.new("CompositorNodeCombineColor")
    comb.mode = "RGB"
    comp = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(rl.outputs["Image"], bw.inputs[0])
    nt.links.new(bw.outputs[0], comb.inputs[0])
    nt.links.new(rl.outputs["IndexMA"], div.inputs[0])
    nt.links.new(div.outputs[0], comb.inputs[1])
    nt.links.new(rl.outputs["AO"], bw2.inputs[0])
    nt.links.new(bw2.outputs[0], comb.inputs[2])
    nt.links.new(comb.outputs[0], comp.inputs[0])


def aim(co, forward):
    co.rotation_euler = forward.to_track_quat("-Z", "Y").to_euler()


def set_tier_camera(scene, co, t):
    bw, bh, _ = RC.TIERS[t]
    ss, m = RC.SUPERSAMPLE[t], RC.MARGIN
    W, H = bw + 2 * m, bh + 2 * m
    s = RC.px_per_unit(t)
    d = math.radians(RC.render_depression_deg(t))
    scene.render.resolution_x = W * ss
    scene.render.resolution_y = H * ss
    cam = co.data
    cam.type = "ORTHO"
    cam.shift_x = cam.shift_y = 0.0
    cam.ortho_scale = max(W, H) / s
    f = Vector((0.0, math.cos(d), -math.sin(d)))
    u = Vector((0.0, math.sin(d), math.cos(d)))
    ax, ay = RC.anchor(t)
    cx, cy = m + ax, m + ay + 0.5         # where the ground point must land
    centre = Vector((1, 0, 0)) * ((W / 2 - cx) / s) + u * ((cy - H / 2) / s)
    co.location = centre - f * 40.0
    aim(co, f)


def render_to(scene, path):
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def main():
    a = parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    scene, co, so = setup_scene(a.samples, a.threads)
    kit = CL.Kit()
    CL.add_ground()
    models.MODELS[a.model](kit)
    CL.add_shadow(kit, grow=0.02)
    CL.key_turntable(kit)
    kit.set_mode("data")
    setup_compositor(scene)
    frames = [int(f) for f in a.frames.split(",")] if a.frames else list(range(RC.N_ANGLES))
    for t in (int(t) for t in a.tiers.split(",")):
        set_tier_camera(scene, co, t)
        for fr in frames:
            scene.frame_set(fr)
            render_to(scene, a.out / f"{a.model}_t{t}_a{fr:02d}.png")


if __name__ == "__main__":
    main()
