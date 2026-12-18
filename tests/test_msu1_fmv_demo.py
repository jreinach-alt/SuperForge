"""runtime: ~60 s — lockstep, plus one PAL child process.

msu1_fmv_demo — 8bpp MSU-1 video in a forced-blank letterbox (docs/105).

Lockstep-native: `Machine` only, every read from a parked exact frame
(scanline 224). The stream is tools/gen_msu1.py's `fixtures8` pack: 16
LOSSLESS pictures a region (<= 255 BGR555 colours each, so the screen must
equal the source picture exactly), every one with its own palette, the PAL
stream's tagged so a test can tell the streams apart.

WHAT IS CLAIMED, and the output region each claim is read from:

  * every displayed frame is the file's, byte for byte: at every park the
    buffer BG1 shows (FRONT) holds the shown frame's 504 tiles — the
    exclusive region's 344 and the shared region's 160 — and CGRAM holds its
    palette (VRAM + CGRAM vs the .msu record);
  * no partial frames: consecutive parks show the same frame or the next
    one, never a mix (the byte check holds at EVERY park, including the
    ones straight after a flip);
  * fps: every frame is up for exactly 2 parks — 60.0988 / 2 = 30.05 fps
    NTSC, and 50.007 / 2 = 25.00 fps PAL from the PAL stream (child
    process: the region is applied once per process);
  * the screenshot's window is the source picture, pixel for pixel, and the
    letterbox bands are black, at the rows the design puts them (taken at a
    frame's second park: a screenshot is the last COMPLETED frame);
  * the windows' DMA ends before their deadlines (the feature's diagnostics:
    the latched V counter after each transfer), with no overrun ever;
  * a restart (A) and the fallbacks (no chip; a v1 file) work;
  * the BUSY-SIM twin waits at every seek and still plays every frame whole.

The A/V offset and drift are tests/test_msu1_fmv_audio.py's.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import run_make

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))

from machine import Machine, MemoryType  # noqa: E402
import gen_msu1 as g  # noqa: E402
import msu1_video8 as v8  # noqa: E402
import numpy as np  # noqa: E402

BUILD = SUPERFORGE / "build"
ROM = BUILD / "msu1_fmv_demo.sfc"
ROM_BUSY = BUILD / "msu1_fmv_demo_busysim.sfc"
MAP = BUILD / "mfd" / "symbol_map.json"
BASE = "msu1_fmv_demo"

W, V, C = MemoryType.SnesWorkRam, MemoryType.SnesVideoRam, MemoryType.SnesCgRam

# The design, written out so the assertions are not a function of the source
# they test (docs/105 §2).
N_FRAMES = 16
TOP, LINES = 40, 144                 # top band; picture lines
X0 = 16                              # picture's first column
SHOT_TOP = 7                         # screenshot row of content line 0
PARKS_PER_FRAME = 2
DEADLINE = {"bottom": 224, "vblank": 262, "top": TOP}
BUSY_N = 5                           # the Makefile's MSD_BUSY_N
ROW_WHY = 13
# the status screen's rows (fmd.inc), written out
FMD_ROW_REV, FMD_ROW_MODE, FMD_ROW_FAIL, FMD_ROW_SEQ = 7, 9, 11, 12


def _jmap():
    return json.loads(MAP.read_text())


def _sym(name, scene="film"):
    j = _jmap()
    pool = j["scenes"][scene]["placements"] if scene else j["globals"]
    for p in pool:
        if p["sym"] == name:
            return p["start"]
    raise KeyError(f"{name} is not in the emitted map")


@pytest.fixture(scope="module", autouse=True)
def roms_built():
    for t in ("msu1_fmv_demo", "msu1-fmv-busysim"):
        r = run_make(t)
        assert r.returncode == 0, f"make {t} failed:\n{r.stdout}\n{r.stderr}"
    yield


@pytest.fixture(autouse=True)
def hand_back_the_core():
    yield
    Machine.close_current()


@pytest.fixture(scope="module")
def pack(tmp_path_factory, roms_built):
    src = tmp_path_factory.mktemp("fv2_pack")
    g.write_fixtures8(src, BASE, N_FRAMES)
    v1 = tmp_path_factory.mktemp("fv2_v1")
    g.write_fixtures(v1, BASE, 2)                 # a v1 stream: not playable
    dirs = {}
    for case, rom, files, srcdir in (
            ("full", ROM, (f"{BASE}.msu", f"{BASE}-1.pcm"), src),
            ("nochip", ROM, (), src),
            ("v1", ROM, (f"{BASE}.msu",), v1),
            ("busy", ROM_BUSY, (f"{BASE}.msu", f"{BASE}-1.pcm"), src)):
        d = tmp_path_factory.mktemp(case)
        shutil.copy(rom, d / f"{BASE}.sfc")
        for f in files:
            shutil.copy(srcdir / f, d / f)
        dirs[case] = d / f"{BASE}.sfc"
    vid = v8.read_file(src / f"{BASE}.msu")
    assert len(vid["ntsc"]) == len(vid["pal"]) == N_FRAMES
    assert len(vid["ntsc_slow"]) == len(vid["pal_slow"]) == N_FRAMES
    # palettes without their sequence word (word 0) still tell frames apart
    pals = {r[-510:] for k in ("ntsc", "pal", "ntsc_slow", "pal_slow")
            for r in vid[k]}
    assert len(pals) == 4 * N_FRAMES, "fixture palettes must identify frames"
    return dirs, vid


def _u16(m, a):
    return m.read_u16(W, a)


class _Film:
    def __init__(self):
        self.x = _sym("ES_V_FV2_CHR_X")
        self.y = _sym("ES_V_FV2_CHR_Y")
        self.z = _sym("ES_V_FV2_CHR_Z")
        self.shown = _sym("ES_FV2_SHOWN")
        self.front = _sym("ES_FV2_FRONT")
        self.state = _sym("ES_FV2_STATE")
        self.diag = _sym("ES_FV2_DIAG")

    def check(self, m, recs):
        """-> the shown frame (None before the first flip); asserts the front
        buffer + CGRAM are that frame's record."""
        s = _u16(m, self.shown)
        if s == 0xFFFF:
            return None
        excl = self.x if _u16(m, self.front) == 0 else self.y
        r = recs[s]
        assert m.read_bytes(V, excl * 2, v8.P1_BYTES) == r[:v8.P1_BYTES], \
            f"frame {s}: exclusive tiles differ from the file"
        assert m.read_bytes(V, self.z * 2, v8.P2_BYTES) == \
            r[v8.P1_BYTES:v8.P1_BYTES + v8.P2_BYTES], \
            f"frame {s}: shared tiles differ from the file"
        # CGRAM = the palette with word 0 black: the record's word 0 is its
        # sequence word, read by the CPU, never sent to CGRAM
        assert m.read_bytes(C, 0, 512) == b"\0\0" + r[-510:], \
            f"frame {s}: CGRAM differs from its palette"
        return s


def _walk(m, recs, parks):
    f = _Film()
    return [f.check(m.advance(1), recs) for _ in range(parks)]


def _runs(seq):
    out = []
    for s in seq:
        if s is None:
            continue
        if out and out[-1][0] == s:
            out[-1][1] += 1
        else:
            out.append([s, 1])
    return out


# =============================================================================
# the picture
# =============================================================================
def test_every_frame_whole_in_order_at_30fps(pack):
    dirs, vid = pack
    m = Machine(str(dirs["full"]))
    seq = _walk(m, vid["ntsc"], 2 * N_FRAMES + 12)
    runs = _runs(seq)
    assert [k for k, _ in runs] == list(range(N_FRAMES)), \
        f"frames out of order or missing: {runs}"
    # every frame but the last (held) is up for exactly 2 parks
    assert all(n == PARKS_PER_FRAME for _, n in runs[:-1]), runs


def test_the_window_is_the_source_picture(pack, tmp_path):
    dirs, vid = pack
    m = Machine(str(dirs["full"]))
    f = _Film()
    checked = set()
    prev = None
    for _ in range(2 * N_FRAMES + 4):
        s = f.check(m.advance(1), vid["ntsc"])
        # a screenshot is the last COMPLETED frame (the harness's one-frame
        # presentation lag), so take it at a frame's second park, when the
        # completed frame was drawn from the same buffer the check just read
        # ...and once the boot fade-in has finished (it scales brightness,
        # which the screenshot sees and VRAM/CGRAM do not)
        fading = m.read_bytes(W, _sym("ES_FADE_CTL", None) + 1, 1)[0]
        if s is None or s != prev or s in checked or s % 5 or fading:
            prev = s
            continue
        prev = s
        p = tmp_path / f"shot{s}.png"
        m.take_screenshot(str(p))
        from PIL import Image
        a = np.asarray(Image.open(p).convert("RGB")).astype(int)
        win = a[SHOT_TOP + TOP:SHOT_TOP + TOP + LINES, X0:X0 + v8.WIDTH]
        want = v8.fixture_picture(s, N_FRAMES).astype(int)
        assert (win == want).all(), \
            f"frame {s}: {int((win != want).any(-1).sum())} window pixels differ"
        assert not a[SHOT_TOP:SHOT_TOP + TOP].any(), "top band not black"
        assert not a[SHOT_TOP + TOP + LINES:SHOT_TOP + 224].any(), \
            "bottom band not black"
        assert not a[SHOT_TOP + TOP:SHOT_TOP + TOP + LINES, :X0].any()
        checked.add(s)
    assert len(checked) >= 3, f"screenshots taken of {sorted(checked)}"


def test_the_windows_meet_their_deadlines(pack):
    dirs, vid = pack
    m = Machine(str(dirs["full"]))
    _walk(m, vid["ntsc"], 2 * N_FRAMES + 8)
    d = _sym("ES_FV2_DIAG")
    end_b, end_v, end_t = (_u16(m, d + o) for o in (0, 2, 4))
    late, irqs, flips = (_u16(m, d + o) for o in (6, 8, 10))
    assert late == 0, f"{late} window(s) overran"
    assert flips == N_FRAMES
    assert 185 < end_b < DEADLINE["bottom"], f"bottom band DMA ended line {end_b}"
    assert 225 <= end_v < DEADLINE["vblank"], f"VBlank DMA ended line {end_v}"
    assert 0 < end_t < DEADLINE["top"], f"top band DMA ended line {end_t}"
    assert irqs >= 2 * (2 * N_FRAMES), f"{irqs} scanline IRQs"


def test_a_restarts_mid_stream_at_a_frame_boundary(pack):
    """A pressed while frame ~5 is up (far from the end): the stream goes
    back to frame 0 at the next frame boundary, BEFORE the film's last frame
    ever went up, and then plays every frame whole and in order (audit-1 F8:
    a restart that only happened after the end would also show a 0 again)."""
    dirs, vid = pack
    m = Machine(str(dirs["full"]))
    before = _walk(m, vid["ntsc"], 2 * 9)
    k0 = max(s for s in before if s is not None)
    assert 3 <= k0 < N_FRAMES - 4, f"pressed at frame {k0}: not mid-stream"
    m.advance(1, pad1={"a": True})
    seq = before + _walk(m, vid["ntsc"], 2 * N_FRAMES + 16)
    ks = [k for k, _ in _runs(seq)]
    i0 = ks.index(0, 1)                           # the restart's frame 0
    assert ks[:i0] == list(range(ks[i0 - 1] + 1)), f"before the restart: {ks}"
    assert ks[i0 - 1] <= k0 + 1 < N_FRAMES - 1, \
        f"the restart came after frame {ks[i0 - 1]}, not mid-stream: {ks}"
    assert ks[i0:] == list(range(N_FRAMES)), f"after the restart: {ks}"
    runs = _runs(seq)
    assert all(n == PARKS_PER_FRAME for _, n in runs[i0:-1]), runs


# =============================================================================
# the checks (audit-1 F1/F2/F7): short transfers, sequence words, the clock
# =============================================================================
D_LATE = 6
D_FAILS, D_FCODE, D_FDAS = 16, 18, 20
D_SEQBAD, D_LATEFL, D_RESYNC, D_SEQGOT = 24, 26, 28, 30


def _diag(m, off):
    return _u16(m, _sym("ES_FV2_DIAG") + off)


def _band_enable_site(rom: bytes) -> int:
    """The ROM offset of the band channel's MDMAEN immediate in fv2_dma_band:
    `lda #(1 << ch); sta $420B; ldy $43x5` — unique by its channel."""
    ch = next(c["ch"] for c in _jmap()["scenes"]["film"]["channels"]
              if c["name"] == "fv2_bq")
    pat = bytes([0xA9, 1 << ch, 0x8D, 0x0B, 0x42, 0xAC, 0x05 + 16 * ch, 0x43])
    at = rom.find(pat)
    assert at >= 0 and rom.find(pat, at + 1) < 0, "band enable site not unique"
    return at + 1


def _on_clock(seq, first_park):
    """[(frame k, park it went up - (first_park + 2k))] for every flip."""
    out = []
    prev = None
    for i, s in enumerate(seq):
        if s is not None and s != prev:
            out.append((s, i - first_park - PARKS_PER_FRAME * s))
        prev = s
    return out


def test_a_short_transfer_is_counted_shown_and_realigned(pack):
    """The S-CPU-A erratum's signature — a GP-DMA that does not happen,
    DAS unchanged — forced in the emulator: the band DMA's enable patched to
    0 for exactly one top-band window. The feature must see DAS != 0, record
    the window (W3) and the DAS left, re-seek, and put up only whole frames
    from the file afterwards, each ON THE CLOCK (frame k at 2k display frames
    after frame 0); the status screen shows the code."""
    dirs, vid = pack
    m = Machine(str(dirs["full"]))
    f = _Film()
    seq = _walk(m, vid["ntsc"], 9)
    first = next(i for i, s in enumerate(seq) if s == 0)
    while _u16(m, _sym("ES_FV2_PHASE")) != 1:    # next top window: phase 2,
        seq.append(f.check(m.advance(1), vid["ntsc"]))   # not a flip
    rom = bytes(m.read_bytes(MemoryType.SnesPrgRom, 0, 0x80000))
    site = _band_enable_site(rom)
    m.write_bytes(MemoryType.SnesPrgRom, site, b"\x00")
    seq.append(f.check(m.advance(1), vid["ntsc"]))
    m.write_bytes(MemoryType.SnesPrgRom, site, rom[site:site + 1])
    assert _diag(m, D_FAILS) == 1
    assert _diag(m, D_FCODE) == 3, "the short transfer was not W3's"
    assert _diag(m, D_FDAS) == 5632, "the DAS left is not the whole chunk"
    seq += _walk(m, vid["ntsc"], 2 * N_FRAMES + 12)
    ks = [k for k, _ in _runs(seq)]
    assert ks == sorted(ks) and ks[-1] == N_FRAMES - 1, f"not realigned: {ks}"
    assert len(ks) < N_FRAMES, "no frame was skipped: the failure cost nothing?"
    clock = _on_clock(seq, first)
    assert all(d == 0 for _, d in clock), f"a flip off the clock: {clock}"
    assert _diag(m, D_RESYNC) >= 1 and _diag(m, D_SEQBAD) == 0
    assert _diag(m, D_LATE) == 0
    # ---- the status screen (Start) shows it ---------------------------------
    m.advance(1, pad1={"start": True})
    m.advance(90)
    assert _text(m, FMD_ROW_FAIL) == "DMA FAIL 0001 W3 DAS 1600"
    assert _text(m, FMD_ROW_SEQ) == "SEQ BAD 0000"


def test_a_bad_sequence_word_is_counted_and_realigned(pack, tmp_path):
    """A record whose sequence word is wrong (as stale or underrun data from
    the cart would be): counted, its word recorded, the stream re-seeked;
    every later frame whole and on the clock."""
    dirs, vid = pack
    d = tmp_path / "seq"
    d.mkdir()
    for f in dirs["full"].parent.iterdir():
        shutil.copy(f, d / f.name)
    msu = bytearray((d / f"{BASE}.msu").read_bytes())
    k = 6
    at = vid["off_ntsc"] + k * v8.REC_BYTES + v8.P1_BYTES + v8.P2_BYTES
    assert msu[at] | msu[at + 1] << 8 == k, "record 6's sequence word"
    msu[at:at + 2] = (0x1234).to_bytes(2, "little")
    (d / f"{BASE}.msu").write_bytes(msu)
    m = Machine(str(d / f"{BASE}.sfc"))
    seq = _walk(m, vid["ntsc"], 2 * N_FRAMES + 16)
    assert _diag(m, D_SEQBAD) == 1 and _diag(m, D_SEQGOT) == 0x1234
    assert _diag(m, D_RESYNC) >= 1 and _diag(m, D_FAILS) == 0
    ks = [k for k, _ in _runs(seq)]
    assert ks == sorted(ks) and ks[-1] == N_FRAMES - 1, ks
    first = next(i for i, s in enumerate(seq) if s == 0)
    clock = _on_clock(seq, first)
    assert all(dd == 0 for _, dd in clock), clock


def test_every_record_carries_its_sequence_word(pack):
    _, vid = pack
    for key in ("ntsc", "pal", "ntsc_slow", "pal_slow"):
        assert [v8.seq_of(r) for r in vid[key]] == list(range(N_FRAMES)), key


def test_b_at_power_on_plays_the_slow_stream_at_20fps(pack):
    """B held at power-on: the slow stream (3 display frames a video frame,
    2/3 of the data a display frame), every frame whole, on the clock, no
    overrun (audit-1 F2's fallback, measured: the DMA end lines)."""
    dirs, vid = pack
    m = Machine(str(dirs["full"]))
    f = _Film()
    seq = [f.check(m.advance(1, pad1={"b": True}), vid["ntsc_slow"])
           for _ in range(6)]
    seq += _walk(m, vid["ntsc_slow"], 3 * N_FRAMES + 8)
    assert _u16(m, _sym("ES_FV2_FLAGS")) & 4, "not the slow stream"
    runs = _runs(seq)
    assert [k for k, _ in runs] == list(range(N_FRAMES)), runs
    assert all(n == 3 for _, n in runs[:-1]), runs
    end_b, end_v, end_t = (_diag(m, o) for o in (0, 2, 4))
    assert _diag(m, D_LATE) == 0 and _diag(m, D_LATEFL) == 0
    assert 185 < end_b < DEADLINE["bottom"]
    assert 225 <= end_v < DEADLINE["vblank"]
    assert 0 < end_t < DEADLINE["top"]


def test_no_band_irq_after_the_film(pack):
    """Leaving the film disarms its band IRQ (audit-1 F6): MAIN's vector
    stub counts every IRQ entry; on the status screen the count stands
    still. B there plays the film again, slow, and the IRQs come back."""
    dirs, vid = pack
    m = Machine(str(dirs["full"]))
    _walk(m, vid["ntsc"], 12)
    irqs = _sym("US_IRQS", None)
    assert _u16(m, irqs) > 0
    m.advance(1, pad1={"start": True})
    m.advance(60)
    assert m.read_bytes(W, _sym("ES_SM_CTL", None), 1)[0] == 1, "not on status"
    n = _u16(m, irqs)
    m.advance(120)
    assert _u16(m, irqs) == n, f"{_u16(m, irqs) - n} IRQ(s) outside the film"
    assert _text(m, FMD_ROW_MODE) == "MODE 30 FPS"
    m.advance(1, pad1={"b": True})
    m.advance(60)
    assert _u16(m, _sym("ES_FV2_FLAGS")) & 4, "B did not pick the slow stream"
    assert _u16(m, irqs) > n, "the replay's band IRQ was not re-armed"


def test_the_status_screen_shows_the_console_revisions(pack):
    """$4210 & $0F (the 5A22) and $213F & $0F (PPU2), read once at boot,
    shown on the status screen in hex: the owner reads which erratum
    applies to the console off it."""
    dirs, _ = pack
    m = Machine(str(dirs["full"])).advance(8)
    m.advance(1, pad1={"start": True})
    m.advance(60)
    cpu = _u16(m, _sym("US_CPUREV", None))
    ppu = _u16(m, _sym("US_PPUREV", None))
    assert 1 <= cpu <= 3 and 1 <= ppu <= 3, (cpu, ppu)
    assert _text(m, FMD_ROW_REV) == f"CPU REV {cpu:X}  PPU2 REV {ppu:X}"


# =============================================================================
# PAL — a child process (the region is applied once per process)
# =============================================================================
_PAL_CHILD = r"""
import json, sys
sys.path.insert(0, sys.argv[1] + "/vendor"); sys.path.insert(0, sys.argv[1] + "/tools")
from machine import Machine, MemoryType
import msu1_video8 as v8
W, V, C = MemoryType.SnesWorkRam, MemoryType.SnesVideoRam, MemoryType.SnesCgRam
a = json.loads(sys.argv[3])
recs = v8.read_file(sys.argv[2].replace(".sfc", ".msu"))["pal"]
m = Machine(sys.argv[2])
seq, bad = [], 0
for _ in range(a["parks"]):
    m.advance(1)
    s = m.read_u16(W, a["shown"])
    if s == 0xFFFF:
        seq.append(None); continue
    ex = a["x"] if m.read_u16(W, a["front"]) == 0 else a["y"]
    r = recs[s]
    ok = (m.read_bytes(V, ex * 2, v8.P1_BYTES) == r[:v8.P1_BYTES]
          and m.read_bytes(V, a["z"] * 2, v8.P2_BYTES) == r[v8.P1_BYTES:-512]
          and m.read_bytes(C, 0, 512) == b"\0\0" + r[-510:])
    bad += not ok
    seq.append(s)
print("FV2PAL " + json.dumps({"seq": seq, "bad": bad,
                              "late": m.read_u16(W, a["diag"] + 6)}))
"""


def test_pal_plays_its_own_stream_at_25fps(pack):
    dirs, _ = pack
    f = _Film()
    args = dict(parks=2 * N_FRAMES + 8, shown=f.shown, front=f.front,
                x=f.x, y=f.y, z=f.z, diag=f.diag)
    r = subprocess.run([sys.executable, "-c", _PAL_CHILD, str(SUPERFORGE),
                        str(dirs["full"]), json.dumps(args)],
                       capture_output=True, text=True, timeout=600,
                       env=dict(os.environ, SF_REGION="pal"))
    line = next((x for x in r.stdout.splitlines() if x.startswith("FV2PAL ")), None)
    assert line, f"PAL child failed:\n{r.stdout}\n{r.stderr}"
    out = json.loads(line[len("FV2PAL "):])
    assert out["bad"] == 0, "a PAL frame differed from the PAL stream's record"
    assert out["late"] == 0
    runs = _runs(out["seq"])
    assert [k for k, _ in runs] == list(range(N_FRAMES)), runs
    assert all(n == PARKS_PER_FRAME for _, n in runs[:-1]), runs


# =============================================================================
# the fallbacks and the busy waits
# =============================================================================
def _text(m, row, n=32):
    base = _sym("ES_V_TEXT_MAP", "status")
    raw = m.read_bytes(V, (base + row * 32) * 2, n * 2)
    return "".join(chr(((raw[i] | raw[i + 1] << 8) & 0x3FF) + 32)
                   for i in range(0, len(raw), 2)).strip()


@pytest.mark.parametrize("case,why", [("nochip", "NO MSU-1 CHIP FOUND"),
                                      ("v1", "NO V2 VIDEO STREAM")])
def test_the_fallback_says_what_was_missing(pack, case, why):
    m = Machine(str(pack[0][case])).advance(60)
    assert _text(m, ROW_WHY) == why


def test_the_busy_waits_wait_and_every_frame_is_still_whole(pack):
    dirs, vid = pack
    m = Machine(str(dirs["busy"]))
    seq = _walk(m, vid["ntsc"], 2 * N_FRAMES + 2 * BUSY_N + 12)
    runs = _runs(seq)
    assert [k for k, _ in runs] == list(range(N_FRAMES)), runs
    assert all(n == PARKS_PER_FRAME for _, n in runs[:-1]), runs
    polls = _sym("ES_MSU_POLLS", None)
    apolls = _sym("ES_MSU_APOLLS", None)
    assert m.read_u16(W, apolls) == BUSY_N + 1, "soundtrack cue did not wait"
    # the last wait is the STREAM seek, polled once a VBlank from the NMI
    # hook (non-blocking): BUSY_N busy VBlanks, then ready
    assert m.read_u16(W, polls) == BUSY_N + 1, "stream seek did not wait"
