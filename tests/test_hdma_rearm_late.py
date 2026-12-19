"""runtime: ~45 s (about 42 short lockstep emulator runs, one rail family a test).

The HDMA re-arm rule (tests/test_hdma_rearm.py) checked on the SCREEN: the
compositions it was written for, and the re-arm landing inside the picture.

LATE RE-ARM. tools/nmi_overrun_probe.py repoints sm_nmi_core's `jsr
sm_nmi_hook` at a trampoline: the game's hook runs in VBlank as always, then
the NMI spins to picture line L, so the re-arm block and the HDMAEN write
land on line L — the position an NMI that overran line 0 would put them
in. The CONTROL is the same ROM with the same spin AFTER the whole NMI
(re-arm on time), ending on the same line, so the main thread and any IRQ
lose exactly the same time; the only difference between the two pictures is
where the re-arm ran. For every HDMA family (Mode 7 matrix, colour
gradients, the split with its seam IRQ GP-DMA, the time-shared band
row-select) and L in 2/20/40/120: zero screen rows differ. That L was really
reached is read from the probe's own latch (the V counter as the NMI
returned), never assumed. Under the rule this replaced (the 128-B MVN that
rewrote A2A/NLTR) the same probe tears a gradient rail's whole picture from
line 2 on — that run is in this sprint's report, not here: origin/main's
ROM is not in this tree.

COMPOSITIONS (each built with tools/rail_variant.py from the rail's own
recipe, nothing in the tree changed):
  * split_h_irq_grad_demo plus an own_channel vblank claim: the allocator
    puts it above the re-arm span, and the picture equals the rail's;
  * mode7_chamber plus the HEAVIEST vblank work the allocator admits beside
    it (one byte more is refused, naming scene_mgr's charge), and then 3,000
    B more — an NMI that overruns line 0 by lines: that much DMA actually
    run at the NMI's head leaves the picture equal to the rail's without it.
    (Whether the admitted load also ENDS before line 0 is a budget question
    this file does not assert: the 5,952-B ceiling is the whole VBlank, and
    a hook's own CPU time is charged only if its feature declares
    `vblank_cpu_mc`. mode7_chamber's 820-mc hook was undeclared, so at the
    old admitted limit its HDMAEN landed about 1,100 mc into line 0; m7_barrel
    now declares it (audit-1 F4), and the search below finds the lower limit.)
  * the EXPECTED-TEAR control: racer, whose ch0 is time-shared, DOES tear
    when the re-arm lands late — the probe's sensitivity on this tree.
"""
from __future__ import annotations

import sys
import tomllib
from pathlib import Path

import pytest

from conftest import run_make

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
sys.path.insert(0, str(ROOT / "vendor"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "allocator"))

from machine import Machine  # noqa: E402  (before numpy/PIL)
from nmi_overrun_probe import NmiOverrunProbe, lines_after_vblank_start  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

LINES = (2, 20, 40, 120)
VBLANK_LINES = 262 - 225


def _to_hall(m):
    from test_mill import to_hall
    to_hall(m)


# family -> (make target, rom, drive-to-the-HDMA-scene or None)
FAMILIES = {
    "mode7_matrix": ("mode7_chamber", "mode7_chamber.sfc", None),
    "colour_gradient": ("platformer_stream", "platformer_stream.sfc", None),
    "split_seam_irq": ("split_h_irq_grad_demo", "split_h_irq_grad_demo.sfc", None),
    "band_rowsel": ("mill", "mill.sfc", _to_hall),
}


def _pictures(rom, tmp, tag, setup=None, drive=None, frames=(3, 4, 30)):
    """Boot, drive, run `setup(probe)`, then screenshot `frames` frames
    later -> (pictures, the NMI-end V latched before each)."""
    m = Machine(str(rom))
    try:
        p = NmiOverrunProbe(m, channel=7)
        if drive:
            drive(m)
        else:
            m.advance(20)
        if setup:
            setup(p)
        shots, ends, f = [], [], 0
        for t in frames:
            if t - f - 1:
                m.advance(t - f - 1)
            path = tmp / f"{tag}_{t}.png"
            m.take_screenshot(str(path))          # advances one frame
            f = t
            ends.append(p.nmi_end()[0] if p.installed else None)
            shots.append(np.asarray(Image.open(path).convert("RGB")))
        return shots, ends
    finally:
        Machine.close_current()


def _rows(a, b):
    out = []
    for x, y in zip(a, b):
        if x.shape != y.shape:
            out.append(-1)                         # the picture changed size
        else:
            out.append(int((x != y).any(-1).any(-1).sum()))
    return out


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_a_late_rearm_changes_no_row(family, tmp_path):
    target, rom, drive = FAMILIES[family]
    r = run_make(target)
    assert r.returncode == 0, r.stdout + r.stderr
    rom = BUILD / rom
    for L in LINES:
        late, ends = _pictures(rom, tmp_path, f"late{L}", drive=drive,
                               setup=lambda p: p.set_rearm_line(L))
        assert all(e is not None and L <= e < 225 for e in ends), (
            f"{family}: the probe did not put the NMI's end on line {L} "
            f"(latched {ends}) — the re-arm never ran late")
        end = max(ends)
        ctrl, cends = _pictures(rom, tmp_path, f"ctrl{L}", drive=drive,
                                setup=lambda p: p.set_spin_after_line(end))
        rows = _rows(late, ctrl)
        assert rows == [0] * len(rows), (
            f"{family}: with the re-arm landing on line {L} (NMI ended "
            f"{ends}, control {cends}) the picture differs from the control "
            f"in {rows} rows (-1 = a different picture size)")


# THE EXPECTED-TEAR CONTROL (engine re-arm audit-1 F8). Zero rows on every
# family above is only evidence if the same probe, on the same tree, CAN see a
# tear. racer's race scene is the one composition left that time-shares a
# channel because the pool is full (7 HDMA claims + 2 vblank GP-DMAs, one
# channel each — the allocator's report says so): OAMQ's GP-DMA rewrites
# ch0's configuration every VBlank and only the re-arm puts TMI's back. With
# the re-arm moved onto line L, line 0's init reads the GP-DMA's registers
# and the frame runs garbage — measured 58 rows at L = 2 and at L = 120
# (audit-1 §4.1, and this sprint's own table). The bound is well under that,
# and the composition is read from the build's report so the control cannot
# silently stop being time-shared.
TEAR_MIN_ROWS = 20


def test_a_late_rearm_on_a_time_shared_channel_does_tear(tmp_path):
    r = run_make("racer")
    assert r.returncode == 0, r.stdout + r.stderr
    rep = (BUILD / "rc" / "allocation_report.txt").read_text()
    assert "TIME-SHARED ch0: HDMA tmi + vblank GP-DMA oamq" in rep, (
        "racer no longer time-shares ch0 — pick another expected-tear "
        "control (a composition whose report prints TIME-SHARED)")
    rom = BUILD / "racer.sfc"
    L = 2
    late, ends = _pictures(rom, tmp_path, "late", setup=lambda p: p.set_rearm_line(L))
    assert all(e is not None and L <= e < 225 for e in ends), ends
    ctrl, _ = _pictures(rom, tmp_path, "ctrl",
                        setup=lambda p: p.set_spin_after_line(max(ends)))
    rows = _rows(late, ctrl)
    assert all(n >= TEAR_MIN_ROWS for n in rows), (
        f"racer: a re-arm landing on line {L} changed only {rows} rows of the "
        f"picture on a TIME-SHARED channel — the probe has lost the "
        f"sensitivity the zero-row families above rely on")


# ---------------------------------------------------------------------------
# compositions
# ---------------------------------------------------------------------------

OWN = """name = "ownprobe"
role = "feature"
[[claims.hdma]]
name = "ownq"
registers = ["CGDATA"]
band = "scene"
phase = "vblank"
own_channel = true
[claims.dma]
vblank_bytes_per_frame = 32
vblank_transfers_per_frame = 1
"""


def _globals(mapdir):
    g = {}
    for line in (mapdir / "engine_state_globals.inc").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith(";"):
            k, v = line.split(";")[0].split("=", 1)
            v = v.strip()
            try:
                g[k.strip()] = int(v[1:], 16) if v.startswith("$") else int(v)
            except ValueError:
                pass
    return g


def _channel_of(report: str, claim: str) -> int:
    for line in report.splitlines():
        t = line.split()
        if len(t) > 1 and t[0].startswith("ch") and t[1] == claim:
            return int(t[0][2:])
    raise KeyError(claim)


def test_split_irq_with_an_own_channel_claim(tmp_path):
    from rail_variant import build
    r = run_make("split_h_irq_grad_demo")
    assert r.returncode == 0, r.stdout + r.stderr
    v = build("split_h_irq_grad_demo", tmp_path / "v", py=sys.executable,
              extra_features={"ownprobe": OWN},
              add_to_scene={"split": ["ownprobe"]}, make_first=False)
    mapdir = tmp_path / "v" / "map"
    g = _globals(mapdir)
    ch = _channel_of((mapdir / "allocation_report.txt").read_text(), "ownq")
    assert ch * 16 >= g["ES_SM_HDMA_REARM_BYTES"], (ch, g)
    assert not g["ES_SM_REARM_MASK"] >> ch & 1, (ch, g)
    base, _ = _pictures(BUILD / "split_h_irq_grad_demo.sfc", tmp_path, "base",
                        frames=(60, 120, 180))
    own, _ = _pictures(v, tmp_path, "own", frames=(60, 120, 180))
    assert _rows(base, own) == [0, 0, 0], _rows(base, own)
    late, ends = _pictures(v, tmp_path, "ownlate",
                           setup=lambda p: p.set_rearm_line(120))
    ctrl, _ = _pictures(v, tmp_path, "ownctrl",
                        setup=lambda p: p.set_spin_after_line(max(ends)))
    assert _rows(late, ctrl) == [0, 0, 0], (_rows(late, ctrl), ends)


def _filler(n: int) -> str:
    return ('name = "vbfill"\nrole = "feature"\n[[claims.hdma]]\nname = "vbq"\n'
            'registers = ["CGDATA"]\nband = "scene"\nphase = "vblank"\n'
            f'[claims.dma]\nvblank_bytes_per_frame = {n}\n'
            'vblank_transfers_per_frame = 1\n')


def _admits(tmp: Path, n: int) -> bool:
    from allocate import allocate, AllocationError
    from schemas import load_feature, load_manifest, load_state, StateDecl, load_substrate
    from rail_variant import _scene_features
    sub = load_substrate(ROOT / "allocator" / "substrate.toml")
    feats = {}
    for fp in sorted((ROOT / "engine/features").glob("*/feature.toml")):
        d = load_feature(fp, sub)
        feats[d.name] = d
    fd = tmp / f"f{n}" / "vbfill"
    fd.mkdir(parents=True, exist_ok=True)
    (fd / "feature.toml").write_text(_filler(n))
    feats["vbfill"] = load_feature(fd / "feature.toml", sub)
    game = ROOT / "game" / "mode7_chamber"
    gt = tmp / f"f{n}" / "game.toml"
    gt.write_text(_scene_features((game / "game.toml").read_text(),
                                  "chamber", ["vbfill"]))
    st = game / "state.toml"
    state = load_state(st) if st.exists() else StateDecl((), {})
    try:
        allocate(sub, feats, state, load_manifest(gt))
        return True
    except AllocationError as e:
        _admits.last_refusal = str(e)
        return False


def test_mode7_chamber_with_the_heaviest_admitted_vblank_work(tmp_path):
    from rail_variant import build
    r = run_make("mode7_chamber")
    assert r.returncode == 0, r.stdout + r.stderr
    lo, hi = 1, 6000
    assert _admits(tmp_path, lo) and not _admits(tmp_path, hi)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (mid, hi) if _admits(tmp_path, mid) else (lo, mid)
    n = lo
    assert not _admits(tmp_path, n + 1)
    assert "scene_mgr" in _admits.last_refusal, _admits.last_refusal
    v = build("mode7_chamber", tmp_path / "v", py=sys.executable,
              extra_features={"vbfill": _filler(n)},
              add_to_scene={"chamber": ["vbfill"]}, make_first=False)
    rep = (tmp_path / "v" / "map" / "allocation_report.txt").read_text()
    ch = _channel_of(rep, "vbq")
    hdma = {_channel_of(rep, c) for c in ("bgm", "colb", "colg", "colr",
                                          "mba", "mbd", "tmi")}
    assert ch not in hdma, (ch, rep)            # not time-shared

    def work(p):
        p.set_work(n)                             # n bytes of real DMA at the NMI head

    def run(setup, tag):
        m = Machine(str(v))
        try:
            p = NmiOverrunProbe(m, channel=ch)
            p.install()
            m.advance(20)
            setup(p)
            shots, ends, f = [], [], 0
            for t in (3, 4, 60):
                if t - f - 1:
                    m.advance(t - f - 1)
                path = tmp_path / f"{tag}_{t}.png"
                m.take_screenshot(str(path))
                f = t
                ends.append(p.nmi_end()[0])
                shots.append(np.asarray(Image.open(path).convert("RGB")))
            return shots, ends
        finally:
            Machine.close_current()

    light, lends = run(lambda p: p.set_work(0), "light")
    # the admitted load, then 3,000 B past it: an NMI that overruns line 0
    # by lines (the case the 128-B MVN tore — audit-4 N3)
    for extra in (0, 3000):
        heavy, ends = run(lambda p: p.set_work(n + extra), f"heavy{extra}")
        late = [lines_after_vblank_start(e) for e in ends]
        if extra:
            assert all(x > VBLANK_LINES for x in late), (
                f"{n + extra} B did not push the NMI past line 0 ({late})")
        assert _rows(heavy, light) == [0, 0, 0], (
            f"{n + extra} B of NMI-head DMA beside mode7_chamber ({n} B "
            f"admitted; the NMI ended {late} lines after VBlank began, line 0 "
            f"is {VBLANK_LINES}): the picture differs in {_rows(heavy, light)} rows")
