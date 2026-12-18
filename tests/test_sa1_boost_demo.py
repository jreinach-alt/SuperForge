"""sa1_boost_demo — the whole per-frame update on the SA-1 (docs/sa1_boost.md),
verified from emulator state on BOTH console regions and BOTH builds.

One game, two builds from the same source:
  * build/sa1_boost_demo.sfc        SA-1 cart, `boost = true`: the update runs
                                    on the SA-1 out of I-RAM + BW-RAM
  * build/sa1_boost_demo_plain.sfc  the same game, `--board plain`: a LoROM
                                    cart, the update runs on the S-CPU at
                                    3.58 MHz (FastROM) out of DP + WRAM

Every assertion reads an output region:
  * BW-RAM / WRAM  the objects' positions and velocities, compared EXACTLY
                   with tools/sbd_reference.py stepped over the same updates
  * OAM            every frame's sprite table, compared EXACTLY with the
                   reference's image for some update (in order)
  * OAM again      frame rate = OAM changes per REAL second (master clock) —
                   never a game counter
  * I-RAM          the SA-1's boot record (boosted build)

The probe runs as one subprocess per (build, region) (tests/sbd_probe.py).

BUILD FIRST: `make sa1_boost_demo` (AGENTS.md).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
PROBE = SUPERFORGE / "tests" / "sbd_probe.py"
BUILDS = {
    "plain": dict(rom="build/sa1_boost_demo_plain.sfc",
                  map="build/sbd_plain/symbol_map.json"),
    "boost": dict(rom="build/sa1_boost_demo.sfc",
                  map="build/sbd/symbol_map.json"),
}
REGIONS = ("ntsc", "pal")
FULL = {"ntsc": 60.0988, "pal": 50.0070}     # frames per real second
SBD_MAX = 128
SHOTS = Path(os.environ.get("SBD_SHOTS", "/tmp/e2e_screenshots"))


def _probe(build: str, region: str) -> dict:
    spec = dict(BUILDS[build], window_s=3.0,
                shot=str(SHOTS / f"sa1_boost_demo_{build}_{region}.png"))
    if not (SUPERFORGE / spec["rom"]).exists():
        pytest.fail(f"{spec['rom']} is not built — run `make sa1_boost_demo`")
    SHOTS.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(
        [sys.executable, str(PROBE), json.dumps(spec)],
        capture_output=True, text=True, cwd=str(SUPERFORGE), timeout=1500,
        env=dict(os.environ, SF_REGION=region))
    line = next((x for x in r.stdout.splitlines() if x.startswith("SFSBD ")),
                None)
    if line is None:
        pytest.fail(f"{build}/{region} probe failed:\n{r.stdout}\n{r.stderr}")
    return json.loads(line[len("SFSBD "):])


@pytest.fixture(scope="module")
def runs():
    out = {(b, r): _probe(b, r) for r in REGIONS for b in BUILDS}
    print("\nsa1_boost_demo — largest object count at full frame rate")
    for r in REGIONS:
        p, b = out[("plain", r)], out[("boost", r)]
        pm = p["rate"]["max"]["per_frame"]
        bm = b["rate"]["max"]["per_frame"]
        print(f"  {r}: plain {p['sweep']['best']}  boost "
              f"{b['sweep']['best']}  ratio "
              f"{b['sweep']['best'] / p['sweep']['best']:.2f}x  | at n=128: "
              f"plain {p['rate']['max']['per_s']:.1f} fps, boost "
              f"{b['rate']['max']['per_s']:.1f} fps, update time "
              f"{pm / bm:.3f}x of plain")
    return out


def _case(build, region):
    return pytest.param(build, region, id=f"{build}-{region}")


CASES = [_case(b, r) for r in REGIONS for b in BUILDS]


@pytest.mark.parametrize("build,region", CASES)
def test_sweep_finds_a_count(runs, build, region):
    run = runs[(build, region)]
    assert run["boost"] == (build == "boost")
    s = run["sweep"]
    assert s["done"] == 1 and 1 <= s["best"] <= SBD_MAX and s["n"] == s["best"]


@pytest.mark.parametrize("region", REGIONS)
def test_sa1_booted(runs, region):
    sig = bytes.fromhex(runs[("boost", region)]["sig"])
    assert sig[7] == 0xA5, sig.hex()


@pytest.mark.parametrize("build,region", CASES)
def test_state_matches_reference(runs, build, region):
    """BW-RAM (boost) / WRAM (plain) after ~150 updates equals the Python
    reference stepped over the same updates, every word of every object."""
    ref = runs[(build, region)]["ref"]
    assert ref["arrays_ok"], ref["first_bad"]
    assert ref["n_after"] == ref["n"] and ref["updates"] >= 100
    assert ref["moved"] == ref["n"]          # every object actually moved


@pytest.mark.parametrize("build,region", CASES)
def test_oam_matches_reference_every_frame(runs, build, region):
    ref = runs[(build, region)]["ref"]
    assert ref["oam_unmatched"] == 0
    assert ref["oam_lead"] <= 1              # the image before the snapshot
    assert ref["oam_backsteps"] == [], ref["oam_first_back"]  # never older
    assert ref["oam_k_last"] - ref["oam_k_first"] >= 100


@pytest.mark.parametrize("build,region", CASES)
def test_best_holds_full_rate_and_best_plus_1_does_not(runs, build, region):
    """The count the game shows is the edge, measured from OAM in real
    seconds: at best, a new image every frame; just above it, fewer."""
    run = runs[(build, region)]
    best = run["rate"]["best"]
    assert best["n"] == run["sweep"]["best"]
    assert best["per_frame"] == 1.0
    assert abs(best["per_s"] - FULL[region]) < 0.2
    if run["sweep"]["best"] < SBD_MAX:
        # the edge measured off OAM is within one count of the game's: best
        # + 1 drops frames, or (a count that misses only at some phases of
        # the 128-update attractor cycle, which a 3 s window can skip) best
        # + 2 does
        p1 = run["rate"]["best_plus_1"]
        assert p1["n"] == best["n"] + 1
        if p1["per_frame"] == 1.0:
            p2 = run["rate"]["best_plus_2"]
            assert p2["n"] == best["n"] + 2 and p2["per_frame"] < 1.0


@pytest.mark.parametrize("region", REGIONS)
def test_boost_at_least_3x_plain(runs, region):
    p = runs[("plain", region)]
    b = runs[("boost", region)]
    assert b["sweep"]["best"] >= 3 * p["sweep"]["best"]
    assert b["rate"]["max"]["n"] == p["rate"]["max"]["n"] == SBD_MAX
    # the update's time at the cap, from OAM changes per frame. Both builds
    # run at whole frames per update there (plain ~6-7, Boost 2), so this
    # ratio moves in steps; the throughput claim is the counts' ratio above
    assert p["rate"]["max"]["per_frame"] / b["rate"]["max"]["per_frame"] \
        <= 0.4


# --- the allocator: one game, two placements ---------------------------------

def _alloc(tmp_path, *extra):
    out = tmp_path / "map"
    r = subprocess.run(
        [sys.executable, "allocator/allocate.py", "--game",
         "game/sa1_boost_demo", "--features-dir", "engine/features",
         "--out", str(out), *extra],
        capture_output=True, text=True, cwd=str(SUPERFORGE), timeout=120)
    return r, out


def _syms(out):
    j = json.loads((out / "symbol_map.json").read_text())
    pool = list(j["globals"]) + [p for s in j["scenes"].values()
                                 for p in s["placements"]]
    return {p["sym"]: p for p in pool}, \
        (out / "engine_state_globals.inc").read_text()


def test_boost_places_update_state_on_the_cart(tmp_path):
    r, out = _alloc(tmp_path)
    assert r.returncode == 0, r.stderr
    sym, inc = _syms(out)
    assert sym["US_PX"]["class"] == "bws"           # BW-RAM block
    assert sym["US_N"]["class"] == "bpage"          # the I-RAM page
    assert sym["ES_BST_DT"]["class"] == "bpage"     # a boost dp claim
    assert sym["ES_BST_OAM"]["class"] == "bws"      # the OAM images
    assert sym["ES_BST_CTL"]["class"] == "dp"       # S-CPU-only state stays
    assert sym["ES_I_BOOST_PAGE"]["class"] == "iram"
    assert sym["ES_I_BOOST_PAGE"]["start"] % 256 == 0
    assert "SF_BOOST = 1" in inc.replace("  ", " ")


def test_plain_board_places_the_same_state_in_wram(tmp_path):
    r, out = _alloc(tmp_path, "--board", "plain")
    assert r.returncode == 0, r.stderr
    sym, inc = _syms(out)
    assert sym["US_PX"]["class"] == "wram"
    assert sym["US_N"]["class"] == "dp"
    assert sym["ES_BST_DT"]["class"] == "dp"
    assert "ES_I_BOOST_PAGE" not in sym
    assert "SF_BOOST = 0" in inc.replace("  ", " ")


def test_boost_without_sa1_cart_is_refused(tmp_path):
    r, _ = _alloc(tmp_path, "--board", "plain", "--boost", "on")
    assert r.returncode != 0
    assert "sa1" in (r.stderr + r.stdout).lower()
