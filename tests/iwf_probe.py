"""iwf_probe.py - what tests/test_ironworks.py lets the emulator do, one scenario a process.

    python3 tests/iwf_probe.py SCENARIO OUT.json [NUMBER]       (environment: sffx_core.child_env(), SFX_LOG)

finish      from power-on to the result page on the pad alone
person N    both zones by one with slow hands and a bad eye (N: which one; from 10 on he does not know the way):
            for the balance, not a test
clumsy      the same by one who walks into the first machine and falls first
hands N     two minutes of buttons at random, from a place that N picks; N runs over the whole level
runner      through zone 1 running, never shooting, mended all the time: everything that can wake comes along
corners     into every corner of every room, running
loads N     N rounds of every song the game loads: title, zone 1, the quiet before the Warden, his, again after a
            fall; for the twins that call the driver on every line of the screen (IWF_ROM names one)
clock       steps of the world in 600 display frames (SF_REGION=pal: of 1/50 s)
aim         a shot's spark against the aiming mark on real screenshots, four distances, both weapons
sights      that what is played is seen: a shot, a machine, the figures, a hit
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools"), str(ROOT / "vendor")]
import iwf_drive  # noqa: E402
import numpy as np  # noqa: E402
import iwf_level  # noqa: E402
from iwf_drive import MT, Bot  # noqa: E402

DOOR, HURT, EXIT, SOLID = 4, 2, 8, 1


class Watched(Bot):
    """Every tenth display frame: is everybody where a body can be, and does the picture go on?"""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.worlds = [z().world for z in (iwf_level.foundry, iwf_level.crucible)]
        self.stands = [np.frombuffer(w.grids({})[1], np.uint8).reshape(256, 256) > 0 for w in self.worlds]
        self.faults, self.last, self.checks = [], (0, 0), 0
        self.moving, self.quiet = {}, False

    def run(self, frames, *buttons):
        while frames > 0:
            n = min(frames, 10 - self.frames % 10)
            super().run(n, *buttons)
            frames -= n
            if self.frames % 10 == 0 and self.u16("US_ARMED") and not self.quiet:
                self.look()

    def fault(self, what):
        if len(self.faults) < 20:
            self.faults.append([self.frames, what, [round(v, 1) for v in self.at()]])

    def look(self):
        self.checks += 1
        if self.u16("ES_SFV_PROB"):
            self.fault("the game has given up")
        if self.u16("US_REPORT"):                   # GIVE UP was picked, or the result page left: the report is due
            self.last = (0, self.frames)
            return
        shown = self.u16("ES_SFV_SHOWN")
        if shown == self.last[0] and self.frames - self.last[1] > 30:
            self.fault("the picture stands still")
        if shown != self.last[0]:
            self.last = (shown, self.frames)
        if self.m.read_byte(MT.SnesWorkRam, self.sym["ES_SM_CTL"]):
            self.fault("the game has left, and nobody asked for it")
        mode, zone = self.u16("US_MODE"), self.u16("US_ZONE")
        if self.u16("ES_FADE_CTL") & 255 > 15:
            self.fault("the light has run over its end: a black screen")
        if mode not in (2, 6):
            return
        stands, world = self.stands[zone], self.worlds[zone]
        x, y, z, _ = self.at()
        self.place("the player", stands, world, x, y, z)
        state, kind = self.words("US_A_STATE"), self.words("US_A_KIND")
        xs, zs, ys = (self.words("US_A_" + k) for k in "XZY")
        for i in range(self.u16("US_ZT", 22)):
            if 4 <= state[i] <= 12 and kind[i] < 4:
                self.place(f"machine {i}", stands, world, xs[i] / 32, (ys[i] ^ 32768) / 32 - 1024, zs[i] / 32)
        doors = self.words("ES_FPW_DOORS")
        for i in range(self.u16("US_ZT", 20)):
            if doors[16 + i] in (2, 6):
                since = self.moving.setdefault((zone, i, doors[16 + i]), self.frames)
                if self.frames - since > 120:
                    self.fault(f"door {i} is stuck")
            else:
                self.moving.pop((zone, i, 2), None), self.moving.pop((zone, i, 6), None)

    def place(self, who, stands, world, x, y, z):
        iz, ix = int(z) // 8, int(x) // 8
        if not stands[iz, ix]:
            return self.fault(f"{who} is in a wall")
        floor = float(world.height(np.array(iz), np.array(ix)))
        if y < floor - 5:
            self.fault(f"{who} is under the floor")
        if world.flags[iz, ix] & DOOR and self.words("ES_FPW_DOORS")[world.mover[iz, ix]] < 72:
            self.fault(f"{who} is in a shut door")

    def report(self):
        d = self.diag()
        return dict(frames=self.frames, shown=self.u16("ES_SFV_SHOWN"), faults=self.faults, checks=self.checks, nmi_line=d[0], top_line=d[2], late=d[3],
                    short=d[4], slow=d[5], lost=self.u16("US_LOST"), took=self.words("US_TOOK"), mode=self.u16("US_MODE"), zone=self.u16("US_ZONE"),
                    hp=self.u16("US_HP"), deaths=self.u16("US_DEATHS"), kills=self.u16("US_KILLS"), key=self.u16("US_KEY"), secrets=self.u16("US_SECRETS"))


def begin(g):
    g.run(160)
    g.press("b")
    g.run(80)


def both_zones(g, tries=6):
    """Again after every fall, as anybody would."""
    for part, done in ((iwf_drive.play_zone1, lambda: g.u16("US_ZONE") == 1), (iwf_drive.play_warden, lambda: g.u16("US_MODE") == 10)):
        for _ in range(tries):
            part(g)
            for _ in range(60):
                if done() and g.u16("US_MODE") != 8:
                    break
                if g.u16("US_MODE") == 6 and g.u16("US_OVER") > 40:
                    g.press("b")
                g.run(10)
                if g.u16("US_MODE") == 2 and not done() and g.u16("US_STEPS") < 60:
                    break
            if done():
                break
    return g.u16("US_MODE") == 10


def finish(g, _n):
    g.fights = True
    begin(g)
    out = dict(done=both_zones(g))
    g.run(60)
    out["page"] = g.texels()[10:24].astype(int).max() > 0
    d = g.report()                              # before the scene goes
    g.quiet = True
    g.press("start")
    g.run(120)
    page = bytes(b & 255 for b in g.m.read_bytes(MT.SnesVideoRam, 2 * g.sym["ES_V_TEXT_MAP"], 2048)[::2])
    words = [g.m.read_u16(MT.SnesWorkRam, g.sym["US_RPT"] + 2 * i) for i in range(11)]
    out.update(report=words, scene=g.m.read_byte(MT.SnesWorkRam, g.sym["ES_SM_CTL"]), page_tiles=len(set(page)))
    g.press("start")
    g.run(150)
    g.quiet = False
    return dict(d, **out, title=g.u16("US_MODE") == 0)


def person(g, n):
    """Zone 1 once, by one with slow hands and a bad eye: what it costs."""
    g.fights = True
    begin(g)
    low, blows, was = [999], [], [100]

    def note(_g):
        if g.u16("US_MODE") in (2, 6):
            low.append(g.u16("US_TACKS") + 5 * g.u16("US_CHARGES"))
            hp = g.u16("US_HP")
            if hp < was[0]:
                blows.append([was[0] - hp, g.u16("US_ROOM")])
            was[0] = hp

    g.on_picture = note
    start = g.frames
    done = iwf_drive.explore(g) if n >= 10 else iwf_drive.play_zone1(g)
    seconds, falls = (g.frames - start) // 60, g.u16("US_DEATHS")
    fight = {}
    if done:
        g.run(150)
        was[0], blows1 = g.u16("US_HP"), len(blows)
        a, begun = g.u16("US_HP"), g.frames
        won = iwf_drive.play_warden(g)
        fight = dict(warden=won, came_with=a, left_with=g.u16("US_HP"), fight_seconds=(g.frames - begun) // 60, fight_hurt=sum(b[0] for b in blows[blows1:]))
    return dict(done=done, seconds=seconds, falls=falls, **fight, health=g.u16("US_KEEP") if g.u16("US_ZONE") else g.u16("US_HP"), fewest_shots=min(low), hurt=sum(b[0] for b in blows), blows=blows, hits=g.u16("US_HITS"), shots=g.u16("US_SHOTS"))


def clumsy(g, _n):
    begin(g)
    g.go(400, 288)
    g.go(700, 288, frames=600)
    for _ in range(400):
        g.run(10)
        if g.u16("US_MODE") == 6:
            break
    fell = g.u16("US_DEATHS")
    g.run(100)
    g.press("start")
    g.run(120)
    again = [g.u16("US_MODE"), g.u16("US_HP"), *(round(v) for v in g.at())]
    g.fights = True
    return dict(fell=fell, again=again, done=both_zones(g))


def hands(g, n):
    rng = np.random.default_rng(100 + n)
    begin(g)
    zone = 1 if n % 5 == 4 else 0                          # 4: with the Warden; 3: beside the lift, again and again
    if zone:
        g.leave(4)
        g.run(80)
    world, stands = g.worlds[zone], g.stands[zone]
    cells = np.argwhere(stands & (world.flags & (EXIT | DOOR) == 0))
    iz, ix = cells[rng.integers(len(cells))]
    g.poke("US_GUNS", 3), g.poke("US_CHARGES", 20)
    if n % 2:
        g.poke("US_KEY", 1), g.poke("US_SWITCH", 1)
    g.put(ix * 8 + 4, iz * 8 + 4, float(rng.integers(360)), float(world.height(np.array(iz), np.array(ix))))
    end = g.frames + 7200
    rooms, lifts, was = set(), 0, zone
    while g.frames < end:
        now = g.u16("US_ZONE")
        lifts, was = lifts + (now == 1 and was == 0), now
        if n % 5 == 3 and g.u16("US_MODE") == 2:
            if now == 0 and g.u16("US_STEPS") < 30:         # a zone has begun: back to the lift, or on to the Warden
                g.poke("US_SWITCH", 1), g.poke("US_KEY", 1)
                g.put(440, 1090, 270, 0)
            elif now == 1 and g.u16("US_STEPS") > 600:       # twenty seconds there, then the title and the first zone
                g.leave(0)
                g.run(100)
        pad = [b for b, p in dict(up=0.62, down=0.08, l=0.12, r=0.12, y=0.4, b=0.4, a=0.12, x=0.12, select=0.03, start=0.01).items() if rng.random() < p]
        turn = rng.random()
        pad += ["left"] if turn < 0.22 else ["right"] if turn < 0.44 else []
        g.run(int(rng.integers(3, 50)), *pad)
        rooms.add((g.u16("US_ZONE"), g.u16("US_ROOM")))
        mode = g.u16("US_MODE")
        if mode in (4, 6, 0) and rng.random() < 0.5:              # paused, down, or back at the title
            if mode == 0:
                g.poke("US_PICK", 0)
            g.run(4), g.press("start")
        if g.m.read_byte(MT.SnesWorkRam, g.sym["ES_SM_CTL"]) or mode == 10 or g.u16("US_REPORT"):       # the report, and out of it
            g.quiet = True
            for _ in range(6):
                g.run(100), g.press("start")
                if not g.m.read_byte(MT.SnesWorkRam, g.sym["ES_SM_CTL"]) and g.u16("US_ARMED") and not g.u16("US_REPORT") and g.u16("US_MODE") != 10:
                    break
            g.run(100)
            g.last, g.quiet = (0, g.frames), False
    return dict(rooms=sorted(rooms), lifts=lifts, shots=g.u16("US_SHOTS"), hits=g.u16("US_HITS"), first_machine=[g.u16("US_A_STATE"), g.u16("US_A_HP")])


def runner(g, _n):
    begin(g)
    awake, pictures = [0], []

    def note(_g):
        n = sum(6 <= s <= 12 for s in g.words("US_A_STATE"))
        awake.append(n)
        pictures.append((g.frames, n))
        if g.u16("US_MODE") == 2:
            g.poke("US_HP", 100)

    g.on_picture = note
    done = False
    for _ in range(16):
        done = iwf_drive.play_zone1(g, also=["y"], frames=420)
        if done or not g.alive():
            break
        g.fights = True                             # they have him in a corner: some shots, and on
        g.clear(200)
        g.fights = False
    crowd = [b - a for (a, _), (b, n) in zip(pictures, pictures[1:]) if n >= 6]
    return dict(done=done, awake=max(awake), pictures_in_a_crowd=len(crowd), longer_than_two_frames=sum(c > 2 for c in crowd))


def corners(g, _n):
    begin(g)
    out = 0
    for i in range(24):
        g.poke("US_A_STATE", 0, 2 * i)
    world, stands = g.worlds[0], g.stands[0]
    for room in iwf_level.foundry().rooms:
        x0, z0, x1, z1 = room.rect
        for sx, sz, yaw in ((x0, z0, 225), (x0, z1, 315), (x1, z0, 135), (x1, z1, 45)):
            near = [(abs(ix * 8 + 4 - sx) + abs(iz * 8 + 4 - sz), ix, iz) for iz, ix in np.argwhere(stands[z0 // 8:z1 // 8, x0 // 8:x1 // 8]) + (z0 // 8, x0 // 8)
                    if abs(ix * 8 + 4 - sx) + abs(iz * 8 + 4 - sz) > 90 and not world.flags[iz, ix] & EXIT]
            _, ix, iz = min(near)
            for off in (0, -40, 40):
                g.poke("US_MODE", 2), g.poke("US_HP", 100)
                g.put(ix * 8 + 4, iz * 8 + 4, (yaw + off) % 360, float(world.height(np.array(iz), np.array(ix))))
                g.run(20, "up", "y")
                g.run(12, "up", "y", "x")
                g.run(12, "up", "y", "r")
                g.run(12, "up", "y", "l")
                out += 1
    return dict(corners=out)


def pieces():
    """The export's data as the loader sends it: [common, zone1, warden, title, victory] (the table in tad_audio_data.asm)."""
    text = (ROOT / "assets/audio_iwf/export/tad_audio_data.asm").read_text()
    blob = (ROOT / "assets/audio_iwf/export/tad_audio_data.bin").read_bytes()
    at = lambda pattern: int(re.search(pattern, text).group(1))
    table, n, code = at(r"Tad_DataTable := __Tad_AudioData_0 \+ (\d+)"), at(r"N_DATA_ITEMS = (\d+)"), at(r"\.sizeof\(LoadAudioData\) = (\d+)")
    starts = [int.from_bytes(blob[table + 3 * i:table + 3 * i + 3], "little") - code for i in range(n)] + [len(blob)]
    return [blob[a:b] for a, b in zip(starts, starts[1:])]


def loads(g, n):
    """Every load has to end with its song playing. state, song: TAD's own words (vendor/tad/tad-audio.s), by their
    places behind the claim that pins them."""
    state = lambda: g.m.read_byte(MT.SnesWorkRam, g.sym["ES_TAD_BSS"] + 2)
    song = lambda: g.m.read_byte(MT.SnesWorkRam, g.sym["ES_TAD_BSS"] + 12)
    out, stuck, data, wrong = [], 0, pieces(), []

    def sent(k):
        """How many bytes of piece k are not in the sound processor's RAM as they should be."""
        ram, piece = g.m.read_region(MT.SpcRam), data[k]
        head = next((h for h in range(0, 32) if ram.find(piece[h:h + 48]) >= 0), None)
        if head is None:
            return len(piece)
        start = ram.find(piece[head:head + 48])
        return sum(a != b for a, b in zip(piece[head:], ram[start:start + len(piece) - head]))

    def ends(want, what):
        nonlocal stuck
        begun = g.frames
        for _ in range(300):
            g.run(3)
            if song() == want and state() > 0x80 and g.u16("US_MODE") in (0, 2):
                out.append([what, g.frames - begun])
                wrong.append([sent(k) for k in (0, want) if k == 0 or want])
                return True
        stuck += 1
        out.append([what, "NEVER", song(), state(), g.u16("US_MODE")])
        return False

    leave = g.leave

    ok = ends(3, "title")
    for k in range(n):
        if not ok:
            break
        g.run(1 + k % 5)
        leave(2)
        ok = ends(1, "zone 1")
        g.run(7 + k % 3)
        leave(4)
        ok = ok and ends(0, "quiet")
        g.poke("US_HP", 150), g.put(384, 520, 0, 0)
        ok = ok and ends(2, "the Warden")
        g.run(20 + k)
        g.poke("US_WILDER", 2)                                      # his second phase: two commands
        g.run(12)
        leave(2)                                                     # as after a fall
        ok = ok and ends(0, "quiet again")
        leave(0)
        ok = ok and ends(3, "title again")
    return dict(loads=len(out), stuck=stuck, longest=max((o[1] for o in out if o[1] != "NEVER"), default=0), last=out[-3:],
                caught=g.u16("US_CAUGHT"), wrong_bytes=wrong)


def clock(g, _n):
    begin(g)
    was, slow = g.u16("US_STEPS"), g.diag()[5]
    g.run(600)
    return dict(steps=g.u16("US_STEPS") - was, slow_here=g.diag()[5] - slow, rate=g.diag()[10])


def aim(g, _n):
    """Twice the same shot, once with its spark taken away: what differs on the screen is the spark."""
    begin(g)
    walls = {116: (332, 164, 90), 212: (236, 164, 90), 284: (220, 164, 0), 412: (612, 260, 90)}

    def ready(place, gun, mark=1):
        g.run(4)                                    # the trigger is let go
        for i in range(24):
            g.poke("US_A_STATE", 0, 2 * i)
        for i in range(4):
            g.poke("US_E_KIND", 0xFFFF, 2 * i)
        for name, v in dict(US_GUNS=3, US_GUN=2 * gun, US_CHARGES=20, US_TACKS=90, US_GT=60, US_SWAP=0, US_HP=100, US_STEPS=1000).items():
            g.poke(name, v)
        g.m.write_bytes(MT.SnesWorkRam, g.sym["US_OPT"] + 8, bytes((mark, 0)))
        g.put(*place, 0)

    def picture_comes():
        n = g.u16("ES_SFV_SHOWN")
        while g.u16("ES_SFV_SHOWN") == n:
            g.run(1)

    def shot(place, gun, spark, late):
        ready(place, gun)
        g.run(20 + 2 * late)
        picture_comes()
        g.poke("US_STEPS", 1000)
        g.run(2, "b")
        g.pad = {}                                  # (the screenshots hold what was held last)
        out = []
        for _ in range(8):
            if not spark:
                for i in range(4):
                    g.poke("US_E_KIND", 0xFFFF, 2 * i)
            out.append(g.screen())
        return out

    def middle(differs):
        differs[:50], differs[112:], differs[:, :102], differs[:, 122:] = False, False, False, False
        ys, xs = np.nonzero(differs)
        return ((xs.min() + xs.max() + 1) / 2, (ys.min() + ys.max() + 1) / 2, len(xs)) if len(xs) else None

    out = {}
    for gun in (0, 1):
        for far, place in walls.items():
            pics = []
            for mark in (1, 0):
                ready(place, gun, mark)
                g.run(20)
                picture_comes()
                g.poke("US_STEPS", 1000)
                g.run(4)
                pics.append(g.screen())
            mark = middle((pics[0] != pics[1]).any(2))
            off = []
            for late in range(3):
                seen = [middle((a != b).any(2)) for a, b in zip(shot(place, gun, True, late), shot(place, gun, False, late))]
                best = max((s for s in seen if s), key=lambda s: s[2], default=None)
                off.append(best and [best[0] - mark[0], best[1] - mark[1]])
            out[f"{('tacker', 'breaker')[gun]} {far}"] = dict(mark=mark[:2], spark=off)
    return dict(aim=out)


def sights(g, _n):
    begin(g)
    out = {}
    g.run(40)
    still = g.texels()
    g.m.advance(1, {"b": True})
    seen = []
    for _ in range(14):
        g.run(1, "b")
        seen.append(int((g.texels() != still).sum()))
    out["shot"], out["shots"] = max(seen), g.u16("US_SHOTS")
    g.run(120)
    # the figures in the bar against the state, from the map in VRAM
    row = lambda: g.m.read_bytes(MT.SnesVideoRam, 2 * (g.sym["ES_V_SFV_MAP_TEXT"] + 23 * 32), 64)
    figures = {}
    for hp in (100, 87, 63, 42, 19, 5):
        g.poke("US_HP", hp)
        g.run(20)
        figures[hp] = row()[2 * 3:2 * 6].hex()
    out["figures"] = figures
    # a machine before the eye, and not
    g.poke("US_HP", 100)
    g.put(560, 288, 90, 0)
    for i in range(24):
        g.poke("US_A_STATE", 0, 2 * i)
    g.run(20)
    without = g.texels()
    g.poke("US_A_STATE", 4), g.poke("US_A_X", 700 * 32), g.poke("US_A_Z", 288 * 32), g.poke("US_A_YAW", 0)
    g.run(10)
    out["machine"] = int((g.texels() != without).sum())
    g.run(200)
    # its blow: the frame reddens, no colour of the picture changes
    cgram = lambda: np.frombuffer(g.m.read_region(MT.SnesCgRam), "<u2")[:256].copy()
    calm, red = cgram(), 0
    for _ in range(600):
        g.run(1)
        now = cgram()
        if (now[32:] != calm[32:]).any():
            out["picture_changed"] = True
        red = max(red, int((now[:32] != calm[:32]).sum()))
        if red > 20:
            break
    out["red"] = red
    return out


def main():
    what, path = sys.argv[1:3]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    kind = type("Watcher", (Watched, iwf_drive.Person), {}) if what == "person" else Watched
    rom = dict(rom=os.environ["IWF_ROM"]) if "IWF_ROM" in os.environ else {}
    g = kind(seed=n) if what == "person" else kind(**rom)
    out = globals()[what](g, n)
    Path(path).write_text(json.dumps(dict(g.report(), **out), default=lambda v: v.item()))


if __name__ == "__main__":
    main()
