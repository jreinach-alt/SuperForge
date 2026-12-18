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
    pals = {r[-512:] for r in vid["ntsc"]} | {r[-512:] for r in vid["pal"]}
    assert len(pals) == 2 * N_FRAMES, "fixture palettes must identify frames"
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
        assert m.read_bytes(C, 0, 512) == r[-512:], \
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


def test_a_restarts_at_a_frame_boundary(pack):
    dirs, vid = pack
    m = Machine(str(dirs["full"]))
    _walk(m, vid["ntsc"], 2 * 6)
    m.advance(1, pad1={"a": True})
    seq = _walk(m, vid["ntsc"], 2 * 8 + 8)
    runs = _runs(seq)
    ks = [k for k, _ in runs]
    assert 0 in ks and ks[ks.index(0):] == list(range(len(ks) - ks.index(0))), \
        f"no clean restart from frame 0: {runs}"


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
          and m.read_bytes(C, 0, 512) == r[-512:])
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
    base = _sym("ES_V_TEXT_MAP", "fallback")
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
