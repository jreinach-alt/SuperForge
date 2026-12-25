"""iwf_standin.py - plain boxes for whatever iwf_art.py does not have (game/ironworks)."""
import math

import numpy as np

import gen_ironworks_tour

rng = np.random.default_rng(5)


def _tex(base, w=128, h=128, grid=32):
    y, x = np.mgrid[:h, :w]
    k = np.where((x % grid < 2) | (y % grid < 2), 0.5, 1.0) + rng.normal(0, 0.05, (h, w))
    return np.clip(np.array(base)[None, None] * k[:, :, None], 0, 255)


def _disc(colours, size=64, ragged=0.0):
    y, x = np.mgrid[:size, :size] + 0.5
    a = np.arctan2(y - size / 2, x - size / 2)
    r = np.hypot(x - size / 2, y - size / 2) / (size / 2) * (1 + ragged * np.sin(a * 7) + ragged * np.sin(a * 11 + 1))
    out = np.zeros((size, size, 3))
    for k, c in enumerate(colours):
        out[r < 1 - k / len(colours)] = c
    return out, r < 1


def _textures():
    t = gen_ironworks_tour.textures()
    out = dict(floor_plate=t[0], wall_brick=t[1], wall_panel=t[2], wall_plate=t[3], hazard=t[4], ceiling=t[5], floor_grate=t[6],
               crate=t[7], lamp=t[9], wall_rib=t[28], concrete=t[29], girder=t[31])
    y, x = np.mgrid[:128, :128]
    s = 0.9 + 0.25 * np.sin(y * 0.39 + np.sin(x * 0.196) * 3)
    out["slime"] = np.clip(np.array((70, 190, 40)) * s[:, :, None], 0, 255)
    d = t[3].copy() * 0.8
    d[60:68] = (20, 16, 12)
    d[:, 60:68] = d[:, 60:68] * 0.4
    out["door"] = d
    k = d.copy()
    k[40:90, 40:88] = (214, 160, 50)
    k[52:76, 58:70] = (30, 20, 10)
    out["door_key"] = k
    g = t[4].copy()
    g[20:108, 14:114] = g[20:108, 14:114] * 0.3 + 60
    out["gate"] = g
    for name, c in (("switch_off", (200, 40, 20)), ("switch_on", (60, 220, 90))):
        w = _tex((90, 90, 84), 64, 64)
        w[20:44, 20:44] = c
        out[name] = w
    out["sign_exit"] = t[12]
    b = t[1].copy()
    b[56:72, 56:72] *= 1.6
    out["secret"] = b
    out["barrel"] = _tex((150, 60, 30), 64, 64, 16)
    out["items"] = _tex((200, 190, 160))
    out["items"][64:] = np.array((220, 160, 50))
    out["stoker"] = _tex((150, 60, 34))
    out["stoker"][40:80, 40:88] = (255, 150, 30)
    out["riveter"] = _tex((150, 176, 156))
    out["riveter"][:24, 40:88] = (60, 230, 240)
    out["warden"] = _tex((170, 40, 26))
    out["warden"][44:84, 44:84] = (255, 200, 60)
    out["warden2"] = _tex((220, 90, 20))
    out["tacker"] = _tex((110, 120, 124))
    out["breaker"] = _tex((190, 140, 60))
    hot = [(150, 60, 10), (255, 130, 20), (255, 220, 90), (255, 255, 230)]
    out["flash_t"], out["flash_b"] = _disc(hot, 64, 0.2), _disc(hot, 64, 0.3)
    for i in range(3):
        out[f"spark{i}"] = _disc(hot[i:], 64, 0.3)
    for i in range(2):
        out[f"oil{i}"] = _disc([(30, 24, 20), (90, 60, 30)], 64, 0.3)
    out["bolt"] = _disc([(20, 120, 160), (120, 240, 255), (255, 255, 255)])
    out["orb"] = _disc([(179, 23, 3), (255, 64, 4), (255, 168, 9), (255, 255, 212)])
    for i in range(4):
        out[f"burst{i}"] = _disc(hot[:4 - i], 64, 0.15 + 0.05 * i)
    logo = np.zeros((128, 256, 3))
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("L", (256, 128))
    ImageDraw.Draw(im).text((128, 60), "IRONWORKS", font=ImageFont.load_default(size=44), fill=255, anchor="mm")
    m = np.asarray(im) > 90
    logo[:] = (240, 170, 70)
    out["logo"] = (logo, m)
    return out


TEXTURES = _textures()


def box(tex, x0, y0, z0, x1, y1, z1, faces="fblrtd"):
    """x right, y up, z forward; f = the face towards +z."""
    P = lambda x, y, z: (x, y, z)
    q = dict(f=([P(x1, y1, z1), P(x0, y1, z1), P(x0, y0, z1), P(x1, y0, z1)], 200),
             b=([P(x0, y1, z0), P(x1, y1, z0), P(x1, y0, z0), P(x0, y0, z0)], 200),
             r=([P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1), P(x1, y0, z0)], 160),
             l=([P(x0, y1, z1), P(x0, y1, z0), P(x0, y0, z0), P(x0, y0, z1)], 160),
             t=([P(x0, y1, z1), P(x1, y1, z1), P(x1, y1, z0), P(x0, y1, z0)], 240),
             d=([P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)], 90))
    st = [(8, 8), (120, 8), (120, 120), (8, 120)]
    return [(tex, [(*p, *c, q[k][1]) for p, c in zip(q[k][0], st)]) for k in faces]


def _man(tex, w, h, phase, arms, far):
    s = lambda v: v * 4
    k = round(7 * math.sin(phase)) if phase is not None else 0
    out = box(tex, s(-w / 2), s(h * 0.36), s(-8), s(w / 2), s(h * 0.82), s(8))
    out += box(tex, s(-7), s(h * 0.82), s(-6), s(7), s(h), s(8), "fblrt")
    if far:
        return out[:9]
    for side, z in ((-1, k), (1, -k)):
        out += box(tex, s(side * w / 4 - 4), 0, s(z - 4), s(side * w / 4 + 4), s(h * 0.36), s(z + 4), "fblr")
        out += box(tex, s(side * w / 2 - 4), s(h * 0.45), s(-4 if not arms else 0), s(side * w / 2 + 4), s(h * 0.75), s(4 if not arms else 26), "fblrt")
    return out


def _models():
    m = {}
    for name, w, h in (("stoker", 34, 62), ("riveter", 22, 74)):
        for far in (0, 1):
            p = {f"walk{i}": _man(name, w, h, i * math.pi / 2, False, far) for i in range(4)}
            p["wind"] = _man(name, w, h, None, True, far)
            p["attack"] = _man(name, w, h - 3, None, True, far)
            p["pain"] = _man(name, w, h - 8, None, False, far)
            if not far:
                for i, k in enumerate((0.75, 0.5, 0.3)):
                    p[f"die{i}"] = _man(name, w, h * k, None, False, False)
                p["dead"] = box(name, -80, 0, -110, 80, 40, 110, "fblrt")
            m[name + ("_far" if far else "")] = p
    ward = lambda k, d, t="warden": box(t, -120, -70 + k, -60, 120, 130 + k, 60) + box(t, -50, 130 + k, -50, 50, 200 + k, 60) \
        + box(t, -180, -10 + k, d, -125, 80 + k, d + 100) + box(t, 125, -10 + k, d, 180, 80 + k, d + 100)
    w = {f"idle{i}": ward(round(10 * math.sin(i * math.pi / 4)), -40) for i in range(8)}
    w.update({f"rage{i}": ward(round(16 * math.sin(i * math.pi / 4)), 0, "warden2") for i in range(8)})
    w.update(charge=ward(0, 20), fire=ward(0, 60), pain=ward(-16, -60), rage_charge=ward(0, 20), rage_fire=ward(0, 60))
    w.update({f"die{i}": ward(-30 * i, -60, "warden2") for i in range(4)})
    m["warden"] = w
    gun = lambda t, x, y, z, k: box(t, x - 18, y - 26, z, x + 18, y + 10, z + 90 - k, "fblrt") + box(t, x - 26, y - 90, z - 20, x + 26, y - 20, z + 30, "blrt")
    m["tacker"] = {n: gun("tacker", 52, -58, 160 - k, 0) for n, k in (("idle", 0), ("fire0", 14), ("fire1", 6))}
    m["breaker"] = {n: gun("breaker", 44, -62 + d, 160 - k, 0) for n, k, d in
                    (("idle", 0, 0), ("fire0", 24, 6), ("fire1", 12, 2), ("load0", 6, -14), ("load1", 6, -26), ("load2", 2, -10))}
    for n, (w, h) in dict(health=(16, 18), health_big=(26, 26), tacks=(20, 14), charges=(20, 18), key=(18, 26), breaker_item=(44, 14)).items():
        m[n] = {"idle": box("items", -w * 2, 8, -28, w * 2, h * 4, 28)}
    m["barrel"] = {"idle": box("barrel", -56, 0, -56, 56, 160, 56, "fblrt")}
    return m


MODELS = _models()
POINTS = {"tacker": {"muzzle": (52, -62, 252)}, "breaker": {"muzzle": (44, -66, 256)},
          "riveter": {"muzzle": (40, 180, 100)}, "warden": {"muzzle": (0, 20, 160)}}


def _icon(rows, c):
    return np.array([[c if ch == "#" else 0 for ch in r] for r in rows])


ICONS = {
    "health": _icon(["........", "..###...", "..###...", "#######.", "#######.", "#######.", "..###...", "..###..."], 28),
    "tacks": _icon(["........", ".#.#.#..", ".#.#.#..", ".#.#.#..", ".#.#.#..", ".#.#.#..", "#######.", "........"], 20),
    "charges": _icon(["........", "..###...", ".#####..", ".#####..", ".#####..", ".#####..", ".#####..", "........"], 25),
    "key": _icon(["........", ".###....", "##.##...", ".###....", "..#.....", "..###...", "..#.....", "..##...."], 26),
    "secret": _icon(["..##....", ".#..#...", "....#...", "...#....", "...#....", "........", "...#....", "........"], 26),
}
