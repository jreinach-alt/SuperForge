#!/usr/bin/env python3
"""frame_scan.py: finds the frames a game was too slow for.

    python3 tools/frame_scan.py build/racer.sfc --map build/rc/symbol_map.json --tick US_RACE_TICK \
        --frames 1800 --pads "0 start, 60 -, 90 b, 600 b+left, 640 b"

Plays a ROM in the emulator and reads, after every frame, a counter the game steps
once per pass of its main loop. A frame in which the counter stood still is a frame
whose work ran past the next VBlank: the player saw the last picture twice. That is
the one number that cannot lie about it. A measured cost can: work that overran ends
early in the NEXT frame and reads as cheap.

  --tick   the counter: a symbol from --map, or an address in work RAM (0x1234).
           Not a VBlank counter: one the NMI steps never misses. If your game has
           none, one `inc` in the scene's tick is all it takes.
  --load   optional: a word where the game leaves the scanline its work ended on
           (read $2137 / $213D at the end of the tick). Then the dearest frames
           are listed too, in lines of work.
  --step   how much the counter moves a frame (1)
  --from   the frame to start judging at. By default, the first one that ticks
  --pads   what the player does: "FRAME BUTTONS, ...", held until the next entry;
           - is nothing. A file name works too, one entry a line

A scene change is a run of still frames and is listed as one. Exit 1 if any frame was
missed. Grown from the scan that found SUPERFORGE GT's last two slow frames, both of
them in places nobody thought to measure: so scan whole levels, not moments.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "vendor"))
from machine import Machine, MemoryType  # noqa: E402

W = MemoryType.SnesWorkRam


def address(name: str, jmap: Path | None) -> int:
    """A symbol of the map (any scene's, or a global), or a number."""
    if re.fullmatch(r"0x[0-9a-fA-F]+|\d+", name):
        return int(name, 0)
    if jmap is None:
        raise SystemExit(f"frame_scan: `{name}` is a symbol: --map build/<game>/symbol_map.json says where it is")
    found = {}

    def walk(o):
        if isinstance(o, dict):
            if o.get("sym") == name and "start" in o:
                found[o["start"]] = o
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(json.loads(jmap.read_text()))
    if len(found) != 1:
        raise SystemExit(f"frame_scan: {name}: " + ("not in that map" if not found else f"at {len(found)} addresses, one a scene: give the address"))
    return next(iter(found))


def pads(text: str) -> dict:
    """{frame: {button: True}}"""
    if text and Path(text).is_file():
        text = Path(text).read_text()
    out = {}
    for entry in re.split(r"[,\n]", text):
        entry = entry.split("#")[0].split()
        if entry:
            held = "" if len(entry) < 2 or entry[1] == "-" else entry[1]
            out[int(entry[0])] = {b.lower(): True for b in held.split("+") if b}
    return out


def scan(rom, tick: int, frames: int, script=None, load: int | None = None, step: int = 1, start: int | None = None,
         each=None) -> dict:
    """each(machine, frame) runs before every frame, for a test that slows one down.
    {"judged", "from", "missed": [(first frame, how many)], "dear": [(lines, frame)], "end"}"""
    script = script or {}
    missed, dear, held, judged = [], [], {}, 0
    with Machine(str(rom)) as m:
        prev = m.read_u16(W, tick)
        for i in range(frames):
            held = script.get(i, held)
            if each:
                each(m, i)
            m.advance(1, pad1=held)
            now = m.read_u16(W, tick)
            moved, prev = (now - prev) & 0xFFFF, now
            if start is None and moved == step and i > 1:
                start = i
            if start is None or i < start:
                continue
            judged += 1
            if moved == 0:
                if missed and sum(missed[-1]) == i:
                    missed[-1] = (missed[-1][0], missed[-1][1] + 1)
                else:
                    missed.append((i, 1))
            elif load is not None:
                v = m.read_u16(W, load) & 0x1FF
                dear.append((v - 225 if v >= 225 else v + 262 - 225, i))
    return {"judged": judged, "from": start, "missed": missed, "dear": sorted(dear, reverse=True)[:8]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom", type=Path)
    ap.add_argument("--map", type=Path)
    ap.add_argument("--tick", required=True)
    ap.add_argument("--load")
    ap.add_argument("--step", type=int, default=1)
    ap.add_argument("--from", dest="start", type=int)
    ap.add_argument("--frames", type=int, default=1800)
    ap.add_argument("--pads", default="")
    a = ap.parse_args()
    r = scan(a.rom, address(a.tick, a.map), a.frames, pads(a.pads), address(a.load, a.map) if a.load else None, a.step, a.start)
    if r["from"] is None:
        print(f"{a.rom.name}: {a.tick} never moved by {a.step} in {a.frames} frames. Is it the right counter, and did the game start?")
        return 2
    n = sum(k for _, k in r["missed"])
    print(f"{a.rom.name}: {r['judged']} frames from frame {r['from']}, {n} missed" + (":" if n else ". Every frame made it."))
    for f, k in r["missed"]:
        print(f"  frame {f}" + (f" to {f + k - 1} ({k} in a row: a scene change, or a load)" if k > 1 else ""))
    for v, f in r["dear"]:
        print(f"  frame {f}: {v} of 262 lines of work")
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
