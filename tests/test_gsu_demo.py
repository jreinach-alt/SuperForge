"""gsu_demo — SuperFX (GSU-2) polygons, end to end (docs/notes/gsu.md).

Lockstep `Machine` only. WHAT THE DEMO CLAIMS, and the output each claim is
read from:

  * the cart says it is a SuperFX cart — the header bytes in the built .sfc
    ($FFD5/$FFD6/$FFD8 and the extended header's $FFBD), derived by the
    allocator from the gsu_ram claims;
  * the GSU drew the right picture — the bitmap in Game Pak RAM (Mesen
    memory type GsuWorkRam = 28) equals tools/gsu/poly_ref.py's bit-exact
    render of the SAME angles / object count / mix, read back from the
    demo's own state, for two compositions and both GSU clocks;
  * VRAM received it — the canvas CHR equals the Game Pak RAM bitmap;
  * it is on screen — every canvas pixel of a screenshot is the palette
    colour of the reference pixel (and the shapes are not empty);
  * the copy is atomic — the forced-blank band's RELEASE (the INIDISP write
    that ends it, caught by a write breakpoint on $2100) lands above the
    canvas's first line on every copy frame, at two loads;
  * the frame rate — new pictures counted from SCREENSHOTS of the canvas rows
    only, and equal step for step to the runtime's own copy counter; the
    HUD's fps window is one second on NTSC and on PAL;
  * the self-check — the CRC of Game Pak RAM's canvas and the CRC of VRAM's
    canvas, computed by the ROM at boot and on X, equal Python's CRC of the
    same memory, and the HUD says MATCH (or MISMATCH when VRAM is damaged);
  * the GO bound — a job that never STOPs is stopped by gsu_run_sync's
    bound, recorded as an error code and shown on the HUD;
  * the power rule — with a multiplayer adaptor in port 2 the GSU is never
    started (no copy is ever made, and Game Pak RAM — never written, so it
    holds its power-on contents — does not change) and the HUD says why.

Reading a quiescent bitmap: the demo is paused (Start) so every job draws
the same picture, then `GP_HALT` (the power rule's own switch) stops new
jobs; the one in flight finishes and is collected within two frames.
"""
import json
import os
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
from tools.gsu import poly_ref as P  # noqa: E402

BUILD = SUPERFORGE / "build"
ROM = BUILD / "gsu_demo.sfc"
GSU_RAM = 28                     # Mesen MemoryType.GsuWorkRam
W, V = MemoryType.SnesWorkRam, MemoryType.SnesVideoRam
SHOTS = Path("/tmp/e2e_screenshots")


@pytest.fixture(scope="module", autouse=True)
def rom_built():
    r = run_make("gsu_demo")
    assert r.returncode == 0, f"make gsu_demo failed:\n{r.stdout}\n{r.stderr}"
    yield


@pytest.fixture(autouse=True)
def hand_back_the_core():
    yield
    Machine.close_current()


def _map():
    return json.loads((BUILD / "gd" / "symbol_map.json").read_text())


def _sym(name):
    jm = _map()
    for p in [*jm["globals"], *jm["scenes"]["play"]["placements"]]:
        if p["sym"] == name:
            return p
    raise KeyError(name)


def _u16(m, addr):
    return int.from_bytes(m.read_bytes(W, addr, 2), "little")


class Demo:
    def __init__(self, m):
        self.m = m
        self.gp = _sym("ES_GPOLY_ST")["start"]
        self.ctl = _sym("ES_GSU_CTL")["start"]
        self.canvas = _sym("ES_G_GSU_CANVAS")["start"]
        self.chr = _sym("ES_V_GSU_CHR")["start"]

    def press(self, **btn):
        self.m.advance(1, pad1=btn)
        self.m.advance(1)

    def state(self):
        a1, a2, n, mix, halt = (_u16(self.m, self.gp + i) for i in range(0, 10, 2))
        return a1, a2, n, "ico" if mix else "mixed", halt

    def shown(self):
        return _u16(self.m, self.ctl + 2)

    def band_end(self):
        return _u16(self.m, self.ctl + 10)

    def busy(self):
        return self.m.read_bytes(W, self.ctl, 1)[0]

    def quiesce(self):
        """Pause; wait for TWO copies (the first may be a job started before
        the pause, still carrying the previous angles — a job can span three
        frames at 10.74 MHz); stop new jobs through GP_HALT; wait for the job
        in flight to be collected."""
        self.press(start=True)
        s0 = self.shown()
        for _ in range(30):
            if self.shown() >= s0 + 2:
                break
            self.m.advance(1)
        else:
            raise AssertionError("no two copies within 30 frames of pausing")
        self.m.write_bytes(W, self.gp + 8, b"\x01\x00")
        for _ in range(10):
            self.m.advance(1)
            if not self.busy():
                break
        else:
            raise AssertionError("the job in flight was never collected")
        self.m.advance(1)

    def bitmap(self):
        return self.m.read_bytes(GSU_RAM, self.canvas, 16384)

    def vram(self):
        return self.m.read_bytes(V, self.chr * 2, 16384)


def _crc16(data):
    """CRC-16/XMODEM (poly $1021, init 0), bitwise: an independent
    implementation of what gsu_crc_ram / gsu_crc_vram compute by table."""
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
                   for i in range(0, 2 * n, 2))


def _border(img):
    """Rows of overscan in a Mesen capture before display line 0: the first
    active line (line 1) is at y = 7 of a 239-row capture."""
    return (img.size[1] - 224) // 2 - 1 if img.size[1] > 224 else 0


def _reference(a1, a2, n, mix):
    pix, _ = P.render(P.load_meshes(), mix, n, a1, a2)
    return pix, P.pack_4bpp(pix)


# ---- the cart ---------------------------------------------------------------

def test_header_is_a_superfx_cart():
    rom = ROM.read_bytes()
    assert rom[0x7FD5] == 0x20, "map mode: slow LoROM"
    assert rom[0x7FD6] == 0x14, "chipset: ROM + GSU + RAM"
    assert rom[0x7FD8] == 0x00, "SRAM size must be 0 on a GSU cart"
    assert rom[0x7FDA] == 0x33, "extended header present"
    top = max(_sym("ES_G_GSU_CANVAS")["start"] + _sym("ES_G_GSU_CANVAS")["size"],
              _sym("ES_G_GPOLY_IMG")["start"] + _sym("ES_G_GPOLY_IMG")["size"])
    assert (1024 << rom[0x7FBD]) >= top, "$FFBD must cover the placed RAM"
    assert (1024 << (rom[0x7FBD] - 1)) < top, "$FFBD is the smallest that fits"


# ---- the picture --------------------------------------------------------------

@pytest.mark.parametrize("config", ["boot", "max_ico_slow"])
def test_bitmap_matches_reference_and_reaches_vram(config):
    d = Demo(Machine(str(ROM)))
    d.m.advance(90)
    if config == "max_ico_slow":
        d.press(select=True)                   # icosahedra only
        for _ in range(16):
            d.press(up=True)                   # 8 -> 24 objects
        d.press(l=True)                        # 21.48 -> 10.74 MHz
        d.m.advance(30)
    d.quiesce()
    a1, a2, n, mix, halt = d.state()
    assert halt == 1
    if config == "max_ico_slow":
        assert (n, mix) == (24, "ico")
    pix, ref = _reference(a1, a2, n, mix)
    got = d.bitmap()
    bad = sum(x != y for x, y in zip(got, ref))
    assert bad == 0, f"{bad} bitmap bytes differ from the reference ({config})"
    assert any(ref), "the reference is empty: the test would prove nothing"
    assert d.vram() == got, "VRAM canvas CHR != the Game Pak RAM bitmap"


def test_screenshot_shows_the_shapes():
    d = Demo(Machine(str(ROM)))
    d.m.advance(90)
    d.quiesce()
    a1, a2, n, mix, _ = d.state()
    pix, _ = _reference(a1, a2, n, mix)
    SHOTS.mkdir(parents=True, exist_ok=True)
    path = SHOTS / "gsu_demo_paused.png"
    d.m.screenshot(str(path))
    img = Image.open(path).convert("RGB")
    pal = []
    raw = P.palette_bgr15()
    for i in range(16):
        w = int.from_bytes(raw[2 * i:2 * i + 2], "little")
        c5 = [(w >> s) & 31 for s in (0, 5, 10)]
        pal.append(tuple((c << 3) | (c >> 2) for c in c5))
    # Mesen's capture carries the overscan border: the canvas's line 72
    # lands on row 72 + top border. Find the border once, then demand every
    # canvas pixel.
    oy = 72 + _border(img)
    bad = [(x, y) for y in range(128) for x in range(256)
           if img.getpixel((x, y + oy)) != pal[pix[y][x]]]
    assert not bad, f"{len(bad)} canvas pixels differ, first {bad[:5]} (offset {oy})"
    lit = sum(1 for y in range(128) for x in range(256) if pix[y][x])
    assert lit > 3000, "the shapes are missing"


BAND_FRAMES = 120


def _release_lines(rom, nobj, mix, clsr):
    """Every $2100 write's (pc, scanline, frame) over BAND_FRAMES frames at one
    load, set through the demo's own state while the CPU is stopped."""
    from mesen_runner import MemoryType as MT, MesenRunner  # noqa: E402
    gp, ctl = _sym("ES_GPOLY_ST")["start"], _sym("ES_GSU_CTL")["start"]
    r = MesenRunner()
    r.boot_rom(str(rom), frames=150)
    hits = []
    try:
        r.debug_break()
        r.write_bytes(MT.SnesWorkRam, gp + 4, nobj.to_bytes(2, "little"))
        r.write_bytes(MT.SnesWorkRam, gp + 6, mix.to_bytes(2, "little"))
        r.write_bytes(MT.SnesWorkRam, ctl + 1, bytes([clsr]))
        with r.breakpoints([(MT.SnesMemory, 0x2100, "write")]):
            f0 = None
            while True:
                if not r.run_to_break(max_frames=200):
                    break
                st = r.snes_state_snapshot()
                fr = r.ppu_frame_count()
                f0 = fr if f0 is None else f0
                if fr - f0 > BAND_FRAMES:
                    break
                hits.append((st.cpu_pc, r._ppu_scanline(), fr))
    finally:
        r.stop()
    return hits


@pytest.mark.parametrize("load,nobj,mix,clsr,copies_min", [
    ("mixed8_21", 8, 0, 1, BAND_FRAMES - 2),        # a copy every frame
    ("ico24_10", 24, 1, 0, BAND_FRAMES // 4 - 2),   # a copy every 4th frame
])
def test_band_release_is_above_the_canvas(load, nobj, mix, clsr, copies_min):
    """The band ends where sm_blank_release writes INIDISP. The NMI's own
    commit and sm_blank_force write $2100 inside VBlank (line >= 225); the
    release is the one store that lands on a displayed line, and only on
    frames that copied. Every one of those must be above the canvas (line
    72), across the whole window."""
    hits = _release_lines(ROM, nobj, mix, clsr)
    assert hits, "nothing wrote $2100"
    shown = [(pc, sl, fr) for pc, sl, fr in hits if sl < 225]
    pcs = {}
    for pc, _, _ in shown:
        pcs[pc] = pcs.get(pc, 0) + 1
    assert pcs, "no $2100 write on a displayed line: the band was never released mid-frame"
    rel_pc = max(pcs, key=pcs.get)                  # sm_blank_release's store
    rel = [sl for pc, sl, _ in shown if pc == rel_pc]
    print(f"\nGSU-BAND {load}: {len(rel)} releases, lines {min(rel)}..{max(rel)} "
          f"(pc ${rel_pc:06X}); other displayed-line hits {len(shown) - len(rel)}")
    assert len(rel) >= copies_min, f"{len(rel)} releases in {BAND_FRAMES} frames"
    assert max(rel) < 72, f"the band was released on line {max(rel)}: past the canvas top"
    assert min(rel) > 0, f"release on line {min(rel)}: the band did not run past VBlank?"


# ---- the frame rate, from screenshots -------------------------------------------

def _canvas_steps(d, frames, tag):
    """Capture `frames` consecutive screenshots (each spends one frame). For
    each step between two captures: did the CANVAS rows (display lines
    72..199 only: the HUD below them never counts) change, and how many
    copies did the runtime count in that step."""
    SHOTS.mkdir(parents=True, exist_ok=True)
    prev, changed, copies = None, [], []
    s_prev = d.shown()
    for i in range(frames):
        p = SHOTS / f"gsu_fps_{tag}_{i:02d}.png"
        d.m.screenshot(str(p))
        img = Image.open(p).convert("RGB")
        b = _border(img)
        cur = img.crop((0, 72 + b, 256, 200 + b)).tobytes()
        s = d.shown()
        if prev is not None:
            changed.append(int(cur != prev))
            copies.append(s - s_prev)
        prev, s_prev = cur, s
    return changed, copies


@pytest.mark.parametrize("tag,ups,select,slow,expect", [
    ("boot_60", 0, False, False, (19, 19)),       # 8 mixed @ 21 MHz
    ("ico12_30", 4, True, True, (9, 10)),         # 12 ico @ 10.74 MHz
    ("ico24_15", 16, True, True, (4, 5)),         # 24 ico @ 10.74 MHz
])
def test_fps_from_screenshots(tag, ups, select, slow, expect):
    d = Demo(Machine(str(ROM)))
    d.m.advance(60)
    if select:
        d.press(select=True)
    for _ in range(ups):
        d.press(up=True)
    if slow:
        d.press(r=True)
    d.m.advance(30)
    changed, copies = _canvas_steps(d, 20, tag)
    n = sum(changed)
    print(f"\nGSU-FPS {tag}: {n} new pictures in 19 frame steps, {sum(copies)} copies")
    assert expect[0] <= n <= expect[1], f"{n} new pictures in 19 frame steps"
    # step for step, no tolerance: a copy made in one step (in that frame's
    # NMI) is on screen in the next step, one new picture per copy
    assert changed[1:] == copies[:-1], f"screen changes {changed} vs copies {copies}"


def _region_run(region):
    spec = dict(rom="build/gsu_demo.sfc", map="build/gd/symbol_map.json",
                scene="play", warm_s=3.0, seconds=2.5,
                words=[["ES_GSU_CTL", 14]])
    r = subprocess.run(
        [sys.executable, str(SUPERFORGE / "tests" / "region_probe.py"),
         json.dumps(spec)],
        capture_output=True, text=True, cwd=str(SUPERFORGE), timeout=900,
        env=dict(**os.environ, SF_REGION=region))
    line = next((x for x in r.stdout.splitlines() if x.startswith("SFRGN ")), None)
    if line is None:
        pytest.fail(f"{region} probe failed:\n{r.stdout}\n{r.stderr}")
    out = json.loads(line[len("SFRGN "):])
    last = out["words"]["ES_GSU_CTL"][-1].to_bytes(14, "little")
    return int.from_bytes(last[12:14], "little"), int.from_bytes(last[8:10], "little")


@pytest.mark.parametrize("region,vblanks", [("ntsc", 60), ("pal", 50)])
def test_fps_window_is_one_second_per_region(region, vblanks):
    """The HUD's fps is pictures per SECOND on both consoles: the window is
    read from STAT78 at arm (60 VBlanks NTSC, 50 PAL). At the boot load the
    GSU makes every VBlank, so the last full window counts exactly that many."""
    wlen, fps = _region_run(region)
    assert wlen == vblanks, f"{region}: fps window {wlen} VBlanks"
    assert fps == vblanks, f"{region}: {fps} pictures in a one-second window"


# ---- the self-check and the GO bound ----------------------------------------

ROW_C = 25


def _ctl_u16(d, off):
    return _u16(d.m, d.ctl + off)


def _wait_check(d):
    us_check = _sym("US_CHECK")["start"]
    for _ in range(60):
        if _u16(d.m, us_check) == 0:
            return
        d.m.advance(1)
    raise AssertionError("the self-check never finished")


def test_boot_self_check_matches_and_is_on_the_hud():
    """The boot check runs in enter, on the first picture (gsu_copy_now). Its
    two CRCs must agree and the HUD must print them, MATCH and GO 0000."""
    d = Demo(Machine(str(ROM)))
    d.m.advance(90)
    ram, vram, err = _ctl_u16(d, 16), _ctl_u16(d, 18), _ctl_u16(d, 14)
    assert err == 0
    assert ram == vram, f"boot CRCs differ: {ram:04X} {vram:04X}"
    assert _hud(d.m, ROW_C, 1, 30) == f"CRC {ram:04X} {vram:04X} MATCH    GO 0000"


def test_x_self_check_equals_python_crc_of_both_memories():
    d = Demo(Machine(str(ROM)))
    d.m.advance(90)
    d.quiesce()                                 # the GSU stopped, nothing moves
    boot = _ctl_u16(d, 16)
    d.press(x=True)
    _wait_check(d)
    ram, vram = _ctl_u16(d, 16), _ctl_u16(d, 18)
    py_ram, py_vram = _crc16(d.bitmap()), _crc16(d.vram())
    assert (ram, vram) == (py_ram, py_vram), (
        f"ROM CRCs {ram:04X}/{vram:04X}, Python {py_ram:04X}/{py_vram:04X}")
    assert ram == vram and ram != boot, "the on-demand check did not run on the new picture"
    assert _hud(d.m, ROW_C, 1, 30) == f"CRC {ram:04X} {vram:04X} MATCH    GO 0000"
    SHOTS.mkdir(parents=True, exist_ok=True)
    d.m.screenshot(str(SHOTS / "gsu_demo_selfcheck.png"))
    assert d.state()[4] == 1, "the self-check's hold bit was not released"


def test_x_self_check_reports_a_damaged_vram_canvas():
    d = Demo(Machine(str(ROM)))
    d.m.advance(90)
    d.quiesce()
    a = d.chr * 2 + 5000
    b = d.m.read_bytes(V, a, 1)[0]
    d.m.write_bytes(V, a, bytes([b ^ 0x5A]))
    d.press(x=True)
    _wait_check(d)
    ram, vram = _ctl_u16(d, 16), _ctl_u16(d, 18)
    assert (ram, vram) == (_crc16(d.bitmap()), _crc16(d.vram()))
    assert ram != vram
    assert _hud(d.m, ROW_C, 15, 8) == "MISMATCH"


def test_a_job_that_never_stops_is_bounded_and_reported(tmp_path):
    """Patch the init job's first bytes into `bra *` (and a nop for the delay
    slot): GO never clears. gsu_run_sync must give up, stop the GSU, record
    GSU_ERR_GO_TIMEOUT, and the HUD must show it. The bound must sit far
    above the slowest legal job (24 icosahedra at 10.74 MHz: 4 frames)."""
    rom = bytearray(ROM.read_bytes())
    img = (BUILD / "gd" / "gen" / "gsu_poly.bin").read_bytes()
    at = rom.find(img)
    assert at >= 0, "the GSU image is not in the ROM"
    inc = (BUILD / "gd" / "gen" / "gsu_poly.inc").read_text()
    syms = dict(ln.split(" = ") for ln in inc.splitlines() if " = $" in ln)
    init = int(syms["GSU_INIT"][1:], 16) - int(syms["GSU_ORG"][1:], 16)
    rom[at + init:at + init + 3] = bytes([0x05, 0xFE, 0x01])
    bad = tmp_path / "gsu_hang.sfc"
    bad.write_bytes(bytes(rom))
    m = Machine(str(bad))
    d = Demo(m)
    frames = 0
    while _ctl_u16(d, 14) != 1 and frames < 600:   # power-on DP is random
        m.advance(1)
        frames += 1
    print(f"\nGSU-GO-BOUND: the hung job was stopped after {frames} frames")
    assert _ctl_u16(d, 14) == 1, "no GO-timeout code after 600 frames"
    assert frames >= 20, f"the bound ({frames} frames) is too close to a legal job"
    m.advance(30)
    assert d.state()[4] != 0, "GP_HALT clear: the NMI would start jobs"
    assert d.shown() == 0, "a picture was copied after the timeout"
    assert _hud(m, ROW_C, 24, 7) == "GO 0001"
    assert _hud(m, 27, 1, 23) == "GSU STOPPED: GO TIMEOUT"


# ---- the power rule ----------------------------------------------------------

def test_multitap_keeps_the_gsu_stopped():
    d = Demo(Machine(str(ROM), port2=mr.PORT2_MULTITAP))
    d.m.advance(120)
    _, _, _, _, halt = d.state()
    assert halt != 0, "the adaptor was not seen"
    assert d.shown() == 0, "a frame was copied: the GSU ran"
    before = d.bitmap()
    d.m.advance(60)
    assert d.shown() == 0
    assert d.bitmap() == before, "Game Pak RAM changed: the GSU ran"
    # the HUD line says why: 'M' of MULTITAP at row 27 col 1 on BG3
    tm = _sym("ES_V_TEXT_MAP")["start"]
    cell = int.from_bytes(d.m.read_bytes(V, (tm + 27 * 32 + 1) * 2, 2), "little")
    assert cell & 0x3FF == ord("M") - 0x20
    # and the never-drawn canvas is not shown: the screenshot's canvas rows
    # are one flat colour (the backdrop) — BG1 is off the main screen
    SHOTS.mkdir(parents=True, exist_ok=True)
    path = SHOTS / "gsu_demo_multitap.png"
    d.m.screenshot(str(path))
    img = Image.open(path).convert("RGB")
    border = _border(img)
    canvas = img.crop((0, 72 + border, 256, 200 + border))
    assert len(canvas.getcolors(4) or []) == 1, "the canvas area is not blank"
