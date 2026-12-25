"""sffx_first: the ROM for the chip's first run on a console, and every way it can fail.

runtime: ~25 min - some forty whole runs in child processes, half of them the full
30 seconds of the ROM.

docs/sffx.md, section 8. THE CHIP EXISTS ONLY IN AN EMULATOR so far. There is one build
of this ROM and no test hook in it: each fault is made from outside. It is either in the
ROM image (a copy with a byte changed, stamped again when the ROM's own sum is not the
point), or done to the emulated machine while the shipped image runs (cart RAM and ROM
bytes, the core's switches). What is read back is the text on the screen, off VRAM, and
the emulator's log of every job.
"""
import csv
import hashlib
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
import mesen_runner  # noqa: E402,F401  (before numpy: its loader note)
import fix_checksum  # noqa: E402
import gen_sffx_first as gen  # noqa: E402
import sffx_core  # noqa: E402
import sffx_probe  # noqa: E402

BUILD = SUPERFORGE / "build"
ROM, MAP = BUILD / "sffx_first.sfc", BUILD / "sfx1"
NAMES = ["1 ROM SUM", "2 CART RAM", "3 CHIP", "4 FIRST JOB", "5 FIRST PICTURE", "6 PICTURES", "7 ABORT", "8 AFTER"]
VALUE = 18                              # the column of OK (first.inc FR_VALUE)


def run(tmp, rom=ROM, env=None, **spec):
    out = tmp / "run"
    out.mkdir()
    log = out / "jobs.csv"
    r = subprocess.run([sys.executable, str(SUPERFORGE / "tests/sffx_first_probe.py"),
                        json.dumps(dict(dict(rom=str(rom), map=str(MAP), out=str(out), max=2600), **spec))],
                       env=sffx_core.child_env(SFX_LOG=log, **(env or {})), capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1000:] + r.stderr[-3000:]
    got = dict(pickle.loads((out / "run.pickle").read_bytes()), out=out,
               jobs=list(csv.DictReader(log.open())) if log.exists() else [])
    # whatever is wrong with the chip, the ROM keeps the contract's three rules
    for j in got["jobs"]:
        assert (j["busy_writes"], j["early_writes"], j["early_go"], j["rom_past"]) == ("0", "0", "0", "0"), j
    cells = [int.from_bytes(got["end"]["text"][i:i + 2], "little") & 0x3FF for i in range(0, 1792, 2)]
    got["screen"] = ["".join(chr(c + 32) if c < 64 else "?" for c in cells[r:r + 32])[2:].rstrip() for r in range(0, 896, 32)]
    got["lines"] = [x for x in got["screen"] if x]
    assert got["rows"][-1]["stage"] == 9 and got["rows"][-1]["scene"] == 1, "no result on the screen"
    return got


def stage_lines(got):
    return [next(x for x in got["lines"][1:] if x.startswith(n)) for n in NAMES]


def patched(tmp, changes, stamped=True):
    """A copy of the ROM with bytes changed: {offset: bytes}. stamped: with its sums
    made right again, so that stage 1 passes and the change is what gets tested."""
    b = bytearray(ROM.read_bytes())
    for at, v in changes.items():
        assert b[at:at + len(v)] != v
        b[at:at + len(v)] = v
    p = tmp / "patched.sfc"
    p.write_bytes(b)
    if stamped:
        at = b.index(gen.MAGIC)
        b[at + 8:at + 16] = b"\0\0\0\0\xFF\xFF\xFF\xFF"
        p.write_bytes(b)
        fix_checksum.process(p, False)
        gen.stamp(p)
    return p


def flipped(offset, mask=1):
    return {offset: bytes([ROM.read_bytes()[offset] ^ mask])}


def words(*w):
    return b"".join(v.to_bytes(2, "little") for v in w)


def code(pattern):
    """The offset of a byte pattern the ROM has exactly once: how a copy's constant or
    table is found without a label."""
    b = ROM.read_bytes()
    assert b.count(pattern) == 1, pattern.hex()
    return b.index(pattern)


W_FROM = words(0, 5632, 10752, 16384, 22016, 27136)     # sffx_view: where each window's bytes come from
W_LEN = words(5632, 5120, 5632, 5632, 5120, 5120)       # ...how many; the latest start lines follow
ABORTS = words(2983, 1491, 597)                         # stage 7's three delays


def exp_at(where):
    """The image offset of a value in first_exp.bin."""
    return ROM.read_bytes().index(gen.MAGIC) + where


def problem(got, stage, *detail):
    """The result screen for a fault in one stage: its name in the headline, OK before
    it, NOT RUN after it, the detail, and that nothing later was ever started."""
    assert got["lines"][0] == f"PROBLEM: {NAMES[stage - 1]}", got["lines"]
    lines = stage_lines(got)
    for n, line in enumerate(lines, 1):
        want = "OK" if n < stage else "PROBLEM" if n == stage else "NOT RUN"
        assert line[VALUE - 2:].startswith(want), (n, line)
    for d in detail:
        assert any(re.fullmatch(d, x) for x in got["lines"]), (d, got["lines"])
    assert "PHOTOGRAPH THIS SCREEN" in got["lines"] and not any("START" in x for x in got["lines"])
    assert max(r["stage"] for r in got["rows"] if not r["failed"]) == stage
    assert got["rows"][-1]["failed"] == stage


def hexes(pair):
    return f"{pair[0]:04X}{pair[1]:04X}"


# ---- the clean run ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    return run(tmp_path_factory.mktemp("first"), shots={"boot": 90, "ram": 200}, end="result",
               stops={f"picture_{n + 1:03d}": n + 1 for n in gen.CHECKS})


def test_a_clean_run_reads_played_ok(clean):
    e, own = json.loads(gen.EXPECT.read_text()), gen.rom_sum(ROM.read_bytes())[1]
    assert clean["lines"][0] == "PLAYED OK"
    values = [x[VALUE - 2:] for x in stage_lines(clean)]
    assert values == [f"OK  {hexes(own)}", "OK", "OK  01 010000", "OK", f"OK  {hexes(e['picture'])}", "OK  LATE 000",
                      f"OK  {hexes(e['after'])}", "OK"]
    assert clean["lines"][-2:] == ["PHOTOGRAPH THIS SCREEN", "START: FLY THE NAVE"]
    assert not any("PROBLEM" in x for x in clean["lines"])


def test_the_chip_did_what_the_stages_say(clean):
    """603 finished jobs: the tables, a picture, 600, and the one after the ABORT."""
    assert len(clean["jobs"]) == 603
    assert {j["error"] for j in clean["jobs"]} == {"0"} and {j["dropped"] for j in clean["jobs"]} == {"0"}
    order = [r["stage"] for r in clean["rows"]][5:]
    assert order == sorted(order) and set(order) == set(range(1, 10))
    ms = sorted(int(j["clocks"]) / 85866.7 for j in clean["jobs"][2:-1])
    print(f"\n600 pictures: mean {sum(ms) / 600:.2f} ms, dearest {ms[-1]:.2f}")
    for s in range(1, 9):
        n = sum(r["stage"] == s for r in clean["rows"])
        print(f"stage {s}: {n} display frames, {n / 60.0988:.1f} s")
    assert sum(r["stage"] < 9 for r in clean["rows"]) < 34 * 60


def test_the_stops_show_what_is_in_the_frame_store(clean):
    """Each of the six stops, off the emulator's screen, against the store the ROM has
    summed: every pixel below the text line, through the store's own palette."""
    from PIL import Image
    assert {n & 1 for n in gen.CHECKS} == {0, 1} and len(clean["stops"]) == 6
    e = json.loads(gen.EXPECT.read_text())["checks"]
    for n, want in zip(gen.CHECKS, e):
        store = clean["stops"][f"picture_{n + 1:03d}"]
        assert list(gen.fr_sum(store)) == want
        five = [int.from_bytes(store[i:i + 2], "little") for i in range(32256, 32768, 2)]
        rgb = [bytes((c << 3 | c >> 2) for c in (w & 31, w >> 5 & 31, w >> 10 & 31)) for w in five]
        rows = []
        for y in range(8, 144):
            for col in range(28):
                t = ((y >> 3) * 28 + col) * 64 + (y & 7) * 2
                p = [store[t + 16 * k + j] for k in range(4) for j in (0, 1)]
                rows += [rgb[sum((p[b] >> (7 - x) & 1) << b for b in range(8))] for x in range(8)]
        im = Image.open(clean["out"] / f"picture_{n + 1:03d}.png").convert("RGB")
        assert im.size == (256, 239) and im.crop((16, 55, 240, 191)).tobytes() == b"".join(rows), n


def test_the_screen_is_calm_and_says_the_stage(clean):
    from PIL import Image
    for name in ("boot", "ram", "result"):
        im = Image.open(clean["out"] / f"{name}.png").convert("RGB")
        assert len(im.getcolors(1 << 16)) == 2, name
    # text screens: no frame of the emulator's went without a stage on it
    assert {r["scene"] for r in clean["rows"]} == {0, 1}
    changes = sum(a["scene"] != b["scene"] for a, b in zip(clean["rows"], clean["rows"][1:]))
    assert changes == 2, "text, pictures, text"


def test_after_a_pass_start_flies(tmp_path):
    """START, five seconds forward, START: back to the same result, one line longer."""
    got = run(tmp_path, after=[[30, {}], [3, {"start": True}], [300, {"up": True}], [3, {"start": True}], [80, {}]])
    assert got["lines"][0] == "PLAYED OK" and got["lines"][-2:] == ["START: FLY THE NAVE", "LAST FLIGHT: OK"]
    assert sum(r["scene"] == 0 and r["free"] for r in got["rows"]) > 250
    assert len(got["jobs"]) > 603 + 120 and {j["error"] for j in got["jobs"]} == {"0"}


def test_a_failed_run_does_not_offer_the_flight(tmp_path):
    got = run(tmp_path, patched(tmp_path, flipped(exp_at(32))), after=[[30, {}], [3, {"start": True}], [60, {}]])
    problem(got, 5)
    assert not any(r["free"] for r in got["rows"]) and got["rows"][-1]["scene"] == 1


# ---- a fault in every stage --------------------------------------------------------------------


def test_1_a_changed_rom_byte(tmp_path):
    at = 0x80000 + 40000
    rom = patched(tmp_path, flipped(at, 0x10), stamped=False)
    got = run(tmp_path, rom)
    problem(got, 1, "THE ROM'S SUM IS WRONG", f"READ {hexes(gen.rom_sum(rom.read_bytes())[1])}",
            f"WANT {hexes(gen.rom_sum(ROM.read_bytes())[1])}")
    assert got["jobs"] == []


@pytest.mark.parametrize("bank,at", [(0x70, 0x1234), (0x71, 0xFFFE)])
def test_2_a_stuck_cart_ram_bit(tmp_path, bank, at):
    got = run(tmp_path, faults=[dict(stage=2, ram=[(bank - 0x70) << 16 | at, 0xF7, 0])])
    problem(got, 2, f"DIFFERS AT {bank:02X}{at:04X}")
    assert got["jobs"] == []


@pytest.mark.parametrize("bit", [0, 1, 7, 13, 16])
def test_2_an_address_line_that_does_not_move(tmp_path, bit):
    got = run(tmp_path, faults=[dict(stage=2, tied=bit)])
    problem(got, 2, "DIFFERS AT 7[01][0-9A-F]{4}")


def test_3_another_core_answers(tmp_path):
    """The same program on a cart with 128 KB of RAM and another chip."""
    got = run(tmp_path, patched(tmp_path, {0x7FBF: b"\0", 0x7FD6: b"\x15"}))
    problem(got, 3, "THE CART MAY RUN ANOTHER CORE", "READ [0-9A-F]{8} [0-9A-F]{2}")
    assert got["jobs"] == []


def test_3_an_adapter_in_port_2(tmp_path):
    got = run(tmp_path, tap=True)
    problem(got, 3, "UNPLUG THE PORT 2 ADAPTER")
    assert got["jobs"] == []


@pytest.mark.parametrize("where", [5, 0x400 + 17])
def test_4_a_wrong_byte_in_the_first_jobs_result(tmp_path, where):
    sym = sffx_probe.symbols(MAP)
    got = run(tmp_path, patched(tmp_path, flipped(exp_at(64 + where), 0x80)))
    problem(got, 4, f"DIFFERS AT {sym['ES_X_FR_TAB_LONG'] + where:06X}")
    assert len(got["jobs"]) == 1


def test_4_a_stray_byte_beside_the_first_jobs_result(tmp_path):
    ofs = sffx_probe.symbols(MAP)["ES_X_FR_TAB_OFS"] + 0x300
    got = run(tmp_path, faults=[dict(stage=3, ram=[ofs, 0, 0x5A])])
    problem(got, 4, f"DIFFERS AT {0x700000 + ofs:06X}")


def test_4_no_memory_for_the_chip(tmp_path):
    problem(run(tmp_path, env=dict(SFX_SLOTS="none")), 4, "CHIP ERROR 6")


def test_4_a_chip_that_never_ends(tmp_path):
    problem(run(tmp_path, env=dict(SFX_TEST_NEVER_ENDS="0")), 4, "THE CHIP DID NOT ANSWER")


def test_5_a_wrong_picture(tmp_path):
    e = json.loads(gen.EXPECT.read_text())["picture"]
    got = run(tmp_path, patched(tmp_path, flipped(exp_at(32))))
    problem(got, 5, "THE PICTURE'S SUM IS WRONG", f"READ {hexes(e)}", f"WANT {hexes((e[0] ^ 1, e[1]))}")
    assert len(got["jobs"]) == 2


def test_6_a_wrong_picture(tmp_path):
    got = run(tmp_path, patched(tmp_path, flipped(exp_at(40 + 4))))
    problem(got, 6, f"PICTURE {gen.CHECKS[1] + 1:03d} SUM IS WRONG")
    assert len(got["jobs"]) == 2 + gen.CHECKS[1] + 1


@pytest.mark.parametrize("store,first", [(0, 0), (1, 1)])
def test_6_a_byte_of_one_frame_store_that_will_not_hold(tmp_path, store, first):
    """One byte of store 0 or of store 1 overwritten after every display frame: the first
    checked picture of that store has a wrong sum, whichever store it is."""
    assert gen.CHECKS[first] & 1 == store
    ofs = 0x8000 * (store + 1) + 0x1235
    got = run(tmp_path, faults=[dict(stage=6, ram=[ofs, 0, 0x5A])])
    problem(got, 6, f"PICTURE {gen.CHECKS[first] + 1:03d} SUM IS WRONG")


@pytest.mark.parametrize("window", [2, 5])
def test_6_uploads_that_are_always_late(tmp_path, window):
    """A top-band window whose latest start line is 0: every upload is given up and starts
    again, the chip is healthy, and no picture ever gets to the screen."""
    rom = patched(tmp_path, {code(W_LEN) + 12 + 2 * window: b"\0"})
    got = run(tmp_path, rom)
    problem(got, 6, "PICTURE 001 WAS NOT SHOWN", "UPLOADS LATE 0[1-9][0-9] SHORT 000")
    assert {j["error"] for j in got["jobs"]} == {"0"}
    n = sum(r["stage"] == 6 and r["scene"] == 0 for r in got["rows"])
    assert n < 2 * 60, "it stood for longer than two seconds"


@pytest.mark.parametrize("window", [1, 4])
def test_6_an_upload_from_the_wrong_place(tmp_path, window):
    """The auditor's: one window's bytes come from elsewhere in the store. Every sum of
    cart RAM is right, the picture on the screen is torn."""
    at = code(W_FROM) + 2 * window
    got = run(tmp_path, patched(tmp_path, {at: words(2048 * window)}))
    problem(got, 6, f"PICTURE {gen.CHECKS[0] + 1:03d} IS SHOWN WRONG", "READ [0-9A-F]{4} AT BYTE [0-7][0-9A-F]{3}")


@pytest.mark.parametrize("kind,at,byte", [("vram", "ES_V_SFV_CHR_X", 0), ("vram", "ES_V_SFV_CHR_Z", 344 * 64), ("cgram", None, 32256)])
def test_6_video_memory_that_does_not_hold(tmp_path, kind, at, byte):
    """A bit of the shown buffer, of the shared tiles, of a colour: named by its place in
    the frame store."""
    where = 2 * sffx_probe.symbols(MAP)[at] + 0x120 if at else 0x120
    got = run(tmp_path, faults=[dict(stage=6, **{kind: [where, 0, 0xA5]}), dict(stage=6, **{kind: [where + 1, 0, 0x2A]})])
    problem(got, 6, "PICTURE [0-9]{3} IS SHOWN WRONG", f"READ 2AA5 AT BYTE {byte + 0x120:04X}")


def test_6_a_picture_that_cannot_be_read_back(tmp_path):
    """The read-back's own limit: on a copy in which no VBlank is early enough for it."""
    at = code(bytes.fromhex("C9E100E22090"))                # cmp #225 / sep #$20 / bcc
    got = run(tmp_path, patched(tmp_path, {at + 1: words(400)}))
    problem(got, 6, f"PICTURE {gen.CHECKS[0] + 1:03d} CANNOT BE READ")


def test_6_a_list_that_is_too_long(tmp_path):
    """No list of the fixed path is near the limit, so on a copy the limit is lower:
    enough for the stages before, not for the nave's."""
    got = run(tmp_path, patched(tmp_path, {code(bytes.fromhex("E00104B0")) + 1: words(100)}))   # cpx #1,025 / bcs
    problem(got, 6, "A LIST DID NOT FIT", "PICTURES DONE 000")


def test_6_an_error_in_the_middle(tmp_path):
    got = run(tmp_path, faults=[dict(stage=6, env=dict(SFX_SLOTS="none"))])
    problem(got, 6, "CHIP ERROR 6", "PICTURES DONE 000")
    assert [j["error"] for j in got["jobs"]] == ["0", "0", "6"]


def test_6_a_chip_that_stops_answering(tmp_path):
    got = run(tmp_path, env=dict(SFX_TEST_NEVER_ENDS="150"))
    problem(got, 6, "THE CHIP DID NOT ANSWER", "PICTURES DONE 148")


def allowing(late):
    """{offset: bytes}: a copy that allows this many late pictures."""
    b, out = ROM.read_bytes(), {}
    for branch in (0x90, 0xB0):         # cmp #LATE_MAX + 1, then bcc (the verdict) and bcs (the line)
        out[code(bytes((0xC9, gen.LATE_MAX + 1, 0, branch))) + 1] = bytes([late + 1])
    return out


def late_problem(got, others=("OK",) * 3):
    """PROBLEM: 6 for late pictures, with the count, though all eight stages have run."""
    n = re.fullmatch(r"PROBLEM: 6 PICTURES *LATE (\d{3})", got["lines"][0])
    assert n, got["lines"]
    values = [x[VALUE - 2:] for x in stage_lines(got)]
    assert values[5] == f"LATE {n[1]}" and all(v.startswith("OK") for v in values[:5] + values[6:]), values
    assert "TOO MANY LATE PICTURES" in got["lines"] and got["lines"][-1] == "PHOTOGRAPH THIS SCREEN"
    assert not any("START" in x for x in got["lines"]) and got["rows"][-1]["failed"] == 6
    assert {r["stage"] for r in got["rows"]} >= set(range(1, 10))
    return int(n[1])


def test_6_too_many_late_pictures_do_not_stop_the_run(tmp_path):
    """The slowest memory the emulator models, on a copy that allows 10 late pictures:
    stages 7 and 8 run all the same, the result is a PROBLEM, and no flight is offered."""
    got = run(tmp_path, patched(tmp_path, allowing(10)), dict(SFX_SLOTS_PER_CYCLE=1, SFX_SLOTS_DMA=0),
              after=[[30, {}], [3, {"start": True}], [60, {}]])
    assert late_problem(got) > 10 and len(got["jobs"]) == 603
    assert not any(r["free"] for r in got["rows"])


def test_a_failure_after_too_many_late_pictures_takes_the_headline(tmp_path):
    changes = {**allowing(10), **flipped(exp_at(36))}
    got = run(tmp_path, patched(tmp_path, changes), dict(SFX_SLOTS_PER_CYCLE=1, SFX_SLOTS_DMA=0))
    assert got["lines"][0] == "PROBLEM: 7 ABORT" and stage_lines(got)[5][VALUE - 2:].startswith("LATE 0")


def test_the_slowest_memory_model_still_passes(tmp_path):
    got = run(tmp_path, env=dict(SFX_SLOTS_PER_CYCLE=1, SFX_SLOTS_DMA=0))
    late = int(re.search(r"LATE (\d+)", stage_lines(got)[5])[1])
    print(f"\n{late} late pictures of 600; more than {gen.LATE_MAX} would be a PROBLEM")
    assert got["lines"][0] == "PLAYED OK" and 10 < late < gen.LATE_MAX


def test_7_a_wrong_picture_after_the_abort(tmp_path):
    got = run(tmp_path, patched(tmp_path, flipped(exp_at(36))))
    problem(got, 7, "THE PICTURE'S SUM IS WRONG")
    assert len(got["jobs"]) == 603


def test_7_a_chip_that_does_not_come_back(tmp_path):
    problem(run(tmp_path, faults=[dict(stage=7, env=dict(SFX_TEST_NEVER_ENDS="0"))]), 7, "THE CHIP DID NOT ANSWER")


def finished(tmp, loops, env=None):
    """A copy whose stage 7 waits this long before each of its three aborts."""
    return run(tmp, patched(tmp, {code(ABORTS): words(*loops)}), env)


def test_7_a_chip_that_is_done_before_the_first_aborts_is_asked_again(tmp_path):
    """The first two delays longer than the picture takes, the third the ROM's own."""
    got = finished(tmp_path, (10000, 9999, 597))
    assert got["lines"][0] == "PLAYED OK" and stage_lines(got)[6][VALUE - 2:].startswith("OK  ")
    assert not any("NOT TESTED" in x for x in got["lines"])
    assert len(got["jobs"]) == 603 + 2, "two pictures that ended by themselves, one stopped"


def test_7_a_chip_faster_than_every_abort_is_a_note(tmp_path):
    got = finished(tmp_path, (10000, 9999, 9998))
    assert got["lines"][0] == "PLAYED OK" and stage_lines(got)[6][VALUE - 2:] == "NOT TESTED"
    i = got["lines"].index("7 NOT TESTED: CHIP FASTER THAN")
    assert got["lines"][i + 1] == "THE ABORT" and "START: FLY THE NAVE" in got["lines"]
    assert len(got["jobs"]) == 603 - 1 + 3
    assert stage_lines(got)[7][VALUE - 2:] == "OK"


def test_7_an_abort_that_does_not_stop_it(tmp_path):
    """On a copy whose ABORT writes 0 to the chip."""
    at = code(bytes.fromhex("E220A9028D0070"))              # sep #$20 / lda #ABORT / sta $7000
    got = run(tmp_path, patched(tmp_path, {at + 3: b"\0"}))
    problem(got, 7, "THE ABORT DID NOT STOP IT")


@pytest.mark.parametrize("claim,at", [("A", 0x2222), ("B", 0x0100)])
def test_8_a_stray_write_during_the_run(tmp_path, claim, at):
    ofs = sffx_probe.symbols(MAP)[f"ES_X_FR_GUARD_{claim}_OFS"] + at
    got = run(tmp_path, faults=[dict(stage=6, once=True, ram=[ofs, 0, 0x77])])
    problem(got, 8, f"DIFFERS AT {0x700000 + ofs:06X}")


@pytest.mark.parametrize("name,at", [("ES_X_FR_TAB_OFS", 3), ("ES_X_FR_TAB_OFS", 0x700), ("ES_X_SFX_LIST_OFS", 8),
                                     ("ES_X_SFX_LIST_OFS", 0x60), ("ES_X_SFX_LIST_OFS", 0x7FE)])
def test_8_a_stray_write_in_the_scratch_areas(tmp_path, name, at):
    """The first job's output, the pattern beside it, the last list and what is behind it."""
    ofs = sffx_probe.symbols(MAP)[name] + at
    got = run(tmp_path, faults=[dict(stage=8, once=True, ram=[ofs, 0, 0x77])])
    problem(got, 8, f"DIFFERS AT {0x700000 + ofs:06X}")


@pytest.mark.parametrize("store", [0, 1])
def test_8_a_stray_write_in_a_frame_store(tmp_path, store):
    got = run(tmp_path, faults=[dict(stage=8, once=True, ram=[0x8000 * (store + 1) + 0x4321, 0, 0x77])])
    problem(got, 8, "A FRAME STORE HAS CHANGED")


def test_a_flight_whose_pictures_stop_goes_back_to_the_result(tmp_path):
    """The owner's flight has the same limit: a chip that goes silent in it."""
    got = run(tmp_path, after=[[30, {}], [3, {"start": True}], [240, {"up": True}]], env=dict(SFX_TEST_NEVER_ENDS="660"))
    assert got["lines"][0] == "PLAYED OK" and got["lines"][-1] == "LAST FLIGHT: NO ANSWER"


def test_a_flight_with_uploads_that_stop(tmp_path):
    """The other way to stand still: the upload's limit line set to 0 while flying."""
    at = code(W_LEN) + 12 + 2 * 2
    got = run(tmp_path, after=[[30, {}], [3, {"start": True}], [240, {}]],
              faults=[dict(stage=9, free=1, rom=[at, 0, 0])])
    assert got["lines"][0] == "PLAYED OK" and got["lines"][-1] == "LAST FLIGHT: STOOD STILL"


def test_8_a_rom_byte_changed_during_the_run(tmp_path):
    got = run(tmp_path, faults=[dict(stage=7, once=True, rom=[0x80000 + 70000, 0xFF ^ 4, 4 & ~ROM.read_bytes()[0x80000 + 70000]])])
    problem(got, 8, "THE ROM'S SUM IS WRONG")


# ---- the ROM itself --------------------------------------------------------------------------------


def test_header():
    b = ROM.read_bytes()
    assert len(b) == 1 << 20
    assert (b[0x7FD5], b[0x7FD6], b[0x7FBF], b[0x7FBD], b[0x7FD8]) == (0x20, 0x17, 0x53, 7, 0)     # SlowROM, no save
    assert b[0x7FD7] == 10 and fix_checksum.stored(b) == ((fix_checksum.compute(b) ^ 0xFFFF), fix_checksum.compute(b))


def test_it_uses_no_msu1_and_never_stops_the_cpu():
    m = json.loads((MAP / "symbol_map.json").read_text())
    assert not m.get("msu1_owner")
    game = SUPERFORGE / "game"
    used = [game / "sffx_first/main.asm", game / "sffx_first/show.asm", *sorted((game / "sffx_first/scenes").glob("*.asm")),
            game / "sffx_hall/scenes/fly.asm"]
    names = {n for p in used for n in re.findall(r'^\.include "([\w/]+\.asm)"', p.read_text(), re.M)}
    used += [p for p in (SUPERFORGE / "engine/features").glob("*/*.asm") if p.name in names]
    assert len(used) >= 12
    code = {p.name: re.sub(r";.*", "", p.read_text()) for p in used}
    assert not [n for n, t in code.items() if re.search(r"^\s*(stp|cop|brk)\b", t, re.M)]
    assert [n for n, t in code.items() if re.search(r"^\s*(@?\w*:\s*)*wai\b", t, re.M)] == ["scene_mgr.asm"]   # one frame
    assert not [n for n, t in code.items() if re.search(r"\$200[0-7]\b", t)]


def dma_setups(image):
    """Every store to a DMA channel's DMAP in the program's code: (where, its value, or
    None for scene_mgr's copy of the HDMA shadow)."""
    b, out = image[:0x8000], []
    for i in range(6, len(b) - 2):
        if b[i] == 0x8D and b[i + 2] == 0x43 and b[i + 1] & 0x8F == 0:          # sta a:$43x0
            if b[i - 2] == 0xA9:                                              # lda #value
                out.append((i, b[i - 1]))
            else:
                assert b[i - 4] == 0xAF, f"a DMAP this scan cannot read at $" + format(0x8000 + i, "04X")   # lda f:shadow
                out.append((i, None))
    return out


def test_no_dma_reads_one_address_over_and_over():
    """The cart's ROM memory may not stay selected for more than 8 us without a break,
    and gets one when address bit 1 changes. A general-purpose DMA with a fixed A-bus
    address holds the bus still for its whole length. This ROM has none, of any length."""
    found = dma_setups(ROM.read_bytes())
    values = [v for _, v in found if v is not None]
    assert len(values) >= 8 and len(found) - len(values) <= 1
    assert not [hex(0x8000 + i) for i, v in found if v is not None and v & 0x08]
    # the shadow holds HDMA set-ups; what the allocator gives them, and every other one
    dmaps = [v for n, v in sffx_probe.symbols(MAP).items() if n.endswith("_DMAP")]
    assert len(dmaps) >= 6 and not [v for v in dmaps if v & 0x08]
    # the control: the same scan on a copy with one source made fixed
    b = bytearray(ROM.read_bytes())
    at = next(i for i, v in found if v is not None)
    b[at - 1] |= 0x08
    assert [i for i, v in dma_setups(bytes(b)) if v is not None and v & 0x08] == [at]


def test_no_wait_spins_on_two_or_three_bytes():
    """The same rule for the CPU: no branch or jump to itself, and no counter loop of
    nothing but the counter."""
    b = ROM.read_bytes()[:0x8000]
    branches = (0x10, 0x30, 0x50, 0x70, 0x80, 0x90, 0xB0, 0xD0, 0xF0)
    assert not [hex(0x8000 + i) for i in range(len(b) - 1) if b[i] in branches and b[i + 1] == 0xFE]
    assert not [hex(0x8000 + i) for i in range(len(b) - 2) if b[i] == 0x4C and b[i + 1] | b[i + 2] << 8 == 0x8000 + i]
    for counter in (0xCA, 0x88, 0x3A, 0xE8, 0xC8, 0x1A):        # dex dey dec inx iny inc
        assert bytes((counter, 0xD0, 0xFD)) not in b
    # the one that waits longest reads a register: lda $4212 / dex / bne
    assert b.count(bytes.fromhex("AD1242CAD0FA")) == 1


def test_there_is_no_test_hook_in_it():
    """The recipe defines no symbol, and the bytes the hooked twins of sffx_hall have
    (a word stored behind a wait, by its opcode and address) are not in it."""
    text = (SUPERFORGE / "Makefile").read_text()
    recipe = text[text.index("$(BUILD)/sffx_first.sfc:"):text.index("sffx_first: $(BUILD)/sffx_first.sfc")]
    assert "$(CA65)" in recipe and "-D" not in recipe
    def hook(where):
        at = sffx_probe.symbols(where)["ES_X_SFX_LIST_LONG"] + 2048 - 4
        return b"\x8F" + at.to_bytes(3, "little")
    assert hook(MAP) not in ROM.read_bytes()
    assert hook(BUILD / "sfxh") in (BUILD / "sffx_hall_wait.sfc").read_bytes()


def test_the_expected_values_are_the_reference_models(tmp_path, monkeypatch):
    if not os.environ.get("SF_SFFX_REF", "").strip():
        pytest.fail("SF_SFFX_REF must name a checkout of the chip's repository")
    monkeypatch.setattr(gen, "EXPECT", tmp_path / "expect.json")
    gen.expect()
    assert json.loads((tmp_path / "expect.json").read_text()) == json.loads(
        (SUPERFORGE / "game/sffx_first/expect.json").read_text())


def test_the_delivered_rom_is_this_one(clean):
    """When the first-run folder is at hand (SF_FIRST_RUN), what is in it is this build."""
    at = os.environ.get("SF_FIRST_RUN", "").strip()
    if not at:
        pytest.skip("SF_FIRST_RUN does not name the delivery folder")
    md5 = hashlib.md5(ROM.read_bytes()).hexdigest()
    from PIL import Image
    for name in ("picture_099", "picture_200", "picture_400", "result"):
        big = Image.open(Path(at) / f"{name}.png").convert("RGB")
        mine = Image.open(clean["out"] / f"{name}.png").convert("RGB")
        assert big.tobytes() == mine.resize((mine.width * 3, mine.height * 3), Image.NEAREST).tobytes(), name
    roms = list(Path(at).glob("*.sfc"))
    assert [p.name for p in roms] == [f"sffx_first_{md5[:8]}.sfc"] and roms[0].read_bytes() == ROM.read_bytes()
    assert md5 in (Path(at) / "README.txt").read_text()
