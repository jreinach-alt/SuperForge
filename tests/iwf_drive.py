"""iwf_drive.py - play game/ironworks on the chip-enabled core. A helper for tests/test_ironworks.py
and tools/iwf_film.py, not a test module: run it only in a process of its own (vendor/sffx_core.py).
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))
import machine as M  # noqa: E402  (binds the core)
import numpy as np  # noqa: E402

MT = M.MemoryType
OWN, SHARED = 256, 248                      # sffx_view.asm with SFV_COCKPIT: SFV_X_TILES, SFV_Z_TILES


def symbols(directory):
    out = {}
    for inc in ("engine_state_globals.inc", "engine_state_play.inc", "engine_state_status.inc"):
        for name, v in re.findall(r"^(\w+) = (\$?[0-9A-Fa-f]+)\b", (Path(directory) / inc).read_text(), re.M):
            out.setdefault(name, int(v[1:], 16) if v[0] == "$" else int(v))
    return out


class Game:
    def __init__(self, rom=ROOT / "build/ironworks.sfc", state=ROOT / "build/iwf", **kw):
        self.m, self.sym = M.Machine(str(rom), **kw), symbols(state)
        self.frames, self.shown, self.on_picture = 0, 0, None
        self.seen_at, self.seen, self.pad = -1, b"", {}

    LOW = 0x1400                            # the game's words all lie below (checked by its own asserts)

    def low(self):
        """Low WRAM as it is now: read once a display frame, however much is asked."""
        if self.seen_at != self.frames:
            self.seen_at, self.seen = self.frames, self.m.read_bytes(MT.SnesWorkRam, 0, self.LOW)
        return self.seen

    def u16(self, name, off=0):
        a = self.sym[name] + off
        return int.from_bytes(self.low()[a:a + 2], "little") if a < self.LOW - 1 else self.m.read_u16(MT.SnesWorkRam, a)

    def s16(self, name, off=0):
        v = self.u16(name, off)
        return v - 65536 if v > 32767 else v

    def words(self, name):
        a, n = self.sym[name], self.sym[name + "_SIZE"]
        b = self.low()[a:a + n] if a + n <= self.LOW else self.m.read_bytes(MT.SnesWorkRam, a, n)
        return [int.from_bytes(b[i:i + 2], "little") for i in range(0, len(b), 2)]

    def poke(self, name, v, off=0):
        self.m.write_bytes(MT.SnesWorkRam, self.sym[name] + off, int(v & 0xFFFF).to_bytes(2, "little"))
        self.seen_at = -1

    def run(self, frames, *buttons):
        pad = self.pad = {b: True for b in buttons}
        if not self.on_picture:
            self.m.advance(frames, pad)
            self.frames += frames
            return
        for _ in range(frames):
            self.m.advance(1, pad)
            self.frames += 1
            if self.on_picture:
                n = self.u16("ES_SFV_SHOWN")
                if n != self.shown:
                    self.shown = n
                    if n:
                        self.on_picture(self)

    def diag(self):
        return self.words("ES_SFV_DIAG")

    def at(self):
        return self.u16("US_PX") / 32, self.s16("US_PY") / 32, self.u16("US_PZ") / 32, self.u16("US_YAW") * 360 / 65536

    def put(self, x, z, yaw=None, y=None):
        """Somewhere else at once (tests of a place, never of the way there)."""
        self.poke("US_PX", round(x * 32))
        self.poke("US_PZ", round(z * 32))
        if y is not None:
            self.poke("US_PY", round(y * 32))
            self.poke("US_EYE", round((y + 58) * 32))
        if yaw is not None:
            self.poke("US_YAW", round(yaw * 65536 / 360))

    def leave(self, lead):
        """Off to another place, as when the game sends one there (US_LEAD): it has gone dark first, or the light that
        comes up in the new place starts from full and runs over the top, to a black screen."""
        self.poke("US_LEAD", lead), self.poke("US_OVER", 0), self.poke("ES_FADE_CTL", 0), self.poke("US_MODE", 8)

    def settle(self):
        """Video memory holds the picture on the screen whole only until the next one's upload is half done: by the end
        of every second display frame the tiles both buffers share are partly the next one's (the console shows none
        of that: it is black there while they go over). Then one frame on, with the same buttons."""
        if self.u16("ES_SFV_PHASE") == 2:
            self.m.advance(1, self.pad)
            self.frames += 1

    def screen(self):
        """One display frame on, and what the emulator puts out in it: the picture alone, 144 x 224 RGB."""
        from PIL import Image
        import tempfile
        advance, pad = self.m.advance, dict(self.pad)
        self.m.advance = lambda n=1, _pad=None: advance(n, pad)      # with the player's buttons, not none
        with tempfile.TemporaryDirectory() as d:
            self.m.take_screenshot(d + "/screen.png")
            out = np.asarray(Image.open(d + "/screen.png").convert("RGB"))[43:187, 16:240].copy()
        self.m.advance = advance
        self.frames += 1
        return out

    def texels(self):
        """The picture on the screen as colour numbers, 144 x 224, from VRAM. 0: nothing was drawn there."""
        self.settle()
        k = (self.u16("ES_SFV_SHOWN") - 1) & 1
        x = 2 * self.sym["ES_V_SFV_CHR_Y" if k else "ES_V_SFV_CHR_X"]
        z = 2 * self.sym["ES_V_SFV_CHR_Z"]
        t = self.m.read_bytes(MT.SnesVideoRam, x, OWN * 64) + self.m.read_bytes(MT.SnesVideoRam, z, SHARED * 64)
        return planes(np.frombuffer(t, np.uint8).reshape(504, 64), 8).reshape(18, 28, 8, 8).transpose(0, 2, 1, 3).reshape(144, 224)

    def picture(self, frame=True):
        """What is on the screen now, from VRAM and CGRAM: 256 x 152 with the frame and the
        bar (144 lines without one), or the 224 x 144 alone."""
        self.settle()
        k = (self.u16("ES_SFV_SHOWN") - 1) & 1
        v = np.frombuffer(self.m.read_region(MT.SnesVideoRam), np.uint8)
        c = np.frombuffer(self.m.read_region(MT.SnesCgRam), "<u2")[:256].astype(int)
        pal = np.stack([c & 31, c >> 5 & 31, c >> 10 & 31], 1) * 255 // 31
        x = 2 * self.sym["ES_V_SFV_CHR_Y" if k else "ES_V_SFV_CHR_X"]
        z = 2 * self.sym["ES_V_SFV_CHR_Z"]
        t = np.concatenate([v[x:x + OWN * 64], v[z:z + SHARED * 64]]).reshape(504, 64)
        out = np.zeros((144, 256), np.uint8)
        out[:, 16:240] = planes(t, 8).reshape(18, 28, 8, 8).transpose(0, 2, 1, 3).reshape(144, 224)
        if not frame:
            return pal[out[:, 16:240]].astype(np.uint8)
        a = 2 * self.sym["ES_V_SFV_MAP_TEXT"]
        cells = np.frombuffer(v[a:a + 2048].tobytes(), "<u2").reshape(32, 32)[5:24].ravel()
        out = np.concatenate([out, np.zeros((8, 256), np.uint8)])
        y = 2 * self.sym["ES_V_SFV_CHR_Y"]
        f = planes(v[y + (cells[:, None] & 1023) * 32 + np.arange(32)], 4).reshape(-1, 8, 8)
        f = np.where((cells >> 14 & 1)[:, None, None], f[:, :, ::-1], f)
        f = np.where((cells >> 15)[:, None, None], f[:, ::-1], f)
        f = np.where(f > 0, f + ((cells >> 10 & 7)[:, None, None] << 4), 0)
        f = f.reshape(19, 32, 8, 8).transpose(0, 2, 1, 3).reshape(152, 256)
        return pal[np.where(f > 0, f, out)].astype(np.uint8)


def planes(t, depth):
    """n tiles as stored -> n x 64 colour numbers."""
    out = np.zeros((len(t), 64), np.uint8)
    for p in range(depth):
        rows = t[:, (p & 6) * 8 + (p & 1) + 2 * np.arange(8)]
        out |= (np.unpackbits(rows, axis=1) << p).astype(np.uint8)
    return out


class Ways:
    """Paths on foot over the walk grid the game itself uses."""

    def __init__(self, zone):
        w = zone.world
        classes = {}
        walk = np.frombuffer(w.grids(classes)[1], np.uint8).reshape(256, 256)
        self.stands = walk > 0
        self.flags, self.mover, self.doors = w.flags, w.mover, zone.doors
        # the floor a body has there, which near a box is the box's
        floors = np.array([9999.0] + [((f ^ 0x8000) - 0x8000) / 32 for f, *_ in classes])
        self.high = np.where(w.flags & 128 > 0, np.where(self.stands, w.height(*np.mgrid[:256, :256]), 9999), floors[walk])

    def path(self, a, b, shut=(), slime=False, y=None):
        """[(x, z), ...] from place a to place b, or None. shut: doors that do not open."""
        from collections import deque
        free = self.stands if slime else self.stands & (self.flags & 2 == 0)
        free = free.copy()
        for m in shut:
            free &= ~((self.flags & 4 > 0) & (self.mover == m))
        free, high = free.tolist(), self.high.tolist()
        start, goal = (int(a[1]) // 8, int(a[0]) // 8), (int(b[1]) // 8, int(b[0]) // 8)
        if y is not None and high[start[0]][start[1]] > y + 20:             # at the foot of a box: not from its top
            near = [(abs(z - start[0]) + abs(x - start[1]), z, x) for z in range(start[0] - 4, start[0] + 5) for x in range(start[1] - 4, start[1] + 5)
                    if free[z][x] and high[z][x] <= y + 20]
            start = min(near)[1:] if near else start
        came, todo = {start: None}, deque([start])
        while todo:
            c = todo.popleft()
            if c == goal:
                break
            for dz, dx in ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = (c[0] + dz, c[1] + dx)
                if n not in came and free[n[0]][n[1]] and high[n[0]][n[1]] - high[c[0]][c[1]] <= 20 and (
                        not (dz and dx) or free[c[0]][n[1]] and free[n[0]][c[1]]):
                    came[n] = c
                    todo.append(n)
        if goal not in came:
            return None
        out, c = [], goal
        while c:
            out.append((c[1] * 8 + 4, c[0] * 8 + 4))
            c = came[c]
        return out[::-1]


class Bot(Game):
    """A player made of rules: it knows the map and where the machines are, and it has only the pad."""

    fights = False
    dodge = 0
    ways = None

    def way(self, x, z):
        """The path to a place from here, by the doors that open now."""
        if self.ways is None:
            sys.path.insert(0, str(ROOT / "tools"))
            import iwf_level
            self.ways = [Ways(f()) for f in (iwf_level.foundry, iwf_level.crucible)]
        w = self.ways[self.u16("US_ZONE")]
        shut = [m for m, d in enumerate(w.doors) if d["flags"] & 2 and not self.u16("US_KEY") or d["flags"] & 4 and not self.u16("US_SWITCH")
                or d["flags"] & 8]
        px, y, pz, _yaw = self.at()
        return w.path((px, pz), (x, z), shut, y=y) or w.path((px, pz), (x, z), shut, slime=True, y=y)

    def turn_to(self, yaw):
        """The button that turns towards yaw (degrees), or nothing."""
        off = (yaw - self.at()[3] + 180) % 360 - 180
        return ([] if abs(off) < 3 else ["right"] if off > 0 else ["left"]), off

    def heading(self, x, z):
        px, _y, pz, _yaw = self.at()
        return float(np.degrees(np.arctan2(x - px, z - pz)))

    def threat(self):
        """(distance, x, z, number) of the nearest machine that is up and sees the player."""
        px, _y, pz, _yaw = self.at()
        state, see, kind = self.words("US_A_STATE"), self.words("US_A_SEE"), self.words("US_A_KIND")
        xs, zs = self.words("US_A_X"), self.words("US_A_Z")
        best = None
        for i in range(self.u16("US_ZT", 22)):
            if 6 <= state[i] <= 12 and see[i]:
                d = float(np.hypot(xs[i] / 32 - px, zs[i] / 32 - pz))
                if d < 700 and (best is None or d < best[0]):
                    best = (d, xs[i] / 32, zs[i] / 32, i)
        return best

    def fight(self, t):
        """A step of it: turn to the machine, shoot when it is in front, step aside."""
        d, x, z, i = t
        turn, off = self.turn_to(self.heading(x, z))
        pad = list(turn) if abs(off) > 2 or not turn else []
        if abs(off) < np.degrees(np.arctan2(20, d)) + 1.5 and (d < 320 or self.u16("US_TACKS") > 15 or self.u16("US_GUN")):
            pad.append("b")
        if self.u16("US_GUNS") == 3 and not self.u16("US_SWAP"):
            gun, charges, tacks = self.u16("US_GUN"), self.u16("US_CHARGES"), self.u16("US_TACKS")
            want = 2 if charges and d < 280 or not tacks else 0
            if want != gun and self.frames % 8 < 2:
                pad.append("select")
        self.dodge += 1
        pad.append("l" if self.dodge // 24 % 2 else "r")
        if d < 110:
            pad.append("down")
        self.run(2, *pad)

    def alive(self):
        return self.u16("US_MODE") == 2

    def go(self, x, z, near=24, frames=1500, also=()):
        """Walk to a place, by a path over the walk grid; False when it takes too long, there is no way, or the
        player is down."""
        end, path, asked = self.frames + frames, None, -999
        last, still, careful = None, 0, 0
        while self.frames < end:
            if not self.alive():
                return False
            t = self.fights and self.threat()
            if t:
                self.fight(t)
                end += 1                            # (a fight takes its time)
                path = None
                continue
            px, _y, pz, _yaw = self.at()
            if abs(x - px) < near and abs(z - pz) < near:
                return True
            if path is None or self.frames - asked > 90:
                path, asked = self.way(x, z), self.frames
                if path is None:
                    return False
            here = min(range(len(path)), key=lambda i: abs(path[i][0] - px) + abs(path[i][1] - pz))
            still = still + 1 if last and abs(px - last[0]) + abs(pz - last[1]) < 1.5 else 0
            last, careful = (px, pz), 40 if still > 12 else max(0, careful - 1)      # a corner cut too short: step by step
            tx, tz = path[min(here + (1 if careful else 4), len(path) - 1)]
            turn, off = self.turn_to(self.heading(tx, tz))
            self.run(2, *turn, *(["up"] if abs(off) < 40 else []), *(also() if callable(also) else also))
        return False

    def face(self, x, z):
        for _ in range(90):
            turn, off = self.turn_to(self.heading(x, z))
            if not turn:
                return True
            self.run(2 if abs(off) > 8 else 1, *turn)
            if abs(off) <= 8:
                self.run(3)
        return False

    def press(self, *buttons):
        self.run(4, *buttons)
        self.run(4)

    def clear(self, frames=900):
        """Until nothing sees the player any more."""
        quiet = 0
        for _ in range(frames // 2):
            if not self.alive():
                return False
            t = self.threat()
            if t:
                quiet = 0
                self.fight(t)
            else:
                quiet += 1
                self.run(2)
                if quiet > 20:
                    return True
        return False


class Person(Bot):
    """One who turns slowly, needs a moment to see, misses half and seldom steps aside. seed: another one."""

    def __init__(self, seed=1, **kw):
        super().__init__(**kw)
        self.rng = np.random.default_rng(seed)
        self.met, self.off, self.until, self.aside = -999, 0.0, 0, []

    def fight(self, t):
        d, x, z, i = t
        if self.frames - self.met > 90:                     # surprised: a third of a second
            self.run(20)
        self.met = self.frames
        if self.frames > self.until:                        # the eye, anew every quarter second
            self.until = self.frames + 15
            self.off = float(self.rng.normal(0, 7))
            self.aside = [["l"], ["r"], ["down"], [], [], []][self.rng.integers(6)]
        turn, off = self.turn_to(self.heading(x, z) + self.off)
        pad = list(self.aside) + (list(turn) if abs(off) > 3 and self.frames % 8 < 5 else [])
        if abs(off) < 9 and d < 600:
            pad.append("b")
        if self.u16("US_GUNS") == 3 and not self.u16("US_SWAP") and self.frames % 8 < 2:
            gun, charges, tacks = self.u16("US_GUN"), self.u16("US_CHARGES"), self.u16("US_TACKS")
            if (2 if charges and d < 280 or not tacks else 0) != gun:
                pad.append("select")
        self.run(2, *pad)

    def go(self, x, z, **kw):
        if self.fights and self.alive() and self.u16("US_HP") < 60:         # there was a repair lying somewhere
            self.mend()
        return super().go(x, z, **kw)

    def mend(self):
        import iwf_level
        zone = (iwf_level.foundry, iwf_level.crucible)[self.u16("US_ZONE")]()
        here, best = self.words("US_I_ON"), None
        for i, (kind, x, z) in enumerate(zone.items):
            path = self.way(x, z) if kind < 2 and here[i] else None
            if path and len(path) < 70 and (best is None or len(path) < best[0]):
                best = (len(path), x, z)
        if best:
            super().go(best[1], best[2], near=20, frames=900)


# the way through zone 1: places, and what is done there
ROUTE = [(400, 288), (980, 232), (896, 560), (1240, 632), (1500, 660), (1632, 860), (1812, 918), (1632, 1240), (1684, 1500), (1430, 1340),
         (1120, 1496), (1296, 1140), (1184, 990), (740, 984), (832, 970), (832, 1140), (784, 1374), (612, 1494), (460, 1320), (312, 1336), "switch",
         (610, 1152), (472, 1172), (328, 1088)]


def play_zone1(g, tell=print, route=ROUTE, also=(), frames=1500):
    """From the start of zone 1 to the lift. False when the player falls."""
    leg = getattr(g, "leg", 0) if g.u16("US_STEPS") > 200 else 0        # where it left off, unless the zone began anew
    for g.leg, p in list(enumerate(route))[leg:]:
        if p == "switch":
            g.go(292, 1408, near=12)
            g.face(256, 1408)
            g.press("a")
            tell("switch", g.u16("US_SWITCH"))
            continue
        ok = g.go(*p, also=also, frames=frames)
        if g.u16("US_MODE") == 8 or g.u16("US_ZONE"):   # the lift took the player
            tell("the lift, second", g.frames // 60, "hp", g.u16("US_HP"), "tacks", g.u16("US_TACKS"), "charges", g.u16("US_CHARGES"))
            return True
        if not ok:
            tell("stopped at", p, [round(v) for v in g.at()], "mode", g.u16("US_MODE"), "hp", g.u16("US_HP"), "second", g.frames // 60)
            return False
    g.run(30)
    return g.u16("US_MODE") == 8


def explore(g, tell=print, minutes=15):
    """Zone 1 by one who does not know the way: the nearest room not seen yet, a look round in each, what lies there
    picked up, whatever can be opened opened. (It cannot get lost in one's sense: it remembers every room.)"""
    import iwf_level
    zone, seen, taken, end = iwf_level.foundry(), set(), set(), g.frames + minutes * 3600
    while g.frames < end and g.alive() and not g.u16("US_ZONE"):
        room = g.u16("US_ROOM")
        if room not in seen:
            seen.add(room)
            tell(f"second {g.frames // 60}: {zone.rooms[room].name}, health {g.u16('US_HP')}, tacks {g.u16('US_TACKS')}, charges {g.u16('US_CHARGES')}")
            for _ in range(8):                                  # a look round
                t = g.threat()
                g.fight(t) if t else g.run(24, "right")
        here, goals = g.words("US_I_ON"), []
        for i, (kind, x, z) in enumerate(zone.items):
            if here[i] and i not in taken and any(zone.world.room[z // 8, x // 8] == r for r in seen):
                goals.append((x, z, "item", i))
        for r in zone.rooms:
            if r.n not in seen:
                goals.append(((r.rect[0] + r.rect[2]) // 2, (r.rect[1] + r.rect[3]) // 2, "room", r.n))
        if 7 in seen and not g.u16("US_SWITCH"):
            goals = [(292, 1408, "switch", 0)]
        best = None
        for x, z, what, n in goals + [(328, 1088, "lift", 0)]:
            if what == "lift" and best:                                 # only when nothing else can be reached
                continue
            w = g.ways[0] if g.ways else None
            free = (w.stands if w else np.ones((256, 256), bool))
            iz, ix = min(((abs(a * 8 - z) + abs(b * 8 - x), a, b) for a in range(max(0, z // 8 - 10), z // 8 + 11) for b in range(max(0, x // 8 - 10), x // 8 + 11)
                          if free[a, b]), default=(0, z // 8, x // 8))[1:]
            path = g.way(ix * 8 + 4, iz * 8 + 4)
            if path and (best is None or len(path) < best[0]):
                best = (len(path), ix * 8 + 4, iz * 8 + 4, what, n)
        if best is None:
            tell("nowhere to go", sorted(seen))
            return False
        _, x, z, what, n = best
        g.go(x, z, near=12 if what == "switch" else 26, frames=1200)
        if what == "switch":
            g.face(256, 1408)
            g.press("a")
            tell(f"second {g.frames // 60}: the switch {g.u16('US_SWITCH')}")
        elif what == "item":
            taken.add(n)
        elif what == "room" and g.u16("US_ROOM") != n:
            seen.add(n)
        if g.u16("US_MODE") == 8:
            break
    tell(f"second {g.frames // 60}: out, health {g.u16('US_HP')}")
    return g.u16("US_MODE") == 8 or g.u16("US_ZONE") == 1


def play_warden(g, tell=print, minutes=6):
    """From the start of zone 2 to the result: round the pillars, out from behind them to shoot."""
    g.fights = False
    for p in [(384, 300), (384, 420), (384, 520)]:
        if not g.go(*p):
            return False
    ring = [(384, 560), (180, 520), (120, 768), (180, 1010), (384, 1000), (600, 1010), (640, 768), (600, 520)]
    k = 0
    end = g.frames + minutes * 3600
    while g.frames < end and g.u16("US_MODE") == 2:
        g.fights = False
        tacks, charges = g.u16("US_TACKS"), g.u16("US_CHARGES")
        x, z = ring[k % 8]
        px, _y, pz, _yaw = g.at()
        wx, wz, state = g.u16("US_A_X") / 32, g.u16("US_A_Z") / 32, g.u16("US_A_STATE")
        if hasattr(g, "rng") and g.frames > g.until:                    # a bad eye here too
            g.until, g.off = g.frames + 15, float(g.rng.normal(0, 5))
        turn, off = g.turn_to(g.heading(wx, wz) + getattr(g, "off", 0))
        pad = list(turn)
        if state in (6, 8, 10) and abs(off) < 6 and (tacks or charges):
            pad.append("b")
            if g.u16("US_GUNS") == 3 and not g.u16("US_SWAP") and g.frames % 8 < 2 and not (charges if g.u16("US_GUN") else tacks):
                pad.append("select")
        # move along the ring while facing it: which of the four ways is nearest to the next place
        way = (np.degrees(np.arctan2(x - px, z - pz)) - g.at()[3] + 360) % 360
        for name, a in (("up", 0), ("r", 90), ("down", 180), ("l", 270)):
            if abs((way - a + 180) % 360 - 180) < 67:
                pad.append(name)
        if abs(x - px) < 40 and abs(z - pz) < 40:
            k += 1
        g.run(2, *pad)
    g.run(60)
    tell("the Warden", g.u16("US_A_HP"), "mode", g.u16("US_MODE"), "hp", g.u16("US_HP"), "second", g.frames // 60)
    return g.u16("US_MODE") == 10
