"""alpenglow - the title: the little plane waits, START, and it leaves.

ALPENGLOW is a film (docs/notes/alpenglow.md): START begins it and nobody steers. This take is its
beginning: the title screen as it stands when the console is switched on, then START, and the
first seconds after it.

THE LOOP POINT IS A CUT, as in any film: it never comes back to a picture it has shown.
Its numbers are in reports/gallery_loop_seams.md with the others.
"""
import json
import tomllib
from pathlib import Path

from tools.record_gallery_clip import STEP
from vendor.mesen_runner import MemoryType

ROOT = Path(__file__).resolve().parent.parent.parent
ROM = "alpenglow"
SETTLE = 60
FILM = tomllib.loads((ROOT / "game" / "alpenglow" / "film.toml").read_text())
LENGTH = 140                            # captures: 7 s

W = MemoryType.SnesWorkRam
_J = json.loads((ROOT / "build" / "ag" / "symbol_map.json").read_text())


def _sym(name):
    pool = [*_J["globals"], *_J["scenes"]["film"]["placements"]]
    return next(p for p in pool if p["sym"] == name)["start"]


def picture(bar):
    """The picture that stands at a bar: 30 a second."""
    return round(bar * FILM["bar"] * 30)


WAIT = 44                               # captures on the title before START
CAPTURES = 370


class Title:
    """The title for WAIT captures, START, and what follows."""

    def __init__(self):
        self.started, self.done = True, False

    def __call__(self, runner, i):
        self.done = i + 1 >= CAPTURES
        runner.frame_step(STEP, **({"start": True} if WAIT <= i < WAIT + 3 else {}))


class Piece:
    """Start, then nothing: kept from picture first on, for length captures."""

    def __init__(self, first, length=LENGTH):
        self.first, self.length, self.n = first, length, 0
        self.started = self.done = False

    def __call__(self, runner, i):
        shown = int.from_bytes(runner.read_bytes(W, _sym("US_SHOWN"), 2), "little")
        self.started = self.started or shown >= self.first
        self.n += self.started
        self.done = self.n >= self.length
        runner.frame_step(STEP, **({"start": True} if i < 3 else {}))


def make_drive():
    return Title()
