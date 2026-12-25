"""screen.py - what the console shows, for pictures and clips of a game on the chip.

    m = machine.Machine(rom)                (in a process with sffx_core.child_env())
    m.advance(1, pad)
    rgb = screen(m)                         224 x 256 x 3, the display frame just run

THE SCREEN, NOT VIDEO MEMORY. The emulator stops at the picture's lower edge, and by then the
next picture's upload has begun. In every second display frame the tiles that both picture
buffers share are already half the next picture's: a picture put together from video memory
then shows a band of it, lines 72 to 103, that never was on the screen. Whoever needs video
memory (a test) reads it at the first stop after ES_SFV_SHOWN has gone up, and only there.

Unlike Machine.take_screenshot this takes no display frame of its own: the pads stay as they
are, and a clip is every frame of the run.
"""
from __future__ import annotations

import os
import tempfile

import numpy as np
from PIL import Image


def screen(m) -> np.ndarray:
    lib = m._lib
    if not lib.FlushVideoFrame(5000):
        raise RuntimeError("the emulator did not hand its frame over in 5 s")
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "s.png")
        if not lib.TakeScreenshotToFile(path.encode()):
            raise RuntimeError("no screenshot")
        a = np.asarray(Image.open(path).convert("RGB"))
    edge = (len(a) - 224) // 2                          # the emulator draws 239 lines
    return a[edge:edge + 224]
