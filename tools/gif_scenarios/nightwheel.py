"""nightwheel - the great wheel comes out of the dark, docks, and turns.

NIGHTWHEEL plays by itself (docs/notes/nightwheel.md), so nothing is held: the take is a piece
of its round, cut by the frame. A count is honest here: the round is a fixed show from
power-on, and nobody touches the pad.

THE LOOP POINT IS A CUT. The round is most of a minute and comes back to its start only
then, so a clip of a few seconds has to jump; it jumps from the wheel at full size back
to the small one far down the shaft. reports/gallery_loop_seams.md has the numbers.
"""
from tools.record_gallery_clip import hold

ROM = "nightwheel"
SETTLE = 540                            # the lamps are lit; the wheel is a small ring
CAPTURES = 130


def make_drive():
    return hold()
