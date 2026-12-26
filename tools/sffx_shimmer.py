#!/usr/bin/env python3
"""sffx_shimmer.py - how much far surfaces of ironworks_tour shimmer (docs/notes/sffx.md, section 5).

    python3 tools/sffx_shimmer.py BUILD [OUT]        BUILD: a build directory of ironworks_tour

From the middle of every room it looks through every one of its doors, straight and 20
degrees to the side, takes a step forward too small to see, and counts what changed: two
pictures of the same view out of VRAM, for steps of 1/16, 1/4 and 1 world unit (the pad's
top speed is 5.5 a picture). What changes on a surface that did not visibly move is
shimmer: the last figure sets the change against what the floor's own movement would make
of a filtered picture (its slope from row to row, times how far the row moved). A chip that filters its textures is measured with the same command.

Rows, with a floor 63 units below the eye: 88-105 show it 256 to 544 units away (more
than two texels a pixel in depth), 106-143 nearer. Run it with the chip's core in the
environment (vendor/sffx_core.py); OUT gets a still and a map of the changes.
"""
import json
import math
import os
import pickle
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "tools")]
import mesen_runner  # noqa: E402,F401  (before numpy: its loader note)
import numpy as np  # noqa: E402
import sffx_core  # noqa: E402
from PIL import Image  # noqa: E402
from warden_probe import picture  # noqa: E402

STEPS = (1 / 16, 1 / 4, 1)
BANDS = {"whole": (0, 144), "rows 88-105": (88, 106), "rows 106-143": (106, 144)}


def views(build):
    """(room, x, z, yaw) from the middle of each room at each open door."""
    grid = np.frombuffer((build / "iron_gen/walk.bin").read_bytes(), np.uint8).reshape(128, 128)
    out = []
    for room in range(16):
        cx, cz = 256 + room % 4 * 512, 256 + room // 4 * 512
        for yaw, (dx, dz) in enumerate(((0, 1), (1, 0), (0, -1), (-1, 0))):
            x, z = (cx + 255 * dx) // 16, (cz + 255 * dz) // 16
            if 0 <= x < 128 and 0 <= z < 128 and grid[z, x]:
                out += [(room, cx, cz, yaw * math.pi / 2 + a) for a in (0, math.radians(20))]
    return out


def main(build, out=None):
    build = Path(build)
    keys, look = bytearray(), views(build)
    key = lambda x, z, yaw: struct.pack("<IIHHh", round(x * 256), round(z * 256), 63 * 256, round(yaw * 65536 / math.tau) & 65535, 0)
    for step in STEPS:
        for _, x, z, yaw in look:           # an even picture and the next: the same lamps
            keys += key(x, z, yaw) + key(x + step * math.sin(yaw), z + step * math.cos(yaw), yaw)
    route = (build / "iron_gen/route.bin").read_bytes()
    rom = (build / "ironworks_tour.sfc").read_bytes()
    assert rom.count(route) == 1 and len(keys) <= len(route)
    work = build / "shimmer"
    work.mkdir(exist_ok=True)
    test = work / "test.sfc"
    test.write_bytes(rom.replace(route, bytes(keys) + route[len(keys):]))
    subprocess.run([sys.executable, str(ROOT / "tools/fix_checksum.py"), str(test)], check=True, stdout=subprocess.DEVNULL)
    n = len(keys) // 14
    log = work / "jobs.csv"
    log.write_text("")
    subprocess.run([sys.executable, str(ROOT / "tests/sffx_probe.py"),
                    json.dumps(dict(rom=str(test.resolve()), map=str(build / "iron"), out=str(work.resolve()),
                                    script=[[2 * n + 20, {}]], keep="all"))],
                   env=sffx_core.child_env(SFX_LOG=log.resolve()), check=True, stdout=subprocess.DEVNULL)
    shown = pickle.loads((work / "run.pickle").read_bytes())["shown"]
    p = np.stack([picture(shown[k]) for k in range(n)]).astype(int)
    change = np.abs(p[::2] - p[1::2]).max(3).reshape(len(STEPS), len(look), 144, 224)
    print(f"{build}: {len(look)} views, change of a pixel's strongest channel, 0-255")
    first = p[::2].reshape(len(STEPS), len(look), 144, 224, 3)
    slope = np.zeros(change.shape)
    slope[:, :, 1:-1] = np.abs(first[:, :, 2:] - first[:, :, :-2]).max(4) / 2
    for s, c, g in zip(STEPS, change, slope):
        print(f"  a step of {s:g}")
        for name, (a, b) in BANDS.items():
            moved = s * (np.arange(144) - 72) ** 2 / (63 * 140)             # rows, on the floor
            due = (g[:, a:b] * moved[None, a:b, None]).mean()
            print(f"    {name:<13} mean {c[:, a:b].mean():6.2f}   {100 * (c[:, a:b] >= 32).mean():5.1f} % by 32 or more"
                  + (f"   {c[:, a:b].mean() / due:5.0f} times what is due" if a else ""))
    if out:
        worst = int((change[1] >= 32).mean((1, 2)).argmax())
        a, b = p[2 * (len(look) + worst)], np.repeat(np.minimum(255, 2 * change[1][worst])[:, :, None], 3, 2)
        im = Image.fromarray(np.hstack([a, b]).astype("uint8"))
        im.resize((im.width * 3, im.height * 3), 0).save(out)
        print(f"  {out}: room {look[worst][0] + 1}, the view and what a quarter of a unit changed in it (twice as bright)")
    os.remove(test)
    return change


if __name__ == "__main__":
    main(*sys.argv[1:])
