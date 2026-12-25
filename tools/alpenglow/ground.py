"""ground.py - the ground along the whole way of film.toml, painted by arithmetic.

One picture of materials ("inks"), 8 x 8 cells, as large as the film's world. Everything that
can stands on the 8 px grid and repeats there, because a view has 255 tiles; what is ragged
in nature (shore, wood's edge, snow line) is made of sixteen edge shapes that fit each other.
An ink's colour depends on the hour alone. No source asset; fixed seeds."""
from __future__ import annotations

import math

import numpy as np

import color as C

import film

MAT={ # golden, dusk, night
 'f0':((250,208,164),(150,118,168),(44,66,112)),'f1':((236,188,150),(134,104,158),(38,58,104)),'f2':((222,172,120),(120,96,146),(34,52,96)),
 'f3':((206,176,112),(112,100,140),(32,54,92)),'f4':((190,150,128),(108,86,140),(30,46,88)),
 'hedge':((104,72,100),(66,50,104),(18,28,64)),'tree':((84,82,76),(50,44,92),(14,28,60)),'tree2':((128,118,82),(74,62,110),(22,40,76)),'tree3':((178,154,92),(108,86,130),(34,54,92)),
 'water':((96,100,176),(92,70,140),(20,40,92)),'shore':((255,236,190),(176,136,176),(60,84,130)),
 'road':((92,80,112),(60,50,98),(24,30,66)),'edge':((236,214,190),(150,126,172),(64,80,122)),'line':((255,236,170),(210,170,150),(120,120,130)),
 'grass':((198,180,120),(108,98,142),(30,52,92)),
 'yard':((214,168,146),(116,90,142),(32,48,92)),'roofa':((206,92,66),(140,62,96),(52,40,84)),'roofb':((150,104,116),(98,74,128),(36,44,88)),'roofc':((244,206,170),(160,124,168),(62,78,122)),
 'wall':((84,60,96),(46,38,86),(14,22,54)),'win':((255,220,150),(255,178,84),(255,170,72)),'lampg':((236,196,150),(226,150,110),(150,104,84)),
 'snow0':((255,240,206),(196,160,200),(120,146,196)),'snow1':((246,222,190),(176,142,190),(100,126,180)),'snow2':((222,196,190),(152,124,180),(80,106,164)),
 'ice':((150,160,214),(130,110,180),(58,92,150)),'rock':((150,112,112),(92,68,116),(38,50,92)),'rock2':((112,84,104),(68,52,100),(26,36,74)),'stream':((110,130,200),(120,96,170),(50,90,156))}


def crowns():
    """Eight 8 x 8 pieces of wood that fit each other: round crowns of different size, lit from the west, in the
    shade of their neighbours. 0 = the ground between, 1-3 = dark, middle, lit."""
    out=[]
    for spots in (((2,2,2.6),(6,5,2.8),(2,7,1.7)),((4,3,3.3),(1,7,1.8),(7,7,1.6)),((5,2,2.4),(2,5,2.7),(7,6,1.9)),((3,4,3.0),(7,1,1.7),(7,6,1.8)),
                  ((2,3,2.2),(6,3,2.1),(4,7,2.3)),((4,4,2.4),),((2,5,2.2),(6,2,1.6)),((5,5,1.9),)):
        t=np.zeros((8,8),int); y,x=np.mgrid[0:8,0:8]+.5
        for cx,cy,r in spots:
            d=np.hypot(x-cx,y-cy); side=(x-cx)+.5*(y-cy)
            t[(np.hypot(x-cx-1.3,y-cy-.5)<r)&(t==0)]=1; t[d<r]=2; t[(d<r)&(side<-.35*r)]=3; t[(d<r)&(side>.6*r)]=1
        out.append(t)
    return out


INK = {k: v for k, v in MAT.items() if k != "lampg"}
INK |= {"pit": ((40, 32, 72), (18, 14, 48), (6, 8, 30)), "lane": ((112, 88, 112), (62, 50, 98), (24, 32, 72)), "win2": ((255, 220, 150), (255, 178, 84), (255, 196, 104)), "win3": ((255, 220, 150), (255, 178, 84), (255, 150, 62)),
        "glow1": ((255, 226, 180), (244, 190, 150), (232, 186, 130)),
        # golden, dusk, night
                                   # golden, dusk, night
    "street": ((112, 88, 112), (62, 50, 98), (18, 24, 58)), "streetl": ((150, 118, 112), (128, 84, 94), (90, 66, 70)), "block": ((190, 146, 128), (112, 84, 128), (34, 42, 84)),
    "roofd": ((158, 116, 116), (88, 66, 116), (26, 34, 74)), "roofe": ((222, 178, 142), (134, 100, 138), (42, 52, 96)), "park": ((134, 130, 86), (78, 72, 108), (20, 40, 70)),
    "quay": ((206, 172, 150), (134, 106, 142), (50, 60, 104)), "sea": ((86, 92, 170), (76, 62, 136), (16, 34, 84)), "sea2": ((112, 112, 184), (104, 78, 146), (22, 44, 98)),
    "surf": ((255, 222, 190), (212, 160, 176), (90, 116, 170)), "sand": ((240, 206, 160), (164, 126, 152), (58, 74, 120)), "heath": ((190, 158, 112), (112, 88, 134), (34, 50, 90)),
    "heath2": ((164, 136, 106), (94, 74, 126), (28, 42, 82)), "scree": ((160, 128, 120), (98, 78, 124), (40, 52, 94)), "lamp": ((255, 214, 150), (255, 206, 130), (255, 214, 140)),
    "track": ((190, 160, 160), (128, 102, 152), (58, 78, 134)), "snowl": ((255, 220, 170), (236, 170, 150), (204, 168, 140)), "snowr": ((236, 220, 220), (176, 150, 192), (150, 176, 218))}
ID = {k: i for i, k in enumerate(INK)}
SHAPES = np.zeros((16, 8, 8))           # how much of the corners' "inside" a pixel has; corner bits: NW 1, NE 2, SW 4, SE 8
_a = (np.arange(8) + .5) / 8
for _k in range(16):
    _c = [_k >> b & 1 for b in range(4)]
    SHAPES[_k] = np.outer(1 - _a, 1 - _a) * _c[0] + np.outer(1 - _a, _a) * _c[1] + np.outer(_a, 1 - _a) * _c[2] + np.outer(_a, _a) * _c[3]


HOUSES = [(170, 48, 0), (385, -62, 1), (500, 56, 2), (580, -58, 0), (660, 58, 1), (770, -84, 3), (850, 58, 2), (930, -58, 1), (1020, 56, 0), (1120, -56, 2),
          (620, -150, 1), (710, 122, 0), (820, 128, 1), (880, -146, 0), (985, 118, 2), (1060, -140, 1), (1230, -104, 0), (1330, -76, 1), (1420, -132, 2), (1500, -80, 0), (1560, -140, 1), (1712, -84, 2), (1592, -44, 0)]
# the village's lane: px behind the door, px to the right of our way. It goes on where the stream of the canyon freezes over, in its
# bend and its middle; passes the first house, crosses under us once, aslant, goes by the church's square and turns off into the street on the left
FROZEN = 0, 150                         # px behind the door: the stream becomes the lane, the banks trodden, its ice ever narrower
LANE = [(0, -2), (60, 10), (120, 16), (190, 16), (300, 2), (420, -22), (560, -24), (690, -34), (800, -30), (930, -26), (1000, -48), (1120, -122)]
# and its lamps: where somebody wanted one (px behind the door, px beside the lane's middle)
LAMPS = [(128, 13), (212, 18), (352, -13), (452, 13), (590, 16), (706, 17), (744, -14), (812, -12), (832, 14), (962, 14)]
DOOR = 1640                             # px behind the valley's beginning: the ridge with the hole. Behind it lies the snow


class Ground:
    def __init__(self, f: film.Film):
        self.f, self.W, self.H = f, f.w // 8, f.h // 8
        self.m = np.full((f.h, f.w), ID["f0"], np.uint8)
        # every cell corner: how far along the way its nearest point is, and how far to the right of it
        k = np.arange(0, f.n, 12)
        a = np.radians(f.course[k])
        px, py, s = f.px[k], f.py[k], f.s[k]
        gy, gx = np.mgrid[0:self.H + 1, 0:self.W + 1] * 8.0
        self.s, self.u = np.empty(gx.shape, np.float32), np.empty(gx.shape, np.float32)
        for r in range(0, self.H + 1, 16):
            qx, qy = gx[r:r + 16].ravel(), gy[r:r + 16].ravel()
            j = ((qx[:, None] - px) ** 2 + (qy[:, None] - py) ** 2).argmin(1)
            dx, dy = qx - px[j], qy - py[j]
            self.s[r:r + 16] = (s[j] + dx * np.sin(a[j]) - dy * np.cos(a[j])).reshape(-1, self.W + 1)
            self.u[r:r + 16] = (dx * np.cos(a[j]) + dy * np.sin(a[j])).reshape(-1, self.W + 1)
        self.b = [f.where(q) for q in f.starts]                                 # where each scene begins, px of way
        # ---- what the solids and the lamps stand by, on cell borders
        r8 = lambda v: round(v / 8) * 8      # noqa: E731
        self.x0, self.y0 = round(f.px[0]), round(f.py[0])                       # the city's strip: the plane stands here
        self.strip_len = 9 * 16 * math.sqrt(5) - 8                                  # px it goes on ahead of the plane
        self.road_y = r8(float(np.interp(14, f.at, f.py)) - 30)                 # the highway: along the map, from one end of the world to the other
        self.cross = r8(self.at(self.b[1] + 430, 0)[0]), self.road_y            # the interchange
        qa, qb = (r8(self.at(self.b[2] + q, 0)[0]) for q in (330, 900))
        self.quay = qa, qb, self.road_y + 64                                    # its eastern and western end, its edge
        self.road_x = 0, f.w                                             # the highway goes on along the quay and the beach
        self.rail = tuple(r8(v) for v in self.at(self.b[3] + 700, 0))
        self.light = tuple(r8(v) for v in self.at(self.b[2] + 940, -84))        # the lighthouse on its rock
        self.home, self.vy = (r8(v) for v in self.at(self.b[8] - 40, 0))
        self.strip_y = self.vy
        # the houses that stand there: px behind the door, to the right of the lane, which; the first is the light one sees through it
        self.gate_x = r8(self.at(self.b[5] + DOOR, 0)[0])
        self.houses = [(self.gate_x + d, self.vy + u, k) for d, u, k in HOUSES]
        self.yards = [(x - 14, y, 14) for x, y, k in self.houses]
        self.lane_lamps = [(self.gate_x + d, round(self.vy + self.lane(d) + u)) for d, u in LAMPS]
        # ---- where something drives, walks or flows, or somebody lives: a cell each. No tree may stand there
        self.way, self.trees = np.zeros((self.H, self.W), bool), []

    # ---- tools --------------------------------------------------------------------------------
    def at(self, s, u):
        """The world px that is s px along the way and u px to its right."""
        k = min(int(np.searchsorted(self.f.s, s)), self.f.n - 1)
        a, d = math.radians(self.f.course[k]), s - self.f.s[k]
        return self.f.px[k] + d * math.sin(a) + u * math.cos(a), self.f.py[k] - d * math.cos(a) + u * math.sin(a)

    def lane(self, d):
        """The village lane's middle there."""
        return float(film.track(LANE, np.array([float(np.clip(d, LANE[0][0], LANE[-1][0]))]))[0])

    def noise(self, seed, size):
        """Smooth noise 0..1 at the cell corners, features of `size` cells; it never repeats."""
        r = np.random.default_rng(seed)
        out, amp = np.zeros((self.H + 1, self.W + 1)), 1.0
        for _ in range(3):
            n = max(2, round(size))
            g = r.random((self.H // n + 4, self.W // n + 4))
            y, x = np.arange(self.H + 1) / n, np.arange(self.W + 1) / n
            iy, ix = y.astype(int), x.astype(int)
            t = lambda v: v * v * (3 - 2 * v)      # noqa: E731
            fy, fx = t(y - iy)[:, None], t(x - ix)[None]
            out += amp * ((g[iy][:, ix] * (1 - fx) + g[iy][:, ix + 1] * fx) * (1 - fy) + (g[iy + 1][:, ix] * (1 - fx) + g[iy + 1][:, ix + 1] * fx) * fy)
            size, amp = size / 2, amp / 2
        return out / 1.75

    def corners(self, inside):
        i = inside.astype(int)
        return i[:-1, :-1] | i[:-1, 1:] << 1 | i[1:, :-1] << 2 | i[1:, 1:] << 3

    def blend(self, inside, ink, edge=None, wide=.17):
        """`ink` where the corners are inside; `edge`: a thin line of another along the border."""
        c = self.corners(inside)
        for y, x in zip(*np.nonzero(c)):
            q = SHAPES[c[y, x]]
            cell = self.m[y * 8:y * 8 + 8, x * 8:x * 8 + 8]
            if edge:
                cell[(q > .5 - wide)] = ID[edge]
            cell[q > .5] = ID[ink]

    def cells(self, mask, ink):
        self.m[np.repeat(np.repeat(mask, 8, 0), 8, 1)] = ID[ink]

    def mid(self, a):
        return (a[:-1, :-1] + a[1:, 1:]) / 2

    def rect(self, x, y, w, h, ink):
        self.m[int(y):int(y + h), int(x):int(x + w)] = ID[ink]

    def mark(self, x, y, w, h):
        """Something goes there, or stands: no wood."""
        self.way[max(int(y) // 8, 0):-(-int(y + h) // 8), max(int(x) // 8, 0):-(-int(x + w) // 8)] = True

    def tile(self, cy, cx, t, inks):
        """A little picture of the numbers 1.. at cell (cy, cx); 0 leaves what is there."""
        q = self.m[cy * 8:cy * 8 + t.shape[0], cx * 8:cx * 8 + t.shape[1]]
        for v, k in enumerate(inks, 1):
            q[t[:q.shape[0], :q.shape[1]] == v] = ID[k]

    # ---- what the land is made of ----------------------------------------------------------------
    def fields(self, where, seed):
        """Rectangles of field, ploughed one way or not, a hedge on two sides, trees in it."""
        r = np.random.default_rng(seed)
        ys, xs = np.nonzero(where)
        crown = crowns()
        for _ in range(len(ys) // 26):
            i = int(r.integers(len(ys)))
            y, x, h, w = int(ys[i]), int(xs[i]), int(r.integers(5, 12)), int(r.integers(5, 13))
            if not where[y:y + h, x:x + w].all():
                continue
            k, lay = int(r.integers(4)), int(r.integers(3))
            q = self.m[y * 8:(y + h) * 8, x * 8:(x + w) * 8]
            q[:] = ID[f"f{k}"]
            if lay == 0:
                q[1::4] = ID[f"f{k + 1}"]
            elif lay == 1:
                q[:, 1::4] = ID[f"f{k + 1}"]
            q[:2] = q[:, :2] = ID["hedge"]
            for c in range(1, w, 2):
                if r.random() < .3:
                    self.single.append((y, x + c))

    def woods(self, near, seed):
        """near: 0..1 a cell; dense inside, single trees toward the edge. They are planted last of all (`plant`): not on a way,
        nor right beside one."""
        self.to_plant.append((near, seed))

    def hedge_trees(self):
        """The single ones in the hedges and the city's parks: where field or park is still there, and no way beside them."""
        open_ = [ID[k] for k in ("f0", "f1", "f2", "f3", "f4", "hedge", "park", "tree", "tree2", "tree3")]
        for y, x in self.single:
            if not self.way[max(0, y - 1):y + 2, max(0, x - 1):x + 2].any() and np.isin(self.m[y * 8:y * 8 + 8, x * 8:x * 8 + 8], open_).all():
                self.tile(y, x, crowns()[5], ("tree", "tree2", "tree3"))
                self.trees.append((x, y))

    def plant(self, near, seed):
        q = np.pad(self.way, 1)
        near = np.where(sum(q[1 + j:self.H + 1 + j, 1 + i:self.W + 1 + i] for j in (-1, 0, 1) for i in (-1, 0, 1)) > 0, 0, near)
        r = np.random.default_rng(seed)
        crown, last = crowns(), {}
        for y, x in zip(*np.nonzero(near > .3)):
            q = near[y, x] + r.uniform(-.12, .12)
            if q < .36:
                continue
            pick = [k for k in (range(5) if q > .62 else range(5, 8)) if k not in (last.get((y, x - 1)), last.get((y - 1, x)))]
            k = last[y, x] = int(r.choice(pick))
            if q > .62:
                self.rect(x * 8, y * 8, 8, 8, "tree")
            self.tile(y, x, crown[k], ("tree", "tree2", "tree3"))
            self.trees.append((x, y))

    def city(self, where, seed, lit=.5):
        """Blocks of 64 x 48: a street on two sides, two rows of houses with their windows to the south."""
        r = np.random.default_rng(seed)
        for y in range(0, self.H - 6, 6):
            for x in range(0, self.W - 8, 8):
                if not where[y:y + 6, x:x + 8].all():
                    continue
                self.rect(x * 8, y * 8, 64, 48, "street")
                self.rect(x * 8 + 2, y * 8 + 2, 4, 4, "streetl")
                self.rect(x * 8 + 3, y * 8 + 3, 2, 2, "lamp")
                if r.random() < .07:
                    self.rect(x * 8 + 8, y * 8 + 8, 56, 40, "park")
                    for q in range(5):
                        self.single.append((y + 1 + int(r.integers(5)), x + 1 + int(r.integers(7))))
                    continue
                for top, rows in ((1, 3), (4, 2)):
                    c = 1
                    while c < 8:
                        w = min(int(r.choice([1, 2, 2, 3])), 8 - c)
                        k = str(r.choice(["block", "roofd", "roofe", "roofa", "roofc"], p=[.32, .30, .24, .07, .07]))
                        X_, Y_ = (x + c) * 8, (y + top) * 8
                        self.rect(X_, Y_, w * 8 - 1, rows * 8 - 1, k)
                        self.rect(X_, Y_ + rows * 8 - 6, w * 8 - 1, 5, "wall")
                        for q in range(w):
                            if r.random() < lit:
                                self.rect(X_ + q * 8 + 2, Y_ + rows * 8 - 5, 3, 2, "win")
                        c += w

    def road(self, x0, x1, y):
        """The highway, along the map: 48 px, its middle on a cell border."""
        self.mark(x0, y - 24, x1 - x0, 48)
        self.rect(x0, y - 24, x1 - x0, 48, "edge")
        self.rect(x0, y - 22, x1 - x0, 44, "road")
        self.rect(x0, y - 2, x1 - x0, 4, "grass")
        for x in range(int(x0) // 16 * 16, int(x1), 16):
            self.rect(x, y - 13, 8, 1, "line")
            self.rect(x, y + 12, 8, 1, "line")

    def clover(self, cx, cy):
        yy, xx = np.mgrid[-216:216, -216:216] + .5
        ax, ay = np.abs(xx), np.abs(yy)
        q = self.m[cy - 216:cy + 216, cx - 216:cx + 216]
        W, rl, wr = 22, 34, 6
        c = W + rl + 3
        q[(ax < 176) & (ay < 176) & (ax + ay < 212)] = ID["grass"]
        ring, dia = np.hypot(ax - c, ay - c), (ax + ay - 2 * c - (rl + wr + 7) * 1.4142) / 1.4142
        out = (ax > W - 4) & (ay > W - 4) & (ax < 172) & (ay < 172)
        q[(np.abs(ring - rl) < wr + 1.5) | (np.abs(dia) < wr + 1.5) & out] = ID["edge"]
        q[(np.abs(ring - rl) < wr) | (np.abs(dia) < wr) & out] = ID["road"]
        self.way[cy // 8 - 27:cy // 8 + 27, cx // 8 - 27:cx // 8 + 27] = True
        self.mark(cx - 24, 0, 48, self.f.h)
        self.rect(cx - 24, 0, 48, self.f.h, "edge")
        self.rect(cx - 22, 0, 44, self.f.h, "road")
        self.rect(cx - 2, 0, 4, self.f.h, "grass")
        for y in range(0, self.f.h, 16):
            self.rect(cx - 13, y, 1, 8, "line")
            self.rect(cx + 12, y, 1, 8, "line")

    def along(self, off, half, ink):
        """What lies within `half` px (a number a cell corner) of a line; exact pixels."""
        w = off / np.maximum(half, .5)
        for y, x in zip(*np.nonzero(np.abs(off[:-1, :-1]) < 20)):
            c = w[y:y + 2, x:x + 2]
            if np.abs(c).max() > 9:
                continue
            d = np.outer(1 - _a, 1 - _a) * c[0, 0] + np.outer(1 - _a, _a) * c[0, 1] + np.outer(_a, 1 - _a) * c[1, 0] + np.outer(_a, _a) * c[1, 1]
            if (on := np.abs(d) < 1).any():
                self.m[y * 8:y * 8 + 8, x * 8:x * 8 + 8][on] = ID[ink]
                self.way[y, x] = True

    def band(self, off, half, ink, s0, s1, u_max=700):
        """What runs along the way: `off` px beside `half` on both sides, from s0 to s1; exact pixels."""
        m = (self.s[:-1, :-1] > s0) & (self.s[:-1, :-1] < s1) & (np.abs(off[:-1, :-1]) < half + 12)
        a = _a
        for y, x in zip(*np.nonzero(m)):
            c = off[y:y + 2, x:x + 2]
            d = np.outer(1 - a, 1 - a) * c[0, 0] + np.outer(1 - a, a) * c[0, 1] + np.outer(a, 1 - a) * c[1, 0] + np.outer(a, a) * c[1, 1]
            self.m[y * 8:y * 8 + 8, x * 8:x * 8 + 8][np.abs(d) < half] = ID[ink]
            self.way[y, x] |= (np.abs(d) < half).any()

    def strip(self, x0, x1, y, half=16):
        """A runway along the map."""
        self.mark(x0 - 24, y - half - 8, x1 - x0 + 48, 2 * half + 16)
        self.rect(x0 - 24, y - half - 8, x1 - x0 + 48, 2 * half + 16, "grass")
        self.rect(x0, y - half, x1 - x0, 2 * half, "edge")
        self.rect(x0 + 2, y - half + 1, x1 - x0 - 4, 2 * half - 2, "road")
        for x in range(int(x0) + 32, int(x1) - 32, 32):
            self.rect(x, y - 1, 16, 2, "line")
        for x in (x0 + 8, x1 - 24):
            for q in range(-12, 13, 4):
                self.rect(x, y + q, 16, 2, "line")

    def village(self):
        """A snow bowl behind the door. One lane from there to the strip, a few farms on it, then the town: houses close together on
        both sides, lanes with lamps between them, every one with a light. Rows and lanes lie on the cells, so that a
        street of ten houses is made of a few tiles."""
        x0, y0, home = self.gate_x, self.vy, self.home
        r = np.random.default_rng(12)
        here = (self.s > self.b[5] + DOOR - 12) & (np.abs(self.u) < 720)          # (nothing of the city's side of the world reaches in here)
        n1 = self.noise(1, 14)
        self.blend(here, "snow2")
        self.blend(here & (n1 > .42), "snow1")
        self.blend(here & (n1 > .62), "snow0")
        n2, uc = self.mid(self.noise(9, 7)), np.abs(self.mid(self.u))
        d = np.arange(self.W)[None] * 8. - x0
        bowl = np.clip((uc - 285) / 130, 0, 1)                                  # the woods stand round it
        self.woods(np.where((d > 60) & (self.mid(self.s) > self.b[5] + DOOR + 60), n2 * .75 - .35 + bowl * .8, 0), 9)
        self.strip(home - 24, home + 312, y0, 16)
        # the lane: trodden snow, no asphalt; drifts lie over it here and there
        gy, gx = np.mgrid[0:self.H + 1, 0:self.W + 1] * 8.0
        t = gx - x0
        run = film.track(LANE, np.clip(t[0], LANE[0][0], LANE[-1][0]))
        off = (gy - y0 - run[None]) / np.sqrt(1 + np.gradient(run, 8.0) ** 2)[None]
        off[t > LANE[-1][0]] = 99
        come = np.clip((t - FROZEN[0]) / (FROZEN[1] - FROZEN[0]), 0, 1)         # 0 the stream .. 1 the lane: one line, its middle and width without a step
        come = come * come * (3 - 2 * come)
        off = self.brook * (1 - np.clip(t / 60, 0, 1)) + off * np.clip(t / 60, 0, 1)
        off[t < -16] = 99
        self.along(off, 7 - 2 * come - 1.6 * come * np.clip(self.noise(21, 5) - .55, 0, .5) / .3, "track")      # (narrower where a drift lies over it)
        ice = np.where(t < FROZEN[1], off, 99)
        self.along(ice, np.maximum(4 * (1 - come), .5), "ice")
        square = (np.abs(t - 776) < 44) & (np.abs(gy - y0 + 36) < 17)           # before the church: everybody has walked there
        self.blend(square, "track")
        self.way |= self.corners(square) > 0

        def lamp(x, y):
            self.rect(x - 1, y - 1, 10, 10, "snowl")
            self.rect(x + 1, y + 1, 6, 6, "glow1")
            self.rect(x + 3, y + 3, 2, 2, "lamp")

        def house(x, y, k):
            """24 x 24 on cells: light on the snow all round, a roof in two halves, windows toward us and to the south."""
            self.mark(x - 2, y - 1, 28, 27)
            self.rect(x - 2, y - 1, 28, 27, "snowl")
            self.rect(x, y, 24, 24, "wall")
            self.rect(x + 3, y, 21, 9, ("roofc", "roofa", "roofc", "roofc", "roofa")[k % 5])
            self.rect(x + 3, y + 9, 21, 9, ("roofb", "roofd", "roofb", "snowr", "roofd")[k % 5])
            self.rect(x + 16, y + 4, 3, 4, "wall")
            for q in range(3):
                self.rect(x - 1, y + 2 + 7 * q, 3, 5, ("win", "win2", "win", "win3", "win")[(k + q) % 5])
                self.rect(x + 4 + 7 * q, y + 19, 4, 4, ("win3", "win", "win2", "win", "win")[(k + 2 * q) % 5])
        solid = [(px_, py_) for px_, py_, *_ in self.houses]
        T0, T1 = x0 + 440, x0 + 1160                                            # the town's ends
        for i, off in enumerate((-264, -216, -168, 144, 192, 240)):      # rows of houses: they leave the picture about as far away as the plane is, so that nobody sees how flat they are
            for q in range(0, (T1 if off > 0 else home + 330) - T0, 40):
                x, y = T0 + q, y0 + off
                far = math.hypot(min(q - 360, 0 if off < 0 else 999) / 385, (off + 12) / (285 if off < 0 else 262))      # (on the left it goes on beside the strip)
                if far + r.uniform(-.07, .07) > 1 or q % 160 == 120 or r.random() < .06:
                    continue
                if any(abs(x + 12 - a) < 34 and abs(y + 12 - b_) < 30 for a, b_ in solid):
                    continue
                house(x, y, int(r.integers(5)))
        for off in (-128, 120):                                                 # two more lanes, and three across
            long = 600 if off > 0 else home + 320 - T0 - 40
            self.rect(T0 + 40, y0 + off, long, 8, "track")
            self.mark(T0 + 40, y0 + off, long, 8)
            for q in range(56, long + 40, 80):
                lamp(T0 + q, y0 + off)
        for q in range(120, home + 330 - T0, 160):
            for a, z in ((-272, -124), (124, 248)) if q < 620 else ((-272, -124),):      # (none goes through under us)
                self.rect(T0 + q + 16, y0 + a, 8, z - a, "track")
                self.mark(T0 + q + 16, y0 + a, 8, z - a)
        fence = np.zeros((8, 8), int)                                           # posts and a rail, before some of the plots
        fence[4], fence[3:7, 1], fence[3:7, 5] = 1, 1, 1
        for q, n_, off in ((40, 9, -112), (200, 7, -112), (400, 9, -112), (520, 6, -112), (60, 8, 104), (300, 9, 104), (476, 7, 104)):
            for k in range(n_):
                x, y = (T0 + q) // 8 + k, (y0 + off) // 8
                if not self.way[y, x]:
                    self.tile(y, x, fence, ("hedge",))
                    self.way[y, x] = True
        # nearer to the lane only snow, an orchard here and there, and the houses that stand
        crown = crowns()
        for off in (-104, -88, 80, 96):
            for q in range(16, (640 if off > 0 else home + 300 - T0), 16):
                x, y = T0 + q, y0 + off
                if self.way[y // 8 - 1:y // 8 + 2, x // 8 - 1:x // 8 + 2].any() or (q // 80 + (off > 0)) % 3 or any(abs(x + 4 - a) < 40 and abs(y + 4 - b_) < 36 for a, b_ in solid) or r.random() < .15:
                    continue
                self.tile(y // 8, x // 8, crown[5], ("tree", "tree2", "tree3"))
                self.trees.append((x // 8, y // 8))
        for x, y in self.lane_lamps:                                            # and the lamps' light by the lane
            lamp((x - 4) // 8 * 8, (y - 4) // 8 * 8)
        for x, y, w in self.yards:                                              # what lies before the houses that stand there
            self.rect(x - w, y - 20, 2 * w - 4, 40, "snowl")
            self.rect(x - w + 3, y - 16, 2 * w - 8, 32, "glow1")

    def coast(self):
        """The shore, px to the right of the way, at every cell corner."""
        s, b = self.s, self.b
        bay = np.clip(np.minimum(s - (b[2] - 250), b[3] + 330 - s) / 330, 0, 1)
        return 76 + (self.noise(2, 7) - .5) * 26 + 9 * np.sin(s / 130) - 900 * (1 - bay * bay * (3 - 2 * bay))

    def slant(self, a0, a1, c0, c1, ink, only=None):
        """What lies along the strip: a0 to a1 px ahead of the plane's first place, c0 to c1 to its right. The strip runs
        two cells west for one south: whatever repeats every 35.78 px along it is made of few tiles."""
        r = math.sqrt(5)
        q = [(self.x0 - (2 * a + c) / r, self.y0 + (a - 2 * c) / r) for a in (a0, a1) for c in (c0, c1)]
        xa, xb, ya, yb = (int(f(v[k] for v in q)) + d for k in (0, 1) for f, d in ((min, -1), (max, 2)))
        yy, xx = np.mgrid[ya:yb, xa:xb] + .5
        a, c = (-2 * (xx - self.x0) + (yy - self.y0)) / r, (-(xx - self.x0) - 2 * (yy - self.y0)) / r
        on = (a >= a0) & (a < a1) & (c >= c0) & (c < c1)
        if only:
            on &= only(a, c)
        self.m[ya:yb, xa:xb][on] = ID[ink]

    def field(self):
        """The city's airfield: grass, a yard with the hangar, the strip with its marks and its lamps' feet."""
        p, end = 16 * math.sqrt(5), self.strip_len
        self.slant(-150, end + 34, -62, 62, "park")
        self.slant(-144, end + 28, -56, 56, "grass")
        self.slant(50, 170, 16, 54, "quay")
        self.slant(-60, end, -17, 17, "edge")
        self.slant(-58, end - 2, -15.5, 15.5, "road")
        self.slant(-40, end - 34, -1, 1, "line", lambda a, c: (a + 200 * p) % p < p / 2)
        for a in (-52, end - 26):
            self.slant(a, a + 18, -13, 13, "line", lambda a, c: np.abs(c) % 5.2 > 2.2)

    # ---- the way ----------------------------------------------------------------------------------
    def paint(self):
        self.to_plant, self.single = [], []
        b, s, u = self.b, self.s, self.u
        sc, uc = self.mid(s), self.mid(u)
        n1, n2, n3 = self.noise(1, 14), self.noise(2, 7), self.noise(3, 22)
        rag = lambda n, by: (n - .5) * by      # noqa: E731
        # 4 the farms, and the open land behind the city
        self.fields((sc > b[1] - 200) & (sc < b[4] + 500), 11)
        # 5 the foothills: heath, scree, first snow
        heath = s + rag(n2, 420) > b[4] + 120
        self.blend(heath, "heath")
        self.blend(heath & (n1 > .56), "heath2")
        self.blend(heath & (n2 > .74), "scree")
        # 6 the valley's floor and 7 the arch's ground; snow from there on
        valley = s + rag(n2, 120) > b[5] + 60
        self.blend(valley, "rock2")
        self.blend(valley & (np.abs(u) < 60 + rag(n2, 60)), "rock")
        white = (s - b[4]) / (b[6] - b[4]) * .86 + n1 * .5 + rag(n2, .2)
        door = b[5] + DOOR
        self.blend((heath & ~valley & (white > .74)) | (s + rag(n1, 120) > door - 20), "snow2")
        self.blend((heath & ~valley & (white > .82)) | (s + rag(n1, 200) > door + 90), "snow1")
        # under the black walls the ground is as black: nobody sees where they stand on it, and they need not be drawn down to it
        self.blend((s > door - 830 + rag(n2, 60)) & (s < door + 60) & (np.abs(u) > np.where(s > door - 60, 82, 92 + rag(n2, 26)) + 40 * np.clip((door - 700 - s) / 130, 0, 1)), "pit")
        # a stream, from the snow to the farms
        away = np.clip((b[4] + 560 - s) / 420, 0, 1.6)                          # down in the farms it bends off to the left, out of sight
        bend = 900 * away ** 2
        calm = 1 - .55 * np.clip((s - b[5] - 100) / 200, 0, 1)                  # (between the walls there is less room)
        off = (u - (16 * np.sin(s / 52) + 10 * np.sin(s / 21) + 14) * calm + bend) / np.sqrt(1 + (1800 * away / 420) ** 2)
        self.brook = off
        self.band(off, 7, "sand", b[4] - 160, door)
        self.band(off, 4, "stream", b[4] - 160, door)
        # 3 the harbour: the sea lies to the left, from the last of the highway to the first farms
        coast = self.coast()
        self.blend(u < coast, "sand")
        self.blend(u < coast - 9, "sea", "surf", .3)
        r = np.random.default_rng(4)
        sea = (uc < self.mid(coast) - 24)
        for y, x in zip(*np.nonzero(sea)):
            if (q := r.random()) < .22:
                self.rect(x * 8 + (0 if q < .11 else 2), y * 8 + (2 if q < .11 else 5), 8 if q < .11 else 5, 1, "sea2")
        # the woods: pines on the hills, some between the farms, a few along the shore
        near = np.where(sc > b[4] + 60, self.mid(n2) * 1.5 - .28 - np.clip((sc - b[5] + 200) / 500, 0, 1), self.mid(n3) * 1.6 - .62)
        near -= .7 * np.clip(1 - (np.abs(uc) - 24 - 40 * self.mid(n1)) / 60, 0, 1)      # it opens toward the way, raggedly
        near[(sc < b[1] + 700) | sea | (sc > b[5] + 40)] = 0
        near[(uc < self.mid(coast) + 24)] = 0
        self.woods(near, 5)
        # 1 the city, its strip, 2 the highway and the clover
        x0, y0, cx = self.x0, self.y0, self.cross[0]
        sea_c = uc < self.mid(coast) + 20
        self.city((sc < b[1] + 120) & ~sea_c, 3)
        self.field()
        self.road(*self.road_x, self.road_y)
        self.clover(cx, self.road_y)
        self.road(*self.road_x, self.road_y)
        # the quay, its houses, the pier
        qa, qb, qy = self.quay
        self.mark(qb, qy - 40, qa - qb, 48)
        self.rect(qb, qy - 40, qa - qb, 48, "quay")
        self.rect(qb, qy, qa - qb, 8, "wall")
        self.rect(qb, qy - 1, qa - qb, 2, "surf")
        self.city((np.arange(self.H)[:, None] * 8 < self.road_y - 24) & (np.arange(self.H)[:, None] * 8 > self.road_y - 290) & (np.arange(self.W)[None] * 8 > qb) & (np.arange(self.W)[None] * 8 < qa), 6, .7)
        self.rect(qa - 176, qy, 16, 104, "quay")
        self.rect(qa - 162, qy, 2, 104, "wall")
        lx, ly = self.light                                                     # a rock in the sea, surf round it
        yy, xx = np.mgrid[ly - 40:ly + 40, lx - 40:lx + 40] + .5
        e = np.hypot((xx - lx) / 1.1, yy - ly) + 2.5 * np.sin(np.arctan2(yy - ly, xx - lx) * 5)
        q = self.m[ly - 40:ly + 40, lx - 40:lx + 40]
        for d, k in ((30, "surf"), (26, "rock2"), (20, "rock")):
            q[e < d] = ID[k]
        # 4 the railway, the lane, the farm
        yy, xx = np.mgrid[0:self.f.h, 0:self.f.w]
        off = np.abs((xx - self.rail[0]) + (yy - self.rail[1]))                 # north-east to south-west, from edge to edge
        self.way |= (off < 8).reshape(self.H, 8, self.W, 8).any((1, 3))
        self.m[off < 8] = ID["rock"]
        self.m[off < 6] = ID["wall"]
        # the lane leaves the highway and ends in the farm's yard
        k0 = int(np.nonzero(self.f.py < self.road_y)[0][np.nonzero(self.f.py < self.road_y)[0] > self.f.picture(self.f.starts[3])][0])
        s0, s1 = float(self.f.s[k0]), b[3] + 600
        w = np.clip((s - s0) / (s1 - s0), 0, 1)
        self.band(u + 92 * w * w * (3 - 2 * w) + 6 * np.sin(s / 40) * w, 3.5, "shore", s0 - 30, s1 + 6)
        self.road(*self.road_x, self.road_y)                                    # (it joins it, and does not cross it)
        x, y = (round(q / 8) * 8 for q in self.at(s1 + 14, -112))
        self.mark(x - 40, y - 32, 80, 64)
        self.rect(x - 40, y - 32, 80, 64, "shore")
        self.rect(x - 36, y - 28, 72, 56, "yard")
        # 8 the village
        self.village()
        self.hedge_trees()
        for q in self.to_plant:
            self.plant(*q)
        return self.m


def colours(hour, step=0):
    """Every ink's colour at that hour, (n, 3) 8 bit. In the village not every window is lit all the time: in some steps
    of the palettes (1.3 s) the second kind is dark, in others the third."""
    c = C.mix(np.array(list(INK.values()), float).swapaxes(0, 1), hour)
    for k, off in (("win2", (3, 8, 9)), ("win3", (0, 5, 6))):
        if step > 88 and step % 11 in off:
            c[ID[k]] = c[ID["wall"]]
    return c
