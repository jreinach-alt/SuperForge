"""gen_iwf.py - everything game/ironworks shows and walks on (docs/notes/sffx.md; tools/sffx/fpw.py).

    python3 tools/gen_iwf.py OUT_DIR

Writes iwf.bin (the chip's data and the grids, image offset $080000), iwf_tab.bin (tables only the
65816 reads) and iwf.inc (where everything is).
"""
import hashlib
import math
import os
import pickle
import struct
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
import numpy as np

import iwf_art
import iwf_frame
import iwf_level as level
import iwf_standin
from sffx import colour, dl, fpw
from sffx.cockpit import words



class art:
    """The drawn things, and a stand-in for each that is still missing."""
    TEXTURES, MODELS, POINTS, ICONS = ({**getattr(iwf_standin, k), **getattr(iwf_art, k, {})} for k in ("TEXTURES", "MODELS", "POINTS", "ICONS"))
    MOST = getattr(iwf_art, "MOST", {})


ROOT = Path(__file__).resolve().parent.parent
DOOR_STEP = 9                                                 # game.inc: FPW_DOOR_STEP
ENEMY, ENEMY2, GUN_T, GUN_B, SHEET = 21, 22, 23, 24, 25    # material slots behind the world's
FX0, FX_SLOTS = 26, 6
CUT = dl.CUTOUT
EYE_SCALE, FAR_Z = 16, 130                                  # text and the mark hang 130 / 16 units before the eye
GUN_SCALE = 32 / 3                                          # the weapons: far enough that no kick takes them through the
SWAY = 1.5                                                  # chip's near plane, 8 units; draw.asm's kick and sway are for it
TEXT_SCALE = 64
MARK_DOWN = 8                                               # pixels: the aiming mark under the level of the eye. At 200 units
                                                            # it lies on a machine's middle, 47 over the floor
FX = ["flash_t", "flash_b", "spark0", "spark1", "spark2", "oil0", "oil1", "bolt", "orb", "burst0", "burst1", "burst2", "burst3"]
# half width, height, how far its foot lies below the point it marks (world units; the flashes: view units x 16)
FX_SIZE = dict(flash_t=(30, 60), flash_b=(54, 108), spark0=(7, 14), spark1=(9, 18), spark2=(10, 20), oil0=(9, 18), oil1=(13, 26),
               bolt=(5, 10), orb=(13, 26), burst0=(20, 40), burst1=(32, 64), burst2=(40, 80), burst3=(44, 88))

STRINGS = dict(
    PRESS="PRESS START", NEW="NEW GAME", SKILL_0="SKILL: EASY", SKILL_1="SKILL: NORMAL", SKILL_2="SKILL: HARD",
    TURN_0="TURNING: SLOW", TURN_1="TURNING: MEDIUM", TURN_2="TURNING: FAST", BOB_0="WALK BOB: OFF", BOB_1="WALK BOB: ON",
    RUN_0="Y: HOLD TO RUN", RUN_1="ALWAYS RUN", MARK_0="AIMING MARK: OFF", MARK_1="AIMING MARK: ON", PAUSE="PAUSED", RESUME="RESUME", QUIT="GIVE UP", CURSOR=">",
    HELP1="PAD: GO, TURN  L R: SIDESTEP", HELP2="B: FIRE  A: USE  X: JUMP", HELP3="Y: RUN   SELECT: WEAPON",
    NEED_KEY="IT NEEDS THE BRASS KEY", NEED_SWITCH="IT OPENS FROM ELSEWHERE", GOT_KEY="THE BRASS KEY!", GOT_BREAKER="THE BREAKER!  SELECT SWAPS",
    GOT_HEALTH="REPAIRED", GOT_TACKS="TACKS", GOT_CHARGES="CHARGES", GATE="A GATE OPENS", SECRET="YOU FOUND A SECRET",
    ZONE1="THE FOUNDRY", ZONE2="THE CRUCIBLE", DEAD="YOU ARE SCRAP", AGAIN="PRESS B OR START",
    CHARGE="CHARGE", DODGE="DODGE!", WARDEN="THE WARDEN", WON="THE FURNACES ARE STILL", TIME="TIME", SHOTS="SHOTS", HITS="HITS", KILLS="MACHINES",
    SECRETS="SECRETS", OF="OF 1", COLON=":", FELL="TIMES SCRAPPED", THANKS="PLAYED OK    START: REPORT")


CACHE = None
BAR = int(os.environ.get("IWF_BAR", "8"))                     # lines of the bar under the picture: 8, or 0 for none


def kept(what, key, make):
    """make(), or what it gave the last time for the same input (the slow steps only)."""
    f = CACHE / f"{what}_{hashlib.md5(pickle.dumps(key)).hexdigest()[:16]}.pickle"
    if not f.exists():
        f.write_bytes(pickle.dumps(make()))
    return pickle.loads(f.read_bytes())


def shade(rgb, l):
    return rgb * (l ** 1.12) * (1.08, 1.02, 0.95) + np.array((9, 11, 16)) * (1 - l)


def font():
    glyphs = {}
    for line in (ROOT / "vendor/fonts/unscii-8.hex").read_text().splitlines():
        code, bits = line.split(":")
        if len(bits) == 16:
            glyphs[int(code, 16)] = bytes.fromhex(bits)
    return glyphs


def sheet():
    """Every line of text on one 256 x 256 cutout: (rgb, mask), {name: (s, t, wide)}."""
    glyphs, at = font(), {}
    ink = np.zeros((256, 256), bool)
    x = y = 0
    items = [(f"D{d}", str(d)) for d in range(10)] + list(STRINGS.items())
    for name, text in items:
        w = 8 * len(text)
        if x + w + 2 > 256:
            x, y = 0, y + 10
        if y + 10 > 256:
            raise ValueError("the text sheet is full")
        for i, ch in enumerate(text):
            for r, b in enumerate(glyphs[ord(ch)]):
                for c in range(8):
                    ink[y + r, x + 8 * i + c] |= bool(b >> (7 - c) & 1)
        at[name] = (x, y, w)
        x += w + 2
    # the aiming mark: four strokes round an open middle, 9 x 9
    if x + 11 > 256:
        x, y = 0, y + 10
    for i in (0, 1, 2, 6, 7, 8):
        ink[y + 4, x + i] = ink[y + i, x + 4] = True
    at["MARK"] = (x, y, 9)
    shadow = np.zeros_like(ink)
    shadow[1:, 1:] = ink[:-1, :-1]
    shadow[1:] |= ink[:-1]
    shadow[:, 1:] |= ink[:, :-1]
    rgb = np.zeros((256, 256, 3)) + (22, 14, 10)
    rgb[ink] = (255, 224, 150)
    return (rgb, ink | shadow), at


class Tables:
    """What the 65816 alone reads: named places in one blob."""

    def __init__(self):
        self.b, self.at = bytearray(), {}

    def add(self, name, data):
        self.b += bytes(len(self.b) & 1)
        self.at[name] = len(self.b)
        self.b += data


def poses(image, model, texture_slot):
    """{pose: list pointer}. The same picture twice is stored once."""
    out = {}
    for name, polys in model.items():
        m = dl.Mesh()
        for tex, corners in polys:
            m.poly([(c[:3], c[3:5], c[5]) for c in corners], texture_slot(tex))
        out[name] = image.add_list(m.commands(image))
        out["#" + name] = len(m.tris)
    return out


def text_list(image, slot, s, t, w, h=10, scale=1, centre=True):
    """A line of text for the view-space matrix at 1 / TEXT_SCALE: its middle top at the origin."""
    k = FAR_Z / 140 * (TEXT_SCALE / EYE_SCALE) * scale
    m = dl.Mesh()
    x0 = -w / 2 if centre else 0
    m.quad((x0 * k, 0, 0), (w * k, 0, 0), (0, -h * k, 0), (w - 1 / 32, h - 1 / 32), slot, lambda p: 255, (1, 1), (s, t))
    return image.add_list(m.commands(image))


def zone_data(z, image, tab, frame, frame_colours, sheet_tex, classes):
    """One zone's textures, colours, meshes and tables."""
    for r in z.regions:
        r.finish()
    n = z.name.upper()
    boss = z.name == "crucible"
    slot = {name: i for i, name in enumerate(z.slots)}
    slot.update(warden=ENEMY, warden2=ENEMY2) if boss else slot.update(stoker=ENEMY, riveter=ENEMY2)
    slot.update(tacker=GUN_T, breaker=GUN_B)
    names = [s for s in z.slots if s != "switch"] + ["switch_off", "switch_on"] + [k for k in slot if k not in z.slots] + FX + ["logo"]
    tex = {k: art.TEXTURES[k] for k in names}
    tex["SHEET"] = sheet_tex
    texels, cmap, pal, _ = kept("colour", (tex, frame_colours, shade(np.array([[90.0, 120, 200]]), 0.4)), lambda: colour.solve(tex, shade, frame_colours))
    cmap = bytes(256) + cmap[256:]
    off = {k: image.add(t.tobytes()) for k, t in texels.items()}
    size = lambda k: (texels[k].shape[1], texels[k].shape[0])
    setup = dl.cmd(dl.COLORMAP, v=image.add(cmap)) + dl.cmd(dl.PROJ, v=image.add(dl.projection(224, 144, 140, 8)))
    for k, s in slot.items():
        k = "switch_off" if k == "switch" else k
        setup += dl.material(s, size(k), 0, off[k])
    setup += dl.material(SHEET, size("SHEET"), CUT, off["SHEET"])
    setup += dl.cmd(dl.FOG, v=image.add(dl.fog(*z.fog)))
    out = {f"{n}_SETUP": image.add_list(setup), f"{n}_SWITCH_ON": off["switch_on"], f"{n}_LOGO": off["logo"], f"{n}_FOG": image.add(dl.fog(*z.fog))}
    # ---- the palette: as it is, and with the frame reddened by a hit
    pals = [image.add(pal)] + [image.add(words(iwf_frame.redder(v)) + pal[64:]) for v in (0.3, 0.6, 0.85, 1.0)]
    tab.add(n + "_PALS", struct.pack("<5I", *pals))
    tab.add(n + "_FX", b"".join(struct.pack("<II", dl.material(0, size(k), CUT, off[k])[2] | dl.material(0, size(k), CUT, off[k])[3] << 8, off[k]) for k in FX))
    # ---- the grids, each at the start of a bank
    world = z.world
    (ray, walk), order = kept("grids", (fpw.RADIUS, world.floor, world.top, world.flags, world.mover, list(classes)), lambda: (world.grids(classes), list(classes)))
    classes.update({k: i + 1 for i, k in enumerate(order)})
    stands = np.frombuffer(walk, np.uint8).reshape(256, 256) > 0
    # ---- the pieces, and what of them each square of 64 units sees
    pieces = []                                              # (its cells, its commands, triangles)
    for r in z.regions:
        for m in r.meshes.values():
            ps = np.array([struct.unpack_from("<3h", v) for *vs, _ in m.tris for v in vs])
            lo, hi = ps.min(0), ps.max(0)
            cells = np.s_[max(0, (lo[2] - 6) // 8):(hi[2] + 5) // 8 + 1, max(0, (lo[0] - 6) // 8):(hi[0] + 5) // 8 + 1]
            pieces.append((cells, m.culled(image), len(m.tris)))
    views = kept("views", (world.flags, world.mover, stands),
                 lambda: [world.view(x * 64, zz * 64, 64, stands) for zz in range(32) for x in range(32)])
    rows, known, lists, at, most = bytearray(struct.pack("<IHH", 0, 0, 0)), {}, {}, [], []
    for need in views:
        if need is None:
            at.append(0)
            continue
        by_need, count = {0: [b"", 0]}, 0
        for cells, commands, n_tris in pieces:
            seen = need[cells]
            seen = seen[seen != 0xFFFF]
            if len(seen):
                part = by_need.setdefault(int(np.bitwise_and.reduce(seen)), [b"", 0])
                part[0] += commands
                count += n_tris
        for i in range(len(z.rooms)):
            seen = need[(world.room == i) & (need != 0xFFFF)]
            if len(seen):
                by_need.setdefault(int(np.bitwise_and.reduce(seen)), [b"", 0])[1] |= 1 << i
        new = b""
        for mask, (commands, bits) in sorted(by_need.items()):
            if commands not in lists:
                lists[commands] = image.add_list(commands)
            new += struct.pack("<IHH", lists[commands], mask, bits)
        new += struct.pack("<IHH", 0, 0, 0)
        if new not in known:
            known[new] = len(rows)
            rows += new
        at.append(known[new])
        most.append(count)
    tab.add(n + "_VIS", rows)
    tab.add(n + "_VISAT", struct.pack("<1024H", *at))
    print(f"  {len(pieces)} pieces, {sum(p[2] for p in pieces)} triangles; {len(known)} views, {len(rows)} B, at most {max(most)} triangles behind one, "
          f"{len(lists)} lists")
    # ---- the doors: a slab each
    rows = b""
    between = {m: 1 << a | 1 << b for a, b, *_, m in z.world.portals if m is not None}
    for i, d in enumerate(z.doors):
        m = dl.Mesh()
        w, h = d["wide"], d["high"]
        s = z.slot(d["tex"])
        lit = lambda p: 190
        if d["axis"] == "z":
            m.quad((-w / 2, h, -8), (w, 0, 0), (0, -h, 0), (128, 128), s, lit)
            m.quad((w / 2, h, 8), (-w, 0, 0), (0, -h, 0), (128, 128), s, lit)
            m.quad((-w / 2, 0, -8), (w, 0, 0), (0, 0, 16), (128, 16), z.slot("hazard"), lit)
        else:
            m.quad((-8, h, w / 2), (0, 0, -w), (0, -h, 0), (128, 128), s, lit)
            m.quad((8, h, -w / 2), (0, 0, w), (0, -h, 0), (128, 128), s, lit)
            m.quad((-8, 0, -w / 2), (16, 0, 0), (0, 0, w), (16, 128), z.slot("hazard"), lit)
        x, zz = (d["at"], d["c"]) if d["axis"] == "x" else (d["c"], d["at"])
        rows += struct.pack("<IHHhHHH", image.add_list(m.commands(image)), x << 5, zz << 5, d["floor"], d["flags"], d["high"], between[i])
    tab.add(n + "_DOORS", rows)
    # ...and a matrix for every height it can have, so that the 65816 makes none
    places = bytearray()
    for d in z.doors:
        x, zz = (d["at"], d["c"]) if d["axis"] == "x" else (d["c"], d["at"])
        up = [min(i * DOOR_STEP, d["high"]) for i in range(16)]
        places += struct.pack("<I", image.add(b"".join(dl.yaw_matrix(0, (x << 8, (d["floor"] + h) << 8, zz << 8)) for h in up)))
    tab.add(n + "_DOOR_AT", places)
    # ---- the things: a matrix for each of 32 headings, a quarter of the size
    places = bytearray()
    for kind, x, zz in z.items:
        y = round(world.floor[zz // 8, x // 8])
        turned = b""
        for i in range(32):
            s, c = (round(4096 * f(math.tau * i / 32)) for f in (math.sin, math.cos))
            turned += dl.matrix((c, 0, s, 0, 4096, 0, -s, 0, c), (x << 8, y << 8, zz << 8))
        places += struct.pack("<I", image.add(turned))
    tab.add(n + "_ITEM_AT", places)
    # ---- the grids, each at the start of a bank
    out[f"{n}_RAY"], out[f"{n}_WALK"] = image.add(ray, 65536) + 0xC00000, image.add(walk, 65536) + 0xC00000
    tab.add(n + "_ROOMS", z.world.coarse_rooms())
    # ---- the ways between rooms
    k = len(z.rooms)
    shut = [i for i, d in enumerate(z.doors) if d["flags"] & level.HIDDEN]
    tab.add(n + "_WAYS", b"".join(bytes(int(v) for v in row) + bytes(16 - k) for row in z.world.ways(k, shut, z.drops)))
    rows = b""
    for (a, b, axis, x, zz, half, m) in z.world.portals:
        reach = 64
        near, far = ((x - reach, zz), (x + reach, zz)) if axis == "x" else ((x, zz - reach), (x, zz + reach))
        rows += struct.pack("<8H", near[0] << 5, near[1] << 5, far[0] << 5, far[1] << 5, a, axis == "z", 0, 0)
    tab.add(n + "_PORTALS", rows)
    rows = b"".join(struct.pack("<8H", kind, x << 5, zz << 5, round(yaw * 65536 / 360) & 0xFFFF, skills, when, 0, 0) for kind, x, zz, yaw, skills, when in z.actors)
    tab.add(n + "_ACTORS", rows)
    tab.add(n + "_ITEMS", b"".join(struct.pack("<4H", kind, x << 5, zz << 5, round(z.world.floor[zz // 8, x // 8]) & 0xFFFF) for kind, x, zz in z.items))
    out.update({f"{n}_NROOMS": k, f"{n}_NDOORS": len(z.doors), f"{n}_NACTORS": len(z.actors), f"{n}_NITEMS": len(z.items),
                f"{n}_START_X": z.start[0] << 5, f"{n}_START_Z": z.start[1] << 5, f"{n}_START_YAW": round(z.start[2] * 65536 / 360),
                f"{n}_SWITCH_X": (z.switch or (0, 0))[0] << 5, f"{n}_SWITCH_Z": (z.switch or (0, 0))[1] << 5})
    at = lambda name: tab.at[f"{n}_{name}"]
    out[f"{n}_ZONE"] = struct.pack(
        "<18H6I2H", *(at(k) for k in ("VIS", "VISAT", "DOORS", "ROOMS", "WAYS", "PORTALS", "ACTORS", "ITEMS", "PALS", "FX")),
        len(z.doors), len(z.actors), len(z.items), z.start[0] << 5, z.start[1] << 5, round(z.start[2] * 65536 / 360),
        *(v << 5 for v in (z.switch or (0, 0))), out[f"{n}_SETUP"], out[f"{n}_RAY"], out[f"{n}_WALK"], off["switch_on"], off["logo"], out[f"{n}_FOG"], at("DOOR_AT"), at("ITEM_AT"))
    if not z.world.flags[z.start[1] // 8, z.start[0] // 8] & 1 == 0:
        raise ValueError("the start is in a wall")
    w = np.frombuffer(walk, np.uint8).reshape(256, 256)
    stuck = [(kind, x, zz) for kind, x, zz, *_ in z.actors + z.items if not w[zz // 8, x // 8]]
    if stuck:
        raise ValueError(f"{z.name}: in a wall: {stuck}")
    return out


def build(dest):
    global CACHE
    CACHE = dest / "cache"
    CACHE.mkdir(parents=True, exist_ok=True)
    image, tab, eq = dl.Image(), Tables(), {}
    packed, colours, cells = iwf_frame.draw(art.ICONS, BAR)
    eq["FRAME"] = image.add(packed)                          # first: it may not cross a bank
    sheet_tex, at = sheet()
    classes = {}
    # ---- the models, once: their materials have the same slots in both zones
    slots = dict(stoker=ENEMY, riveter=ENEMY2, warden=ENEMY, warden2=ENEMY2, tacker=GUN_T, breaker=GUN_B, items=level.WORLD_SLOTS.index("items"),
                 barrel=level.WORLD_SLOTS.index("barrel"))
    model = {name: poses(image, m, slots.__getitem__) for name, m in art.MODELS.items()}
    print("models: " + ", ".join(f"{k} {max(v for n, v in m.items() if n[0] == '#')}" for k, m in model.items()))
    walkers = ["walk0", "walk1", "walk2", "walk3", "wind", "attack", "pain", "die0", "die1", "die2", "dead"]
    for name in ("stoker", "riveter"):
        near, far = model[name], model[name + "_far"]
        tab.add("POSE_" + name.upper(), struct.pack("<11I", *(near[p] for p in walkers)) + struct.pack("<11I", *(far.get(p, near[p]) for p in walkers)))
    order = [f"idle{i}" for i in range(8)] + [f"rage{i}" for i in range(8)] + ["charge", "fire", "pain", "die0", "die1", "die2", "die3", "rage_charge", "rage_fire"]
    tab.add("POSE_WARDEN", struct.pack(f"<{len(order)}I", *(model["warden"][p] for p in order)))
    tab.add("POSE_ITEMS", struct.pack("<6I", *(model[k]["idle"] for k in ("health", "health_big", "tacks", "charges", "key", "breaker_item"))))
    tab.add("POSE_TACKER", struct.pack("<6I", *(model["tacker"][k] for k in ("idle", "fire0", "fire1", "idle", "idle", "idle"))))
    tab.add("POSE_BREAKER", struct.pack("<6I", *(model["breaker"][k] for k in ("idle", "fire0", "fire1", "load0", "load1", "load2"))))
    for g in ("tacker", "breaker"):
        x, y, z = art.POINTS[g]["muzzle"]
        eq.update({f"MUZZLE_{g.upper()}_{a}": round(v * 256 / GUN_SCALE) & 0xFFFF for a, v in zip("XYZ", (x, y, z))})
    eq.update(FLASH_DOWN_TACKER=330, FLASH_DOWN_BREAKER=600)   # the flash's foot under the muzzle, units x 256
    # ---- sprites: records and lists
    # ...in three sizes, so that none stands wider on the screen than MOST pixels to each side of its
    # middle: the whole one from FX_NEAR on, half of it from half that distance, else a quarter
    rows, near = [b"", b"", b""], []
    for k in FX:
        half, high = FX_SIZE[k]
        view = k.startswith("flash")
        t = art.TEXTURES[k][0].shape
        for i in range(3):
            n = GUN_SCALE if view else 1 << i
            rows[i] += struct.pack("<I", image.add(dl.sprite((0, 0, 0), max(1, round(half / n)), max(1, round(high / n)), (t[1], t[0]))))
        near.append(0 if view else round(140 * half / art.MOST.get(k, 36) * 16))
    tab.add("FX_REC", b"".join(rows))
    tab.add("FX_NEAR", struct.pack(f"<{len(FX)}H", *near))
    tab.add("FX_DOWN", struct.pack(f"<{len(FX)}H", *(FX_SIZE[k][1] // 2 for k in FX)))
    # ---- text
    texts = []
    for name in STRINGS:
        s, t, w = at[name]
        eq["T_" + name] = len(texts)
        texts.append(text_list(image, SHEET, s, t, w))
    eq["T_DIGIT"] = len(texts)
    for d in range(10):
        s, t, w = at[f"D{d}"]
        texts.append(text_list(image, SHEET, s, t, w))
    eq["T_LOGO"] = len(texts)
    texts.append(text_list(image, FX0, 0, 0, 256, 128, 0.62))
    tab.add("TEXTS", struct.pack(f"<{len(texts)}I", *texts))
    eq["DARK"] = image.add(dl.fog(-500, 620))                 # behind text: the whole room dim
    eq["IDENT"] = image.add(dl.yaw_matrix(0, (0, 0, 0)))
    s, t, w = at["MARK"]
    eq["MARK"] = text_list(image, SHEET, s, t, w)
    eq["MARK_AT"] = image.add(dl.matrix((256, 0, 0, 0, 256, 0, 0, 0, 256), (0, round((4.5 - MARK_DOWN) * FAR_Z / 140 / EYE_SCALE * 256), round(FAR_Z / EYE_SCALE * 256))))
    eq["MARK_FALL"] = round(512 * MARK_DOWN / 140)            # how far a shot's line goes down in a step of 16 units
    eq["GUN_SIZE"] = round(16384 / GUN_SCALE)
    eq["VIEW0"] = image.add(dl.view_matrix(0, 0, (0, 0, 0)))
    eq["TEXT_Z"] = round(FAR_Z / EYE_SCALE * 256)
    eq["PX"] = round(FAR_Z / EYE_SCALE / 140 * 256 * 16)      # a pixel at the text's distance, units x 4,096
    # ---- sines for the machines, 256 to a turn and a quarter more for the cosine: whole as 1.15, and a
    # quarter of the size as 2.14
    tab.add("SIN15", struct.pack("<320h", *(round(32767 * math.sin(math.tau * i / 256)) for i in range(320))))
    tab.add("SINQ", struct.pack("<320h", *(round(4096 * math.sin(math.tau * i / 256)) for i in range(320))))
    # ---- the Warden's round, 256 places: x and z off the middle of its floor, how high it hovers
    turn = [2 * math.pi * i / 256 for i in range(256)]
    tab.add("ROUND", b"".join(struct.pack("<3h", *(round(v * 32) for v in (84 * math.sin(2 * a), 92 * math.sin(3 * a + 0.6), 58 + 7 * math.sin(8 * a)))) + bytes(2) for a in turn))
    # ---- the zones
    for z in (level.foundry(), level.crucible()):
        print(z.name)
        eq.update(zone_data(z, image, tab, packed, colours, sheet_tex, classes))
    tab.add("ZONES", eq.pop("FOUNDRY_ZONE") + eq.pop("CRUCIBLE_ZONE"))
    tab.add("CLASSES", fpw.class_table(classes))
    print(f"{len(classes)} classes")
    # ---- atan(a / b) for a, b in 0..63, in 1 / 65,536 of a turn: the first quadrant
    tab.add("ATAN", b"".join(struct.pack("<H", round(math.atan2(a, b) * 65536 / math.tau) if a or b else 0) for a in range(64) for b in range(64)))
    for name, v in cells.items():
        tab.add("CELL_" + name, struct.pack(f"<{len(v)}H", *v))
    eq.update({f"FX_{k.upper()}": i for i, k in enumerate(FX)}, FX_COUNT=len(FX))
    eq.update(MAT_SWITCH=level.WORLD_SLOTS.index("switch"), MAT_FX=FX0, FX_SLOTS=FX_SLOTS)
    (dest / "iwf.bin").write_bytes(image.b)
    (dest / "iwf_tab.bin").write_bytes(tab.b)
    inc = [f"SFV_COCKPIT = {BAR}"] + [f"IW_{k} = {v}" for k, v in eq.items()] + [f"TB_{k} = iwf_tab + {v}" for k, v in tab.at.items()]
    (dest / "iwf.inc").write_text("\n".join(inc) + "\n")
    print(f"chip data {len(image.b)} B, tables {len(tab.b)} B")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
