"""The SuperForge FX cart in the allocator, the build tools and the harness.

runtime: ~5 s - pure Python: no emulator, no ROM build.

docs/notes/sffx.md. What is held here:
  * cart = "sffx": header bytes, the register window, the chip-data address;
  * claims.sffx_ram: where each kind goes, and what does not fit;
  * the refusals: other coprocessors, sram, mtap, FastROM - and MSU-1 composing;
  * the cart RAM rule: a store to that RAM outside the feature is a finding;
  * SlowROM: a FastROM header and a store of anything but 0 to $420D are refused;
  * finish.py's image sizes, and the harness's core check.
"""
import copy
import dataclasses
import re
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
for d in ("tests", "vendor", "tools", "allocator"):
    sys.path.insert(0, str(SUPERFORGE / d))

import no_literals  # noqa: E402
import sffx_core  # noqa: E402
from allocate import AllocationError, main as allocate_main  # noqa: E402
from schemas import SchemaError  # noqa: E402
from sffx.finish import finish  # noqa: E402
from test_msu1_claim import MSU, SUB, compose, emitted, feature  # noqa: E402

CART = 'cart = "sffx"\n'
X = SUB.raw["sffx"]


def ram(name, kind, **kw):
    return f'[[claims.sffx_ram]]\nname = "{name}"\nkind = "{kind}"\n' + "".join(
        f"{k} = {str(v).lower()}\n" for k, v in kw.items())


def cart(tmp_path, *bodies, extra=()):
    fs = [feature(tmp_path, "fx", CART + "".join(bodies)), *extra]
    return compose(tmp_path, fs, [("s", [])], [f.name for f in fs])


def globals_inc(tmp_path, alloc):
    out, m = emitted(tmp_path, alloc)
    return (out / "engine_state_globals.inc").read_text(), m


def test_header_window_and_chip_data_address(tmp_path):
    text, m = globals_inc(tmp_path, cart(tmp_path))
    for line in ("SF_CART_SFFX = 1", "SF_HDR_MAP_MODE = $20", "SF_HDR_CART_TYPE = $F4", "SF_HDR_SUBTYPE = $53",
                 "SF_HDR_XRAM_SIZE = $07", "SF_HDR_MEMSEL = 0", "SF_SFFX_DATA = $080000",
                 "SF_SFFX_DATA_LONG = $C80000", f"SF_SFFX_MAX_TRIANGLES = {X['max_triangles']}"):
        assert line in text, line
    assert [0x7000, 0x73FF] in m["spaces"]["io_allowed"]


SAVE = ram("sav", "data", bytes=64, battery=True)


def test_a_game_cannot_save_yet(tmp_path):
    """The firmware would write the frame stores to the card all through play: refused, with the reason."""
    with pytest.raises(AllocationError, match="'sav' .*cannot save yet.*writes the card all through play"):
        cart(tmp_path, SAVE)


@pytest.fixture
def save_works(monkeypatch):
    """As it will be once the firmware keeps to the first save_bytes."""
    monkeypatch.setitem(X, "save_works", True)


def test_a_battery_claim_changes_the_cart_type(tmp_path, save_works):
    text, _ = globals_inc(tmp_path, cart(tmp_path, ram("sav", "data", bytes=64, battery=True)))
    assert "SF_HDR_CART_TYPE = $F5" in text


def test_placement(tmp_path, save_works):
    alloc = cart(tmp_path, ram("fr", "frames"), ram("ls", "list", bytes=2048), ram("big", "data", bytes=30000),
                 ram("tb", "tables", bytes=4096, buffers=2), ram("sav", "data", bytes=512, battery=True))
    p = {q.name: q for q in alloc.globals_map if q.cls == "sffx_ram"}
    assert (p["fr"].start, p["fr"].size) == (0x8000, 0x10000)        # the chip's choice
    assert p["sav"].end <= X["save_bytes"]
    for q in p.values():
        assert q.name == "fr" or q.start // 0x10000 == (q.end - 1) // 0x10000, q
        assert all(q is o or q.end <= o.start or o.end <= q.start for o in p.values())
    text, _ = globals_inc(tmp_path, alloc)
    at = p["ls"].start
    assert f"ES_X_LS_LONG = ${0x700000 + at:06X}" in text and f"ES_X_LS_PTR = ${0x1000000 + at:08X}" in text


@pytest.mark.parametrize("bodies,match", [
    ([ram("a", "data", bytes=0x7000), ram("b", "data", bytes=0x7000), ram("c", "data", bytes=0x7000)], "does not fit"),
    ([ram("a", "data", bytes=0x8001, battery=True)], "a save covers"),
    ([ram("a", "frames"), ram("b", "frames")], "one pair of frame stores"),
])
def test_what_does_not_fit(tmp_path, save_works, bodies, match):
    with pytest.raises(AllocationError, match=match):
        cart(tmp_path, *bodies)


@pytest.mark.parametrize("body,match", [
    (ram("a", "frames", bytes=100), "declare neither"), (ram("a", "data"), "bytes > 0"),
    (ram("a", "list", bytes=100), "8-byte commands"), (ram("a", "list", bytes=64, battery=True), "kind=data only"),
    (ram("a", "data", bytes=64, buffers=2), "list and tables"), (ram("a", "stack", bytes=64), "kind must be"),
])
def test_schema_refusals(tmp_path, body, match):
    with pytest.raises(SchemaError, match=match):
        feature(tmp_path, "fx", CART + body)


@pytest.mark.parametrize("name,body,match", [
    ("gs", '[[claims.gsu_ram]]\nname = "i"\nkind = "data"\nbytes = 1024\n', "one coprocessor per cart"),
    ("sa", 'cart = "sa1"\n', "more than one board"),
    ("sv", '[[claims.sram]]\nname = "s"\nbytes = 64\n', "cannot save yet"),
    ("mtap", "", "power rule"),
])
def test_what_cannot_sit_beside_it(tmp_path, name, body, match):
    with pytest.raises(AllocationError, match=match):
        cart(tmp_path, extra=[feature(tmp_path, name, body)])


def test_its_ram_needs_the_cart(tmp_path):
    with pytest.raises(AllocationError, match="not a SuperForge FX cart"):
        compose(tmp_path, [feature(tmp_path, "a", ram("r", "data", bytes=64))], [("s", [])], ["a"])


def test_msu1_sits_beside_it(tmp_path):
    _, m = globals_inc(tmp_path, cart(tmp_path, extra=[feature(tmp_path, "msu", MSU)]))
    assert [0x2000, 0x2007] in m["spaces"]["io_allowed"] and [0x7000, 0x73FF] in m["spaces"]["io_allowed"]


@pytest.mark.parametrize("key,value", [("snes_memsel", 1), ("map_mode", 0x30)])
def test_fastrom_is_refused(tmp_path, monkeypatch, key, value):
    raw = copy.deepcopy(SUB.raw)
    raw["sffx"][key] = value
    import test_msu1_claim
    monkeypatch.setattr(test_msu1_claim, "SUB", dataclasses.replace(SUB, raw=raw))
    with pytest.raises(AllocationError, match="FastROM"):
        cart(tmp_path)


# ---- the cart RAM rule ---------------------------------------------------------------

STORES = ["    sta f:ES_X_SFX_LIST_LONG, x", "lab: stz a:ES_X_SAVE", "    mvn #$7E, #ES_X_SAVE_BANK",
          "    inc a:ES_X_SAVE + 2"]
READS = ["    lda f:ES_X_SFX_LIST_LONG, x", "    mvn #ES_X_SAVE_BANK, #$7E", "    ldy #ES_X_SAVE   ; sta ES_X_SAVE",
         "    sta f:ES_SFX_SHADOW_LONG, x"]


def test_a_store_to_cart_ram_outside_the_feature_is_a_finding(tmp_path):
    f = tmp_path / "scene.asm"
    found = no_literals.scan_sffx_ram_writes(f, STORES + READS)
    assert [x.line_no for x in found] == [1, 2, 3, 4]
    own = SUPERFORGE / "engine/features/sffx/sffx.asm"
    assert no_literals.scan_sffx_ram_writes(own, STORES) == []


def test_the_gate_itself_reports_it(tmp_path):
    """Through no_literals' own entry point, on the demo's map."""
    out = tmp_path / "map"
    assert allocate_main(["--game", str(SUPERFORGE / "game/sffx_hall"), "--features-dir",
                          str(SUPERFORGE / "engine/features"), "--out", str(out)]) in (0, None)
    f = tmp_path / "scene.asm"
    f.write_text(STORES[0] + "\n")
    r = subprocess.run([sys.executable, str(SUPERFORGE / "allocator/no_literals.py"), "--map",
                        str(out / "symbol_map.json"), "--partial-files", str(f)], capture_output=True, text=True)
    assert r.returncode == 1 and "[sffx-ram]" in r.stderr


# ---- SlowROM, always -------------------------------------------------------------------

FAST = ["    lda #1\n    sta a:$420D", "    lda #$01\n    .a8\nlab: sta $420D", "    ldx #1\n    stx a:$420D",
        "FAST = $4200 + 13\n    lda #1\n    sta a:FAST", "    lda z:ES_X\n    sta a:$420D", "    lda #0\n    ora #1\n    sta a:$420D",
        "    lda #MEMSEL_VALUE\n    sta a:$420D", "    lda #1\n    tsb a:$420D", "    inc a:$420D",
        "    .a16\n    lda #$0100\n    sta a:$420C", "    lda #$4200\n    tcd\n    lda #1\n    sta z:$0D",
        "    lda #1\n    sta a:$420D       ; REG-LINT: ok $420D -- faster"]
SLOW = ["    stz a:$420D", "    lda #0\n    sta a:$420D", "    ldy #$00\n    sty $420D", "    .a8\n    lda #1\n    sta a:$420C",
        "    lda a:$420D", "    lda #1            ; sta a:$420D"]


@pytest.fixture(scope="module")
def hall_map(tmp_path_factory):
    out = tmp_path_factory.mktemp("map")
    assert allocate_main(["--game", str(SUPERFORGE / "game/sffx_hall"), "--features-dir",
                          str(SUPERFORGE / "engine/features"), "--out", str(out)]) in (0, None)
    return out / "symbol_map.json"


def test_a_store_of_anything_but_0_to_memsel_is_a_finding(tmp_path, hall_map):
    raw, f = no_literals.load_map(hall_map)[2], tmp_path / "scene.asm"
    for text in FAST:
        found = no_literals.scan_sffx_memsel(f, text.splitlines(), raw)
        assert [(x.cls, x.line_no) for x in found] == [("sffx-slowrom", len(text.splitlines()))], text
    for text in SLOW:
        assert no_literals.scan_sffx_memsel(f, text.splitlines(), raw) == [], text
    other = {"spaces": {"io_allowed": [r for r in raw["spaces"]["io_allowed"] if r != X["io"]]}}
    assert no_literals.scan_sffx_memsel(f, FAST[0].splitlines(), other) == []       # another cart may


def test_the_gate_itself_refuses_a_fast_memsel(tmp_path, hall_map):
    """Through no_literals' own entry point, and an override comment does not help."""
    for n, text in enumerate((FAST[0], FAST[-1])):
        f = tmp_path / f"scene{n}.asm"
        f.write_text(text + "\n")
        r = subprocess.run([sys.executable, str(SUPERFORGE / "allocator/no_literals.py"), "--map", str(hall_map),
                            "--partial-files", str(f)], capture_output=True, text=True)
        assert r.returncode == 1 and "[sffx-slowrom]" in r.stderr, r.stderr


@pytest.mark.parametrize("kind", [0xF4, 0xF5])
def test_a_fastrom_header_is_refused(tmp_path, kind):
    """By finish.py, which every image passes through; the file stays as it was."""
    b = bytearray(0x80000)
    b[0x7FBF], b[0x7FD5], b[0x7FD6], b[0x7FDA] = 0x53, 0x30, kind, 0x33
    p = tmp_path / "fast.sfc"
    p.write_bytes(b)
    tool = [sys.executable, str(SUPERFORGE / "tools/sffx/finish.py"), str(p)]
    r = subprocess.run(tool, capture_output=True, text=True)
    assert r.returncode == 1 and "says FastROM" in r.stderr and p.read_bytes() == bytes(b)
    b[0x7FD5] = 0x20
    p.write_bytes(b)
    assert subprocess.run(tool, capture_output=True, text=True).returncode == 0 and p.read_bytes()[0x7FD5] == 0x20


# ---- the image and the core -------------------------------------------------------------


@pytest.mark.parametrize("linked,tail,size,byte", [
    (0x80000, 0, 1 << 19, 9), (0x80001, 0, 1 << 20, 10), (0x90000, 5, 8 << 20, 13), (0x90000, (4 << 20) + 1, 12 << 20, 14)])
def test_finished_image_sizes(linked, tail, size, byte):
    out = finish(bytes(linked), b"T" * tail)
    assert len(out) == size and out[0x7FD7] == byte
    assert out[4 << 20:][:tail] == b"T" * tail


def test_a_12_mb_image_gets_its_checksum(tmp_path):
    """The largest size is no power of two: the last 4 MB count twice."""
    b = bytearray(0x90000)
    b[0x7FC0:0x7FD5] = b"LARGE".ljust(21)
    b[0x7FBF], b[0x7FD5], b[0x7FD6], b[0x7FDA] = 0x53, 0x20, 0xF4, 0x33
    p = tmp_path / "large.sfc"
    p.write_bytes(finish(bytes(b), bytes(4 << 20) + b"\x07" * 1000))
    r = subprocess.run([sys.executable, str(SUPERFORGE / "tools/fix_checksum.py"), str(p)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = p.read_bytes()
    got = int.from_bytes(out[0x7FDE:0x7FE0], "little")
    whole = out + out[8 << 20:]                         # as a 16 MB window shows it
    assert len(whole) == 16 << 20 and sum(whole) & 0xFFFF == got
    assert int.from_bytes(out[0x7FDC:0x7FDE], "little") == got ^ 0xFFFF


def test_an_image_too_large_is_refused():
    with pytest.raises(SystemExit, match="12 MB"):
        finish(bytes(0x80000), bytes((8 << 20) + 1))


OURS = {0x7FB2: b"SFXD", 0x7FBD: b"\x07", 0x7FBF: b"\x53", 0x7FD5: b"\x20", 0x7FD6: b"\xF4", 0x7FDA: b"\x33"}


def fake_rom(tmp_path, **other):
    """A header of ours, or with one byte of it another: at_7FD6=b"..."."""
    b = bytearray(0x8000)
    for at, v in {**OURS, **{int(k[3:], 16): v for k, v in other.items()}}.items():
        b[at:at + len(v)] = v
    p = tmp_path / "x.sfc"
    p.write_bytes(b)
    return p


def test_a_cart_is_ours_only_if_all_of_its_header_agrees(tmp_path):
    ours = lambda **k: sffx_core.is_sffx_rom(fake_rom(tmp_path, **k))
    assert ours() and ours(at_7FD6=b"\xF5")                      # without and with a battery
    for kind in (0x17, 0x18, 0x15, 0x00, 0xF3, 0xF6):            # $17 and $18: our first ROMs
        assert not ours(at_7FD6=bytes([kind])), hex(kind)
    assert not ours(at_7FB2=b"SFGS") and not ours(at_7FBD=b"\x05") and not ours(at_7FBF=b"\x10")
    assert not ours(at_7FD5=b"\x30") and not ours(at_7FD5=b"\x21") and not ours(at_7FDA=b"\x01")


def test_the_harness_refuses_a_core_without_the_chip(tmp_path, monkeypatch):
    plain, chip = tmp_path / "plain.so", tmp_path / "chip.so"
    plain.write_bytes(b"\x7fELF an older chip core: SuperForge FX, floor-no-dma")
    chip.write_bytes(b"\x7fELF ... SuperForge FX (cart type $F4) ...")
    rom = fake_rom(tmp_path)
    monkeypatch.setenv("SF_SFFX_CORE", str(chip))
    sffx_core.require(rom, chip)
    sffx_core.require(fake_rom(tmp_path, at_7FBF=b"\0"), plain)      # another cart: any core
    rom = fake_rom(tmp_path)
    with pytest.raises(sffx_core.SffxCoreError, match="does not have the chip.*" + chip.name):
        sffx_core.require(rom, plain)
    assert sffx_core.child_env()["SF_MESEN_CORE"] == str(chip)
    monkeypatch.setenv("SF_SFFX_CORE", str(tmp_path / "absent.so"))
    with pytest.raises(sffx_core.SffxCoreError, match="does not exist.*make sffx-core"):
        sffx_core.require(rom, plain)
    monkeypatch.setenv("SF_SFFX_CORE", str(plain))
    with pytest.raises(sffx_core.SffxCoreError, match="without the SuperForge FX chip"):
        sffx_core.core_path()


def test_a_test_asks_for_the_core_through_sffx_need():
    """There the lack of it is a skip; asked for directly it is four red tests for everybody who
    has not run `make sffx-core`, or has no vendor/sffx_chip (twice on 2026-12-25)."""
    direct = [p.name for p in sorted((SUPERFORGE / "tests").glob("test_*.py"))
              if p.name != Path(__file__).name and "env=sffx_core." in p.read_text()]
    assert direct == [], f"use sffx_need.child_env: {direct}"


def test_allocator_linker_harness_and_emulator_mean_the_same_cart(tmp_path):
    """The identity is written down in five places. Here the engine's own header is assembled and
    linked, as a game's is, and its bytes are held against what the others look for."""
    text, _ = globals_inc(tmp_path, cart(tmp_path))
    (tmp_path / "globals.inc").write_text(text)
    (tmp_path / "x.asm").write_text(
        '.p816\n.include "globals.inc"\n.include "header.inc"\n.segment "CODE"\nRESET:\nNMI:\nNMI_STUB: rti\n')
    rom = tmp_path / "x.sfc"
    vrom = SUPERFORGE / "vendor/rom"
    subprocess.run(["ca65", "-I", str(tmp_path), "-I", str(vrom), "-o", str(tmp_path / "x.o"), str(tmp_path / "x.asm")],
                   check=True, capture_output=True, text=True)
    subprocess.run(["ld65", "-C", str(vrom / "sffx.cfg"), "-o", str(rom), str(tmp_path / "x.o")],
                   check=True, capture_output=True, text=True)
    b = rom.read_bytes()
    assert sffx_core.is_sffx_rom(rom)
    game = dict(code=b[0x7FB2:0x7FB6].decode(), xram=b[0x7FBD], sub=b[0x7FBF], map=b[0x7FD5], kind=b[0x7FD6])

    chip = SUPERFORGE / "vendor/sffx_chip"
    if not (chip / "build.sh").is_file():
        pytest.skip("vendor/sffx_chip is not in this tree: no emulator to compare with")
    patch = "\n".join(l for l in (chip / "mesen/sfx_core_edits.patch").read_text().splitlines() if l.startswith("+"))
    num = lambda name: [int(v, 0) for v in re.findall(rf"_cartInfo\.{name} == (0x[0-9A-F]+|\d+)", patch)]
    assert re.findall(r'GetGameCode\(\) == "(\w+)"', patch) == [game["code"]]
    assert num("ExpansionRamSize") == [game["xram"]] and num("CartridgeType") == [game["sub"]]
    assert num("MapMode") == [game["map"]]
    assert num("RomType") == [game["kind"], X["cart_type_battery"], X["cart_type_battery"]] and game["kind"] == X["cart_type"]
    # the chip's own test cartridges
    inc = (chip / "snes/sfx.inc").read_text()
    header = [int(v, 16) for v in re.findall(r"^\s*\.byte \$([0-9A-F]{2})\s", inc, re.M)]
    assert header[:4] == [game["xram"], game["sub"], game["map"], game["kind"]]
    # and how a core that knows this cart is told from one that does not
    mark = sffx_core._MARK.decode()
    assert f"${game['kind']:02X}" in mark and mark in patch and mark in (chip / "build.sh").read_text()

