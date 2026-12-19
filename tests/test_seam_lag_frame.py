"""runtime: ~10 s (four short lockstep runs: two rails, forced and control).

A LAG FRAME ON A SEAM-IRQ RAIL (engine re-arm audit-1 N1).

shg_cam and sit_cam deliver band 2's Mode 7 origin with a PRE-ARMED GP-DMA
pair: the seam IRQ writes MDMAEN on line 112 of EVERY frame, and each fire
consumes the pair's byte count (DAS 4 -> 0). scene_mgr's per-frame re-arm
puts DAS back — but only on an ARMED NMI. On a lag frame (the main thread
has not armed the NMI when VBlank starts) sm_nmi_core used to skip straight
to its tail, the next seam fire ran with DAS 0 = 65,536 bytes per channel,
and two 64 KB GP-DMAs went through the seam registers during active display:
the CPU stalled about three frames, NMIs and seam IRQs were lost (measured
on origin/main and on the re-arm branch alike: the frame counter falls three
frames behind and the completion latch lands on line 167-177 instead of 113).
The unarmed path now re-arms exactly the pre-armed channels
(ES_SM_PREARM_MASK) from the same shadow.

THE FORCED LAG. Machine parks on scanline 224, one line before VBlank. On a
settled frame the main thread is already parked in sm_frame_sync's `wai`
with `ES_SM_NMI` = 1 — asserted, so the test cannot go vacuous by forcing a
frame that was not armed anyway. Writing 0 there makes the next NMI take the
unarmed path exactly as a lag frame does; the main thread then sees the
frame consumed and goes on, so a healthy run stays in lockstep with an
unforced control of the same ROM.

WHAT IS READ (the rails' own evidence counters, tests/test_split_h_irq_grad_demo
and test_seam_irq_trial document them; and the screen):
  * the seam handler's post-fire OPVCT/OPHCT latch on every frame after the
    lag: the fire completes on line 113 before dot 22 — the 8-byte transfer
    it is declared as (a 64 KB fire completes ~60 lines later);
  * the fire count and scene_mgr's frame counter advance one per frame and
    equal the control's: no NMI and no seam IRQ was lost;
  * a screenshot a few frames later is byte-identical to the control's at
    the same absolute frame: the picture recovered.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from conftest import run_make

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
sys.path.insert(0, str(ROOT / "vendor"))

from machine import Machine, MemoryType  # noqa: E402

WR = MemoryType.SnesWorkRam
SETTLED = 120            # absolute frame: fades done, both rails' cadence steady
AFTER = 5                # frames read after the forced lag
SEAM = 112

# rail -> (make target, rom, map dir, scene, the rail's counter claim)
RAILS = {
    "split_h_irq_grad_demo": ("split_h_irq_grad_demo",
                              "split_h_irq_grad_demo.sfc", "shg", "split",
                              "ES_SHG_CNT"),
    "seam_irq_trial": ("seam_irq_trial", "seam_irq_trial.sfc", "sit", "seam",
                       "ES_SIT_CNT"),
}


def _run(rom, nmi, frame_ctr, cnt, force, tmp_path, tag):
    """(armed at the park, per-frame [(frame ctr, fires, fire H, fire V)],
    md5 of the picture after them)."""
    reads = []
    with Machine(str(rom)) as m:
        m.advance(SETTLED)
        armed = m.read_bytes(WR, nmi, 1)[0]
        if force:
            m.write_bytes(WR, nmi, bytes([0]))
        for _ in range(AFTER):
            m.advance(1)
            c = m.read_bytes(WR, cnt, 12)
            reads.append((int.from_bytes(m.read_bytes(WR, frame_ctr, 2),
                                         "little"),
                          c[0] | c[1] << 8, c[8] | c[9] << 8,
                          c[10] | c[11] << 8))
        p = tmp_path / f"{tag}.png"
        m.screenshot(str(p))
        shot = hashlib.md5(p.read_bytes()).hexdigest()
    return armed, reads, shot


@pytest.mark.parametrize("rail", sorted(RAILS))
def test_a_lag_frame_leaves_the_seam_dma_its_declared_size(rail, tmp_path):
    target, rom, mapdir, scene, cnt_sym = RAILS[rail]
    r = run_make(target)
    assert r.returncode == 0, r.stdout + r.stderr
    j = json.loads((BUILD / mapdir / "symbol_map.json").read_text())
    g = {p["sym"]: p["start"] for p in j["globals"]}
    cnt = {p["sym"]: p["start"]
           for p in j["scenes"][scene]["placements"]}[cnt_sym]
    rom = BUILD / rom
    args = (rom, g["ES_SM_NMI"], g["ES_SM_FRAME"], cnt)
    armed, forced, f_shot = _run(*args, True, tmp_path, "forced")
    _, ctrl, c_shot = _run(*args, False, tmp_path, "control")

    assert armed == 1, (
        f"{rail}: ES_SM_NMI read {armed} at frame {SETTLED}'s park — the main "
        f"thread was not waiting on an armed NMI, so clearing it forces "
        f"nothing (pick a settled frame)")
    for k, (frame, fires, fh, fv) in enumerate(forced, 1):
        assert fv == SEAM + 1 and fh < 22, (
            f"{rail}: {k} frame(s) after the forced lag frame the seam fire "
            f"completed at line {fv} dot {fh}, not line {SEAM + 1} before dot "
            f"22 — the pre-armed pair ran with a consumed DAS (a 64 KB "
            f"GP-DMA through active display). All reads: {forced}")
    assert [(f, n) for f, n, _, _ in forced] == [
        (f, n) for f, n, _, _ in ctrl], (
        f"{rail}: frame counter / seam fire count after the forced lag "
        f"{[(f, n) for f, n, _, _ in forced]} differ from the control's "
        f"{[(f, n) for f, n, _, _ in ctrl]} — NMIs or seam IRQs were lost")
    steps = [b[0] - a[0] for a, b in zip(forced, forced[1:])]
    assert steps == [1] * (AFTER - 1), (
        f"{rail}: the frame counter advanced {steps} per frame after the lag")
    assert f_shot == c_shot, (
        f"{rail}: {AFTER + 1} frames after the forced lag frame the picture "
        f"differs from the unforced control's at the same frame — it did "
        f"not recover")
