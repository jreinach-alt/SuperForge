"""warden: the sentry fight in sffx_cockpit's frame (docs/sffx.md, section 4).

runtime: ~1.5 min - three runs of about 12 s of the game in child processes.

What is read: VRAM and CGRAM of every picture on the frame it went up, the bar's map, the
game's own state, and the emulator's log of every job. THE EMULATOR ONLY.
"""
import csv
import json
import os
import pickle
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SUPERFORGE / "vendor"), str(SUPERFORGE / "tools"), str(SUPERFORGE / "tests")]
import mesen_runner  # noqa: E402,F401  (before numpy: its loader note)
import numpy as np  # noqa: E402
import sffx_core  # noqa: E402

BUILD = SUPERFORGE / "build"
OWN, SHARED = 344, 160                      # sffx_view.asm at 144 lines: SFV_X_TILES, SFV_Z_TILES
STATE = ("hp", "hits", "shot", "cycle", "glow", "shots")
HELD = 13                                   # pictures the frame is red after a hit


def run(tmp, rom, script, env=None):
    tmp.mkdir(exist_ok=True)
    spec = dict(rom=str(rom), map=str(BUILD / "ward"), out=str(tmp), script=script, keep="all", keep_hud=True,
                split=(OWN, SHARED))
    code = f"import sys; sys.argv[1:] = [sys.stdin.read()]; import sffx_probe as p; p.FLY += {STATE}; p.main()"
    r = subprocess.run([sys.executable, "-c", code], input=json.dumps(spec), cwd=SUPERFORGE / "tests", text=True,
                       capture_output=True, env=sffx_core.child_env(SFX_LOG=tmp / "jobs.csv", **(env or {})))
    assert r.returncode == 0, r.stderr[-2000:]
    got = pickle.loads((tmp / "run.pickle").read_bytes())
    got["jobs"] = list(csv.DictReader((tmp / "jobs.csv").open()))
    for j in got["jobs"]:
        assert not any(int(j[k]) for k in ("error", "dropped", "busy_writes", "early_writes", "early_go", "rom_past")), j
    return got


@pytest.fixture(scope="module")
def stand(tmp_path_factory):
    """The player takes over at once and stands still: hit by every shot."""
    return run(tmp_path_factory.mktemp("stand") / "run", BUILD / "warden.sfc", [[8, {}], [8, {"select": True}], [680, {}]])


def diag(got):
    return got["rows"][-1]["diag"]


def test_thirty_pictures_a_second_and_one_delay(stand):
    """No slow picture, no late or short window, every window's end on the right side of
    its line - and four display frames from the pad to the screen for every picture."""
    d = diag(stand)
    assert d[3:6] == [0, 0, 0] and d[0] <= 225 and 225 < d[1] < 261 and d[2] < 40, d
    assert len({2 * r["shown"] - r["frame"] for r in stand["rows"][70:]}) == 2
    assert {v["frame"] - stand["lists"][k]["frame"] for k, v in stand["shown"].items() if k > 4} == {4}
    ms = [int(j["clocks"]) / 85866.7 for j in stand["jobs"]]
    print(f"\n{len(ms)} pictures: mean {np.mean(ms):.2f} ms, dearest {max(ms):.2f}")
    assert max(ms) < 22


def test_a_hit_reddens_the_frame_and_never_the_picture(stand):
    """The picture's 224 colours are the same in every picture; the frame's 32 change for
    13 pictures from the hit on, up in steps and down again, to red."""
    pal = np.array([np.frombuffer(stand["shown"][k]["cgram"], "<u2")[:256] for k in sorted(stand["shown"])]).astype(int)
    pal = pal[4:]
    assert (pal[:, 32:] == pal[0, 32:]).all()
    changed = (pal[:, :32] != pal[0, :32]).any(1)
    hits = [k for k in range(1, len(stand["lists"])) if stand["lists"][k]["hits"] > stand["lists"][k - 1]["hits"]]
    assert len(hits) == 5
    want = np.zeros(len(changed) + 4, bool)
    for h in hits:
        want[h:h + HELD] = True
    assert (changed == want[4:]).all()
    red = pal[:, :32] & 31
    green = pal[:, :32] >> 5 & 31
    ratio = (red.sum(1) / np.maximum(green.sum(1), 1))
    h = hits[0] - 4
    assert ratio[h - 1] < ratio[h] < ratio[h + 1] < ratio[h + 2] <= ratio[h + 3] and ratio[h + 3] > 4 * ratio[h - 1]
    assert min(b - a for a, b in zip(hits, hits[1:])) >= 60         # one in two seconds, standing still


def test_the_figures_say_what_the_picture_shows(stand):
    """Health, the warning and the hit's edge against the state the picture was built from,
    out of the map in VRAM. The rows go up in the VBlank after the picture, so they are read
    one picture on."""
    seen = set()
    for k in range(6, len(stand["shown"]) - 1):
        m = np.frombuffer(stand["shown"][k + 1]["hud"], "<u2").reshape(32, 32)[5 + 16:5 + 18]
        s = stand["lists"][k]
        beads, word, lamps, rest = m[1, 2:7], m[0, 12:20], m[1, 12:20], np.r_[m[1, 7:12], m[1, 20:30]]
        assert len(set(beads[:s["hp"]])) <= 1 and len(set(beads[s["hp"]:])) <= 1
        assert s["hp"] in (0, 5) or beads[0] != beads[4]
        lit = None                          # no warning
        if s["shot"] >= 17:
            lit = (52 - s["shot"]) // 4
        elif 20 <= s["cycle"] < 32:
            lit = min(8, (s["cycle"] - 20) - (s["cycle"] - 20) // 4)
        assert len(set(rest)) == 1 and (rest[0] != m[0, 2]) == (s["glow"] > 0), k
        if lit is None:
            assert set(word) == {m[0, 2]} and set(lamps) == {rest[0]}, k      # the scene is clear
        else:
            assert len(set(word)) > 5 and len(set(lamps[:lit])) <= 1 and len(set(lamps[lit:])) <= 1
            assert lit in (0, 8) or lamps[0] != lamps[7], (k, lit)
        seen.add((s["hp"], lit))
    assert {hp for hp, _ in seen} == set(range(6)) and {n for _, n in seen} >= set(range(8)) | {None}


def test_how_little_of_the_picture_is_covered(stand):
    """Pixels of the frame's layer that are not clear, over the picture's 224 x 144: the
    beads alone, and the most there is with a warning up."""
    v = np.frombuffer((BUILD / "ward_gen/warden.bin").read_bytes(), np.uint8)
    n = int(v[0]) | int(v[1]) << 8
    tiles = v[2:2 + n].reshape(-1, 32)
    solid = [int(np.unpackbits(t[0:16:2] | t[1:16:2] | t[16::2] | t[17::2]).sum()) for t in tiles]
    share = []
    for k in range(8, len(stand["shown"])):
        m = np.frombuffer(stand["shown"][k]["hud"], "<u2").reshape(32, 32)[5:23, 2:30] & 1023
        share.append(sum(solid[i - 2 * OWN] for i in m.ravel()) / (224 * 144))
    print(f"\ncovered: {100 * min(share):.2f} % at rest, {100 * max(share):.2f} % at most")
    assert min(share) < 0.01 and max(share) < 0.03


def test_a_late_window_shows_the_same_picture_again(stand, tmp_path):
    """sffx_view's planted late windows (SFV_LATE_SIM), at this height: they are caught,
    and every picture that goes up is whole."""
    twin = tmp_path / "late.sfc"
    text = (SUPERFORGE / "Makefile").read_text()
    assert "SFXW_INC" in text
    r = subprocess.run(["make", "warden", f"BUILD={tmp_path / 'b'}", "CA65=ca65 --cpu 65816 -D SFV_LATE_SIM=1"],
                       cwd=SUPERFORGE, capture_output=True, text=True, env={**os.environ, "WARDEN_PICTURE": "144"})
    assert r.returncode == 0, r.stderr[-1500:]
    (tmp_path / "b/warden.sfc").rename(twin)
    late = run(tmp_path / "run", twin, [[600, {}]])
    good = run(tmp_path / "good", BUILD / "warden.sfc", [[560, {}]])
    n = diag(late)[3]
    assert n >= 5 and late["rows"][-1]["shown"] > 200
    both = sorted(set(late["shown"]) & set(good["shown"]))
    assert len(both) > 200
    for k in both:
        assert late["shown"][k]["tiles"] == good["shown"][k]["tiles"], k
