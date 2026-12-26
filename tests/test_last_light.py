"""runtime: ~40 s - lockstep, plus one PAL child process.

last_light - the MSU-1 film player that loops (docs/notes/106).

The film itself is large and never committed, so these run on a short
synthetic pack: 12 LOSSLESS pictures a region (tools/msu1_video8.py's
fixture pictures: the screen must equal the source exactly), and half a
second of soundtrack. The feature's own proofs (deadlines, the gate, the
restart boundary, A/V lock) are tests/test_msu1_fmv_demo.py's and
tests/test_msu1_fmv_audio.py's; what is claimed here is the RAIL's:

  * from power-on the film plays every frame whole and in order (VRAM and
    CGRAM against the file, at every park), holds its last picture, and
    starts again by itself, twice over, the picture never leaving the
    screen in between (no dark or partial frame at the seam);
  * START starts it again mid-film;
  * SELECT, held, shows NO FAULTS and totals that agree with what was
    watched; let go, the film plays from its first frame;
  * a fault turns the verdict into FAULTS FOUND (a planted bad sequence
    word), so NO FAULTS is a reading and not a caption;
  * without the files, and with an unusable one, it says what to do;
  * a PAL console plays the PAL stream.
"""
import json
import os
import re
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

ROM = SUPERFORGE / "build" / "last_light.sfc"
MAP = SUPERFORGE / "build" / "ll" / "symbol_map.json"
BASE = "last_light"
W, V, C = MemoryType.SnesWorkRam, MemoryType.SnesVideoRam, MemoryType.SnesCgRam

# The design, written out (docs/notes/106): not read from the source under test.
N = 12                               # frames in the synthetic film
PARKS = 2                            # display frames a picture stays up
HOLD = 60                            # frames the last picture holds
TRACK_S = 0.5                        # the soundtrack: ends inside the hold
TOP, LINES, X0, SHOT_TOP = 40, 144, 16, 7
ROW_TITLE, ROW_A, ROW_B = 5, 8, 10


def _sym(name, scene="film"):
    j = json.loads(MAP.read_text())
    for p in j["scenes"][scene]["placements"] if scene else j["globals"]:
        if p["sym"] == name:
            return p["start"]
    raise KeyError(f"{name} is not in the emitted map")


@pytest.fixture(scope="module")
def pack(tmp_path_factory):
    r = run_make("last_light")
    assert r.returncode == 0, f"make last_light failed:\n{r.stdout}\n{r.stderr}"
    src = tmp_path_factory.mktemp("ll_src")
    ntsc = v8.encode_stream([v8.fixture_picture(k, N) for k in range(N)])
    pal = v8.encode_stream([v8.fixture_picture(k, N, tag=0x80) for k in range(N)])
    v8.write_file(src / f"{BASE}.msu", ntsc, pal)
    g.write_pcm(src / f"{BASE}-1.pcm", *v8.fixture_track(TRACK_S, [0.0]))
    bad = list(ntsc)                              # frame 5 names itself 9
    at = v8.P1_BYTES + v8.P2_BYTES
    bad[5] = bad[5][:at] + b"\x09\x00" + bad[5][at + 2:]
    dirs = {}
    for case in ("full", "none", "unusable", "bad"):
        d = tmp_path_factory.mktemp(case)
        shutil.copy(ROM, d / f"{BASE}.sfc")
        if case != "none":
            shutil.copy(src / f"{BASE}-1.pcm", d)
        if case == "full":
            shutil.copy(src / f"{BASE}.msu", d)
        elif case == "bad":
            v8.write_file(d / f"{BASE}.msu", bad, pal)
        elif case == "unusable":
            (d / f"{BASE}.msu").write_bytes(b"not a film" * 100)
        dirs[case] = str(d / f"{BASE}.sfc")
    return dirs, ntsc


@pytest.fixture(autouse=True)
def hand_back_the_core():
    yield
    Machine.close_current()


def _shown(m, recs):
    """-> the picture on screen (None before the first), its buffer and its
    palette checked byte for byte against the file."""
    s = m.read_u16(W, _sym("ES_FV2_SHOWN"))
    if s == 0xFFFF:
        return None
    front = "ES_V_FV2_CHR_Y" if m.read_u16(W, _sym("ES_FV2_FRONT")) else "ES_V_FV2_CHR_X"
    r = recs[s]
    assert m.read_bytes(V, _sym(front) * 2, v8.P1_BYTES) == r[:v8.P1_BYTES], s
    assert m.read_bytes(V, _sym("ES_V_FV2_CHR_Z") * 2, v8.P2_BYTES) == r[v8.P1_BYTES:-512], s
    assert m.read_bytes(C, 0, 512) == b"\0\0" + r[-510:], s
    return s


def _runs(seq):
    out = []
    for s in seq:
        if s is not None and out and out[-1][0] == s:
            out[-1][1] += 1
        elif s is not None:
            out.append([s, 1])
    return out


def _text(m, row, n=32):
    raw = m.read_bytes(V, (_sym("ES_V_TEXT_MAP", "notes") + row * 32) * 2, n * 2)
    return "".join(chr(((raw[i] | raw[i + 1] << 8) & 0x3FF) + 32)
                   for i in range(0, len(raw), 2)).strip()


def _page(m):
    return [_text(m, r) for r in range(28)]


def _value(page, label):
    line = next(x for x in page if x.startswith(label))
    return int(re.fullmatch(re.escape(label) + r" +(\d+)", line).group(1))


def _to_notes(m):
    """SELECT held until the page is up. -> the pictures the film had shown."""
    m.advance(60, pad1={"select": True})
    return _page(m)


def test_it_plays_whole_holds_and_starts_again_by_itself(pack, tmp_path):
    dirs, recs = pack
    m = Machine(dirs["full"])
    seq = []
    for _ in range(3 * (PARKS * N + HOLD + 12)):
        seq.append(_shown(m.advance(1), recs))
        if len(seq) > 60 and seq[-1] == seq[-2] == N - 1 and seq[-3] == N - 1:
            # at the seam: the last picture, still there, pixel for pixel
            p = tmp_path / "seam.png"
            if not p.exists():
                m.take_screenshot(str(p))
    runs = _runs(seq)
    assert [k for k, _ in runs][:2 * N + 1] == list(range(N)) * 2 + [0], runs
    assert all(n == PARKS for k, n in runs[:2 * N] if k != N - 1), runs
    held = [n for k, n in runs[:2 * N] if k == N - 1]
    assert len(held) == 2 and all(HOLD <= n <= HOLD + 12 for n in held), held
    first = next(i for i, s in enumerate(seq) if s is not None)
    assert None not in seq[first:], "the picture left the screen"
    from PIL import Image
    a = np.asarray(Image.open(tmp_path / "seam.png").convert("RGB"))
    win = a[SHOT_TOP + TOP:SHOT_TOP + TOP + LINES, X0:X0 + v8.WIDTH]
    assert (win == v8.fixture_picture(N - 1, N)).all()
    assert not a[SHOT_TOP:SHOT_TOP + TOP].any(), "the letterbox is not black"


def test_start_starts_it_again(pack):
    dirs, recs = pack
    m = Machine(dirs["full"])
    seq = [_shown(m.advance(1), recs) for _ in range(2 * 7)]
    k0 = max(s for s in seq if s is not None)
    assert 2 <= k0 < N - 4, k0
    m.advance(1, pad1={"start": True})
    seq += [_shown(m.advance(1), recs) for _ in range(2 * N + 10)]
    ks = [k for k, _ in _runs(seq)]
    again = ks.index(0, 1)
    assert ks[again - 1] <= k0 + 2 and ks[again:] == list(range(N)), ks


def test_the_checks_show_only_while_select_is_held(pack):
    dirs, recs = pack
    m = Machine(dirs["full"])
    m.advance(PARKS * N + 30)
    assert _shown(m, recs) == N - 1
    page = _to_notes(m)
    assert page[ROW_TITLE] == "LAST LIGHT" and page[ROW_A] == "NO FAULTS", page
    assert _value(page, "PICTURES SHOWN") == N
    assert _value(page, "FILM STARTED") == 1
    for fault in ("SHORT TRANSFERS", "OUT OF ORDER", "LATE PICTURES", "RE-SEEKS", "OVERRUNS"):
        assert _value(page, fault) == 0, page
    m.advance(120, pad1={"select": True})
    assert _page(m) == page, "the page must stay while SELECT is held"
    m.run_until(lambda q: q.read_u16(W, _sym("ES_FV2_SHOWN")) == 0, 120)
    seq = [_shown(m, recs)] + [_shown(m.advance(1), recs) for _ in range(PARKS * N + 4)]
    assert [k for k, _ in _runs(seq)] == list(range(N)), seq
    page = _to_notes(m)
    assert _value(page, "PICTURES SHOWN") == 2 * N, "totals are since power-on"
    assert _value(page, "FILM STARTED") == 2


def test_a_fault_changes_the_verdict(pack):
    m = Machine(pack[0]["bad"])
    m.advance(PARKS * N + 40)
    page = _to_notes(m)
    assert page[ROW_A] == "FAULTS FOUND", page
    assert _value(page, "OUT OF ORDER") >= 1


@pytest.mark.parametrize("case,line", [("none", "NO MSU-1 WAS FOUND."),
                                       ("unusable", "LAST_LIGHT.MSU IS NOT USABLE.")])
def test_without_a_film_it_says_what_to_do(pack, case, line):
    m = Machine(pack[0][case]).advance(90)
    page = " ".join(x for x in _page(m) if x)
    assert f"THE FILM CANNOT PLAY: {line}" in page
    assert ("PUT LAST_LIGHT.MSU AND LAST_LIGHT-1.PCM IN THE SAME FOLDER AS "
            "LAST_LIGHT.SFC.") in page
    assert ("MUST SUPPORT MSU-1." in page) == (case == "none")
    m.advance(120)
    assert line in _page(m), "the page must stay"


_PAL_CHILD = """
import json, sys
sys.path[:0] = [sys.argv[1] + "/vendor", sys.argv[1] + "/tools"]
from machine import Machine, MemoryType as T
a, m, seq = json.loads(sys.argv[3]), Machine(sys.argv[2]), []
for _ in range(a["parks"]):
    m.advance(1)
    s = m.read_u16(T.SnesWorkRam, a["shown"])
    seq.append(None if s == 0xFFFF else [s, m.read_bytes(T.SnesCgRam, 0, 512).hex()])
print("LLPAL " + json.dumps(seq))
"""


def test_a_pal_console_plays_the_pal_stream(pack):
    dirs, _ = pack
    args = dict(parks=PARKS * N + 8, shown=_sym("ES_FV2_SHOWN"))
    r = subprocess.run([sys.executable, "-c", _PAL_CHILD, str(SUPERFORGE), dirs["full"],
                        json.dumps(args)], capture_output=True, text=True, timeout=600,
                       env=dict(os.environ, SF_REGION="pal"))
    line = next((x for x in r.stdout.splitlines() if x.startswith("LLPAL ")), None)
    assert line, f"PAL child failed:\n{r.stdout}\n{r.stderr}"
    seq = [s for s in json.loads(line[6:]) if s]
    recs = v8.read_file(Path(dirs["full"]).with_suffix(".msu"))["pal"]
    assert [k for k, _ in _runs([k for k, _ in seq])] == list(range(N))
    assert all(bytes.fromhex(c) == b"\0\0" + recs[k][-510:] for k, c in seq)
