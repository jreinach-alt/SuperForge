"""alpenglow - the harbour: the plane meets the lighthouse, and rocks its wings.

ALPENGLOW is a film (docs/alpenglow.md): Start begins it and nobody steers, so the take
is a piece of it. WHERE IT IS CUT COMES FROM THE FILM'S OWN TIMELINE, not from a frame
count: game/alpenglow/film.toml says in bars of the music when the lighthouse's beam
meets the plane, and the drive waits until the ROM shows that picture. Retime the film
and the clip follows.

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


FROM = picture(FILM["light"]["house"]["meets"] - 1.4)
CAPTURES = FROM * 2 // 3 + LENGTH + 60  # a ceiling: the way there is dropped


class Piece:
    """Start, then nothing: kept from picture first on, for LENGTH captures."""

    def __init__(self, first):
        self.first, self.n = first, 0
        self.started = self.done = False

    def __call__(self, runner, i):
        shown = int.from_bytes(runner.read_bytes(W, _sym("US_SHOWN"), 2), "little")
        self.started = self.started or shown >= self.first
        self.n += self.started
        self.done = self.n >= LENGTH
        runner.frame_step(STEP, **({"start": True} if i < 3 else {}))


def make_drive():
    return Piece(FROM)
