"""ironworks - the first machines of THE FOUNDRY, played.

A SuperForge FX ROM: the take needs the emulator core with the chip, which
record_pres_gif.py binds for it (`make sffx-core`).

THE TAKE IS A PLAYER WHO READS THE GAME. Title, then straight on along the middle of
the first rooms, z = 288, where no box stands. Whatever machine sees the player is turned to
and shot. The clip opens THEN captures after one has come near, as it goes up in flames in
the middle of the picture, so that the still first frame says what the game is. It runs
CLIP captures from there, as far as the furnace hall.

SCREENSHOTS ONLY, as for every clip. A picture put together from video memory would show a
band of the next one while the chip's pictures are being sent.
"""
import math
import re
from pathlib import Path

from tools.record_gallery_clip import STEP
from vendor.mesen_runner import MemoryType

ROOT = Path(__file__).resolve().parent.parent.parent
ROM = "ironworks"
SETTLE = 61
EXACT = True                            # a frame earlier or later is another fight
CAPTURES = 900                          # a ceiling: the take closes itself
CLIP = 102                              # captures kept: 5.1 s
NEAR = 210                              # world units
THEN = 32                               # captures from there to the first one kept

W = MemoryType.SnesWorkRam
TITLE, PLAY = 0, 2                      # MODE_* in game.inc


def _symbols():
    text = "".join((ROOT / "build/iwf" / f"engine_state_{s}.inc").read_text() for s in ("globals", "play"))
    return {n: int(v, 16) for n, v in re.findall(r"^(\w+) = \$([0-9A-F]+)\b", text, re.M)}


SYM = _symbols()


class Player:
    def __init__(self):
        self.started = self.done = False
        self.n = self.kept = self.near = 0

    def words(self, runner, name, n=1):
        b = runner.read_bytes(W, SYM[name], 2 * n)
        return [int.from_bytes(b[i:i + 2], "little") for i in range(0, 2 * n, 2)]

    def machine(self, runner, x, z, yaw):
        """(distance, degrees off the aim) of the nearest one that is up and sees the player.
        Only the zone's own: the places behind them hold what power-on left there."""
        n = self.words(runner, "US_ZT", 12)[11]
        state, see, xs, zs = (self.words(runner, "US_A_" + k, n) for k in ("STATE", "SEE", "X", "Z"))
        out = []
        for st, s, ax, az in zip(state, see, xs, zs):
            if 6 <= st <= 12 and s:
                dx, dz = ax / 32 - x, az / 32 - z
                out.append((math.hypot(dx, dz), (math.degrees(math.atan2(dx, dz)) - yaw + 180) % 360 - 180))
        return min(out, default=None)

    def __call__(self, runner, i):
        self.n += 1
        pad = {}
        if self.words(runner, "US_MODE")[0] == TITLE:
            pad = {"b": True} if self.n % 60 == 40 else {}
        else:
            x, z = (v / 32 for v in self.words(runner, "US_PX") + self.words(runner, "US_PZ"))
            yaw = self.words(runner, "US_YAW")[0] * 360 / 65536
            m = self.machine(runner, x, z, yaw)
            far, off = m or (9999, math.degrees(math.atan2(160, 288 - z)) - yaw)
            if abs(off) > 3:
                pad["right" if off > 0 else "left"] = True
            if m and abs(off) < 5:
                pad["b"] = True
            if not m or far > 260:
                pad["up"] = True
            if self.near or m and far < NEAR and abs(off) < 25:
                self.near += 1
            self.started = self.near > THEN
        runner.frame_step(STEP, **pad)
        self.kept += self.started
        self.done = self.kept >= CLIP


def make_drive():
    return Player()
