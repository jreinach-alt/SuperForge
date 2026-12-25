#!/usr/bin/env python3
"""shot_sffx.py - a screenshot of a SuperForge FX game, to look at. Not a test.

    python3 tools/shot_sffx.py ROM.sfc OUT.png                     two seconds after boot
    python3 tools/shot_sffx.py ROM.sfc OUT.png --then 60 --then 90 up right --then 2 a --then 30

Each --then is a number of display frames (60 a second) and the buttons held during them;
they follow one another from power-on, and the picture is taken after the last. The fade-in
takes about 40 frames. Buttons: up down left right a b x y l r start select.

ONE PICTURE A RUN, and that is on purpose: taking a screenshot lets the game run one display
frame further, with no button held, so in a longer script every step behind it would come a
frame late. The same script gives the same picture every time; for a second picture call
the tool again. (tests/sffx_probe.py takes several in one run: its `shoot` spends a frame
each, and a pilot that counts frames has to know that.)

Needs the emulator core with the chip: `make sffx-core`. To PLAY a ROM: tools/play.py.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))
import sffx_core  # noqa: E402

BUTTONS = ("up", "down", "left", "right", "a", "b", "x", "y", "l", "r", "start", "select")


def step(words):
    """["90", "up", "right"] -> (90, {"up": True, "right": True})"""
    bad = [w for w in words[1:] if w not in BUTTONS]
    if not words[0].isdigit() or int(words[0]) < 1 or bad:
        raise SystemExit(f"--then {' '.join(words)}: a number of frames, then any of {' '.join(BUTTONS)}")
    return int(words[0]), {w: True for w in words[1:]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--then", action="append", nargs="+", default=[], metavar=("FRAMES", "BUTTON"))
    a = ap.parse_args()
    script = [step(w) for w in a.then or [["120"]]]
    if not a.rom.is_file():
        raise SystemExit(f"{a.rom} is not there: build it first, make {a.rom.stem}")
    try:
        os.environ["SF_MESEN_CORE"] = sffx_core.core_path()     # before the harness binds one
    except sffx_core.SffxCoreError as e:
        raise SystemExit(str(e))
    from machine import Machine
    m = Machine(str(a.rom))
    for frames, pad in script:
        m.advance(frames, pad)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    m.take_screenshot(str(a.out))
    print(f"{a.out}: {a.rom.name} after {sum(n for n, _ in script)} display frames")


if __name__ == "__main__":
    main()
