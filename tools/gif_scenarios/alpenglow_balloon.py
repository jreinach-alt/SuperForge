"""alpenglow_balloon - over the farms: the evening train, and then the balloon.

The second clip of ALPENGLOW, cut like the first (tools/gif_scenarios/alpenglow.py), but from
bars of the film's own timeline: the train whistles at bar 32 and the balloon's burner lights at
33.87 and 35 ([sound] effects in film.toml). Retime the film and the clip follows.
"""
from tools.gif_scenarios.alpenglow import ROM, SETTLE, Piece, picture  # noqa: F401

FROM = picture(32.4)
LONG = 172                              # captures: until the balloon has passed
CAPTURES = FROM * 2 // 3 + LONG + 60


def make_drive():
    return Piece(FROM, LONG)
