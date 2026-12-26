"""gsu_m7_demo — SuperFX solids as SPRITES over a live Mode 7 floor (docs/notes/gsu.md §8).

Lockstep `Machine` only. WHAT THE DEMO CLAIMS, and the output each claim is
read from:

  * the GSU drew the right sprite atlas — the atlas in Game Pak RAM (Mesen
    memory type GsuWorkRam = 28) equals tools/gsu/opoly_ref.py's bit-exact
    render of the parameters the job itself read (the params block in Game
    Pak RAM), and the GSU's per-object results (visible, screen x / y,
    depth, sprite size) equal the reference's projection;
  * OBJ VRAM received it — OBJ tiles 0..127 equal the reference atlas;
  * OAM places it — slots 0..7 (and their hi-table bits) equal the
    reference's sorted, clipped, sized entries; the other 120 are parked;
  * it is on screen, over the floor — every lit atlas pixel of every placed
    sprite is its palette colour in a screenshot, and the floor shows
    around them (and no sprite shows in the HUD band);
  * the floor and the picture belong to the same camera — the Mode 7
    origin registers' shadows equal the camera the shown picture was drawn
    for;
  * the frame rate — new pictures per frame counted from SCREENSHOTS, equal
    to the runtime's own copy counter;
  * no line exceeds 34 slivers / 32 sprites — counted from OAM;
  * the VBlank holds — the NMI core's HDMAEN write (its last act: the atlas
    copy, the OAM image, the floor and the HDMA re-arm are all behind it)
    lands at least 6 lines before HDMA starts at line 0, on NTSC and PAL,
    at every load; a late NMI skips the copy instead of overrunning; no
    WRAM or Game Pak RAM byte is read before it is written;
  * the first picture is right — the atlas the enter-time job drew, and
    OBJ VRAM, equal the reference (audit-1 F1: a garbled first frame);
  * the hardening — a hung enter job is bounded and reported, a hung job
    at run time is stopped by the NMI watchdog and reported, the fps
    window is a second on both consoles, and the HUD self-check (CRC of
    the shown buffer vs OBJ VRAM) says MATCH, or MISMATCH on a damaged
    VRAM byte;
  * what is on screen, from hardware state alone — sprites re-rendered from
    OAM + OBJ VRAM + CGRAM and the floor from the ROM pose tables + Mode 7
    VRAM at the shown view equal the screenshot, frame after frame;
  * the power rule — with a multiplayer adaptor in port 2 the GSU is never
    started, and the floor still flies.
"""
import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from conftest import run_make

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE))

from machine import Machine, MemoryType  # noqa: E402
import mesen_runner as mr  # noqa: E402
from tools.gsu import opoly_ref as R  # noqa: E402
from tools.gsu import poly_ref as P  # noqa: E402

BUILD = SUPERFORGE / "build"
ROM = BUILD / "gsu_m7_demo.sfc"
GSU_RAM = 28                     # Mesen MemoryType.GsuWorkRam
W, V = MemoryType.SnesWorkRam, MemoryType.SnesVideoRam
OAM, CG = MemoryType.SnesSpriteRam, MemoryType.SnesCgRam
SHOTS = Path("/tmp/e2e_screenshots")

PARAMS_BYTES = 0x7C
REC, OUT = 14, 12


@pytest.fixture(scope="module", autouse=True)
def rom_built():
    r = run_make("gsu_m7_demo")
    assert r.returncode == 0, f"make gsu_m7_demo failed:\n{r.stdout}\n{r.stderr}"
    yield


@pytest.fixture(autouse=True)
def hand_back_the_core():
    yield
    Machine.close_current()


def _map(mp=None):
    return json.loads(((mp or BUILD / "gm7") / "symbol_map.json").read_text())


def _sym(name, mp=None):
    jm = _map(mp)
    for p in [*jm["globals"], *jm["scenes"]["fly"]["placements"]]:
        if p["sym"] == name:
            return p
    raise KeyError(name)


def _gsu_syms(gen=None):
    out = {}
    for line in ((gen or BUILD / "gm7" / "gen") / "gsu_opoly.inc").read_text().splitlines():
        if line.startswith("GSU_") and "=" in line:
            k, v = (t.strip() for t in line.split("=", 1))
            out[k] = int(v.replace("$", "0x"), 0)
    return out


def _s16(x):
    return x - 0x10000 if x & 0x8000 else x


def _words(b):
    return [b[i] | b[i + 1] << 8 for i in range(0, len(b), 2)]


class Demo:
    def __init__(self, m, mp=None, gen=None):
        """`mp` / `gen`: a variant build's map and GSU listing dirs
        (_variant); the shipped build's by default."""
        self.m = m
        self.ctl = _sym("ES_GOBJ_CTL", mp)["start"]
        self.st = _sym("ES_GOP_ST", mp)["start"]
        self.chr = _sym("ES_V_GOBJ_CHR", mp)["start"]
        self.org = _sym("ES_M7ORG", mp)["start"]
        self.view = _sym("ES_GOP_VIEW", mp)["start"]
        self.g = _gsu_syms(gen)
        self.mesh_by_addr = {v: k[len("GSU_MESH_"):].lower()
                             for k, v in self.g.items() if k.startswith("GSU_MESH_")}

    def u16(self, addr):
        return int.from_bytes(self.m.read_bytes(W, addr, 2), "little")

    def c8(self, off):
        return self.m.read_bytes(W, self.ctl + off, 1)[0]

    def press(self, **btn):
        self.m.advance(1, pad1=btn)
        self.m.advance(1)

    def shown(self):
        return self.u16(self.ctl + 6)

    def drawn(self):
        return self.u16(self.ctl + 14)

    def fps(self):
        return self.u16(self.ctl + 12)

    def err(self):
        return self.u16(self.ctl + 26)

    def late(self):
        return self.u16(self.ctl + 32)

    def crcs(self):
        return self.u16(self.ctl + 36), self.u16(self.ctl + 38)

    def shown_view(self):
        """The camera of the picture on screen: recorded at the copy
        (gop_shown), view + 12 (audit-1 F5)."""
        return _words(self.m.read_bytes(W, self.view + 12, 6))

    def halt(self):
        return self.u16(self.st + 4)

    def set_clock(self, clsr):
        self.m.write_bytes(W, self.ctl + 3, bytes([clsr]))

    def quiesce(self):
        """Stop new jobs (GOP_HALT, the power rule's own switch); wait for
        the job in flight to be collected AND shown."""
        self.m.write_bytes(W, self.st + 4, b"\x01\x00")
        for _ in range(12):
            self.m.advance(1)
            if not self.c8(0) and not self.c8(1):     # not busy, nothing ready
                break
        else:
            raise AssertionError("the job in flight was never collected")
        self.m.advance(1)

    def job(self):
        """The params the last job read, out of Game Pak RAM."""
        pw = _words(self.m.read_bytes(GSU_RAM, self.g["GSU_PARAMS"], PARAMS_BYTES))
        n, camx, camy, head, buf = pw[:5]
        objs = []
        for k in range(n):
            r = pw[6 + 7 * k: 6 + 7 * k + 7]
            objs.append(R.Obj(self.mesh_by_addr[r[0]], *r[1:]))
        return n, camx, camy, head, buf, objs

    def outtab(self, n):
        ow = _words(self.m.read_bytes(GSU_RAM, self.g["GSU_OUTTAB"], 8 * OUT))
        return [tuple(_s16(x) for x in ow[6 * k: 6 * k + 5]) for k in range(n)]

    def atlas(self, buf):
        return self.m.read_bytes(GSU_RAM, buf, R.ATLAS_BYTES)

    def vram(self):
        return self.m.read_bytes(V, self.chr * 2, R.ATLAS_BYTES)


def _crc16(data):
    """CRC-16/XMODEM (poly $1021, init 0), bitwise: an independent
    implementation of what gobj_crc_ram / gobj_crc_vram compute by table."""
    c = 0
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) if c & 0x8000 else (c << 1)
            c &= 0xFFFF
    return c


def _hud(m, row, col, n):
    """n characters of the BG3 HUD at (row, col), read from VRAM."""
    tm = _sym("ES_V_TEXT_MAP")["start"]
    raw = m.read_bytes(V, (tm + row * 32 + col) * 2, 2 * n)
    return "".join(chr((int.from_bytes(raw[i:i + 2], "little") & 0x3FF) + 0x20)
                   for i in range(0, len(raw), 2))


ROW_C, ROW_B = 1, 3              # gm7.inc GM7_ROW_C / GM7_ROW_B


def _reference(n, camx, camy, head, objs):
    pix, res = R.frame(R.load_meshes(), objs, camx, camy, head)
    return pix, res, R.pack_obj(pix)


def _oam_entries(m):
    lo = m.read_bytes(OAM, 0, 512)
    hi = m.read_bytes(OAM, 512, 32)   # MAP: ok — the PPU's OAM high table is fixed hardware at OAM byte 512, not an allocation
    out = []
    for s in range(128):
        x, y, t, a = lo[4 * s: 4 * s + 4]
        hb = (hi[s >> 2] >> (2 * (s & 3))) & 3
        out.append((x | (hb & 1) << 8, y, t, a, hb >> 1))
    return out


def _palette_rgb():
    raw = P.palette_bgr15()
    pal = []
    for i in range(16):
        w = int.from_bytes(raw[2 * i:2 * i + 2], "little")
        c5 = [(w >> s) & 31 for s in (0, 5, 10)]
        pal.append(tuple((c << 3) | (c >> 2) for c in c5))
    return pal


def _border(img):
    return (img.size[1] - 224) // 2 - 1 if img.size[1] > 224 else 0


def _drive(d, script):
    for pad, frames in script:
        d.m.advance(frames, pad1=pad)


# turn right six poses (one per two frames): solids straddle the left edge
# (X9) and the right edge (opoly_ref, pose 58 from the start)
EDGE = [({"right": True}, 12)]
SCENES = {
    "boot": ([], 21, 1),                        # fleet, 21.48 MHz
    "edges": (EDGE, 21, 1),
    "geo_slow": ([({"select": True}, 1), ({}, 1), ({"select": True}, 1),
                  ({}, 1)], 10, 0),
}


def _prepare(name, rom=ROM, mp=None, gen=None):
    script, _, clsr = SCENES[name]
    d = Demo(Machine(str(rom)), mp, gen)
    d.m.advance(60)
    d.set_clock(clsr)
    _drive(d, script)
    d.m.advance(10)
    d.quiesce()
    return d


# ---- the picture ----------------------------------------------------------------

@pytest.mark.parametrize("name", list(SCENES))
def test_atlas_and_results_match_reference_and_reach_vram(name):
    d = _prepare(name)
    n, camx, camy, head, buf, objs = d.job()
    assert n == 8
    if name == "geo_slow":
        assert {o.mesh for o in objs} == {"geosphere"}
    pix, res, ref = _reference(n, camx, camy, head, objs)
    assert sum(1 for b in ref if b) > 200, "the reference is empty: the test proves nothing"
    got = d.atlas(buf)
    bad = sum(x != y for x, y in zip(got, ref))
    assert bad == 0, f"{bad} atlas bytes differ from the reference ({name})"
    assert d.outtab(n) == res, "per-object projection / size differ"
    assert d.vram() == ref, "OBJ VRAM tiles 0..127 != the reference atlas"


@pytest.mark.parametrize("name", list(SCENES))
def test_oam_places_the_projection(name):
    d = _prepare(name)
    n, camx, camy, head, buf, objs = d.job()
    _, res, _ = _reference(n, camx, camy, head, objs)
    want, order = R.oam(res, n)
    got = _oam_entries(d.m)
    assert got[:8] == want, f"OAM slots 0..7 differ\n got {got[:8]}\nwant {want}"
    assert all(e[1] == R.OAM_HIDE_Y and e[4] == 0 for e in got[8:]), \
        "an entry outside gsu_obj's 8 is not parked"
    if name == "edges":
        xs = [e[0] for e in want[:len(order)]]
        assert any(x >= 0x100 for x in xs), "no sprite crosses the left edge (X9)"
    # sizes really cover what was drawn: every lit atlas pixel of a placed
    # object lies inside its sprite's tile block
    pix, _, _ = _reference(n, camx, camy, head, objs)
    for slot, k in enumerate(order):
        cx, cy = R.cells()[k]
        big = want[slot][4]
        half = 16 if big else 8
        for y in range(cy - 16, cy + 16):
            for x in range(cx - 16, cx + 16):
                if pix[y][x]:
                    assert cx - half <= x < cx + half and cy - half <= y < cy + half, \
                        f"object {k}: lit pixel ({x},{y}) outside its {2 * half}-px sprite"


@pytest.mark.parametrize("name", ["boot", "edges"])
def test_screenshot_shows_solids_over_the_floor(name):
    _assert_solids_over_the_floor(_prepare(name), f"gsu_m7_{name}")


def _assert_solids_over_the_floor(d, tag):
    """Every lit reference pixel of every placed solid is its palette colour
    in a screenshot, the floor shows around them, the HUD band holds none."""
    n, camx, camy, head, buf, objs = d.job()
    pix, res, _ = _reference(n, camx, camy, head, objs)
    want, order = R.oam(res, n)
    SHOTS.mkdir(parents=True, exist_ok=True)
    path = SHOTS / f"{tag}.png"
    d.m.screenshot(str(path))
    img = Image.open(path).convert("RGB")
    oy = _border(img)
    pal = _palette_rgb()
    checked = 0
    covered = set()
    for slot, k in enumerate(order):
        x9, y, tile, attr, big = want[slot]
        half = 16 if big else 8
        sx = x9 - 512 if x9 >= 256 else x9
        sy = (y + 1) & 0xFF                 # drawn from the line after y
        sy = sy - 256 if sy >= 240 else sy
        cx, cy = R.cells()[k]
        for dy in range(2 * half):
            for dx in range(2 * half):
                px, py = sx + dx, sy + dy
                if not (0 <= px < 256 and R.TOP <= py < 224):
                    continue
                v = pix[cy - half + dy][cx - half + dx]
                if v and (px, py) not in covered:
                    # nearest-first: a nearer sprite owns the pixel
                    assert img.getpixel((px, py + oy)) == pal[v], \
                        f"solid {k} pixel ({px},{py}) not its palette colour"
                    checked += 1
                if v:
                    covered.add((px, py))
    assert checked > 300, f"only {checked} solid pixels on screen"
    # the floor shows around them: many colours below the seam, outside sprites
    floor = {img.getpixel((x, y + oy)) for y in range(R.TOP + 8, 224, 3)
             for x in range(0, 256, 3) if (x, y) not in covered}
    assert len(floor) >= 3, f"the floor is not drawn ({floor})"
    # no sprite in the HUD band: TM there is BG3 only
    hud = {img.getpixel((x, y + oy)) for y in range(0, R.TOP) for x in range(256)}
    assert not (hud & set(pal[2:14])), "a solid's colour shows in the HUD band"


def test_floor_follows_the_shown_picture():
    """While flying under the heaviest load (a picture takes ~3 frames), the
    Mode 7 origin is EVERY frame the camera of the picture on screen — not
    the live camera, which runs ahead of it."""
    d = Demo(Machine(str(ROM)))
    d.m.advance(60)
    d.press(select=True)
    d.press(select=True)                       # geospheres
    d.set_clock(0)
    d.m.advance(20)
    camy_live = _sym("US_CAM_Y")["start"]
    lagged = 0
    for f in range(40):
        d.m.advance(1, pad1={"up": True, "left": 10 <= f < 20})
        vx, vy, vh = d.shown_view()            # recorded at the copy (F5)
        org = _words(d.m.read_bytes(W, d.org, 8))
        assert org == [vx, vy, (vx - 128) & 0xFFFF, (vy - R.PIVOT) & 0xFFFF], \
            f"frame {f}: Mode 7 origin {org} is not the shown picture's camera ({vx}, {vy})"
        if d.u16(camy_live) >> 4 != vy:
            lagged += 1
    assert lagged >= 10, "the live camera never ran ahead: the test proves nothing"


# ---- the frame rate, from screenshots -----------------------------------------------

def _sprite_steps(d, frames, tag):
    """Capture `frames` consecutive screenshots (each spends one frame). For
    each step between two captures: did the rows below the HUD change, and
    how many copies did the runtime count in that step. With no input the
    floor holds still, so a change is a new picture of the solids."""
    SHOTS.mkdir(parents=True, exist_ok=True)
    prev, changed, copies = None, [], []
    s_prev = d.shown()
    for i in range(frames):
        p = SHOTS / f"gsu_m7_fps_{tag}_{i:02d}.png"
        d.m.screenshot(str(p))
        img = Image.open(p).convert("RGB")
        b = _border(img)
        cur = img.crop((0, R.TOP + b, 256, 224 + b)).tobytes()
        s = d.shown()
        if prev is not None:
            changed.append(int(cur != prev))
            copies.append(s - s_prev)
        prev, s_prev = cur, s
    return changed, copies


@pytest.mark.parametrize("tag,selects,clsr,expect", [
    ("fleet_21", 0, 1, (19, 19)),       # 86 faces: every frame a new picture
    ("geo_10", 2, 0, (5, 8)),           # 640 faces @ 10.74 MHz: ~20 fps
])
def test_fps_from_screenshots(tag, selects, clsr, expect):
    d = Demo(Machine(str(ROM)))
    d.m.advance(60)
    for _ in range(selects):
        d.press(select=True)
    d.set_clock(clsr)
    d.m.advance(70)
    changed, copies = _sprite_steps(d, 20, tag)
    n = sum(changed)
    print(f"\nGSU-M7-FPS {tag}: {n} new pictures in 19 frame steps, "
          f"{sum(copies)} copies, counter fps {d.fps()}")
    assert expect[0] <= n <= expect[1], f"{n} new pictures in 19 frame steps"
    # step for step, no tolerance (audit-1 F8): a copy made in one step (in
    # that frame's NMI) is on screen in the next step, one picture per copy
    assert changed[1:] == copies[:-1], f"screen changes {changed} vs copies {copies}"


# ---- the sprite line limits ------------------------------------------------------------

@pytest.mark.parametrize("name", list(SCENES))
def test_no_line_exceeds_the_sprite_limits(name):
    d = _prepare(name)
    ents = _oam_entries(d.m)
    worst_s = worst_t = 0
    for line in range(224):
        sprites = slivers = 0
        for x9, y, tile, attr, big in ents:
            size = 32 if big else 16
            if y == R.OAM_HIDE_Y and not big:
                continue                     # parked
            top = (y + 1) & 0xFF            # drawn from the line after y
            top = top - 256 if top + size > 256 else top
            if not (top <= line < top + size):
                continue
            sprites += 1
            x = x9 - 512 if x9 >= 256 else x9
            slivers += sum(1 for c in range(size // 8) if -8 < x + 8 * c < 256)
        worst_s, worst_t = max(worst_s, sprites), max(worst_t, slivers)
    assert worst_s <= 32 and worst_t <= 34, (worst_s, worst_t)
    assert worst_s > 0, "no sprite placed: the test proves nothing"


# ---- the VBlank ------------------------------------------------------------------------

LINES = {"ntsc": 262, "pal": 312}
VBL_START = 225
HDMA_INIT_HCLOCK = 12            # HDMA initialises at line 0, ~hclock 12


def _late_slack():
    m = re.search(r"^GOBJ_LATE_SLACK\s*=\s*(\d+)",
                  (SUPERFORGE / "engine/features/gsu_obj/gsu_obj.asm").read_text(), re.M)
    return int(m[1])


# The late-start guard lets an NMI through that entered up to GOBJ_LATE_SLACK
# lines late (< 4 lines: the last line before GOBJ_LATEV, to its last
# hclock). Such an NMI must still end before HDMA starts, with a line and a
# half over for the re-arm and the HDMAEN write behind the copy: so a normal
# NMI needs at least slack + 1.5 lines. The measured worst is ~6.0 lines
# (0.5 over); the old threshold, 6.0, sat 0.01 under it.
MARGIN_LINES = _late_slack() + 1.5
# every set at both clocks, pipelined and flying (the pose changes every
# other frame); the heaviest set frame-paced; the heaviest set parked
VBL_LOADS = ([[ms, 8, c, 1, 1] for ms in (0, 1, 2) for c in (1, 0)]
             + [[2, 8, 0, 0, 1], [2, 8, 1, 1, 0]])
VBL_FRAMES = 40


# sta abs / stz abs / sta long $00420C
_HDMAEN_STORES = (bytes([0x8D, 0x0C, 0x42]), bytes([0x9C, 0x0C, 0x42]),
                  bytes([0x8F, 0x0C, 0x42, 0x00]))


def _vblank_run(region, rom=None, mp=None):
    spec = dict(rom=str(rom or "build/gsu_m7_demo.sfc"),
                map=str(mp or "build/gm7/symbol_map.json"),
                frames=VBL_FRAMES, loads=VBL_LOADS)
    r = subprocess.run(
        [sys.executable, str(SUPERFORGE / "tests" / "gsu_m7_vblank_probe.py"),
         json.dumps(spec)],
        capture_output=True, text=True, cwd=str(SUPERFORGE), timeout=1800,
        env=dict(**os.environ, SF_REGION=region))
    line = next((x for x in r.stdout.splitlines() if x.startswith("SFVBL ")), None)
    if line is None:
        pytest.fail(f"{region} probe failed:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    return json.loads(line[len("SFVBL "):])


def _worst_margin(out, region, rom_bytes):
    """(margin in lines, line, hclock, load) of the worst HDMAEN write over
    every load of a probe run; asserts the writes are real stores inside
    VBlank, that EVERY frame has one, pictures flowed and (the shipped build)
    the late guard never fired."""
    lines = LINES[region]
    dead = (lines - VBL_START) * 1364 + HDMA_INIT_HCLOCK
    worst = None
    for res in out["loads"]:
        # A write breakpoint reports the PC AFTER the store. Keep the hits
        # whose preceding instruction really is a store to $420C (bank 0,
        # ROM offset = pc - $8000): MesenRunner occasionally settles a stop
        # elsewhere under host load, and that stop is not a write. How many
        # of those there are says nothing; a frame whose write was MISSED
        # could hide a bad margin, so every frame must show its own
        hits = [(ln, hc, pc, fr) for ln, hc, pc, fr in res["hits"]
                if not pc >> 16 and pc >= 0x8000 and any(
                    rom_bytes[pc - 0x8000 - len(op):pc - 0x8000] == op
                    for op in _HDMAEN_STORES)]
        # (f0 itself may have had its write before the window's first stop)
        want = set(range(res["f0"] + 1, res["f0"] + VBL_FRAMES))
        missed = sorted(want - {fr for *_, fr in hits})
        assert not missed, f"{res['load']}: no HDMAEN store seen in frames {missed}"
        for line, hc, pc, _ in hits:
            assert VBL_START <= line < lines, \
                f"{res['load']}: HDMAEN on line {line} (pc ${pc:06X})"
            margin = (dead - ((line - VBL_START) * 1364 + hc)) / 1364
            if worst is None or margin < worst[0]:
                worst = (margin, line, hc, res["load"])
        assert res["late"] == 0, f"{res['load']}: the late guard fired {res['late']}x"
        assert res["copies"] > 0, f"{res['load']}: no picture was copied"
    return worst


@pytest.mark.parametrize("region", ["ntsc", "pal"])
def test_hdmaen_lands_six_lines_before_hdma_starts(region):
    """The real deadline (audit-1 F2): HDMA initialises at line 0. The NMI
    core's HDMAEN write is its last act, so its line is the VBlank's whole
    margin. Broken on by $420C write at every frame of every load: it must
    land inside VBlank, with MARGIN_LINES (5.5: the late-start guard's slack
    plus 1.5, the guard's own requirement) before line 0; the late-start
    guard must never fire at these loads; pictures must flow. The measured
    worst over these loads is ~6.1 lines, over the pad-driven input matrix
    6.0-6.1 (docs/notes/gsu.md §8.3)."""
    out = _vblank_run(region)
    worst = _worst_margin(out, region, ROM.read_bytes())
    print(f"\nGSU-M7-VBLANK {region}: worst HDMAEN line {worst[1]} hclock "
          f"{worst[2]}, margin {worst[0]:.2f} lines (load {worst[3]})")
    assert worst[0] >= MARGIN_LINES, f"{region}: margin {worst[0]:.2f} lines at {worst}"


def test_nothing_reads_uninitialised_wram_or_game_pak_ram():
    """Boot plus 300 frames, flying under the three sets: no WRAM byte and
    no Game Pak RAM byte (Mesen type 28, the GSU's and the CPU's reads) is
    read before it is written. Audit-1 F1 read the params block before the
    first write, and rpix read past the atlas."""
    d = Demo(Machine(str(ROM)))
    d.m.advance(60)
    for k in range(3):
        d.m.advance(80, pad1={"up": True, "left": k == 1})
        d.press(select=True)
    found = d.m.get_uninitialized_reads([W])
    assert not found, f"WRAM read before written: {[hex(a) for a in found.get(W, [])[:8]]}"
    size = d.m._memory_size(GSU_RAM)
    buf = (mr._AddressCounters * size)()
    d.m._lib.GetMemoryAccessCounts(0, size, GSU_RAM, buf)
    read = sum(1 for c in buf if c.ReadCounter)
    bad = [a for a, c in enumerate(buf) if c.WriteCounter == 0 and c.ReadCounter > 0]
    assert read > 4096, f"only {read} Game Pak RAM bytes read: the counters are not armed"
    assert not bad, f"Game Pak RAM read before written: {[hex(a) for a in bad[:8]]}"


def test_a_late_nmi_skips_the_copy():
    """The late-start guard: an NMI that enters on GOBJ_LATEV or later must
    not start the 24-line copy (it would overrun line 0). Pull LATEV down to
    line 0: every NMI is late, so nothing is copied, LATE counts, OBJ VRAM
    holds; put it back and pictures flow again."""
    d = Demo(Machine(str(ROM)))
    d.m.advance(60)
    latev = d.u16(d.ctl + 30)
    assert latev == VBL_START + 4, f"NTSC late line {latev}"
    d.m.write_bytes(W, d.ctl + 30, b"\x00\x00")
    d.m.advance(2)
    s0, l0, v0 = d.shown(), d.late(), d.vram()
    d.m.advance(20)
    assert d.shown() == s0, "a late NMI copied"
    assert d.vram() == v0, "OBJ VRAM changed under late NMIs"
    assert d.late() - l0 >= 18, f"the guard counted {d.late() - l0} late NMIs in 20"
    d.m.write_bytes(W, d.ctl + 30, latev.to_bytes(2, "little"))
    d.m.advance(10)
    assert d.shown() - s0 >= 8, "pictures did not resume"


# ---- the first picture (audit-1 F1) --------------------------------------------------

def test_first_atlas_is_the_reference():
    """Park on the first frame of scene enter after its job (the RAM CRC is
    written; enter is still in forced blank, so only that job has run): the job drew into buffer 0
    (F1: A = $FFFF had sent it to buffer 1 while buffer 0 was copied), its
    atlas and OBJ VRAM both equal the reference, and the boot self-check's
    two CRCs are the reference's CRC."""
    m = Machine(str(ROM))
    d = Demo(m)
    for _ in range(240):
        m.advance(1)
        if (d.drawn() == 1 and d.shown() == 0 and d.c8(0) == 0
                and d.err() == 0 and d.halt() == 0 and d.crcs()[0]):
            break
    else:
        pytest.fail("never parked between the enter job and the first tick")
    n, camx, camy, head, buf, objs = d.job()
    _, _, ref = _reference(n, camx, camy, head, objs)
    assert sum(1 for x in ref if x) > 200, "the reference is empty: the test proves nothing"
    assert buf == _sym("ES_G_GOBJ_ATLAS")["start"],         f"the first job drew into ${buf:04X}, not buffer 0 (F1)"
    assert d.atlas(buf) == ref, "the first atlas differs from the reference"
    assert d.vram() == ref, "OBJ VRAM after enter differs from the reference"
    want = _crc16(ref)
    m.run_until(lambda _: d.crcs()[1] != 0, 10, "the boot VRAM CRC")
    assert d.crcs() == (want, want), f"boot CRCs {d.crcs()} vs reference {want:04X}"
    assert _hud(m, ROW_C, 1, 30) == f"CRC {want:04X} {want:04X} MATCH    GO 0000"


# ---- the hardening (audit-1 F3) ------------------------------------------------------

def _region_run(region):
    spec = dict(rom="build/gsu_m7_demo.sfc", map="build/gm7/symbol_map.json",
                scene="fly", warm_s=3.0, seconds=2.5,
                words=[["ES_GOBJ_CTL", 26]])
    r = subprocess.run(
        [sys.executable, str(SUPERFORGE / "tests" / "region_probe.py"),
         json.dumps(spec)],
        capture_output=True, text=True, cwd=str(SUPERFORGE), timeout=900,
        env=dict(**os.environ, SF_REGION=region))
    line = next((x for x in r.stdout.splitlines() if x.startswith("SFRGN ")), None)
    if line is None:
        pytest.fail(f"{region} probe failed:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    out = json.loads(line[len("SFRGN "):])
    last = out["words"]["ES_GOBJ_CTL"][-1].to_bytes(26, "little")
    return int.from_bytes(last[24:26], "little"), int.from_bytes(last[12:14], "little")


@pytest.mark.parametrize("region,vblanks", [("ntsc", 60), ("pal", 50)])
def test_fps_window_is_one_second_per_region(region, vblanks):
    """The HUD's fps is pictures per SECOND: the window is read from STAT78
    at arm (60 VBlanks NTSC, 50 PAL). At the boot load (the fleet at 21.48
    MHz) the GSU makes every VBlank, so a full window counts that many."""
    wlen, fps = _region_run(region)
    assert wlen == vblanks, f"{region}: fps window {wlen} VBlanks"
    assert fps == vblanks, f"{region}: {fps} pictures in a one-second window"


# the frame job's entry patched into `bra *` + nop: GO never clears
HANG = bytes([0x05, 0xFE, 0x01])


def test_a_hung_enter_job_is_bounded_and_reported(tmp_path):
    """Patch the frame job's entry in the ROM image into `bra *`: the enter's
    synchronous job never STOPs. gobj_run_sync must give up, stop the GSU,
    record GOBJ_ERR_GO_TIMEOUT (1) and the HUD must say so; the floor still
    flies, on the live camera."""
    rom = bytearray(ROM.read_bytes())
    img = (BUILD / "gm7" / "gen" / "gsu_opoly.bin").read_bytes()
    at = rom.find(img)
    assert at >= 0, "the GSU image is not in the ROM"
    g = _gsu_syms()
    entry = g["GSU_FRAME"] - g["GSU_ORG"]
    rom[at + entry:at + entry + 3] = HANG
    bad = tmp_path / "gsu_m7_hang.sfc"
    bad.write_bytes(bytes(rom))
    m = Machine(str(bad))
    d = Demo(m)
    frames = 0
    while d.err() != 1 and frames < 600:      # power-on DP is random
        m.advance(1)
        frames += 1
    print(f"\nGSU-M7-GO-BOUND: the hung job was stopped after {frames} frames")
    assert d.err() == 1, "no GO-timeout code after 600 frames"
    assert frames >= 20, f"the bound ({frames} frames) is too close to a legal job"
    m.advance(30)
    assert d.halt() & 1, "GOP_HALT's off bit clear: jobs would start"
    assert d.shown() == 0, "a picture was copied after the timeout"
    assert _hud(m, ROW_C, 24, 7) == "GO 0001"
    assert _hud(m, ROW_C, 1, 7) == "CRC OFF"
    assert _hud(m, ROW_B, 1, 23) == "GSU STOPPED: GO TIMEOUT"
    org0 = _words(m.read_bytes(W, d.org, 8))
    m.advance(30, pad1={"up": True})
    assert _words(m.read_bytes(W, d.org, 8))[1] != org0[1], "the floor stopped"


def test_a_hung_job_at_run_time_is_stopped_by_the_watchdog():
    """Patch the frame job's entry in Game Pak RAM (the GSU runs from there)
    while flying: the job in flight finishes, the next one never STOPs. The
    NMI watchdog must stop the GSU within GOBJ_WATCHDOG VBlanks, record
    GOBJ_ERR_WATCHDOG (2) without collecting anything, take the stale solids
    down, show the code on the HUD, and the floor must keep flying."""
    d = Demo(Machine(str(ROM)))
    d.m.advance(60)
    g = _gsu_syms()
    d.m.write_bytes(GSU_RAM, g["GSU_FRAME"], HANG)
    frames = 0
    while d.err() == 0 and frames < 200:
        d.m.advance(1, pad1={"up": True})
        frames += 1
    print(f"\nGSU-M7-WATCHDOG: stopped after {frames} frames")
    assert d.err() == 2, f"no watchdog code after {frames} frames (err {d.err()})"
    assert 55 <= frames <= 70, f"the watchdog fired after {frames} frames (60 VBlanks)"
    s0 = d.shown()
    d.m.advance(3)
    assert d.halt() & 1, "GOP_HALT's off bit clear: jobs would start"
    assert all(e[1] == R.OAM_HIDE_Y for e in _oam_entries(d.m)[:8]), "stale solids stayed up"
    assert _hud(d.m, ROW_C, 24, 7) == "GO 0002"
    org0 = _words(d.m.read_bytes(W, d.org, 8))
    d.m.advance(30, pad1={"up": True})
    assert _words(d.m.read_bytes(W, d.org, 8))[1] != org0[1], "the floor stopped"
    assert d.shown() == s0, "a picture was copied after the watchdog"


GOP_HOLD = 0x02


def _hold_idle(d):
    """Hold the GSU (GOP_HOLD) and wait until nothing is in flight and the
    last picture is copied: the shown buffer is then what OBJ VRAM holds."""
    d.m.write_bytes(W, d.st + 4, bytes([GOP_HOLD, 0]))
    for _ in range(12):
        d.m.advance(1)
        if not d.c8(0) and not d.c8(1):
            break
    else:
        raise AssertionError("the job in flight was never collected")
    d.m.advance(1)


def _self_check(d):
    us_check = _sym("US_CHECK")["start"]
    d.m.advance(1, pad1={"y": True})
    for _ in range(60):
        d.m.advance(1)
        if d.u16(us_check) == 0:
            return
    raise AssertionError("the self-check never finished")


def _shown_buffer(d):
    """The shown buffer's address in Game Pak RAM (GOBJ_SHOWB)."""
    return _sym("ES_G_GOBJ_ATLAS")["start"] + d.c8(21) * R.ATLAS_BYTES


def test_y_self_check_matches_python_crcs():
    """Y: CRC of the shown buffer in Game Pak RAM and of OBJ VRAM, computed
    by the ROM, equal an independent Python CRC of both memories, and the
    HUD says MATCH. The hold is released after (the GSU draws again)."""
    d = Demo(Machine(str(ROM)))
    d.m.advance(90)
    _hold_idle(d)
    s0 = d.shown()
    _self_check(d)
    ram, vram = d.crcs()
    py_ram = _crc16(d.m.read_bytes(GSU_RAM, _shown_buffer(d), R.ATLAS_BYTES))
    py_vram = _crc16(d.vram())
    assert (ram, vram) == (py_ram, py_vram), (
        f"ROM CRCs {ram:04X}/{vram:04X}, Python {py_ram:04X}/{py_vram:04X}")
    assert ram == vram
    assert _hud(d.m, ROW_C, 1, 30) == f"CRC {ram:04X} {vram:04X} MATCH    GO 0000"
    SHOTS.mkdir(parents=True, exist_ok=True)
    d.m.screenshot(str(SHOTS / "gsu_m7_selfcheck.png"))
    assert not d.halt() & GOP_HOLD, "the self-check did not release its hold"
    d.m.advance(10)
    assert d.shown() > s0, "pictures did not resume after the check"


def test_y_self_check_reports_a_damaged_vram_byte():
    d = Demo(Machine(str(ROM)))
    d.m.advance(90)
    _hold_idle(d)
    a = d.chr * 2 + 1500
    b = d.m.read_bytes(V, a, 1)[0]
    d.m.write_bytes(V, a, bytes([b ^ 0x5A]))
    _self_check(d)
    ram, vram = d.crcs()
    assert ram == _crc16(d.m.read_bytes(GSU_RAM, _shown_buffer(d), R.ATLAS_BYTES))
    assert vram == _crc16(d.vram()) and ram != vram
    assert _hud(d.m, ROW_C, 15, 8) == "MISMATCH"


# ---- the floor agreement on the shipped pose tables (audit-1 F6) ----------------

def test_ground_points_on_the_rom_pose_tables():
    """No emulator. The shipped pose tables (the ROM's gm7_poses bins) equal
    the reference's pose coefficients everywhere; then, on a grid of ground
    points (every 25 world px, 400 x 300 px ahead of two cameras, all 64
    headings), a solid's ground point projected by the reference lands where
    the fullsnes Mode 7 formula, fed with the ROM bytes, shows that world
    point. The tolerance is in SCREEN pixels: the solids' projection and the
    floor's quantised tables part by a few pixels at the horizon (measured:
    p99 2.9 px, worst 3.8 px; docs/notes/gsu.md §8.5)."""
    gen = BUILD / "gm7" / "gen"
    ab = (gen / "gm7_poses_ab.bin").read_bytes()
    cd = (gen / "gm7_poses_cd.bin").read_bytes()

    def s16(b, o):
        return int.from_bytes(b[o:o + 2], "little", signed=True)

    S = R.scales()
    bad = sum((s16(ab, h * 1024 + 4 * k), s16(ab, h * 1024 + 4 * k + 2),
               s16(cd, h * 1024 + 4 * k), s16(cd, h * 1024 + 4 * k + 2))
              != R.pose_coeffs(h, k, S)
              for h in range(64) for k in range(R.LINES))
    assert bad == 0, f"{bad} pose coefficients differ from the ROM tables"
    KL, RK, SC = R.klut(S), R.rk32(S), R.sctab(S)
    errs = []
    for h in range(64):
        for camx, camy in ((512, 560), (100, 900)):
            for wx in range(camx - 200, camx + 201, 25):
                for wy in range(camy - 300, camy + 1, 25):
                    o = R.Obj("cube", 0, 0, 0, wx % 1024, wy % 1024, 0)
                    vis, sx, sy, _, _, _ = R.project(o, camx, camy, h, S, KL, RK, SC)
                    if not vis or not (0 <= sx < 256 and R.TOP <= sy < 224):
                        continue
                    k = sy - R.TOP
                    off = h * 1024 + 4 * k
                    A, B = s16(ab, off), s16(ab, off + 2)
                    C, D = s16(cd, off), s16(cd, off + 2)
                    a, b = sx - 128, sy - R.PIVOT
                    X = ((A * a + B * b) >> 8) + camx
                    Y = ((C * a + D * b) >> 8) + camy
                    dx = (X - wx + 512) % 1024 - 512
                    dy = (Y - wy + 512) % 1024 - 512
                    errs.append(max(abs(dx), abs(dy)) / max(S[k] / 256, 1e-9))
    errs.sort()
    p99, worst = errs[int(0.99 * len(errs))], errs[-1]
    print(f"\nGSU-M7-GROUND: {len(errs)} points, median "
          f"{statistics.median(errs):.2f}, p99 {p99:.2f}, worst {worst:.2f} screen px")
    assert len(errs) > 5000, "too few on-screen ground points: the test proves nothing"
    assert p99 <= 3.0 and worst <= 4.0, (p99, worst)


# ---- what is on screen, from hardware state alone ------------------------------------

def _rgb(w):
    return tuple(((w >> sh) & 31) << 3 | ((w >> sh) & 31) >> 2 for sh in (0, 5, 10))


def _render_sprites(oam, vram, cg, obj_base_w):
    """fullsnes OBJ rules, typed here: 4bpp planar tiles, the 16-wide name
    order, X9 and the size bit from the high table, OBSEL 16/32, flips, the
    lower index wins. Returns {(x, y): rgb} of opaque sprite pixels."""
    hi = oam[512:544]
    pal = [_rgb(cg[2 * i] | cg[2 * i + 1] << 8) for i in range(256)]
    out = {}
    for s in range(127, -1, -1):
        x, y, t, a = oam[4 * s:4 * s + 4]
        hb = (hi[s >> 2] >> (2 * (s & 3))) & 3
        x |= (hb & 1) << 8
        size = 32 if hb & 2 else 16
        x = x - 512 if x >= 256 else x
        top = (y + 1) & 0xFF
        name = t | ((a & 1) << 8)
        palno, hf, vf = (a >> 1) & 7, a & 0x40, a & 0x80
        for dy in range(size):
            sy = top + dy
            sy = sy - 256 if sy >= 256 else sy
            if not 0 <= sy < 224:
                continue
            ty = size - 1 - dy if vf else dy
            for dx in range(size):
                sx = x + dx
                if not 0 <= sx < 256:
                    continue
                tx = size - 1 - dx if hf else dx
                tile = ((name & 0x100) | ((((name >> 4) + ty // 8) & 15) << 4)
                        | ((name + tx // 8) & 15))
                if tile >= 256:
                    continue
                wa = obj_base_w + tile * 16 + (ty & 7)
                b0, b1 = vram[wa * 2], vram[wa * 2 + 1]
                b2, b3 = vram[(wa + 8) * 2], vram[(wa + 8) * 2 + 1]
                bit = 7 - (tx & 7)
                c = (((b0 >> bit) & 1) | ((b1 >> bit) & 1) << 1
                     | ((b2 >> bit) & 1) << 2 | ((b3 >> bit) & 1) << 3)
                if c:
                    out[(sx, sy)] = pal[128 + palno * 16 + c]
    return out


def _floor_rgb(ab, cd, vram, cg, cx, cy, h, x, row):
    """The fullsnes Mode 7 per-line formula, fed with the ROM pose bins and
    Mode 7 VRAM; the pose table's line k is the matrix in force on screen
    row TOP + k + 1 (the HDMA table's one-line lead)."""
    def s16(b, o):
        return int.from_bytes(b[o:o + 2], "little", signed=True)

    def clip(v):
        return (v | ~0x3FF) if (v & 0x2000) else (v & 0x3FF)

    def s13(v):
        v &= 0x1FFF
        return v - 0x2000 if v & 0x1000 else v
    k = row - R.TOP - 1
    o = h * 1024 + 4 * k
    A, B, C, D = s16(ab, o), s16(ab, o + 2), s16(cd, o), s16(cd, o + 2)
    hs, vs, X0, Y0 = s13(cx - 128), s13(cy - R.PIVOT), s13(cx), s13(cy)
    xv = ((A * clip(hs - X0)) & ~63) + ((B * row) & ~63) + ((B * clip(vs - Y0)) & ~63) + (X0 << 8)
    yv = ((C * clip(hs - X0)) & ~63) + ((D * row) & ~63) + ((D * clip(vs - Y0)) & ~63) + (Y0 << 8)
    X = ((xv + A * x) >> 8) & 1023
    Y = ((yv + C * x) >> 8) & 1023
    tile = vram[((Y >> 3) * 128 + (X >> 3)) * 2]
    pix = vram[(tile * 64 + (Y & 7) * 8 + (X & 7)) * 2 + 1]
    return _rgb(cg[2 * pix] | cg[2 * pix + 1] << 8)


@pytest.mark.parametrize("tag,selects,clsr", [("fleet_21", 0, 1), ("geo_10", 2, 0)])
def test_screen_rerendered_from_hardware_state(tag, selects, clsr):
    """No reference code. Frame after frame while flying and turning, read
    OAM, OBJ VRAM, CGRAM and the shown view, re-render the sprites and the
    Mode 7 floor from them, and compare with the screenshot: every opaque
    sprite pixel exact, the floor >= 98% of sampled pixels at the SHOWN
    view. On frames where the live camera has run ahead, the floor at the
    live camera must match worse: the check tells the two apart."""
    gen = BUILD / "gm7" / "gen"
    ab = (gen / "gm7_poses_ab.bin").read_bytes()
    cd = (gen / "gm7_poses_cd.bin").read_bytes()
    d = Demo(Machine(str(ROM)))
    d.m.advance(60)
    for _ in range(selects):
        d.press(select=True)
    d.set_clock(clsr)
    d.m.advance(20)
    camx_at, camy_at = _sym("US_CAM_X")["start"], _sym("US_CAM_Y")["start"]
    head_at = _sym("US_HEAD")["start"]
    SHOTS.mkdir(parents=True, exist_ok=True)
    spr_n = spr_bad = 0
    worst_floor, live_worse = 1.0, 0
    for f in range(24):
        d.m.advance(1, pad1={"up": True, "left": f < 12, "right": f >= 12})
        oam = d.m.read_bytes(OAM, 0, 544)
        vram = d.m.read_bytes(V, 0, 0x10000)
        cg = d.m.read_bytes(CG, 0, 512)
        vx, vy, vh = d.shown_view()
        live = (d.u16(camx_at) >> 4, d.u16(camy_at) >> 4, d.u16(head_at))
        p = SHOTS / f"gsu_m7_rerender_{tag}_{f:02d}.png"
        d.m.screenshot(str(p))
        img = Image.open(p).convert("RGB")
        oy = _border(img)
        exp = _render_sprites(oam, vram, cg, d.chr)
        for (x, y), c in exp.items():
            if y < R.TOP:
                continue
            spr_n += 1
            spr_bad += img.getpixel((x, y + oy)) != c

        def floor_match(cx, cy, h):
            ok = n = 0
            for y in range(R.TOP + 2, 224, 4):
                for x in range(1, 256, 5):
                    if (x, y) in exp:
                        continue
                    n += 1
                    ok += img.getpixel((x, y + oy)) == _floor_rgb(ab, cd, vram, cg, cx, cy, h, x, y)
            return ok / max(n, 1)
        fv = floor_match(vx, vy, vh)
        worst_floor = min(worst_floor, fv)
        if live != (vx, vy, vh) and floor_match(*live) < fv - 0.1:
            live_worse += 1
    print(f"\nGSU-M7-RERENDER {tag}: {spr_n} sprite px, {spr_bad} wrong; floor "
          f"worst {worst_floor:.3f}; live camera worse on {live_worse} frames")
    assert spr_n > 2000, f"only {spr_n} sprite pixels: the test proves nothing"
    assert spr_bad == 0, f"{spr_bad} sprite pixels differ from OAM + VRAM + CGRAM"
    assert worst_floor >= 0.98, f"the floor matched only {worst_floor:.3f} at the shown view"
    assert live_worse >= 3, "the live camera never told apart: the floor check proves nothing"


# ---- the power rule ----------------------------------------------------------------------

def test_multitap_keeps_the_gsu_stopped_and_the_floor_flies():
    d = Demo(Machine(str(ROM), port2=mr.PORT2_MULTITAP))
    d.m.advance(90)
    assert d.halt() != 0, "the adaptor was not seen"
    assert d.shown() == 0 and d.drawn() == 0, "a picture was drawn: the GSU ran"
    before = d.m.read_bytes(GSU_RAM, 0, 0x5000)
    org0 = _words(d.m.read_bytes(W, d.org, 8))
    d.m.advance(40, pad1={"up": True})
    assert d.shown() == 0 and d.drawn() == 0
    assert d.m.read_bytes(GSU_RAM, 0, 0x5000) == before, "Game Pak RAM changed: the GSU ran"
    org1 = _words(d.m.read_bytes(W, d.org, 8))
    assert org1[1] != org0[1], "the floor did not fly without the GSU"
    tm = _sym("ES_V_TEXT_MAP")["start"]
    cell = int.from_bytes(d.m.read_bytes(V, (tm + ROW_B * 32 + 1) * 2, 2), "little")
    assert cell & 0x3FF == ord("M") - 0x20, "the HUD does not say why"
    assert _hud(d.m, ROW_B, 1, 25) == "MULTITAP: GSU OFF (POWER)"
    assert _hud(d.m, 0, 0, 32).strip() == "", "the HUD's line 0 is not blank (F10)"
    assert all(e[1] == R.OAM_HIDE_Y for e in _oam_entries(d.m)), "a sprite is placed"


# ---- composing gsu_obj with another VBlank DMA (gsu_v2 audit-2 N1) ---------------
# gsu_obj's two GP-DMA channels are `own_channel`: the NMI core's re-arm must
# never rewrite them from its shadow (zeros for a GP-DMA channel). Audit-2
# added one vblank CGDATA claim WITHOUT own_channel to the fly scene: the
# build passed, the core re-armed all 8 channels, and every atlas copy went
# to INIDISP — a black screen. Each composition below must either build and
# show the solids, or be refused at build time naming why.
#
# Under the engine's per-frame re-arm rule (scene_mgr sm_nmi_core) the core
# re-arms only channels that carry an ACTIVE claim in some scene
# (ES_SM_REARM_MASK); a vblank GP-DMA's channel is never in it, own_channel
# or not, so these compositions now build and show the solids. What can
# still refuse them is the VBlank byte budget (dialog) or OAM ownership
# (oam_sprites).

GM7_FEATURES = ["scene_mgr", "input", "input2", "mtap", "fade", "bg_text",
                "m7c_floor", "mode7_persp", "split_band", "oam_sprites",
                "gsu_obj", "gsu_opoly", "gsu"]      # the Makefile's -I list
SYNTH = ('name = "extra"\nrole = "feature"\n[[claims.hdma]]\nname = "xq"\n'
         'registers = ["CGDATA"]\nband = "scene"\nphase = "vblank"\n{own}'
         '[claims.dma]\nvblank_bytes_per_frame = 32\n'
         'vblank_transfers_per_frame = 1\n')


def _variant(tmp_path, lock, add, extra_toml=None, patch_gsu_obj=None,
             patch_globals=None, patch_scene_mgr=None, patch_gsu_obj_toml=None):
    """gsu_m7_demo with feature `add` in the fly scene (none if `add` is
    None), built in tmp_path by the Makefile's recipe. Returns (stage,
    CompletedProcess, rom, map, gen): stage is the step that failed, or
    "ok"."""
    import shutil
    g, f = tmp_path / "game", tmp_path / "features"
    mp, gen, rom = tmp_path / "map", tmp_path / "gen", tmp_path / "v.sfc"
    with lock():
        shutil.copytree(SUPERFORGE / "game" / "gsu_m7_demo", g)
        shutil.copytree(SUPERFORGE / "engine" / "features", f)
    if extra_toml:
        assert add
        (f / add).mkdir()
        (f / add / "feature.toml").write_text(extra_toml)
    gt = (g / "game.toml").read_text()
    assert '"gsu_obj", "gsu_opoly"]' in gt
    if add:
        (g / "game.toml").write_text(gt.replace(
            '"gsu_obj", "gsu_opoly"]', f'"gsu_obj", "gsu_opoly", "{add}"]'))
    if patch_scene_mgr:
        a = f / "scene_mgr" / "scene_mgr.asm"
        a.write_text(patch_scene_mgr(a.read_text()))
    if patch_gsu_obj:
        a = f / "gsu_obj" / "gsu_obj.asm"
        a.write_text(patch_gsu_obj(a.read_text()))
    if patch_gsu_obj_toml:
        a = f / "gsu_obj" / "feature.toml"
        a.write_text(patch_gsu_obj_toml(a.read_text()))
    gm7gen = BUILD / "gm7" / "gen"
    steps = [
        ("allocate", [sys.executable, "allocator/allocate.py", "--game", g,
                      "--features-dir", f, "--out", mp]),
        ("gsu_asm", [sys.executable, "tools/gsu/asm.py",
                     "engine/features/gsu_opoly/opoly.gsu", "--strict",
                     "-I", gm7gen, "--org-symbol", "ES_G_GOPOLY_IMG",
                     "--map", mp / "symbol_map.json", "-o", gen / "gsu_opoly.bin",
                     "--inc", gen / "gsu_opoly.inc"]),
        ("ca65", ["ca65", "--cpu", "65816", "-I", mp, "-I", "vendor/rom",
                  "-I", g, "-I", gen, "-I", gm7gen,
                  *(x for n in GM7_FEATURES for x in ("-I", f / n)),
                  "--bin-include-dir", gen, "--bin-include-dir", gm7gen,
                  "--bin-include-dir", BUILD / "assets",
                  "-o", tmp_path / "v.o", g / "main.asm"]),
        ("ld65", ["ld65", "-C", "vendor/rom/lorom_gsu_512k.cfg", "-o", rom,
                  tmp_path / "v.o"]),
        ("checksum", [sys.executable, "tools/fix_checksum.py", rom]),
    ]
    gen.mkdir()
    for stage, cmd in steps:
        r = subprocess.run([str(c) for c in cmd], capture_output=True,
                           text=True, cwd=SUPERFORGE)
        if r.returncode:
            return stage, r, None, mp, gen
        if stage == "allocate" and patch_globals:
            gi = mp / "engine_state_globals.inc"
            gi.write_text(patch_globals(gi.read_text()))
    return "ok", r, rom, mp, gen


def _rearm_mask(mp):
    gi = (mp / "engine_state_globals.inc").read_text()
    return int(re.search(r"^ES_SM_REARM_MASK = \$([0-9A-F]+)", gi, re.M)[1], 16)


def _channels(mp, scene="fly"):
    fly = (mp / f"engine_state_{scene}.inc").read_text()
    return {k: int(v) for k, v in re.findall(r"^ES_H_(\w+)_CH = (\d+)", fly, re.M)}


@pytest.mark.parametrize("add,extra,claim", [
    ("extra", SYNTH.format(own=""), "xq"),       # audit-2's composition
    ("vwf", None, "vwfq"),
])
def test_a_shared_vblank_dma_beside_gsu_obj_builds_and_shows_the_solids(
        tmp_path, repo_tree_read_lock, add, extra, claim):
    """A vblank GP-DMA WITHOUT own_channel beside gsu_obj. Under the old
    rule it dropped the short re-arm (the core would have re-armed all 8
    channels, zeroing gsu_obj's), so gsu_obj's .error refused it. Under the
    engine's re-arm rule the core writes only ES_SM_REARM_MASK, which holds
    no vblank claim's channel: the composition builds, gsu_obj's two
    channels are outside the mask, the added claim is really there (the map
    puts it on a vblank channel), and the solids are on screen — OBJ VRAM
    equals the reference atlas and the screenshot shows them over the floor.
    (The added feature's own NMI code is not called by the demo; what is
    under test is the re-arm and the channel placement.)"""
    stage, r, rom, mp, gen = _variant(tmp_path, repo_tree_read_lock, add, extra)
    assert stage == "ok", f"failed at {stage}: {r.stdout}{r.stderr}"
    fly = (mp / "engine_state_fly.inc").read_text()
    assert re.search(rf"^ES_H_{claim.upper()}_CH = \d+ .*phase vblank", fly, re.M), fly
    chans, mask = _channels(mp), _rearm_mask(mp)
    for k in ("GOBJQ", "GOBJO", claim.upper()):
        assert not (mask >> chans[k]) & 1, f"{k} ch{chans[k]} in mask ${mask:02X}"
    print(f"\nGSU-M7-COMPOSE {add}: channels {chans}, re-arm mask ${mask:02X}")
    _assert_n1_solids(_prepare("boot", rom, mp, gen), f"gsu_m7_n1_{add}")


def test_dialog_beside_gsu_obj_is_refused_on_the_vblank_budget(
        tmp_path, repo_tree_read_lock):
    """dialog's VBlank transfers do not fit beside gsu_obj's copy: the
    allocator refuses the composition on the byte budget, naming gsu_obj's
    bytes, its NMI CPU term and dialog's bytes (122 B over before scene_mgr's
    own charge is even added; it used to be refused by gsu_obj's re-arm
    .error)."""
    stage, r, *_ = _variant(tmp_path, repo_tree_read_lock, "dialog")
    msg = r.stdout + r.stderr
    assert stage == "allocate", f"built to {stage}: {msg}"
    assert "VBLANK-DMA over budget in scene 'fly'" in msg, msg
    for who in ("gsu_obj(4130)", f"gsu_obj NMI CPU ({GOBJ_CPU_MC} mc", "dialog("):
        assert who in msg, f"{who!r} not named: {msg}"
    print("\nGSU-M7-COMPOSE dialog: " + next(
        ln for ln in msg.splitlines() if "VBLANK-DMA" in ln).strip())


def test_oam_sprites_beside_gsu_obj_is_refused(tmp_path, repo_tree_read_lock):
    """gsu_obj owns OAM (it parks all 128 entries at enter and DMAs only its
    own 34 bytes per picture); oam_sprites uploads a whole 544-B shadow every
    armed VBlank, which would overwrite gsu_obj's slots and does not fit the
    VBlank beside the copy. That composition was refused only incidentally by
    the old re-arm guard. Now: the allocator refuses it on the byte budget,
    naming oam_sprites; and with the budget doctored to admit it (gsu_obj's
    NMI CPU term zeroed in the variant), gsu_obj's own .error refuses it at
    assembly, naming OAM."""
    stage, r, *_ = _variant(tmp_path / "budget", repo_tree_read_lock, "oam_sprites")
    msg = r.stdout + r.stderr
    assert stage == "allocate", f"built to {stage}: {msg}"
    assert "VBLANK-DMA over budget in scene 'fly'" in msg and "oam_sprites(544)" in msg, msg
    stage, r, *_ = _variant(
        tmp_path / "owner", repo_tree_read_lock, "oam_sprites",
        patch_gsu_obj_toml=lambda t: re.sub(r"^vblank_cpu_mc = \d+", "vblank_cpu_mc = 0",
                                            t, count=1, flags=re.M))
    msg = r.stdout + r.stderr
    assert stage == "ca65", f"built to {stage}: {msg}"
    assert "gsu_obj: composed with oam_sprites - gsu_obj owns OAM" in msg, msg


def _set_mask(text, mask, das=None):
    """The allocator's re-arm masks doctored: ES_SM_REARM_MASK (and, given,
    ES_SM_REARM_DAS_MASK) replaced, the span widened to every channel the
    mask names, so the doctored mask really reaches those channels."""
    text = re.sub(r"^ES_SM_REARM_MASK = \$[0-9A-F]+", f"ES_SM_REARM_MASK = ${mask:02X}",
                  text, count=1, flags=re.M)
    if das is not None:
        text = re.sub(r"^ES_SM_REARM_DAS_MASK = \$[0-9A-F]+",
                      f"ES_SM_REARM_DAS_MASK = ${das:02X}", text, count=1, flags=re.M)
    top = max(c for c in range(8) if (mask >> c) & 1)
    span = int(re.search(r"^ES_SM_HDMA_REARM_BYTES = (\d+)", text, re.M)[1])
    return re.sub(r"^ES_SM_HDMA_REARM_BYTES = \d+",
                  f"ES_SM_HDMA_REARM_BYTES = {max(span, 16 * (top + 1))}",
                  text, count=1, flags=re.M)


@pytest.mark.parametrize("over", ["GOBJQ", "GOBJO"])
def test_gsu_obj_refuses_a_rearm_over_its_channels(tmp_path, repo_tree_read_lock,
                                                   over):
    """The feature's own guard, independent of the allocator: with the
    allocator's re-arm mask doctored to include one of gsu_obj's channels
    (the shape that zeroed them: the core rewriting them from a zero shadow
    every frame), the assembler stops, naming that channel."""
    mp = tmp_path / "map"

    def patch(text):
        ch = _channels(mp)[over]
        return _set_mask(text, _rearm_mask_text(text) | 1 << ch)

    stage, r, _, _, _ = _variant(tmp_path, repo_tree_read_lock, "extra",
                                 SYNTH.format(own="own_channel = true\n"),
                                 patch_globals=patch)
    assert stage == "ca65", f"built to {stage}"
    msg = r.stdout + r.stderr
    assert (f"gsu_obj: the {over.lower()} channel is in the NMI core's re-arm "
            f"mask") in msg, msg


def _rearm_mask_text(text):
    return int(re.search(r"^ES_SM_REARM_MASK = \$([0-9A-F]+)", text, re.M)[1], 16)


def test_an_own_vblank_dma_beside_gsu_obj_builds_and_shows_the_solids(
        tmp_path, repo_tree_read_lock):
    """Audit-2's composition with the extra claim declared own_channel: it
    lands off every HDMA channel (this game pins its HDMA to 4-7, so in the
    span's gaps below them), the re-arm mask holds exactly the HDMA channels
    (none of the three GP-DMAs), and the solids are on screen."""
    stage, r, rom, mp, gen = _variant(tmp_path, repo_tree_read_lock, "extra",
                                      SYNTH.format(own="own_channel = true\n"))
    assert stage == "ok", f"failed at {stage}: {r.stdout}{r.stderr}"
    chans, mask = _channels(mp), _rearm_mask(mp)
    hdma = {chans[k] for k in ("BGM", "M7AB", "M7CD", "TMI")}
    assert mask == sum(1 << c for c in hdma), f"mask ${mask:02X} vs {chans}"
    owned = {chans[k] for k in ("GOBJQ", "GOBJO", "XQ")}
    assert len(owned) == 3 and not owned & hdma, chans
    _assert_n1_solids(_prepare("boot", rom, mp, gen), "gsu_m7_n1_own")


Q_A1B = ("    lda #ES_G_GOBJ_ATLAS_BANK\n"
         "    sta a:GOBJ_REGS + 4             ; A1B: the atlas bank\n")
Q_FIX = ("    lda #ES_H_GOBJQ_DMAP\n"
         "    sta a:GOBJ_REGS + 0             ; DMAP\n"
         "    lda #ES_H_GOBJQ_BBAD\n"
         "    sta a:GOBJ_REGS + 1             ; BBAD: the VMDATA word port\n")
O_A1B = ("    lda #ES_GOBJ_IMG_BANK\n"
         "    sta a:GOBJO_REGS + 4            ; A1B: the OAM image's bank\n")
O_FIX = ("    lda #(ES_H_GOBJO_BBAD << 8) | ES_H_GOBJO_DMAP\n"
         "    sta a:GOBJO_REGS + 0            ; DMAP + BBAD (OAMDATA), one store\n")
ARM_END = "    stz z:GOBJ_LOCK\n    rep #$20\n    .a16\n    rts\n"


def _unguard(text):
    a = text.index("; >>> gobj_rearm_guard")
    b = text.index("; <<< gobj_rearm_guard")
    return text[:a] + text[b:]


def _enter_only(text):
    """rem1's design, for the control: the fixed registers written once at
    enter (end of gobj_arm), never per copy."""
    text = _unguard(text)
    for blk in (Q_A1B, Q_FIX, O_A1B, O_FIX):
        assert text.count(blk) == 1, blk
        text = text.replace(blk, "")
    assert text.count(ARM_END) == 1
    return text.replace(ARM_END, "    stz z:GOBJ_LOCK\n" + Q_A1B + O_A1B + Q_FIX
                        + "    rep #$20\n    .a16\n" + O_FIX + "    rts\n")


@pytest.mark.parametrize("design", ["per_copy", "enter_only"])
def test_the_copy_rearms_its_own_channel_registers(tmp_path, repo_tree_read_lock,
                                                   design):
    """The runtime belt: with BOTH build guards bypassed (gsu_obj's mask
    asserts removed; the allocator's re-arm mask doctored to $FF and its
    span to all 8 channels) the NMI core rewrites gsu_obj's channel
    configuration from a zero shadow after every copy. per_copy (the
    shipped code) still shows the solids, because each copy writes DMAP /
    BBAD / A1B again. enter_only is the control: rem1's write-once design
    under the same mask goes black (Mesen does not read $43xx back, so this
    is what proves the widened mask really reaches the channels)."""
    patch = _unguard if design == "per_copy" else _enter_only
    stage, r, rom, mp, gen = _variant(tmp_path, repo_tree_read_lock, "extra",
                                      SYNTH.format(own="own_channel = true\n"),
                                      patch_gsu_obj=patch,
                                      patch_globals=lambda t: _set_mask(t, 0xFF))
    assert stage == "ok", f"failed at {stage}: {r.stdout}{r.stderr}"
    gi = (mp / "engine_state_globals.inc").read_text()
    assert "ES_SM_HDMA_REARM_BYTES = 128" in gi and "ES_SM_REARM_MASK = $FF" in gi
    if design == "per_copy":
        _assert_n1_solids(_prepare("boot", rom, mp, gen), "gsu_m7_n1_belt")
        return
    d = Demo(Machine(str(rom)), mp, gen)
    d.m.advance(150)
    s0 = d.shown()
    d.m.advance(30)
    assert d.shown() - s0 >= 20, "the control copies nothing: it proves nothing"
    SHOTS.mkdir(parents=True, exist_ok=True)
    path = SHOTS / "gsu_m7_n1_enter_only.png"
    d.m.screenshot(str(path))
    img = Image.open(path).convert("RGB")
    oy = _border(img)
    play = {img.getpixel((x, y + oy)) for y in range(R.TOP + 8, 224, 3)
            for x in range(0, 256, 3)}
    assert play == {(0, 0, 0)}, f"the control is not black ({len(play)} colours)"


def _assert_n1_solids(d, tag):
    s0 = d.shown()
    assert s0 > 0, "no picture was ever copied"
    n, camx, camy, head, buf, objs = d.job()
    _, _, ref = _reference(n, camx, camy, head, objs)
    assert d.vram() == ref, "OBJ VRAM != the reference atlas: the copy missed"
    _assert_solids_over_the_floor(d, tag)


# ---- the re-arm landing late (gsu_v2 audit-3 §4; the engine's re-arm rule) ---------------

LATE_WIN, LATE_REC = 0x7FFFF0, 0x7FFFE8     # WRAM nothing allocates (map: < $0430)
POLL = """\
    ; LATE-REARM PROBE (tests/test_gsu_m7_demo.py): hold the NMI until V reads
    ; a line in [$7FFFF0, $7FFFF2) of the next frame; 0 there = no delay
    lda f:$7FFFF0
    beq @lp_done
@lp_w:
    .a8
    lda a:$213F
    lda a:$2137                 ; SLHV (WRIO.7 = 1, the reset value)
    lda a:$213D
    xba
    lda a:$213D
    and #1
    xba
    rep #$20
    .a16
    cmp f:$7FFFF0
    bcc @lp_c
    cmp f:$7FFFF2
    bcs @lp_c
    sep #$20
    .a8
    bra @lp_done
@lp_c:
    .a16
    sep #$20
    .a8
    bra @lp_w
@lp_done:
    .a8
"""
HOOK_CALL = "    jsr sm_nmi_hook             ; game VBlank work (A8/I16, DB=0)\n    .a8\n"
# The working-state control: what the 128-byte MVN wrote beyond the
# configuration, A2A (bytes 8-9) and NLTR (10), copied from the shadow for
# every re-armed channel right after the re-arm block. Landing after line 0
# it replaces running channels' table addresses and line counters.
REARM_END = "    ; <<< sm_rearm_span\n"
LEAST_WS = 150                   # the control measures 221 rows at line 2
WORKING_STATE = REARM_END + """\
    ; CONTROL (tests/test_gsu_m7_demo.py): the old copy's A2A + NLTR
    rep #$20
    .a16
    .repeat 8, SMC
    .if (ES_SM_REARM_MASK >> SMC) & 1
        lda f:ES_SM_HDMA_LONG + SM_REARM_OFS + SMC * 16 + 8
        sta a:SM_REARM_REGS + SMC * 16 + 8
    .endif
    .endrepeat
    sep #$20
    .a8
    .repeat 8, SMC
    .if (ES_SM_REARM_MASK >> SMC) & 1
        lda f:ES_SM_HDMA_LONG + SM_REARM_OFS + SMC * 16 + 10
        sta a:SM_REARM_REGS + SMC * 16 + 10
    .endif
    .endrepeat
"""


def _poll_after_hook(text):
    assert text.count(HOOK_CALL) == 1
    return text.replace(HOOK_CALL, HOOK_CALL + POLL)


def _poll_and_working_state(text):
    text = _poll_after_hook(text)
    assert text.count(REARM_END) == 1
    return text.replace(REARM_END, WORKING_STATE)


def _das_on_every_rearmed_channel(text):
    """The DAS control: ES_SM_REARM_DAS_MASK = ES_SM_REARM_MASK, so the
    re-arm also writes DAS on the three INDIRECT channels (the Mode 7
    matrices and TM) — HDMA's live data address once line 0 has passed:
    what the old short re-arm's bytes 5-6 did."""
    return _set_mask(text, _rearm_mask_text(text), das=_rearm_mask_text(text))


def _late_rows(rom, mp, gen, line, tag):
    """The demo with the NMI held until `line` of the next frame (so the
    re-arm and HDMAEN land there), 80 frames in: the screenshot's rows
    that differ from the undelayed run's by more than 64 pixels, and where
    the NMI ended (V, from nmi_overrun_probe's latch)."""
    from tools.nmi_overrun_probe import NmiOverrunProbe
    shots = {}
    for ln in (0, line):
        d = Demo(Machine(str(rom)), mp, gen)
        probe = NmiOverrunProbe(d.m, channel=3, rec=LATE_REC)
        probe.install()
        d.m.advance(20)
        d.m.write_bytes(W, LATE_WIN - 0x7E0000, ln.to_bytes(2, "little")
                        + (ln + 60).to_bytes(2, "little"))
        d.m.advance(60)
        path = SHOTS / f"gsu_m7_late_{tag}_{ln}.png"
        SHOTS.mkdir(parents=True, exist_ok=True)
        d.m.screenshot(str(path))
        shots[ln] = (Image.open(path).convert("RGB"), probe.nmi_end(), d.shown())
        Machine.close_current()
    base, got = shots[0][0], shots[line][0]
    assert shots[line][2] > 20, "no pictures flowed under the delay"
    oy = _border(base)
    rows = [sum(got.getpixel((x, y + oy)) != base.getpixel((x, y + oy))
                for x in range(256)) for y in range(224)]
    bad = [y for y, n in enumerate(rows) if n > 64]
    return bad, shots[line][1]


def _late_build(tmp_path, lock, patch_scene_mgr, **kw):
    stage, r, rom, mp, gen = _variant(tmp_path, lock, None,
                                      patch_scene_mgr=patch_scene_mgr, **kw)
    assert stage == "ok", f"failed at {stage}: {r.stdout}{r.stderr}"
    return rom, mp, gen


@pytest.mark.parametrize("line", [2, 20, 40, 120])
def test_a_rearm_landing_late_never_tears_the_floor(tmp_path,
                                                    repo_tree_read_lock, line):
    """The engine's re-arm rule: the per-frame re-arm writes configuration
    (DMAP, BBAD, A1T, A1B, DASB) on every re-armed channel, DAS only where
    no scene runs the channel as indirect HDMA, and never A2A / NLTR, so it
    is harmless at any line it lands on. This demo re-arms ch4-7 (mask $F0)
    and three of them are indirect (the Mode 7 matrices and TM: DAS mask
    $40). The NMI is held until `line` of the next frame, so the re-arm and
    HDMAEN land there. The floor is the output: every screenshot row below
    the HUD equals the undelayed run's. The probe's latch proves where the
    NMI ended. With DAS re-armed on the indirect channels (the old short
    re-arm): 0 rows at line 2 and 20, ~110 at line 40, ~35 at 120."""
    rom, mp, gen = _late_build(tmp_path, repo_tree_read_lock, _poll_after_hook)
    gi = (mp / "engine_state_globals.inc").read_text()
    assert "ES_SM_HDMA_REARM_BYTES = 128" in gi
    assert "ES_SM_REARM_MASK = $F0" in gi and "ES_SM_REARM_DAS_MASK = $40" in gi
    bad, (v, h) = _late_rows(rom, mp, gen, line, "after")
    print(f"\nGSU-M7-LATE line {line}: NMI ended on line {v} (hclock {h}), "
          f"{len(bad)} differing rows")
    assert line <= v <= line + 3, f"the NMI ended on line {v}, not near {line}"
    assert not bad, f"rows {bad[:6]}... differ ({len(bad)})"


@pytest.mark.parametrize("line,control,least", [
    (40, "das", 80), (120, "das", 25), (2, "working_state", LEAST_WS)])
def test_the_control_copies_do_tear_the_floor(tmp_path, repo_tree_read_lock,
                                              line, control, least):
    """The probe can see a tear. Two controls, each the same build with one
    thing the rule forbids put back: `das` writes DAS on the indirect
    channels too (ES_SM_REARM_DAS_MASK = the mask; the old short re-arm's
    bytes 5-6; line 40: ~106 rows measured, line 120: ~36), and
    `working_state` also copies A2A + NLTR (what the old 128-byte MVN wrote
    beyond the configuration) right after the re-arm block. Each tears the
    same floor at the same lines."""
    if control == "das":
        rom, mp, gen = _late_build(tmp_path, repo_tree_read_lock, _poll_after_hook,
                                   patch_globals=_das_on_every_rearmed_channel)
        assert "ES_SM_REARM_DAS_MASK = $F0" in (mp / "engine_state_globals.inc").read_text()
    else:
        rom, mp, gen = _late_build(tmp_path, repo_tree_read_lock,
                                   _poll_and_working_state)
    bad, (v, _) = _late_rows(rom, mp, gen, line, control)
    print(f"\nGSU-M7-LATE control {control} line {line}: NMI ended on line {v}, "
          f"{len(bad)} torn rows")
    assert line <= v <= line + 3, f"the NMI ended on line {v}, not near {line}"
    assert len(bad) >= least, f"the control tore only {len(bad)} rows"


# ---- the byte budget charges gsu_obj's NMI CPU time (gsu_v2 audit-3 R4) ----------------

WORST_MARGIN_MC = 6.0 * 1364     # the measured worst margin (docs/notes/gsu.md §8.3)
DMA_MC = 8                       # [dma] cost_mc_per_byte
GOBJ_CPU_MC = 7360               # gsu_obj's declared vblank_cpu_mc (feature.toml)
ADMITTED = 284                   # 5952 - 4130 - 3 x 128 - 920 (CPU) - 234 (scene_mgr)


def _synth_bytes(own, n):
    return SYNTH.format(own=own).replace("vblank_bytes_per_frame = 32",
                                         f"vblank_bytes_per_frame = {n}")


def _gobj_dma():
    import tomllib
    ft = tomllib.loads((SUPERFORGE / "engine/features/gsu_obj/feature.toml").read_text())
    return ft["claims"]["dma"]


def _sm_charge():
    """scene_mgr's own NMI time as the allocator charged it to this build
    (the report's `+ N scene_mgr` term, bytes): its core and its re-arm block,
    shaped by the re-arm masks, which an extra own_channel claim does not
    change."""
    rep = (BUILD / "gm7" / "allocation_report.txt").read_text()
    return int(re.search(r"VBLANK-DMA .* \+ (\d+) scene_mgr/", rep)[1])


def _admitted_extra():
    """The most vblank bytes one extra own_channel claim (one transfer) can
    add beside gsu_obj, from the allocator's own numbers: usable bytes less
    gsu_obj's bytes, the arm cost of every transfer past the first, the NMI
    CPU time gsu_obj declares, and scene_mgr's own NMI time."""
    sys.path.insert(0, str(SUPERFORGE / "allocator"))
    from schemas import load_substrate
    sub = load_substrate(SUPERFORGE / "allocator" / "substrate.toml")
    dma = _gobj_dma()
    cpu = -(-dma["vblank_cpu_mc"] // sub.dma_mc_per_byte)
    return (sub.vblank_usable_bytes - dma["vblank_bytes_per_frame"] - cpu
            - _sm_charge()
            - sub.vblank_arm_cost * dma["vblank_transfers_per_frame"])  # (3 + 1 - 1) arms


def test_gsu_obj_declares_its_nmi_cpu_time_and_the_allocator_charges_it():
    """The report charges gsu_obj's bytes, its arm cost, its declared NMI CPU
    time (at 8 mc/B) and scene_mgr's own NMI time, and the map carries the
    declaration."""
    mc = _gobj_dma()["vblank_cpu_mc"]
    assert mc == GOBJ_CPU_MC
    rep = (BUILD / "gm7" / "allocation_report.txt").read_text()
    assert re.search(rf"VBLANK-DMA 4130 \+ 256 arm \+ {-(-mc // DMA_MC)} NMI CPU "
                     rf"\+ 234 scene_mgr/5952 B/frame \(3 transfers\)", rep), rep
    assert f'"vblank_cpu_mc": {mc}' in (BUILD / "gm7" / "symbol_map.json").read_text()


def test_the_admitted_extra_dma_stays_inside_the_measured_margin(
        tmp_path, repo_tree_read_lock):
    """R4: the byte budget used to admit 1,438 B (~8.4 lines) of extra
    own_channel DMA beside gsu_obj against ~6.0 lines of real margin. Now:
      * the limit is exactly what the allocator says (that many bytes
        build, one more is refused naming gsu_obj's NMI CPU term and
        scene_mgr's own NMI time), and
      * limit + the extra transfer's arm cost, at 8 mc a byte, is inside the
        measured worst margin; and
      * a REAL GP-DMA of that many bytes added to the NMI (after the copy,
        before the re-arm and HDMAEN) still lands HDMAEN before line 0."""
    limit = _admitted_extra()
    assert limit == ADMITTED, limit
    arm = 128
    assert (limit + arm) * DMA_MC <= WORST_MARGIN_MC, \
        f"{limit} B + arm = {(limit + arm) * DMA_MC} mc > {WORST_MARGIN_MC:.0f} mc"
    old = 5952 - 4130 - 3 * arm                   # before the CPU term: 1,438 B
    assert (old + arm) * DMA_MC > WORST_MARGIN_MC, "the old limit was inside the margin"
    own = "own_channel = true\n"
    stage, r, rom, mp, gen = _variant(tmp_path / "ok", repo_tree_read_lock,
                                      "extra", _synth_bytes(own, limit))
    assert stage == "ok", f"{limit} B refused at {stage}: {r.stdout}{r.stderr}"
    stage, r, *_ = _variant(tmp_path / "over", repo_tree_read_lock, "extra",
                            _synth_bytes(own, limit + 1))
    assert stage == "allocate", f"{limit + 1} B built to {stage}"
    msg = r.stdout + r.stderr
    assert f"gsu_obj NMI CPU ({GOBJ_CPU_MC} mc at 8 mc/B)" in msg, msg
    assert "scene_mgr NMI core + HDMA re-arm" in msg, msg
    # the real thing: a GP-DMA of `limit` bytes on ch3 (open bus -> ROM, so
    # state-free), after the copy and before the re-arm and HDMAEN
    stage, r, rom, mp, gen = _variant(
        tmp_path / "run", repo_tree_read_lock, None,
        patch_scene_mgr=lambda t: _extra_dma_after_hook(t, limit))
    assert stage == "ok", f"failed at {stage}: {r.stdout}{r.stderr}"
    out = _vblank_run("ntsc", rom, mp / "symbol_map.json")
    worst = _worst_margin(out, "ntsc", rom.read_bytes())
    print(f"\nGSU-M7-ADMITTED {limit} B extra DMA: worst margin {worst[0]:.2f} lines")
    assert worst[0] >= 0.4, f"HDMAEN {worst[0]:.2f} lines before line 0: {worst}"


def _extra_dma_after_hook(text, n):
    assert text.count(HOOK_CALL) == 1
    return text.replace(HOOK_CALL, HOOK_CALL + f"""\
    ; ADMITTED-EXTRA PROBE: a real GP-DMA of {n} bytes on ch3, B-bus $21FF
    ; (open bus) -> bank-0 ROM (a write the cart ignores): costs the time only
    rep #$20
    .a16
    lda #$FF80
    sta a:$4330                 ; DMAP = $80 (B -> A), BBAD = $FF
    lda #$8000
    sta a:$4332                 ; A1T
    lda #{n}
    sta a:$4335                 ; DAS
    sep #$20
    .a8
    stz a:$4334                 ; A1B
    lda #$08
    sta a:$420B                 ; MDMAEN ch3
""")
