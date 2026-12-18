"""gsu_demo — SuperFX (GSU-2) polygons, end to end (docs/gsu.md).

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
  * the copy is atomic — the forced-blank band ends (OPVCT latched after the
    DMA) above the canvas's first line;
  * the frame rate — new pictures per VBlank counted from SCREENSHOTS, and
    equal to the runtime's own copy counter;
  * the power rule — with a multiplayer adaptor in port 2 the GSU is never
    started (no copy is ever made, and Game Pak RAM — never written, so it
    holds its power-on contents — does not change) and the HUD says why.

Reading a quiescent bitmap: the demo is paused (Start) so every job draws
the same picture, then `GP_HALT` (the power rule's own switch) stops new
jobs; the one in flight finishes and is collected within two frames.
"""
import json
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
    border = (img.size[1] - 224) // 2 - 1 if img.size[1] > 224 else 0
    oy = 72 + border
    bad = [(x, y) for y in range(128) for x in range(256)
           if img.getpixel((x, y + oy)) != pal[pix[y][x]]]
    assert not bad, f"{len(bad)} canvas pixels differ, first {bad[:5]} (offset {oy})"
    lit = sum(1 for y in range(128) for x in range(256) if pix[y][x])
    assert lit > 3000, "the shapes are missing"


def test_band_ends_above_the_canvas():
    d = Demo(Machine(str(ROM)))
    d.m.advance(60)
    for _ in range(5):
        d.press(up=True)                        # the heaviest boot-reachable
    d.m.advance(30)
    end = d.band_end()
    # the band runs from the NMI (line ~225) on through line 0
    assert 0 < end < 72, f"band ended on line {end}: past the canvas top"


# ---- the frame rate, from screenshots -------------------------------------------

def _canvas_changes(d, frames, tag):
    SHOTS.mkdir(parents=True, exist_ok=True)
    prev, changes = None, 0
    for i in range(frames):               # each capture spends one frame
        p = SHOTS / f"gsu_fps_{tag}_{i:02d}.png"
        d.m.screenshot(str(p))
        cur = Image.open(p).convert("RGB").crop((0, 60, 256, 220)).tobytes()
        if prev is not None and cur != prev:
            changes += 1
        prev = cur
    return changes


@pytest.mark.parametrize("tag,ups,select,slow,expect", [
    ("boot_60", 0, False, False, (19, 19)),       # 8 mixed @ 21 MHz
    ("ico12_30", 4, True, True, (9, 10)),         # 12 ico @ 10.74 MHz
    ("ico24_20", 16, True, True, (6, 7)),         # 24 ico @ 10.74 MHz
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
    s0 = d.shown()
    changes = _canvas_changes(d, 20, tag)
    copied = d.shown() - s0
    assert expect[0] <= changes <= expect[1], f"{changes} new pictures in 19 frame steps"
    print(f"\nGSU-FPS {tag}: {changes} new pictures in 19 frame steps, {copied} copies")
    # every copy is a new picture (the demo spins every frame), and each
    # picture on screen came from one copy
    assert abs(copied - changes) <= 1, f"copies {copied} vs screen changes {changes}"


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
    border = (img.size[1] - 224) // 2 - 1 if img.size[1] > 224 else 0
    canvas = img.crop((0, 72 + border, 256, 200 + border))
    assert len(canvas.getcolors(4) or []) == 1, "the canvas area is not blank"
