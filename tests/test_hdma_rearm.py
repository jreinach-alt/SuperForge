"""runtime: ~10 s.

scene_mgr's SHORT HDMA re-arm (the `own_channel` compositions), the
allocator rules around it, the VBlank budget's CPU term, and the probe that
pushes an NMI past line 0 (tools/nmi_overrun_probe.py).

THE RULE (scene_mgr.asm, sm_nmi_core): the NMI copies each HDMA channel's
CONFIGURATION back from the shadow — DMAP, BBAD, A1T, A1B (bytes 0-4) and
DASB (byte 7) — and never HDMA's WORKING STATE: DAS (5-6, an indirect
channel's live data address), A2A (8-9) and NLTR (10). HDMA's line-0 init
loads the working state itself, so before line 0 those writes were dead,
and after line 0 (an NMI whose work overran VBlank) they replaced a running
channel's live pointer, table address or line count. Seen twice: audit-3 of
the MSU-1 FMV v2 lane (the re-arm wrote $0000 over an indirect INIDISP
gate's data address, the band lit, its VRAM writes were dropped, the picture
tore) and audit-3 of the SuperFX v2 lane (a Mode 7 floor's three indirect
channels: 111 torn rows with the re-arm landing at line 40; the old whole-
block copy, which also rewrote A2A/NLTR of direct channels, tore 220 rows
landing at line 2).

WHAT IS CLAIMED, and the output each claim is read from:

  * the re-arm block, assembled from scene_mgr.asm's own source for spans
    of 1, 3 and 8 channels, stores to $43x0-$43x4 and $43x7 of every channel
    in the span and to NOTHING else (the object code's store operands);
  * a composition with no HDMA channel and an own_channel GP-DMA emits a
    span of 0, and that block assembles to no code at all (it used to trip
    scene_mgr's span assert);
  * the refusals name the real reason: a GLOBAL own_channel claim inside the
    span is told to pin above it (leaving the pin off cannot move a global
    claim); a pinned scene claim may drop its pin; an own_channel claim
    pinned onto an HDMA channel is told that an HDMA claim (phase 'active')
    holds it, not "the pool ... in phase 'vblank'";
  * `[claims.dma] vblank_cpu_mc` charges a feature's NMI CPU time against the
    VBlank budget at the DMA rate: a composition that fits in bytes but not
    in time is refused, with the CPU term named; one that fits is admitted;
  * the probe moves a real ROM's NMI end monotonically across line 0 as its
    extra work grows (the latched V counter), so a sweep built on it really
    lands the re-arm after HDMA init.

The screen-level sweep — extra NMI work across line 0, every park's picture
classified exact / hidden / torn — needs a composition with an indirect
HDMA channel and a known picture: tests/test_msu1_fmv_demo.py runs it with
`nmi_overrun_probe.sweep`; any other composition can do the same.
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
WORKING = {5, 6, 8, 9, 10}           # DAS (2), A2A (2), NLTR


def _rearm_block() -> str:
    src = SCENE_MGR.read_text()
    m = re.search(r"; >>> sm_rearm_span[^\n]*\n(.*?); <<< sm_rearm_span",
                  src, re.S)
    assert m, "the re-arm block's markers are gone from scene_mgr.asm"
    return m.group(1)


def _assemble(tmp_path, span: int) -> bytes:
    """The block alone, with the symbols scene_mgr gives it (the shadow at an
    arbitrary $7E address, the span from channel 0), entered A8 as in
    sm_nmi_core."""
    d = tmp_path / f"span{span}"
    d.mkdir()
    (d / "t.asm").write_text(
        ".p816\n.smart\n"
        "ES_SM_HDMA_LONG = $7E0200\nES_SM_HDMA_SIZE = 128\n"
        f"ES_SM_HDMA_REARM_BYTES = {span}\nES_H_SM_REARM_CH = 0\n"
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


@pytest.mark.parametrize("channels", [1, 3, 8])
def test_the_rearm_writes_configuration_never_working_state(tmp_path, channels):
    st = _stores(_assemble(tmp_path, 16 * channels))
    assert sorted(st) == list(range(channels)), st
    for ch, regs in st.items():
        assert regs == CONFIG, \
            f"ch{ch}: the re-arm writes {sorted(regs)} " \
            f"(working state: {sorted(regs & WORKING)})"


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
    assert msg.startswith("global:") and "Pin it above ch1" in msg, msg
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
