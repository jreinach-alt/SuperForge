"""The `gsu_ram` claim class: SuperFX Game Pak RAM placement, refusals, header.

What the class owns (docs/notes/gsu.md):
  * screens sized from geometry, every buffer on a 1 KB boundary (SCBR);
  * `snes_window` claims inside the first 8 KB;
  * the SuperFX header derivation ($FFD5 $20, $FFD6 $14, $FFBD size); a
    data claim that declares `battery = true` makes it $15 (ROM + GSU + RAM
    + battery), the only type a cart writes back to storage;
  * refusal beside `sram`; the GSU I/O window granted only to GSU carts;
  * no_literals: a hand-written $70xxxx literal inside a claim is a finding.
"""
import json
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "allocator"))

from allocate import (AllocationError, allocate, emit,  # noqa: E402
                      gsu_header_bytes)
from schemas import (SchemaError, StateDecl, load_feature,  # noqa: E402
                     load_manifest, load_substrate)
import no_literals  # noqa: E402

SUB = load_substrate(SUPERFORGE / "allocator" / "substrate.toml")
NO_STATE = StateDecl((), {})


def feature(tmp_path, name, body=""):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "feature.toml").write_text(f'name = "{name}"\nrole = "feature"\n{body}')
    return load_feature(d / "feature.toml", SUB)


def manifest(tmp_path, text):
    p = tmp_path / "game.toml"
    p.write_text(text)
    return load_manifest(p)


SCREEN = ('[[claims.gsu_ram]]\nname = "canvas"\nkind = "screen"\n'
          'height = 128\ncolors = 16\nbuffers = 2\n')
CODE = ('[[claims.gsu_ram]]\nname = "code"\nkind = "data"\nbytes = 3000\n'
        'snes_window = true\n')


def one(tmp_path, body, name="gs"):
    f = feature(tmp_path, name, body)
    man = manifest(tmp_path, f'[[scene]]\nid = "a"\nfeatures = ["{name}"]\n')
    return allocate(SUB, {name: f}, NO_STATE, man)


def test_screen_size_is_derived_and_buffers_are_kb_aligned(tmp_path):
    alloc = one(tmp_path, CODE + SCREEN)
    ps = {p.name: p for p in alloc.globals_map if p.cls == "gsu_ram"}
    assert ps["canvas"].size == 2 * 256 * 128 * 4 // 8 == 32768
    assert ps["canvas"].start % 1024 == 0
    assert ps["code"].end <= 0x2000
    assert ps["code"].end <= ps["canvas"].start or ps["canvas"].end <= ps["code"].start


def test_emission_scbr_scmr_and_header(tmp_path):
    alloc = one(tmp_path, CODE + SCREEN)
    emit(alloc, tmp_path / "out")
    ginc = (tmp_path / "out" / "engine_state_globals.inc").read_text()
    canvas = next(p for p in alloc.globals_map if p.name == "canvas")
    assert f"ES_G_CANVAS_SCBR0 = ${canvas.start // 1024:02X}" in ginc
    assert f"ES_G_CANVAS_SCBR1 = ${(canvas.start + 16384) // 1024:02X}" in ginc
    assert "ES_G_CANVAS_SCMR = $01" in ginc          # 16 colours, height 128
    assert "ES_G_CANVAS_BUF_BYTES = 16384" in ginc
    assert "ES_G_CANVAS_COL_TILES = 16" in ginc
    assert "ES_G_CODE_LONG = $70" in ginc
    assert "SF_HDR_CART_TYPE = $14" in ginc
    assert "SF_HDR_MAP_MODE = $20" in ginc
    # top of demand > 32 KB -> 64 KB chip, 2^6 KB
    assert "SF_HDR_XRAM_SIZE = $06" in ginc


def test_battery_claim_makes_the_header_15(tmp_path):
    body = CODE + ('[[claims.gsu_ram]]\nname = "log"\nkind = "data"\n'
                   'bytes = 1024\nbattery = true\n')
    alloc = one(tmp_path, body)
    hdr = gsu_header_bytes(alloc.globals_map, SUB)
    assert hdr["cart_type"] == 0x15 and hdr["battery"]
    emit(alloc, tmp_path / "out")
    ginc = (tmp_path / "out" / "engine_state_globals.inc").read_text()
    assert "SF_HDR_CART_TYPE = $15" in ginc
    sm = json.loads((tmp_path / "out" / "symbol_map.json").read_text())
    log = next(p for p in sm["globals"] if p["sym"] == "ES_G_LOG")
    assert log.get("battery") is True
    code = next(p for p in sm["globals"] if p["sym"] == "ES_G_CODE")
    assert "battery" not in code, "the key appears only where declared"


def test_no_battery_claim_keeps_14(tmp_path):
    alloc = one(tmp_path, CODE)
    hdr = gsu_header_bytes(alloc.globals_map, SUB)
    assert hdr["cart_type"] == 0x14 and not hdr["battery"]


def test_battery_refused_on_a_screen(tmp_path):
    with pytest.raises(SchemaError, match="battery"):
        feature(tmp_path, "gs", SCREEN + "battery = true\n")


@pytest.mark.parametrize("h,c,bits", [(128, 4, 0x00), (160, 16, 0x05),
                                      (192, 256, 0x23)])
def test_scmr_encoding(tmp_path, h, c, bits):
    body = (f'[[claims.gsu_ram]]\nname = "s"\nkind = "screen"\n'
            f'height = {h}\ncolors = {c}\n')
    alloc = one(tmp_path, body)
    emit(alloc, tmp_path / "out")
    ginc = (tmp_path / "out" / "engine_state_globals.inc").read_text()
    assert f"ES_G_S_SCMR = ${bits:02X}" in ginc


def test_small_demand_derives_32k(tmp_path):
    alloc = one(tmp_path, CODE)
    assert gsu_header_bytes(alloc.globals_map, SUB)["xram_size"] == 5


def test_no_gsu_claims_emits_nothing(tmp_path):
    alloc = one(tmp_path, '[[claims.dp]]\nname = "x"\nbytes = 2\n')
    emit(alloc, tmp_path / "out")
    ginc = (tmp_path / "out" / "engine_state_globals.inc").read_text()
    assert "SF_HDR_XRAM_SIZE" not in ginc and "ES_G_" not in ginc
    jmap = json.loads((tmp_path / "out" / "symbol_map.json").read_text())
    assert [0x3000, 0x34FF] not in jmap["spaces"]["io_allowed"]


def test_io_window_granted_only_with_a_claim(tmp_path):
    alloc = one(tmp_path, CODE)
    emit(alloc, tmp_path / "out")
    jmap = json.loads((tmp_path / "out" / "symbol_map.json").read_text())
    assert [0x3000, 0x34FF] in jmap["spaces"]["io_allowed"]


def test_refuses_beside_sram(tmp_path):
    with pytest.raises(AllocationError, match="sram"):
        one(tmp_path, CODE + '[[claims.sram]]\nname = "sv"\nbytes = 64\n')


def test_refuses_overflow(tmp_path):
    big = ('[[claims.gsu_ram]]\nname = "s"\nkind = "screen"\n'
           'height = 192\ncolors = 256\nbuffers = 2\n')   # 96 KB
    with pytest.raises(AllocationError, match="does not fit"):
        one(tmp_path, big)


def test_refuses_window_overflow(tmp_path):
    body = ('[[claims.gsu_ram]]\nname = "w"\nkind = "data"\nbytes = 9000\n'
            'snes_window = true\n')
    with pytest.raises(AllocationError, match="snes_window"):
        one(tmp_path, body)


def test_refuses_unaligned_pinned_screen(tmp_path):
    body = SCREEN + 'at = 0x100\n'
    with pytest.raises(AllocationError, match="boundary"):
        one(tmp_path, body)


@pytest.mark.parametrize("bad,match", [
    ('kind = "screen"\nheight = 100\ncolors = 16\n', "height"),
    ('kind = "screen"\nheight = 128\ncolors = 8\n', "colors"),
    ('kind = "screen"\nheight = 128\ncolors = 16\nbytes = 4\n', "derived"),
    ('kind = "data"\nbytes = 4\nheight = 128\n', "screen only"),
    ('kind = "bitmap"\nbytes = 4\n', "kind"),
])
def test_schema_refusals(tmp_path, bad, match):
    with pytest.raises(SchemaError, match=match):
        feature(tmp_path, "gs", f'[[claims.gsu_ram]]\nname = "x"\n{bad}')


def test_no_literals_flags_long_literal(tmp_path):
    alloc = one(tmp_path, CODE)
    emit(alloc, tmp_path / "out")
    jmap = json.loads((tmp_path / "out" / "symbol_map.json").read_text())
    p = next(x for x in jmap["globals"] if x["class"] == "gsu_ram")
    hit = no_literals._allocated_hit(0x700000 + p["start"] + 4, jmap["globals"])
    assert hit and "ES_G_CODE" in hit
    # the bare 16-bit form is deliberately NOT a finding (see no_literals)
    assert no_literals._allocated_hit(p["start"] + 0x200, jmap["globals"]) is None


def _scan(path, jmap):
    io = [tuple(r) for r in jmap["spaces"]["io_allowed"]]
    return no_literals.scan_file(path, io + no_literals._feature_io(path, jmap),
                                 list(jmap["globals"]), jmap,
                                 no_literals.new_stats())


def test_gsu_port_literal_granted_per_feature_not_per_rail(tmp_path):
    """A rail WITHOUT a GSU scans every engine feature's ASM. The GSU
    runtime's `$3030` write must pass there (its own feature declares a
    gsu_ram claim, so it can never be assembled into a non-GSU cart), while
    the same write in a feature with no gsu_ram claim stays a finding."""
    alloc = one(tmp_path, '[[claims.dp]]\nname = "x"\nbytes = 2\n')
    emit(alloc, tmp_path / "out")
    jmap = json.loads((tmp_path / "out" / "symbol_map.json").read_text())
    assert [0x3000, 0x34FF] not in jmap["spaces"]["io_allowed"]
    assert jmap["spaces"]["gsu_io"] == [0x3000, 0x34FF]
    root = tmp_path / "tree" / "engine" / "features"
    src = "    lda a:$3030\n"
    for name, claims in (("gsu_like", CODE), ("plain", "")):
        d = root / name
        d.mkdir(parents=True)
        (d / "feature.toml").write_text(
            f'name = "{name}"\nrole = "feature"\n{claims}')
        (d / f"{name}.asm").write_text(src)
    ok = _scan(root / "gsu_like" / "gsu_like.asm", jmap)
    bad = _scan(root / "plain" / "plain.asm", jmap)
    assert not [f for f in ok if f.cls == "address"]
    assert [f for f in bad if f.cls == "address"]


def test_gsu_table_survives_the_measured_write_back():
    """allocator/pin_budgets.py (run by `make measure`) regenerates
    substrate.toml from [measured.rebuild] to end of file. A [gsu] table
    placed after it was deleted by the gate run, and every allocation then
    failed on the missing table. It must sit above [measured]."""
    text = (Path(__file__).resolve().parent.parent / "allocator" /
            "substrate.toml").read_text()
    assert 0 <= text.index("\n[gsu]") < text.index("\n[measured]")


# ---- OBJ mode (SCMR HT1:HT0 = 3): a sprite atlas in PLOT's OBJ order -------

OBJ_SCREEN = ('[[claims.gsu_ram]]\nname = "atlas"\nkind = "screen"\n'
              'height = "obj"\nobj_tiles = 128\ncolors = 16\nbuffers = 2\n')


def test_obj_screen_size_scmr_and_buffers(tmp_path):
    alloc = one(tmp_path, CODE + OBJ_SCREEN)
    emit(alloc, tmp_path / "out")
    ginc = (tmp_path / "out" / "engine_state_globals.inc").read_text()
    atlas = next(p for p in alloc.globals_map if p.name == "atlas")
    assert atlas.size == 2 * 128 * 32 == 8192         # 128 4bpp tiles x 2
    assert atlas.start % 1024 == 0
    # HT1 (bit 5) + HT0 (bit 2) = OBJ mode, MD = 1 (16 colours)
    assert "ES_G_ATLAS_SCMR = $25" in ginc
    assert "ES_G_ATLAS_BUF_BYTES = 4096" in ginc
    assert "ES_G_ATLAS_OBJ_TILES = 128" in ginc
    assert f"ES_G_ATLAS_SCBR0 = ${atlas.start // 1024:02X}" in ginc
    assert f"ES_G_ATLAS_SCBR1 = ${(atlas.start + 4096) // 1024:02X}" in ginc


def test_obj_screen_4_colours_refused(tmp_path):
    """F7: OBJ tiles are 4bpp only. A 4-colour OBJ-mode screen plots 2bpp
    tiles that no OAM entry can name, so the allocator refuses it."""
    body = OBJ_SCREEN.replace("colors = 16", "colors = 4").replace(
        "buffers = 2", "buffers = 1")
    with pytest.raises(SchemaError, match="16 colours"):
        one(tmp_path, body)


@pytest.mark.parametrize("bad,match", [
    ('height = "obj"\ncolors = 256\nobj_tiles = 128\n', "16 colours"),
    # F7: 2bpp tiles OAM cannot name (OBJ is 4bpp only)
    ('height = "obj"\ncolors = 4\nobj_tiles = 128\n', "16 colours"),
    ('height = "obj"\ncolors = 16\n', "obj_tiles"),
    ('height = "obj"\ncolors = 16\nobj_tiles = 24\n', "obj_tiles"),
    ('height = "obj"\ncolors = 16\nobj_tiles = 528\n', "511"),
    ('height = 128\ncolors = 16\nobj_tiles = 128\n', "only"),
    ('height = "obj"\ncolors = 16\nobj_tiles = 16\nbuffers = 2\n', "whole KB"),
    ('height = "tall"\ncolors = 16\n', "height"),
])
def test_obj_schema_refusals(tmp_path, bad, match):
    with pytest.raises(SchemaError, match=match):
        feature(tmp_path, "gs", f'[[claims.gsu_ram]]\nname = "x"\n'
                                f'kind = "screen"\n{bad}')
