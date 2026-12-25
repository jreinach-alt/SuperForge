"""warden: the sentry fight in sffx_cockpit's frame, and that feature's upload in one chain
(docs/sffx.md, section 4).

runtime: ~3 min - seven runs of about 10 s of the game in child processes, four builds.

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
OWN, SHARED = 256, 248                      # sffx_view.asm with SFV_COCKPIT: SFV_X_TILES, SFV_Z_TILES
NMI_LINE, TOP = 231, 36                     # sffx_cockpit.asm: SFV_C_NMI; sffx_view.asm: SFV_TOP
STATE = ("hp", "hits", "shot", "cycle", "glow", "shots")
HELD = 13                                   # pictures the frame is red after a hit
RIDE = [[560, {}], [4, {"start": True}], [60, {}]]  # on to the result page


def run(tmp, rom, script, env=None, shoot=()):
    tmp.mkdir(exist_ok=True)
    spec = dict(rom=str(rom), map=str(BUILD / "ward"), out=str(tmp), script=script, keep="all", keep_hud=True,
                split=(OWN, SHARED), shoot=list(shoot))
    code = f"import sys; sys.argv[1:] = [sys.stdin.read()]; import sffx_probe as p; p.FLY += {STATE}; p.main()"
    r = subprocess.run([sys.executable, "-c", code], input=json.dumps(spec), cwd=SUPERFORGE / "tests", text=True,
                       capture_output=True, env=sffx_core.child_env(SFX_LOG=tmp / "jobs.csv", **(env or {})))
    assert r.returncode == 0, r.stderr[-2000:]
    got = pickle.loads((tmp / "run.pickle").read_bytes())
    got["shot"] = tmp / f"picture{shoot[0]}.png" if shoot else None
    got["jobs"] = list(csv.DictReader((tmp / "jobs.csv").open()))
    for j in got["jobs"]:
        assert not any(int(j[k]) for k in ("error", "dropped", "busy_writes", "early_writes", "early_go", "rom_past")), j
    return got


@pytest.fixture(scope="module")
def stand(tmp_path_factory):
    """The player takes over at once and stands still: hit by every shot."""
    return run(tmp_path_factory.mktemp("stand") / "run", BUILD / "warden.sfc", [[8, {}], [8, {"select": True}], [680, {}]], shoot=[40])


def diag(got):
    return [r for r in got["rows"] if "diag" in r][-1]["diag"]


def page(got):
    """The result page's words (hall.inc: HR_*)."""
    return np.frombuffer(got["end"]["rpt"], "<u2")


def test_thirty_pictures_a_second_and_one_delay(stand):
    """No slow picture, no late or short transfer, at worst three lines from the end of the
    black, two from where the NMI is too late - and four display frames from the pad to the
    screen for every picture."""
    d = diag(stand)
    print(f"\nthe chain went on behind the NMI on line {d[0]}, its last write was over on line {d[2]}")
    assert d[14] == 0 and 255 < d[1] <= 261, d
    assert d[3:6] == [0, 0, 0] and 226 <= d[0] <= NMI_LINE - 3 and d[2] <= TOP - 3, d
    assert len({2 * r["shown"] - r["frame"] for r in stand["rows"][70:]}) == 2
    assert {v["frame"] - stand["lists"][k]["frame"] for k, v in stand["shown"].items()
            if k > 4 and abs(k - 40) > 3} == {4}                # (the screenshot of picture 40 costs a frame)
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


def test_the_bar_says_what_the_picture_shows(stand):
    """Health, the warning and hits against the state the picture was built from, out of the
    map in VRAM: the bar is the row under the picture's 18. The rows go up with the next
    chain, so they are read one picture on."""
    seen = set()
    for k in range(6, len(stand["shown"]) - 1):
        m = np.frombuffer(stand["shown"][k + 1]["hud"], "<u2").reshape(32, 32)[5 + 18]
        s = stand["lists"][k]
        beads, word, lamps = m[3:8], m[9:17], m[17:25]
        assert len(set(beads[:s["hp"]])) <= 1 and len(set(beads[s["hp"]:])) <= 1
        assert s["hp"] in (0, 5) or beads[0] != beads[4]
        lit, state = 0, "clear"
        if s["shot"] >= 17:
            lit, state = (52 - s["shot"]) // 4, "dodge"
        elif 20 <= s["cycle"] < 32:
            lit, state = min(8, (s["cycle"] - 20) - (s["cycle"] - 20) // 4), "charge"
        assert len(set(lamps[:lit])) <= 1 and len(set(lamps[lit:])) <= 1, (k, lit, lamps)
        assert lit in (0, 8) or lamps[0] != lamps[7], (k, lit)
        seen.add((s["hp"], lit, state, tuple(word)))
    assert {x[0] for x in seen} == set(range(6)) and {x[1] for x in seen} == set(range(9))
    assert len({x[2:] for x in seen}) == 3                      # one word for each state


def test_the_picture_is_whole_and_the_bar_joins_it(stand):
    """The letterbox opens on the picture's first line and closes behind the bar's last: the
    screen's own pixels, black above and below, and the picture's row and the bar's between."""
    from PIL import Image
    im = np.asarray(Image.open(stand["shot"]).convert("RGB")).astype(int)
    im = im[(len(im) - 224) // 2:][:224]
    lit = np.nonzero(im.max((1, 2)) > 0)[0]
    assert (lit[0], lit[-1]) == (TOP, TOP + 151), (lit[0], lit[-1])
    assert (im[lit[0]:lit[-1] + 1].max((1, 2)) > 0).all()


@pytest.fixture(scope="module")
def ride(tmp_path_factory):
    return run(tmp_path_factory.mktemp("ride") / "run", BUILD / "warden.sfc", RIDE)


def twin(tmp, defines):
    r = subprocess.run(["make", "warden", f"BUILD={tmp / 'b'}", f"CA65=ca65 --cpu 65816 {defines}"], cwd=SUPERFORGE,
                       capture_output=True, text=True, env={**os.environ, "WARDEN_BAR": "8"})
    assert r.returncode == 0, r.stderr[-1500:]
    return tmp / "b/warden.sfc"


@pytest.mark.parametrize("defines,late", [
    ("-D SFV_LATE_SIM=1 -D SFV_SIM_DIRT=1", True),              # part 3 held up for six lines, every 16th picture
    ("-D SFV_SIM_NMI=63", False), ("-D SFV_SIM_IRQ=63", False),     # up to 1.7 lines, another number each frame
    ("-D SFV_SIM_NMI=127 -D SFV_SIM_IRQ=63", True)])                # more than there is room for
def test_a_chain_that_is_held_up(ride, tmp_path, defines, late):
    """Within the margin nothing is late; beyond it the chain gives up and sends the same
    picture again. Either way no picture that goes up differs in a byte, in tiles or colours,
    and the result page, which reads the last one back, finds the one word planted, or none."""
    got = run(tmp_path / "run", twin(tmp_path, defines), RIDE)
    d = diag(got)
    print(f"\n{defines}: NMI line {d[0]}, last line {d[2]}, late {d[3]}, pictures {len(got['shown'])}")
    assert (d[3] > 4) == late and (late or d[3] == 0), d
    assert page(got)[12] == defines.count("DIRT") and page(got)[11] == 0 and page(got)[1] == len(got["shown"])
    both = sorted(set(got["shown"]) & set(ride["shown"]))
    assert len(both) > (20 if late else 260)
    for k in both:
        assert got["shown"][k]["tiles"] == ride["shown"][k]["tiles"], k
        assert got["shown"][k]["cgram"][:512] == ride["shown"][k]["cgram"][:512], k
