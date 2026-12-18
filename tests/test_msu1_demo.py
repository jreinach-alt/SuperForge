"""runtime: ~1 min — fixture pack generation (~15 s) + four boots, stepped.

msu1_demo — the MSU-1 chip on the lockstep harness (docs/104).

Lockstep-native: `Machine` only, every read from a parked exact frame. The
audio half (a WAV is a recording of real time) is tests/test_msu1_audio.py.

THE FILES. Mesen2 attaches the chip only when `<rom>.msu` sits beside the
ROM (Msu1::Init), and finds track N at `<rom>-N.pcm`. So every case below
COPIES the built ROM into its own directory beside the files it means to
test — the harness's whole MSU-1 support is "put the files there". The pack
is tools/gen_msu1.py's small fixture: 8 generated pictures and an 0.8 s tone
track, regenerated here, never committed.

WHAT IS CLAIMED, and the output region each claim is read from:

  * detection and fallback — the status line the scene printed (the BG3
    tilemap words, decoded): chip + track; no chip; chip without the track.
    And the fallback is REAL: without the chip or the track the SPC song is
    sounding (S-DSP voice envelopes), and with them no SPC voice sounds.
  * the video lands byte for byte — every frame the screen shows is, at that
    moment, a whole record of the file in VRAM (CHR + tilemap rows) with its
    palettes in CGRAM words 32-127, in file order, looping, at exactly three
    VBlanks a frame; and the screenshot's window pixels are that frame's
    picture.
  * the busy waits WAIT — on the MSU1_BUSY_SIM twin, which reports both busy
    bits for the first 5 polls of every wait (the shape a cart produces;
    Mesen2 never does): the audio wait and the data wait each took 6 polls
    (1 on the real build), and the loop seek's non-blocking wait holds the
    stream for exactly the busy VBlanks — while every frame still lands byte
    for byte.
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

from machine import Machine, MemoryType  # noqa: E402
import gen_msu1 as g  # noqa: E402

BUILD = SUPERFORGE / "build"
ROM = BUILD / "msu1_demo.sfc"
ROM_BUSY = BUILD / "msu1_demo_busysim.sfc"
_JMAP = json.loads((BUILD / "msd" / "symbol_map.json").read_text())

W, V, C, D = (MemoryType.SnesWorkRam, MemoryType.SnesVideoRam,
              MemoryType.SnesCgRam, MemoryType.SpcDspRegisters)


def _sym(name, scene="play"):
    pool = _JMAP["scenes"][scene]["placements"] if scene else _JMAP["globals"]
    for p in pool:
        if p["sym"] == name:
            return p
    raise KeyError(f"{name} is not in the emitted map")


CHR = [_sym("ES_V_FMV_CHR_A")["start"], _sym("ES_V_FMV_CHR_B")["start"]]
MAP = [_sym("ES_V_FMV_MAP_A")["start"], _sym("ES_V_FMV_MAP_B")["start"]]
TEXT_MAP = _sym("ES_V_TEXT_MAP")["start"]
PAL = _sym("ES_C_FMV_PAL")["start"]
POLLS = _sym("ES_MSU_POLLS", None)["start"]
APOLLS = _sym("ES_MSU_APOLLS", None)["start"]
SPOLLS = _sym("ES_MSU_SPOLLS", None)["start"]
FAIL = _sym("ES_MSU_FAIL", None)["start"]

# The rail's vocabulary (game/msu1_demo/msd.inc + the format), written out so
# the assertions are not a function of the source they test.
ROW0 = 6                    # first window row of the tilemap
ROW_AUDIO, ROW_VIDEO, COL = 24, 25, 2
ENVX = [v * 16 + 8 for v in range(8)]   # S-DSP voice envelope outputs
SHOT_TOP = 7                # screenshot row of picture line 0 (256x239 grab)
BUSY_N = 5                  # the Makefile's MSD_BUSY_N
N_FRAMES = 8
BOOT = 90


@pytest.fixture(scope="module", autouse=True)
def roms_built():
    for t in ("msu1_demo", "msu1-busysim"):
        r = run_make(t)
        assert r.returncode == 0, f"make {t} failed:\n{r.stdout}\n{r.stderr}"
    yield


@pytest.fixture(autouse=True)
def hand_back_the_core():
    yield
    Machine.close_current()


@pytest.fixture(scope="module")
def pack(tmp_path_factory, roms_built):
    """One directory per case, each holding `msu1_demo.sfc` and exactly the
    side files the case is about."""
    src = tmp_path_factory.mktemp("msu1_pack")
    g.write_fixtures(src, "msu1_demo", N_FRAMES)
    dirs = {}
    for case, rom, files in (
            ("full", ROM, ("msu1_demo.msu", "msu1_demo-1.pcm")),
            ("nochip", ROM, ()),
            ("notrack", ROM, ("msu1_demo.msu",)),
            ("busy", ROM_BUSY, ("msu1_demo.msu", "msu1_demo-1.pcm"))):
        d = tmp_path_factory.mktemp(case)
        shutil.copy(rom, d / "msu1_demo.sfc")
        for f in files:
            shutil.copy(src / f, d / f)
        dirs[case] = d / "msu1_demo.sfc"
    n, recs = g.read_video(src / "msu1_demo.msu")
    assert n == N_FRAMES
    pals = [r[2] for r in recs]
    assert len(set(pals)) == N_FRAMES, "fixture palettes must identify frames"
    return dirs, recs


def _text(m, row, n=32):
    """The BG3 row as ASCII: glyph n IS tile n, ' ' = 0 (bg_text)."""
    raw = m.read_bytes(V, (TEXT_MAP + row * 32) * 2, n * 2)
    return "".join(
                   chr(((raw[i] | raw[i + 1] << 8) & 0x3FF) + 32)
                   for i in range(0, len(raw), 2)).strip()


def _voices_sounding(m, frames=60, every=5):
    """How many of `frames` sampled moments had any S-DSP voice envelope
    above zero — the SPC is making sound, read at the DSP itself."""
    hits = 0
    for _ in range(frames // every):
        m.advance(every)
        dsp = m.read_bytes(D, 0, 128)
        hits += any(dsp[a] for a in ENVX)
    return hits


def _shown(m, recs):
    """Which file frame CGRAM holds, or None."""
    pal = m.read_bytes(C, PAL * 2, len(recs[0][2]))
    hits = [i for i, r in enumerate(recs) if r[2] == pal]
    return hits[0] if hits else None


def _buffer(m, b):
    chr_ = m.read_bytes(V, CHR[b] * 2, g.CHR_BYTES)
    rows = m.read_bytes(V, (MAP[b] + ROW0 * 32) * 2, g.MAP_BYTES)
    return chr_, rows


# =============================================================================
# detection + fallback
# =============================================================================
@pytest.mark.parametrize("case, audio, video", [
    ("full", "AUDIO  MSU-1 TRACK 1, LOOPING", "VIDEO  MSU-1 STREAM, 20 FPS"),
    ("nochip", "AUDIO  NO MSU-1: SPC SONG", "VIDEO  NO STREAM"),
    ("notrack", "AUDIO  NO TRACK 1: SPC SONG", "VIDEO  MSU-1 STREAM, 20 FPS"),
])
def test_the_status_line_reports_what_was_found(pack, case, audio, video):
    m = Machine(str(pack[0][case])).advance(BOOT)
    assert _text(m, ROW_AUDIO) == audio
    assert _text(m, ROW_VIDEO) == video


@pytest.mark.parametrize("case, spc_plays", [
    ("full", False), ("nochip", True), ("notrack", True)])
def test_the_spc_song_plays_exactly_when_the_track_cannot(pack, case, spc_plays):
    m = Machine(str(pack[0][case])).advance(BOOT)
    hits = _voices_sounding(m)
    if spc_plays:
        assert hits >= 10, f"{case}: SPC voices sounded at {hits}/12 samples"
    else:
        assert hits == 0, f"{case}: SPC voices sounded at {hits}/12 samples"


def test_without_a_stream_bg1_is_blank(pack):
    m = Machine(str(pack[0]["nochip"])).advance(BOOT)
    for b in (0, 1):
        words = m.read_bytes(V, MAP[b] * 2, 2048)
        assert set(words[0::2]) == {g.BLANK_TILE & 0xFF} and \
            set(words[1::2]) == {g.BLANK_TILE >> 8}, f"map {b} not all blank"


# =============================================================================
# the video
# =============================================================================
def _window_diff(m, shot, want):
    """Pixels of the screenshot's 224x128 window that differ from `want`."""
    from PIL import Image
    m.take_screenshot(str(shot))
    img = Image.open(shot).convert("RGB")
    assert img.size == (256, 239)
    top = SHOT_TOP + ROW0 * 8
    gb = img.crop((16, top, 16 + g.WIDTH, top + g.HEIGHT)).tobytes()
    return sum(1 for i, w in enumerate(want) if tuple(gb[3 * i:3 * i + 3]) != w)


def _walk(m, recs, steps, tmp_path):
    """Step one frame at a time; at each, the shown frame (from CGRAM), that
    a VRAM buffer holds exactly that frame's record, and that the DISPLAYED
    picture is that frame's.

    The last check is what ties the record to the buffer BG1SC/BG12NBA
    actually select (audit-1 L2): the two VRAM buffers hold different
    frames, so "some buffer holds frame k" passes a wrong-buffer flip, while
    the screenshot is the PPU's own composite of the selected buffer under
    the palettes in CGRAM. (BG1SC/BG12NBA are write-only and the harness
    exposes no PPU register state, so the composite is the readable truth.)
    The expected picture is rebuilt from the FILE's bytes (_render).

    The capture IS the step: Machine.take_screenshot spends one emulated
    frame and holds the pixels of the frame current when it was called, so
    the reads come first and the capture moves the machine on by one."""
    seq, want = [], {}
    for step in range(steps):
        k = _shown(m, recs)
        assert k is not None, "CGRAM holds no file frame's palettes"
        whole = any(_buffer(m, b) == (recs[k][0], recs[k][1]) for b in (0, 1))
        assert whole, f"frame {k} is on screen but no buffer holds its record"
        if k not in want:
            want[k] = _render(recs[k])
        diff = _window_diff(m, tmp_path / f"w{step}.png", want[k])
        assert diff == 0, (f"step {step}: CGRAM holds frame {k} but the "
                           f"displayed window differs in {diff} pixels — the "
                           f"flip shows the wrong buffer")
        seq.append(k)
    return seq


def _runs(seq):
    out = []
    for k in seq:
        if out and out[-1][0] == k:
            out[-1][1] += 1
        else:
            out.append([k, 1])
    return out


def test_every_shown_frame_is_whole_in_vram_in_order_at_20fps(pack, tmp_path):
    dirs, recs = pack
    m = Machine(str(dirs["full"])).advance(BOOT)
    seq = _walk(m, recs, 3 * N_FRAMES * 2 + 6, tmp_path)
    runs = _runs(seq)
    inner = runs[1:-1]                       # the ends are cut by the window
    assert len(inner) >= N_FRAMES + 2
    for (k, n), (k2, _) in zip(inner, inner[1:]):
        assert k2 == (k + 1) % N_FRAMES, f"order broke: {k} -> {k2} ({runs})"
    assert all(n == 3 for _, n in inner), f"not 3 VBlanks a frame: {runs}"
    assert any(k == 0 for k, _ in inner[1:]), f"never looped: {runs}"


def test_the_window_shows_the_frames_picture(pack, tmp_path):
    """The composited output: the 224x128 window equals the frame's picture,
    rebuilt from the FILE's palette words (5-bit -> 8-bit the PPU-output way,
    (c << 3) | (c >> 2)) and its CHR + tilemap."""
    from PIL import Image
    dirs, recs = pack
    m = Machine(str(dirs["full"])).advance(BOOT)
    for _ in range(3):
        m.advance(4)
        k = _shown(m, recs)
        shot = tmp_path / f"f{k}.png"
        m.take_screenshot(str(shot))
        img = Image.open(shot).convert("RGB")
        assert img.size == (256, 239)
        top = SHOT_TOP + ROW0 * 8
        got = img.crop((16, top, 16 + g.WIDTH, top + g.HEIGHT))
        want = _render(recs[k])
        gb = got.tobytes()
        diff = sum(1 for i, w in enumerate(want) if tuple(gb[3 * i:3 * i + 3]) != w)
        assert diff == 0, f"frame {k}: {diff} window pixels differ"


def _render(rec):
    chr_, rows, pal = rec
    cols = []
    for i in range(0, len(pal), 2):
        w = pal[i] | pal[i + 1] << 8
        c = [(w >> s) & 31 for s in (0, 5, 10)]
        cols.append(tuple((v << 3) | (v >> 2) for v in c))
    out = []
    for y in range(g.HEIGHT):
        r, ty = divmod(y, 8)
        for x in range(g.WIDTH):
            cx, tx = divmod(x + 16, 8)
            e = rows[(r * 32 + cx) * 2] | rows[(r * 32 + cx) * 2 + 1] << 8
            t, p = e & 0x3FF, (e >> 10) & 7
            base = t * 32
            bit = 7 - tx
            v = sum(((chr_[base + (q // 2) * 16 + ty * 2 + (q & 1)] >> bit) & 1) << q
                    for q in range(4))
            out.append(cols[(p - g.FIRST_PAL) * 16 + v] if v else (0, 0, 0))
    return out


# =============================================================================
# the busy waits
# =============================================================================
def test_the_real_build_never_waits_on_mesen(pack):
    """The control: Mesen2's busy bits never assert, so each wait is 1 poll.
    The BUSY_SIM twin below is what makes that wait observable at all."""
    m = Machine(str(pack[0]["full"])).advance(BOOT)
    assert m.read_u16(W, APOLLS) == 1
    assert m.read_u16(W, SPOLLS) == 1
    assert m.read_u16(W, POLLS) == 1
    assert m.read_u16(W, FAIL) == 0             # and nothing timed out


def test_the_busy_waits_wait(pack, tmp_path):
    """Each wait is read where it cannot be confused with another (audit-1
    L3): the audio wait has ES_MSU_APOLLS, the boot header seek (blocking)
    ES_MSU_SPOLLS, and the VBlank loop re-seek ES_MSU_POLLS, read in the
    VBlank its flip started it — the loop re-seek touches neither of the
    other two, so their counts are the boot waits' own."""
    dirs, recs = pack
    m = Machine(str(dirs["busy"]))
    m.run_until(lambda m: _shown(m, recs) == N_FRAMES - 1, BOOT,
                "the last frame is first shown: its flip started the loop seek")
    assert _text(m, ROW_AUDIO) == "AUDIO  MSU-1 TRACK 1, LOOPING"
    assert m.read_u16(W, APOLLS) == BUSY_N + 1, "audio wait did not wait"
    assert m.read_u16(W, SPOLLS) == BUSY_N + 1, "header seek wait did not wait"
    assert m.read_u16(W, POLLS) == 1, "the loop seek's first VBlank poll"
    assert m.read_u16(W, FAIL) == 0
    assert _text(m, ROW_VIDEO) == "VIDEO  MSU-1 STREAM, 20 FPS"
    # The loop seek is non-blocking and bounded: this twin lowers the bound
    # to MSD_READY_MAX = 3 (< BUSY_N + 1), so it REPORTS the timeout — the
    # sticky code and the status line — while the seek still completes.
    m.advance(BUSY_N + 3)                       # the 3 + BUSY_N VBlank hold ends
    assert m.read_u16(W, POLLS) == BUSY_N + 1, "loop seek wait did not wait"
    assert m.read_u16(W, SPOLLS) == BUSY_N + 1, "the loop seek touched it"
    assert m.read_u16(W, FAIL) == 1                 # MSU1_FAIL_SEEK
    assert _text(m, ROW_VIDEO) == "VIDEO  E1 LOOP SEEK TIMEOUT"
    assert _shown(m, recs) == 0, "the stream did not resume after the seek"
    seq = _walk(m, recs, 3 * N_FRAMES * 2 + 12, tmp_path)
    runs = _runs(seq)[1:-1]
    for k, n in runs:
        # the last frame stays up while the loop seek is busy: the flip
        # VBlank polls once (busy), BUSY_N - 1 more VBlanks are busy, then
        # frame 0's first chunk streams — 3 + BUSY_N VBlanks in all
        want = 3 + BUSY_N if k == N_FRAMES - 1 else 3
        assert n == want, f"frame {k} held {n} VBlanks, want {want}: {runs}"
    assert any(k == N_FRAMES - 1 for k, _ in runs), runs
