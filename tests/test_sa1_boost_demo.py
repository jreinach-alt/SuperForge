"""sa1_boost_demo — the whole per-frame update on the SA-1 (docs/notes/sa1_boost.md),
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
  * I-RAM / WRAM   the update loop's own spark index at each park point: how
                   far each build gets through an update in the same time
  * I-RAM          the SA-1's boot record (boosted build)
  * VRAM           the HUD's diagnostic rows, read back from the tilemap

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
FAULT_PROBE = SUPERFORGE / "tests" / "sbd_fault_probe.py"
LBL = SUPERFORGE / "build" / "sa1_boost_demo.lbl"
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
    print("\nsa1_boost_demo — Boost against the plain cart (same game code, "
          "generic multiply; not a hand-tuned S-CPU)")
    for r in REGIONS:
        p, b = out[("plain", r)], out[("boost", r)]
        pm = p["rate"]["max"]["per_frame"]
        bm = b["rate"]["max"]["per_frame"]
        pf, bf = p["progress"]["first_median"], b["progress"]["first_median"]
        print(f"  {r}: update time {pf / bf:.3f}x of plain (sparks done "
              f"kick->park: plain {pf}, boost {bf})  | most at full rate: "
              f"plain {p['sweep']['best']}  boost {b['sweep']['best']}  "
              f"ratio {b['sweep']['best'] / p['sweep']['best']:.2f}x  | at "
              f"n=128: plain {p['rate']['max']['per_s']:.1f} fps, boost "
              f"{b['rate']['max']['per_s']:.1f} fps ({pm / bm:.3f}x, whole "
              f"frames)")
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
def test_state_and_oam_match_reference_at_the_cap(runs, build, region):
    """At SBD_MAX every update spans several frames (Boost 2, plain 4-5),
    so publishing waits on a running update: BW-RAM / WRAM after the span
    equals the reference, and every frame's OAM is a whole reference image,
    in order, never an older one."""
    ref = runs[(build, region)]["ref_max"]
    assert ref["n"] == SBD_MAX
    assert ref["arrays_ok"], ref["first_bad"]
    assert ref["n_after"] == ref["n"] and ref["moved"] == ref["n"]
    assert ref["oam_unmatched"] == 0 and ref["oam_lead"] <= 1
    assert ref["oam_backsteps"] == [], ref["oam_first_back"]
    assert ref["oam_k_monotonic"]
    # 240 frames: >= 100 updates at Boost's 2 frames each, >= 35 at plain's
    assert ref["updates"] >= (100 if build == "boost" else 35), ref["updates"]
    assert ref["oam_k_last"] - ref["oam_k_first"] >= ref["updates"] - 3


@pytest.mark.parametrize("build,region", CASES)
def test_every_spark_is_its_own_dot_at_the_cap(runs, build, region):
    """Each spark's target offset is different (x offset 37 i & 127, 37
    odd), so at 128 the OAM holds ~128 distinct positions, not the ~64 the
    earlier 38 i offset left (sparks i and i + 64 shared a target)."""
    ref = runs[(build, region)]["ref_max"]
    assert ref["dots"] >= 120, ref["dots"]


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
def test_boost_update_time_and_counts_against_plain(runs, region):
    """The comparison the docs lead with: update TIME. Both builds start an
    update right after the NMI and are read at the same park scanline, so
    the sparks each has finished by then (the update loop's own index, read
    off I-RAM / WRAM) compare the time per spark. Plain multiplies on the
    PPU's signed multiplier through the generic bst_mul_q8, Boost on the
    SA-1's. The plain build is the same game code, not hand-specialised (a
    constant-k version could be ~2x faster), so the ratio is this demo's."""
    p = runs[("plain", region)]
    b = runs[("boost", region)]
    pp, bp = p["progress"], b["progress"]
    assert len(pp["first"]) >= 10 and len(bp["first"]) >= 30
    # stable: every sample within 2 sparks of the median
    for g in (pp, bp):
        assert max(g["first"]) - min(g["first"]) <= 2, g["first"]
    # plain's own per-frame rate agrees with its first-park figure
    assert abs(pp["per_frame_median"] - pp["first_median"]) <= 4, pp
    assert pp["first_median"] / bp["first_median"] <= 1 / 3
    # counts at full rate: measured, ratio >= 3x on this workload
    assert b["sweep"]["best"] >= 3 * p["sweep"]["best"]
    assert b["rate"]["max"]["n"] == p["rate"]["max"]["n"] == SBD_MAX
    # the frame rate a player sees at the cap: whole frames per update
    # (NTSC plain 5 / Boost 2, PAL plain 4 / Boost 2), so this is the update
    # time rounded up to frames on both sides — at least twice the rate
    assert p["rate"]["max"]["per_frame"] / b["rate"]["max"]["per_frame"] \
        <= 0.5 + 1e-3


@pytest.mark.parametrize("region", REGIONS)
def test_hud_shows_a_clean_diagnostic_record(runs, region):
    """Boosted build, after the whole run: the HUD rows read back from the
    BG3 tilemap show FLAG / REF / SKIP / STOP all zero, and WAIT equal to the
    sa1 record's poll count for the boot job."""
    h = runs[("boost", region)]["hud"]
    d = bytes.fromhex(h["diag"])
    flags, wait, busy = (int.from_bytes(d[i:i + 2], "little")
                         for i in (0, 4, 10))
    assert (flags, busy, h["skip"], h["stop"]) == (0, 0, 0, 0), h
    assert h["row4"][2:] == f"FLAG 0000  WAIT {wait:04X}  REF 0000", h
    assert h["row5"][2:22] == "SKIP 0000  STOP 0000", h


# --- failure: a refused or timed-out update is never published ---------------

def _fault(fault: str, region: str, warm: int = 300, after: int = 150) -> dict:
    for f in ("build/sa1_boost_demo.sfc", "build/sa1_boost_demo.lbl"):
        if not (SUPERFORGE / f).exists():
            pytest.fail(f"{f} is not built — run `make sa1_boost_demo`")
    SHOTS.mkdir(parents=True, exist_ok=True)
    spec = dict(rom="build/sa1_boost_demo.sfc", lbl="build/sa1_boost_demo.lbl",
                map="build/sbd/symbol_map.json", fault=fault, warm=warm,
                after=after,
                shot=str(SHOTS / f"sa1_boost_demo_fault_{fault}_{region}.png"))
    r = subprocess.run(
        [sys.executable, str(FAULT_PROBE), json.dumps(spec)],
        capture_output=True, text=True, cwd=str(SUPERFORGE), timeout=600,
        env=dict(os.environ, SF_REGION=region))
    line = next((x for x in r.stdout.splitlines()
                 if x.startswith("SFSBDF ")), None)
    if line is None:
        pytest.fail(f"{fault}/{region} fault probe failed:\n{r.stdout}\n"
                    f"{r.stderr}")
    return json.loads(line[len("SFSBDF "):])


# fault -> (BST_STOP, sa1 FLAG, sa1 refusals) the run must end with
FAULTS = {"refuse": (0x0008, 0x0008, 1),     # sa1_call refused the kick
          "hang": (0x0004, 0x0000, 0)}       # the update passed BST_TIMEOUT


@pytest.mark.parametrize("region", REGIONS)
@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_a_failed_update_is_never_published(fault, region):
    """F1: patch the running ROM so the SA-1 refuses the next update (the
    refusal tail of sa1_call) or never finishes it (`bra *` at the update's
    entry). After ~300 healthy updates the screen must keep the last update
    that FINISHED — the final OAM is the reference image of the spark state
    read from BW-RAM, and it stops changing within the updates already in
    flight — and the HUD, read back from VRAM, must show the cause."""
    o = _fault(fault, region)
    stop, flag, ref = FAULTS[fault]
    d = bytes.fromhex(o["diag"])
    dflag, dbusy = (int.from_bytes(d[i:i + 2], "little") for i in (0, 10))
    assert o["before"]["stop"] == 0 and o["before"]["upd"] >= 200, o
    assert o["oam_is_state"], o               # nothing stale on screen
    assert o["oam_changes"] <= 2, o           # front + one finished update
    assert o["upd_after"] - o["before"]["upd"] <= 1, o   # nothing ran after
    assert (o["stop"], o["skip"], dflag, dbusy) == (stop, 1, flag, ref), o
    if fault == "refuse":
        assert o["busy"] == 0, o              # BUSY only after a C-clear call
    assert o["row4"][2:7] == "FLAG " and int(o["row4"][7:11], 16) == flag, o
    assert int(o["row4"][28:32], 16) == ref, o
    assert o["row5"][2:22] == f"SKIP 0001  STOP {stop:04X}", o


# fault -> (BST_STOP, sa1 FLAG, WAIT as the HUD shows it) for the faults that
# stop boost before it ever publishes: patched before the first frame
EARLY_FAULTS = {"boot": (0x0001, 0x0001, 0x0000),    # sa1_boot timed out
                "init": (0x0002, 0x0002, 0xFFFF)}    # sa1_wait timed out


@pytest.mark.parametrize("region", REGIONS)
@pytest.mark.parametrize("fault", sorted(EARLY_FAULTS))
def test_a_boost_that_never_starts_publishes_nothing(fault, region):
    """F1 a/b: the SA-1's reset handler (boot) or the update's one-time init
    job (init) is patched to `bra *` before the first frame. boost_init /
    boost_run must pass the sa1 carry up: boost stops with its cause, counts
    one skip, publishes nothing (every OAM entry still parked, the front
    image never flipped), the S-CPU main loop keeps running, and the HUD
    rows read back from VRAM name the cause."""
    o = _fault(fault, region, warm=0, after=240)
    stop, flag, wait = EARLY_FAULTS[fault]
    d = bytes.fromhex(o["diag"])
    dflag, dref = (int.from_bytes(d[i:i + 2], "little") for i in (0, 10))
    assert (o["stop"], o["skip"], o["busy"], o["front"]) == (stop, 1, 0, 0), o
    assert o["parked"], o                     # nothing drawn, nothing shown
    # (OAM's first frames legitimately change: the boot clear parks it)
    assert (dflag, dref) == (flag, 0), o
    assert o["frames"][1] - o["frames"][0] >= 100, o   # main loop still runs
    assert o["row4"][2:] == f"FLAG {flag:04X}  WAIT {wait:04X}  REF 0000", o
    assert o["row5"][2:22] == f"SKIP 0001  STOP {stop:04X}", o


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


def test_sa1_cart_with_boost_off_is_refused(tmp_path):
    """F6: an SA-1 cart with the update on the S-CPU is a build nothing
    tests (slow ROM beside an idle SA-1); the plain cart is the S-CPU build."""
    r, _ = _alloc(tmp_path, "--boost", "off")
    assert r.returncode != 0
    msg = r.stderr + r.stdout
    assert "BOOST" in msg and "--board plain" in msg, msg


def test_a_pinned_boost_claim_is_refused(tmp_path):
    """F9: a boost claim cannot carry `at` — on a boosted build it moves to
    the SA-1's memories, where a pinned S-CPU address means nothing."""
    sys.path.insert(0, str(SUPERFORGE / "allocator"))
    import schemas
    sub = schemas.load_substrate(SUPERFORGE / "allocator" / "substrate.toml")
    for cls in ("dp", "wram"):
        f = tmp_path / cls / f"pinned_{cls}" / "feature.toml"
        f.parent.mkdir(parents=True)
        f.write_text(f'name = "pinned_{cls}"\nrole = "feature"\n\n'
                     f'[[claims.{cls}]]\nname = "x"\nbytes = 2\n'
                     'boost = true\nat = 64\n')
        with pytest.raises(schemas.SchemaError, match="cannot be pinned"):
            schemas.load_feature(f, sub)
        # the same claim unpinned loads
        f.write_text(f.read_text().replace("at = 64\n", ""))
        assert schemas.load_feature(f, sub).name == f"pinned_{cls}"
