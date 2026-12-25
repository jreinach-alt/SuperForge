# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The chip inside the emulator against the reference (needs SFX_MESEN_CORE, see build.sh).

A 65816 program (snes/scene_boot.asm) starts each scene's list. All 512 KB of cart RAM, the
status and the counts must be the reference's. With SFX_SLOTS naming one of the reference's
slot patterns the clock count must be equal too; with the console's own bus cycles the clocks
differ and nothing else may."""
import csv
import hashlib
import os
import struct

import pytest

import scenes
from allscenes import before, catch, cutout_piles, first_difference, reference
from mesen import emu
from ref.gp import PATTERNS
from snes import image

if not os.environ.get("SFX_MESEN_CORE"):
    pytest.skip("SFX_MESEN_CORE is not set", allow_module_level=True)

RESULT = 0x0300
LAST = {}                                  # the last job's line of the emulator's log
SWITCHES = ("SFX_SLOTS", "SFX_SLOTS_PER_CYCLE", "SFX_SLOTS_DMA", "SFX_SLOTS_IDLE", "SFX_DUMP", "SFX_DUMP_JOBS",
            "SFX_TEST_NEVER_ENDS")


def switches(monkeypatch, **kw):
    for n in SWITCHES:
        monkeypatch.delenv(n, raising=False)
    for n, v in kw.items():
        monkeypatch.setenv(n, v)


@pytest.fixture(scope="module")
def cases():
    boot = image.bank0("scene_boot.asm")
    out = []
    for name, rom, ptr, blob in catch():
        full = bytearray(boot) + rom[0x8000:]
        struct.pack_into("<I", full, 0x7F00, ptr)
        if blob:
            full += bytes(-len(full) % 0x10000)
            struct.pack_into("<HB", full, 0x7F04, len(blob) - 1, 0xC0 + (len(full) >> 16))
            full += blob
        out.append((name, image.finish(bytes(full)), rom, ptr, blob))
    return out


def play(rom, tmp_path, fill):
    """One scene's job -> (cart RAM, results, the emulator's log line)."""
    f, log = tmp_path / "scene.sfc", tmp_path / "log.csv"
    f.write_bytes(rom)
    log.unlink(missing_ok=True)
    os.environ["SFX_LOG"] = str(log)
    e = emu.Emu(f)
    e.write(emu.CART_RAM, 0, fill)
    e.frames(2)
    for _ in range(700):
        if e.read(emu.WRAM, RESULT, 1)[0]:
            break
        e.frames(1)
    r = e.read(emu.WRAM, RESULT, 20)
    ram = e.read(emu.CART_RAM)
    del os.environ["SFX_LOG"]
    line = list(csv.DictReader(log.open()))
    assert r[0] == 1 and len(line) == 1, (r.hex(), line)
    slots = line[0].pop("slots")
    assert slots == os.environ.get("SFX_SLOTS", "bus")
    line = {k: int(v) for k, v in line[0].items()}
    LAST.update(line)
    p = r[4:20]
    got = dict(status=r[1], error=r[2], clocks=line["clocks"], submitted=p[4] | p[5] << 8, kept=p[6] | p[7] << 8,
               dropped=p[8] | p[9] << 8, peak_active=p[3], rom_grants=int.from_bytes(p[10:13], "little"),
               ram_grants=int.from_bytes(p[13:16], "little"),
               busy_writes=line["busy_writes"])
    assert int.from_bytes(p[0:3], "little") == line["clocks"] >> 4 and line["broken"] == 0
    return ram, got


BUS = [dict(), dict(SFX_SLOTS_PER_CYCLE="1"), dict(SFX_SLOTS_PER_CYCLE="2"), dict(SFX_SLOTS_DMA="0"),
       dict(SFX_SLOTS_IDLE="0")]


@pytest.mark.parametrize("slots", PATTERNS)
def test_every_scene_clock_for_clock(cases, monkeypatch, tmp_path, slots):
    switches(monkeypatch, SFX_SLOTS=slots)
    kw = dict(slots=slots)
    bad = []
    for name, full, rom, ptr, blob in cases:
        ram, want = reference(rom, ptr, blob, **kw)
        got_ram, got = play(full, tmp_path, before(blob))
        d = first_difference(got_ram, ram)
        if got != want or d:
            bad.append((name, d, {k: (got[k], want[k]) for k in want if got[k] != want[k]}))
    print(f"{len(cases)} scenes, {len(bad)} differ")
    assert not bad, bad[:5]


@pytest.mark.parametrize("env", BUS, ids=["default", "one", "two", "no-dma", "no-idle"])
def test_every_scene_on_the_real_bus(cases, monkeypatch, tmp_path, env):
    switches(monkeypatch, **env)
    bad, ratio = [], []
    for name, full, rom, ptr, blob in cases:
        ram, want = reference(rom, ptr, blob)
        got_ram, got = play(full, tmp_path, before(blob))
        d = first_difference(got_ram, ram)
        ratio.append(got.pop("clocks") / want["clocks"])
        if d or any(got[k] != want[k] for k in got):
            bad.append((name, d, {k: (got[k], want[k]) for k in got if got[k] != want[k]}))
    print(f"{len(cases)} scenes, {len(bad)} differ; clocks {min(ratio):.3f} to {max(ratio):.3f} of the reference's")
    assert not bad, bad[:5]


def test_msu1_beside_the_chip(cases, monkeypatch, tmp_path):
    switches(monkeypatch)
    name, full, rom, ptr, blob = cases[0]
    (tmp_path / "scene.msu").write_bytes(bytes(64))
    e_ram, got = play(full, tmp_path, before(blob))
    assert got["error"] == 0
    assert emu.CURRENT.read(emu.WRAM, RESULT + 20, 6) == b"S-MSU1"


def test_job_file(cases, monkeypatch, tmp_path):
    """The dump holds what the reference needs to repeat the job."""
    name, full, rom, ptr, blob = next(c for c in cases if c[4])
    switches(monkeypatch, SFX_DUMP=str(tmp_path), SFX_SLOTS="floor")
    ram, want = reference(rom, ptr, blob, slots="floor")
    play(full, tmp_path, before(blob))
    b = (tmp_path / "job_00000.sfxj").read_bytes()
    assert b[:8] == b"SFXJ\2\0\0\0"
    assert b[8:40] == hashlib.sha256(full).digest()
    assert struct.unpack_from("<II", b, 40) == (ptr, 0)
    from ref.chip import default_program
    at = 48
    prog = list(struct.unpack_from("<1024Q", b, at))
    assert prog[:len(default_program())] == list(default_program())
    at += 8192 + 2048 + 4096
    assert b[at:at + 0x80000] == before(blob)
    assert b[at + 0x80000:at + 0x100000] == ram
    end = b[at + 0x100000:]
    assert len(end) == 20 and (end[0], end[1]) == (want["status"], want["error"])
    assert int.from_bytes(end[2:5], "little") == want["clocks"] >> 4 and end[18:] == bytes((3, 0))


def test_writes_while_busy_are_counted(cases, monkeypatch, tmp_path):
    """200 bytes by the CPU and 16 by DMA during the job, one after it; the picture's own bytes
    are elsewhere and stay right."""
    name, full, rom, ptr, blob = next(c for c in cases if c[0].startswith("bytes_do_not"))
    switches(monkeypatch, SFX_DUMP=str(tmp_path))
    poked = bytearray(full)
    poked[0x7F07] = 200
    ram, want = reference(rom, ptr, blob)
    got_ram, got = play(bytes(poked), tmp_path, before(blob))
    assert got["busy_writes"] == 216
    assert got_ram[0x10:0xD8] == bytes(range(1, 201)) and got_ram[0x200] == 200
    assert got_ram[0x300:] == ram[0x300:]
    assert {k: got[k] for k in ("status", "error", "kept")} == {k: want[k] for k in ("status", "error", "kept")}
    b = (tmp_path / "job_00000.sfxj").read_bytes()
    n = struct.unpack_from("<I", b, 44)[0]
    assert n == 216 and b[-2:] == bytes((0, 216))


@pytest.mark.parametrize("slots", ["bus", "console"])
def test_abort_and_go_again(cases, monkeypatch, tmp_path, slots):
    """A job cut short on the console, at many places, leaves the next one right."""
    name, full, rom, ptr, blob = next(c for c in cases if c[0].startswith("bytes_do_not"))
    switches(monkeypatch, SFX_SLOTS=slots)
    ram, want = reference(rom, ptr, blob)
    for turns in range(1, 9000, 700):       # 40 master clocks each
        cut = bytearray(full)
        struct.pack_into("<H", cut, 0x7F08, turns)
        got_ram, got = play(bytes(cut), tmp_path, before(blob))
        assert first_difference(got_ram, ram) is None, turns
        assert all(got[k] == want[k] for k in want if k != "clocks"), turns


@pytest.mark.parametrize("slots", PATTERNS)
def test_cutout_piles(monkeypatch, tmp_path, slots):
    """Lines that meet the two cutout clock rules, clock for clock."""
    switches(monkeypatch, SFX_SLOTS=slots)
    boot = image.bank0("scene_boot.asm")
    for name, rom, ptr in cutout_piles():
        full = bytearray(boot) + rom[0x8000:]
        struct.pack_into("<I", full, 0x7F00, ptr)
        ram, want = reference(rom, ptr, b"", slots=slots)
        got_ram, got = play(image.finish(bytes(full)), tmp_path, before(b""))
        assert got == want and first_difference(got_ram, ram, W=32, H=40) is None, name


def test_a_read_past_the_image_is_reported(monkeypatch, tmp_path):
    """A texture that lies behind the image's end."""
    switches(monkeypatch)
    s = scenes.Scene(base=0x8000)
    m = s.material(6 | 6 << 4, 0x400000)
    s.view()
    s.raw([(*s.screen(x, y), x, y, 255) for x, y in ((40, 40), (90, 40), (40, 90))], [(0, 1, 2, m)])
    s.done()
    full = bytearray(image.bank0("scene_boot.asm")) + s.rom.bytes()[0x8000:]
    struct.pack_into("<I", full, 0x7F00, s.ptr)
    play(image.finish(bytes(full)), tmp_path, before(b""))
    assert 0x400000 <= int(LAST["rom_past"]) < 0x401000


def abort_wait_run(cases, tmp_path, mode, scene="a_full_picture", byte=True):
    """The lines of SFX_LOG after snes/scene_boot.asm's test of ABORT_WAIT. byte: it writes one."""
    name, full, rom, ptr, blob = next(c for c in cases if c[0].startswith(scene))
    full = bytearray(full)
    full[0x7F0A] = mode
    f, log = tmp_path / "scene.sfc", tmp_path / "log.csv"
    f.write_bytes(full)
    log.unlink(missing_ok=True)
    os.environ["SFX_LOG"] = str(log)
    e = emu.Emu(f)
    e.write(emu.CART_RAM, 0, before(blob))
    e.frames(2)
    while e.read(emu.WRAM, RESULT, 1)[0] != 1:
        assert e.frame_count() < 100
        e.frames(1)
    del os.environ["SFX_LOG"]
    if not byte:
        return list(csv.DictReader(log.open())), e.read(emu.CART_RAM), reference(rom, ptr, blob)[0]
    assert e.read(emu.CART_RAM, 0x10, 1) != before(blob)[0x10:0x11]   # the byte is written all the same
    return list(csv.DictReader(log.open())) if log.exists() else []


@pytest.mark.parametrize("mode,flagged", [(1, True), (2, False)], ids=["248-clocks", "256-clocks"])
def test_abort_wait_after_abort(cases, monkeypatch, tmp_path, mode, flagged):
    """The console's clock moves 8 chip clocks at a time: 248 is its last value below 256. (255
    and 256 are told apart in test_cpp_model.py, by the same function.)"""
    switches(monkeypatch)
    lines = abort_wait_run(cases, tmp_path, mode)
    # the job that was cut short has no line of its own
    assert [(j["job"], j["early_writes"], j["busy_writes"]) for j in lines] == ([("0", "1", "0")] if flagged else [])


@pytest.mark.parametrize("mode,flagged", [(3, True), (4, False)], ids=["248-clocks", "256-clocks"])
def test_abort_wait_after_error_6(cases, monkeypatch, tmp_path, mode, flagged):
    switches(monkeypatch, SFX_SLOTS="none")
    lines = abort_wait_run(cases, tmp_path, mode)
    assert [(j["job"], j["error"], j["early_writes"], j["busy_writes"]) for j in lines] == \
        [("0", "6", "0", "0")] + [("0", "6", "1", "0")] * flagged


@pytest.mark.parametrize("mode,flagged", [(5, True), (6, False)], ids=["248-clocks", "256-clocks"])
def test_abort_wait_after_reset(cases, monkeypatch, tmp_path, mode, flagged):
    switches(monkeypatch)
    lines = abort_wait_run(cases, tmp_path, mode)
    assert [(j["job"], j["error"], j["early_writes"]) for j in lines] == [("0", "0", "1")] * flagged


@pytest.mark.parametrize("mode,flagged", [(3, True), (4, False)], ids=["248-clocks", "256-clocks"])
def test_abort_wait_after_another_error(cases, monkeypatch, tmp_path, mode, flagged):
    """Frames after a job that ended with error 1, counted from the first read of it."""
    switches(monkeypatch)
    lines = abort_wait_run(cases, tmp_path, mode, "bad_lists")
    assert [(j["job"], j["error"], j["early_writes"]) for j in lines] == \
        [("0", "1", "0")] + [("0", "1", "1")] * flagged


def test_a_write_before_the_error_is_read(cases, monkeypatch, tmp_path):
    """Frames after the job's end, but STATUS has not been read: too early however late it is."""
    switches(monkeypatch)
    lines = abort_wait_run(cases, tmp_path, 7, "bad_lists")
    assert [(j["job"], j["error"], j["early_writes"]) for j in lines] == [("0", "1", "0"), ("0", "1", "1")]


@pytest.mark.parametrize("mode,scene,flagged", [
    (8, "a_full_picture", 1), (9, "a_full_picture", 0), (10, "a_full_picture", 1), (11, "a_full_picture", 0),
    (12, "bad_lists", 1), (13, "bad_lists", 0), (14, "a_full_picture", 1)],
    ids=["abort-248", "abort-256", "reset-248", "reset-256", "error-248", "error-256", "one-write"])
def test_a_go_too_early(cases, monkeypatch, tmp_path, mode, scene, flagged):
    """GO 248 and 256 clocks after ABORT, RESET and the first read of an error, and in the write
    of ABORT itself. It is counted; the job it starts runs as always."""
    switches(monkeypatch)
    lines, ram, want = abort_wait_run(cases, tmp_path, mode, scene, byte=False)
    early = [j for j in lines if j["early_go"] != "0"]
    assert [(j["job"], j["early_go"], j["early_writes"], j["clocks"]) for j in early] == [("0", "1", "0", "0")] * flagged
    jobs = [j for j in lines if j not in early]
    assert len(jobs) == (2 if scene == "bad_lists" else 1)
    assert all(j["error"] == ("1" if scene == "bad_lists" else "0") for j in jobs) and ram == want


def test_a_job_that_never_ends(cases, monkeypatch, tmp_path):
    """The test switch: BUSY stays until ABORT, no error; from the job it names on."""
    name, full, rom, ptr, blob = next(c for c in cases if c[0].startswith("bad_lists"))
    f, log = tmp_path / "scene.sfc", tmp_path / "log.csv"
    f.write_bytes(full)
    switches(monkeypatch, SFX_LOG=str(log), SFX_TEST_NEVER_ENDS="0")
    e = emu.Emu(f)
    e.frames(2)
    for _ in range(605):                    # scene_boot's bound is 600 frames, then ABORT
        e.frames(1)
    assert e.read(emu.WRAM, RESULT, 3) == bytes((3, 0, 0)) and not log.exists()
    monkeypatch.setenv("SFX_TEST_NEVER_ENDS", "1")
    e = emu.Emu(f)
    e.frames(20)
    assert e.read(emu.WRAM, RESULT, 3) == bytes((1, 0x40, 1))
