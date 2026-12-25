"""Warden: a live, fully polygonal foundry guardian, its patrol and materials."""

import math, os, sys, struct
from pathlib import Path
import numpy as np
import gen_ironworks_tour as rooms
import gen_warden_frame as cockpit
from sffx import dl
from sffx.cockpit import words

BAR = int(os.environ.get("WARDEN_BAR", "8"))        # or 0: the figures over the picture
LINES = 144
FRAME, RESERVED, CELLS = cockpit.draw(BAR)


def paint(art):
    y, x = np.mgrid[:128, :128]
    rng = np.random.default_rng(67)
    # Scarlet enamel with battered borders, seams and brass fasteners.
    q = (x % 32 - 16) ** 2 + (y % 32 - 16) ** 2
    metal = np.where((x % 32 < 3) | (y % 32 < 3), 0.28, np.where((x % 32 < 5) | (y % 32 < 5), 1.45, 1.0))
    art[13] = np.clip((metal + rng.normal(0, 0.085, x.shape))[:, :, None] * [196, 40, 23], 0, 255)
    art[13][q < 10] = (231, 164, 76)
    eye = art[2].copy() * 0.58
    r = np.hypot(x - 64, y - 64)
    for rad, color in [
        (56, (109, 48, 22)),
        (48, (245, 160, 39)),
        (40, (38, 10, 4)),
        (36, (255, 45, 4)),
        (24, (255, 178, 22)),
        (15, (255, 255, 216)),
    ]:
        eye[r < rad] = color
    art[14] = eye
    hot = np.zeros_like(eye)
    for rad, color in [
        (60, (179, 23, 3)),
        (49, (255, 64, 4)),
        (35, (255, 168, 9)),
        (22, (255, 255, 212)),
    ]:
        hot[r < rad] = color
    art[15] = (hot, (r < 58) | (np.minimum(abs(x - 64), abs(y - 64)) < 6))
    art[16] = np.where((abs(y - 64) < 18)[:, :, None], [255, 122, 0], [65, 27, 16]) + 0 * x[:, :, None]


def model(image, phase):
    m = dl.Mesh()

    def ring(x, z, y, w, d, n=4):
        # Squared shoulders, hexagonal chest, facets lit from above left.
        return [
            (
                x + w * math.sin((j + 0.5) * math.tau / n) / math.cos(math.pi / n),
                y,
                z - d * math.cos((j + 0.5) * math.tau / n) / math.cos(math.pi / n),
            )
            for j in range(n)
        ]

    def shell(rows, mats, n=4):
        bands = [ring(*r, n) for r in rows]
        for i, (a, b) in enumerate(zip(bands, bands[1:])):
            for j in range(n):
                k = (j - 1) % n
                l = round(175 + 50 * math.cos(math.tau * j / n + 0.7))
                m.poly(
                    [
                        (a[k], (0, 0), l + 27),
                        (a[j], (63, 0), l + 27),
                        (b[j], (63, 63), l - 12),
                        (b[k], (0, 63), l - 12),
                    ],
                    mats[i],
                )
        for side, band in enumerate((bands[0][::-1], bands[-1])):
            m.poly(
                [
                    (
                        p,
                        (32 + 30 * math.sin(i * math.tau / n), 32 + 30 * math.cos(i * math.tau / n)),
                        218 if not side else 112,
                    )
                    for i, p in enumerate(band)
                ],
                2,
            )

    def front(x, y, z, w, h, slot):
        m.quad((x - w / 2, y + h / 2, z), (w, 0, 0), (0, -h, 0), (127, 127), slot, lambda p: 255)

    t = phase * math.pi / 4
    shell([(0, 1, 25, 10, 10), (0, 0, 16, 17, 15), (0, 0, -9, 15, 13), (0, 1, -21, 9, 9)], [3, 13, 2], 6)
    # Heavy helmet with recessed optical sensor and two swept horns.
    shell([(0, 0, 41, 8, 7), (0, -3, 35, 13, 12), (0, -4, 21, 11, 12)], [13, 2])
    front(0, 29, -17, 19, 16, 14)
    for s in (-1, 1):
        lift = round(3 * math.sin(t) * s)
        shell([(s * 23, 4, 51, 1, 1), (s * 15, 0, 33, 5, 6), (s * 11, 0, 27, 5, 6)], [3, 2])
        shell(
            [
                (s * 26, 1, 23 + lift, 9, 9),
                (s * 29, 0, 13 + lift, 12, 14),
                (s * 29, 0, 3 + lift, 11, 13),
            ],
            [13, 4],
        )
        shell(
            [
                (s * 29, 1, 3 + lift, 8, 9),
                (s * 32, -5, -13 + lift, 9, 13),
                (s * 32, -5, -21 + lift, 7, 10),
            ],
            [2, 13],
        )
        front(s * 32, -10 + lift, -19, 12, 8, 16)
        shell([(s * 32, -6, -20 + lift, 6, 8), (s * 33, -8, -34 + lift, 2, 3)], [3])
    shell([(0, 0, -20, 10, 9), (0, 0, -28, 13, 12), (0, 0, -34, 8, 8)], [4, 2])
    front(0, -2, -17, 23, 23, 14)
    front(0, -28, -13, 16, 7, 16)
    if phase == 0:
        print("Warden triangles", len(m.tris))
    return image.add_list(m.commands(image))


def finish(dest, image, ptr, off, pal, grid, arena):
    ptr["ARENA"] = arena
    ptr["ORB"] = image.add(dl.sprite((0, -9, 0), 9, 18, (128, 128)))
    ptr["WINDUP"] = image.add(dl.sprite((0, -12, -21), 10, 20, (128, 128)))
    ptr["FX"] = off[15]
    # A hit reddens the cockpit's frame, never the picture: the palettes differ in the
    # frame's 32 words alone. In, held, out.
    frame = [ptr["PAL"]]
    for level in (0.3, 0.6, 0.85, 1.0):
        frame.append(image.add(words(cockpit.redder(level)) + pal[64:]))
    hit = [0, 1, 1, 2, 2, 3, 3, 4, 4, 4, 4, 3, 2, 1]  # by pictures left
    poses = [model(image, i) for i in range(8)]
    # Only patrol offsets are stored. Aim, projectile integration, damage
    # and the player are simulated by the 65816 on each picture.
    path = bytearray()
    for n in range(256):
        a = n * math.tau / 256
        x = round(256 + 68 * math.sin(2 * a))
        z = round(278 + 37 * math.sin(3 * a))
        y = round(59 + 9 * math.sin(6 * a))
        path += struct.pack("<4H", x, y, z, 0)
    # atan2 table on a 16-unit grid, facing negative Z at heading zero.
    angles = bytearray()
    for z in range(-32, 32):
        for x in range(-32, 32):
            angles += struct.pack("<H", round(math.atan2(-x, -z) * 65536 / math.tau) & 65535)
    keys = bytearray()
    for n in range(512):
        a = n * math.tau / 512
        # Two camera holds expose genuine hits. Ease into and out of them
        # without changing the patrol, projectile or collision simulation.
        for mark in (112, 368):
            dist = abs(n - mark)
            if dist < 48:
                u = max(0, (dist - 19) / 29)
                a = (mark + (n - mark) * u * u * (3 - 2 * u)) * math.tau / 512
        x = round(256 + 55 * math.sin(a * 4))
        z = round(98 - 47 * math.cos(3 * a))
        y = round(59 + 6 * math.sin(5 * a))
        ex, ey, ez, _ = struct.unpack_from("<4H", path, (n % 256) * 8)
        yaw = math.atan2(ex - x, ez - z)
        pitch = math.atan2(ey - y, math.hypot(ex - x, ez - z))
        assert grid[z // 16, x // 16]
        keys += struct.pack(
            "<IIHHh",
            x << 8,
            z << 8,
            y << 8,
            round(yaw * 65536 / math.tau) & 65535,
            round(pitch * 65536 / math.tau),
        )
    for name, data in [
        ("warden", image.b),
        ("walk", grid.tobytes()),
        ("patrol", path),
        ("route", keys),
        ("tracking", angles),
    ]:
        (dest / (name + ".bin")).write_bytes(data)
    inc = [f"HALL_{k} = {v}" for k, v in ptr.items()]
    inc += [
        f"SFV_COCKPIT = {BAR}",
        ".macro COCKPIT_CELLS",
        *(f"cell_{k.lower()}: .word " + ",".join(map(str, v)) for k, v in CELLS.items()),
        ".endmacro",
        ".macro HALL_BAY_TABLES",
        "pose_table: .dword " + ",".join(map(str, poses)),
        "hit_table: .dword " + ",".join(str(frame[k]) for k in hit),
        ".endmacro",
        f"ROUTE_BYTES = {len(keys)}",
        f"HIT_PICTURES = {len(hit) - 1}",
    ]
    inc += [
        f"FLY_{k} = {v}"
        for k, v in dict(
            TURN=560, LOOK=288, SPEED=1400, RISE=700, LOOK_MAX=7168, YMIN=4608, YMAX=27648
        ).items()
    ]
    (dest / "warden.inc").write_text("\n".join(inc) + "\n")


if __name__ == "__main__":
    rooms.variant = 0
    rooms.build(Path(sys.argv[1]), sys.modules[__name__])
