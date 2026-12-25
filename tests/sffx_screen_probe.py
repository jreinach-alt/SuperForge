#!/usr/bin/env python3
"""sffx_screen_probe.py - every display frame's screen against the whole pictures.
A helper for tests/test_sffx_bands.py, not a test module: it binds the chip's core.

    python3 tests/sffx_screen_probe.py ROM MAPDIR OWN SHARED TOP FRAMES

OWN, SHARED: SFV_X_TILES and SFV_Z_TILES; TOP: the picture's first line. A whole picture is what
video memory holds at the first stop after ES_SFV_SHOWN has gone up (tools/sffx/screen.py says why
only there). Prints JSON: the pictures, and for each frame since the first the number of the
picture its screen equals, or -1. The first 8 lines are left out: sffx_view's text line.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "tools"), str(ROOT / "tests")]


def main():
    import machine as M
    import numpy as np
    from sffx.screen import screen
    from sffx_probe import symbols
    rom, mapdir = sys.argv[1:3]
    own, shared, top, frames = map(int, sys.argv[3:7])
    sym, MT, m = symbols(mapdir), M.MemoryType, M.Machine(rom)

    def whole(k):
        v = np.frombuffer(m.read_region(MT.SnesVideoRam), np.uint8)
        x, z = (2 * sym[n] for n in ("ES_V_SFV_CHR_Y" if k & 1 else "ES_V_SFV_CHR_X", "ES_V_SFV_CHR_Z"))
        t = np.concatenate([v[x:x + own * 64], v[z:z + shared * 64]]).reshape(504, 4, 8, 2)
        bits = np.unpackbits(t[..., None], axis=4)                      # tile, plane pair, row, plane, column
        ids = sum(bits[:, p >> 1, :, p & 1].astype(int) << p for p in range(8))
        ids = ids.reshape(18, 28, 8, 8).transpose(0, 2, 1, 3).reshape(144, 224)
        c = np.frombuffer(m.read_region(MT.SnesCgRam), "<u2")[:256]
        return np.stack([c & 31, c >> 5 & 31, c >> 10 & 31], 1).astype(np.uint8)[ids][8:].tobytes()

    pads = ({"left": True}, {"right": True, "up": True}, {"left": True, "l": True}, {"up": True})
    at, seen, before = {}, [], 0
    for i in range(frames):
        m.advance(1, {"select": True} if 10 <= i < 30 else pads[i // 45 % 4])
        seen.append((screen(m)[top:top + 144, 16:240] >> 3)[8:].tobytes())
        k = m.read_u16(MT.SnesWorkRam, sym["ES_SFV_SHOWN"])
        if k != before:
            before = k
            if k:
                at[whole(k - 1)] = k - 1
    m.close()
    got = [at.get(s, -1) for s in seen]
    first = next((i for i, k in enumerate(got) if k >= 0), len(got))    # behind the fade
    print(json.dumps(dict(pictures=len(at), frames=got[first:])))


if __name__ == "__main__":
    main()
