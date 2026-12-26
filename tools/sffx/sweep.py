#!/usr/bin/env python3
"""sweep.py - is there a view in this world that is too full for the chip?

    python3 tools/sffx/sweep.py sffx_room [--worst 5] [--step 50] [--turns 16]

A picture holds 368 triangles, and no line of the screen more than 128 of them
(docs/notes/sffx.md section 3). Screenshots do not show how near a world is to that: the crowded
views are the long ones, from a corner through a door. This draws the world from every
place and in every direction that tools/gen_NAME.py's sweep() names, on the chip's
reference model, and lists the fullest. It ends with an error when triangles were left out.

Needs vendor/sffx_chip. A view takes the model about half a second.

A generator offers sweep(step, turns) -> (dl.Image, iterable of (words, make)), where
make(n) is the game's display list for that view as picture n: gen_sffx_room.py's is ten
lines and the one to copy.
"""
import argparse
import importlib
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "vendor")]
import sffx_core  # noqa: E402
from sffx import dl  # noqa: E402

AT = 0x4000                             # where the lists lie: anywhere outside the frame stores


def run(name: str, **kw):
    """-> [(crowding 0..1, words, counts)], fullest first."""
    sys.path.insert(0, str(sffx_core.reference()))
    chip = importlib.import_module("ref.chip")
    limits = tomllib.loads((ROOT / "allocator/substrate.toml").read_text())["sffx"]
    img, views = importlib.import_module(f"gen_{name}").sweep(**kw)
    c, out = chip.Chip(img.rom()), []
    for i, (words, make) in enumerate(views):
        for n in (0, 1)[i > 0:]:                        # picture 0 also loads what the chip keeps
            commands, matrices = make(n).close()
            c.ram[AT:AT + len(commands)] = commands
            c.ram[AT + dl.MTX_AT:AT + dl.MTX_AT + len(matrices)] = matrices
            job = c.run(dl.RAM | AT)
        p = job.perf
        out.append((max(p["kept"] / limits["max_triangles"], p["peak_active"] / limits["max_active"]), words,
                    dict(kept=p["kept"], line=p["peak_active"], lost=p["dropped"], error=job.error)))
    return sorted(out, key=lambda v: (-v[2]["lost"], -v[0])), limits


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game", help="NAME of tools/gen_NAME.py")
    ap.add_argument("--worst", type=int, default=5)
    ap.add_argument("--step", type=int, default=50, help="world units between places")
    ap.add_argument("--turns", type=int, default=16, help="directions at each")
    a = ap.parse_args()
    try:
        views, limits = run(a.game, step=a.step, turns=a.turns)
    except sffx_core.SffxCoreError as e:
        raise SystemExit(str(e))
    print(f"{len(views)} views. The fullest ({limits['max_triangles']} triangles a picture and "
          f"{limits['max_active']} on a line are the limits):")
    for _, words, n in views[:a.worst]:
        print(f"  {n['kept']:4} triangles, {n['line']:3} on the fullest line"
              f"{', ' + str(n['lost']) + ' LEFT OUT (error ' + str(n['error']) + ')' if n['lost'] else ''}: {words}")
    lost = sum(1 for v in views if v[2]["lost"])
    if lost:
        raise SystemExit(f"{lost} views lose triangles: fewer cells far away (Mesh.quad's cells), or draw less of "
                         f"the world at once")


if __name__ == "__main__":
    main()
