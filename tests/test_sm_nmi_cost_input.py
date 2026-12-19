"""`tools/sm_nmi_cost.py --hook` drives input, and m7_barrel's declaration holds.

engine re-arm audit-2 F4: the first --hook pass sampled idle frames, so
m7_barrel declared 820 mc for a hook that costs 1,376 on the frames the bow
changes (mb_point runs only then). The tool now holds pad patterns while it
times the hook; this case is the regression for the one rail whose hook was
input-sensitive:

  * the measured CPU with Down held is greater than idle (the driver really
    delivers input — a driver that silently delivered none would measure the
    same number twice and still 'pass' a bound);
  * the worst measured value is within what `m7_barrel` declares as
    `vblank_cpu_mc`.

The output read is the master clock at the hook's entry and return (the tool's
own breakpoints) against the declaration in the feature's TOML, not a proxy.
The other five declaring rails take ~100 s each at the full 14 patterns; run
`python tools/sm_nmi_cost.py --hook build/<rail>.sfc` to re-measure them.
"""
import sys
import tomllib
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
ROM = SUPERFORGE / "build" / "mode7_chamber.sfc"
sys.path.insert(0, str(SUPERFORGE / "tools"))

pytestmark = pytest.mark.skipif(
    not ROM.exists(), reason="build/mode7_chamber.sfc — run `make mode7_chamber`")


def test_the_barrel_hook_costs_more_with_the_bow_moving_and_the_declaration_covers_it():
    from sm_nmi_cost import hook_cpu
    toml = tomllib.loads(
        (SUPERFORGE / "engine/features/m7_barrel/feature.toml").read_text())
    declared = toml["claims"]["dma"]["vblank_cpu_mc"]
    out = hook_cpu(ROM, pads=(("idle", {}), ("down", {"down": True}),
                              ("up", {"up": True})), samples=60)
    pad = out["per_pad"]
    assert pad["down"]["cpu"] > pad["idle"]["cpu"], (
        f"holding Down did not change the hook's cost ({pad}): the driver is "
        "not delivering input, or the bow no longer branches on it")
    worst = max(p["cpu"] for p in pad.values())
    assert worst <= declared, (
        f"m7_barrel declares {declared} mc but its hook reaches {worst} mc "
        f"({pad}); raise vblank_cpu_mc (measured max + 2%, rounded up to 10)")
