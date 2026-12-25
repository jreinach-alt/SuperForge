"""iwf_level.py - the two zones of game/ironworks_fps: rooms, openings, props, who stands where.

World units, y up, x east, z north; edges on multiples of 8. tools/sffx/fpw.py makes the grids
from the same calls that make the triangles, so what is seen is what stops a body.
"""
import math

from sffx import dl, fpw

STOKER, RIVETER, WARDEN = 0, 1, 2
HEALTH, HEALTH_BIG, TACKS, CHARGES, KEY, BREAKER = range(6)
EASY, NORMAL, HARD = 1, 2, 4
ALL, FROM_NORMAL = 7, 6
AUTO, NEEDS_KEY, SWITCHED, HIDDEN, STAYS, ONE_WAY = 1, 2, 4, 8, 16, 32      # a door's flags (doors.asm)

SIDES = {"n": (0, 1), "e": (1, 0), "s": (0, -1), "w": (-1, 0)}


class Room:
    """x0..x1, z0..z1. Triangles go into pieces, each drawn or left out as one: a box is a piece,
    and so is every rectangle of a floor or a wall."""

    def __init__(self, zone, name, rect, floor, top, wall="wall_brick", ground="floor_plate", roof="ceiling", ambient=52, lamps=()):
        self.zone, self.name, self.rect = zone, name, rect
        self.floor, self.top = floor, top
        self.wall, self.ground, self.roof = wall, ground, roof
        self.ambient, self.lamps = ambient, list(lamps)
        self.holes = {k: [] for k in SIDES}
        self.meshes, self.bare, self.todo = {}, False, []
        self.n = len(zone.regions)
        zone.regions.append(self)
        zone.world.carve(*rect, floor, top, self.n)

    # ---- light -------------------------------------------------------------------------
    def light(self, p, face=1.0, glow=None):
        if glow is not None:
            return glow
        v = self.ambient
        for (x, y, z, power, reach) in self.lamps:
            d2 = (p[0] - x) ** 2 + (p[1] - y) ** 2 + (p[2] - z) ** 2
            v += power / (1 + d2 / reach ** 2)
        return max(20, min(250, v * face))

    # ---- triangles ---------------------------------------------------------------------
    def quad(self, group, corner, u, v, tex, cells=(1, 1), glow=None, fit=False, st0=(0, 0)):
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        k = math.hypot(*n)
        face = {0: 0.94, 1: 1.0, 2: 0.8}[max(range(3), key=lambda i: abs(n[i]))]    # corners read as corners
        if n[1] / k < -0.5:
            face = 0.78
        size = (128, 128) if fit else (math.dist(u, (0, 0, 0)), math.dist(v, (0, 0, 0)))
        if fit and fit is not True:
            size = fit
        self.todo.append((group, corner, u, v, size, self.zone.slot(tex), face, glow, cells, (0, 0) if fit else (st0[0] % 128, st0[1] % 128)))

    def bake(self):
        """The triangles, once every lamp is known."""
        for group, corner, u, v, size, slot, face, glow, (nu, nv), st0 in self.todo:
            for i in range(nu):
                for j in range(nv):
                    c = [corner[k] + u[k] * i / nu + v[k] * j / nv for k in range(3)]
                    s = (st0[0] + size[0] * i / nu, st0[1] + size[1] * j / nv)
                    if nu * nv > 1:
                        s = (s[0] % 128, s[1] % 128)
                    name = group if group.startswith("box") else (group, len(self.meshes))
                    self.meshes.setdefault(name, dl.Mesh()).quad(c, [w / nu for w in u], [w / nv for w in v], (size[0] / nu, size[1] / nv), slot,
                                                                 lambda p: self.light(p, face, glow), (1, 1), s)

    def side(self, group, side, at, a0, a1, y0, y1, tex, cells=(1, 1), glow=None, fit=False):
        """A wall that faces into the room: side n is at z = at and looks south. a0 < a1 along the wall."""
        w, h = a1 - a0, y1 - y0
        c, u = {"n": ((a0, y1, at), (w, 0, 0)), "s": ((a1, y1, at), (-w, 0, 0)),
                "e": ((at, y1, a1), (0, 0, -w)), "w": ((at, y1, a0), (0, 0, w))}[side]
        s = {"n": a0, "s": -a1, "e": -a1, "w": a0}[side]
        self.quad(group, c, u, (0, -h, 0), tex, cells, glow, fit, (s, -y1) if not fit else (0, 0))

    def level(self, group, x0, z0, x1, z1, y, tex, cells=(1, 1), up=True, glow=None, fit=False):
        if up:
            self.quad(group, (x0, y, z1), (x1 - x0, 0, 0), (0, 0, z0 - z1), tex, cells, glow, fit, (x0, -z1))
        else:
            self.quad(group, (x0, y, z0), (x1 - x0, 0, 0), (0, 0, z1 - z0), tex, cells, glow, fit, (x0, z0))

    # ---- pieces -------------------------------------------------------------------------
    def box(self, x0, z0, x1, z1, y0, y1, tex, group=None, sides="nesw", cap=True, solid=True, fit=False, capped=None, glow=None):
        """A block: its sides look outwards, and a body cannot enter it."""
        g = group or f"box{x0},{z0}"
        for s in sides:                                 # the side that looks north faces like a south wall
            face = {"n": "s", "s": "n", "e": "w", "w": "e"}[s]
            at, a, b = {"n": (z1, x0, x1), "s": (z0, x0, x1), "e": (x1, z0, z1), "w": (x0, z0, z1)}[s]
            self.side(g, face, at, a, b, y0, y1, tex, fit=fit, glow=glow)
        if cap:
            self.level(g, x0, z0, x1, z1, y1, capped or tex, fit=fit)
        if solid:
            self.zone.world.raise_(x0, z0, x1, z1, y1)

    def pit(self, x0, z0, x1, z1, depth, tex="slime", rim="wall_plate", hurt=True, cells=(1, 1)):
        y = self.floor - depth
        g = f"pit{x0},{z0}"
        self.level(g, x0, z0, x1, z1, y, tex, cells, glow=235 if hurt else None)
        for s, at, a, b in (("n", z1, x0, x1), ("s", z0, x0, x1), ("e", x1, z0, z1), ("w", x0, z0, z1)):
            self.side(g, s, at, a, b, y, self.floor, rim)
        self.zone.world.raise_(x0, z0, x1, z1, y, fpw.HURT if hurt else 0)

    def ground_plan(self, *patches):
        """The floor as given rectangles (x0, z0, x1, z1, cells) in place of one."""
        self.bare = True
        for x0, z0, x1, z1, cells in patches:
            self.level("floor", x0, z0, x1, z1, self.floor, self.ground, cells)

    def lamp(self, side, a, y, w=24, h=48, power=185, reach=160):
        x0, z0, x1, z1 = self.rect
        at = {"n": z1 - 1, "s": z0 + 1, "e": x1 - 1, "w": x0 + 1}[side]
        self.side("lamps", side, at, a - w // 2, a + w // 2, y, y + h, "lamp", glow=255, fit=True)
        d = SIDES[side]
        self.lamps.append((a if d[0] == 0 else at - d[0] * 40, y + h / 2, a if d[1] == 0 else at - d[1] * 40, power, reach))

    def hang(self, x, z, w=64, d=32, power=190, reach=200):
        """A lamp in the ceiling."""
        self.level("lamps", x - w // 2, z - d // 2, x + w // 2, z + d // 2, self.top - 2, "lamp", up=False, glow=255, fit=True)
        self.lamps.append((x, self.top - 50, z, power, reach))

    def finish(self):
        x0, z0, x1, z1 = self.rect
        if not self.bare:
            self.level("floor", x0, z0, x1, z1, self.floor, self.ground, (max(1, (x1 - x0) // 200), max(1, (z1 - z0) // 200)))
        self.level("roof", x0, z0, x1, z1, self.top, self.roof, (max(1, (x1 - x0) // 300), max(1, (z1 - z0) // 300)), up=False)
        for s, at, a, b in (("n", z1, x0, x1), ("s", z0, x0, x1), ("e", x1, z0, z1), ("w", x0, z0, z1)):
            for h0, h1, lo, hi in sorted(self.holes[s]):
                if h0 > a:
                    self.side("wall_" + s, s, at, a, h0, self.floor, self.top, self.wall, (max(1, (h0 - a) // 220), 1))
                if hi < self.top:
                    self.side("wall_" + s, s, at, h0, h1, hi, self.top, "wall_panel")
                if lo > self.floor:
                    self.side("wall_" + s, s, at, h0, h1, self.floor, lo, self.wall)
                a = h1
            if a < b:
                self.side("wall_" + s, s, at, a, b, self.floor, self.top, self.wall, (max(1, (b - a) // 220), 1))
        self.bake()


class Passage:
    """The way through a wall, from g0 to g1 along the axis; its halves belong to the two rooms."""

    def __init__(self, zone, axis, g0, g1, c0, c1, floor, top, rooms):
        self.zone, self.meshes, self.n = zone, {}, len(zone.regions)
        self.name = f"way {axis} {g0}"
        zone.regions.append(self)
        for lo, hi, room in ((g0, (g0 + g1) // 2, rooms[0]), ((g0 + g1) // 2, g1, rooms[1])):
            zone.world.carve(*((lo, c0, hi, c1) if axis == "x" else (c0, lo, c1, hi)), floor, top, room)
        self.rect = (g0, c0, g1, c1) if axis == "x" else (c0, g0, c1, g1)
        self.axis, self.floor, self.top = axis, floor, top

    def finish(self):
        x0, z0, x1, z1 = self.rect
        r = Room.__new__(Room)
        r.zone, r.meshes, r.ambient, r.lamps, r.todo = self.zone, self.meshes, 84, [], []
        r.level("all", x0, z0, x1, z1, self.floor, "floor_grate")
        r.level("all", x0, z0, x1, z1, self.top, "girder", up=False)
        for s, at, a, b in ((("n", z1, x0, x1), ("s", z0, x0, x1)) if self.axis == "x" else (("e", x1, z0, z1), ("w", x0, z0, z1))):
            r.side("all", s, at, a, b, self.floor, self.top, "wall_plate")
        r.bake()


class Zone:
    def __init__(self, name, slots):
        self.name, self.world, self.regions, self.slots = name, fpw.World(), [], slots
        self.doors, self.actors, self.items, self.barrels = [], [], [], []
        self.fog, self.drops = (520, 1500), []
        self.start = None
        self.switch = None

    def slot(self, tex):
        return self.slots.index(tex)

    def room(self, *a, **k):
        r = Room(self, *a, **k)
        self.rooms = [x for x in self.regions if isinstance(x, Room)]
        return r

    def join(self, a, b, axis, c0, c1, floor=0, high=128, door=None, drop=False):
        """An opening from room a to room b, which lies further along the axis. All rooms come
        first. door: (texture, flags); it stands in the middle and rises. drop: from b down to a
        only (no way for a machine to go up)."""
        if drop:
            self.drops.append(len(self.world.portals))
        k = 0 if axis == "x" else 1
        g0, g1 = a.rect[2 + k], b.rect[k]
        mid = (g0 + g1) // 2
        m = None
        a.holes["e" if axis == "x" else "n"].append((c0, c1, floor, floor + high))
        b.holes["w" if axis == "x" else "s"].append((c0, c1, floor, floor + high))
        if door:
            m = len(self.doors)
            self.doors.append(dict(axis=axis, at=mid, c=(c0 + c1) // 2, wide=c1 - c0, floor=floor, high=high, tex=door[0], flags=door[1]))
        Passage(self, axis, g0, g1, c0, c1, floor, floor + high, (a.n, b.n))
        if door:
            cells = (mid - 8, c0, mid + 8, c1) if axis == "x" else (c0, mid - 8, c1, mid + 8)
            at = self.world._at(*cells)
            self.world.flags[at] = fpw.DOOR
            self.world.mover[at] = m
        c = (c0 + c1) // 2
        self.world.portals.append((a.n, b.n, axis, mid if axis == "x" else c, c if axis == "x" else mid, (c1 - c0) // 2, m))
        return m

    def actor(self, kind, x, z, yaw, skills=ALL, when=0):
        """yaw in degrees, 0 north, 90 east. when: 0 there from the start, 1 once the key is taken."""
        self.actors.append((kind, x, z, yaw, skills, when))

    def item(self, kind, x, z):
        self.items.append((kind, x, z))


WORLD_SLOTS = ["floor_plate", "wall_brick", "wall_panel", "wall_plate", "hazard", "ceiling", "floor_grate", "crate", "lamp",
               "wall_rib", "concrete", "slime", "girder", "door", "door_key", "gate", "switch", "secret", "sign_exit", "barrel", "items"]


def foundry():
    """Zone 1. IN -> corridor -> HALL (the brass door, shut) -> SUMP -> ramp -> GALLERY (the key), and
    down over its balcony into the HALL again -> PRESS ROOM -> CONTROL (the switch) -> the gate -> the lift."""
    z = Zone("foundry", WORLD_SLOTS)
    R = z.room
    intake = R("intake", (128, 128, 448, 448), 0, 160, "wall_brick", ambient=43)
    bend = R("bend", (512, 192, 1024, 384), 0, 144, "wall_rib", "floor_grate", ambient=32)
    hall = R("hall", (704, 448, 1280, 1024), 0, 240, "wall_brick", ambient=35)
    sump = R("sump", (1344, 512, 1856, 960), 0, 176, "concrete", "floor_grate", ambient=39)
    ramp = R("ramp", (1536, 1024, 1728, 1552), 0, 240, "wall_rib", "floor_plate", ambient=39)
    gallery = R("gallery", (1056, 1088, 1472, 1552), 96, 240, "wall_plate", "floor_grate", ambient=39)
    press = R("press", (576, 1088, 992, 1536), 0, 208, "wall_panel", "floor_plate", ambient=35)
    control = R("control", (256, 1280, 512, 1536), 0, 144, "wall_plate", "floor_grate", ambient=48)
    lift = R("lift", (224, 960, 512, 1216), 0, 176, "wall_rib", "floor_plate", ambient=39)
    secret = R("secret", (1536, 320, 1696, 448), 0, 112, "wall_brick", ambient=58)

    # ---- the ways -------------------------------------------------------------------------
    z.join(intake, bend, "x", 224, 352, door=("door", AUTO))
    z.join(bend, hall, "z", 832, 960)
    z.join(hall, sump, "x", 576, 704, door=("door", AUTO))
    z.join(sump, ramp, "z", 1568, 1696, door=("door", AUTO))
    z.join(gallery, ramp, "x", 1440, 1552, floor=96, high=120)
    z.join(hall, gallery, "z", 1104, 1264, floor=96, high=120, drop=True)
    z.join(hall, press, "z", 768, 896, door=("door_key", NEEDS_KEY))
    z.join(control, press, "x", 1352, 1464, door=("door", AUTO))
    z.join(lift, press, "x", 1096, 1208, door=("gate", SWITCHED | STAYS))
    z.join(secret, sump, "z", 1576, 1656, high=96, door=("secret", HIDDEN | STAYS))

    # ---- intake ---------------------------------------------------------------------------
    intake.lamp("n", 288, 80)
    intake.lamp("s", 200, 80)
    intake.box(136, 368, 200, 440, 0, 64, "crate")
    intake.box(136, 136, 184, 184, 0, 48, "crate")
    intake.side("sign", "e", 447, 160, 216, 56, 112, "sign_exit", glow=230, fit=True)
    # ---- bend ------------------------------------------------------------------------------
    bend.hang(640, 288)
    bend.hang(896, 288)
    bend.box(616, 328, 672, 384, 0, 56, "crate")
    bend.box(744, 192, 792, 240, 0, 144, "girder", cap=False)
    # ---- hall ------------------------------------------------------------------------------
    hall.lamp("w", 600, 96, 32, 64)
    hall.lamp("e", 880, 96, 32, 64)
    hall.lamp("n", 960, 96, 32, 64, 170, 170)
    hall.box(928, 672, 1056, 800, 0, 176, "wall_plate", cap=False, capped="girder")
    for s, at, a in (("n", 671, 960), ("s", 801, 960), ("e", 927, 704), ("w", 1057, 704)):
        hall.side("furnace", s, at, a, a + 64, 16, 80, "lamp", glow=255, fit=True)
    hall.lamps += [(992, 50, 610, 170, 150), (992, 50, 862, 170, 150), (866, 50, 736, 170, 150), (1118, 50, 736, 170, 150)]
    for x, zz in ((792, 536), (1144, 536), (1144, 888)):
        hall.box(x, zz, x + 48, zz + 48, 0, 240, "girder", cap=False)
    hall.box(712, 888, 776, 952, 0, 56, "crate")
    hall.box(1208, 456, 1272, 520, 0, 64, "crate")
    # ---- sump ------------------------------------------------------------------------------
    sump.ground_plan((1344, 512, 1856, 704, (3, 1)), (1344, 704, 1440, 896, (1, 1)), (1568, 704, 1696, 896, (1, 1)),
                     (1792, 704, 1856, 896, (1, 1)), (1344, 896, 1856, 960, (3, 1)))
    sump.pit(1440, 704, 1568, 896, 16)
    sump.pit(1696, 704, 1792, 896, 16)
    sump.lamps += [(1504, 10, 800, 90, 120), (1744, 10, 800, 90, 120)]
    sump.lamp("e", 608, 72)
    sump.lamp("n", 1456, 72)
    sump.box(1488, 568, 1544, 624, 0, 56, "crate")
    sump.box(1712, 512, 1760, 560, 0, 176, "wall_rib", cap=False)
    # ---- ramp ------------------------------------------------------------------------------
    ramp.bare = True
    ramp.level("floor", 1536, 1024, 1728, 1056, 0, "floor_plate")
    ramp.level("floor", 1536, 1440, 1728, 1552, 96, "floor_plate")
    ramp.quad("floor", (1536, 96, 1440), (192, 0, 0), (0, -96, -384), "hazard", (1, 2))
    z.world.ramp(1536, 1056, 1728, 1440, "z", 0, 96)
    z.world.raise_(1536, 1440, 1728, 1552, 96)
    ramp.lamp("w", 1160, 112)
    ramp.lamp("n", 1632, 144)
    # ---- gallery ------------------------------------------------------------------------------
    gallery.hang(1360, 1480)
    gallery.hang(1160, 1440)
    gallery.lamp("e", 1200, 160)
    gallery.box(1256, 1384, 1320, 1448, 96, 152, "crate")
    gallery.box(1392, 1096, 1464, 1160, 96, 160, "crate")
    gallery.box(1064, 1320, 1112, 1368, 96, 240, "girder", cap=False)
    gallery.box(1080, 1472, 1144, 1536, 96, 104, "hazard")
    # ---- press ------------------------------------------------------------------------------
    press.hang(784, 1360)
    press.lamp("n", 640, 96)
    press.lamp("e", 1180, 96)
    for x in (640, 832):
        press.box(x, 1208, x + 96, 1288, 0, 208, "wall_plate", cap=False)
    press.box(712, 1408, 856, 1456, 0, 40, "hazard", capped="floor_grate")
    press.box(920, 1464, 984, 1528, 0, 64, "crate")
    # ---- control -----------------------------------------------------------------------------
    control.hang(384, 1408)
    control.side("switch", "w", 257, 1392, 1424, 32, 80, "switch", glow=240, fit=(64, 64))
    z.switch = (256, 1408)
    control.box(256, 1488, 352, 1536, 0, 40, "wall_panel")
    # ---- lift --------------------------------------------------------------------------------
    lift.lamp("w", 1088, 96, 32, 56)
    lift.box(272, 1032, 384, 1144, 0, 8, "hazard", capped="floor_grate")
    z.world.flag(280, 1040, 376, 1136, fpw.EXIT)
    lift.side("sign", "n", 1215, 340, 396, 56, 112, "sign_exit", glow=230, fit=True)
    # ---- secret -------------------------------------------------------------------------------
    secret.lamp("s", 1616, 40)

    z.start = (208, 256, 90)
    A, I = z.actor, z.item
    A(STOKER, 960, 280, 270)
    A(STOKER, 1090, 850, 225)                       # the hall: one from each side of the furnace, a rifle behind it
    A(STOKER, 760, 760, 135)
    A(RIVETER, 1240, 984, 225)
    A(RIVETER, 760, 480, 90, FROM_NORMAL)
    A(STOKER, 1632, 924, 180)                       # the sump: across the bridge and along the edge, a rifle at each end
    A(STOKER, 1390, 800, 180, FROM_NORMAL)
    A(RIVETER, 1816, 620, 270)
    A(RIVETER, 1392, 920, 135, FROM_NORMAL)
    A(STOKER, 1632, 1500, 180)
    A(RIVETER, 1184, 1130, 180)
    A(STOKER, 1400, 1220, 270, FROM_NORMAL)
    A(RIVETER, 1112, 1420, 90, HARD)
    A(STOKER, 1000, 960, 0, ALL, 1)
    A(STOKER, 900, 500, 0, FROM_NORMAL, 1)
    A(STOKER, 620, 1340, 135)
    A(STOKER, 944, 1404, 225, FROM_NORMAL)
    A(RIVETER, 784, 1496, 180)
    A(RIVETER, 610, 1130, 90, FROM_NORMAL)
    A(STOKER, 320, 1450, 90)
    A(RIVETER, 440, 1330, 270, FROM_NORMAL)
    A(RIVETER, 256, 992, 45)
    A(STOKER, 470, 1000, 0, HARD)
    I(TACKS, 400, 176)
    I(HEALTH, 980, 224)
    I(TACKS, 1240, 580)
    I(TACKS, 1080, 490)
    I(HEALTH, 740, 984)
    I(TACKS, 1744, 800)
    I(HEALTH, 1392, 548)
    I(HEALTH, 1816, 920)
    I(HEALTH_BIG, 1590, 370)
    I(CHARGES, 1650, 370)
    I(TACKS, 1688, 1500)
    I(KEY, 1112, 1504)
    I(HEALTH, 1430, 1330)
    I(TACKS, 1296, 1120)
    I(BREAKER, 832, 1140)
    I(CHARGES, 784, 1432)
    I(HEALTH, 610, 1500)
    I(CHARGES, 304, 1330)
    I(HEALTH, 470, 1320)
    I(TACKS, 472, 1176)
    return z


def crucible():
    """Zone 2: a place to breathe, and the Warden's floor."""
    z = Zone("crucible", WORLD_SLOTS)
    ante = z.room("ante", (256, 128, 512, 384), 0, 144, "wall_plate", "floor_grate", ambient=48)
    arena = z.room("arena", (64, 448, 704, 1088), 0, 288, "wall_brick", "floor_plate", ambient=45)
    z.join(ante, arena, "z", 320, 448, door=("gate", AUTO | ONE_WAY))
    ante.hang(384, 256)
    ante.box(264, 312, 312, 376, 0, 48, "crate")
    for x, zz in ((184, 592), (520, 592), (184, 880), (520, 880)):
        arena.box(x, zz, x + 64, zz + 64, 0, 288, "wall_plate", cap=False)
        arena.lamps.append((x + 32, 60, zz + 32, 90, 130))
    arena.box(344, 736, 424, 800, 0, 40, "hazard", capped="floor_grate")
    for s, a in (("n", 200), ("n", 568), ("e", 768), ("w", 768)):
        arena.lamp(s, a, 112, 32, 72, 160, 190)
    z.start = (384, 176, 0)
    z.actor(WARDEN, 384, 960, 180)
    I = z.item
    I(HEALTH_BIG, 304, 200)
    I(TACKS, 464, 200)
    I(CHARGES, 464, 304)
    for k, x, zz in ((TACKS, 96, 480), (CHARGES, 664, 488), (HEALTH, 104, 1048), (CHARGES, 664, 1048), (HEALTH, 384, 1048), (TACKS, 96, 768),
                     (HEALTH, 664, 768)):
        I(k, x, zz)
    return z
