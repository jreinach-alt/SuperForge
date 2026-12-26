"""The SA-1 board in the allocator (docs/notes/sa1.md §2): the `cart` declaration,
the `iram` / `bwram` claim classes, their refusals, the header bytes they
derive, and the literal gate over them.

Header bytes are read out of the BUILT .sfc (the $7FC0 LoROM-layout header
the SA-1 board uses), not out of the allocator's bookkeeping; the plain-board
default is read out of a plain rail's image the same way.

BUILD FIRST: `make sa1_demo microzero` (AGENTS.md).
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "allocator"))

from allocate import AllocationError, allocate, emit  # noqa: E402
from schemas import StateDecl, load_feature, load_manifest, load_substrate  # noqa: E402

SUB = load_substrate(SUPERFORGE / "allocator" / "substrate.toml")
NO_STATE = StateDecl((), {})
HDR = 0x7FC0


def feature(tmp_path, name, body=""):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "feature.toml").write_text(f'name = "{name}"\nrole = "feature"\n{body}')
    return load_feature(d / "feature.toml", SUB)


def manifest(tmp_path, text):
    p = tmp_path / "game.toml"
    p.write_text(text)
    return load_manifest(p)


def board(tmp_path, extra=""):
    return feature(tmp_path, "brd", 'cart = "sa1"\n' + extra)


# --------------------------------------------------------------------------
# refusals
# --------------------------------------------------------------------------

def test_an_unknown_cart_kind_is_refused_at_load(tmp_path):
    with pytest.raises(Exception, match="cart"):
        feature(tmp_path, "x", 'cart = "superfx2"\n')


@pytest.mark.parametrize("cls", ["iram", "bwram"])
def test_sa1_memory_without_the_board_refuses(tmp_path, cls):
    f = feature(tmp_path, "m", f'[[claims.{cls}]]\nname = "buf"\nbytes = 16\n')
    man = manifest(tmp_path, '[[scene]]\nid = "a"\nfeatures = ["m"]\n')
    with pytest.raises(AllocationError, match="not an SA-1 cart"):
        allocate(SUB, {"m": f}, NO_STATE, man)


def test_sram_on_the_sa1_board_refuses(tmp_path):
    b = board(tmp_path)
    s = feature(tmp_path, "sv", '[[claims.sram]]\nname = "slots"\nbytes = 64\n')
    man = manifest(tmp_path, 'globals = ["brd"]\n'
                   '[[scene]]\nid = "a"\nfeatures = ["sv"]\n')
    with pytest.raises(AllocationError, match="sram"):
        allocate(SUB, {"brd": b, "sv": s}, NO_STATE, man)


def test_a_superfx_claim_on_the_sa1_board_refuses(tmp_path):
    """Both chips' headers would be derived for one ROM; no board has both."""
    b = board(tmp_path)
    g = feature(tmp_path, "g", '[[claims.gsu_ram]]\nname = "code"\n'
                'kind = "data"\nbytes = 64\n')
    man = manifest(tmp_path, 'globals = ["brd"]\n'
                   '[[scene]]\nid = "a"\nfeatures = ["g"]\n')
    with pytest.raises(AllocationError, match="one board"):
        allocate(SUB, {"brd": b, "g": g}, NO_STATE, man)


def test_iram_demand_over_the_2k_chip_refuses(tmp_path):
    b = board(tmp_path, '[[claims.iram]]\nname = "big"\nbytes = 2000\n')
    o = feature(tmp_path, "o", '[[claims.iram]]\nname = "more"\nbytes = 100\n')
    man = manifest(tmp_path, 'globals = ["brd"]\n'
                   '[[scene]]\nid = "a"\nfeatures = ["o"]\n')
    with pytest.raises(AllocationError):
        allocate(SUB, {"brd": b, "o": o}, NO_STATE, man)


# --------------------------------------------------------------------------
# emission
# --------------------------------------------------------------------------

def test_the_board_emits_header_symbols_and_both_memory_views(tmp_path):
    b = board(tmp_path,
              '[[claims.iram]]\nname = "mb"\nbytes = 8\n'
              '[[claims.bwram]]\nname = "pic"\nbytes = 0x1000\n')
    man = manifest(tmp_path, 'globals = ["brd"]\n[[scene]]\nid = "a"\n'
                   'features = []\n')
    alloc = allocate(SUB, {"brd": b}, NO_STATE, man)
    emit(alloc, tmp_path / "out")
    ginc = (tmp_path / "out" / "engine_state_globals.inc").read_text()
    assert "SF_CART_SA1 = 1" in ginc
    assert "SF_HDR_MAP_MODE = $23" in ginc
    assert "SF_HDR_CART_TYPE = $34" in ginc
    assert "SF_HDR_SRAM_SIZE = $02" in ginc        # 4 KiB = 1024 << 2
    assert "SF_HDR_MEMSEL = 0" in ginc
    assert "ES_I_MB = $3000" in ginc               # the S-CPU/SA-1 shared view
    assert "ES_B_PIC_LONG = $400000" in ginc
    assert "ES_B_PIC_BMP4_LONG = $600000" in ginc  # the SA-1-only bitmap view
    jmap = json.loads((tmp_path / "out" / "symbol_map.json").read_text())
    assert [0x2200, 0x23FF] in jmap["spaces"]["io_allowed"]


def test_a_plain_composition_emits_nothing_of_the_board(tmp_path):
    f = feature(tmp_path, "plain", '[[claims.dp]]\nbytes = 2\n')
    man = manifest(tmp_path, '[[scene]]\nid = "a"\nfeatures = ["plain"]\n')
    alloc = allocate(SUB, {"plain": f}, NO_STATE, man)
    emit(alloc, tmp_path / "out")
    ginc = (tmp_path / "out" / "engine_state_globals.inc").read_text()
    for s in ("SF_CART_SA1", "SF_HDR_MAP_MODE", "SF_HDR_MEMSEL", "ES_I_",
              "ES_B_"):
        assert s not in ginc
    jmap = json.loads((tmp_path / "out" / "symbol_map.json").read_text())
    assert [0x2200, 0x23FF] not in jmap["spaces"]["io_allowed"]


# --------------------------------------------------------------------------
# the built images
# --------------------------------------------------------------------------

def _hdr(rom):
    p = SUPERFORGE / "build" / rom
    if not p.exists():
        pytest.fail(f"{p} is not built — see AGENTS.md's BUILD-FIRST block")
    return p.read_bytes()[HDR:HDR + 0x20]


def test_the_sa1_demo_image_carries_the_derived_header():
    h = _hdr("sa1_demo.sfc")
    assert h[0x15] == 0x23, "map mode: SA-1"
    assert h[0x16] == 0x34, "chipset: SA-1 + RAM"
    assert h[0x17] == 0x09, "ROM 512 KiB"
    assert h[0x18] == 0x04, "BW-RAM 16 KiB = the bwram claims' demand"


def test_a_plain_rail_keeps_the_lorom_fastrom_header():
    h = _hdr("microzero.sfc")
    assert h[0x15] == 0x30


# --------------------------------------------------------------------------
# the literal gate
# --------------------------------------------------------------------------

def _no_literals(asm: Path, map_rel="build/sa1d/symbol_map.json"):
    m = SUPERFORGE / map_rel
    if not m.exists():
        pytest.fail(f"{m} is not built — run `make sa1_demo`")
    return subprocess.run(
        [sys.executable, str(SUPERFORGE / "allocator" / "no_literals.py"),
         "--partial-files", "--map", str(m), str(asm)],
        capture_output=True, text=True)


def test_a_hand_written_iram_address_refuses_naming_the_claim(tmp_path):
    bad = tmp_path / "smuggle.asm"
    bad.write_text("poke:\n    lda a:$3348\n    rts\n")      # inside sa1_sig
    r = _no_literals(bad)
    assert r.returncode == 1, r.stdout
    assert "ES_I_SA1_SIG" in r.stderr, r.stderr


def test_a_hand_written_bwram_address_refuses_naming_the_claim(tmp_path):
    bad = tmp_path / "smuggle.asm"
    bad.write_text("poke:\n    sta f:$402010\n    rts\n")    # inside bmp1
    r = _no_literals(bad)
    assert r.returncode == 1, r.stdout
    assert "ES_B_SA1D_BMP1" in r.stderr, r.stderr


def test_sa1_ports_are_literal_only_in_a_board_feature(tmp_path):
    """$2200-$23FF is silicon only on the board: a plain rail's map refuses
    it in an ordinary file — the feature that declares `cart` may name it."""
    bad = tmp_path / "ports.asm"
    bad.write_text("go:\n    sta a:$2200\n    rts\n")
    r = _no_literals(bad, "build/mz/symbol_map.json")
    assert r.returncode == 1, r.stdout
    ok = _no_literals(SUPERFORGE / "engine/features/sa1/sa1.asm",
                      "build/mz/symbol_map.json")
    assert "$22" not in ok.stderr, ok.stderr
