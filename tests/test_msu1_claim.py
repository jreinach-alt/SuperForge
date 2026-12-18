"""The MSU-1 chip in the allocator (docs/104 §3).

Three things the declarative model must say about the chip, each read from
the allocator's verdict, its diagnostic text, the symbol_map record or the
emitted include — the allocator's own output regions:

  * OCCUPANCY — `[[claims.msu1]]` has one holder per PROGRAM (the seek
    pointer and the playing track outlive a scene), refused across scenes
    exactly like the SPC class;
  * THE PORTS — $2000-$2007 are one register name, `MSU1`, owned through the
    shipped claims.reg machinery, and a write to them is refused unless the writer
    owns `MSU1` (the window is literal in every map, like the joypad ports);
  * THE STREAM — a claims.hdma transfer with `source = "msu1_data"` gets the
    fixed-A-bus DMAP bit and its source symbols from the substrate, is
    VBlank-and-direct only, and is refused in a game with no occupant.
"""
import json
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "allocator"))

from allocate import AllocationError, allocate, emit  # noqa: E402
from schemas import (REGISTER_FOOTPRINT, REGISTER_SPANS, WHOLE,  # noqa: E402
                     SchemaError, StateDecl, load_feature, load_manifest,
                     load_substrate)

SUB = load_substrate(SUPERFORGE / "allocator" / "substrate.toml")
NO_STATE = StateDecl((), {})

MSU = '[[claims.msu1]]\nname = "chip"\n'
STREAM = ('[[claims.hdma]]\nname = "vid"\nregisters = ["VMDATAL", "VMDATAH"]\n'
          'mode = 1\nphase = "vblank"\nsource = "msu1_data"\n')


def feature(tmp_path, name, body="", role="fixture"):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "feature.toml").write_text(f'name = "{name}"\nrole = "{role}"\n{body}')
    return load_feature(d / "feature.toml", SUB)


def compose(tmp_path, feats, scenes, globals_=()):
    lines = []
    if globals_:
        lines.append("globals = [" + ", ".join(f'"{n}"' for n in globals_) + "]")
    for sid, fs in scenes:
        lines.append(f'[[scene]]\nid = "{sid}"\nfeatures = ['
                     + ", ".join(f'"{n}"' for n in fs) + "]")
    p = tmp_path / "game.toml"
    p.write_text("\n".join(lines) + "\n")
    return allocate(SUB, {f.name: f for f in feats}, NO_STATE, load_manifest(p))


def emitted(tmp_path, alloc):
    out = tmp_path / "out"
    emit(alloc, out)
    return out, json.loads((out / "symbol_map.json").read_text())


# -- the substrate and the vocabulary -----------------------------------------

def test_the_substrate_names_the_ports():
    assert SUB.msu1_ports == (0x2000, 0x2007)
    assert SUB.msu1_data_port == 0x2001


def test_msu1_is_one_whole_register_name():
    assert REGISTER_FOOTPRINT["MSU1"] == (0x2000, WHOLE)
    assert REGISTER_SPANS["MSU1"] == ((0x2000, 0x2007),)


def test_two_msu1_entries_in_one_feature_refused(tmp_path):
    with pytest.raises(SchemaError):
        feature(tmp_path, "m", MSU + '[[claims.msu1]]\nname = "chip2"\n')


def test_unknown_stream_source_refused(tmp_path):
    with pytest.raises(SchemaError) as e:
        feature(tmp_path, "v", STREAM.replace("msu1_data", "cd_drive"))
    assert "msu1_data" in str(e.value)


@pytest.mark.parametrize("bad", ['phase = "vblank"\n', 'mode = 1\n'])
def test_a_stream_is_vblank_and_direct_only(tmp_path, bad):
    body = STREAM.replace(bad, {'phase = "vblank"\n': 'phase = "active"\n',
                                'mode = 1\n': 'mode = 1\nindirect = true\n'}[bad])
    with pytest.raises(SchemaError):
        feature(tmp_path, "v", body)


# -- occupancy ------------------------------------------------------------------

def test_refusal_is_program_wide(tmp_path):
    a = feature(tmp_path, "msu_a", MSU)
    b = feature(tmp_path, "msu_b", MSU)
    with pytest.raises(AllocationError) as e:
        compose(tmp_path, [a, b], [("s1", ["msu_a"]), ("s2", ["msu_b"])])
    msg = str(e.value)
    assert "MSU-1 occupancy contention" in msg and "PROGRAM-wide" in msg
    assert "scene 's1'" in msg and "scene 's2'" in msg


def test_one_owner_records_in_the_map(tmp_path):
    a = feature(tmp_path, "msu", MSU)
    alloc = compose(tmp_path, [a], [("s", [])], globals_=["msu"])
    assert alloc.msu1_owner == ("msu", "chip", ["globals"])
    _, jmap = emitted(tmp_path, alloc)
    assert jmap["msu1_owner"] == {"feature": "msu", "claim": "chip",
                                  "declared_in": ["globals"]}


# -- the ports: literal everywhere, owned by declaration --------------------------

def _allows(jmap, addr):
    return any(lo <= addr <= hi for lo, hi in jmap["spaces"]["io_allowed"])


def test_io_allowed_has_the_ports_in_every_map(tmp_path):
    """Literal like the joypad ports — every rail lints every feature file
    against its own map, so a chip-gated window would refuse msu1.asm in
    rails that never include it. Ownership is the gate (next tests)."""
    q = feature(tmp_path, "quiet", '[[claims.wram]]\nname = "b"\nbytes = 2\n')
    _, jmap = emitted(tmp_path, compose(tmp_path, [q], [("s", ["quiet"])]))
    for port in range(0x2000, 0x2008):
        assert _allows(jmap, port), hex(port)
    assert not _allows(jmap, 0x2008) and not _allows(jmap, 0x1FFF)


def test_two_port_owners_refused(tmp_path):
    a = feature(tmp_path, "msu", '[[claims.reg]]\nregisters = ["MSU1"]\n')
    b = feature(tmp_path, "rogue", '[[claims.reg]]\nregisters = ["MSU1"]\n')
    with pytest.raises(AllocationError) as e:
        compose(tmp_path, [a, b], [("s", ["msu", "rogue"])])
    assert "MSU1" in str(e.value)


# -- the stream -------------------------------------------------------------------

def test_a_stream_without_the_chip_is_refused(tmp_path):
    v = feature(tmp_path, "vid", STREAM)
    with pytest.raises(AllocationError) as e:
        compose(tmp_path, [v], [("s", ["vid"])])
    msg = str(e.value)
    assert "msu1_data" in msg and "[[claims.msu1]]" in msg


def test_a_stream_emits_the_fixed_source(tmp_path):
    m = feature(tmp_path, "msu", MSU)
    v = feature(tmp_path, "vid", STREAM)
    out, _ = emitted(tmp_path, compose(tmp_path, [m, v], [("s", ["vid"])],
                                       globals_=["msu"]))
    inc = (out / "engine_state_s.inc").read_text()
    sym = {ln.split("=")[0].strip(): ln.split("=")[1].split(";")[0].strip()
           for ln in inc.splitlines() if ln.startswith("ES_H_VID_")}
    assert sym["ES_H_VID_SRC"] == "$2001"
    assert sym["ES_H_VID_SRC_BANK"] == "$00"
    assert int(sym["ES_H_VID_DMAP"].lstrip("$"), 16) == 0x09   # mode 1 | fixed
    assert sym["ES_H_VID_BBAD"] == "$18"


def test_a_plain_transfer_is_not_fixed(tmp_path):
    """The control: no `source`, no fixed bit, no SRC symbols."""
    v = feature(tmp_path, "vid", STREAM.replace('source = "msu1_data"\n', ""))
    out, _ = emitted(tmp_path, compose(tmp_path, [v], [("s", ["vid"])]))
    inc = (out / "engine_state_s.inc").read_text()
    assert "ES_H_VID_DMAP = $01" in inc
    assert "ES_H_VID_SRC" not in inc
