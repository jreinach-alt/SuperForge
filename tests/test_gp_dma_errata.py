"""GP-DMA on a channel a real console cannot run one on (docs/01 "Erratum:
GP-DMA on channel 5"; allocator/substrate.toml `channels.gp_dma_errata`).

No emulator shows the fault, so nothing here can run it: these prove that every
way a GP-DMA could reach the channel is refused — placement, a pin of each
claim kind, the finished map, the emitted map, a hand-written MDMAEN mask —
and that HDMA keeps the channel."""
import json
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "allocator"))

from allocate import AllocationError, allocate, emit, verify  # noqa: E402
from schemas import (SchemaError, StateDecl, load_feature,  # noqa: E402
                     load_manifest, load_substrate)

SUB = load_substrate(ROOT / "allocator" / "substrate.toml")
BAD, = SUB.gp_dma_refused
LAST, = SUB.gp_dma_unproven
MASK = 1 << BAD

VBLANK = '[[claims.hdma]]\nname = "up"\nregisters = ["CGDATA"]\nphase = "vblank"\n'
KINDS = {
    "vblank": VBLANK,
    "own_channel": VBLANK + "own_channel = true\n",
    # the forced-blank bands' GP-DMA (docs/105): fired from a scanline IRQ
    "blank": VBLANK.replace('"vblank"', '"blank"'),
    "prearmed": '[[claims.hdma]]\nname = "up"\nregisters = ["BG1HOFS"]\n'
                'prearmed_gpdma = true\n',
    "forced_blank": '[[claims.dma_init]]\nname = "up"\nregisters = ["CGDATA"]\n',
}
HDMA_REGS = ("BG1HOFS", "BG1VOFS", "BG2HOFS", "BG2VOFS", "BG3HOFS", "BG3VOFS",
             "MOSAIC", "COLDATA")


def feature(tmp_path, name, body):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "feature.toml").write_text(f'name = "{name}"\nrole = "feature"\n{body}')
    return load_feature(d / "feature.toml", SUB)


def hdma(n, pins=()):
    """n one-channel HDMA claims h0.., pinned where `pins` says."""
    return "".join(
        f'[[claims.hdma]]\nname = "h{i}"\nregisters = ["{HDMA_REGS[i]}"]\n'
        + (f"channel = {pins[i]}\n" if i < len(pins) else "")
        for i in range(n))


# What a scene that fires a `blank` GP-DMA must also compose (docs/105 §3): an
# INIDISP owner that consents, its gate, the scanline timer and a band budget.
BLANK_KIT = {
    "own": '[[claims.reg]]\nname = "disp"\nregisters = ["INIDISP"]\n'
           'gates = ["INIDISP"]\n',
    "gate": '[[claims.hdma]]\nname = "gate"\nregisters = ["BBUS_NULL", '
            '"INIDISP"]\nmode = 1\nindirect = true\nphase = "active"\n'
            'gate_of = "disp"\n',
    "timer": '[[claims.reg]]\nname = "timer"\nregisters = ["HVIRQ"]\n'
             '[claims.dma]\nblank_bytes_per_frame = 512\n'
             'blank_lines_per_frame = 10\n',
}


def build(tmp_path, game="", scope="scene", **bodies):
    if any('phase = "blank"' in b for b in bodies.values()):
        bodies = {**BLANK_KIT, **bodies}
    feats = {n: feature(tmp_path, n, b) for n, b in bodies.items()}
    names = json.dumps(sorted(feats))
    p = tmp_path / "game.toml"
    p.write_text((f'globals = {names}\n[[scene]]\nid = "s"\nfeatures = []\n'
                  if scope == "global" else
                  f'[[scene]]\nid = "s"\nfeatures = {names}\n') + game)
    return allocate(SUB, feats, StateDecl((), {}), load_manifest(p))


def channels(alloc):
    return {c.name: c.channel for c in
            [*alloc.global_channels, *alloc.scenes["s"].channels]}


def test_the_rule_is_data_and_says_why():
    assert (BAD, LAST) == (5, 6)
    assert "never returned" in SUB.gp_dma_refused[BAD]


# --- pins ---------------------------------------------------------------------
@pytest.mark.parametrize("scope", ["scene", "global"])
@pytest.mark.parametrize("kind", KINDS)
def test_a_pin_of_every_gp_dma_kind_is_refused(tmp_path, kind, scope):
    with pytest.raises(AllocationError) as e:
        build(tmp_path, scope=scope, up=KINDS[kind] + f"channel = {BAD}\n")
    msg = str(e.value)
    assert f"on ch{BAD}" in msg and SUB.gp_dma_refused[BAD] in msg, msg


def test_a_game_table_pin_is_refused(tmp_path):
    with pytest.raises(AllocationError, match="hardware errata refuse"):
        build(tmp_path, f"[channels]\nup = {BAD}\n", up=VBLANK)


def test_a_multi_channel_pin_that_reaches_it_is_refused(tmp_path):
    with pytest.raises(AllocationError, match=f"on ch{BAD}"):
        build(tmp_path, up=VBLANK + f"channels = 2\nchannel = {BAD - 1}\n")


@pytest.mark.parametrize("kind", KINDS)
def test_the_neighbours_are_not_refused(tmp_path, kind):
    for ch in (BAD - 1, LAST):
        build(tmp_path, up=KINDS[kind] + f"channel = {ch}\n")


def test_hdma_may_be_pinned_there(tmp_path):
    alloc = build(tmp_path, act=hdma(1, pins=(BAD,)))
    assert channels(alloc) == {"h0": BAD}


# --- placement ----------------------------------------------------------------
def test_hdma_still_fills_it(tmp_path):
    assert BAD in channels(build(tmp_path, act=hdma(8))).values()


def test_placement_skips_it_and_takes_the_unproven_channel_last(tmp_path):
    """HDMA on 0-3 (the layout that hung the demo): two own_channel GP-DMAs
    took ch4 and ch5. Now 4 and 7; the third gets 6; the fourth is refused."""
    def go(n):
        ups = {f"up{i}": KINDS["own_channel"].replace('"up"', f'"up{i}"')
               for i in range(n)}
        return channels(build(tmp_path, act=hdma(4), **ups))
    assert [go(3)[f"up{i}"] for i in range(3)] == [4, 7, LAST]
    assert BAD not in [go(2)["up0"], go(2)["up1"]]
    with pytest.raises(AllocationError, match=f"may not use ch{BAD}"):
        go(4)


def test_a_time_share_is_preferred_to_the_unproven_channel(tmp_path):
    """HDMA on every channel but the unproven one: the GP-DMA shares a proven
    channel (the re-arm handles that) and the report says which rule left the
    other idle."""
    alloc = build(tmp_path, act=hdma(7, pins=(0, 1, 2, 3, 4, BAD, 7)),
                  up=VBLANK)
    assert channels(alloc)["up"] not in (BAD, LAST)
    assert "GP-DMA errata" in alloc.share_why and f"ch{LAST}" in alloc.share_why


def test_a_blank_gp_dma_is_never_placed_there(tmp_path):
    """HDMA on 0-3 and the gate: the band's GP-DMA may not share a channel
    with either, and skips the refused one."""
    got = channels(build(tmp_path, act=hdma(4), up=KINDS["blank"]))
    assert sorted(v for k, v in got.items() if k != "up") == [0, 1, 2, 3, 4]
    assert got["up"] == 7, got


@pytest.mark.parametrize("claim", ["fv2_bq", "fv2_bc", "fv2_vq"])
def test_the_film_rail_is_refused_the_channel(tmp_path, claim):
    """The shipped MSU-1 film, whose band copies are the tree's only `blank`
    GP-DMAs, with one of its three stream claims pinned to the bad channel."""
    game = tmp_path / "msu1_fmv_demo"
    shutil.copytree(ROOT / "game/msu1_fmv_demo", game)
    toml = game / "game.toml"
    plain = toml.read_text()

    def run(ch):
        toml.write_text(plain + f"\n[channels]\n{claim} = {ch}\n")
        r = subprocess.run(
            [sys.executable, str(ROOT / "allocator/allocate.py"), "--game",
             str(game), "--features-dir", str(ROOT / "engine/features"),
             "--out", str(tmp_path / "out")], capture_output=True, text=True,
            cwd=ROOT)
        return r.returncode, r.stdout + r.stderr
    rc, out = run(BAD)
    assert rc != 0 and f"{claim} (msu1_fmv2) is a GP-DMA" in out \
        and f"on ch{BAD}" in out, out
    rc, out = run(BAD - 1)
    assert rc == 0, out


# --- the finished map, and the emitted one ------------------------------------
def test_verify_refuses_a_map_moved_there_after_the_solver(tmp_path):
    for kind in ("vblank", "blank", "prearmed"):
        alloc = build(tmp_path, up=KINDS[kind])
        sm = alloc.scenes["s"]
        sm.channels = [replace(c, channel=BAD) if c.name == "up" else c
                       for c in sm.channels]
        with pytest.raises(AssertionError, match="VERIFY.*hardware errata"):
            verify(alloc)
    alloc = build(tmp_path, up=KINDS["forced_blank"] + "channel = 0\n")
    sm = alloc.scenes["s"]
    sm.dma_inits = [(replace(d, channel=BAD), s, w) for d, s, w in sm.dma_inits]
    with pytest.raises(AssertionError, match="VERIFY.*hardware errata"):
        verify(alloc)


def lint(tmp_path, jmap, asm="    rts\n"):
    (tmp_path / "map.json").write_text(json.dumps(jmap))
    (tmp_path / "t.asm").write_text(".p816\n.smart\n" + asm)
    r = subprocess.run(
        [sys.executable, str(ROOT / "allocator" / "no_literals.py"),
         "--partial-files", "--map", str(tmp_path / "map.json"),
         str(tmp_path / "t.asm")], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def emitted(tmp_path, **bodies):
    emit(build(tmp_path, **bodies), tmp_path / "out")
    return json.loads((tmp_path / "out" / "symbol_map.json").read_text())


@pytest.mark.parametrize("kind", KINDS)
def test_the_gate_refuses_a_planted_emitted_map(tmp_path, kind):
    pin = "channel = 0\n" if kind == "forced_blank" else ""
    jmap = emitted(tmp_path, up=KINDS[kind] + pin)
    assert lint(tmp_path, jmap)[0] == 0
    key = "dma_init" if kind == "forced_blank" else "channels"
    up, = [c for c in jmap["scenes"]["s"][key] if c["name"] == "up"]
    up["ch"] = BAD
    rc, out = lint(tmp_path, jmap)
    assert rc == 1 and "[gp-dma]" in out and f"ch{BAD}" in out, out


def test_the_gate_accepts_hdma_there(tmp_path):
    rc, out = lint(tmp_path, emitted(tmp_path, act=hdma(1, pins=(BAD,))))
    assert rc == 0, out


# --- hand-written MDMAEN ------------------------------------------------------
@pytest.mark.parametrize("asm", [
    "    lda #(1 << ES_H_H0_CH)\n    sta a:$420B\n",
    "    lda #(1 << ES_H_H0_CH)\n    tsb a:$420B\n",
    "FIRE = $420B\n    lda #(1 << ES_H_H0_CH)\n    sta a:FIRE\n",
    # the channel-mask override does not excuse the channel
    f"    lda #${MASK:02X} ; CHANNEL-LINT: ok — a test\n    sta a:$420B\n",
    f"    lda #(1 << ES_H_H1_CH)\n    ora #%{MASK:08b} ; CHANNEL-LINT: ok — x\n"
    "    sta a:$420B\n",
])
def test_a_hand_written_fire_of_an_hdma_channel_is_refused(tmp_path, asm):
    jmap = emitted(tmp_path, act=hdma(2, pins=(BAD, 0)))
    rc, out = lint(tmp_path, jmap, asm)
    assert rc == 1 and "[gp-dma]" in out, out


@pytest.mark.parametrize("asm", [
    "    lda #(1 << ES_H_H0_CH)\n    sta a:$420C\n",     # HDMAEN
    "    lda #(1 << ES_H_H1_CH)\n    sta a:$420B\n",     # another channel
])
def test_other_masks_are_not_refused(tmp_path, asm):
    jmap = emitted(tmp_path, act=hdma(2, pins=(BAD, 0)))
    rc, out = lint(tmp_path, jmap, asm)
    assert "[gp-dma]" not in out, out


# --- the diagnostic ROM's way past it -----------------------------------------
FAULT = '[gp_dma_fault_test]\nup = "the console test"\n'


def test_a_fault_test_lets_its_own_pin_stand(tmp_path):
    alloc = build(tmp_path, FAULT, up=VBLANK + f"channel = {BAD}\n")
    assert channels(alloc) == {"up": BAD}
    emit(alloc, tmp_path / "out")
    assert "FAULT TEST" in (tmp_path / "out/allocation_report.txt").read_text()
    jmap = json.loads((tmp_path / "out" / "symbol_map.json").read_text())
    rc, out = lint(tmp_path, jmap,
                   "    lda #(1 << ES_H_UP_CH)\n    sta a:$420B\n")
    assert rc == 0, out


def test_a_fault_test_excuses_only_the_claim_it_names(tmp_path):
    with pytest.raises(AllocationError, match="other"):
        build(tmp_path, FAULT, up=VBLANK + f"channel = {BAD}\n",
              other=KINDS["forced_blank"].replace('"up"', '"other"')
              + f"channel = {BAD}\n")


def test_a_fault_test_that_excuses_nothing_is_refused(tmp_path):
    with pytest.raises(AllocationError, match="excuses nothing"):
        build(tmp_path, FAULT, up=VBLANK)


def test_a_fault_test_needs_its_reason(tmp_path):
    with pytest.raises(SchemaError, match="needs the reason"):
        build(tmp_path, '[gp_dma_fault_test]\nup = ""\n', up=VBLANK)


def test_only_the_copy_test_uses_it():
    """Every other game is refused the channel. A second entry here is a
    decision about real hardware, not a build fix."""
    used = {p.parent.name for p in (ROOT / "game").glob("*/game.toml")
            if load_manifest(p).gp_dma_fault_test}
    assert used == {"gsu_copytest"}


# --- the ROM census -----------------------------------------------------------
def census(tmp_path, code):
    rom = tmp_path / "t.sfc"
    rom.write_bytes(bytes(64) + code + bytes(64))
    r = subprocess.run([sys.executable, str(ROOT / "tools/mdmaen_census.py"),
                        str(rom)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def test_the_census_reads_the_mask_from_the_rom(tmp_path):
    sta, sta_long = bytes.fromhex("8d0b42"), bytes.fromhex("8f0b4200")
    lda = lambda m: bytes([0xA9, m])  # noqa: E731
    for store in (sta, sta_long):
        rc, out = census(tmp_path, lda(MASK) + store)
        assert rc == 1 and f"fires ch[{BAD}]" in out, out
        assert census(tmp_path, lda(0x02) + store)[0] == 0
    rc, out = census(tmp_path, b"\xad\x00\x03" + sta)
    assert rc == 0 and "UNRESOLVED" in out, out
