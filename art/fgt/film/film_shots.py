"""film_shots.py - the racing film's shots.

    blender -b --factory-startup -P film_shots.py -- SHOT OUTDIR WIDTH SAMPLES FRAMES

FRAMES: `mid` (the storyboard's frame), a number, or first:last. Pictures are OUTDIR/SHOT_NNNN.png, 224x144's
shape. A frame already on disk is skipped, so a run that dies goes on where it stopped.
"""
import math
import sys
import time
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import film_sets as S   # noqa: E402
B = S.B
sin, cos, pi = math.sin, math.cos, math.pi


def straight(x, y0, v, sway=0.0, w=1.0, ph=0.0, dv=0.0):
    return lambda t: (x + sway * sin(t * w + ph), y0 + v * t + dv * t * t, -sway * w * cos(t * w + ph) / max(v, 8) * 1.6, 0, 0)


def ease(u):
    u = max(0, min(1, u))
    return u * u * (3 - 2 * u)


def pos(path, dx=0, dy=0, z=0):
    return lambda t: (path(t)[0] + dx, path(t)[1] + dy, z)


NEON = (((1, .30, .62), 420, (-4, 2.2, -1), 4), ((.35, .70, 1), 420, (4, 2.2, -1), 4))
SOFT = (((1, .72, .52), 300, (-3, 2.5, -1), 5),)
SHOTS = {}


def shot(name, n, mid, **kw):
    def deco(f):
        SHOTS[name] = (f, n, mid, kw)
        return f
    return deco


# ---- 1. dark: one lamp, then the car
@shot("s01_ignite", 84, 56, exposure=.4)
def s01(n):
    B.world_flat(bpy.context.scene, (.004, .005, .010), 1)
    B.plane("floor", (0, 0, 0), (60, 60), S.wet("fl", (.02, .02, .024), dry=.3, pool=.05, scale=.5))
    c = S.Car("hero", lamps=False)
    c.drive(n, lambda t: (0, 0, 0, 0, 0), bump=0)
    lamp = [m for m in bpy.data.materials if m.name.startswith("lamp")][0].node_tree.nodes["Emission"].inputs["Strength"]
    for f, v in ((0, 0), (20, 0), (22, 30), (24, 2), (28, 2), (30, 26), (n, 22)):
        lamp.default_value = v
        lamp.keyframe_insert("default_value", frame=f)
    k = B.area(bpy.context.scene, "sweep", (-6, 4, 2.6), (0, 0, .6), (.35, .5, 1), 260, size=6, size_y=.4)
    r = B.area(bpy.context.scene, "rim", (4, -5, 3), (0, 0, .6), (1, .16, .35), 700, size=5, size_y=.5)
    for sx in (-1, 1):
        l = B.spot(bpy.context.scene, "beam", (sx * .6, 2.3, .55), (sx * .9, 16, 0), (.86, .93, 1), 0, cone_deg=52, blend=.8)
        for f, v in ((0, 0), (20, 0), (22, 2600), (24, 100), (28, 100), (30, 2200)):
            l.data.energy = v
            l.data.keyframe_insert("energy", frame=f)
    S.camera(n, lambda t: (-1.5 - .35 * t, 4.6 + .12 * t, .62), lambda t: (-.10, 1.6, .56), lens=48)


# ---- 2. the rear wheel spins up
@shot("s02_wheel", 42, 26)
def s02(n):
    S.neon_bridge(-60, 260)
    c = S.Car("hero")
    go = lambda t: .12 * t + 7.5 * max(0, t - .85) ** 2                      # noqa: E731  held on the brake, then it bites
    c.drive(n, lambda t: (.05 * sin(t * 15) * (1 - ease((t - .85) / .2)), go(t), .035 * sin(t * 11 + 1), .010 * sin(t * 23), 0), bump=.012)
    for hub, r, front in c.wheels[2:]:
        for f in range(-1, n + 2):
            S.key(hub, f, rot=(-(f / 30) ** 2 * 24, 0, 0))
        S.linear(hub)
    smoke(n, lambda t: (-.95, -1.8 + go(t), .1), 60, vel=(-.5, -2.6, .9))
    S.camera(n, lambda t: (-3.5 + .55 * t, -4.1 + 1.5 * t, .30 + .10 * t), lambda t: (-.8, -1.2 + .75 * go(t), .50), lens=36, shake=.012, light=NEON)


def smoke(n, at, count, seed=4, rgb=(.42, .38, .50), grow=1.3, vel=(-.2, -3.2, .7), alpha=.07, life=1.1, until=None):
    """tyre smoke: puffs with soft edges, their own even glow (no dark undersides), each gone after `life` seconds."""
    import random
    r = random.Random(seed)
    m = bpy.data.materials.new("smoke")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, link = nt.nodes.new, nt.links.new
    tr, em, lw, mp, info, mul, mx, o = (N("ShaderNode" + q) for q in ("BsdfTransparent", "Emission", "LayerWeight", "MapRange", "ObjectInfo", "Math", "MixShader", "OutputMaterial"))
    em.inputs["Color"].default_value, em.inputs["Strength"].default_value = (*rgb, 1), 1
    lw.inputs["Blend"].default_value = .5
    mp.interpolation_type = "SMOOTHSTEP"
    mp.inputs["From Min"].default_value, mp.inputs["From Max"].default_value = 0, .92
    mp.inputs["To Min"].default_value, mp.inputs["To Max"].default_value = alpha, 0
    mul.operation = "MULTIPLY"
    link(lw.outputs["Facing"], mp.inputs["Value"])
    link(mp.outputs["Result"], mul.inputs[0])
    link(info.outputs["Alpha"], mul.inputs[1])                          # the puff's age
    link(mul.outputs[0], mx.inputs["Fac"])
    link(tr.outputs[0], mx.inputs[1])
    link(em.outputs[0], mx.inputs[2])
    link(mx.outputs[0], o.inputs[0])
    end = n / S.FPS if until is None else until
    for i in range(count):
        t0 = r.uniform(-.5 if until is None else 0, end)
        b = B.ball("puff", (0, 0, 0), (1, 1, 1), m)
        b.visible_shadow = False
        jx, jy, gz = r.uniform(-.5, .5), r.uniform(-.6, .6), r.uniform(.6, 1.3)
        p = at(t0)
        for f in range(-1, n + 2):
            u = f / S.FPS - t0
            on = 0 <= u < life
            b.hide_render = not on
            b.keyframe_insert("hide_render", frame=f)
            if on:
                S.key(b, f, (p[0] + jx + vel[0] * u, p[1] + jy + vel[1] * u, p[2] + .2 + vel[2] * u))
                q = (.18 + grow * u ** .6) * gz
                b.scale, b.color = (q, q, q * .75), (1, 1, 1, min(1, u / .08) * (1 - u / life) ** 1.3)
                b.keyframe_insert("scale", frame=f)
                b.keyframe_insert("color", frame=f)


GRID = [("hero", -2.1, 0), (3, 2.1, -4), (7, -2.1, -9), (4, 2.1, -13), (2, -2.1, -18), (5, 2.1, -22)]


def grid_cars(n, go=None, v=(17, 16, 17, 15, 15, 14)):
    cars = []
    for i, (w, x, y) in enumerate(GRID):
        c = S.Car(w, lamps=i < 3)
        g = go if go is not None else 1e9
        c.drive(n, lambda t, x=x, y=y, a=v[i]: (x + .12 * sin(t * 6 + x) * (t > g), y + a * .5 * max(0, t - g) ** 2 * 1.6, 0, .012 * sin(t * 19 + x + y) * (t < g), 0))
        cars.append(c)
    return cars


# ---- 3. the grid under red lights
@shot("s03_grid", 70, 30)
def s03(n):
    S.neon_bridge(-90, 420)
    S.gantry(13)
    grid_cars(n)
    B.area(bpy.context.scene, "red", (0, 12, 5.6), (0, 2, 0), (1, .05, .04), 900, size=8, size_y=.6)
    S.camera(n, lambda t: (5.6 - 2.6 * t, 3.4 + 1.9 * t, .42 + .16 * t), lambda t: (.5 - .55 * t, -4, .85), lens=25, light=NEON)


# ---- 4. green: they launch at the camera and over it
@shot("s04_launch", 56, 30)
def s04(n):
    S.neon_bridge(-90, 420)
    S.gantry(4, green=True)
    cars = grid_cars(n, go=.12)
    smoke(n, lambda t: (-2.1, -2 + 12 * t * t, .1), 14)
    B.area(bpy.context.scene, "grn", (0, 5, 5.6), (0, -4, 0), (.1, 1, .3), 700, size=8, size_y=.6)
    S.camera(n, lambda t: (.1, 16.5, .40), lambda t: (-.2, 2 + 7 * t, .95), lens=lambda t: 36 - 9 * t, shake=.02, light=NEON)


# ---- 5. bridge fight, three cuts of one run (the moving test)
V = 66.0


def fight(n, t0):
    """hero and BISON V8 door to door, the AEGIR LM hunting them; t0: this cut's start in the run."""
    def hero(t):
        T = t + t0
        x = -1.55 + .72 * ease((T - 1.05) / .45) - .12 * ease((T - 1.62) / .5) + .10 * sin(T * 5) * (1 - ease((T - 1.0) / .4) + ease((T - 1.7) / .4))
        return (x, V * T + 1.0 * sin(T * 1.3) + 2.6 * ease((T - 2.6) / 2) * (T - 2.6 if T > 2.6 else 0), -.05 * (ease((T - 1.05) / .2) - ease((T - 1.4) / .3)), .012 * sin(T * 9), 0)

    def bison(t):
        T = t + t0
        x = 1.75 - .62 * ease((T - .7) / .8) + .52 * ease((T - 1.52) / .4) - 1.5 * ease((T - 3.6) / 1.0) + 1.9 * ease((T - 5.3) / 1.0)
        return (x, V * T + .9 + .7 * sin(T * 1.7 + 1) - 7.0 * ease((T - 2.0) / 2.2) + (hero(t)[1] - V * T) * ease((T - 2.6) / 1.5) + 2.6 * ease((T - 5.2) / 1.6), .06 * (ease((T - .7) / .3) - ease((T - 1.45) / .25)) - .09 * ease((T - 1.52) / .15) * (1 - ease((T - 1.9) / .5)), 0, 0)

    def aegir(t):
        T = t + t0
        return (-4.2 + .7 * sin(T * 1.1), V * T - 12.5 + .9 * T, 0, 0, 0)
    a, b, c = S.Car("hero"), S.Car(3), S.Car(7)
    a.drive(n, hero), b.drive(n, bison), c.drive(n, aegir)
    S.sparks(n, 1.50 - t0, lambda t: (hero(t)[0] + 1.0, hero(t)[1] + 1.7, .62), (.3, V, 0), count=150)
    S.sparks(n, 1.58 - t0, lambda t: (hero(t)[0] + .9, hero(t)[1] + 2.1, .16), (-1.2, V, 0), count=90, seed=7, rgb=(1, .30, .04))
    return hero, bison, aegir


@shot("s05a_fight", 84, 48)
def s05a(n):
    S.neon_bridge(-60, 900)
    h, b, a = fight(n, 0)
    S.camera(n, lambda t: (-.6 + 1.1 * sin(t * .8 - .8), V * t + 7.6 - .5 * t, .46 + .06 * t), lambda t: (.15, V * t - .5, .80), lens=lambda t: 27 + 3 * t, shake=.011, roll=lambda t: .05 * sin(t * 1.4 - .6), light=NEON)


@shot("s05b_fight", 42, 22)
def s05b(n):
    S.neon_bridge(-60, 900)
    h, b, a = fight(n, 2.795)
    S.camera(n, lambda t: (-5.6, h(t)[1] + 2.2 - 1.4 * t, .5), lambda t: (h(t)[0], h(t)[1] + .25 - .25 * t, .66), lens=27, shake=.012, roll=lambda t: -.05, light=NEON)


@shot("s05c_fight", 84, 50)
def s05c(n):
    S.neon_bridge(-60, 900)
    h, b, a = fight(n, 4.193)
    S.camera(n, lambda t: (h(t)[0] * .4 - 1.3 - .3 * t, h(t)[1] - 11.0 + 1.6 * ease(t / 2.8), 1.35 + 2.7 * ease((t - .6) / 1.8)), lambda t: (h(t)[0], h(t)[1] + 5 - 1.5 * ease((t - .6) / 2), 1.0 - .15 * ease((t - .8) / 1.8)), lens=lambda t: 26 - 3 * ease(t / 2.5), shake=.011, roll=lambda t: .04 * sin(t * 1.6), light=NEON)


# ---- 6. high over the bridge
@shot("s06_crane", 56, 26, exposure=.9)
def s06(n):
    S.neon_bridge(-60, 700)
    ps = [("hero", -1.5, 0), (3, 1.8, -6), (7, -3.6, -14), (4, 1.0, -21), (2, -2.2, -29)]
    for w, x, y in ps:
        S.Car(w).drive(n, straight(x, 60 + y, 60, .5, 1.3, x))
    B.sun(bpy.context.scene, (-.8, .5, .6), (.50, .55, 1), 2.6, angle_deg=6)      # the towers' own glow, so the paint reads from up here
    S.camera(n, lambda t: (-15 + 5.5 * t, 88 + 44 * t, 15.5 - 6.5 * t), lambda t: (.2, 56 + 60 * t, .4), lens=27, roll=lambda t: .12 - .08 * t)


# ---- 7. through the arches, into the sun
@shot("s07_arches", 70, 26)
def s07(n):
    S.arches(-60, 420)
    h = straight(-1.0, 20, 46, 1.3, 1.6)
    S.Car("hero").drive(n, h, bump=.014)
    g = straight(1.6, 13.5, 47, .8, 1.3, 2)
    S.Car(1).drive(n, g, bump=.014)
    S.camera(n, lambda t: (.2, 9.6 + 45 * t, 1.05), lambda t: (h(t)[0] * .6, 34 + 46 * t, 2.2), lens=24, shake=.02)


# ---- 8. low on the cobbles: they come over the crest of the lens
@shot("s08_cobbles", 42, 22)
def s08(n):
    S.arches(-60, 420)
    S.Car(1).drive(n, straight(-1.2, 38, 40), bump=.014)
    S.Car("hero").drive(n, straight(1.6, 32, 42), bump=.014)
    S.Car(3).drive(n, straight(-1.5, 19.5, 43), bump=.014)
    S.Car(7).drive(n, straight(1.7, 3.5, 43), bump=.014)                # the last one goes by on the last frames
    S.camera(n, lambda t: (.1, 60, .34), lambda t: (0, 40 + 5 * t, 1.0), lens=30, shake=.015)


# ---- 9. the ice: sideways under the moon
def icerun(t):
    a = .72 + .62 * sin(t * 2.3 - .3)                                     # one long swing out, and back through straight
    return (-4 + 3.0 * t - 1.3 * cos(t * 2.3 - .3), 40 + 32 * t, a, -.05 * a, -.6 * a)


@shot("s09_ice", 84, 40, exposure=.45)
def s09(n):
    S.ice(-80, 420)
    S.snowfall(n, 20, 190, -26, 26, 4200, eye=lambda t: (icerun(t)[0] + 4.6 - .5 * t, icerun(t)[1] - 6.6 + .3 * t, .62))
    p = icerun
    S.Car("hero").drive(n, p)
    plume(n, p, 1, count=900, throw=(4.2, 4.2))
    S.Car(4).drive(n, lambda t: (p(t)[0] - 3.6, p(t)[1] + 9.5 + 3 * t, .5 + .4 * sin(t * 2 + 1), 0, -.4))
    S.camera(n, lambda t: (p(t)[0] + 4.6 - .5 * t, p(t)[1] - 6.6 + .3 * t, .62), lambda t: (p(t)[0] + .1, p(t)[1] + .8, 1.55), lens=24, light=(((.7, .8, 1), 260, (3, 2, -1), 4),), shake=.006, roll=lambda t: .05)


def plume(n, p, side, seed=4, count=420, throw=(3.0, 3.4)):
    """snow and ice torn up by a sliding car: a sheet of grains off the wheels."""
    import random
    r = random.Random(seed)
    m = B.mat("plume", (.92, .95, 1), rough=.9, emit=(.6, .72, 1), emit_strength=.55)
    for k in range(7):                                                  # seven sheets, each re-thrown every 7 frames
        g = [(side * r.uniform(.2, 1) * throw[0], r.uniform(-2.6, .6), r.uniform(.1, 1) * throw[1], r.uniform(.4, 1.0)) for _ in range(count // 7)]
        o = S.scatter("sheet", [(0, 0, 0, .001, .001, .001)] * len(g), m)
        base = [v.co.copy() for v in o.data.vertices]
        o.shape_key_add(name="b")
        ks = o.shape_key_add(name="far")
        for i, (vx, vy, vz, s) in enumerate(g):
            for j in range(6):
                u = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)][j]
                w = .055 * s
                ks.data[i * 6 + j].co = (vx * .34 + u[0] * w, vy * .34 + u[1] * w, vz * .34 * .55 + u[2] * w)
        ks.slider_max = 2
        for f in range(-1, n + 2):
            u = ((f - k) % 7 + 0.0) / 7
            t = (f - u * 7) / S.FPS
            q = p(t)
            a = q[2]
            for w in ((-1.45,) if k % 2 else (1.35,)):
                x, y = q[0] - w * sin(a), q[1] + w * cos(a)
            S.key(o, f, (x, y, .10 + .10 * u - .9 * u * u * .3), (0, 0, 0))
            ks.value = .15 + 1.3 * u
            ks.keyframe_insert("value", frame=f)
        for f in o.animation_data.action.fcurves:
            for q in f.keyframe_points:
                q.interpolation = "CONSTANT"


# ---- 10. the dam: spray, and a long drop
@shot("s10_dam", 70, 34)
def s10(n):                                                       # out of the prototype's wake, and then three abreast
    S.dam()
    h = lambda t: (.35 + 3.2 * ease((t - .30) / .75), 58 + 60.8 * t, -.07 * ease((t - .25) / .3) * (1 - ease((t - .75) / .35)), .01 * sin(t * 9), 0)   # noqa: E731
    g = lambda t: (.45 + .12 * sin(t * 2), 66 + 56.6 * t, 0, 0, 0)       # noqa: E731
    o = lambda t: (-2.9 + .5 * ease(t / 1.6), 50.2 + 63.2 * t, 0, .01 * sin(t * 8), 0)   # noqa: E731
    S.Car("hero").drive(n, h)
    S.Car(7).drive(n, g)
    S.Car(3).drive(n, o)
    for k, q in enumerate((h, g, o)):
        spray(n, q, seed=6 + 3 * k)
    S.camera(n, lambda t: (-.6 + 1.6 * ease(t / 1.8), 51.5 + 58.6 * t, 1.15 + .55 * t), lambda t: (.3, 68 + 58.6 * t, 1.0), lens=25, light=(((.9, .95, 1), 120, (0, 2, -1), 4),), shake=.018, roll=lambda t: .05 * sin(2.4 * t))


def spray(n, path, seed=6):
    import random
    r = random.Random(seed)
    m = B.mat("spray", (.80, .86, .92), rough=.4, alpha=.55, emit=(.6, .7, .8), emit_strength=.25)
    for i in range(240):
        ph, sx = r.uniform(0, .34), r.choice((-1, 1))
        o = B.ball("drop", (0, 0, 0), (r.uniform(.008, .022), r.uniform(.03, .10), r.uniform(.008, .022)), m)
        vx, vz = sx * r.uniform(.2, 2.4), r.uniform(1.0, 4.2)
        for f in range(-1, n + 2):
            u = (f / 30 + ph) % .34
            p = path(f / 30 - u)
            S.key(o, f, (p[0] + sx * .85 + vx * u, p[1] - 1.7 + 30 * u, .12 + vz * u - 4.9 * u * u))
        S.linear(o)


# ---- 11. above the dam: how high it is
@shot("s11_drop", 56, 28)
def s11(n):
    S.dam(towers=False)
    h = straight(-1.4, 118, 54)
    S.Car("hero").drive(n, h)
    S.Car(3).drive(n, straight(1.5, 109, 54.6))
    S.Car(7).drive(n, straight(-1.2, 98, 54))
    S.camera(n, lambda t: (27 - 2 * t, 92 + 50 * t, 13 + 7 * t), lambda t: (15.5, 134 + 50 * t, -22 - 5 * t), lens=20, roll=lambda t: -.10)


# ---- 12. the car against the train
@shot("s12_train", 98, 46)
def s12(n):
    X = S.evening()
    h = straight(-1.4, 60, 70, .3, 1.2, 0, 1.2)
    S.Car("hero").drive(n, h)
    tr, LT = S.train(8, X)
    for f in range(-1, n + 2):
        S.key(tr, f, (X, 60 - 140 + 64 * f / S.FPS, 5.9))
    S.linear(tr)
    S.camera(n, lambda t: (-6.6 + .5 * t, h(t)[1] + 5.6 - .25 * t, .75), lambda t: (3.4, h(t)[1] - .6, 2.15), lens=25, shake=.010, light=SOFT)


# ---- 13. three wide, a long lens
@shot("s13_pack", 70, 40)
def s13(n):
    S.evening()
    for w, x, y, ph in ((3, 2.9, 4, 0), (7, -3.3, 1, 1), ("hero", -.2, -6, 2), (4, 3.4, -10, 3), (2, -2.6, -14, 4), (0, .8, -19, 5)):
        dv = 5.5 if w == "hero" else 0
        S.Car(w).drive(n, straight(x, 60 + y, 62, .25, 2, ph, dv))
    S.camera(n, lambda t: (-.8, 98 + 62 * t, .95), lambda t: (0, 58 + 62 * t, 1.1), lens=112, shake=.010, light=SOFT)


# ---- 14. over its shoulder, into the sun
@shot("s14_sun", 70, 40)
def s14(n):
    S.evening()
    h = straight(-.4, 60, 72, 1.5, 2.6, .6)
    S.Car("hero").drive(n, h)
    S.Car(3).drive(n, lambda t: (-4.4 + .5 * t, h(t)[1] - 10.5 + 6.5 * t, 0, .01 * sin(t * 8), 0))
    S.camera(n, lambda t: (.6 * h(t - .2)[0] - 1.5, h(t)[1] - 6.4 + .7 * t, .62), lambda t: (.6 * h(t)[0] + 2.0, h(t)[1] + 10, 1.5), lens=23, shake=.012, roll=lambda t: .07 * sin(2.6 * t + .6))


# ---- 15. sideways to a stop
@shot("s15_stop", 128, 44)
def s15(n):
    S.evening()

    def p(t):
        u = min(1, t / 2.1)
        d = 34 * (1 - (1 - u) ** 2.2)
        return (-.6 + 1.2 * ease(u), 60 + d, 2.35 * ease(t / 1.7), -.02 * (1 - u), -.4 * (1 - u))
    S.Car("hero").drive(n, p)
    smoke(n, lambda t: (p(t)[0] - .4, p(t)[1] - .6, .1), 120, rgb=(.62, .34, .36), grow=1.1, vel=(1.6, 1.0, .7), life=1.5, until=1.9)
    S.camera(n, lambda t: (-4.4 - .3 * t, 103 - 1.0 * t, .52), lambda t: (.2, p(t)[1] * .6 + 94 * .4, .8), lens=30, shake=.004, light=SOFT)


# ---- the name: it hangs in neon across the bridge, and the car goes under it
@shot("s00_title", 84, 44)
def s00(n):
    S.neon_bridge(-80, 700)
    y = 150
    for k, (txt, z, m) in enumerate((("LAST", 11.6, (1, .02, .22)), ("LIGHT", 7.4, (1, .30, .02)))):
        cu = bpy.data.curves.new("name", "FONT")
        cu.body, cu.size, cu.align_x, cu.extrude, cu.bevel_depth, cu.shear = txt, 5.6, "CENTER", .12, .05, .18
        o = bpy.data.objects.new("name", cu)
        bpy.context.scene.collection.objects.link(o)
        o.location, o.rotation_euler = (0, y, z), (pi / 2, 0, 0)
        o.scale = (1.15, 1, 1)
        cu.materials.append(B.emission("neon", m, 3.2))
        B.box("bar", (0, y + .5, z + 1.9), (17, .12, .12), B.mat("bar", (.05, .05, .07)))
    h = straight(-1.2, 60, 38, .2, 1.4)
    S.Car("hero").drive(n, h)
    S.camera(n, lambda t: (1.4 - .3 * t, 53 + 37 * t, 1.0), lambda t: (-.1, 100 + 37 * t, 6.2 - .4 * t), lens=lambda t: 34 - 3 * t, shake=.006, light=NEON)


# ================================================================ the cuts added for the full film
# ---- two rivals, one long lens
@shot("s20_rivals", 24, 12)
def s20(n):
    S.neon_bridge(-90, 420)
    S.gantry(13)
    S.Car("hero").drive(n, lambda t: (-1.0 + .012 * sin(t * 90), 0, 0, .006 * sin(t * 70), 0), bump=.010)
    S.Car(3).drive(n, lambda t: (1.25 + .015 * sin(t * 80), -1.2, 0, .010 * sin(t * 62), 0), bump=.014)
    B.area(bpy.context.scene, "red", (0, 9, 5.6), (0, 0, .4), (1, .05, .04), 1300, size=8, size_y=.6)
    S.camera(n, lambda t: (-.15, 15 - 2.4 * t, .66), lambda t: (.12, 0, .74), lens=lambda t: 118 + 26 * t, shake=.002, light=(((1, .30, .22), 500, (0, 2, -1), 5),))


# ---- off the line, from the kerb
@shot("s21_side", 42, 18)
def s21(n):
    S.neon_bridge(-90, 420)
    h = lambda t: (-2.0 - .12 * ease((t - .8) / .3), 14 + 15 * (t + .9) ** 2, 0, .012 * sin(t * 17), 0)   # noqa: E731

    def o(t):                                                      # draws level, leans in
        return (2.1 - 1.72 * ease((t - .25) / .75), h(t)[1] - 6.2 + 3.9 * ease(t / 1.25), .05 * ease((t - .25) / .2) * (1 - ease((t - .7) / .3)), .010 * sin(t * 21), 0)
    S.Car("hero").drive(n, h)
    S.Car(3).drive(n, o)
    S.Car(7).drive(n, lambda t: (-2.3, h(t)[1] - 9.5 - 1.5 * t, 0, 0, 0))
    S.Car(4).drive(n, lambda t: (2.2, h(t)[1] - 14 - 2 * t, 0, 0, 0))
    smoke(n, lambda t: (h(t)[0], h(t)[1] - 2.2, .1), 18, vel=(.2, 6, .7))
    S.camera(n, lambda t: (6.6 - .7 * t, h(t)[1] + 5.2 - 1.9 * t, .46), lambda t: (-.6, h(t)[1] - 2.3 + .9 * t, .80), lens=lambda t: 22 + 5 * t, shake=.014, roll=lambda t: .05, light=NEON)


# ---- its mirrors: the orange car fills them
@shot("s22_tail", 42, 22)
def s22(n):
    S.neon_bridge(-60, 700)
    h = straight(-.9, 200, V, 1.0, 1.9)

    def o(t):
        return (h(t)[0] * .35 + 1.35 * sin(t * 4.2 + .4), h(t)[1] - 10.4 + 4.6 * ease(t / 1.3), -.075 * cos(t * 4.2 + .4), .03 * sin(t * 5), 0)   # one feint each way, closing
    S.Car(3).drive(n, o)
    S.Car(7).drive(n, lambda t: (3.6 - .8 * t, h(t)[1] - 17 + 2 * t, 0, 0, 0))
    S.camera(n, lambda t: (h(t)[0], h(t)[1] - 1.0, .92), lambda t: (h(t)[0] * .4 + .1, h(t)[1] - 20, .50), lens=22, shake=.016, roll=lambda t: .06 * sin(t * 2.2), light=NEON)


# ---- under the hill
@shot("s23_tunnel", 42, 20)
def s23(n):
    S.tunnel()
    h = lambda t: (.3 + 2.3 * ease(t / 1.0), 60 + 68 * t, -.07 * ease(t / .4) * (1 - ease((t - .7) / .4)), 0, 0)   # noqa: E731
    g = lambda t: (1.5 - 3.6 * ease(t / .8), 54.2 + 68.8 * t, .11 * ease(t / .4) * (1 - ease((t - .8) / .4)), 0, 0)   # noqa: E731
    S.Car("hero").drive(n, h)
    S.Car(3).drive(n, g)
    S.camera(n, lambda t: (.3 + .4 * sin(t * 2), 46.8 + 68 * t, 1.15), lambda t: (.4, 62 + 68 * t, 1.25), lens=20, shake=.016, roll=lambda t: .10 * sin(t * 2.4 - .5), light=(((1, .80, .62), 220, (0, 2, -1), 5),))


@shot("s24_tunnel", 42, 18)
def s24(n):
    S.tunnel(-60, 260)
    h = straight(-1.7, 90, 66, .25, 3)
    S.Car("hero").drive(n, h)
    S.Car(3).drive(n, lambda t: (.85 - .43 * ease((t - .35) / .47) + .62 * ease((t - .86) / .35), 89.2 + 66.9 * t, .07 * ease((t - .35) / .2) * (1 - ease((t - .7) / .2)), .01 * sin(t * 8), 0))
    S.sparks(n, .84, lambda t: (h(t)[0] + 1.0, h(t)[1] + 1.2, .5), (.3, 66, 0), count=120, seed=11)
    S.Car(1).drive(n, lambda t: (3.4 - .2 * t, 82 + 68 * t, 0, 0, 0))
    S.camera(n, lambda t: (-.2 + .5 * t, 97.4 + 66 * t, .40), lambda t: (.1, 86 + 66 * t, .95), lens=24, shake=.014, roll=lambda t: -.07 + .10 * t, light=(((1, .80, .62), 300, (0, 2, -1), 5),))


# ---- past the cafe tables
@shot("s25_market", 63, 30)
def s25(n):
    S.arches(-60, 420, unlit=-1)
    h = lambda t: (-.9 + .5 * sin(t * 1.8), 40 + 47 * t + 2.2 * ease((t - .8) / 1.0), 0, .012 * sin(t * 7), 0)   # noqa: E731
    S.Car("hero").drive(n, h, bump=.014)
    S.Car(1).drive(n, lambda t: (1.72 + .14 * sin(t * 2.4), 39.0 + 47 * t + 1.0 * sin(t * 2), 0, 0, 0), bump=.014)
    S.Car(3).drive(n, lambda t: (-.75, 32.4 + 47.3 * t, 0, 0, 0), bump=.014)
    S.camera(n, lambda t: (-4.75, 40.8 + 47 * t, 1.15), lambda t: (1.0, 39.6 + 47 * t, .95), lens=18, shake=.014, light=(((1, .82, .6), 200, (0, 2, -1), 4),))


# ---- the hump in the street
HUMP = 100.0


def hop(y0, v, x, ph=0.0):
    """over the hump: up its back, off its crest, down again; z and pitch from the ballistics."""
    def ground(y):
        return .45 * (1 + cos(pi * max(-1, min(1, (y - HUMP) / 9))))

    def path(t):
        y = y0 + v * t
        d = y - (HUMP - 3.5)
        z, p = ground(y), 0.0
        if d > 0:
            q = ground(HUMP - 3.5) + .125 * d - 4.9 * (d / v) ** 2
            if q > z:
                z, p = q, .10 - .0062 * d
        elif y > HUMP - 9:
            p = .13
        return (x + .05 * sin(t * 4 + ph), y, 0, .02 * sin(t * 5 + ph) * (p != 0), 0, z, p)
    return path


@shot("s26_jump", 42, 21)
def s26(n):
    S.arches(-60, 420)
    B.mesh_obj("hump", [(s * 5.5, HUMP + 9 * u / 12, .45 * (1 + cos(pi * u / 12)) + .004) for u in range(-12, 13) for s in (-1, 1)],
               [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(24)], bpy.data.materials["cob"], smooth=True)
    a, b = hop(90.3, 44, -1.7), hop(74.5, 45, 1.6, 2)
    S.Car("hero").drive(n, a, bump=0)
    S.Car(3).drive(n, b, bump=0)
    S.sparks(n, .88, lambda t: (a(t)[0], a(t)[1] + 1.4, .08), (0, 40, 0), count=90, spread=.12)
    S.camera(n, lambda t: (.1, 131.5 + 3 * t, .52), lambda t: (-.1, 100 + 14 * t, 1.75), lens=lambda t: 40 - 12 * t, shake=.008 , light=(((1, .82, .6), 240, (0, 2, -1), 4),))


# ---- across the moon
@shot("s27_moon", 42, 20, exposure=.45)
def s27(n):
    S.ice(-80, 420, drifts=False)
    E = (40, 20, 1.7)

    def across(d, x0, v):
        return lambda t: (E[0] - .35 * d + x0 - v * t, E[1] + d, pi / 2 + .30, 0, -.3)
    S.snowfall(n, 14, 90, 0, 50, 2600, eye=lambda t: E)
    for w, d, x0 in (("hero", 23, 10), (3, 28, 18), (4, 25, 25.5)):
        p = across(d, x0, 24)
        S.Car(w).drive(n, p)
        plume(n, p, 1, seed=int(d), count=900, throw=(5.0, 1.9))            # they go left: it trails to the right
    S.camera(n, lambda t: E, lambda t: (E[0] - .35 * 50 - 2.2 * t + 1.2, E[1] + 50, 7.6), lens=46)


# ---- three across the ice, coming at us
@shot("s28_fan", 42, 20, exposure=.45)
def s28(n):
    S.ice(-80, 420)
    S.snowfall(n, 20, 150, -20, 20, 3600, eye=lambda t: (.5, 68.4 + 25.6 * t, .48))
    ps = []
    for w, x, y, a, dx in (("hero", -.4, 0, .55, 1.0), (3, 3.6, -5.5, -.45, -.8), (4, -4.2, -8, .35, 1.6)):
        p = (lambda x, y, a, dx: lambda t: (x + dx * t, 60 + y + 27 * t, a * cos(t * 1.7), 0, -a * .8))(x, y, a, dx)
        ps.append(p)
        S.Car(w).drive(n, p)
        plume(n, p, 1 if a > 0 else -1, seed=int(9 + x), count=280)
    S.camera(n, lambda t: (.5, 68.4 + 25.6 * t, .48), lambda t: (.2, 58 + 27 * t, .95), lens=26, shake=.012, roll=lambda t: -.05, light=(((.7, .8, 1), 420, (0, 2, -1), 5),))


# ---- the near loss: a shove, two wheels over the edge
def edge(t):
    u = ease((t - .28) / .38) - ease((t - 1.05) / .5)
    return (3.9 + 2.15 * u, 100 + 50 * t, -.10 * ease((t - .2) / .25) * (1 - ease((t - .55) / .3)) + .13 * ease((t - .95) / .25) * (1 - ease((t - 1.35) / .3)), .075 * u, .1 * u, -.03 * u, 0)


@shot("s29_edge", 63, 26)
def s29(n):
    S.dam(towers=False)
    S.Car("hero").drive(n, edge)
    S.Car(3).drive(n, lambda t: (1.0 + .92 * ease((t - .05) / .28) - .5 * ease((t - .5) / .6), 99.6 + 50 * t + .6 * t, -.10 * ease((t - .02) / .12) * (1 - ease((t - .24) / .2)), 0, 0))
    spray(n, edge)
    S.sparks(n, .33, lambda t: (edge(t)[0] - .98, edge(t)[1] + .9, .6), (.3, 48, 0), count=70, spread=.2)
    S.sparks(n, .62, lambda t: (edge(t)[0] + .3, edge(t)[1] - .2, .03), (1.0, 44, .5), count=190, seed=5, spread=.55, life=1.1, floor=-60)
    S.camera(n, lambda t: (10.6 - .8 * t, 109.2 + 50 * t, 3.6 - .8 * t), lambda t: (5.7, 99.2 + 50 * t, -1.35), lens=21, shake=.012, roll=lambda t: .10, light=(((.9, .95, 1), 260, (0, 2, -1), 5),))


# ---- nose to nose with the train
@shot("s30_nose", 42, 18)
def s30(n):
    X = S.evening()
    h = straight(-.2, 60, 72, .25, 1.6, 0, 1.0)
    S.Car("hero").drive(n, h)
    S.Car(3).drive(n, lambda t: (-3.6, h(t)[1] - 7.6 + .8 * t, 0, 0, 0))
    tr, LT = S.train(8, X)
    for f in range(-1, n + 2):
        S.key(tr, f, (X, 60 - 189 + 5.5 + 63 * f / S.FPS, 5.9))
    S.linear(tr)
    B.sun(bpy.context.scene, (-.45, 1, .42), (1, .66, .46), 5.5, angle_deg=4)   # the sky ahead, on the train's face and the cars'
    S.camera(n, lambda t: (-1.7 - .3 * t, h(t)[1] + 9.0 - .7 * t, .55), lambda t: (5.2, h(t)[1] - 1.5, 2.9), lens=22, shake=.012, roll=lambda t: -.05, light=SOFT)


# ---- the last duel, the train beyond
@shot("s31_duel", 63, 30)
def s31(n):
    X = S.evening()
    h = lambda t: (.35 - .1 * sin(t * 2), 60 + 71 * t + 2.8 * ease((t - .7) / 1.4), 0, .008 * sin(t * 9), 0)   # noqa: E731
    S.Car("hero").drive(n, h)
    S.Car(3).drive(n, lambda t: (-1.72 + .06 * sin(t * 3), 61.0 + 71 * t - .7 * ease((t - .8) / 1.2), 0, .01 * sin(t * 8 + 1), 0))
    tr, LT = S.train(8, X)
    for f in range(-1, n + 2):
        S.key(tr, f, (X, 60 - 120 + 74 * f / S.FPS, 5.9))
    S.linear(tr)
    S.camera(n, lambda t: (-5.6 + .3 * t, 66.6 + 71 * t - .5 * t, .62), lambda t: (1.6, 60.2 + 71 * t, 1.75), lens=23, shake=.011, roll=lambda t: .04, light=SOFT)


# ---- it wins: past the train's nose, from above
@shot("s32_past", 42, 20, exposure=.4)
def s32(n):
    X = S.evening()
    tip = lambda t: 60 + 62 * t                                       # noqa: E731  the train's nose
    h = lambda t: (-.8 + .5 * ease(t), tip(t) - 11 + 13 * t + 2.4 * t * t, 0, 0, 0)   # noqa: E731
    S.Car("hero").drive(n, h)
    S.Car(3).drive(n, lambda t: (-3.6, h(t)[1] - 9.5, 0, 0, 0))
    tr, LT = S.train(8, X)
    for f in range(-1, n + 2):
        S.key(tr, f, (X, tip(f / S.FPS) - 189, 5.9))
    S.linear(tr)
    B.sun(bpy.context.scene, (-.45, 1, .42), (1, .66, .46), 5.5, angle_deg=4)   # the sky ahead, on the train's face and the cars'
    S.camera(n, lambda t: (24.5 - .8 * t, tip(t) - 6 + 2 * t, 14.6), lambda t: (3.0, tip(t) + 1.0 + 2.5 * t, 1.6), lens=30, shake=.010, roll=lambda t: -.05)


# ---- the card: the name in neon over wet ground; its light goes out last
@shot("s40_card", 170, 60)
def s40(n):
    B.world_flat(bpy.context.scene, (.004, .003, .010), 1)
    B.plane("floor", (0, 0, 0), (200, 200), S.wet("fl", (.02, .02, .026), dry=.22, pool=.05, scale=.5))
    font = None
    lit = (("LAST", 5.75, (1, .02, .22), 3.3, 2.3), ("LIGHT", 3.25, (1, .30, .02), 3.3, 2.3), ("THE END", 1.95, (.80, .82, .95), 1.05, .95),
           ("MADE WITH SUPERFORGE", .55, (.30, .62, .95), .95, .9))
    for i, (txt, z, rgb, size, stre) in enumerate(lit):
        cu = bpy.data.curves.new("name", "FONT")
        cu.body, cu.size, cu.align_x, cu.extrude, cu.shear = txt, size, "CENTER", .05, .18 if i < 2 else 0
        o = bpy.data.objects.new("name", cu)
        bpy.context.scene.collection.objects.link(o)
        o.location, o.rotation_euler, o.scale = (0, 0, z), (pi / 2, 0, 0), (1.15, 1, 1)
        m = B.emission(f"neon{i}", rgb, 0)
        cu.materials.append(m)
        k = m.node_tree.nodes["Emission"].inputs["Strength"]
        on = (3, 13, 34, 50)[i]
        off = n - (30, 12, 44, 48)[i]
        for f, v in ((0, 0), (on, 0), (on + 1, stre), (on + 3, .25 * stre), (on + 5, stre), (off, stre), (off + 1, .3 * stre), (off + 3, stre), (off + 5, 0)):
            k.default_value = v
            k.keyframe_insert("default_value", frame=f)
    S.camera(n, lambda t: (0, -21 + .35 * t, 1.5), lambda t: (0, 0, 3.55), lens=36)


# ---- the end: the car at rest, the last of the sun, the train going home
@shot("s16_end", 170, 60)
def s16(n):
    X = S.evening()
    S.Car("hero").drive(n, lambda t: (-2.6, 90, .55, 0, 0), bump=0)
    tr, LT = S.train(8, X)
    for f in range(-1, n + 2):
        S.key(tr, f, (X, 90 - 150 + 62 * f / 30, 5.9))
    S.linear(tr)
    S.camera(n, lambda t: (-6.4, 82 - .30 * t, .85 + .08 * t), lambda t: (1.0, 97, 2.3), lens=27, light=(((1, .62, .5), 90, (-3, 2, -1), 4),))


def main():
    a = sys.argv[sys.argv.index("--") + 1:]
    name, out, w, spp, fr = a[0], Path(a[1]), int(a[2]), int(a[3]), a[4]
    fn, n, mid, kw = SHOTS[name]
    w = w // 224 * 224
    sc = S.setup(w, w * 144 // 224, spp, **kw)
    b0 = time.time()
    fn(n)
    print(f"TIME built {name} {time.time() - b0:.0f}s {time.process_time():.0f}s cpu", flush=True)
    hits = S.overlaps(n)
    print(f"HITS {name} {len(hits)} {hits[:3]} {hits[-1:]}", flush=True)
    if fr == "hits":
        return
    q = fr.split(":")                                                  # first:last[:step]
    fr = [mid] if fr == "mid" else list(range(int(q[0]), int(q[1] if len(q) > 1 else q[0]) + 1, int(q[2]) if len(q) > 2 else 1))
    out.mkdir(parents=True, exist_ok=True)
    for f in fr:
        p = out / f"{name}_{f:04d}.png"
        if p.exists() or f >= n:
            continue
        t0, c0 = time.time(), time.process_time()
        sc.frame_set(f)
        B.render(sc, str(p.with_name("part.png")))
        p.with_name("part.png").replace(p)                                # whole or not at all
        if f % 10 == 0:
            print(f"TIME {name} {f} {time.time() - t0:.1f}s wall {time.process_time() - c0:.0f}s cpu", flush=True)


main()
