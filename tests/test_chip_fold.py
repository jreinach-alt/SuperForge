"""Rules that only exist because the three chip lanes share one tree.

Each lane shipped its own refusals; these are the cross-lane ones, read from
the allocator's verdict and its emitted symbol map:

  * ONE COPROCESSOR per cart: gsu_ram beside the SA-1 board is refused;
  * MSU-1 is not a board: it composes beside the SuperFX and beside the SA-1;
  * the GP-DMA channel erratum (docs/01) covers the MSU-1 players' transfers,
    both the vblank ones and the forced-blank-band (`phase = "blank"`) ones.
"""
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "tests"))

from test_blank_bands_claim import (BAND_Q, BUDGET, SAFE_GATE,  # noqa: E402
                                     compose_kit)
from test_msu1_claim import MSU, STREAM, SUB, compose, emitted, feature  # noqa: E402
from allocate import AllocationError  # noqa: E402
from schemas import SchemaError  # noqa: E402

GSU = '[[claims.gsu_ram]]\nname = "img"\nkind = "data"\nbytes = 1024\n'
SA1 = 'cart = "sa1"\n'
HDMA = "".join(f'[[claims.hdma]]\nname = "h{i}"\nregisters = ["{r}"]\n'
               f'channel = {i}\n'
               for i, r in enumerate(["BG1HOFS", "BG1VOFS", "BG2HOFS",
                                      "BG2VOFS"]))


def test_superfx_beside_the_sa1_board_is_refused(tmp_path):
    with pytest.raises(AllocationError, match="one board"):
        compose(tmp_path, [feature(tmp_path, "fx", GSU),
                           feature(tmp_path, "sa", SA1)],
                [("s", [])], ["fx", "sa"])


@pytest.mark.parametrize("chip,body", [("fx", GSU), ("sa", SA1)])
def test_msu1_sits_beside_either_coprocessor(tmp_path, chip, body):
    alloc = compose(tmp_path, [feature(tmp_path, chip, body),
                               feature(tmp_path, "msu", MSU)],
                    [("s", [])], [chip, "msu"])
    _, m = emitted(tmp_path, alloc)
    io = m["spaces"]["io_allowed"]
    assert [0x2000, 0x2007] in io
    window = {"fx": SUB.raw["gsu"]["io"], "sa": SUB.raw["sa1"]["io_ports"]}
    other = {"fx": "sa", "sa": "fx"}[chip]
    assert list(window[chip]) in io and list(window[other]) not in io


@pytest.mark.parametrize("claim,name", [(STREAM, "vid"), (BAND_Q + BUDGET, "bq")])
def test_an_msu1_transfer_never_lands_on_channel_5(tmp_path, claim, name):
    """Four HDMA claims and the blank-band gate fill 0-4, so channel 5 is the
    next free number and would be the pick without the erratum."""
    if "phase" in claim and "vblank" in claim:
        claim += "own_channel = true\n"     # a gate refuses a shared one
    alloc = compose_kit(tmp_path, [feature(tmp_path, "act", HDMA),
                                   feature(tmp_path, "vid", claim)],
                        ["act", "vid"], gate=SAFE_GATE + "channel = 4\n")
    chans = alloc.scenes["s"].channels
    assert sorted(c.channel for c in chans if c.phase == "active") == [
        0, 1, 2, 3, 4]
    # not 5 (refused), not 6 (unproven, last)
    assert [c.channel for c in chans if c.name == name] == [7]


@pytest.mark.parametrize("claim", [STREAM, BAND_Q])
def test_an_msu1_transfer_pinned_to_channel_5_is_refused(tmp_path, claim):
    with pytest.raises(AllocationError, match="hardware errata refuse"):
        compose(tmp_path, [feature(tmp_path, "msu", MSU),
                           feature(tmp_path, "vid", claim + "channel = 5\n")],
                [("s", ["vid"])], ["msu"])


# -- a register written at boot only (tap_check beside msu1_fmv2's WRIO) -----------

BOOT = '[[claims.reg]]\nname = "ports"\nregisters = ["WRIO"]\nboot = true\n'
HOLD = '[[claims.reg]]\nname = "latch"\nregisters = ["WRIO"]\n'


def test_a_boot_register_claim_composes_with_a_scenes_own(tmp_path):
    alloc = compose(tmp_path, [feature(tmp_path, "tap", BOOT),
                               feature(tmp_path, "vid", HOLD)],
                    [("s", ["vid"])], ["tap"])
    out, m = emitted(tmp_path, alloc)
    assert [r["name"] for r in m["scenes"]["s"]["reg"]] == ["latch"]
    assert "boot WRIO" in (out / "allocation_report.txt").read_text()


def test_the_same_claim_without_boot_refuses(tmp_path):
    with pytest.raises(AllocationError, match="both write .'WRIO'"):
        compose(tmp_path, [feature(tmp_path, "tap", BOOT.replace("boot = true\n", "")),
                           feature(tmp_path, "vid", HOLD)],
                [("s", ["vid"])], ["tap"])


def test_a_boot_claim_still_refuses_a_global_owner(tmp_path):
    with pytest.raises(AllocationError, match="both write .'WRIO'"):
        compose(tmp_path, [feature(tmp_path, "tap", BOOT),
                           feature(tmp_path, "vid", HOLD)],
                [("s", [])], ["tap", "vid"])


def test_a_boot_claim_in_a_scene_is_refused(tmp_path):
    with pytest.raises(AllocationError, match="belongs in the game's globals"):
        compose(tmp_path, [feature(tmp_path, "tap", BOOT)], [("s", ["tap"])])


def test_boot_and_scene_writes_contradict(tmp_path):
    with pytest.raises(SchemaError, match="before any scene"):
        feature(tmp_path, "tap", BOOT + 'scene_writes = ["WRIO"]\n')
