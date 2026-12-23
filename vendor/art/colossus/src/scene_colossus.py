"""scene_colossus.py - the machine, built from numbers. JOBs: body front wheel pinion moon
   blender -b --factory-startup -P scene_colossus.py -- OUTDIR SCALE SAMPLES JOB...
Units: 1 = 10 screen lines at the wheel's plane (y=0). Camera looks along +Y.
Hub at the origin; screen x right, z up."""
import bpy, math, os, sys, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bl_common as B
a = sys.argv[sys.argv.index("--")+1:]
out, SC, SAMPLES = a[0], int(a[1]), int(a[2]); JOBS = a[3:]
os.makedirs(out, exist_ok=True)
D = 30.0                                  # camera to the wheel's plane
W, H = 256, 200                           # visible picture, pixels 8:7
HX, HY = 112.0, 104.0                     # the hub on that picture
PU = 9.32                                 # lines per unit at the wheel's plane (r 10.3 -> 96)
UX = 8/7/PU                               # units per pixel across

def base():
    s = B.reset()
    B.setup_render(s, W*SC, H*SC, SAMPLES, look="AgX - Medium High Contrast", exposure=0.55)
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = "CUDA"; p.get_devices()
    for d in p.devices: d.use = d.type == "CUDA"
    s.cycles.device = "GPU"; s.cycles.denoiser = "OPENIMAGEDENOISE"
    s.render.pixel_aspect_x, s.render.pixel_aspect_y = 8, 7
    w = bpy.data.worlds.new("w"); s.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.010, 0.022, 0.035, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    return s

def worn(name, rgb, rough=0.45, metal=0.8, var=0.5, scale=1.2, rust=None, rust_amt=0.45):
    """painted / bare metal with procedural wear so no surface is flat"""
    m = B.mat(name, rgb, rough=rough, metal=metal); nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = 8; n.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    r = nt.nodes.new("ShaderNodeValToRGB"); e = r.color_ramp.elements
    e[0].position, e[1].position = 0.35, 0.68
    lo = rust or tuple(c*(1-var) for c in rgb)
    e[0].color = (*[l*rust_amt*2 if rust else l for l in lo], 1); e[1].color = (*[min(1, c*(1+var*0.5)) for c in rgb], 1)
    nt.links.new(n.outputs["Fac"], r.inputs["Fac"]); nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    return m

def mats():
    M = {}
    M["iron"] = worn("iron", (0.10, 0.115, 0.135), 0.45, 0.75, rust=(0.10, 0.045, 0.02))
    M["iron2"] = worn("iron2", (0.20, 0.215, 0.235), 0.38, 0.85)
    M["dark"] = worn("dark", (0.030, 0.036, 0.046), 0.6, 0.5)
    M["green"] = worn("green", (0.030, 0.115, 0.105), 0.42, 0.25, rust=(0.09, 0.05, 0.03), rust_amt=0.5)
    M["brass"] = worn("brass", (0.72, 0.42, 0.13), 0.30, 1.0, var=0.35)
    M["copper"] = worn("copper", (0.62, 0.24, 0.10), 0.30, 1.0, var=0.4)
    M["red"] = worn("red", (0.50, 0.045, 0.020), 0.45, 0.1, var=0.4)
    M["stone"] = worn("stone", (0.075, 0.085, 0.10), 0.85, 0.0, var=0.5, scale=0.6)
    M["lamp"] = B.emission("lamp", (1.0, 0.56, 0.18), 26.0)
    M["lampd"] = B.emission("lampd", (1.0, 0.55, 0.20), 2.6)
    M["sky"] = B.emission("sky", (0.16, 0.50, 0.72), 1.8)
    return M

def tube(name, r0, r1, y0, y1, mat, seg=96, bev=0.0):
    """a ring: inner r0, outer r1, from depth y0 (near) to y1 (far)"""
    v, f = [], []
    for i in range(seg):
        t = 2*math.pi*i/seg; c, s = math.cos(t), math.sin(t)
        v += [(r0*c, y0, r0*s), (r1*c, y0, r1*s), (r1*c, y1, r1*s), (r0*c, y1, r0*s)]
    for i in range(seg):
        j = (i+1) % seg
        for k in range(4):
            f.append((i*4+k, j*4+k, j*4+(k+1) % 4, i*4+(k+1) % 4))
    o = B.mesh_obj(name, v, f, mat); B.sharp_by_angle(o, 35)
    if bev:
        md = o.modifiers.new("b", "BEVEL"); md.width = bev; md.segments = 2; md.limit_method = "ANGLE"
    return o

def cylY(name, x, z, r, y0, y1, mat, verts=32, bevel=0.0):
    return B.cyl(name, (x, (y0+y1)/2, z), r, abs(y1-y0), mat, rot=(math.pi/2, 0, 0), verts=verts, bevel=bevel)

def bolts(n, r, y, size, mat, phase=0.0, a0=0, a1=360, cx=0, cz=0):
    for i in range(n):
        t = math.radians(a0+(a1-a0)*(i+phase)/n)
        cylY(f"bolt{r:.2f}_{i}", cx+r*math.cos(t), cz+r*math.sin(t), size, y-size*0.9, y+0.05, mat, verts=6)

def pipe(name, pts, r, mat):
    c = bpy.data.curves.new(name, "CURVE"); c.dimensions = "3D"; c.bevel_depth = r; c.bevel_resolution = 5
    sp = c.splines.new("POLY"); sp.points.add(len(pts)-1)
    for p, q in zip(sp.points, pts): p.co = (*q, 1)
    o = bpy.data.objects.new(name, c); bpy.context.scene.collection.objects.link(o); c.materials.append(mat)
    for p in pts[1:-1]:
        B.ball(name+"j", p, (r*1.35,)*3, mat)
    return o

def lamp_pt(s, loc, rgb, power, r=0.3):
    l = bpy.data.lights.new("pt", "POINT"); l.color = rgb; l.energy = power; l.shadow_soft_size = r
    o = bpy.data.objects.new("pt", l); s.collection.objects.link(o); o.location = loc; return o

def cam(s):
    c = bpy.data.cameras.new("cam"); c.sensor_fit = "HORIZONTAL"; c.sensor_width = 36.0
    wide = W*UX                                    # units across at the wheel's plane
    c.lens = 36.0*D/wide
    c.shift_x = (W/2-HX)*UX/wide; c.shift_y = -(H/2-HY)/PU/wide
    c.clip_end = 500
    o = bpy.data.objects.new("cam", c); s.collection.objects.link(o)
    o.location = (0, -D, 0); o.rotation_euler = (math.pi/2, 0, 0); s.camera = o

WARM, COOL = (1.0, 0.52, 0.20), (0.25, 0.62, 1.0)
rnd = random.Random(5)

def machine(s, M, lit=True):
    # ---- the bore: ribs, stone, lamps, the night at its far end
    tube("bore", 11.35, 12.2, 0.9, 130, M["stone"], 72)
    for k in range(11):
        y = 5+k*9.0
        tube(f"rib{k}", 10.75, 11.5, y, y+1.7, M["iron"], 72, 0.08)
        if lit:
            for j in range(12):
                t = math.radians(15+30*j)
                B.ball(f"bulb{k}_{j}", (10.5*math.cos(t), y+0.8, 10.5*math.sin(t)), (0.24,)*3, M["lamp"])
            for t in ((0.6, 2.5) if k < 3 else (1.57,)):
                lamp_pt(s, (9.3*math.cos(t), y+3.2, 9.3*math.sin(t)), WARM, 120*(1+k*0.10))
    for x in (-3.4, 3.4):                         # the rails the wheel's carriage rides
        B.box(f"rail{x}", (x, 60, -10.35), (0.8, 125, 0.7), M["iron2"], bevel=0.05)
    for k in range(30):
        B.box(f"slp{k}", (0, 3+k*4.0, -10.85), (9.5, 1.3, 0.5), M["dark"])
    cylY("night", 0, 0, 11.3, 118, 119, M["sky"], 64)
    lamp_pt(s, (0, 104, 0), COOL, 5200, 5)
    # ---- the mouth: three stacked flanges
    tube("mouth0", 11.0, 15.2, -0.2, 1.0, M["green"], 128, 0.10)
    tube("mouth1", 10.95, 11.75, -0.75, 0.4, M["brass"], 128, 0.08)
    tube("mouth2", 13.2, 14.0, -0.75, 0.2, M["iron2"], 128, 0.08)
    bolts(60, 12.5, -0.25, 0.27, M["iron2"])
    for k in range(24):                           # webs between the flanges
        t = 2*math.pi*(k+0.5)/24
        o = B.box(f"web{k}", (12.45*math.cos(t), -0.35, 12.45*math.sin(t)), (1.5, 0.5, 0.22), M["green"], rot=(0, -t, 0), bevel=0.04)
    B.box("wall", (0, 3.0, 0), (60, 2.0, 60), M["stone"]).hide_render = True
    # corner plates behind the mouth
    for sx, sz in ((-1, 1), (1, 1), (-1, -1), (1, -1)):
        B.box(f"cor{sx}{sz}", (sx*15.8, 1.6, sz*13.2), (9, 0.8, 9), M["iron"], bevel=0.05)
        for i in range(7):
            cylY("cr", sx*(11.6+i*0.9), sz*9.0, 0.14, 1.05, 1.3, M["iron2"], 8)

def tower(s, M):
    # ---- the gearbox tower on the right, the pinion's bearing in it
    PX, PZ = 11.2, 5.4
    B.box("tw", (14.9, -1.9, 0.0), (4.6, 2.2, 26), M["iron"], bevel=0.12)
    B.box("tw2", (13.3, -2.35, -2.2), (2.2, 1.8, 9.5), M["green"], bevel=0.15)
    for i in range(10):
        z = -9+i*2.0
        cylY("tb", 12.95, z, 0.15, -3.15, -2.9, M["brass"], 8); cylY("tb", 16.4, z, 0.15, -3.15, -2.9, M["brass"], 8)
    for z in (-6.0, -1.0, 2.0, 9.0):
        B.box("tband", (14.9, -3.0, z), (4.9, 0.4, 0.55), M["brass"], bevel=0.06)
    # gauges
    for i, (x, z, r) in enumerate([(13.35, 0.6, 0.72), (13.35, -1.9, 0.72), (13.35, -4.3, 0.72)]):
        cylY(f"ga{i}", x, z, r, -3.55, -3.2, M["brass"], 28, 0.05)
        cylY(f"gb{i}", x, z, r*0.78, -3.60, -3.5, M["lampd"], 28)
        o = B.box(f"gn{i}", (x+0.12, -3.65, z+0.16), (0.10, 0.05, 0.80), M["dark"], rot=(0, 0.6+i*0.7, 0))
    # pipes up the tower
    pipe("p1", [(15.6, -3.6, -12), (15.6, -3.6, 1.0), (16.8, -3.6, 2.4), (16.8, -3.6, 14)], 0.30, M["copper"])
    pipe("p2", [(16.5, -3.7, -12), (16.5, -3.7, -2.0), (14.9, -3.7, -0.2), (14.9, -3.7, 14)], 0.24, M["copper"])
    # pinion bracket: arm from the tower behind the pinion
    B.box("arm", (12.9, -0.95, PZ), (4.2, 0.8, 1.6), M["iron2"], bevel=0.15)
    B.box("arm2", (12.6, -0.95, PZ+1.9), (4.6, 0.6, 0.6), M["iron2"], rot=(0, 0.75, 0), bevel=0.1)
    # lamps
    for (x, z) in ((13.4, 8.2), (12.4, -7.0)):
        cylY("lh", x, z, 0.55, -4.0, -3.0, M["iron2"], 20, 0.05); B.ball("lb", (x, -4.1, z), (0.42,)*3, M["lamp"])
        lamp_pt(s, (x-0.4, -5.6, z), WARM, 420)

def front(s, M):
    """what stands before the wheel: the bearing pylon, the deck, the left station"""
    k = (D-2.6)/D                                  # the pylon's face is nearer: shrink so it lands on the tile grid
    hw = 16*UX*k
    B.box("py", (0, -1.7, -8.3), (hw*2, 1.8, 15.2), M["green"], bevel=0.10)
    for z in (-6.4, -4.6, -2.8):
        for sx in (-1, 1): cylY("pb", sx*(hw-0.32), z, 0.17, -2.85, -2.55, M["brass"], 8)
    B.box("pyr", (0, -2.65, -5.0), (1.15, 0.35, 4.6), M["iron2"], bevel=0.08)
    cylY("cap0", 0, 0, 2.15, -2.6, -0.6, M["iron2"], 64, 0.14)
    cylY("cap1", 0, 0, 1.70, -3.0, -2.5, M["brass"], 64, 0.12)
    cylY("cap2", 0, 0, 0.95, -3.5, -2.9, M["iron"], 48, 0.10)
    bolts(8, 1.33, -3.0, 0.17, M["iron2"])
    cylY("cap3", 0, 0, 0.45, -3.7, -3.4, M["lampd"], 32)
    # ---- the deck: its lip is a line across the picture
    zt = -(64/PU)*(D-4.5)/D                            # lip at y = -4.5 lands on line 168
    B.box("deck", (0, -3.2, zt-0.35), (60, 2.9, 0.7), M["iron2"], bevel=0.05)
    B.box("deckf", (0, -4.3, zt-2.6), (60, 0.6, 4.2), M["iron"], bevel=0.05)
    B.box("deckb", (0, -4.75, zt-0.45), (60, 0.25, 0.42), M["brass"], bevel=0.04)
    for i in range(33):
        cylY("db", -14+i*0.95, zt-1.25, 0.13, -4.8, -4.6, M["iron2"], 8)
    pipe("dp", [(-20, -5.0, zt-2.3), (20, -5.0, zt-2.3)], 0.36, M["copper"])
    for i in range(9):
        B.box("dc", (-12+i*3.3, -5.0, zt-2.3), (0.35, 0.95, 0.95), M["brass"], bevel=0.05)
    for i in range(7):                             # lamps under the lip
        x = -11.2+i*4.2
        B.ball("dl", (x, -4.9, zt-1.25), (0.26,)*3, M["lamp"]); lamp_pt(s, (x, -5.6, zt-1.2), WARM, 26, 0.15)
    # ---- the left station: boiler, valve wheels
    B.cyl("boil", (-11.6, -2.9, -1.4), 1.45, 7.4, M["copper"], verts=40, bevel=0.1)
    B.ball("boilt", (-11.6, -2.9, 2.3), (1.45, 1.45, 0.9), M["copper"])
    for z in (-4.2, -1.4, 1.4): B.cyl("bh", (-11.6, -2.9, z), 1.56, 0.34, M["brass"], verts=40, bevel=0.05)
    pipe("bp", [(-11.6, -2.9, 3.0), (-11.6, -2.9, 14)], 0.36, M["copper"])
    pipe("bq", [(-10.9, -4.2, -4.8), (-10.9, -4.4, -2.8), (-12.6, -4.4, -2.8)], 0.2, M["iron2"])
    cylY("bg0", -11.6, 0.0, 0.78, -4.75, -4.3, M["brass"], 28, 0.05); cylY("bg1", -11.6, 0.0, 0.6, -4.8, -4.7, M["lampd"], 28)
    B.box("bn", (-11.7, -4.9, 0.12), (0.10, 0.05, 0.75), M["dark"], rot=(0, -0.7, 0))
    lamp_pt(s, (-9.7, -6.2, -1.5), WARM, 260)

def lights(s):
    B.area(s, "key", (-13, -17, 15), (2, 0, 1), (1.0, 0.80, 0.60), 2100, size=7)
    B.area(s, "rim", (16, 4, 13), (0, 0, 2), COOL, 2600, size=6)
    B.area(s, "fill", (4, -26, -3), (0, 0, 0), (0.35, 0.55, 0.85), 900, size=16)

def gear(name, n, rp, ha, hd, r_in, y0, y1, mat, seg_t=6):
    """a spur gear ring: n teeth, pitch radius rp"""
    prof = []
    for i in range(n):
        t = 2*math.pi*i/n; w = 2*math.pi/n
        for (dt, r) in ((-0.30, rp-hd), (-0.23, rp), (-0.13, rp+ha), (0.13, rp+ha), (0.23, rp), (0.30, rp-hd)):
            prof.append((t+dt*w, r))
    v, f = [], []; m = len(prof)
    for (t, r) in prof:
        c, s_ = math.cos(t), math.sin(t)
        v += [(r*c, y0, r*s_), (r*c, y1, r*s_), (r_in*c, y0, r_in*s_), (r_in*c, y1, r_in*s_)]
    for i in range(m):
        j = (i+1) % m; a0, b0 = i*4, j*4
        f += [(a0, b0, b0+1, a0+1), (a0+2, a0+3, b0+3, b0+2), (a0, a0+2, b0+2, b0), (a0+1, b0+1, b0+3, a0+3)]
    o = B.mesh_obj(name, v, f, mat)
    md = o.modifiers.new("b", "BEVEL"); md.width = 0.05; md.segments = 2; md.limit_method = "ANGLE"
    return o

def wheel(M):
    gear("teeth", 72, 10.0, 0.30, 0.34, 9.0, -0.5, 0.5, M["iron2"])
    tube("rimA", 8.35, 9.15, -0.75, 0.7, M["green"], 128, 0.08)
    tube("rimB", 8.0, 8.45, -0.95, 0.7, M["brass"], 128, 0.07)
    bolts(48, 8.75, -0.75, 0.15, M["brass"])
    for k in range(8):                             # spokes: tapered, webbed, one of them red
        t = 2*math.pi*k/8; m = M["red"] if k == 0 else M["iron2"]
        def P(r, w, y): return (r*math.cos(t)-w*math.sin(t), y, r*math.sin(t)+w*math.cos(t))
        v = [P(2.4, -1.05, -.45), P(2.4, 1.05, -.45), P(8.1, 0.55, -.45), P(8.1, -0.55, -.45), P(2.4, -1.05, .3), P(2.4, 1.05, .3), P(8.1, .55, .3), P(8.1, -.55, .3)]
        o = B.mesh_obj(f"sp{k}", v, [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)], m)
        md = o.modifiers.new("b", "BEVEL"); md.width = 0.08; md.segments = 2
        v = [P(2.6, -.22, -.95), P(2.6, .22, -.95), P(8.0, .14, -.8), P(8.0, -.14, -.8), P(2.6, -.22, -.4), P(2.6, .22, -.4), P(8.0, .14, -.4), P(8.0, -.14, -.4)]
        B.mesh_obj(f"spw{k}", v, [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)], M["brass"] if k == 0 else M["iron"])
        for r in (3.9, 5.3, 6.7):
            for sg in (-1, 1):
                p = P(r, sg*(0.95-0.075*r), 0); cylY("sb", p[0], p[2], 0.12, -.62, -.4, M["brass"], 8)
        t2 = t+math.pi/8                            # gussets at the rim
        cylY(f"gs{k}", 7.95*math.cos(t2), 7.95*math.sin(t2), 0.62, -.6, .3, M["green"], 24, 0.06)
        cylY(f"gt{k}", 7.6*math.cos(t2), 7.6*math.sin(t2), 0.22, -.8, -.5, M["brass"], 12, 0.04)
    tube("mid", 4.75, 5.15, -0.7, 0.2, M["iron2"], 96, 0.06)
    cylY("hub", 0, 0, 2.7, -0.9, 0.6, M["green"], 64, 0.14)
    tube("hubr", 1.9, 2.3, -1.15, -0.8, M["brass"], 64, 0.06)
    bolts(12, 1.45, -0.9, 0.2, M["iron2"])

def pinion(M):
    gear("pt", 18, 2.5, 0.30, 0.34, 1.4, -0.7, 0.7, M["brass"])
    tube("pr", 1.35, 1.95, -0.85, 0.5, M["iron2"], 48, 0.06)
    for k in range(5):
        t = 2*math.pi*k/5
        B.box("ps", (0.95*math.cos(t), -0.3, 0.95*math.sin(t)), (1.3, 0.5, 0.36), M["red"] if k == 0 else M["brass"], rot=(0, -t, 0), bevel=0.05)
    cylY("ph", 0, 0, 0.62, -1.1, 0.5, M["iron2"], 32, 0.08); cylY("phc", 0, 0, 0.26, -1.25, -1.0, M["brass"], 16)

def ortho_part(name, fn, half, px):
    """a turning part: straight on, light that is the same from every side (it
    turns with the part, so it must have no direction)"""
    s = base(); M = mats(); fn(M)
    s.render.film_transparent = True; s.render.image_settings.color_mode = "RGBA"
    s.render.resolution_x = s.render.resolution_y = px*4; s.render.pixel_aspect_x = s.render.pixel_aspect_y = 1
    c = bpy.data.cameras.new("c"); c.type = "ORTHO"; c.ortho_scale = half*2
    o = bpy.data.objects.new("c", c); s.collection.objects.link(o); o.location = (0, -40, 0); o.rotation_euler = (math.pi/2, 0, 0); s.camera = o
    for k in range(8):
        t = 2*math.pi*k/8; R = half*1.5
        B.area(s, f"r{k}", (R*math.cos(t), -half*0.75, R*math.sin(t)), (0, 0, 0), (1.0, 0.90, 0.78), 13*half*half, size=half*0.8)
    B.area(s, "f", (0, -half*3, 0), (0, 0, 0), (0.7, 0.85, 1.0), 9*half*half, size=half)
    B.render(s, f"{out}/{name}.png")

for j in JOBS:
    if j == "wheel": ortho_part("wheel", wheel, 128/PU, 256)
    elif j == "pinion": ortho_part("pinion", pinion, 64/PU, 128)
    elif j in ("body", "front", "all"):
        s = base(); M = mats(); machine(s, M); tower(s, M); nb = set(o.name for o in s.objects)
        front(s, M); lights(s); cam(s)
        if j == "all":
            wheel(M); keep = set(o.name for o in s.objects); pinion(M)
            for o in s.objects:
                if o.name not in keep: o.location.x += 11.2; o.location.z += 5.4; o.location.y -= 1.6
        if j == "front":                            # only what stands before the wheel, as a matte
            for o in s.objects:
                if o.name in nb and o.type in ("MESH", "CURVE"): o.is_holdout = True
            s.render.film_transparent = True; s.render.image_settings.color_mode = "RGBA"
        B.render(s, f"{out}/{j}.png")
