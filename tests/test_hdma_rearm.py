"""runtime: ~20 s (two emulator measurements; the rest is static).

scene_mgr's per-frame HDMA re-arm (sm_nmi_core), the allocator rules around
it, the VBlank budget's charge for scene_mgr's own NMI time, and the probe
that pushes an NMI (or just the re-arm) past line 0.

THE RULE (one code path for every composition; scene_mgr.asm sm_nmi_core,
allocate.py _rearm_lines). Per channel that carries an ACTIVE claim in some
scene (ES_SM_REARM_MASK):
  * ALWAYS its configuration — DMAP, BBAD, A1T, A1B (bytes 0-4), DASB (7);
  * DAS (5-6) too, unless the channel is an INDIRECT HDMA channel in some
    scene (ES_SM_REARM_DAS_MASK): a direct HDMA channel never reads DAS, and
    a pre-armed GP-DMA (`prearmed_gpdma`: the seam pairs, fired by MDMAEN
    from a mid-frame IRQ) needs its byte count back every frame;
  * NEVER A2A (8-9) or NLTR (10): line 0's init loads them, so a write
    before line 0 is dead and one after it corrupts a running channel.
Channels only GP-DMAs use are not touched. The allocator keeps a vblank
GP-DMA off an HDMA channel while the pool has room (time-sharing is the
fallback), refuses a channel indirect in one scene and pre-armed in
another, and charges scene_mgr's measured NMI time (core + this block) to
every scene's VBlank budget.

History, each a composition one earlier rule broke: the 128-byte MVN
rewrote A2A/NLTR/DAS and tore admitted compositions whose NMI overran line
0 (msu1_fmv2 audit-4 N3); the "configuration only" short copy dropped DAS
and broke the seam-IRQ GP-DMA pairs (audit-4 N1); converting the MVN to
configuration-only broke seam_irq_trial (N2); and the mill hall, whose NMI
ends on line 6, only worked because the MVN restarted its TIME-SHARED band
channel mid-frame (found by this sprint).

WHAT IS CLAIMED, and the output each claim is read from:

  * the re-arm block, assembled from scene_mgr.asm's own source for a range
    of masks, stores exactly the bytes the rule names for each channel and
    nothing else (the object code's store operands);
  * the allocator's masks follow the declarations (indirect -> DAS spared,
    direct -> DAS written, GP-DMA-only channel -> not re-armed), a vblank
    GP-DMA avoids an HDMA channel while one is free, and the two refusals
    (pre-armed vs indirect on one channel; prearmed_gpdma on a vblank or
    indirect claim) name their reason;
  * scene_mgr's NMI time is charged: a composition that fits in bytes but
    not with scene_mgr's time is refused, naming it; the measured core and
    re-arm costs on two rails match the substrate's pins (the breakpoint
    master clock, tools/sm_nmi_cost.py);
  * the probe moves a real ROM's NMI end monotonically across line 0.

The screen-level checks — compositions, and the re-arm landing on picture
lines 2/20/40/120 on one rail per HDMA family — are in
tests/test_hdma_rearm_late.py.
"""
import re
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "tests"))
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))

from conftest import run_make  # noqa: E402
from test_allocator import (SUB, NO_STATE, AllocationError, allocate, emit,  # noqa: E402
                            feature, manifest)

SCENE_MGR = SUPERFORGE / "engine/features/scene_mgr/scene_mgr.asm"
UPA = ('[[claims.hdma]]\nregisters = ["VMDATAL", "VMDATAH"]\nmode = 1\n'
       'band = [0, 224]\nphase = "vblank"\nown_channel = true\n')

CONFIG = {0, 1, 2, 3, 4, 7}          # DMAP, BBAD, A1T (2), A1B, DASB
DAS = {5, 6}                         # written unless the channel is indirect
NEVER = {8, 9, 10}                   # A2A (2), NLTR: HDMA's working state


def _rearm_block() -> str:
    src = SCENE_MGR.read_text()
    m = re.search(r"; >>> sm_rearm_span[^\n]*\n(.*?); <<< sm_rearm_span",
                  src, re.S)
    assert m, "the re-arm block's markers are gone from scene_mgr.asm"
    return m.group(1)


def _assemble(tmp_path, span: int, mask: int = 0xFF, das: int = 0xFF) -> bytes:
    """The block alone, with the symbols scene_mgr gives it (the shadow at an
    arbitrary $7E address, the span from channel 0, the allocator's masks),
    entered A8 as in sm_nmi_core."""
    d = tmp_path / f"span{span}_{mask:02x}_{das:02x}"
    d.mkdir()
    (d / "t.asm").write_text(
        ".p816\n.smart\n"
        "ES_SM_HDMA_LONG = $7E0200\nES_SM_HDMA_SIZE = 128\n"
        f"ES_SM_HDMA_REARM_BYTES = {span}\nES_H_SM_REARM_CH = 0\n"
        f"ES_SM_REARM_MASK = ${mask:02X}\nES_SM_REARM_DAS_MASK = ${das:02X}\n"
        "SM_REARM_REGS = $4300 + ES_H_SM_REARM_CH * 16\n"
        "SM_REARM_OFS  = ES_H_SM_REARM_CH * 16\n"
        ".segment \"CODE\"\n.a8\n.i16\n" + _rearm_block())
    (d / "t.cfg").write_text(
        "MEMORY { ROM: start = $8000, size = $1000, fill = no; }\n"
        "SEGMENTS { CODE: load = ROM, type = ro; }\n")
    for cmd in (["ca65", "-o", "t.o", "t.asm"],
                ["ld65", "-C", "t.cfg", "-o", "t.bin", "t.o"]):
        r = subprocess.run(cmd, cwd=d, capture_output=True, text=True)
        assert r.returncode == 0, f"{cmd[0]} failed:\n{r.stdout}{r.stderr}"
    return (d / "t.bin").read_bytes()


def _stores(code: bytes) -> dict[int, set[int]]:
    """Decode the block's only shapes — rep/sep #$20, `lda f:` (AF), `sta a:`
    (8D) — tracking A's width; -> {channel: {register byte offsets written}}.
    Anything else in the block fails the decode."""
    out: dict[int, set[int]] = {}
    i, a16 = 0, False
    while i < len(code):
        op = code[i]
        if op in (0xC2, 0xE2):
            assert code[i + 1] == 0x20, f"unexpected width op at {i}"
            a16 = op == 0xC2
            i += 2
        elif op == 0xAF:
            assert code[i + 3] == 0x7E, "a re-arm load outside the shadow bank"
            i += 4
        elif op == 0x8D:
            addr = code[i + 1] | code[i + 2] << 8
            assert 0x4300 <= addr < 0x4380, f"store to ${addr:04X}"
            for b in ((addr, addr + 1) if a16 else (addr,)):
                out.setdefault((b - 0x4300) // 16, set()).add((b - 0x4300) % 16)
            i += 3
        else:
            raise AssertionError(f"unexpected opcode ${op:02X} at {i}")
    assert not a16, "the block must leave A8 (sm_nmi_core goes on in A8)"
    return out


@pytest.mark.parametrize("channels,mask,das", [
    (1, 0x01, 0x01),            # one direct channel: bytes 0-7
    (1, 0x01, 0x00),            # one indirect channel: 0-4 and 7
    (3, 0x07, 0x02),            # mixed
    (5, 0x15, 0x04),            # ch1/ch3 GP-DMA only: not touched
    (8, 0xFF, 0x00),            # all indirect
    (8, 0xFF, 0xFF),            # all direct
    (8, 0xC3, 0x41),
])
def test_the_rearm_writes_exactly_what_the_rule_names(tmp_path, channels,
                                                      mask, das):
    st = _stores(_assemble(tmp_path, 16 * channels, mask, das))
    for ch in range(channels):
        want = (set() if not mask >> ch & 1 else
                CONFIG | DAS if das >> ch & 1 else CONFIG)
        got = st.get(ch, set())
        assert got == want, (
            f"ch{ch} (re-armed {bool(mask >> ch & 1)}, DAS "
            f"{bool(das >> ch & 1)}): the block writes {sorted(got)}, the "
            f"rule names {sorted(want)}; never-bytes hit: {sorted(got & NEVER)}")
    assert not set(st) - set(range(channels)), st


def test_a_composition_without_hdma_emits_an_empty_span_that_assembles(tmp_path):
    upa = feature(tmp_path, "upa", UPA)
    man = manifest(tmp_path, '[[scene]]\nid = "s"\nfeatures = ["upa"]\n')
    alloc = allocate(SUB, {"upa": upa}, NO_STATE, man)
    emit(alloc, tmp_path / "out")
    ginc = (tmp_path / "out" / "engine_state_globals.inc").read_text()
    line = next(x for x in ginc.splitlines()
                if x.startswith("ES_SM_HDMA_REARM_BYTES"))
    assert line.split(";")[0].split("=")[1].strip() == "0", line
    assert "no HDMA channel" in line and "0--1" not in line, line
    assert _assemble(tmp_path, 0) == b"", "a span of 0 must emit no code"


def _act(tmp_path, regs, pin=None):
    return feature(tmp_path, "act", "".join(
        f'[[claims.hdma]]\nregisters = ["{r}"]\nband = [0, 224]\n'
        for r in regs) + (f"channel = {pin}\n" if pin is not None else ""))


def test_a_global_claim_in_the_span_is_told_to_pin_not_to_unpin(tmp_path):
    upa = feature(tmp_path, "upa", UPA)
    act = _act(tmp_path, ["BG1HOFS", "BG1VOFS"])
    man = manifest(tmp_path, 'globals = ["upa"]\n'
                   '[[scene]]\nid = "s"\nfeatures = ["act"]\n')
    with pytest.raises(AllocationError) as e:
        allocate(SUB, {"upa": upa, "act": act}, NO_STATE, man)
    msg = str(e.value)
    assert msg.startswith("global:") and re.search(r"Pin it above ch\d", msg), msg
    assert "leave the pin off" not in msg, msg


def test_a_pinned_scene_claim_in_the_span_may_drop_its_pin(tmp_path):
    big = feature(tmp_path, "big", "".join(
        f'[[claims.hdma]]\nregisters = ["{r}"]\nband = [0, 224]\n'
        for r in ("BG1HOFS", "BG1VOFS", "BG2HOFS", "BG2VOFS")))
    upa = feature(tmp_path, "upa", UPA + "channel = 2\n")
    act = _act(tmp_path, ["COLDATA"])
    man = manifest(tmp_path, '[[scene]]\nid = "s1"\nfeatures = ["act", "upa"]\n'
                   '[[scene]]\nid = "s2"\nfeatures = ["big"]\n')
    with pytest.raises(AllocationError) as e:
        allocate(SUB, {"upa": upa, "act": act, "big": big}, NO_STATE, man)
    assert "leave the pin off" in str(e.value), str(e.value)


def test_an_own_claim_pinned_on_an_hdma_channel_names_the_hdma_holder(tmp_path):
    upa = feature(tmp_path, "upa", UPA + "channel = 0\n")
    act = _act(tmp_path, ["BG1HOFS"])
    man = manifest(tmp_path, '[[scene]]\nid = "s"\nfeatures = ["act", "upa"]\n')
    with pytest.raises(AllocationError) as e:
        allocate(SUB, {"upa": upa, "act": act}, NO_STATE, man)
    msg = str(e.value)
    assert "phase 'active'" in msg and "own_channel" in msg, msg
    assert "the pool" not in msg and "phase 'vblank'" not in msg, msg


def _cpu_case(tmp_path, cpu_mc):
    fill = feature(tmp_path, "fill",
                   '[claims.dma]\nvblank_bytes_per_frame = 5000\n'
                   f'vblank_cpu_mc = {cpu_mc}\n')
    man = manifest(tmp_path, '[[scene]]\nid = "s"\nfeatures = ["fill"]\n')
    return allocate(SUB, {"fill": fill}, NO_STATE, man)


def test_nmi_cpu_time_counts_against_the_vblank_budget(tmp_path):
    room = SUB.vblank_budget - 5000           # bytes left after the DMA
    ok = _cpu_case(tmp_path, room * SUB.dma_mc_per_byte)
    assert ok.scenes["s"].vblank_cpu_mc == room * SUB.dma_mc_per_byte
    with pytest.raises(AllocationError) as e:
        _cpu_case(tmp_path, room * SUB.dma_mc_per_byte + 1)
    assert "NMI CPU" in str(e.value), str(e.value)


def test_vblank_cpu_mc_must_not_be_negative(tmp_path):
    from schemas import SchemaError
    with pytest.raises(SchemaError, match="vblank_cpu_mc"):
        feature(tmp_path, "bad", "[claims.dma]\nvblank_cpu_mc = -1\n")


def test_the_probe_moves_the_nmi_end_across_line_0():
    r = run_make("microzero")
    assert r.returncode == 0, r.stdout + r.stderr
    from machine import Machine
    from nmi_overrun_probe import NmiOverrunProbe, lines_after_vblank_start
    m = Machine(str(SUPERFORGE / "build" / "microzero.sfc"))
    try:
        m.advance(30)
        p = NmiOverrunProbe(m, channel=7)
        p.install()
        ends = []
        for n in (0, 1024, 3072, 5120, 8192):
            p.set_work(n)
            m.advance(2)
            v, _ = p.nmi_end()
            ends.append((n, v, lines_after_vblank_start(v)))
        lines = [x[2] for x in ends]
        assert lines == sorted(lines) and len(set(lines)) == len(lines), ends
        assert ends[0][1] >= 225, f"no work, yet the NMI ended past VBlank: {ends}"
        assert ends[-1][1] < 225, f"8 KB of work never left VBlank: {ends}"
    finally:
        Machine.close_current()


# ---------------------------------------------------------------------------
# the allocator's side of the rule
# ---------------------------------------------------------------------------

def _ginc(tmp_path, feats, man_text, sub=SUB):
    alloc = allocate(sub, feats, NO_STATE, manifest(tmp_path, man_text))
    emit(alloc, tmp_path / "out")
    return alloc, (tmp_path / "out" / "engine_state_globals.inc").read_text()


def _sym(ginc, name):
    line = next(x for x in ginc.splitlines() if x.startswith(name + " "))
    v = line.split(";")[0].split("=")[1].strip()
    return int(v[1:], 16) if v.startswith("$") else int(v)


def test_the_masks_follow_the_declarations(tmp_path):
    """indirect -> DAS spared; direct -> DAS written; a channel only a vblank
    GP-DMA uses -> not re-armed at all."""
    ind = feature(tmp_path, "ind", '[[claims.hdma]]\nregisters = ["M7A", "M7B"]\n'
                  'mode = 3\nindirect = true\nband = [0, 224]\n')
    dir_ = feature(tmp_path, "dir", '[[claims.hdma]]\nregisters = ["COLDATA"]\n'
                   'band = [0, 224]\n')
    vb = feature(tmp_path, "vb", '[[claims.hdma]]\nregisters = ["OAMDATA"]\n'
                 'phase = "vblank"\n')
    alloc, g = _ginc(tmp_path, {"ind": ind, "dir": dir_, "vb": vb},
                     '[[scene]]\nid = "s"\nfeatures = ["vb", "ind", "dir"]\n')
    ch = {c.name: c.channel for c in alloc.scenes["s"].channels}
    mask, das = _sym(g, "ES_SM_REARM_MASK"), _sym(g, "ES_SM_REARM_DAS_MASK")
    assert ch["vb_hdma"] not in (ch["ind_hdma"], ch["dir_hdma"]), ch
    assert not mask >> ch["vb_hdma"] & 1, (ch, g)
    assert mask >> ch["ind_hdma"] & 1 and not das >> ch["ind_hdma"] & 1, (ch, g)
    assert mask >> ch["dir_hdma"] & 1 and das >> ch["dir_hdma"] & 1, (ch, g)
    assert _sym(g, "ES_SM_HDMA_REARM_BYTES") == 16 * (max(ch["ind_hdma"], ch["dir_hdma"]) + 1)


_SEAM = ('[[claims.hdma]]\nname = "seam"\nregisters = ["M7X", "M7Y"]\nmode = 3\n'
         'band = [112, 224]\nprearmed_gpdma = true\nchannel = 0\n')
_IND0 = ('[[claims.hdma]]\nname = "ind0"\nregisters = ["M7A", "M7B"]\nmode = 3\n'
         'indirect = true\nband = [0, 224]\nchannel = 0\n')


def test_a_prearmed_channel_that_is_indirect_elsewhere_is_refused(tmp_path):
    seam, ind = feature(tmp_path, "seam", _SEAM), feature(tmp_path, "ind", _IND0)
    with pytest.raises(AllocationError) as e:
        _ginc(tmp_path, {"seam": seam, "ind": ind},
              '[[scene]]\nid = "a"\nfeatures = ["seam"]\n'
              '[[scene]]\nid = "b"\nfeatures = ["ind"]\n')
    msg = str(e.value)
    assert "ch0" in msg and "INDIRECT" in msg and "pre-armed" in msg, msg


def test_a_prearmed_channel_gets_its_das_rearmed(tmp_path):
    seam = feature(tmp_path, "seam", _SEAM)
    _, g = _ginc(tmp_path, {"seam": seam}, '[[scene]]\nid = "a"\nfeatures = ["seam"]\n')
    assert _sym(g, "ES_SM_REARM_DAS_MASK") & 1, g
    assert "pre-armed GP-DMA: ch0" in g, g


@pytest.mark.parametrize("extra", ['phase = "vblank"\n', 'indirect = true\n'])
def test_prearmed_gpdma_is_an_active_direct_claim(tmp_path, extra):
    from schemas import SchemaError
    with pytest.raises(SchemaError, match="prearmed_gpdma"):
        feature(tmp_path, "bad", '[[claims.hdma]]\nregisters = ["M7X", "M7Y"]\n'
                f'mode = 3\nband = [112, 224]\nprearmed_gpdma = true\n{extra}')


def _sm_case(tmp_path, nbytes):
    sm = feature(tmp_path, "scene_mgr", "")
    fill = feature(tmp_path, "fill",
                   f'[claims.dma]\nvblank_bytes_per_frame = {nbytes}\n')
    return allocate(SUB, {"scene_mgr": sm, "fill": fill}, NO_STATE,
                    manifest(tmp_path, 'globals = ["scene_mgr"]\n'
                             '[[scene]]\nid = "s"\nfeatures = ["fill"]\n'))


def test_scene_mgr_nmi_time_counts_against_the_vblank_budget(tmp_path):
    """The 5,952-B budget is one GP-DMA from NMI entry; scene_mgr's own core
    and re-arm come out of it. With no HDMA channel the re-arm is its fixed
    part alone."""
    from allocate import _sm_nmi_mc
    mc = _sm_nmi_mc(SUB, [], {})
    assert mc > SUB.sm_core_mc > 0, mc
    room = SUB.vblank_budget - (-(-mc // SUB.dma_mc_per_byte))
    ok = _sm_case(tmp_path, room)
    assert ok.scenes["s"].vblank_sm_mc == mc
    with pytest.raises(AllocationError) as e:
        _sm_case(tmp_path, room + 1)
    assert "scene_mgr NMI core + HDMA re-arm" in str(e.value), str(e.value)


def test_without_scene_mgr_nothing_is_charged(tmp_path):
    fill = feature(tmp_path, "fill",
                   f'[claims.dma]\nvblank_bytes_per_frame = {SUB.vblank_budget}\n')
    alloc = allocate(SUB, {"fill": fill}, NO_STATE,
                     manifest(tmp_path, '[[scene]]\nid = "s"\nfeatures = ["fill"]\n'))
    assert alloc.scenes["s"].vblank_sm_mc == 0


@pytest.mark.parametrize("rail,rom", [("mill", "mill.sfc"),
                                      ("microzero", "microzero.sfc")])
def test_scene_mgr_nmi_cost_matches_the_substrate_pins(rail, rom):
    """The pins the allocator charges are what the master clock measures on
    built ROMs with two very different re-arm shapes (mill: one direct
    channel; microzero: one direct + six indirect)."""
    r = run_make(rail)
    assert r.returncode == 0, r.stdout + r.stderr
    from sm_nmi_cost import measure
    got = measure(SUPERFORGE / "build" / rom)
    assert got["core_pre"] == [SUB.sm_core_mc], got
    model = (SUB.sm_rearm_fixed_mc + got["words"] * SUB.sm_rearm_word_mc
             + got["bytes"] * SUB.sm_rearm_byte_mc)
    # the DRAM refresh (40 mc, once a scanline) lands inside the block or not
    for tail in got["rearm_tail"]:
        assert model <= tail <= model + 2 * SUB.refresh_mc_per_line + 8, (got, model)
