"""runtime: ~5 min — the console gate: SuperFX and MSU-1 in one ROM (docs/notes/gsu.md §9).

gsu_msu_proof needs no button: gsu_m7_demo's scene while the MSU-1 plays the
tones and the game loads 64 KB from the .msu, 1 KB a frame, three times,
checking every word; then a film through msu1_fmv2; then the result screen.
What is claimed, and the output each claim is read from:

  * the block arrives: WRAM bank $7F equals the FILE's bytes, all 65,536, at a
    moment when the frame before the load it held something else;
  * no frame is dropped while it loads: OBJ VRAM holds a NEW picture after
    every single frame of a whole load + check, and it is the reference
    renderer's for the parameters the GSU read;
  * the VBlank keeps its margin: the line of every HDMAEN write, NTSC and PAL;
  * the film plays on this cart: at every VBlank VRAM and CGRAM hold the file's
    picture, in order, two VBlanks each, inside every window's deadline;
  * the GSU is quiet once its scene is left: no job runs, no STOP is latched;
  * without the .msu (and without the tones) the SPC song sounds, read at the
    S-DSP, and the result screen says why;
  * the result line can fail: damaged files each turn it into their own
    PROBLEM line, with the right count under it.

The recorded audio is tests/test_gsu_msu_proof_audio.py; the channels the ROM
fires are tests/test_gp_dma_seen.py.
"""
import json
import shutil
import sys
from pathlib import Path

import pytest

from conftest import run_make

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))
sys.path.insert(0, str(SUPERFORGE))

from machine import Machine, MemoryType  # noqa: E402
import gen_gsu_msu_proof as gp  # noqa: E402
import msu1_video8 as v8  # noqa: E402
import test_gsu_m7_demo as m7  # noqa: E402

BUILD = SUPERFORGE / "build"
MAP, GEN = BUILD / "gmp", BUILD / "gm7" / "gen"
NAME = "gsu_msu_proof"
W, V, D = MemoryType.SnesWorkRam, MemoryType.SnesVideoRam, MemoryType.SpcDspRegisters
GSU_RAM = m7.GSU_RAM
FLY, FILM, RESULT = 0, 1, 2                 # game.toml's scene order
ST_READ, ST_HOLD, ST_VERIFY = 3, 4, 5       # gmp.inc
N_FILM = 16                                 # gen_msu1.write_fixtures8's default
R_VERDICT, R_CHIP, R_TONES, R_FPS, R_LOST, R_LOADS, R_BAD, R_FILM, R_SHORT, \
    R_LATE = 6, 9, 10, 12, 13, 15, 16, 18, 19, 20       # result.asm's rows
BLOCK, CHUNK = 0x10000, 1024
ENVX = [v * 16 + 8 for v in range(8)]       # S-DSP voice envelope outputs


@pytest.fixture(scope="module", autouse=True)
def rom_built():
    r = run_make(NAME)
    assert r.returncode == 0, f"make {NAME} failed:\n{r.stdout}\n{r.stderr}"
    yield


@pytest.fixture(autouse=True)
def hand_back_the_core():
    yield
    Machine.close_current()


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    d = tmp_path_factory.mktemp("gmp_files")
    gp.fixtures(d)
    return d


@pytest.fixture
def pack(tmp_path, files):
    """-> a function: the ROM beside its files, minus `drop`, with `patch`
    applied to the .msu (the block starts at its second argument)."""
    def make(drop=(), patch=None):
        shutil.copy(BUILD / f"{NAME}.sfc", tmp_path / f"{NAME}.sfc")
        for f in (".msu", "-1.pcm", "-2.pcm"):
            if f not in drop:
                shutil.copy(files / f"{NAME}{f}", tmp_path / f"{NAME}{f}")
        if patch:
            msu = tmp_path / f"{NAME}.msu"
            b = bytearray(msu.read_bytes())
            patch(b, gp.block_offset(b))
            msu.write_bytes(bytes(b))
        return tmp_path / f"{NAME}.sfc"
    return make


def _sym(name, scene="fly"):
    jm = json.loads((MAP / "symbol_map.json").read_text())
    for p in [*jm["scenes"][scene]["placements"], *jm["globals"]]:
        if p["sym"] == name:
            return p["start"]
    raise KeyError(name)


def _u(m, name, off=0, scene="fly"):
    return m.read_u16(W, _sym(name, scene) + off)


def _row(m, row, scene="fly"):
    tm = _sym("ES_V_TEXT_MAP", scene)
    raw = m.read_bytes(V, (tm + row * 32) * 2, 64)
    return "".join(chr(((raw[i] | raw[i + 1] << 8) & 0x3FF) + 32)
                   for i in range(0, 64, 2)).strip()


def _scene(m):
    return m.read_bytes(W, _sym("ES_SM_CTL"), 1)[0]


def _to_result(m):
    """Run to the end; the result screen's rows."""
    m.run_until(lambda x: _scene(x) == RESULT, 2400, "the result screen")
    m.advance(3)
    return [_row(m, r, "result") for r in range(28)]


def _voices(m, frames=60, every=5):
    hits = 0
    for _ in range(frames // every):
        m.advance(every)
        dsp = m.read_bytes(D, 0, 128)
        hits += any(dsp[a] for a in ENVX)
    return hits


def _to_state(m, state, limit=400):
    m.run_until(lambda x: _u(x, "US_GMP_ST") == state, limit, f"state {state}")


# ---- (b) the block, byte for byte -----------------------------------------------

def test_the_data_block_is_what_the_rom_expects():
    """The generator's sequence: every word different, so a shifted, dropped
    or repeated byte cannot match."""
    b = gp.block()
    assert len(b) == BLOCK
    assert len({b[i:i + 2] for i in range(0, BLOCK, 2)}) == BLOCK // 2


def test_64_kb_from_the_file_is_in_wram_byte_for_byte(pack):
    rom = pack()
    want = rom.with_suffix(".msu").read_bytes()[-BLOCK:]
    m = Machine(str(rom))
    m.advance(30)
    base = _sym("ES_GMP_BUF")
    assert base == 0x10000, "the buffer is the second WRAM bank"
    for load in range(2):
        _to_state(m, ST_READ)
        before = m.read_bytes(W, base, BLOCK)
        assert before != want, "the buffer already holds the block"
        if load:            # the last check stored every word back inverted
            assert before[CHUNK:] != want[CHUNK:]
        _to_state(m, ST_HOLD)
        got = m.read_bytes(W, base, BLOCK)
        bad = sum(a != b for a, b in zip(got, want))
        assert got == want, f"load {load}: {bad} of {BLOCK} bytes differ"
        _to_state(m, ST_VERIFY)


# ---- 60 fps while it loads --------------------------------------------------------

def test_every_frame_of_a_load_shows_a_new_picture(pack):
    """One whole load and check, frame by frame: the VBlank count and the
    game's own frames advance together, and OBJ VRAM (what the PPU draws the
    solids from) is replaced after EVERY frame. The loaded bytes grow by at
    most one chunk a frame, so the load really is spread out."""
    m = Machine(str(pack()))
    d = m7.Demo(m, MAP, GEN)
    m.advance(30)
    _to_state(m, ST_READ)
    vram, shown, frame, tick = (d.vram(), d.shown(), _u(m, "ES_SM_FRAME"),
                                _u(m, "US_GMP_TICK"))
    read_frames = same = n = 0
    while n < 400:
        ofs, st = _u(m, "US_GMP_OFS"), _u(m, "US_GMP_ST")
        m.advance(1)
        n += 1
        if st == ST_READ:
            read_frames += 1
            assert _u(m, "US_GMP_OFS") - ofs in (CHUNK, CHUNK - BLOCK), "not one chunk"
        now = d.vram()
        same += now == vram
        vram = now
        if _u(m, "US_GMP_LOADS") == 1 and st == ST_VERIFY:
            break
    else:
        pytest.fail("the load was never finished")
    assert read_frames == BLOCK // CHUNK
    assert n >= 190, f"the load and check took only {n} frames"
    assert _u(m, "ES_SM_FRAME") - frame == n
    assert _u(m, "US_GMP_TICK") - tick == n, "a VBlank came with no game frame"
    assert (d.shown() - shown) & 0xFFFF == n, "a VBlank copied no picture"
    assert same == 0, f"{same} of {n} frames repeated the picture"
    assert d.late() == 0 and d.err() == 0
    m.advance(30)
    assert _row(m, 1) == "TESTING..."
    assert _row(m, 2) == "FPS 0060 LOST 0000 LATE 0000"
    assert _row(m, 3) == "LOADS 0001 BAD 0000 MUSIC MSU"


def test_the_picture_is_the_reference_renderers_while_it_loads(pack):
    """Parked in the middle of a load: the atlas in OBJ VRAM is the reference
    render of the parameters the GSU read, and the screenshot shows it over
    the floor."""
    m = Machine(str(pack()))
    d = m7.Demo(m, MAP, GEN)
    m.advance(30)
    _to_state(m, ST_READ)
    m.advance(8)
    assert _u(m, "US_GMP_ST") == ST_READ
    d.quiesce()
    n, camx, camy, head, buf, objs = d.job()
    _, _, ref = m7._reference(n, camx, camy, head, objs)
    assert sum(1 for x in ref if x) > 200
    assert d.vram() == ref


# ---- the film, on the SuperFX cart -------------------------------------------------

def test_the_film_plays_whole_and_in_order(pack):
    """Every VBlank of the film: VRAM's front tiles, the shared tiles and
    CGRAM are the file's record for the picture on screen. Every picture
    appears, in order, for two VBlanks (30 a second)."""
    rom = pack()
    recs = v8.read_file(rom.with_suffix(".msu"))["ntsc"]
    assert len(recs) == N_FILM
    m = Machine(str(rom))
    m.run_until(lambda x: _scene(x) == FILM, 1200, "the film scene")
    s = {n: _sym("ES_" + n, "film") for n in (
        "V_FV2_CHR_X", "V_FV2_CHR_Y", "V_FV2_CHR_Z", "FV2_SHOWN", "FV2_FRONT")}
    runs = []
    for _ in range(300):
        m.advance(1)
        if _scene(m) != FILM:
            break
        k = m.read_u16(W, s["FV2_SHOWN"])
        if k >= N_FILM:                         # before the first flip
            continue
        front = "V_FV2_CHR_X" if m.read_u16(W, s["FV2_FRONT"]) == 0 else "V_FV2_CHR_Y"
        r = recs[k]
        assert m.read_bytes(V, s[front] * 2, v8.P1_BYTES) == r[:v8.P1_BYTES], k
        assert m.read_bytes(V, s["V_FV2_CHR_Z"] * 2, v8.P2_BYTES) == \
            r[v8.P1_BYTES:v8.P1_BYTES + v8.P2_BYTES], k
        assert m.read_bytes(MemoryType.SnesCgRam, 0, 512) == v8.cgram_of(r), k
        if runs and runs[-1][0] == k:
            runs[-1][1] += 1
        else:
            runs.append([k, 1])
    assert [k for k, _ in runs] == list(range(N_FILM)), runs
    assert all(n == 2 for _, n in runs[:-1]), runs


def test_the_films_windows_meet_their_deadlines(pack):
    """The IRQ vector is shared with the GSU's STOP and the CPU runs from slow
    ROM: the three DMA windows still end inside docs/105's deadlines, and the
    top band's interrupt still enters on line 1."""
    m = Machine(str(pack()))
    m.run_until(lambda x: _scene(x) == FILM, 1200, "the film scene")
    m.advance(60)
    end_b, end_v, end_t, late = (_u(m, "ES_FV2_DIAG", o, "film") for o in (0, 2, 4, 6))
    entry = _u(m, "ES_FV2_DIAG", 14, "film")
    print(f"\nGSU-MSU-FILM: DMA ends: bottom {end_b}, VBlank {end_v}, top {end_t}; "
          f"top entry {entry}")
    assert late == 0 and 185 < end_b < 224 and 225 <= end_v < 262 and 0 < end_t < 40
    assert entry == 1


def test_the_gsu_is_quiet_once_its_scene_is_left(pack):
    """gobj_disarm: through the film and the result screen no STOP interrupt is
    taken, Game Pak RAM does not change and the picture count stands still."""
    m = Machine(str(pack()))
    d = m7.Demo(m, MAP, GEN)
    m.run_until(lambda x: _scene(x) == FILM, 1200, "the film scene")
    m.advance(2)
    size = m.get_memory_size(GSU_RAM)
    ram = m.read_bytes(GSU_RAM, 0, size)
    assert any(ram), "Game Pak RAM is empty: the GSU never ran"
    # the DP words belong to the next scene now, so ask the interrupt itself:
    # the main loop keeps its one frame a VBlank (a held IRQ line would not
    # let it), and the RAM the GSU draws into is still
    f0, t0 = _u(m, "ES_SM_FRAME"), _u(m, "US_GMP_NEG")
    m.advance(40)
    assert _scene(m) == FILM
    assert _u(m, "ES_SM_FRAME") - f0 == 40
    assert (t0 - _u(m, "US_GMP_NEG")) & 0xFFFF == 40
    _to_result(m)
    f0, t0 = _u(m, "ES_SM_FRAME"), _u(m, "US_GMP_NEG")
    m.advance(300)
    assert _u(m, "ES_SM_FRAME") - f0 == 300
    assert (t0 - _u(m, "US_GMP_NEG")) & 0xFFFF == 300
    assert m.read_bytes(GSU_RAM, 0, size) == ram, "the GSU wrote after its scene"
    assert d is not None


def test_no_button_and_it_ends_on_played_ok(pack):
    """The whole run, no input: the result screen, every line."""
    rows = _to_result(Machine(str(pack())))
    assert rows[R_VERDICT] == "PLAYED OK"
    assert rows[R_CHIP].split() == "1 MSU-1 CHIP OK".split()
    assert rows[R_TONES].split() == "2 TONES, TRACK 1 OK".split()
    assert rows[R_FPS].split()[-1] == "0060"
    assert rows[R_LOST].split() == ["LOST", "0000", "LATE", "0000"]
    assert rows[R_LOADS].split()[-1] == "0003"
    assert rows[R_BAD].split()[-1] == "0000"
    assert rows[R_FILM].split()[-1] == f"{N_FILM:04d}"
    assert rows[R_SHORT].split() == ["SHORT", "0000", "ORDER", "0000"]
    assert rows[R_LATE].split() == ["LATE", "0000", "SEEKS", "0000"]


def test_buttons_change_nothing(pack):
    """Every button held through the solids' scene: the same end."""
    m = Machine(str(pack()))
    held = dict(a=True, b=True, x=True, y=True, l=True, r=True, start=True,
                select=True, up=True, left=True)
    while _scene(m) == FLY or _u(m, "US_GMP_TICK") < 60:
        m.advance(3, pad1=held)
        m.advance(1)
        assert _u(m, "US_GMP_TICK") < 1200 or _scene(m) != FLY
    assert _to_result(m)[R_VERDICT] == "PLAYED OK"


# ---- the VBlank margin ------------------------------------------------------------

@pytest.mark.parametrize("region", ["ntsc", "pal"])
def test_hdmaen_keeps_its_margin_while_the_msu1_loads(region, pack):
    """gsu_m7_demo's own probe on this ROM: the NMI core's HDMAEN write, its
    last act, at every frame of its loads x clocks x pipeline set. The MSU-1
    adds nothing to the VBlank, so the bar is gsu_m7_demo's."""
    rom = pack()
    out = m7._vblank_run(region, rom=rom, mp=MAP / "symbol_map.json")
    worst = m7._worst_margin(out, region, rom.read_bytes())
    print(f"\nGSU-MSU-VBLANK {region}: worst HDMAEN line {worst[1]} hclock "
          f"{worst[2]}, margin {worst[0]:.2f} lines (load {worst[3]})")
    assert worst[0] >= m7.MARGIN_LINES


# ---- (c) the fallback, and the line that can fail ------------------------------------

@pytest.mark.parametrize("drop,line,loads,film", [
    ((".msu", "-1.pcm", "-2.pcm"), "PROBLEM: NO MSU-1 CHIP", 0, 0),
    ((".msu",), "PROBLEM: NO MSU-1 CHIP", 0, 0),
    (("-1.pcm",), "PROBLEM: NO TRACK 1", 3, N_FILM)])
def test_the_spc_plays_when_the_msu1_cannot(pack, drop, line, loads, film):
    m = Machine(str(pack(drop=drop)))
    m.advance(300)
    assert _row(m, 1) == line
    assert _row(m, 2) == "FPS 0060 LOST 0000 LATE 0000"
    assert _row(m, 3).endswith("MUSIC SPC")
    assert _voices(m) >= 10, "no S-DSP voice sounds"
    rows = _to_result(m)
    assert rows[R_VERDICT] == line
    assert rows[R_LOADS].split()[-1] == f"{loads:04d}"
    assert rows[R_FILM].split()[-1] == f"{film:04d}"
    assert rows[R_LOST].split() == ["LOST", "0000", "LATE", "0000"]


def test_the_spc_is_silent_while_the_msu1_plays(pack):
    m = Machine(str(pack()))
    m.advance(300)
    assert _voices(m) == 0


def test_no_film_soundtrack_is_named(pack):
    rows = _to_result(Machine(str(pack(drop=("-2.pcm",)))))
    assert rows[R_VERDICT] == "PROBLEM: NO TRACK 2 (FILM)"
    assert rows[R_FILM].split()[-1] == f"{N_FILM:04d}", "the film still plays"


def test_a_damaged_block_is_counted_and_named(pack):
    """Three bytes in three words of the file: three bad words a load."""
    def patch(b, at):
        for k in (0, 0x4001, BLOCK - 1):
            b[at + k] ^= 0x40
    rows = _to_result(Machine(str(pack(patch=patch))))
    assert rows[R_VERDICT] == "PROBLEM: BAD DATA"
    assert rows[R_BAD].split()[-1] == "0009"


def test_a_damaged_film_is_counted_and_named(pack):
    """One record's sequence word wrong, as an underrun would leave it."""
    def patch(b, _):
        off = v8.HDR_BYTES + 448 + 6 * v8.REC_BYTES + v8.P1_BYTES + v8.P2_BYTES
        assert int.from_bytes(b[off:off + 2], "little") == 6
        b[off] = 0x55
    rows = _to_result(Machine(str(pack(patch=patch))))
    assert rows[R_VERDICT] == "PROBLEM: FILM DATA"
    assert rows[R_SHORT].split() == ["SHORT", "0000", "ORDER", "0001"]


def test_the_wrong_file_is_named(pack):
    def patch(b, _):
        b[gp.HDR_AT] = 0x58
    rows = _to_result(Machine(str(pack(patch=patch))))
    assert rows[R_VERDICT] == "PROBLEM: WRONG DATA FILE"
    assert rows[R_LOADS].split()[-1] == "0000"


def test_a_lost_frame_is_counted_and_named(pack):
    """The frame counter pushed one VBlank ahead of the game, once: exactly
    what one overrun leaves behind."""
    m = Machine(str(pack()))
    m.advance(300)
    a = _sym("ES_SM_FRAME")
    m.write_bytes(W, a, (m.read_u16(W, a) + 1).to_bytes(2, "little"))
    rows = _to_result(m)
    assert rows[R_VERDICT] == "PROBLEM: LOST FRAMES"
    assert rows[R_LOST].split() == ["LOST", "0001", "LATE", "0000"]


# ---- power-on -----------------------------------------------------------------------

def test_nothing_reads_uninitialised_wram(pack):
    m = Machine(str(pack()))
    _to_result(m)
    found = m.get_uninitialized_reads([W])
    assert not found, [hex(a) for a in found.get(W, [])[:8]]
    assert json.loads((MAP / "symbol_map.json").read_text())["msu1_owner"]


def test_the_cart_header_is_the_superfx_one():
    """MSU-1 leaves no mark in the header: the cart finds it by the .msu."""
    h = (BUILD / f"{NAME}.sfc").read_bytes()
    assert (h[0x7FD5], h[0x7FD6], h[0x7FD8], h[0x7FBD]) == (0x20, 0x14, 0, 5)
