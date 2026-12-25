"""sffx_hall: the nave flown live on the SuperForge FX chip, against the reference.

runtime: ~5 min - a dozen emulator runs in child processes, then the Python
reference model draws about 20 pictures again (2 s each on an idle machine).

docs/sffx.md. THE CHIP EXISTS ONLY IN AN EMULATOR: the runs need the chip-enabled
core (vendor/sffx_core.py) and the pictures the chip's reference model
(SF_SFFX_REF, a checkout of its repository). Either missing is a failure that
says so, not a skip.

What the assertions read: every display list as the 65816 left it in cart RAM,
against the same arithmetic in tools/gen_sffx_hall.py; VRAM and CGRAM on the
display frame a picture went up, against what the reference model draws from
those bytes; the two tilemaps for what the player reads; screenshots.
"""
import csv
import importlib
import json
import os
import pickle
import re
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(SUPERFORGE / "tools"), str(SUPERFORGE / "vendor"), str(SUPERFORGE / "tests")]
import mesen_runner  # noqa: E402,F401  (before numpy: its loader note. The suite's own core)
import gen_sffx_hall as gen  # noqa: E402
import sffx_core  # noqa: E402
import sffx_probe  # noqa: E402  (its symbols(); its core is only bound in the child)
from sffx import dl  # noqa: E402

BUILD = SUPERFORGE / "build"
ROM, LATE, MAP = BUILD / "sffx_hall.sfc", BUILD / "sffx_hall_late.sfc", BUILD / "sfxh"
WAIT, NOWAIT = BUILD / "sffx_hall_wait.sfc", BUILD / "sffx_hall_nowait.sfc"

# a flight through everything the pad does, both ways: 16 s
TOUR = [[70, {}], [50, {"up": True}], [40, {"up": True, "right": True}], [40, {"right": True, "x": True}],
        [60, {"up": True, "l": True}], [50, {"left": True, "a": True}], [60, {"down": True, "r": True}],
        [50, {"y": True, "b": True}], [90, {"up": True, "left": True}], [60, {"r": True, "a": True}],
        [40, {"right": True, "left": True, "x": True, "b": True}], [120, {"up": True}], [70, {"left": True}],
        [60, {"down": True}], [100, {}]]
KEEP = [0, 1, 2, 47, 60, 95, 130, 171, 210, 260, 301, 350, 400, 450]
SHOOT = [60, 171, 350]
STEADY = 40                             # display frames: fade-in and the first pictures


def reference():
    at = os.environ.get("SF_SFFX_REF", "").strip()
    if not at or not (Path(at) / "ref/chip.py").is_file():
        pytest.fail("SF_SFFX_REF must name a checkout of the chip's repository (it holds ref/chip.py): "
                    "the pictures are compared with that reference model")
    sys.path.insert(0, at)
    # not a package anybody can install, so not one for tools/python_deps.txt: it
    # is loaded from the checkout just named, and absent it fails above, in words
    return importlib.import_module("ref.chip")


def fly(tmp, name, rom=ROM, env=None, error="0", planted=False, **spec):
    """error: what every job has to end with. planted: the ROM breaks the wait after
    ABORT and errors on purpose, so early writes are the caller's to look at."""
    out = tmp / name
    out.mkdir()                         # new, so its job log is too: the core appends
    log = out / "jobs.csv"
    r = subprocess.run([sys.executable, str(SUPERFORGE / "tests/sffx_probe.py"),
                        json.dumps(dict(rom=str(rom), map=str(MAP), out=str(out), **{"keep": [], **spec}))],
                       env=sffx_core.child_env(SFX_LOG=log, **(env or {})), capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-4000:]
    run = dict(pickle.loads((out / "run.pickle").read_bytes()), out=out,
               jobs=list(csv.DictReader(log.open())) if log.exists() else [])
    # A line a job, and one for every wait (after ABORT, or an error) that was cut
    # short: those have early writes. In every run of this module not one byte of
    # cart RAM is written by the console, CPU or DMA, while a job runs or in a wait,
    # and no job is started in one.
    late = lambda j: j["early_writes"] != "0" or j["early_go"] != "0"
    run["early"] = [j for j in run["jobs"] if late(j)]
    if not planted:
        assert run["early"] == []
    run["jobs"] = [j for j in run["jobs"] if not late(j)]
    for j in run["jobs"] + run["early"]:
        assert j["busy_writes"] == "0", j
    for j in run["jobs"]:
        assert (j["error"], j["dropped"], j["rom_past"]) == (error, "0", "0"), j
    return run


@pytest.fixture(scope="module")
def world():
    return gen.World()


@pytest.fixture(scope="module")
def tour(tmp_path_factory):
    return fly(tmp_path_factory.mktemp("sffx"), "tour", script=TOUR, keep=KEEP, shoot=SHOOT)


@pytest.fixture(scope="module")
def late(tmp_path_factory):
    return fly(tmp_path_factory.mktemp("sffx"), "late", LATE,
               script=[[230, {"up": True}], [2, {"start": True}], [90, {}]], keep=[15, 16, 31, 32, 47, 48])


def compare_lists(run, world):
    sym, f = sffx_probe.symbols(MAP), gen.Fly()
    for n, got in enumerate(run["lists"]):
        f.step(got["pad"])
        state = {k: gen.s16(got[k]) for k in ("pitch", "x", "y", "vturn", "vlook", "vfwd", "vside", "vrise")}
        state.update(yaw=got["yaw"], z=got["zl"] | got["zh"] << 16)
        assert state == f.state(), f"picture {n}: the camera"
        if got["area"] is None:         # built, not yet started when the run ended
            assert n >= len(run["lists"]) - 1
            continue
        c, m = gen.picture_list(world.at, f, n, sym["ES_X_SFX_LIST_OFS"]).close()
        assert got["area"][:len(c)] == c, f"picture {n}: commands"
        assert got["area"][dl.MTX_AT:dl.MTX_AT + len(m)] == m, f"picture {n}: matrices"


def compare_pictures(run, world):
    chip, sym = reference(), sffx_probe.symbols(MAP)
    c, at = chip.Chip(world.img.rom()), sym["ES_X_SFX_LIST_OFS"]
    peak, run["reference"] = 0, {}
    for n in sorted({0, *run["shown"]}):        # list 0 loads what the chip keeps
        c.ram[at:at + dl.AREA] = run["lists"][n]["area"]
        job = c.run(dl.RAM | at)
        assert job.error == 0 and job.perf["dropped"] == 0
        peak = max(peak, job.perf["kept"])
        if n in run["shown"]:
            store, seen = 0x8000 + 0x8000 * (n & 1), run["shown"][n]
            run["reference"][n] = chip.picture(c.ram, store, 224, 144)
            assert seen["tiles"] == bytes(c.ram[store:store + 32256]), f"picture {n}: VRAM"
            assert seen["cgram"] == bytes(c.ram[store + 32256:store + 32768]), f"picture {n}: CGRAM"
    return peak


def words(raw, first):
    """A 32 x 32 tilemap as 32 strings; first: the tile number of a space."""
    cells = [int.from_bytes(raw[i:i + 2], "little") & 0x3FF for i in range(0, 2048, 2)]
    return ["".join(chr(c - first + 32) if 0 <= c - first < 64 else " " for c in cells[r:r + 32]) for r in range(0, 1024, 32)]


def status(run):
    return "\n".join(r.strip() for r in words(run["end"]["text"], 0) if r.strip())


# ---- the flight ------------------------------------------------------------------------


def test_lists_are_the_builders_byte_for_byte(tour, world):
    assert len(tour["lists"]) > 440
    pads = {l["pad"] for l in tour["lists"]}
    assert len(pads) >= len(TOUR) - 2, "the script's pads did not all reach the camera"
    z = [l["zl"] | l["zh"] << 16 for l in tour["lists"]]
    assert max(z) - z[0] > 100 << 8 and any(b < a for a, b in zip(z, z[1:])), "it flew one way only"
    compare_lists(tour, world)


def test_pictures_are_the_references(tour, world):
    assert sorted(tour["shown"]) == KEEP
    assert len({s["tiles"] for s in tour["shown"].values()}) == len(KEEP)
    limits = sffx_probe.symbols(MAP)
    assert compare_pictures(tour, world) <= limits["SF_SFFX_MAX_TRIANGLES"]


def test_thirty_a_second_and_never_late(tour):
    rows = tour["rows"]
    steady = rows[STEADY:]
    pace = {2 * r["shown"] - r["frame"] for r in steady}
    assert max(pace) - min(pace) == 1, "a picture every second display frame, whole flight"
    end = rows[-1]["diag"]
    late, fails, slow, worst = end[3], end[4], end[5], end[7]
    assert (late, fails, slow, rows[-1]["prob"]) == (0, 0, 0, 0)
    assert end[0] < 225 and 225 <= end[1] <= 261 and end[2] <= 40, f"windows ended on {end[:3]}"
    ms = worst * 1024 / (8e6 * 161 / 15) * 1000
    print(f"\ndearest picture {ms:.2f} ms; windows ended by {end[:3]}; "
          f"{tour['frames'] / tour['seconds']:.0f} display frames a second with every frame read back")
    assert ms < 30


def test_cart_ram_is_written_only_between_jobs(tour):
    """fly() has asked the emulator, which sees every write to the clock. Here: the
    log covers the whole flight, and the list in cart RAM changes when a job is started and at no other time,
    though the next one is built meanwhile."""
    assert len(tour["jobs"]) >= len(tour["lists"]) - 1
    limits = sffx_probe.symbols(MAP)
    assert max(int(j["kept"]) for j in tour["jobs"]) <= limits["SF_SFFX_MAX_TRIANGLES"]
    assert max(int(j["peak_active"]) for j in tour["jobs"]) <= limits["SF_SFFX_MAX_ACTIVE"]
    built_during_a_job = 0
    for a, b in zip(tour["rows"][STEADY:], tour["rows"][STEADY + 1:]):
        if a["go"] == b["go"]:
            assert a["area"] == b["area"]
            built_during_a_job += b["ready"] > a["ready"] and a["go"] > a["done"]
    assert built_during_a_job > 50


def test_the_line_over_the_picture(tour):
    sym = sffx_probe.symbols(MAP)
    font = 2 * 344
    line = words(tour["end"]["hud"], font)[5]
    d = tour["rows"][-1]["diag"]
    assert "MAX" in line and line.rstrip().endswith("30/S L00 OK"), line
    shown_ms = int(line[2:7].replace(".", ""))
    assert abs(shown_ms - d[6] * 119.25 / 100) < 200, (line, d[6])
    assert abs(int(line[13:18].replace(".", "")) - d[7] * 1.1925) < 2
    assert sym["ES_SFV_DIAG_SIZE"] == 28


def test_the_screen_shows_the_references_picture(tour, world):
    """Every pixel under the text line, through the palette; black around it."""
    from PIL import Image
    if "reference" not in tour:
        compare_pictures(tour, world)
    for n in SHOOT:
        im = Image.open(tour["out"] / f"picture{n}.png").convert("RGB")
        assert im.size == (256, 239)
        five = [int.from_bytes(tour["shown"][n]["cgram"][i:i + 2], "little") for i in range(0, 512, 2)]
        rgb = [tuple((c << 3 | c >> 2) for c in (w & 31, w >> 5 & 31, w >> 10 & 31)) for w in five]
        top = 7 + 40                    # 224 lines stand in the middle of 239
        want = b"".join(bytes(rgb[p]) for row in tour["reference"][n][8:] for p in row)
        assert im.crop((16, top + 8, 240, top + 144)).tobytes() == want, f"picture {n}"
        for box in ((0, 0, 256, top), (0, top + 144, 256, 239), (0, top, 16, top + 144), (240, top, 256, top + 144)):
            assert im.crop(box).getcolors() == [((box[2] - box[0]) * (box[3] - box[1]), (0, 0, 0))], (n, box)


# ---- a window that is late ------------------------------------------------------------------


def test_a_late_window_costs_time_not_the_picture(late, world):
    compare_lists(late, world)
    flight = [r for r in late["rows"] if "diag" in r]
    n = flight[-1]["diag"][3]
    assert n >= 5, "the planted delays did not trip the guard"
    assert flight[-1]["diag"][5] >= n - 1, "...and each cost a display frame or two"
    assert sorted(late["shown"]) == [15, 16, 31, 32, 47, 48]
    compare_pictures(late, world)


def test_a_late_window_is_reported(late):
    assert "PROBLEM: LATE UPLOAD" in status(late) and "PLAYED OK" not in status(late)


def test_a_store_is_made_or_refused_never_beside_a_job(late):
    """The twin asks sffx_store for a word every tick. It lands when the chip is
    idle; while a job runs the word in cart RAM stands still and C comes back 1."""
    rows = [r for r in late["rows"] if "tail" in r][STEADY:]
    refused = int.from_bytes(late["end"]["rpt"][14:16], "little")
    landed = sum(a["tail"] != b["tail"] for a, b in zip(rows, rows[1:]))
    assert landed > 20 and refused > 20
    for a, b in zip(rows, rows[1:]):
        if a["go"] > a["done"]:         # the chip was busy when the tick asked
            assert a["tail"] == b["tail"]


# ---- after a job was cut short ------------------------------------------------------------------
# The two twins write a word to cart RAM in the very next instruction after the wait
# (SFFX_CUT_SHORT in sffx.asm) and another through sffx_store at once after that.

STOPS = [[430, {}]]                     # ABORT in mid-picture about every 40 frames
BREAKS = [[90, {}]]                     # with no memory (SFX_SLOTS=none): error 6


def last_words(run):
    """What the twin left in the list area: (the next instruction's word, the store's)."""
    at = sffx_probe.symbols(MAP)["ES_X_SFX_LIST_OFS"] + dl.AREA
    return run["end"]["cart_ram"][at - 4:at - 2], run["end"]["cart_ram"][at - 2:at]


def stopped(run):
    """How often the twin stopped a picture (only while sffx_poll said it ran): the
    count of started pictures went back to the first."""
    go = [r["go"] for r in run["rows"] if "go" in r]
    return sum(b < a for a, b in zip(go, go[1:]))


def landed(run):
    return int.from_bytes(run["end"]["rpt"][14:16], "little")


def test_after_an_abort_cart_ram_is_left_alone_long_enough(tmp_path):
    run = fly(tmp_path, "abort", WAIT, script=STOPS, cart_ram=True)
    assert stopped(run) >= 8 and landed(run) == stopped(run)
    assert last_words(run)[0][:1] == b"\x02", "the twin's write after the wait was not made"
    assert run["rows"][-1]["prob"] == 0, "it did not fly on after an ABORT"


def test_after_an_error_cart_ram_is_left_alone_long_enough(tmp_path):
    run = fly(tmp_path, "error", WAIT, dict(SFX_SLOTS="none"), error="6", script=BREAKS, cart_ram=True)
    assert [j["slots"] for j in run["jobs"]] == ["none"]
    # the poll's word is $0100; a later ABORT's byte goes over its low half
    assert last_words(run)[0][1:] == b"\x01" and landed(run) >= 1
    assert "PROBLEM: CHIP ERROR" in status(run)
    # a picture that broke off is neither counted as done nor put on the screen
    assert {r["shown"] for r in run["rows"] if "shown" in r} == {0}


def test_a_chip_that_never_answers_is_stopped(tmp_path):
    """A second flight on a chip whose jobs never end, after one that ended in error
    6: the 8-frame bound and ABORT are the way out, and they keep the wait as well."""
    run = fly(tmp_path, "hang", WAIT, dict(SFX_SLOTS="none", SFX_TEST_NEVER_ENDS="1"), error="6", script=[[90, {}], [2, {"start": True}], [90, {}]])
    assert len(run["jobs"]) == 1
    flight = [r for r in run["rows"][100:] if r.get("go") == 1]
    assert 7 <= sum(r["prob"] == 0 for r in flight) <= 10 and flight[-1]["prob"] == 1
    assert "PROBLEM: CHIP TOO SLOW" in status(run)


@pytest.mark.parametrize("name,env,error,script", [
    ("abort", {}, "0", STOPS), ("error", dict(SFX_SLOTS="none"), "6", BREAKS)])
def test_without_the_wait_the_emulator_catches_both(tmp_path, name, env, error, script):
    """The control: the same runs with sffx_wait taken out."""
    run = fly(tmp_path, name, NOWAIT, env, error=error, planted=True, script=script)
    cut = stopped(run) if name == "abort" else len(run["jobs"])
    # not the boot's own ABORT; and for the error, the two bytes behind the read of it
    in_flight = [j for j in run["early"] if (int(j["job"]) if name == "abort" else j["error"] == "6" and j["early_writes"] == "2")]
    print(f"\n{name}: {cut} jobs cut short, {len(in_flight)} waits broken, "
          f"{sum(int(j['early_writes']) for j in in_flight)} bytes too early")
    assert cut >= (8 if name == "abort" else 1)
    assert len({j["job"] for j in in_flight}) >= cut
    if name == "abort":
        # sffx_go_sim: GO right after ABORT, once a stop
        early_go = sum(int(j["early_go"]) for j in run["early"])
        print(f"abort: {early_go} jobs started too early")
        assert early_go >= cut


def test_go_is_written_alone():
    """GO shares no write with ABORT or RESET (the contract forbids it): every store to
    CTRL in the SDK has one of the two constants just loaded, and neither holds both."""
    src = (SUPERFORGE / "engine/features/sffx/sffx.asm").read_text()
    view = (SUPERFORGE / "engine/features/sffx_view/sffx_view.asm").read_text()
    assert re.findall(r"lda #(\w+)[^\n]*\n\s+sta a:SFFX_CTRL\b", src).count("SFFX_GO") == 2    # one is the twins'
    assert src.count("sta a:SFFX_CTRL") == len(re.findall(r"lda #SFFX_(?:GO|ABORT)\b[^\n]*\n\s+sta a:SFFX_CTRL\b", src))
    assert "SFFX_CTRL" not in view and not re.search(r"st[axyz] [af]:SFFX_STATUS", src + view)
    assert re.search(r"^SFFX_GO\s+= \$01$", src, re.M) and re.search(r"^SFFX_ABORT\s+= \$02$", src, re.M)


@pytest.mark.parametrize("label,env", [("abort", {}), ("poll", dict(SFX_SLOTS="none"))])
def test_the_wait_in_master_clocks(tmp_path, label, env):
    """From the end of the write of ABORT (or of the read of STATUS) to the first
    instruction that may write, off the emulator's master clock."""
    r = subprocess.run([sys.executable, str(SUPERFORGE / "tests/sffx_wait_probe.py"), str(WAIT),
                        str(WAIT.with_suffix(".lbl")), f"sffx_{label}_from", f"sffx_{label}_safe"],
                       env=sffx_core.child_env(**env), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-3000:]
    took = json.loads(r.stdout.splitlines()[-1])
    need = sffx_probe.symbols(MAP)["SF_SFFX_ABORT_WAIT"] // 4
    print(f"\n{label}: {min(took)} to {max(took)} master clocks in {len(took)} waits; {need} needed")
    assert len(took) >= (5 if label == "abort" else 2) and need == 64
    # the call and the return are 88 of it (SlowROM); the wait has to do without them
    assert min(took) - 88 >= need


# ---- a picture too narrow -------------------------------------------------------------------------


@pytest.mark.parametrize("line,says", [
    ("SFFX_CMD_FRAME 32, 144, 0", None), ("SFFX_CMD_FRAME 24, 144, 0", "a picture is at least 32 pixels wide"),
    ("SFFX_CMD SFFX_FRAME, 0, 0, 0", "use SFFX_CMD_FRAME"), ("SFFX_CMD_PTR SFFX_FRAME, 0, 0", "use SFFX_CMD_FRAME")])
def test_the_assembler_refuses_a_narrow_picture(tmp_path, line, says):
    asm = tmp_path / "narrow.asm"
    asm.write_text('.p816\n.smart\n.include "engine_state_globals.inc"\n.include "sf_asm.inc"\n.segment "CODE"\n'
                   f'.include "sffx.asm"\n.a16\n.i16\n    {line}\n    rts\n')
    dirs = [MAP, BUILD / "sfxh_gen", SUPERFORGE / "vendor/rom", SUPERFORGE / "engine/features/sffx"]
    r = subprocess.run(["ca65", "--cpu", "65816", *(x for d in dirs for x in ("-I", str(d))), "-o",
                        str(tmp_path / "narrow.o"), str(asm)], capture_output=True, text=True)
    if says is None:
        assert r.returncode == 0, r.stderr
    else:
        assert r.returncode != 0 and says in r.stderr, r.stderr


def test_the_list_builder_refuses_a_narrow_picture():
    dl.List(0, 0).frame(32, 144)
    with pytest.raises(ValueError, match="at least 32 pixels wide, not 24"):
        dl.List(0, 0).frame(24, 144)
    assert dl.MIN_WIDTH == sffx_probe.symbols(MAP)["SF_SFFX_MIN_WIDTH"]


# ---- the other ways through ----------------------------------------------------------------------


def test_start_shows_the_result_and_flies_again(tmp_path):
    run = fly(tmp_path, "again", script=[[100, {"up": True}], [2, {"start": True}], [80, {}], [2, {"start": True}],
                                         [150, {"right": True}], [2, {"start": True}], [80, {}]], shots={"result": 180})
    scenes = [r["scene"] for r in run["rows"]]
    changes = [b for a, b in zip(scenes, scenes[1:]) if a != b]
    assert changes == [1, 0, 1]
    first = scenes.index(1)
    on_status = [r["irqs"] for r in run["rows"][first + 2:first + 60]]
    assert len(set(on_status)) == 1, "a band interrupt fired on the result screen"
    text = status(run)
    assert "PLAYED OK" in text and "PROBLEM" not in text
    pictures = int.from_bytes(run["end"]["rpt"][2:4], "little")
    assert pictures > 50 and f"{pictures:05d}" in text


def refused(run):
    """The page for a console without the chip: what is missing, and what to do."""
    text = status(run)
    assert "NO SUPERFORGE FX CHIP" in text and "FPGA_SFFX.BI3" in text and "EMULATOR" in text, text
    assert {r["scene"] for r in run["rows"][5:]} == {1} and run["rows"][-1]["irqs"] == 0
    assert run["jobs"] == []


NOCHIP = dict(script=[[90, {"start": True}], [10, {}]], shots={"none": 95})


@pytest.mark.parametrize("header", [
    {0x7FD6: 0x17}, {0x7FD6: 0x18},                     # the cart types our first ROMs borrowed: another chip's
    {0x7FBF: 0, 0x7FD6: 0}, {0x7FB2: ord("X")}])        # no chip; not our game code
def test_without_the_chip_it_says_so(tmp_path, header):
    """In the emulator that has the chip: only a cart that is ours in all of its header starts it."""
    b = bytearray(ROM.read_bytes())
    for at, v in header.items():
        b[at] = v
    plain = tmp_path / "plain.sfc"
    plain.write_bytes(b)
    refused(fly(tmp_path, "none", plain, **NOCHIP))


def test_an_emulator_that_does_not_know_the_cart_type(tmp_path):
    """The ROM as it is, in the core every other rail runs in: it takes type $F4 for plain LoROM. (The harness
    refuses that pairing, rightly; here the refusal is switched off.)"""
    core = os.environ.get("SF_MESEN_CORE", "")          # the suite's own (tests/conftest.py)
    if not Path(core).is_file() or sffx_core.has_chip(core):
        pytest.skip("no emulator core without the chip on this machine")
    out = tmp_path / "other"
    spec = dict(rom=str(ROM), map=str(MAP), out=str(out), keep=[], **NOCHIP)
    code = "import sys, sffx_core; sys.argv[1:] = [sys.stdin.read()]; sffx_core.require = lambda *a: None; import sffx_probe; sffx_probe.main()"
    r = subprocess.run([sys.executable, "-c", code], input=json.dumps(spec), text=True, capture_output=True, cwd=SUPERFORGE,
                       env={**os.environ, "SF_MESEN_CORE": core, "PYTHONPATH": f"{SUPERFORGE / 'vendor'}:{SUPERFORGE / 'tests'}"})
    assert r.returncode == 0, r.stderr[-2000:]
    refused(dict(pickle.loads((out / "run.pickle").read_bytes()), jobs=[]))


def test_beside_a_multiplayer_adapter_the_chip_is_left_alone(tmp_path):
    run = fly(tmp_path, "tap", tap=True, cart_ram=True, script=[[100, {}]])
    assert "MULTIPLAYER ADAPTER FOUND" in status(run)
    assert run["jobs"] == []
    assert run["end"]["cart_ram"] and run["end"]["cart_ram"] == run["end"]["first_ram"]
