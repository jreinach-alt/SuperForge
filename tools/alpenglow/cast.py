"""cast.py - who plays in the film: the solids, the cars, the lamps, the plane, for every picture.

Positions come from ground.py, so everything stands on what is painted for it. For each picture
this knows what is within the ONE view distance (VIEW), as which mesh: its own, a plainer one,
and in which tone: out of the haze in five steps. Nothing grows, nothing is cut off."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

import color as C
import film
import ground as G
import light as L
import models as M
import scene_ref as S
import sprites as SP
import plane as PL

VIEW = 480                              # px: the end of everything
# On its way out of the haze a thing changes its tone with its distance: next to nothing, the haze's two
# shades, then its own dark on the faces that have no light, on all of them; then its colours and windows.
S.ramp("haze1", [10])
S.ramp("haze2", [9, 9, 9, 10, 10])
S.ramp("haze3", [8, 8, 9, 9, 9])
S.ramp("haze4", [8])
TONES = [(448, "haze1"), (420, "haze2"), (392, "haze3"), (364, "haze4")]        # what shines leaves the dark ones out
S.ramp("deep", [7])
AFLOAT = (440, "haze1"), (385, "haze2"), (325, "deep")                      # against bright water: the dark that is nearest to it
BLACK = (452, "haze1"), (430, "haze2"), (404, "haze4")
DARKLY = (440, "haze1"), (410, "haze2"), (372, "haze4")
SLOW = (440, "haze1"), (394, "haze2"), (344, "haze3")                        # a hill's, a mountain's
# the solids' colours, a little more air in the dark ones than in the first version: golden, dusk, night
for _t, _c in ((0, {1: (40, 32, 72), 7: (90, 78, 112), 8: (124, 90, 114)}), (1, {7: (54, 42, 94), 8: (80, 58, 108)})):
    for _k, _v in _c.items():
        L.SOLIDS[_t][_k - 1] = _v
WEST, NORTH, EAST = 192, 0, 64          # its front toward us when we go there
ALWAYS = {"biplane", "shade", *(f"prop{k}" for k in range(4))}
SMALL = 0x4000                          # scene.gsu, scene_ref.pack: 8 x 8
def plain(word):
    """Sun, moon, lamps, cars, light on water: their palettes 5 and 6 as 1 and 2, which no colour math reaches."""
    return word - (4 << 9)


(TAIL, HEAD, TAIL2, HEAD2), LAMP = [plain(SP.w2(x, y, 6)) for x, y in SP.CARS], plain(SP.LAMP2)      # (2: seen askew)
GOOD_SHEET, GOOD_PACE = 71, 3          # the bar its sheet goes up; 2 ** so many pictures a letter
FAREWELL = [(x, 16 + 16 * j, SP.w2(*SP.END_SPOTS[2 * SP.END_LETTERS.index(c) + j], 7)) for x, c in SP.END_AT for j in range(2)]
SUN, MOON, GLINT = plain(SP.SUN2), plain(SP.MOON2), plain(SP.GLINT2[0])
MEDIAN, DASHES, EDGES = 104, 96, 62    # px before us: from there on the raised road has it (models.py, `markings`)
SHADOW = -1                             # the plane's, among those that are hidden


def sheet(base=SP.sheets2):
    return base()


@dataclass
class Prop:
    mesh: object
    x: float
    y: float
    h: float = 0.0
    yaw: int = 0
    size: float = 1.0
    far: object = None
    from_: float = 230                  # px: from there on the plainer mesh
    scenes: tuple = ()
    tones: tuple = ()                   # its own way out of the haze
    move: object = None                 # picture -> (x, y, h, yaw), or None while it is not there


# The light is ADDED to what is behind it: its cells are drawn with OBJ palette 4 under colour math, and
# there the haze's two entries are these. Four strengths by mixing them, dot by dot.
GLOW = {9: (28, 20, 9), 10: (80, 61, 28)}
S.BOTH.update(beam0=0x09, beam1=0x99, beam2=0x9A, beam3=0xAA)
S.RAMP.update({k: [9] * 16 for k in S.BOTH})
BALLOON = 960, 104, 31.4, 36.0           # px of way in the farms, to its right; the bars it sinks from, to
TRAIN = 30.6, 36.4                      # the bars it is 330 px to the right, to the left of the way
CARS = 4                                 # the train's
SAG = .16                               # how much it points down


def in_hills(f, p):
    """How far the solids' two blue shades have become the land's (light.hills): 0 until the last farm."""
    return float(film.track([[0, 0], [f.starts[4] - 2.2, 0], [f.starts[4] - .4, 1], [99, 1]], f.at[min(p, f.n - 1):][:1])[0])


def cone(name, rings, wide=(8.5, 4.2), strong=((2, 1, 0), (3, 2, 1))):
    """Two shells of light, one in the other, from the lantern outward along z; paler and paler."""
    k = M.Kit()
    N = 5
    for w, st in zip(wide, strong):
        ring = [[((1.6 + r * math.tan(math.radians(w))) * math.cos(math.tau * i / N), -r * SAG + (1.6 + r * math.tan(math.radians(w))) * math.sin(math.tau * i / N), r) for i in range(N)] for r in rings]
        for j in range(len(rings) - 2, -1, -1):
            mid = (0, -(rings[j] + rings[j + 1]) / 2 * SAG, (rings[j] + rings[j + 1]) / 2)
            for i in range(N):
                k.face(f"beam{st[j]}", [ring[j][i], ring[j][(i + 1) % N], ring[j + 1][(i + 1) % N], ring[j + 1][i]], mid)
    return k.mesh(name)


def pool(name, at, rx, rz):
    """Where it falls on the water."""
    k = M.Kit()
    for f, r in ((1.0, "beam0"), (.55, "beam1")):
        q = [(rx * f * math.cos(math.tau * i / 8), 0, at + rz * f * math.sin(math.tau * i / 8)) for i in range(8)]
        for h in (q[:5], q[4:] + q[:1]):                        # in halves: three planes may cut it, and eight corners are the most
            k.face(r, h, (0, -50, at))
    return k.mesh(name)


def cloudlet():
    k = M.Kit()
    q = [(5 * math.cos(math.tau * (i + .3) / 5), 5 + 4.4 * math.sin(math.tau * (i + .3) / 5), 0) for i in range(5)]
    k.face("snow", q, (0, 5, 50))
    return k.mesh("puff")


PUFF = cloudlet()
CONE, POOL = cone("beam", (10, 84, 168, 270)), pool("pool", 236, 30, 58)
TIGHT = {1740: 1, 1741: 2, 1742: 3, 1751: 4, 1752: 4}      # pictures in which the cone has to be shorter than the fit thinks (so the simulated times say)
FLARE, FLASH = M.flare(), (-8, 13)      # it runs along the upper wing, pictures from the one in which the light lies on the plane
LANTERN = 62
ALL = 160                               # lines: the whole of the sun's column
BEAMS = [1.3, 1.14, 1.0, .86, .74, .63, .54, .46, .39, .33, .27]      # as long as the picture can bear it, a step a picture
# While it shines right at us its end lies behind the camera (a shorter one would show its open end) and two shells fill the picture:
# a ring fewer, slimmer as far as the time asks for it, and no light on the water, most of which would be behind us as well
FACING = 9                              # 1/256 turns to either side of the camera
NEARBY = [cone(f"near{i}", (10, 84, 340), wide=w, strong=((1, 0), (3, 1))) for i, w in enumerate(((8.5, 4.2), (6.4, 2.6)))]


# cars that would share a line with too much else (name, world px)
STAY = {("eastfast", 4505), ("eastslow", 4089), ("eastslow", 4259), ("westfast", 4479), ("westfast", 4607),
        ("westfast", 4942), ("westslow", 4211), ("westslow", 4226), ("westslow", 4240), ("westslow", 4303),
        ("westslow", 4405), ("westslow", 4457), ("westslow", 4474), ("westslow", 4771), ("westslow", 4833),
        ("westslow", 4848), ("westslow", 4934)}
# px of way in the foothills; its toe, to the right of the way; its height; pines; how much of it is snow
HILLS = [(170, -235, 24, 5, 0), (300, 205, 32, 6, 0), (440, -170, 44, 6, 0), (570, 150, 56, 6, 0), (700, -128, 74, 6, 0), (800, 112, 86, 3, 0)]
# the walls of the valley: where a piece begins (px behind the scene's beginning), how far from the way its foot stands there; where the last
# of a side ends and how long it is (the others end where the next begins); how high there and there, and whether one sees its top
GATES = [(930, -150, -132, 200, 44, 68, True), (990, 146, 124, 200, 52, 78, True), (1130, -132, -108, 180, 68, 92, False), (1190, 124, 98, 190, 78, 100, False),
         (1310, -108, -88, 180, 92, 114, False), (1380, 98, 84, 170, 100, 121, False), (1490, -88, -84, 180, 114, 128, False), (1550, 84, 84, 130, 121, 128, False)]
# ... and behind the canyon, low and black, on to the ridge with the hole
ARCH_AT = G.DOOR
FRONT = 130                              # px the first pair's fronts reach across the way; who begins where the piece before ends has none
JOIN = 20                                # px it goes on into the next: a turn has 256 steps, a place whole px
BLACKS = [(800, -100, -112, 220, 102, 90), (790, 104, 122, 230, 100, 88), (1010, -112, -112, 220, 90, 87), (1010, 122, 120, 220, 88, 87),
          (1220, -112, -104, 220, 87, 88), (1220, 120, 108, 220, 87, 90), (1420, -106, -86, 230, 88, 99), (1430, 108, 86, 214, 90, 100)]
GREET = dict(eastfast=[(1.2, 150), (1.9, 120)], westfast=[(1.6, 170)])     # who passes before we roll: when, how far west of the plane
ASKEW = 1.0, 7.9                         # bars: until then, and from then on, cars are seen from behind or in front


@dataclass
class Cars:
    """One lane: cars that keep their distances, all at one pace. Its records are world px at picture 0."""
    name: str
    word: int
    v: tuple                            # px a picture, east and south
    recs: list = field(default_factory=list)


class Cast:
    def __init__(self, f=None, g=None):
        self.f = f = f or film.Film(film.TOML)
        self.g = g = g or G.Ground(f)
        self.taped = tuple(f.picture(q) for q in f.taped)
        a, b, c = M.block("ta", 25, 104, 22, 4, None, (1, 2)), M.block("tb", 25, 84, 22, 3, 1.25, (0,)), M.block("tc", 40, 86, 34, 3, None, (0, 1))
        d, e = M.block("td", 42, 60, 36, 2, None, (1,)), M.block("te", 34, 46, 30, 2, 1.3, (0,))          # while the title stands, no roof reaches its letters
        hangar = M.house("hangar", 36, 13, 30, 8, "town", "town", lit=0)
        P = self.props = []

        def strip(a, c, m, yaw=WEST):                                           # px along the strip, to its right
            r = math.sqrt(5)
            P.append(Prop(m, round(g.x0 - (2 * a + c) / r), round(g.y0 + (a - 2 * c) / r), yaw=yaw, scenes=(0, 1)))
        town = lambda q, u, m: P.append(Prop(m, *(round(v) for v in g.at(q, u)), yaw=WEST, scenes=(0, 1)))      # noqa: E731
        # left and right in turn, so that no more than four stand near at a time, the taller the farther on -
        # and once two of them stand so close to the road that the way leads between them
        self.gate = round(f.where(10.6)) + 40
        for q, u, m in ((140, -176, e), (196, 204, d), (268, -128, d), (300, 232, e), (392, 250, d)):
            strip(q, u, m)
        strip(112, 40, hangar, 173)
        for q, u, m in ((self.gate - 190, -112, d), (self.gate, -76, b), (self.gate + 62, 92, a), (self.gate + 200, -132, c), (self.gate + 262, 140, d)):
            town(q, u, m)
        # the engine catches: three puffs that drift back over the wing and thin out
        r5 = math.sqrt(5)
        for i, bar in enumerate((.35, .65, .9)):
            def puff(p, i=i, t0=f.picture(bar)):
                t = (p - t0) / film.FPS
                if not 0 <= t < 1.5:
                    return None
                a, c = 5 - 15 * t, 5 + (3 + i) * t
                return round(g.x0 - (2 * a + c) / r5), round(g.y0 + (a - 2 * c) / r5), 5 + 9 * t, 173, .35 + .55 * min(t, 1), ("haze4", "haze3", "haze2")[min(int(t * 2), 2)]
            P.append(Prop(PUFF, g.x0, g.y0, move=puff, scenes=(0,)))
        cx, cy = g.cross
        P.append(Prop(M.overpass(), cx, cy, yaw=64, far=M.overpass(far=True), from_=MEDIAN, scenes=(0, 1, 2)))

        def painted(p):
            return (cx + 1, cy, 0, 64) if (cx - f.x[p]) * math.sin(math.radians(f.heading[p])) - (cy - f.y[p]) * math.cos(math.radians(f.heading[p])) < DASHES else None
        for side in (-1, 1):
            P.append(Prop(M.markings(side), cx, cy, yaw=64, far=M.markings(side, far=True), from_=EDGES, scenes=(1, 2), move=painted))
        qa, qb, qy = g.quay
        lx, ly = g.light
        P.append(Prop(M.tower(), lx, ly, size=1.3, far=M.tower_far(), from_=172, scenes=(1, 2, 3)))
        P.append(Prop(M.ship(), (qa + qb) // 2 - 40, qy + 50, yaw=WEST, scenes=(1, 2), tones=AFLOAT))
        P.append(Prop(M.crane(), (qa + qb) // 2 - 80, qy - 16, yaw=WEST, scenes=(1, 2), tones=AFLOAT))
        ware = M.block("ware", 40, 20, 30, 1, None, (0,))
        for k in (90, 150, 420):
            P.append(Prop(ware, qa - k, g.road_y - 44, yaw=WEST, scenes=(1, 2)))
        # ---- the farms: everyone is going home. Left the farm by the lane, right the balloon, the train across
        way = lambda k: lambda s, u: (*(round(v) for v in g.at(g.b[k] + s, u)), round(f.course[min(int(np.searchsorted(f.s, g.b[k] + s)), f.n - 1)] * 256 / 360) & 255)      # noqa: E731

        def by(k, s, u, m, turn=0, **kw):
            x, y, yaw = way(k)(s, u)
            P.append(Prop(m, x, y, yaw=yaw + turn & 255, **kw))
        by(3, 600, -104, M.house("farm", 30, 14, 22, 11, "town", "red", lit=1), 14)
        by(3, 650, -140, M.house("barn", 20, 11, 28, 9, "body", "rock", lit=0), 70)
        for k, u, m in ((250, 128, M.pines(3)), (800, -190, M.pines(4, 4)), (905, -104, M.pines(6, 6)), (1010, 150, M.pines(9, 5))):
            by(3, k, u, m)
        bx, by_, _ = way(3)(BALLOON[0], BALLOON[1])
        down = lambda p: (bx, by_, 36 + 140 * (1 - film.track([[0, 0], [1, 1]], np.clip((f.at[p] - BALLOON[2]) / (BALLOON[3] - BALLOON[2]), 0, 1))), 20)      # noqa: E731
        P.append(Prop(M.balloon(a="glow", b="lamp", name="balloon"), bx, by_, far=M.balloon_far("glow", "lamp"), from_=250, move=down, tones=TONES[:2]))
        rail = (*g.rail, 224)                                                   # north-east to south-west
        ra = math.radians(rail[2] * 360 / 256)

        def rides(back):
            """What goes `back` px behind the train's middle, each by itself on the line."""
            def at(p):
                u = 330 - 660 * (f.at[p] - TRAIN[0]) / (TRAIN[1] - TRAIN[0]) + back
                return (round(rail[0] + u * math.cos(ra)), round(rail[1] + u * math.sin(ra)), 1, rail[2]) if abs(u) <= 480 else None
            return at
        (front, a), (rest, b) = M.train("train", 2), M.train("cars", CARS - 2, False)
        P.append(Prop(front, *rail[:2], move=rides(-(a + b) / 2 + a / 2)))         # (the whole's middle is where the train is)
        P.append(Prop(rest, *rail[:2], move=rides(-(a + b) / 2 + a + b / 2)))
        # ---- the foothills: spurs of the land from both sides in turn, each pair higher and closer than the last;
        # at the end the first rock. Nobody lives here
        for i, (s_, u, h, pines_, snow) in enumerate(HILLS):
            side = 1 if u > 0 else -1
            by(4, s_, u, M.spur(40 + i, side, 330 + 10 * i, h, pines_, snow), tones=SLOW[:2] + ((344, "haze4"),))
        def chain(k, walls):
            """Every piece runs to the very point where the next one of its side begins: one wall, however the valley bends.
            (Each along the way at its own beginning, they stood apart in the bends.) -> x, y, yaw, length."""
            for i, (s_, u, u1, long, *_) in enumerate(walls):
                x, y, _ = way(k)(s_, u)
                x1, y1, _ = way(k)(walls[i + 2][0], walls[i + 2][1]) if i + 2 < len(walls) else way(k)(s_ + long, u1)
                yield x, y, round(math.atan2(x1 - x, y - y1) * 256 / math.tau) & 255, math.hypot(x1 - x, y1 - y) + JOIN
        for i, ((_, u, _, _, h0, h1, cap), (x, y, yaw, long)) in enumerate(zip(GATES, chain(4, GATES))):
            wall = lambda name, top: M.cliff(name, 70 + i, 1 if u > 0 else -1, long, h0, h1, top, ledge=False, front=FRONT if i < 2 else 0)      # noqa: B023, E731  (their ledges come with the recording)
            # (once we fly beside it nobody sees its top any more, and the near plane would have to cut it)
            P.append(Prop(wall(f"gate{i}", False), x, y, yaw=yaw, tones=SLOW, **(dict(far=wall(f"top{i}", True), from_=-80) if cap else {})))
        for s_, u, m in ((180, 150, M.pines(12, 6)), (330, -128, M.pines(13, 5)), (560, 112, M.pines(14, 4))):
            by(4, s_, u, m)
        # ---- behind the canyon the walls stay, lower and black, and run into the door: the ridge itself with a hole worn
        # through. Only behind it the land opens
        for i, ((_, u, _, _, h0, h1), (x, y, yaw, long)) in enumerate(zip(BLACKS, chain(5, BLACKS))):
            P.append(Prop(M.cliff(f"black{i}", 80 + i, 1 if u > 0 else -1, long, h0, h1, night=True, n=2 if i > 5 else 1, front=0), x, y, yaw=yaw, tones=DARKLY))
        by(5, ARCH_AT, 0, M.door(), tones=BLACK, scenes=(5, 6))
        # ---- the village: the houses nearest to the lane, the church, its window; pines; the last house has a light to put on
        homes, afar = M.homes(), M.homes(far=True)
        for i, (x, y, k) in enumerate(g.houses):
            P.append(Prop(homes[k], x, y, yaw=EAST, scenes=(6, 7, 8), far=afar[k], from_=150))
            if k == 3:                                       # (a window stands 4 px nearer to us than its house, or nobody knows which is in front)
                self.church = x, y
                P.append(Prop(M.again(M.pane("pane0", 2.6, 8, 26, -27.6)), x - 4, y, yaw=EAST, scenes=(7, 8), move=lambda p, x=x - 4, y=y: (x, y, 0, EAST) if any(a <= f.at[p] < b for a, b in f.answer) or f.at[p] > f.answer[-1][1] + .25 else None))
        x, y, _ = g.houses[-1]
        P.append(Prop(M.again(M.pane("pane1", 3, 4, 14.5, -9.6)), x - 4, y, yaw=EAST, scenes=(8,), move=lambda p, x=x - 4, y=y: (x, y, 0, EAST) if f.at[p] >= f.late_light else None))
        for d_, u, m in ((430, 92, M.again(M.pines(21, 5))), (440, -104, M.again(M.pines(22, 6))), (1190, 70, M.again(M.pines(23, 3))), (1400, 96, M.again(M.pines(24, 6)))):
            P.append(Prop(m, g.gate_x + d_, g.vy + u, yaw=EAST, scenes=(6, 7, 8)))
        self.meshes = {}
        for q in P:
            for m in (q.mesh, q.far):
                if m:
                    assert max(len(i) for _, _, i in m.faces) <= 5, (m.name, "a face with more corners cannot be cut by three planes")
                    self.meshes[m.name] = m
        for m in (PL.PLANE, PL.SHADE, *PL.PROPS, CONE, *NEARBY, POOL, FLARE):
            self.meshes[m.name] = m
        self.light_plan, self.hidden, self.column = {}, {}, {}
        for m in self.meshes.values():                          # (a face has four bits for its ramp: two of the first version's go)
            m.faces[:] = [({"under": "dark", "rim": "snow"}.get(r, r), n, i) for r, n, i in m.faces]
        # a face has four bits for its ramp: the plane's and the haze's have their numbers for good, the others
        # while somebody wears them (pool.py)
        ours = {q[0] for m in self.meshes.values() if m.name in ALWAYS for q in m.faces} | {n for _, n in TONES}
        S.RAMPS[:] = [n for n in S.RAMP if n in ours]
        self.until = self.road_is_seen()
        self.cars = self.traffic()
        # lamps on the quay and at the pier's end, the lighthouse's own
        self.lamps = [(qa - k, qy - 6, 6, S.F_FOUR, LAMP) for k in range(24, qa - qb, 88)] + [(qa - 168, qy + 98, 6, S.F_FOUR, LAMP), (lx, ly, 62, S.F_FOUR, LAMP)]
        for i in range(10):                                     # the strip's lamps, a pair every 36 px
            for side in (-1, 1):
                a, c = -26 + 35.777 * i, side * 21
                self.lamps.append((round(g.x0 - (2 * a + c) / math.sqrt(5)), round(g.y0 + (a - 2 * c) / math.sqrt(5)), 3, S.F_FOUR, LAMP))
        for i in range(12):                                     # and the road's, left and right in turn
            self.lamps.append((round(g.at(self.gate - 420 + 84 * i, 0)[0]), g.road_y + (30 if i & 1 else -30), 14, S.F_FOUR, LAMP))
        self.lamps.sort(key=lambda q: -q[0])
        self.sea = g.u < g.coast() - 10
        yy, xx = np.mgrid[0:g.H + 1, 0:g.W + 1] * 8                             # but for the pier
        self.sea &= ~((xx >= qa - 176) & (xx < qa - 160) & (yy < qy + 104) & (yy > qy - 60)) & ~((xx >= qb) & (xx <= qa) & (yy < qy + 8))
        # the same lanes askew, while we cross the road; every list of sprites there is
        self.askew = {q.name: [(*r[:4], {TAIL: TAIL2, HEAD: HEAD2}[r[4]]) for r in q.recs] for q in self.cars}
        # the village's: the lane's lamps, always lit; the strip's, a pair after the other
        # (and two cars that have come home)
        self.lane = sorted([(x, y, 9, S.F_FOUR, LAMP) for x, y in g.lane_lamps] + [(g.gate_x + 474, g.vy + 34, 2, S.F_FOUR, TAIL), (g.gate_x + 764, g.vy - 44, 2, S.F_FOUR, TAIL)])
        self.strip2 = [(g.home - 16 + 36 * i, g.strip_y + side * 20, 3, S.F_FOUR, LAMP) for i in range(9) for side in (-1, 1)]
        self.sprites = {q.name: q.recs for q in self.cars} | {f"{n}_askew": r for n, r in self.askew.items()} | dict(lamps=self.lamps, lane=self.lane, strip2=self.strip2)

    def road_is_seen(self):
        """The first picture from which on nothing of the highway is within sight."""
        f, x = self.f, np.arange(*self.g.road_x, 24)
        for p in range(f.picture(f.starts[4]), 0, -10):
            a, k = math.radians(f.heading[p]), 256 / f.alt[p]
            dx, dy = x - f.x[p], self.g.road_y - f.y[p]
            d, u = (dx * math.sin(a) - dy * math.cos(a)) * k, (dx * math.cos(a) + dy * math.sin(a)) * k
            if ((d > -60) & (d < VIEW + 20) & (np.abs(u) < 110 + .82 * np.maximum(d, 0))).any():
                return p + 10

    # ---- traffic ---------------------------------------------------------------------------------
    def traffic(self):
        """Four lanes, and two of the street across the strip's end. Gaps are drawn, not counted off: the farther from the city the wider, and one in three
        drives close behind another. A car that would come onto the road or leave it in our sight does not exist."""
        f, g = self.f, self.g
        west, east = g.road_x
        y, n = g.road_y, self.until
        out = []
        cx = g.cross[0]
        lanes = [("westslow", TAIL, (-1.15, 0), y - 17), ("westfast", TAIL, (-1.32, 0), y - 8), ("eastslow", HEAD, (1.3, 0), y + 17), ("eastfast", HEAD, (2.1, 0), y + 8)]
        for k, (name, word, v, at) in enumerate(lanes):
            r, c = np.random.default_rng(68 + k), Cars(name, word, v)
            along = 0 if v[0] else 1
            lo, hi = (west, east) if along == 0 else (g.y0 - 436, g.y0 + 436)
            q = lo - max(0, v[along]) * n
            while q < hi - min(0, v[along]) * n:
                # where it is when we are near tells how close together they drive
                p_near = 0
                for _ in range(4):
                    p_near = min(int(np.searchsorted(-f.x[:n], -(q + v[0] * p_near) - 200)), n)
                here = q + v[along] * p_near
                calm = np.clip((f.px[0] - 300 - here) / 2600, 0, 1) if along == 0 else 0
                rec = (round(q), at, 2, S.F_FOUR, word) if along == 0 else (at, round(q), 2, S.F_FOUR, word)
                if self.never_pops(rec, v, lo, hi, along, n) and (name, rec[0]) not in STAY:
                    c.recs.append(rec)
                q += 9 + (r.uniform(3, 10) if r.random() < .34 else r.exponential((105 if word == TAIL else 125) + 230 * calm ** 1.2))
            for bar, ahead in GREET.get(name, ()):
                p = f.picture(bar)
                c.recs.append((round(g.x0 - ahead - v[0] * p), at, 2, S.F_FOUR, word))
            c.recs.sort(key=lambda r: r[0])
            out.append(c)
        return out

    def never_pops(self, rec, v, lo, hi, along, n):
        """Is it on the road for as long as we could see it there?"""
        f = self.f
        p = np.arange(0, n, 6)
        q = rec[along] + v[along] * (p + 1)
        x, y = (q, np.full(len(p), rec[1])) if along == 0 else (np.full(len(p), rec[0]), q)
        a = np.radians(f.heading[p])
        dx, dy = x - f.x[p], y - f.y[p]
        k = 256 / f.alt[p]
        ahead, side = (dx * np.sin(a) - dy * np.cos(a)) * k, (dx * np.cos(a) + dy * np.sin(a)) * k
        seen = (ahead > -70) & (ahead < VIEW + 30) & (np.abs(side) < 110 + .82 * np.maximum(ahead, 0))
        on = (q > lo) & (q < hi)
        self_ = seen & ~on
        return not self_.any() and (seen & on).any()

    # ---- the plane -------------------------------------------------------------------------------------
    def plane(self, p):
        """Its three records in picture p (shadow, propeller, itself), in camera space."""
        f = self.f
        rel = math.radians(f.yaw[p] - f.heading[p])                             # + = to the right of where the camera looks
        k = 256 / f.alt[p]
        u, d = (q * k for q in f.seen(p))
        hp = f.over[p] * k
        nose = max(-17, min(22, f.pitch[p])) + PL.TILT * 360 / 256
        inv = S.inverse(int(round(f.alt[p] * 16) / 16))
        lv, _ = L.vector(float(f.hour[p]), round(-(f.heading[p] + f.north) * 65536 / 360) & 65535)
        away = [-math.copysign(1, v) * abs(v) * f.over[p] * k / 16 for v in (lv[0], lv[2])]
        S.LEAN[:] = S.leaning(f.lean[p])
        at = round(u * 4), round((hp + 3.5 * k) * 4), round(d * 4)
        turn = PL.attitude((math.sin(rel), f.climb[p], math.cos(rel)), nose, f.bank[p], at, k)
        recs = PL.plane(turn, int(f.blade[p]), *at, away=tuple(round(v) for v in away), size=round(inv), heading=round(math.degrees(rel) * 256 / 360))
        if p in self.hidden.get(SHADOW, ()):
            recs[0].size = 0
        return recs

    # ---- a picture ------------------------------------------------------------------------------------
    def solids(self, p, taping=False):
        """[(slot-free) records] of the props within view of picture p, the mesh each shows."""
        f = self.f
        a, k = math.radians(f.heading[p]), 256 / f.alt[p]
        out = []
        if self.taped[0] <= p < self.taped[1] and not taping:   # (there they are in the recorded picture)
            return out
        for i, q in enumerate(self.props):
            if q.scenes and f.scene[p] not in q.scenes or p in self.hidden.get(i, ()) and not taping:
                continue
            at = (q.x, q.y, q.h, q.yaw) if q.move is None else q.move(p)
            if at is None:
                continue
            x, y, h, yaw, *more = at                            # (and its size and tone, when they change)
            size, hue = more or (q.size, None)
            dx, dy = x - f.x[p], y - f.y[p]
            d, u = (dx * math.sin(a) - dy * math.cos(a)) * k, (dx * math.cos(a) + dy * math.sin(a)) * k
            r = q.mesh.radius * q.size * k
            if d > VIEW or d < -S.NEAR - r or abs(u) - r > (d + 117) * (1.0 if abs(f.lean[p]) > .2 else .8) + 20:
                continue
            m = q.mesh if d < q.from_ or q.far is None else q.far
            tone = hue or next((n for at_, n in (q.tones or TONES) if d > at_), "")
            out.append((i, S.Rec(m, round(x) & 1023, round(y) & 1023, round(h * 4), yaw & 255, size=round(16384 * size), keep=True, stand=True, tone=tone, who=i)))
        return out + (self.beam(p, self.light_plan[p][0]) if p in self.light_plan else []) + self.flare(p)

    def beam_yaw(self, p):
        """1/256 turn, clockwise from north, as the meshes turn; one step a picture."""
        f, (lx, ly) = self.f, self.g.light
        m = f.picture(f.meets)
        x, y, _ = self.plane_world(m)
        return round(math.atan2(x - lx, -(y - ly)) * 256 / math.tau) + p - m & 255

    def faces_us(self, p):
        """Does the light point at the camera?"""
        f, (lx, ly) = self.f, self.g.light
        a, back = math.radians(f.heading[p]), S.EYE_BACK * f.alt[p] / 256
        x, y = f.x[p] - back * math.sin(a), f.y[p] + back * math.cos(a)
        return abs((self.beam_yaw(p) - round(math.atan2(x - lx, -(y - ly)) * 256 / math.tau) + 128) % 256 - 128) <= FACING

    def beam(self, p, which):
        """Its records at picture p, the `which`th length; while it faces us, the `which`th of those for that."""
        f, (lx, ly) = self.f, self.g.light
        a, k = math.radians(f.heading[p]), 256 / f.alt[p]
        d = ((lx - f.x[p]) * math.sin(a) - (ly - f.y[p]) * math.cos(a)) * k
        if not f.picture(f.lit) <= p < f.picture(f.gone) or not -60 < d < VIEW:
            return []
        yaw = self.beam_yaw(p)
        of = [(0, POOL, 0, BEAMS[which]), (1, CONE, LANTERN, BEAMS[which])] if not self.faces_us(p) else [(1, NEARBY[which], LANTERN, 1.0)]
        lx, ly = round(lx + 5 * math.sin(a)), round(ly - 5 * math.cos(a))      # (a little behind its tower, or it is painted over it)
        return [(9000 + i, S.Rec(m, lx & 1023, ly & 1023, round(h * 4), yaw, size=round(16384 * size), keep=True, stand=True)) for i, m, h, size in of]

    def flare(self, p):
        """The light's flash on the plane: from its left wing tip, where the lighthouse is, along the upper wing to the right one; it
        swells and is gone. In camera space, turned as the plane is."""
        a, b = FLASH
        t = (p - self.f.picture(self.f.meets) - a) / (b - a)
        if not 0 < t < 1:
            return []
        r = self.plane(p)[2]
        x = 2 * (t * t * (3 - 2 * t)) - 1
        size = r.size / 16384
        at = x * M.PLANE, (.345 + .03 * abs(x)) * M.PLANE, .1 * M.PLANE
        u, h, d = (sum(q * v for q, v in zip(row, at)) / 16384 * size * 4 for row in S.matrix(S.Obj(r.mesh, r.x, r.h, r.y, r.yaw, r.pitch, r.roll, turn=r.yaw * 4)))
        return [(9002, S.Rec(FLARE, r.x + round(u), r.y + round(d), r.h + round(h), r.yaw, r.pitch, r.roll, size=round(min(32000, r.size * (.35 + .85 * math.sin(math.pi * t)))), raw=True, lift=15, fard=-60))]

    def plane_world(self, p):
        return self.f.px[p], self.f.py[p], self.f.over[p]

    def window(self, recs, p, dx, dy):
        """A run of a list: the chip knows places only modulo 1,024 px, so nothing farther than half of that
        may be in it. (Lists are sorted along their road.)"""
        f = self.f
        k = [i for i, q in enumerate(recs) if abs(q[0] + dx - f.x[p]) < 505 and abs(q[1] + dy - f.y[p]) < 505]
        return (recs[k[0]:k[-1] + 1] if k else [], dx, dy)

    def names(self, p):
        """Which lists they are."""
        a, b = (self.f.picture(q) for q in ASKEW)
        return [c.name + ("_askew" if a <= p < b else "") for c in self.cars] + ["lamps", "lane", "strip2"]

    def lists(self, p):
        """The world's sprites at picture p: [(records, dx, dy)]."""
        f = self.f
        if self.taped[0] <= p < self.taped[1]:
            return [([], 0, 0)] * (len(self.cars) + 3)
        out = [self.window(self.sprites[n], p, *(round(v * 256) * (p + 1) >> 8 for v in c.v)) if p < self.until else ([], 0, 0) for c, n in zip(self.cars, self.names(p))]
        a, b = f.strip_on
        lit = round(20 * min(max((f.at[p] - a) / (b - a), 0), 1)) // 2 * 2       # the strip's lamps are the list's first
        recs, *at = self.window(self.lamps, p, 0, 0)
        out.append((recs if lit == 20 else recs[:lit], *at))
        out.append(self.window(self.lane, p, 0, 0) if f.at[p] > 54 else ([], 0, 0))
        a, b = f.home_on
        n = len(self.strip2) // 2
        lit = 2 * round(n * min(max((f.at[p] - a) / (b - a), 0), 1))
        return out + [(self.strip2[:lit], 0, 0)]

    def path(self, p):
        """The sun on the water: scene_ref.PATH. Which bands of the ground under the sun are sea is looked up along its
        ray; the light sets in far out and comes nearer as the water opens."""
        f = self.f
        az = math.radians((270 - f.north - f.heading[p] + 180) % 360 - 180)
        if abs(az) > .9 or f.hour[p] >= 1:
            return [0] * 7
        a, k, sx, wet = math.radians(f.heading[p]), f.alt[p] / 256, 128 + az * 1024 / math.tau, 0
        grown = float(film.track(f.path_reach, f.at[p:p + 1])[0])
        for b in range(14):
            ok = []
            for off in (33 + 8 * b, 38 + 8 * b):
                for w in (-.6, .6):
                    y = S.EYE_LINE + off
                    d, u = S.CAM_H * S.FOCAL / off, (sx - 128 + w * (2 + .1 * off)) * S.CAM_H / off
                    x_, y_ = f.x[p] + (d - S.EYE_BACK) * k * math.sin(a) + u * k * math.cos(a), f.y[p] - (d - S.EYE_BACK) * k * math.cos(a) + u * k * math.sin(a)
                    ok.append(bool(self.sea[min(max(int(y_), 0) >> 3, self.g.H), min(max(int(x_), 0) >> 3, self.g.W)]))
            if all(ok) and off <= grown:
                wet |= 1 << b
        strong = round(float(film.track(f.path_strength, f.at[p:p + 1])[0]))
        return [strong, round(sx), wet, p & 0xFFFF, 14 * 17 | 15 * 17 << 8, *self.ends(p)]

    def ends(self, p):
        """Where the sun's column ends, lines under the horizon, and 131072 / over how many lines it thins out before that (0: it does not).
        Its end is where `reach` and `down` allow it, or where the land begins, and it moves by two lines a picture at most."""
        f = self.f
        if not self.column:
            a, b = f.picture(17.5), f.picture(26)
            grown, down = (film.track(q, f.at[a:b]) for q in (f.path_reach, f.path_down))
            end = np.minimum(np.minimum(grown, down), [self.shore(q) for q in range(a, b)])
            end[grown <= 32] = 32
            for k in range(1, len(end)):                        # (it grows no faster than this; and it goes in good time)
                end[k] = min(end[k], end[k - 1] + 1.5)
            for k in range(len(end) - 2, -1, -1):
                end[k] = min(end[k], end[k + 1] + 2)
            first = int(np.argmax(end > 32))
            over = np.minimum(.85 * (end - 16), 1.5 * np.maximum(0, np.arange(len(end)) - first))      # (as it leaves the sky's foot the taper grows with it)
            self.column.update({a + k: (max(16, round(e)) if k >= first else ALL, min(32767, round(131072 / t)) if t > 4.1 else 0) for k, (e, t) in enumerate(zip(end, over))})
            self.column["then"] = b
        return self.column.get(p) or ((16, 0) if p >= self.column["then"] else (ALL, 0))

    def shore(self, p):
        """How many lines under the horizon the water ends, down along the sun's ray over the floor. (The pier only lies across it.)"""
        f = self.f
        a, k = math.radians(f.heading[p]), f.alt[p] / 256
        az = math.radians((270 - f.north - f.heading[p] + 180) % 360 - 180)
        off = np.arange(33, 147)
        d, u = S.CAM_H * S.FOCAL / off, az * 1024 / math.tau * S.CAM_H / off
        x = f.x[p] + (d - S.EYE_BACK) * k * math.sin(a) + u * k * math.cos(a)
        y = f.y[p] - (d - S.EYE_BACK) * k * math.cos(a) + u * k * math.sin(a)
        dry = ~self.sea[np.clip(y.astype(int) >> 3, 0, self.g.H), np.clip(x.astype(int) >> 3, 0, self.g.W)].astype(bool)
        return 33 if dry.all() else ALL if not dry[-1] else int(off[np.flatnonzero(~dry)[-1]]) + 1



def cells(lit, pix, plane, tower, flare, shore, far, bars):
    """Which cells take which palette, two (12, 16): added to what is behind them, where the light is most of what they hold; and those of
    the plane and the tower that the light touches, in colours of their own (`shine`): added, a red plane over a blue sea is pink. But
    where the shore of its rock lies behind (`shore`), or it is still in the haze's shades (`far`), the tower's are not."""
    count = lambda q: q.reshape(12, 16, 16, 16).sum((1, 3))      # noqa: E731
    n = count(lit)
    ours = count(plane) > 0
    own = ours & (n[ours].sum() > 0) | (count(tower) > 0) & (n > 0) & (count(shore & lit) == 0) & (not far)
    plain = (count(tower) > n) & far
    if flare is not None and len(flare):
        own |= ours | (count(flare) > 0)
    return (n > .4 * count((pix > 0) & ~lit) * (count(tower) == 0) + 0) & ~own & ~plain | (n > 0) & (count(bars) > 0) & ~own, own


def shine(solids, sea):
    """OBJ palette 3: the solids' colours in the lighthouse's light, and the light itself over the sea."""
    c = np.array(solids, float)
    c[1:] = np.minimum(255, c[1:] * 1.1 + 8)
    for k, v in GLOW.items():
        c[k] = np.minimum(255, np.array(sea, float) + v)
    c[6], c[15] = (255, 255, 255), (255, 246, 206)
    return C.snap(c)


SUNNY = (155, 58, 0), (155, 114, 0)       # what makes gold of the sky's purple bands: the ends and the middle of the sun's bars
FOOT = 0, 18, 66                        # what makes blue of the rock behind the tower's foot


def added(solids):
    """OBJ palette 4: what is added to what lies behind it: the light, and in it the tower's blue foot, where it stands before its rock, and
    the sun's bars in the sky."""
    c = np.array(solids, float)
    c[2:4], c[14], c[15] = FOOT, *SUNNY
    for k, v in GLOW.items():
        c[k] = v
    return C.snap(c)


def plan_light(cast, stage):
    """For each picture with the light on: how long the cone may be - within the budget, and not so near the
    eye that its corners leave the edges' arithmetic - changing by one step a picture, so that it never
    blinks; and the cells it touches (`cells`). {picture: (which, 12 words, 12 words)}. `stage`: rehearse.Stage."""
    f = cast.f
    ps = [p for p in range(f.picture(f.lit), min(f.n, f.picture(f.gone))) if cast.beam(p, 0)]

    def show(p, which):
        """-> the cells if it can be shown so."""
        x, y, h, inv, alt = stage.cam(p)
        lv, amb = (0, 0, 0), 5                                  # (light itself has no shade)
        S.BARS[:] = 5 + f.bars[p], 186 - f.bars[p]
        cast.light_plan[p] = which, None
        try:
            rays, _, _ = S.paint(S.view([r for _, r in cast.beam(p, which)], (x, y, h, inv), 700 * 4), lv, amb, round(f.nose[p]))
            st = stage.solids(p)[2]
        except (AssertionError, TypeError):                     # (a corner too far aside, or too far away for the chip's table)
            return None
        finally:
            del cast.light_plan[p]
        if st["units"] > 60 or st["lost"] or st["line"] >= 180:
            return None
        lit = (stage.pix == rays) & (rays > 0)                  # where light is seen
        own = lambda names: S.paint(S.view([r for r in stage.c.plane(p)[2:] * ("plane" in names) + [r for _, r in stage.c.solids(p) if r.mesh.name.startswith(names)]], (x, y, h, inv), 700 * 4), *stage.light(p), round(f.nose[p]))[0] > 0      # noqa: E731
        plane, tower = own(("plane",)) & ~lit, own(("tower",)) & ~lit & (stage.pix > 0)
        bars = np.zeros((S.H, S.W), np.uint8)
        S.path(bars, np.zeros((S.CH, S.CW), bool), round(f.nose[p]), {})
        bars = bars > 0
        far = any(r.tone for _, r in stage.c.solids(p) if r.mesh.name.startswith("tower"))
        return cells(lit, stage.pix, plane, tower, stage.c.flare(p) and own(("flare",)), shore(p), far, bars)
    ground = {}

    def shore(p):
        """The canvas's dots behind which there is ground, not sea."""
        if p not in ground:
            im, land = stage.picture(p, bare=True)
            sea = G.colours(float(f.hour[min(p // 40, 127) * 40]), p // 40)[G.ID["sea"]].astype(int)
            g = np.abs(im.astype(int) - sea).max(2) > 40
            g[:land] = False
            ground[p] = np.pad(g[S.TOP_BAR - 1:S.TOP_BAR - 1 + S.H], ((0, max(0, S.H - (224 - S.TOP_BAR + 1))), (0, 0)))[:S.H]
        return ground[p]
    most, face = len(BEAMS), {p: next((w for w in range(len(NEARBY)) if show(p, w) is not None), None) for p in ps if cast.faces_us(p)}
    assert None not in face.values(), face
    fits = np.array([0 if p in face else next((w for w in range(TIGHT.get(p, 0), most) if show(p, w) is not None), most) for p in ps])
    k = np.arange(len(ps))
    size = np.array([max(fits - np.abs(k - i)) for i in k])
    out = {}
    slim = max(face.values(), default=0)                    # (its edges go in and out by one step a picture, too)
    for p in face:
        w = max(w_ - abs(p - q) for q, w_ in face.items())
        out[p] = max(0, w), show(p, max(0, w))
        assert out[p][1] is not None and w <= slim, p
    for p, w in ((p, w) for p, w in zip(ps, size) if p not in face):
        while w < most and (m := show(p, w)) is None:
            w += 1
        if w < most and (m[0].any() or m[1].any()):             # (out of view it need not be on stage)
            out[p] = int(w), m
    ps = sorted(out)                                         # no flash of a few pictures: it would be a fault
    for q in np.split(np.array(ps), np.nonzero(np.diff(ps) != 1)[0] + 1):
        if len(q) < 8:
            for p in q:
                del out[int(p)]
    cast.light_plan = dict(out)
    print("light: pictures at each length, longest first", np.bincount(size, minlength=most + 1).tolist())
    return {p: (w, *([int(sum(1 << c for c in range(16) if r[c])) for r in q] for q in m)) for p, (w, m) in out.items()}


def plan_hidden(cast, stage):
    """Who stands in reach and is not seen, not a dot, because others stand before him or he is black on black: he need not be drawn. For four
    pictures or more, or it is not worth his way off the stage. {number of the prop: pictures}"""
    f, out, whole = cast.f, {}, {}

    def same(i, p):
        """Black before black: the finished picture is the same without him."""
        own, S.OWN = S.OWN, None
        if p not in whole:
            whole.clear()
            whole[p] = stage.picture(p)[0]
        cast.hidden = {i: {p}}
        without = stage.picture(p)[0]
        cast.hidden, S.OWN = {}, own
        return bool((whole[p] == without).all())
    for p in range(f.n):
        who = [i for i, _ in cast.solids(p)]
        if len(who) < 3:
            continue
        S.OWN = {}
        stage.solids(p)
        if not S.OWN.get("shade"):
            out.setdefault(SHADOW, []).append(p)
        for i in who:
            if i < 9000 and (not S.OWN.get(i) or cast.props[i].mesh.name.startswith("black") and same(i, p)):
                out.setdefault(i, []).append(p)
    S.OWN = None
    for i, ps in out.items():
        runs = np.split(np.array(ps), np.nonzero(np.diff(ps) != 1)[0] + 1)
        out[i] = {int(p) for r in runs if len(r) >= 4 for p in r}
    print("hidden:", {cast.props[i].mesh.name if i >= 0 else "its shadow": len(q) for i, q in out.items() if q})
    return {i: q for i, q in out.items() if q}


def load_light(cast, path):
    z = np.load(path)
    cast.hidden = {}
    for i, p in z["hidden"]:
        cast.hidden.setdefault(int(i), set()).add(int(p))
    q = [(int(p), int(w), [int(m) for m in g], [int(m) for m in o]) for p, w, g, o in zip(z["pictures"], z["which"], z["cells"], z["own"])]
    cast.light_plan = {p: (w, tuple(np.array([[m >> c & 1 for c in range(16)] for m in ws], bool) for ws in (g, o))) for p, w, g, o in q}
    return {p: (w, g, o) for p, w, g, o in q}



if __name__ == "__main__":                                  # cast.py ART_DIR LIGHT.npz
    import sys

    import rehearse as H
    st_ = H.Stage(sys.argv[1], True)
    st_.c.hidden = plan_hidden(st_.c, st_)
    plan = plan_light(st_.c, st_)
    ks = sorted(plan)
    np.savez_compressed(sys.argv[2], hidden=np.array([(i, p) for i, q in sorted(st_.c.hidden.items()) for p in sorted(q)]).reshape(-1, 2), pictures=np.array(ks), which=np.array([plan[p][0] for p in ks]), cells=np.array([plan[p][1] for p in ks]), own=np.array([plan[p][2] for p in ks]))
