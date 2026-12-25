"""cockpit.py - a drawn frame -> what sffx_cockpit loads (docs/sffx.md, section 4).

The frame is an array of colour numbers 0-31, 256 wide: the picture's lines first, then
the bar's, if there is one. 0 is clear, and so is 16. An 8 x 8 tile takes its colours from one half, 1-15
or 17-31. extra: more tiles, for what changes in play. Tiles that are equal, or equal
when flipped, are stored once; the hardware flips them back.
"""
from __future__ import annotations

import numpy as np

MAX_TILES = {144: 80, 136: 122, 128: 166}  # by the picture's lines: sffx_cockpit's feature.toml
PRIORITY = 1 << 13


def tile_bytes(t) -> bytes:
    """8 x 8 values of 0-15 -> 32 bytes, 4bpp."""
    bit = lambda n: np.packbits((t >> n) & 1, axis=1)[:, 0]
    return np.stack([bit(0), bit(1)], 1).tobytes() + np.stack([bit(2), bit(3)], 1).tobytes()


def words(rgb) -> bytes:
    """n x 3, 0-255 -> CGRAM words."""
    five = np.round(np.clip(rgb, 0, 255) / 255 * 31).astype(int)
    return (five @ (1, 32, 1024)).astype("<u2").tobytes()


class Frame:
    def __init__(self, lines: int):
        self.max, self.tiles, self.at = MAX_TILES[lines], [], {}
        self.first = 2 * 384 - self.max                     # sffx_view.asm: SFV_FONT_TILE
        self.cell(np.zeros((8, 8), int))                    # tile 0 is the clear one

    def cell(self, t) -> int:
        """The map word that shows this tile."""
        t = np.asarray(t, int)
        used = set(np.unique(t)) - {0, 16}
        half = max(used, default=0) >> 4
        if any(c >> 4 != half for c in used):
            raise ValueError(f"a tile mixes colours 1-15 and 17-31: {sorted(used)}")
        t = np.where(t == 16, 0, t) & 15
        for flip, f in ((0, t), (1, t[:, ::-1]), (2, t[::-1]), (3, t[::-1, ::-1])):
            n = self.at.get(f.tobytes())
            if n is not None:
                break
        else:
            flip, n = 0, len(self.tiles)
            if n == self.max:
                raise ValueError(f"more than {self.max} different tiles")
            self.at[t.tobytes()] = n
            self.tiles.append(tile_bytes(t))
        return self.first + n | half << 10 | PRIORITY | flip << 14

    def map(self, drawn) -> np.ndarray:
        h, w = drawn.shape
        if w != 256:
            raise ValueError("a frame is 256 pixels wide")
        drawn = np.pad(drawn, ((0, -h % 8), (0, 0)))
        return np.array([[self.cell(drawn[y:y + 8, x:x + 8]) for x in range(0, 256, 8)] for y in range(0, len(drawn), 8)])

    def pack(self, cells, colours) -> bytes:
        """What sfv_arm reads: the tiles' length, the tiles, the map, 32 colours."""
        tiles = b"".join(self.tiles)
        return len(tiles).to_bytes(2, "little") + tiles + cells.astype("<u2").tobytes() + words(colours)
