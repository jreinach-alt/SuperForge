"""view.py - alpenglow's panorama, by heading.

  heading  0..65535, 0 = north (-y), growing LEFT (west)
"""
from __future__ import annotations

PANO = 1024                             # px of panorama in a full turn


def pano_x(heading):
    """The panorama column at the screen's left edge: x grows to the right."""
    return (-heading * PANO // 65536 - 128) % PANO
