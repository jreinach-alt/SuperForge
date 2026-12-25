#!/usr/bin/env python3
"""shot_sffx.py - a screenshot of a SuperForge FX game, to look at. Not a test.

    python3 tools/shot_sffx.py ROM.sfc OUT.png [--frame N] [--hold BUTTON ...]

Boots the ROM on the emulator core with the chip (`make sffx-core`), lets it run to display
frame N (default 120, two seconds) with the named buttons held from frame 60 on, and saves
the screen. Buttons: up down left right a b x y l r start select.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))
import sffx_core  # noqa: E402

FROM = 60                               # the fade-in is over; buttons count from here


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--frame", type=int, default=120)
    ap.add_argument("--hold", action="append", default=[], metavar="BUTTON")
    a = ap.parse_args()
    if not a.rom.is_file():
        raise SystemExit(f"{a.rom} is not there: build it first, make {a.rom.stem}")
    try:
        os.environ["SF_MESEN_CORE"] = sffx_core.core_path()     # before the harness binds one
    except sffx_core.SffxCoreError as e:
        raise SystemExit(str(e))
    from machine import Machine
    m = Machine(str(a.rom))
    m.advance(min(a.frame, FROM), {})
    if a.frame > FROM:
        m.advance(a.frame - FROM, {b: True for b in a.hold})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    m.take_screenshot(str(a.out))
    print(f"{a.out}: {a.rom.name} at display frame {a.frame}")


if __name__ == "__main__":
    main()
