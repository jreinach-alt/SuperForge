"""sffx_hall - down the lantern nave, black to black.

A SuperForge FX ROM: the take needs the emulator core with the chip, which
record_pres_gif.py binds for it (`make sffx-core`).

THE LOOP POINT IS BLACK. The nave is flown one way, from the first bay past the
crystal towards the far window, so no two moments of a flight are the same picture. But
the scene fades in at boot and out when START is pressed, and one black frame is
like another: the take opens on the boot's black and closes on the
first black capture after the fade-out.

FULL SPEED. UP is held the whole way, the flight's top speed; the turns are the
weave a player makes to pass the crystal, which hangs in the middle at eye height.
The beats read the camera's place along the nave, not a frame count.
"""
import re
from pathlib import Path

from tools.record_gallery_clip import STEP
from vendor.mesen_runner import MemoryType

ROOT = Path(__file__).resolve().parent.parent.parent
ROM = "sffx_hall"
SETTLE = 1
CAPTURES = 160

W = MemoryType.SnesWorkRam


def _sym(name):
    text = "".join(p.read_text() for p in sorted((ROOT / "build" / "sfxh").glob("engine_state_*.inc")))
    return int(re.search(rf"^{name} = \$([0-9A-F]+)$", text, re.M)[1], 16)


ZL, ZH, FADE = _sym("US_ZL"), _sym("US_ZH"), _sym("ES_FADE_CTL")   # FADE: level, then 1 in / 2 out

# where along the nave (world units, 40 at the start, 874 at the far end) what is held
BEATS = ((200, {}), (230, {"r": True}), (285, {}), (328, {"left": True}), (400, {}), (442, {"right": True}),
         (10000, {}))
END = 700


class Nave:
    """Holds what BEATS says for the camera's place; START at the end of the nave."""

    def __init__(self):
        self.done = self.left = False

    def __call__(self, runner, i):
        level, way = runner.read_bytes(W, FADE, 2)
        z = int.from_bytes(runner.read_bytes(W, ZL, 2) + runner.read_bytes(W, ZH, 1), "little") >> 8
        if self.left or z >= END:
            self.left = True
            runner.frame_step(STEP, start=True)
        else:
            runner.frame_step(STEP, up=True, **next(p for to, p in BEATS if z < to))
        self.done = self.left and way == 0 and level == 0


def make_drive():
    return Nave()
