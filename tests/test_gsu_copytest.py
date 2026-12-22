"""gsu_copytest — one launch, no buttons: which copy stops the console?

Lockstep `Machine` only. WHAT IT CLAIMS, and the output each claim is read
from (the screen is read back from VRAM through the map the PPU displays,
its colour from CGRAM and from screenshot pixels; the record from the cart's
battery RAM, Mesen memory type GsuWorkRam = 28):

  * a console that is well runs every part, each on its own colour, shows the
    flying shapes for ten seconds and ends on ALL 6 TESTS WORKED, in under 30
    seconds;
  * each part differs from the one it is compared with in ONE thing — read
    from the machine code the parts run, and the last one is the old
    gobj_copy byte for byte;
  * whatever goes wrong in whatever part, the person at the console gets that
    part's name and colour: a loop, a stray BRK, a stopped CPU, a jump to reset, a copy that
    runs on 64 KB, a copy that never ends — planted at every part;
  * nothing restarts: a boot that finds an unfinished or a finished record
    shows it and halts;
  * the fixed demo failing by itself (a SuperFX that never stops) still ends
    on a readable result.
"""
import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image

from conftest import run_make

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE))

from machine import Machine, MemoryType  # noqa: E402

BUILD = SUPERFORGE / "build"
ROM, PLANT = BUILD / "gsu_copytest.sfc", BUILD / "gsu_copytest_plant.sfc"
SHOTS = Path("/tmp/e2e_screenshots")
GSU_RAM = 28
W, V, C = MemoryType.SnesWorkRam, MemoryType.SnesVideoRam, MemoryType.SnesCgRam

REC, NSTEPS, SCENE = 0x7F00, 9, 3
RUN, DONE, STOP = 1, 2, 3
OK, BAD = 2, 3
HANG, DEAD, OVER, RESET, BRK, ENDLESS = 1, 2, 3, 4, 5, 6
KINDS = {"hang": HANG, "dead": DEAD, "over": OVER, "reset": RESET, "brk": BRK,
         "endless": ENDLESS}
REASON = {HANG: 1, BRK: 2}          # watchdog, BRK; else "found at boot" = 4


def _rgb(r, g, b):
    return r | g << 5 | b << 10


# part: (card lines, short name, part name, colour name, colour)
PARTS = [
    ("TEST 1 OF 6", "TEST 1", "PART A", "GRAY", _rgb(14, 14, 14)),
    ("TEST 1 OF 6", "TEST 1", "PART B", "BROWN", _rgb(13, 6, 1)),
    ("TEST 1 OF 6", "TEST 1", "PART C", "PINK", _rgb(29, 11, 20)),
    ("TEST 1 OF 6", "TEST 1", "PART D", "SKY BLUE", _rgb(9, 19, 31)),
    ("TEST 2 OF 6", "TEST 2", None, "GREEN", _rgb(1, 17, 3)),
    ("TEST 3 OF 6", "TEST 3", None, "BLUE", _rgb(2, 4, 24)),
    ("TEST 4 OF 6", "TEST 4", None, "ORANGE", _rgb(30, 13, 0)),
    ("TEST 5 OF 6", "TEST 5", None, "PURPLE", _rgb(14, 2, 21)),
    ("TEST 6 OF 6", "TEST 6", None, "YELLOW", _rgb(29, 26, 2)),
]
WHITE = _rgb(31, 31, 31)
CARD = dict(map=0x3C00, big=128)
HUD = dict(map=None, big=None)      # the demo's: filled from the map


@pytest.fixture(scope="module", autouse=True)
def rom_built():
    r = run_make("gsu_copytest")
    assert r.returncode == 0, f"make gsu_copytest failed:\n{r.stdout}\n{r.stderr}"
    HUD["map"] = _sym("ES_V_TEXT_MAP")
    HUD["big"] = (_sym("ES_V_CT_BIG") - _sym("ES_V_TEXT_CHR")) // 8
    yield


def _sym(name):
    import json
    jm = json.loads((BUILD / "cpt" / "symbol_map.json").read_text())
    for p in [*jm["globals"], *(p for s in jm["scenes"].values()
                                for p in s["placements"])]:
        if p["sym"] == name:
            return p["start"]
    raise KeyError(name)


def _boot(rom: Path, ram: bytes) -> Machine:
    """A console switched on with `ram` in the cart. The harness runs a ROM
    for a moment before it parks it at power-on, so the cart RAM is written
    after the park, before the first instruction."""
    m = Machine(str(rom))
    m.write_bytes(GSU_RAM, 0, ram)
    return m


def _planted(part, kind):
    ram = bytearray(32768)
    ram[REC + 0xFE], ram[REC + 0xFF] = part, kind
    return bytes(ram)


def _rec(m):
    b = m.read_bytes(GSU_RAM, REC, 0x100)
    w = [int.from_bytes(b[i:i + 2], "little") for i in range(0, 256, 2)]
    return dict(magic=b[:4], state=w[3], step=w[4], nstep=w[5], boots=w[6],
                reason=w[7],
                parts=[dict(zip(("result", "copies", "das", "a1t", "bad", "over",
                                 "aux", "aux2"), w[16 + 8 * i:24 + 8 * i]))
                       for i in range(NSTEPS)])


def _lines(m, where=CARD):
    """The big lines on screen, top to bottom, read from the BG3 map: each
    glyph's four tiles must all be there."""
    raw = m.read_bytes(V, where["map"] * 2, 28 * 64)
    cell = [int.from_bytes(raw[i:i + 2], "little") & 0x3FF
            for i in range(0, len(raw), 2)]
    out = []
    for r in range(27):
        s, c = "", 0
        while c < 31:
            t = cell[r * 32 + c] - where["big"]
            if (0 <= t < 59 * 4 and t % 4 == 0
                    and cell[r * 32 + c + 1] == where["big"] + t + 1
                    and cell[r * 32 + 32 + c] == where["big"] + t + 2
                    and cell[r * 32 + 33 + c] == where["big"] + t + 3):
                s, c = s + chr(32 + t // 4), c + 2
            else:
                c += 1
        if s:
            out.append(s)
    return out


def _backdrop(m):
    return m.read_u16(C, 0)


def _shot(m, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    p = SHOTS / f"gsu_copytest_{name}.png"
    m.take_screenshot(str(p))
    return Image.open(p).convert("RGB")


def _pixels_are(img, colour):
    """The card's colour fills the screen's edge, as the TV shows it."""
    want = tuple(((colour >> s) & 31) * 255 // 31 for s in (0, 5, 10))
    w, h = img.size
    pts = [(x, y) for x in (6, w // 2, w - 7) for y in (24, h - 14)]
    return all(max(abs(a - b) for a, b in zip(img.getpixel(p), want)) <= 8
               for p in pts)


def _assert_result(m, first, part, name):
    """The result screen: the verdict, the test, the part, the colour's name,
    on that part's colour; then nothing changes for two seconds."""
    _, short, sub, cname, colour = PARTS[part]
    want = [first, short] + ([sub] if sub else []) + [cname]
    assert _lines(m) == want, (_lines(m), want)
    assert _backdrop(m) == colour
    assert _pixels_are(_shot(m, name), colour)
    before = m.read_bytes(GSU_RAM, REC, 0x100)
    m.advance(120)
    assert _lines(m) == want and _backdrop(m) == colour, "the result moved on"
    assert m.read_bytes(GSU_RAM, REC, 0x100) == before, "the record moved on"


# ---- the run on a console that is well -----------------------------------------------

@pytest.fixture(scope="module")
def clean(rom_built):
    m = _boot(ROM, bytes(32768))
    dp = _sym("ES_CT_DP")
    seen, frames, copy_ptr, scene = [], 0, {}, []
    while _rec(m)["state"] != DONE:
        m.advance(1)
        frames += 1
        assert frames < 1800, "more than 30 seconds"
        st = m.read_u16(W, dp + 4)
        if m.read_u16(W, dp + 6) and m.read_byte(W, dp) == 0:
            copy_ptr[st] = m.read_u16(W, dp + 30)   # the NMI's copy pointer
        card = tuple(_lines(m))
        if st == SCENE and m.read_byte(W, dp) == 1:
            card = ("<demo>",)
            n = m.read_u16(W, dp + 6)
            if n in (60, 180, 300, 420, 540) and len(scene) < 5 and (
                    not scene or scene[-1][0] != n):
                scene.append((n, _shot(m, f"demo_{n}"), _lines(m, HUD),
                              m.read_bytes(MemoryType.SnesSpriteRam, 0, 32)))
        if card and (not seen or seen[-1][:2] != (st, card)):
            seen.append((st, card, _backdrop(m)))
    m.advance(20)
    out = dict(seen=seen, frames=frames, rec=_rec(m), end=_lines(m),
               end_back=_backdrop(m), end_img=_shot(m, "end"), ptr=copy_ptr,
               scene=scene, ram=m.read_bytes(GSU_RAM, 0, 32768),
               rom=ROM.read_bytes())
    m.advance(300)
    out["end_later"] = _lines(m)
    Machine.close_current()
    return out


def test_a_well_console_runs_every_part_and_says_so(clean):
    assert clean["end"] == ["ALL 6 TESTS", "WORKED"] == clean["end_later"]
    assert clean["end_back"] == WHITE and _pixels_are(clean["end_img"], WHITE)
    secs = clean["frames"] / 60.1
    print(f"\nCOPYTEST: {secs:.1f} s from power-on to the end screen")
    assert secs < 30
    r = clean["rec"]
    assert (r["magic"], r["state"], r["step"]) == (b"CTST", DONE, NSTEPS - 1)
    for i, p in enumerate(r["parts"]):
        assert p["result"] == OK, (i, p)
        if i != SCENE:
            assert (p["copies"], p["das"], p["bad"], p["over"]) == (30, 0, 0, 0), (i, p)
    assert r["parts"][SCENE]["copies"] >= 550, "the demo showed too few pictures"


def test_every_part_has_its_own_card_and_colour(clean):
    cards = {}
    for st, card, back in clean["seen"]:
        cards.setdefault(st, []).append((card, back))
    for i, (line, _, sub, _, colour) in enumerate(PARTS):
        if i == SCENE:
            assert ((line, "WATCH FOR", "FLYING SHAPES"), colour) in cards[i], cards[i]
            continue
        assert ((line, sub) if sub else (line,), colour) in cards[i], cards[i]
    assert len({p[4] for p in PARTS} | {WHITE}) == NSTEPS + 1
    words = {w for st, card, _ in clean["seen"] for w in card}
    assert not any(k in w for w in words for k in ("WRONG", "STOPPED", "FAIL")), words


def test_the_demo_flies_shapes_under_its_label(clean):
    assert len(clean["scene"]) == 5
    pics = set()
    for n, img, label, oam in clean["scene"]:
        assert label == ["TEST 1 OF 6"], (n, label)
        shown = [i for i in range(8) if oam[4 * i + 1] != 224]
        assert len(shown) >= 5, f"frame {n}: {len(shown)} shapes in OAM"
        pics.add(img.tobytes())
        # OBJ colours on screen: the shapes' ramps are the scene's only
        # saturated greens (the floor is grey and sand)
        px = img.load()
        greens = sum(1 for y in range(50, 200, 2) for x in range(0, 256, 2)
                     if px[x, y][1] > px[x, y][0] + 25 and px[x, y][1] > px[x, y][2] + 25)
        assert greens >= 20, f"frame {n}: no green shape on screen ({greens})"
    assert len(pics) == 5, "the picture did not move"


# ---- one difference at a time ----------------------------------------------------------

OLD_GOBJ_COPY = bytes.fromhex(      # gsu_obj.asm at c2580ef1, buffer 0's path
    "a9808d1521a9708d5443c220a901188d5043e00000f005a90040"
    "8003a900308d5243a900408d1621a900108d5543e220a9208d0b4260")
V1_COPY = bytes.fromhex(            # gsu.asm's, for 4 KB to $4000 on channel 1
    "a9808d1521c220a900408d1621a200208e1243a200108e1543e220"
    "a9708d1443a9018d1043a9188d1143a9028d0b4260")


def _code(clean, part):
    at = clean["ptr"][part] - 0x8000
    end = clean["rom"].index(b"\x8d\x0b\x42\x60", at) + 4
    return clean["rom"][at:end]


def _stores(code):
    """The register writes in order: (register with its channel dropped,
    byte width), from the straight-line path's store instructions."""
    out, wide, i = [], False, 0
    while i < len(code):
        op = code[i]
        if op in (0xC2, 0xE2):
            wide = op == 0xC2
            i += 2
        elif op in (0x8D, 0x8E):
            reg = code[i + 1] | code[i + 2] << 8
            w = 2 if (wide or op == 0x8E) else 1
            out.append((reg & 0xFF0F if reg >= 0x4300 else reg, w))
            i += 3
        elif op == 0xA9:
            i += 3 if wide else 2
        elif op in (0xA2, 0xE0):
            i += 3
        elif op in (0xF0, 0x80):
            i += 2
        else:
            assert op == 0x60, hex(op)
            i += 1
    return out


def test_the_last_part_is_the_old_copy_and_the_first_is_gsu_demos(clean):
    assert _code(clean, 8) == OLD_GOBJ_COPY
    assert _code(clean, 0) == V1_COPY


def _diff(a, b):
    assert len(a) == len(b)
    return [(i, x, y) for i, (x, y) in enumerate(zip(a, b)) if x != y]


def test_neighbours_differ_in_one_thing(clean):
    """1 B against 1 A: the source address. 1 C against 1 B: the same code
    (SCMR differs, next test). 2 against 1 C: the same registers and values
    in the old order. 3 against 2: the source (bank and address). 4 against
    3 and 5 against 4: the channel. 6 against 5: the source."""
    code = {i: _code(clean, i) for i in range(NSTEPS) if i != SCENE}
    assert [(x, y) for _, x, y in _diff(code[0], code[1])] == [(0x20, 0x30)]
    assert code[1] == code[2]
    order = lambda c: [r for r, _ in _stores(c)]
    flat = lambda c: sorted(r + k for r, w in _stores(c) for k in range(w))
    assert order(code[4]) != order(code[2]) and flat(code[4]) == flat(code[2])
    src = [(x, y) for _, x, y in _diff(code[4], code[5])]
    assert src == [(0x70, _sym_bank()), (0x30, 0x90)]
    for a, b, ca, cb in ((5, 6, 1, 4), (6, 7, 4, 5)):
        d = [(x, y) for _, x, y in _diff(code[a], code[b])]
        regs = [(x, y) for x, y in d if (x, y) != (1 << ca, 1 << cb)]
        assert len(d) == len(regs) + 1
        assert regs and all(x >> 4 == ca and y >> 4 == cb and x & 15 == y & 15
                            for x, y in regs), d
    assert [(x, y) for _, x, y in _diff(code[7], code[8])] == [
        (_sym_bank(), 0x70), (0x90, 0x30)]


def _sym_bank():
    import re
    t = (BUILD / "cpt" / "engine_state_globals.inc").read_text()
    return int(re.search(r"^ES_R_GOPOLY_BIN_BANK = (\d+)", t, re.M)[1])


def test_scmr_changes_only_from_part_b_to_part_c(rom_built):
    """The byte each part writes to SCMR before its copy, read from the DP
    word the NMI stores it from."""
    m = _boot(ROM, bytes(32768))
    dp, got = _sym("ES_CT_DP"), {}
    for _ in range(1700):
        m.advance(1)
        if m.read_u16(W, dp + 2):
            got[m.read_u16(W, dp + 4)] = m.read_byte(W, dp + 15)
        if len(got) == NSTEPS - 1:
            break
    Machine.close_current()
    assert got == {0: 0x01, 1: 0x01, **{i: 0x25 for i in (2, 4, 5, 6, 7, 8)}}


def test_the_fixed_demo_copies_as_part_c_does(clean):
    """gobj_copy (what test 1 D and gsu_m7_demo run) makes part 1 C's
    register writes, in its order and widths, on channel 1."""
    for rom in (ROM, BUILD / "gsu_m7_demo.sfc"):
        if rom != ROM and not rom.exists():
            assert run_make("gsu_m7_demo").returncode == 0
        d = rom.read_bytes()[:0x8000]
        at = d.index(bytes.fromhex("a9808d1521c220a900408d1621e00000"))
        code = d[at:d.index(b"\x8d\x0b\x42\x60", at) + 4]
        assert _stores(code) == _stores(_code(clean, 2))
        assert code[-6:] == bytes.fromhex("a9028d0b4260")


# ---- every way to die, at every part ------------------------------------------------------

def _run_plant(part, kind):
    m = _boot(PLANT, _planted(part, kind))
    dp, still, last = _sym("ES_CT_DP"), 0, None
    for f in range(0, 2600, 5):
        m.advance(5)
        now = (m.read_u16(W, dp + 8), m.read_u16(W, dp + 4))
        still = still + 5 if now == last else 0     # no NMI any more; a boot's
        last = now                                  #   own NMI-less stretch is ~50
        if still >= 90:
            return m, f
    raise AssertionError(f"part {part} kind {kind}: still running after {f} frames")


@pytest.mark.parametrize("part", range(NSTEPS))
@pytest.mark.parametrize("kind", ["hang", "brk", "reset"])
def test_a_lost_cpu_shows_its_part(part, kind):
    """The CPU still runs: a loop (the watchdog), a stray BRK (its vector) or
    a jump to RESET (the boot finds the record). The screen names the part at
    once, and a later boot shows the same."""
    m, f = _run_plant(part, KINDS[kind])
    r = _rec(m)
    assert (r["state"], r["step"]) == (STOP, part), r
    assert r["reason"] == REASON.get(KINDS[kind], 4), r
    assert all(p["result"] == 0 for p in r["parts"][part + 1:]), "a later part ran"
    _assert_result(m, "STOPPED AT", part, f"{kind}_{part}")
    _reboot_shows(m, part, f"{kind}_{part}_boot")


@pytest.mark.parametrize("part", range(NSTEPS))
@pytest.mark.parametrize("kind", ["dead", "endless"])
def test_a_dead_console_keeps_the_colour_and_a_boot_names_the_part(part, kind):
    """Nothing runs any more: the CPU stopped, or a DMA that never ends. The
    card's colour is still there (test 1 D: the demo's last picture), the
    record names the part, and the next boot shows it and halts."""
    m, f = _run_plant(part, KINDS[kind])
    r = _rec(m)
    assert (r["state"], r["step"]) == (RUN, part), r
    if part != SCENE:
        assert _backdrop(m) == PARTS[part][4]
        if kind == "dead":                          # an endless copy may reach
            line, _, sub, _, colour = PARTS[part]   #   the letters in the end
            assert _lines(m) == [line] + ([sub] if sub else [])
            assert _pixels_are(_shot(m, f"{kind}_{part}"), colour)
    elif kind == "dead":
        assert _lines(m, HUD) == ["TEST 1 OF 6"]
    _reboot_shows(m, part, f"{kind}_{part}_boot")


def _reboot_shows(m, part, name):
    ram = m.read_bytes(GSU_RAM, 0, 32768)
    Machine.close_current()
    for boot in (1, 2):                             # and again: never a run
        m = _boot(PLANT, ram)
        m.advance(40)
        r = _rec(m)
        assert (r["state"], r["step"]) == (STOP, part), r
        _assert_result(m, "STOPPED AT", part, f"{name}{boot}")
        ram = m.read_bytes(GSU_RAM, 0, 32768)
        Machine.close_current()


@pytest.mark.parametrize("part", range(NSTEPS))
def test_a_copy_that_runs_on_is_noted_and_the_run_ends_readable(part):
    """A copy that writes 64 KB too much and comes back: every other part
    still runs, and the end names this one."""
    m, f = _run_plant(part, OVER)
    r = _rec(m)
    assert r["state"] == DONE, r
    assert [p["result"] for p in r["parts"]] == [
        BAD if i == part else OK for i in range(NSTEPS)], r
    assert r["parts"][part]["over"] != 0, r["parts"][part]
    _assert_result(m, "WENT WRONG:", part, f"over_{part}")
    assert f / 60.1 < 35
    ram = m.read_bytes(GSU_RAM, 0, 32768)
    Machine.close_current()
    m = _boot(PLANT, ram)
    m.advance(40)
    _assert_result(m, "WENT WRONG:", part, f"over_{part}_boot")
    Machine.close_current()


# ---- the rest of the promises -------------------------------------------------------------

def test_a_finished_run_is_shown_again_not_run_again(clean):
    m = _boot(ROM, clean["ram"])
    m.advance(40)
    assert _lines(m) == ["ALL 6 TESTS", "WORKED"]
    m.advance(300)
    assert _lines(m) == ["ALL 6 TESTS", "WORKED"] and _rec(m)["boots"] == 1
    Machine.close_current()


@pytest.mark.parametrize("damage", [(4, 0x55), (10, 0), (0, 0x58), (6, 9)])
def test_a_damaged_or_foreign_record_starts_a_run(clean, damage):
    """Another version, a torn step word, another magic, a nonsense state:
    not this ROM's result, so the run starts (a cart RAM full of anything
    must not read as STOPPED)."""
    ram = bytearray(clean["ram"])
    ram[REC + damage[0]] = damage[1]
    m = _boot(ROM, bytes(ram))
    m.advance(40)
    assert _rec(m)["state"] == RUN and _lines(m) == ["TEST 1 OF 6", "PART A"]
    Machine.close_current()


def test_the_pads_do_nothing():
    """Every button held through the first card and the demo: the same run."""
    m = _boot(ROM, bytes(32768))
    every = dict(a=True, b=True, x=True, y=True, l=True, r=True, start=True,
                 select=True, up=True, left=True)
    for f in range(1700):
        m.advance(1, pad1=every if f % 8 < 4 else {})
        if _rec(m)["state"] == DONE:
            break
    m.advance(20, pad1=every)
    assert _lines(m) == ["ALL 6 TESTS", "WORKED"]
    Machine.close_current()


def test_a_superfx_that_never_stops_ends_on_part_d(tmp_path):
    """The fixed demo failing by itself: its GSU job loops for ever (the
    `frame` entry replaced by `bra *`; nop). The demo stops the SuperFX and
    shows no shapes; the copies still run and the end names test 1 D."""
    import re
    d = bytearray(ROM.read_bytes())
    inc = (BUILD / "gm7/gen/gsu_opoly.inc").read_text()
    g = {k: int(re.search(rf"^{k} = \$([0-9A-F]+)", inc, re.M)[1], 16)
         for k in ("GSU_FRAME", "GSU_ORG")}
    at = d.index((BUILD / "gm7/gen/gsu_opoly.bin").read_bytes())
    at += g["GSU_FRAME"] - g["GSU_ORG"]
    d[at:at + 3] = bytes([0x05, 0xFE, 0x01])        # bra self ; nop
    rom = tmp_path / "hungjob.sfc"
    rom.write_bytes(d)
    m = _boot(rom, bytes(32768))
    for f in range(2400):
        m.advance(1)
        if _rec(m)["state"] != RUN:
            break
    m.advance(20)
    r = _rec(m)
    assert r["state"] == DONE and r["parts"][SCENE]["result"] == BAD, r
    assert r["parts"][SCENE]["aux"] == 1, "GOBJ_ERR is not the GO timeout"
    _assert_result(m, "WENT WRONG:", SCENE, "hungjob")
    Machine.close_current()


def test_nothing_reads_uninitialised_wram():
    m = _boot(ROM, bytes(32768))
    for _ in range(1700):
        m.advance(1)
        if _rec(m)["state"] == DONE:
            break
    m.assert_no_uninitialized_reads((W,))
    Machine.close_current()


def test_the_demo_keeps_gsu_m7_demos_layout(rom_built):
    """The fly scene's DP, WRAM, VRAM, CGRAM, OAM and Game Pak RAM are
    gsu_m7_demo's, claim for claim, and so are its channels."""
    import json
    assert run_make("gsu_m7_demo").returncode == 0
    a = json.loads((BUILD / "gm7" / "symbol_map.json").read_text())
    b = json.loads((BUILD / "cpt" / "symbol_map.json").read_text())

    def places(j):
        return {p["sym"]: (p["class"], p["start"], p["size"])
                for p in [*j["globals"], *j["scenes"]["fly"]["placements"]]
                if p["class"] != "rom"}
    pa, pb = places(a), places(b)
    assert {k: pb.get(k) for k in pa} == pa
    ch = lambda j: {c["name"]: c["ch"] for c in j["scenes"]["fly"]["channels"]}
    assert ch(a) == ch(b) == dict(gobjq=1, gobjo=2, m7ab=4, m7cd=5, bgm=6, tmi=7)
