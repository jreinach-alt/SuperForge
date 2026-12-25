#!/usr/bin/env python3
"""The gem room: sffx_room's textures, meshes, lists and numbers.

    python3 tools/gen_sffx_room.py OUT_DIR

writes sffx_room.bin (the chip data, image offset $080000 on) and sffx_room.inc (where
things are in it, and the game's numbers). The smallest world there is for the
SuperForge FX chip, and the one to copy (docs/sffx.md). World units: y is up, the
player's eye is at 50, the room is 224 square.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sffx import colour, dl  # noqa: E402

W, H, FOCAL, NEAR = 224, 144, 140.0, 8.0    # the picture, and the lens in pixels
HALF, WALL, BLOCK = 112, 120, 16            # half the room, its height, half the block
EYE, GEM_Y = 50, 40
GEMS = 10                                   # to win
PLACES = ((70, 70), (-80, -60), (80, -80), (-70, 85), (0, 60))   # where a gem lies, x and z
START_Z = -90
TURN, SPEED = 700, 900                      # a picture: 65,536 = a turn; world units x 256
WALK, KEEP, REACH = 100, BLOCK + 12, 16     # how far out one can walk, round the block, to a gem


# ---- textures: RGB arrays, sides a power of two up to 256 --------------------------------

def textures():
    y, x = np.mgrid[0:64, 0:64]
    grain = np.random.default_rng(1).random((64, 64))[..., None] * 0.25 + 0.8
    tile = np.where(((x // 32 + y // 32) % 2)[..., None], (150, 146, 160), (92, 100, 128)) * grain
    tile[(x % 32 == 0) | (y % 32 == 0)] = (44, 46, 60)
    row = y // 16
    brick = np.array((176, 104, 78)) * grain
    brick[(y % 16 < 2) | ((x + 16 * (row % 2)) % 32 < 2)] = (74, 60, 62)
    y, x = np.mgrid[0:32, 0:32]
    gem = np.where((x + y < 32)[..., None], (120, 255, 214), (30, 178, 150)).astype(float)
    return {"tile": tile, "brick": brick, "gem": gem}


def shade(rgb, light):
    """What a surface of a colour looks like at light 0..1: blue in the dark."""
    return rgb * light + np.array((14, 14, 34)) * (1 - light)


TILE, BRICK, GEM = range(3)                 # material slots, in the order of textures()


# ---- the world -----------------------------------------------------------------------------

def lamp(p):
    """Baked light at a point: one lamp under the ceiling, in front of the block."""
    return min(255, 40 + 330 / (1 + (math.dist(p, (0, 105, -45)) / 70) ** 2))


def upright(mesh, n, centre, r, height, texels, cells):
    """A wall that faces n (one of the four directions), r from centre."""
    nx, nz = n
    long = 2 * abs(r)
    u = (-nz * long, 0, nx * long)
    middle = (centre[0] + nx * r, centre[1] + nz * r)
    mesh.quad((middle[0] - u[0] / 2, height, middle[1] - u[2] / 2), u, (0, -height, 0), texels, BRICK, lamp, cells)


def world():
    """-> (the chip data, name -> image offset)."""
    img = dl.Image()
    texels, colormap, palette = colour.make(textures(), shade)
    at = dict(pal=img.add(palette))
    room = dl.Mesh()
    room.quad((-HALF, 0, HALF), (2 * HALF, 0, 0), (0, 0, -2 * HALF), (256, 256), TILE, lamp, (4, 4))
    room.quad((-HALF, WALL, -HALF), (2 * HALF, 0, 0), (0, 0, 2 * HALF), (256, 256), TILE, lamp, (2, 2))
    for n in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        upright(room, n, (0, 0), -HALF, WALL, (256, 128), (4, 2))       # the room, seen from inside
        upright(room, n, (0, 0), BLOCK, WALL, (32, 128), (1, 2))        # the block, from outside
    at["world"] = img.add_list(room.commands(img))
    gem = dl.Mesh(lit=True)                                             # the chip lights this one
    for i in range(6):
        a, b = (2 * math.pi * (i + k) / 6 for k in (0, 1))
        p, q = ((9 * math.cos(t), 0, 9 * math.sin(t)) for t in (a, b))
        for tip in (15, -15):
            n = np.array((15 * math.cos((a + b) / 2), math.copysign(9, tip), 15 * math.sin((a + b) / 2)))
            n = tuple(n / np.linalg.norm(n))
            corners = [(p, (0, 31), n), (q, (31, 31), n), ((0, tip, 0), (16, 0), n)]
            gem.poly(corners if tip < 0 else corners[::-1], GEM)
    at["gem"] = img.add_list(gem.commands(img))
    # what the chip keeps from picture to picture: one CALL in the first list
    setup = dl.cmd(dl.COLORMAP, v=img.add(colormap))
    setup += dl.cmd(dl.PROJ, v=img.add(dl.projection(W, H, FOCAL, NEAR)))
    setup += dl.cmd(dl.LIGHT, 90, 0, img.add(dl.light((0.3, 0.8, -0.5), 165)))
    setup += dl.cmd(dl.FOG, v=img.add(dl.NO_FOG))
    for slot, t in enumerate(texels.values()):
        setup += dl.material(slot, t.shape[::-1], 0, img.add(t.tobytes()))
    at["setup"] = img.add_list(setup)
    return img, at


def picture(at, x, z, yaw, place, n, ram=0x4000):
    """scenes/play.asm's `build` for picture n, in the same integers: a dl.List. x, z are
    world units x 256; ram: where the list lies in cart RAM (ES_X_SFX_LIST_OFS)."""
    a, c = dl.List(n & 1, ram), dl.cmd
    a.frame(W, H)
    a.put(c(dl.PALETTE, v=at["pal"]))
    if n == 0:
        a.put(c(dl.CALL, v=at["setup"]))
    a.put(c(dl.VIEW, v=a.mtx(dl.view_matrix(yaw, 0, (x, EYE << 8, z)))), c(dl.CALL, v=at["world"]))
    gem = (PLACES[place][0] << 8, GEM_Y << 8, PLACES[place][1] << 8)
    a.put(c(dl.MODEL, v=a.mtx(dl.yaw_matrix(n << 9 & 0xFFFF, gem))), c(dl.CALL, v=at["gem"]), c(dl.DRAW))
    return a


def sweep(step=50, turns=16):
    """For tools/sffx/sweep.py: (chip data, views). A view is (where, a function that makes
    picture n of it). Every place one can stand, every way one can look."""
    img, at = world()
    spots = [(x, z) for x in range(-WALK + 1, WALK, step) for z in range(-WALK + 1, WALK, step)
             if not (abs(x) < KEEP and abs(z) < KEEP)]
    return img, ((f"x {x}, z {z}, looking {360 * t // turns} degrees",
                  lambda n, x=x, z=z, t=t: picture(at, x << 8, z << 8, 65536 * t // turns, 0, n))
                 for x, z in spots for t in range(turns))


def write(out: Path):
    img, at = world()
    out.mkdir(parents=True, exist_ok=True)
    (out / "sffx_room.bin").write_bytes(img.b)
    numbers = dict(W=W, H=H, GEMS=GEMS, PLACES=len(PLACES), TURN=TURN, SPEED=SPEED, EYE=EYE << 8, GEM_Y=GEM_Y << 8,
                   WALK=WALK << 8, BLOCK=KEEP << 8, REACH=REACH << 8)
    lines = ["; GENERATED by tools/gen_sffx_room.py"]
    lines += [f"ROOM_{n.upper()} = ${v:06X}    ; image offset, the chip's pointer" for n, v in at.items()]
    lines += [f"ROOM_{n} = {v}" for n, v in numbers.items()]
    lines += [f"ROOM_START_Z = .loword({START_Z << 8})", ".macro ROOM_GEM_PLACES"]
    lines += [f"    .word .loword({x << 8}), .loword({z << 8})" for x, z in PLACES] + [".endmacro"]
    (out / "sffx_room.inc").write_text("\n".join(lines) + "\n")
    print(f"  sffx_room.bin: {len(img.b)} B of chip data")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    write(Path(sys.argv[1]))
