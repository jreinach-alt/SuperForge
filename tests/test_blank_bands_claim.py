"""Forced-blank bands in the allocator (docs/105 §3).

Two additions to the declarative model, each read from the allocator's
verdict, its diagnostic text or the emitted symbol_map:

  * THE BLANK PHASE — `phase = "blank"` declares a GP-DMA fired from a
    scanline IRQ inside the scene's forced-blank bands. It may read the MSU-1
    data port (`source`), shares channels and registers with the VBlank
    queue (both are serialised GP-DMA), and may NOT share a channel number
    with any active-phase HDMA claim, whatever the bands — the HDMA channel's
    state is live on every line of the frame;
  * THE GATE — an owner of a register (`[[claims.reg]]`) may consent
    (`gates = [...]`) to ONE active-phase indirect hdma claim per scene that
    names it (`gate_of`); every other transfer on an owned port still
    refuses. The live instance: scene_mgr's sm_display consents to
    blank_bands' INIDISP gate, and nothing else changes.
  * THE KIT (audit-1 F1, F4, F5) — a scene with a blank-phase transfer
    must also compose exactly one INIDISP gate, in the erratum-safe shape
    (BBAD $FF, pattern 1: BBUS_NULL then INIDISP), the scanline timer's
    owner (HVIRQ), and a band budget that fits its band lines at the
    substrate's measured rate. Each refuses with its own sentence.
"""
import json
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "allocator"))

from allocate import AllocationError, allocate, emit  # noqa: E402
from schemas import (SchemaError, StateDecl, load_feature,  # noqa: E402
                     load_manifest, load_substrate)

SUB = load_substrate(SUPERFORGE / "allocator" / "substrate.toml")
NO_STATE = StateDecl((), {})

MSU = '[[claims.msu1]]\nname = "chip"\n'
BAND_Q = ('[[claims.hdma]]\nname = "bq"\nregisters = ["VMDATAL", "VMDATAH"]\n'
          'mode = 1\nphase = "blank"\nsource = "msu1_data"\n')
VBL_Q = ('[[claims.hdma]]\nname = "vq"\nregisters = ["VMDATAL", "VMDATAH"]\n'
         'mode = 1\nphase = "vblank"\n')
OWNER = '[[claims.reg]]\nname = "disp"\nregisters = ["INIDISP"]\n'
OWNER_GATES = OWNER + 'gates = ["INIDISP"]\n'
GATE = ('[[claims.hdma]]\nname = "gate"\nregisters = ["INIDISP"]\nmode = 0\n'
        'indirect = true\nphase = "active"\ngate_of = "disp"\n')
# the erratum-safe gate (blank_bands' shape): BBAD $FF, pattern 1
SAFE_GATE = GATE.replace('registers = ["INIDISP"]\nmode = 0',
                         'registers = ["BBUS_NULL", "INIDISP"]\nmode = 1')
TIMER = '[[claims.reg]]\nname = "timer"\nregisters = ["HVIRQ"]\n'
BUDGET = ('[claims.dma]\nblank_bytes_per_frame = 1000\n'
          'blank_lines_per_frame = 10\n')


def active(name, reg="BG1HOFS", band=None):
    b = f'band = [{band[0]}, {band[1]}]\n' if band else ""
    return (f'[[claims.hdma]]\nname = "{name}"\nregisters = ["{reg}"]\n'
            f'mode = 2\nphase = "active"\n{b}')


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


def kit(tmp_path, gate=SAFE_GATE, timer=True):
    """The features a blank-phase scene composes besides the stream: the
    chip, the INIDISP owner (consenting), the gate, the timer's owner."""
    fs = [feature(tmp_path, "msu", MSU),
          feature(tmp_path, "own", OWNER_GATES)]
    names = []
    if gate:
        fs.append(feature(tmp_path, "g", gate))
        names.append("g")
    if timer:
        fs.append(feature(tmp_path, "t", TIMER))
        names.append("t")
    return fs, names


def compose_kit(tmp_path, feats, scene, **kw):
    k, names = kit(tmp_path, **kw)
    return compose(tmp_path, [*k, *feats], [("s", [*names, *scene])],
                   globals_=["msu", "own"])


def channels(tmp_path, alloc, scene="s"):
    out = tmp_path / "out"
    emit(alloc, out)
    j = json.loads((out / "symbol_map.json").read_text())
    return {c["name"]: c for c in j["scenes"][scene]["channels"]}


# -- the blank phase -------------------------------------------------------------

def test_a_band_stream_may_read_the_port(tmp_path):
    q = feature(tmp_path, "q", BAND_Q + BUDGET)
    ch = channels(tmp_path, compose_kit(tmp_path, [q], ["q"]))
    assert ch["bq"]["phase"] == "blank"
    assert ch["bq"]["dmap"] == 0x09            # mode 1 | A-bus fixed


def test_a_band_stream_is_direct_only(tmp_path):
    with pytest.raises(SchemaError):
        feature(tmp_path, "q", BAND_Q + "indirect = true\n")


def test_blank_shares_with_vblank(tmp_path):
    """Both are serialised GP-DMA: one channel can carry both. (The VBlank
    claim is own_channel: beside an INIDISP gate a plain one is refused —
    test_a_gate_beside_a_shared_vblank_claim_is_refused.)"""
    q = feature(tmp_path, "q", BAND_Q + "channel = 3\n" + VBL_Q
                + "own_channel = true\nchannel = 3\n" + BUDGET)
    ch = channels(tmp_path, compose_kit(tmp_path, [q], ["q"]))
    assert ch["bq"]["ch"] == ch["vq"]["ch"] == 3


def test_blank_never_lands_on_an_active_channel(tmp_path):
    """Even with disjoint bands: an active channel's state is live all frame."""
    a = feature(tmp_path, "a", active("top", band=(0, 40)))
    q = feature(tmp_path, "q", BAND_Q + BUDGET)
    ch = channels(tmp_path, compose_kit(tmp_path, [a, q], ["a", "q"]))
    assert ch["bq"]["ch"] != ch["top"]["ch"]


def test_blank_pinned_onto_an_active_channel_refused(tmp_path):
    a = feature(tmp_path, "a", active("top", band=(0, 40)) + "channel = 3\n")
    q = feature(tmp_path, "q", BAND_Q + "channel = 3\n" + BUDGET)
    with pytest.raises(AllocationError) as e:
        compose_kit(tmp_path, [a, q], ["a", "q"])
    assert "top" in str(e.value)


def test_seven_active_channels_and_the_gate_leave_no_room(tmp_path):
    regs = ["BG1HOFS", "BG2HOFS", "BG3HOFS", "BG4HOFS",
            "BG1VOFS", "BG2VOFS", "BG3VOFS"]
    acts = [feature(tmp_path, f"a{i}", active(f"h{i}", r)) for i, r in enumerate(regs)]
    q = feature(tmp_path, "q", BAND_Q + BUDGET)
    with pytest.raises(AllocationError):
        compose_kit(tmp_path, [*acts, q], [f"a{i}" for i in range(7)] + ["q"])


# -- the kit (audit-1 F1, F4, F5) ----------------------------------------------

def test_the_kit_composes(tmp_path):
    q = feature(tmp_path, "q", BAND_Q + BUDGET)
    ch = channels(tmp_path, compose_kit(tmp_path, [q], ["q"]))
    assert ch["gate"]["bbad"] == 0xFF and ch["gate"]["dmap"] & 7 == 1


def test_a_band_stream_without_a_gate_refused(tmp_path):
    """F4: no forced-blank gate = the band is a drawn line."""
    q = feature(tmp_path, "q", BAND_Q + BUDGET)
    with pytest.raises(AllocationError) as e:
        compose_kit(tmp_path, [q], ["q"], gate=None)
    assert "0 INIDISP gate(s)" in str(e.value)


def test_a_band_stream_without_the_timer_refused(tmp_path):
    """F4: nothing owns HVIRQ = nothing fires a band window at a line."""
    q = feature(tmp_path, "q", BAND_Q + BUDGET)
    with pytest.raises(AllocationError) as e:
        compose_kit(tmp_path, [q], ["q"], timer=False)
    assert "HVIRQ" in str(e.value)


def test_a_bbad_zero_gate_refused_behind_band_transfers(tmp_path):
    """F1: the S-CPU-A erratum — an INIDISP HDMA with BBAD $00 can make the
    band GP-DMAs silently not happen. The same gate with no band transfer
    behind it still composes (test_a_consented_gate_composes)."""
    q = feature(tmp_path, "q", BAND_Q + BUDGET)
    with pytest.raises(AllocationError) as e:
        compose_kit(tmp_path, [q], ["q"], gate=GATE)
    assert "Errata" in str(e.value) and "BBUS_NULL" in str(e.value)


def test_a_band_stream_without_a_budget_refused(tmp_path):
    """F5: band bytes are budgeted like VBlank bytes."""
    q = feature(tmp_path, "q", BAND_Q)
    with pytest.raises(AllocationError) as e:
        compose_kit(tmp_path, [q], ["q"])
    assert "band budget" in str(e.value)


def test_a_band_budget_over_its_lines_refused(tmp_path):
    rate = SUB.band_bytes_per_line
    over = BUDGET.replace("= 1000", f"= {10 * rate + 2}")
    q = feature(tmp_path, "q", BAND_Q + over)
    with pytest.raises(AllocationError) as e:
        compose_kit(tmp_path, [q], ["q"])
    assert "BAND-DMA over budget" in str(e.value)


def test_band_bytes_without_a_band_claim_refused(tmp_path):
    q = feature(tmp_path, "q", VBL_Q + BUDGET)
    with pytest.raises(AllocationError) as e:
        compose_kit(tmp_path, [q], ["q"])
    assert "blank_bytes_per_frame" in str(e.value)


@pytest.mark.parametrize("bad", ["blank_bytes_per_frame = 100\n",
                                 "blank_lines_per_frame = 10\n"])
def test_a_band_budget_is_both_numbers(tmp_path, bad):
    with pytest.raises(SchemaError):
        feature(tmp_path, "q", BAND_Q + "[claims.dma]\n" + bad)


def test_the_null_port_is_not_ownable(tmp_path):
    with pytest.raises(SchemaError):
        feature(tmp_path, "own", '[[claims.reg]]\nname = "x"\n'
                'registers = ["BBUS_NULL"]\n')


def test_the_shipped_film_fits_its_band_budget():
    fv = load_feature(SUPERFORGE / "engine/features/msu1_fmv2/feature.toml", SUB)
    rate = SUB.band_bytes_per_line
    assert fv.blank_bytes_per_frame == 5632 + 5632 + 512
    assert fv.blank_lines_per_frame == 78
    assert fv.blank_bytes_per_frame <= fv.blank_lines_per_frame * rate


# -- the gate --------------------------------------------------------------------

def test_an_owned_port_still_refuses_a_plain_transfer(tmp_path):
    """The control: without gate_of, the owner meets an overwriter."""
    o = feature(tmp_path, "own", OWNER_GATES)
    g = feature(tmp_path, "g", GATE.replace('gate_of = "disp"\n', ""))
    with pytest.raises(AllocationError):
        compose(tmp_path, [o, g], [("s", ["g"])], globals_=["own"])


def test_a_consented_gate_composes(tmp_path):
    o = feature(tmp_path, "own", OWNER_GATES)
    g = feature(tmp_path, "g", GATE)
    ch = channels(tmp_path, compose(tmp_path, [o, g], [("s", ["g"])],
                                    globals_=["own"]))
    assert ch["gate"]["gate_of"] == "disp"


def test_a_gate_without_consent_refused(tmp_path):
    o = feature(tmp_path, "own", OWNER)
    g = feature(tmp_path, "g", GATE)
    with pytest.raises(AllocationError) as e:
        compose(tmp_path, [o, g], [("s", ["g"])], globals_=["own"])
    assert "consent" in str(e.value)


def test_a_gate_naming_nobody_refused(tmp_path):
    o = feature(tmp_path, "own", OWNER_GATES)
    g = feature(tmp_path, "g", GATE.replace('"disp"', '"nobody"'))
    with pytest.raises(AllocationError) as e:
        compose(tmp_path, [o, g], [("s", ["g"])], globals_=["own"])
    assert "nobody" in str(e.value)


def test_two_gates_on_one_port_refused(tmp_path):
    o = feature(tmp_path, "own", OWNER_GATES)
    """Disjoint bands, so register contention does not catch it first."""
    g1 = feature(tmp_path, "g1", GATE + "band = [0, 100]\n")
    g2 = feature(tmp_path, "g2", GATE.replace('"gate"', '"gate2"')
                 + "band = [100, 224]\n")
    with pytest.raises(AllocationError) as e:
        compose(tmp_path, [o, g1, g2], [("s", ["g1", "g2"])], globals_=["own"])
    assert "two gates" in str(e.value)


@pytest.mark.parametrize("bad", ['indirect = true\n', 'phase = "active"\n'])
def test_a_gate_is_active_and_indirect(tmp_path, bad):
    body = GATE.replace(bad, {'indirect = true\n': '',
                              'phase = "active"\n': 'phase = "vblank"\n'}[bad])
    with pytest.raises(SchemaError):
        feature(tmp_path, "g", body)


def test_the_owner_names_only_its_own_registers(tmp_path):
    with pytest.raises(SchemaError):
        feature(tmp_path, "own", OWNER + 'gates = ["TM"]\n')


# -- the shipped pair ------------------------------------------------------------

def test_scene_mgr_consents_to_one_inidisp_gate():
    sm = load_feature(SUPERFORGE / "engine/features/scene_mgr/feature.toml", SUB)
    bb = load_feature(SUPERFORGE / "engine/features/blank_bands/feature.toml", SUB)
    disp = [r for r in sm.reg if r.name == "sm_display"][0]
    assert disp.gates == ("INIDISP",)
    gate = [h for h in bb.hdma if h.gate_of][0]
    # the erratum-safe shape (audit-1 F1): BBAD $FF, $21FF then $2100
    assert gate.gate_of == "sm_display"
    assert gate.registers == ("BBUS_NULL", "INIDISP")


# -- rem-2: the gate's equal pair (F1 residual) and the band rate (N2) --------

def _globals_inc(tmp_path, alloc):
    out = tmp_path / "out"
    emit(alloc, out)
    return out, (out / "engine_state_globals.inc").read_text()


def test_an_inidisp_gate_gets_the_owners_equal_pair(tmp_path):
    """The workaround asks for both bytes of every gate transfer equal, so a
    composition with an INIDISP gate gets ES_SM_GATE_PAIR — two bytes of DP
    (bank $00, which DASB $00 reaches) that scene_mgr writes [v, v] at its
    INIDISP commit — zeroed at boot like the shadow it mirrors."""
    q = feature(tmp_path, "q", BAND_Q + BUDGET)
    alloc = compose_kit(tmp_path, [q], ["q"])
    out, ginc = _globals_inc(tmp_path, alloc)
    j = json.loads((out / "symbol_map.json").read_text())
    pair = [p for p in j["globals"] if p["sym"] == "ES_SM_GATE_PAIR"]
    assert len(pair) == 1 and pair[0]["class"] == "dp" and pair[0]["size"] == 2
    assert "ES_SM_GATE_PAIR = " in ginc
    assert ";   ES_SM_GATE_PAIR (+_SIZE)" in ginc        # the init contract
    sinc = (out / "engine_state_s.inc").read_text()
    assert f"ES_BAND_BYTES_PER_LINE = {SUB.band_bytes_per_line}" in sinc


def test_no_gate_no_pair_no_rate(tmp_path):
    """Every composition without an INIDISP gate keeps its DP layout and its
    emitted symbols byte-for-byte: no pair, no band rate."""
    a = feature(tmp_path, "a", active("top", band=(0, 40)) + VBL_Q)
    alloc = compose(tmp_path, [a], [("s", ["a"])])
    out, ginc = _globals_inc(tmp_path, alloc)
    assert "ES_SM_GATE_PAIR" not in ginc
    assert "ES_BAND_BYTES_PER_LINE" not in (out / "engine_state_s.inc").read_text()


def test_a_gate_beside_a_shared_vblank_claim_is_refused(tmp_path):
    """audit-3 R3: a vblank GP-DMA that is not own_channel may time-share an
    HDMA channel when the pool is full — the gate's among them — and then an
    NMI that overruns line 0 starts the gate from the GP-DMA's registers.
    (It also used to put scene_mgr on the whole-block MVN re-arm; the engine
    has one re-arm rule now.) With an INIDISP gate in the composition that
    is a refusal — in ANY scope: channel assignment sees every scene —
    naming the claim, not a build warning."""
    q = feature(tmp_path, "q", BAND_Q + BUDGET)
    oam = feature(tmp_path, "oam", '[[claims.hdma]]\nname = "oamq"\n'
                  'registers = ["OAMDATA"]\nphase = "vblank"\n')
    with pytest.raises(AllocationError) as e:
        compose_kit(tmp_path, [q, oam], ["q", "oam"])
    msg = str(e.value)
    assert "INIDISP gate" in msg and "oamq" in msg and "own_channel" in msg, msg
    # another scene's shared vblank claim is refused too (the span is global)
    k, names = kit(tmp_path)
    with pytest.raises(AllocationError, match="oamq"):
        compose(tmp_path, [*k, q, oam], [("s", [*names, "q"]), ("t", ["oam"])],
                globals_=["msu", "own"])
    # ...and own_channel composes
    ok = feature(tmp_path, "oam2", '[[claims.hdma]]\nname = "oamq"\n'
                 'registers = ["OAMDATA"]\nphase = "vblank"\nown_channel = true\n')
    compose_kit(tmp_path, [q, ok], ["q", "oam2"])


def test_the_shipped_film_owns_its_vblank_channel():
    """rem-2 N2: the film's VBlank transfer keeps off the gate's channel
    (`own_channel`), so scene_mgr re-arms only the gate's 16 B before line 0
    instead of the whole 128-B shadow behind the VBlank window."""
    fv = load_feature(SUPERFORGE / "engine/features/msu1_fmv2/feature.toml", SUB)
    vq = [h for h in fv.hdma if h.phase == "vblank"]
    assert vq and all(h.own_channel for h in vq)


# -- a feature that blanks the screen itself (docs/01, the version 1 processor) --------------

BY_CPU = BUDGET + "blank_by_cpu = true\n"


def test_a_feature_that_blanks_by_itself_needs_no_gate(tmp_path):
    q = feature(tmp_path, "q", BAND_Q + BY_CPU)
    alloc = compose_kit(tmp_path, [q], ["q"], gate=None)
    assert channels(tmp_path, alloc)["bq"]["phase"] == "blank"
    # ...but the timer and the budget as before
    with pytest.raises(AllocationError, match="HVIRQ"):
        compose_kit(tmp_path, [q], ["q"], gate=None, timer=False)


@pytest.mark.parametrize("body", [active("top", band=(0, 40)), None])
def test_and_no_hdma_may_run_beside_it(tmp_path, body):
    """A general DMA that ends as HDMA starts can stop a version 1 processor, and these end
    anywhere: any active HDMA claim is refused, a band far away or the gate itself."""
    q = feature(tmp_path, "q", BAND_Q + BY_CPU)
    a = [feature(tmp_path, "a", body)] if body else []
    with pytest.raises(AllocationError) as e:
        compose_kit(tmp_path, [q, *a], ["q", *(f.name for f in a)], gate=None if body else SAFE_GATE)
    msg = str(e.value)
    assert "version 1 processor" in msg and ("top (engine:a)" in msg or "gate (engine:g)" in msg), msg


def test_blanking_without_transfers_is_refused(tmp_path):
    with pytest.raises(SchemaError, match="blank_by_cpu"):
        feature(tmp_path, "q", "[claims.dma]\nblank_by_cpu = true\n")


def test_the_chips_views_blank_by_themselves():
    for name in ("sffx_view", "sffx_cockpit"):
        f = load_feature(SUPERFORGE / f"engine/features/{name}/feature.toml", SUB)
        assert f.blank_by_cpu and "blank_bands" not in f.depends, name
