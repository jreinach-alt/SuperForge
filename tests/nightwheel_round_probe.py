#!/usr/bin/env python3
"""nightwheel_round_probe.py — one whole round of the show and into the next, on ONE region.

A helper for tests/test_nightwheel_pal.py (the region is set once per process):

    SF_REGION=pal python3 tests/nightwheel_round_probe.py ROM [EVERY [SECONDS]]

Prints `NWROUND {json}`. Times are real seconds off the master clock:
  steps    when each step of the script began, through the second round's third
  words    every line of words that stood on the screen, read off the sprites: text,
           first and last second
  title    first and last second of the title's big letters, and how many frames
  title2   when they came back in the second round
  frames, wrong   every EVERYth picture against the independent drawing, fades left out
  music    four times a second, the eight voices' pitches as the sound chip has them (the
           register keeps the last note's: a short one may have died away already)
  late, pictures, again, used, ends   the show's figures as the first round ends
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "tests")]
HZ = {"ntsc": 21_477_270, "pal": 21_281_370}
ENDING = 11


def lines(oam: bytes, glyph: dict) -> list[str]:
    """the small letters on the screen, line by line"""
    rows = {}
    for e in range(48, 128):
        x, y, tile, look = oam[e * 4:e * 4 + 4]
        if y < 224 and look & 0x0F == 0x07 and tile in glyph:   # palette 3, the second table
            rows.setdefault(y, []).append((x, glyph[tile]))
    out = []
    for y in sorted(rows):
        text, last = "", None
        for x, ch in sorted(rows[y]):
            text += " " * (0 if last is None else (x - last) // 8 - 1) + ch
            last = x
        out.append(text)
    return out


def main():
    import machine as M
    import mesen_runner as R
    from mesen_runner import MemoryType as T
    import nightwheel_reference as C
    import numpy as np
    from PIL import Image
    import tempfile
    every = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    limit = float(sys.argv[3]) if len(sys.argv) > 3 else 200.0
    hz, sym, m, ref = HZ[os.environ["SF_REGION"]], C.symbols(), M.Machine(sys.argv[1]), C.Reference()
    glyph = {b: chr(32 + i) for i, b in enumerate((ROOT / "build/assets/nw_glyph.bin").read_bytes()) if b}
    shot = str(Path(tempfile.mkdtemp()) / "f.png")

    def clock():
        buf = (ctypes.c_uint8 * R._SNES_STATE_BUF_BYTES)()
        m._lib.GetConsoleState(ctypes.cast(buf, ctypes.c_void_p), R._CONSOLE_TYPE_SNES)
        return int.from_bytes(bytes(buf)[0:8], "little") / hz
    m.advance(1)
    zero, recs, jobs, held = clock(), {}, {}, {}
    steps, words, title, music, wrong, frames, figures = [], {}, [], [], [], 0, None
    m.advance(12)
    f, step, round_two = 12, None, False
    while clock() - zero < limit:
        f += 1
        now, r = clock() - zero, C.record(m, sym, T)
        r["bright"] = m.read_bytes(T.SnesWorkRam, sym["ES_SM_NMI"][0] + 1, 1)[0]
        recs[f] = r
        jobs[C.u16(r["mbox"], 4)] = r["job"]
        if r["step"] != step:
            step = r["step"]
            steps.append((step, now))
            if step == 0 and len(steps) > 1:
                round_two = True
        if round_two and step == 2:
            break
        for text in lines(r["oam"], glyph):
            words.setdefault(text, [now, now])[1] = now
        big = sum(r["oam"][e * 4 + 1] < 224 and r["oam"][e * 4 + 3] & 0x0F == 0x06 for e in range(48, 128))
        if big == 40:                           # ten letters of four sprites
            title.append(now)
        if now * 4 >= len(music):
            d = bytes(m.read_bytes(T.SpcDspRegisters, 0, 128))
            music.append([int.from_bytes(d[v * 16 + 2:v * 16 + 4], "little") for v in range(8)])
        if step == ENDING:
            d = r["diag"]
            figures = dict(late=C.u16(d, 16), pictures=C.u16(d, 14), again=C.u16(d, 20),
                           used=C.u16(d, 22), ends=[C.u16(d, 2), C.u16(d, 4)])
        if f % every == 0:
            held[f] = np.asarray(Image.open(m.take_screenshot(shot)).convert("RGB")).astype(int)
        else:
            m.advance(1)
        for g in [g for g in held if g <= f - 2 and g - 2 in recs]:
            im = held.pop(g)
            dim = recs[g]["bright"] < 15 or recs[g - 1]["bright"] < 15 or recs[g + 1]["bright"] < 15
            best = None if dim else ref.best(im, jobs, recs, g)
            if best is not None:
                frames += 1
                if best[0]:
                    wrong.append((g, recs[g]["step"], recs[g]["cam"], best[0]))
        for g in [g for g in recs if g < f - 8]:
            del recs[g]
    m.close()
    print("NWROUND " + json.dumps(dict(
        steps=steps, words=words, title=[title[0], title[-1], len(title)] if title else [],
        title2=[t for t in title if len(steps) > 12 and t > steps[12][1]][:1], frames=frames, wrong=wrong,
        music=music, **(figures or {}))))


if __name__ == "__main__":
    main()
