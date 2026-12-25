"""ironworks: the game from power-on to its last page, and what must hold whatever the player does.

runtime: ~12 min - a player made of rules finishes it, one who falls first finishes it too, two minutes of random
buttons, every corner of every room, in child processes (tests/iwf_probe.py). THE EMULATOR ONLY.

Read: VRAM, CGRAM and the map of the pictures that are up, the game's own state, the level's grids, and the
emulator's log of every job the chip did.
"""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SUPERFORGE / "vendor"), str(SUPERFORGE / "tools"), str(SUPERFORGE / "tests")]
import mesen_runner  # noqa: E402,F401  (before numpy: its loader note)
import numpy as np  # noqa: E402
import sffx_need  # noqa: E402

CLOCKS = 85866.7                            # the chip's clocks in a millisecond


def probe(tmp, scenario, n=0, **env):
    """A scenario that is expected to go wrong, or is no picture's test: its report alone."""
    out = tmp / f"probe_{scenario}{n}.json"
    r = subprocess.run([sys.executable, "tests/iwf_probe.py", scenario, str(out), str(n)], cwd=SUPERFORGE, text=True, capture_output=True,
                       env=sffx_need.child_env(**env))
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(out.read_text())


def play(tmp, scenario, n=0, **env):
    out = tmp / f"{scenario}{n}.json"
    log = tmp / f"{scenario}{n}.csv"
    r = subprocess.run([sys.executable, "tests/iwf_probe.py", scenario, str(out), str(n)], cwd=SUPERFORGE, text=True, capture_output=True,
                       env=sffx_need.child_env(SFX_LOG=log, **env))
    assert r.returncode == 0, r.stderr[-3000:]
    got = json.loads(out.read_text())
    jobs = list(csv.DictReader(log.open()))
    got["ms"] = [int(j["clocks"]) / CLOCKS for j in jobs]
    got["active"] = max(int(j["peak_active"]) for j in jobs)
    got["dropped"] = sum(int(j["dropped"]) for j in jobs)
    print(f"\n{scenario} {n}: {got['frames'] / 60:.0f} s, {len(jobs)} pictures, mean {np.mean(got['ms']):.1f} ms, dearest {max(got['ms']):.1f}; "
          f"busiest line {got['active']} triangles, {got['dropped']} lost; slow {got['slow']}, late {got['late']}; upload lines {got['nmi_line']} "
          f"and {got['top_line']}; 65816 lines, steps and list at most {got['took'][1]} and {got['took'][3]}")
    # what holds in every one of them
    assert got["faults"] == [], got["faults"]
    assert not any(int(j[k]) for j in jobs for k in ("busy_writes", "early_writes", "early_go", "rom_past", "broken")), "a rule of the chip broken"
    assert all(int(j["error"]) in (0, 3, 4, 5) for j in jobs)
    assert got["late"] == 0 and got["short"] == 0 and 226 <= got["nmi_line"] < 233 and got["top_line"] < 36, got
    assert got["slow"] < 0.03 * len(jobs) + 20                  # (the loading of a zone holds a few)
    assert got["dropped"] < 0.005 * sum(int(j["kept"]) for j in jobs)
    return got


@pytest.fixture(scope="module")
def tmp(tmp_path_factory):
    return tmp_path_factory.mktemp("iwf")


def test_it_can_be_finished_on_the_pad_alone(tmp):
    got = play(tmp, "finish")
    assert got["done"] and got["page"] and got["title"]
    # the report page: no problem, no gate missed, and the last picture in video memory is the chip's, word for word
    assert got["scene"] == 1 and got["page_tiles"] > 20 and got["report"][0] == 0 and got["report"][10] == 0, got["report"]


def test_who_falls_starts_again_and_can_still_finish(tmp):
    got = play(tmp, "clumsy")
    assert got["fell"] == 1
    assert got["again"][:2] == [2, 100] and got["again"][2:5] == [208, 0, 256], "not back at the zone's beginning"
    assert got["done"]


@pytest.mark.parametrize("n", range(int(os.environ.get("IWF_HANDS", "2"))))
def test_random_hands_break_nothing(tmp, n):
    """IWF_HANDS=5 makes it ten minutes, over both zones."""
    play(tmp, "hands", n)


def test_a_crowd_does_not_slow_it_down(tmp):
    """One who runs through and pulls everything along: seven machines are up at most."""
    got = play(tmp, "runner")
    print(got["awake"], "awake at most;", got["pictures_in_a_crowd"], "pictures with six or more,", got["longer_than_two_frames"], "of them held up")
    assert got["done"] and 5 <= got["awake"] <= 7
    assert got["longer_than_two_frames"] <= 0.05 * got["pictures_in_a_crowd"] + 2


def test_no_corner_lets_anybody_out(tmp):
    assert play(tmp, "corners")["corners"] == 120


def test_the_same_speed_on_every_console(tmp):
    """600 display frames are 10 s of an NTSC console and 12 of a PAL one: 300 and 360 steps of 1/30 s."""
    ntsc = play(tmp, "clock", 0, SF_REGION="ntsc")
    assert abs(ntsc["steps"] - 300) <= 1 and ntsc["rate"] == 30 and ntsc["slow_here"] == 0
    pal = play(tmp, "clock", 1, SF_REGION="pal")
    assert abs(pal["steps"] - 360) <= 2 and pal["rate"] == 25 and pal["slow_here"] == 0


def test_songs_load_whatever_interrupts_the_loader(tmp):
    """The driver's loader runs with a direct page of its own. The twins call it on every line of the screen in turn;
    interrupts that find D moved are counted, and what arrived in the sound processor's RAM is compared with the export. With the band interrupt's fix taken out again it has to go wrong, or this
    test looks at nothing."""
    r = subprocess.run(["make", "ironworks_twins"], cwd=SUPERFORGE, text=True, capture_output=True)
    assert r.returncode == 0, r.stderr[-2000:]
    got = probe(tmp, "loads", 8, IWF_ROM=SUPERFORGE / "build/ironworks_sim.sfc")
    print(f"\n{got['loads']} songs loaded, {got['caught']} interrupts inside the loader, the longest load {got['longest']} display frames")
    assert got["stuck"] == 0 and got["loads"] == 41 and got["caught"] > 200, got
    assert not any(any(w) for w in got["wrong_bytes"]), "bytes of a song or of the instruments arrived wrong"
    old = probe(tmp, "loads", 9, IWF_ROM=SUPERFORGE / "build/ironworks_simold.sfc")
    assert old["caught"] > 200 and (old["stuck"] or any(any(w) for w in old["wrong_bytes"])), old


def test_a_shot_goes_where_the_mark_points(tmp):
    """The spark of a shot at a wall lies on the aiming mark at every distance: on real screenshots."""
    for what, got in play(tmp, "aim")["aim"].items():
        print(what, got)
        assert got["mark"] == [112, 80], "the mark is not where the ray goes: 8 pixels under the level of the eye"
        assert all(got["spark"]), f"{what}: no spark to be seen"
        assert all(abs(x) <= 4 and abs(y) <= 4 for x, y in got["spark"]), (what, got)      # (it scatters by a pixel or two)


def test_nobody_sees_into_a_weapon():
    """Both weapons in every pose, wherever kick, sway and the change put them, and turned 12 degrees more each way; the
    things to pick up from all round. No pixel may show a side that looks away, and none come so near that the chip's
    near plane takes its back off (it did, at every shot of the breaker)."""
    import iwf_solid
    for gun in ("tacker", "breaker"):
        assert iwf_solid.nearest(gun) > iwf_solid.NEAR + 1
        holes = iwf_solid.survey(gun)
        assert all(n == 0 for n, *_ in holes.values()), (gun, holes)
    assert all(n == 0 for n, *_ in iwf_solid.things().values())


def test_what_is_played_is_seen(tmp):
    got = play(tmp, "sights")
    assert got["shots"] >= 1 and got["shot"] > 600, "a shot does not show"
    assert got["machine"] > 400, "a machine does not show"
    assert len(set(got["figures"].values())) == 6, "the bar's health does not follow"
    assert got["red"] > 20 and "picture_changed" not in got, "a hit reddens the frame's colours and no other"


def test_nobody_can_stand_outside_the_rooms():
    """The walk grid: every place a body can be lies in a room or a passage, two cells and more from the
    grid's edge, and the rock between two rooms is thicker than the longest step."""
    import iwf_level
    for zone in (iwf_level.foundry(), iwf_level.crucible()):
        _ray, walk = zone.world.grids({})
        stands = np.frombuffer(walk, np.uint8).reshape(256, 256) > 0
        assert not (stands & (zone.world.room == 255)).any()
        assert not stands[:3].any() and not stands[-3:].any() and not stands[:, :3].any() and not stands[:, -3:].any()
        for line in list(stands) + list(stands.T):
            edges = np.flatnonzero(np.diff(line.astype(int)))
            gaps = [b - a for a, b in zip(edges[1::2], edges[2::2])]
            assert all(g * 8 >= 24 for g in gaps), "a wall thinner than a running step"
