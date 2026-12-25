"""alpenglow_arch - through the arch, and the land opens.

The second clip of ALPENGLOW, cut like the first (tools/gif_scenarios/alpenglow.py): from
a bar of the film's own timeline. It begins after the last of the recorded pictures
([valley] recorded in film.toml), so what is seen here is drawn live: the rock, the arch,
the plane, and behind them the ground that is streamed and turned.
"""
from tools.gif_scenarios.alpenglow import FILM, LENGTH, ROM, SETTLE, Piece, picture  # noqa: F401

FROM = picture(max(FILM["valley"]["recorded"][1] + 0.7, 53.1))
CAPTURES = FROM * 2 // 3 + LENGTH + 60


def make_drive():
    return Piece(FROM)
