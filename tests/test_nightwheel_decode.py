"""test_nightwheel_decode.py — the check whose result comes back as a save file.

build/nightwheel_check_usb.sfc is run by a machine over the cart's USB link, with nobody
at the screen. Held here: that the cart will save it (the header), that it says "started"
at once and "whole" only at the end, that the save decodes to what happened — on the
stock emulator, with a tile slipped on purpose, and on the emulator that plays the
console's board — and that a damaged save is no result.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import nightwheel_decode as D  # noqa: E402

BUILD = ROOT / "build"
CART_CORE = Path(os.environ.get("SF_SA1_CART_CORE", ROOT / "tools/Mesen/MesenCore-sa1cart.so"))
PROBE = """
import sys
sys.path[:0] = [sys.argv[1] + "/vendor", sys.argv[1] + "/tests"]
import json
import machine as M
from mesen_runner import MemoryType as T
rom, out, before, frames = sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
m = M.Machine(rom)
if before:
    m.write_bytes(T.SnesSaveRam, 0, open(before, "rb").read())
seen = []
for f in range(0, frames, 20):
    m.advance(20)
    magic = bytes(m.read_bytes(T.SnesSaveRam, 0x3900, 8)).decode("latin1")
    if not seen or seen[-1][1] != magic:
        seen.append((f + 20, magic))
open(out, "wb").write(bytes(m.read_region(T.SnesSaveRam)))
print("SEEN " + json.dumps(seen))
m.close()
"""


def run(tmp_path, rom="nightwheel_check_usb", cart=False, before="", frames=900):
    path = BUILD / f"{rom}.sfc"
    assert path.exists(), f"{path} is not built — run `make nightwheel_diag` first"
    env = dict(os.environ)
    if cart:
        if not CART_CORE.exists():
            pytest.skip(f"{CART_CORE} is not built (vendor/mesen_patches/README.md, 'The SA-1 cart rule')")
        env.update(SF_MESEN_CORE=str(CART_CORE), SF_SA1_CART="3")
    out = tmp_path / f"{rom}{'_cart' if cart else ''}{'_again' if before else ''}.srm"
    r = subprocess.run([sys.executable, "-c", PROBE, str(ROOT), str(path), str(out), str(before), str(frames)],
                       capture_output=True, text=True, timeout=1200, env=env)
    line = next((x for x in r.stdout.splitlines() if x.startswith("SEEN ")), None)
    assert line, r.stdout[-400:] + r.stderr[-800:]
    return out, json.loads(line[5:])


@pytest.mark.parametrize("rom", ["nightwheel_check_usb", "nightwheel_show_usb"])
def test_the_cart_will_save_it(rom):
    """chipset $35 = SA-1, RAM, battery; $05 = 32 KiB. The show itself stays $34"""
    head = (BUILD / f"{rom}.sfc").read_bytes()[0x7FD5:0x7FD9]
    assert head[:2] == b"\x23\x35" and head[3] == 5
    assert (BUILD / "nightwheel.sfc").read_bytes()[0x7FD6] == 0x34


def test_a_sound_board_reads_as_no_fault(tmp_path):
    out, seen = run(tmp_path)
    c, notes = D.read(out.read_bytes())
    assert [w.wrong for w in c.ways] == [0] * 6 and c.passes == 8 and c.end == 0 and not notes
    assert "NO FAULT" in D.verdict(c)[1]
    assert [s[1] for s in seen if s[1].startswith("NW")] == ["NWBUSY-1", "NWCHECK1"]
    assert seen[-1][0] <= 13 * 60, f"whole only by frame {seen[-1][0]}"


def test_a_slipped_tile_is_told_from_the_fault(tmp_path):
    c, _ = D.read(run(tmp_path, "nightwheel_check_usb_slip")[0].read_bytes())
    way = c.ways[3]
    assert (way.wrong, way.first, way.place) == (8 * (416 - 5 * 7), 7, 7 * 16)
    assert D.known().index(way.got) == 6 * 16, "what came is the tile before it"
    assert "CANNOT KEEP UP" in D.verdict(c)[1].upper()


def test_the_consoles_board_reads_as_the_fault_and_a_second_run_counts(tmp_path):
    first, _ = run(tmp_path, cart=True)
    c, notes = D.read(first.read_bytes())
    ok, says = D.verdict(c)
    assert ok and "FAULT FOUND AS PREDICTED" in says and not notes
    assert D.main([str(first)]) == 0
    again, seen = run(tmp_path, cart=True, before=first)
    assert seen[0][1] == "NWBUSY-1", "the old result stood after the new run had begun"
    assert D.read(again.read_bytes())[0].run == c.run + 1


@pytest.fixture(scope="module")
def whole():
    """a save as the ROM would leave it, built here from the layout"""
    b = bytearray(D.BLOCK)
    b[:8], b[8], b[16] = D.MAGIC, D.FORMAT, 8
    for at, v in ((10, 3), (12, D.BLOCK), (20, 416)):
        b[at:at + 2] = v.to_bytes(2, "little")
    for k in range(3):
        for i, v in enumerate((1280, 256, 0x1F00, 1, 4096)):
            b[24 + 10 * k + 2 * i:26 + 10 * k + 2 * i] = v.to_bytes(2, "little")
    for at, v in zip((96, 98), D.sums(b[:96])):
        b[at:at + 2] = v.to_bytes(2, "little")
    save = bytearray(b"\xFF" * D.SAVE_BYTES)
    for at in D.COPIES:
        save[at:at + D.BLOCK] = b
    return bytes(save)


def test_every_single_damaged_byte_is_seen(whole):
    assert D.verdict(D.read(whole)[0])[0] and not D.read(whole)[1]
    for i in range(D.BLOCK):
        hurt = bytearray(whole)
        hurt[D.COPIES[0] + i] ^= 0x10
        c, notes = D.read(bytes(hurt))              # the other copy still reads
        assert c.run == 3 and notes, f"byte {i}"
        hurt[D.COPIES[1] + i] ^= 0x10
        with pytest.raises(D.NoResult):
            D.read(bytes(hurt))


@pytest.mark.parametrize("name,entry,end", [
    ("dead", rb"\xA9(..)\x8D\x03\x22", 1),          # the reset vector's handler
    ("lost", rb"\x8D\x0E\x35\xA9(..)\x20", 2)])      # the picture job
def test_a_chip_that_hangs_ends_the_run_too(tmp_path, monkeypatch, name, entry, end):
    """`bra *` planted where the SA-1 starts, or where it draws: nobody is there to
    switch it off, so the ROM has to say so by itself"""
    import re
    rom = bytearray((BUILD / "nightwheel_check_usb.sfc").read_bytes())
    at = int.from_bytes(re.findall(entry, bytes(rom[:0x8000]), re.S)[-1], "little") - 0x8000
    rom[at:at + 2] = b"\x80\xFE"
    (tmp_path / f"{name}.sfc").write_bytes(rom)
    monkeypatch.setattr(sys.modules[__name__], "BUILD", tmp_path)
    c, _ = D.read(run(tmp_path, name, frames=1700)[0].read_bytes())
    ok, says = D.verdict(c)
    assert c.end == end and not ok and "SA-1" in says and "CLEAN" not in D.report(c, [])


def test_no_result_is_said_to_be_none(whole, tmp_path):
    busy = bytearray(whole)
    for at in D.COPIES:
        busy[at:at + 8] = D.BUSY
    for save, says in ((b"\xFF" * D.SAVE_BYTES, "nothing written"), (bytes(busy), "did not finish"),
                       (whole[:8192], "8192 bytes")):
        with pytest.raises(D.NoResult, match=says):
            D.read(save)
    f = tmp_path / "x.srm"
    f.write_bytes(bytes(busy))
    assert D.main([str(f)]) == 2


def test_the_shows_round_reads_right_and_its_save_is_guarded(tmp_path):
    """one hands-off round: every place's tiles in VRAM are the bitmap's, and the pixels
    nightwheel_known.json has; then every byte of the block, damaged in both copies"""
    out, seen = run(tmp_path, "nightwheel_show_usb", frames=5700)
    save = out.read_bytes()
    c, notes = D.read(save)
    same = D.against_known(c, D.known_pictures(0))
    assert same == ["SAME"] * D.SNAPS and not notes, D.show_report(c, notes, same)
    assert D.show_verdict(c, same)[0] and c.late == 0 and c.pictures > 2000 and c.used < 420
    assert {s.buffer & 1 for s in c.snaps} == {0, 1} and sum(s.gear_wrong == 0 for s in c.snaps) >= 3
    assert any(s.drawn > 256 for s in c.snaps) and any(s.buffer >> 8 for s in c.snaps)
    assert [s[1] for s in seen if s[1].startswith("NW")] == ["NWBUSY-2", "NWSHOW-1"]
    assert seen[-1][0] <= 92 * 60, f"whole only by frame {seen[-1][0]}"
    for i in range(D.SHOW_BLOCK):
        hurt = bytearray(save)
        for at in D.COPIES:
            hurt[at + i] ^= 0x04
        with pytest.raises(D.NoResult):
            D.read(bytes(hurt))


def test_the_old_address_reads_as_broken_on_the_consoles_board(tmp_path, monkeypatch):
    """the fault the owner saw, planted again: sa1_cc1_open's $40 back to 0"""
    rom = (BUILD / "nightwheel_show_usb.sfc").read_bytes()
    assert rom.count(b"\xA9\x40\x8D\x34\x22") == 1
    (tmp_path / "old.sfc").write_bytes(rom.replace(b"\xA9\x40\x8D\x34\x22", b"\xA9\x00\x8D\x34\x22"))
    monkeypatch.setattr(sys.modules[__name__], "BUILD", tmp_path)
    c, _ = D.read(run(tmp_path, "old", cart=True, frames=5700)[0].read_bytes())
    ok, says = D.show_verdict(c, D.against_known(c, D.known_pictures(0)))
    assert not ok and says.startswith("BROKEN PICTURES")
    assert c.snaps[4].wrong and c.snaps[4].first == 256, "buffer 0: from tile 256 on"
    assert c.snaps[4].gear_wrong not in (0, 0xFFFF)
