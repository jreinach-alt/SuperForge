"""Ironworks. Build a 4 by 4 portal graph and a real-time camera tour."""

import os, sys, struct, math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from sffx import dl, colour, mip
from gen_sffx_hall import noise

variant = int(os.environ.get("WORKS", "0"))
route = (
    [0, 4, 8, 12, 13, 14, 15, 11, 7, 3, 2, 6, 10, 9, 5, 1]
    if not variant
    else [0, 1, 2, 3, 7, 6, 5, 9, 10, 11, 15, 14, 13, 12, 8, 4]
)


def center(i):
    return (256 + i % 4 * 512, 256 + i // 4 * 512)


edges = list(zip(route, route[1:] + route[:1])) + (
    [(4, 5), (6, 7), (8, 9), (10, 14)] if not variant else [(1, 5), (2, 6), (9, 13), (10, 14)]
)


def neighbors(i):
    return [a + b - i for a, b in edges if i in (a, b)]


def textures():
    rng = np.random.default_rng(447 + variant)
    y, x = np.mgrid[:128, :128]
    out = {}

    def tile(n, color, gain):
        grain = (
            noise(128, 128, 6, n) * 0.65
            + noise(128, 128, 24, n + 47) * 0.41
            + rng.normal(0, 0.066, x.shape)
        )
        out[n] = np.clip(np.array(color) * ((grain + 0.46) * gain)[:, :, None], 0, 255)

    def bevel(x, y, w, h):
        a, b = x % w, y % h
        return np.select(
            [(a == 0) | (b == 0), (a == 1) | (b == 1), (a == w - 1) | (b == h - 1)],
            [0.25, 1.35, 0.55],
            1.0,
        )

    bolt = ((x + 5) % 32 - 10) ** 2 + ((y + 5) % 32 - 10) ** 2
    tile(0, (113, 102, 85), bevel(x, y, 32, 32) * np.where(bolt < 4, 0.32, 1))
    tile(
        1,
        (136, 85, 56) if not variant else (93, 117, 120),
        bevel(x + 32 * (y // 16 % 2), y, 64, 16)
        * rng.uniform(0.75, 1.2, (8, 2))[y // 16, ((x + 32 * (y // 16 % 2)) % 128) // 64],
    )
    tile(
        2,
        (84, 90, 90),
        bevel(x, y, 64, 64)
        * np.where((x % 64 > 9) & (x % 64 < 55) & (y % 64 > 9) & (y % 64 < 55), 0.62, 1.3),
    )
    tile(3, (161, 100, 49), bevel(x, y, 32, 16) * np.where(bolt < 9, 0.35, 1))
    tile(4, (173, 139, 64), bevel(x, y, 64, 32) * np.where(((x + y) // 12) % 2, 0.21, 1.1))
    tile(5, (76, 74, 63), bevel(x, y, 16, 64) * np.where((x % 16 < 5), 0.4, 1.0))
    tile(6, (126, 137, 132), bevel(x, y, 32, 32) * np.where((x % 16 < 2) | (y % 16 < 2), 0.24, 1))
    tile(
        7,
        (105, 72, 48),
        bevel(x, y, 64, 64)
        * np.where((abs(x % 64 - y % 64) < 5) | (abs(x % 64 + y % 64 - 63) < 5), 1.65, 0.77),
    )
    for n in range(4):
        t = out[2].copy()
        t[10:118, 7:121] = (38, 29, 22)
        t[15:113, 11:117] = (255, 123 + 12 * n, 32) if not variant else (60, 209 + 10 * n, 238)
        t[22:106, 20:108] = (255, 235, 157) if not variant else (167, 255, 248)
        t[29:105:16, 10:119] = (62, 51, 44)
        out[8 + n] = t
    for i in range(16):
        im = Image.fromarray(out[2].astype("uint8"))
        d = ImageDraw.Draw(im)
        d.rectangle((4, 4, 123, 123), fill=(45, 35, 30), outline=(200, 146, 77), width=4)
        d.rectangle((10, 10, 117, 29), fill=(168, 63, 27) if not variant else (24, 101, 118))
        font = ImageFont.load_default(size=73)
        d.text((64, 68), f"{i + 1:02}", font=font, fill=(247, 211, 147), anchor="mm")
        d.rectangle((16, 105, 111, 111), fill=(190, 130, 65))
        out[12 + i] = np.asarray(im)
    tile(28, (101, 77, 49), bevel(x, y, 16, 128) * np.where((y % 64) < 9, 0.43, 1.1))
    tile(29, (114, 110, 97), bevel(x + 16 * (y // 32 % 2), y, 32, 32))
    tile(
        30,
        (57, 136, 119) if not variant else (219, 76, 17),
        0.96 + 0.24 * np.sin(y * 0.39 + np.sin(x * 0.196) * 3),
    )
    tile(31, (111, 100, 85), bevel(x, y, 64, 16) * np.where((y % 16 > 7), 0.44, 1))
    # The fourth lamp frame is addressed by its ROM pointer via slot 8.
    # Reuse material slot 11 for a single post texture with integral trim.
    post = out[3].copy()
    post[:18] = out[4][:18]
    post[-14:] = out[2][-14:]
    out[32] = post
    return out


FLOORS = (0, 5, 6, 29, 30, 31)              # floors, ceilings, pools: seen at a flat angle


def shade(rgb, l):
    return rgb * (l**1.18) * (1.08, 1.02, 0.95) + np.array((10, 12, 16)) * (1 - l)


def build(dest, encounter=None):
    dest.mkdir(exist_ok=True, parents=True)
    image = dl.Image()
    art = textures()
    if encounter:
        frame = image.add(encounter.FRAME)  # first: it may not cross a bank
        encounter.paint(art)
    tex, cmap, pal, texel_rgb = colour.solve(art, shade, encounter.RESERVED if encounter else colour.RESERVED)
    lines = encounter.LINES if encounter else 144
    # Fade the darkest fog row into the empty portal background.
    cmap = bytes(256) + cmap[256:]
    # IRON_MIPS=1: every texture with its smaller copies behind it, and the material's mode
    # byte. Today's chip ignores the byte: the same pictures (docs/notes/sffx.md, section 5).
    mips = bool(int(os.environ.get("IRON_MIPS", "0")))
    offsets = {k: image.add(mip.chain(art[k], t, texel_rgb) if mips else t.tobytes()) for k, t in tex.items()}
    mode = {k: mip.k(8, 140, 1.0, floor=k in FLOORS) if mips else 0 for k in tex}
    setup = dl.cmd(dl.COLORMAP, v=image.add(cmap)) + dl.cmd(
        dl.PROJ, v=image.add(dl.projection(224, lines, 140, 8))
    )
    for k in tex:
        if k < 32:
            setup += dl.material(k, (128, 128), 0, offsets[32 if k == 11 else k], mode[k])
    ptr = dict(
        PAL=image.add(pal),
        SETUP=image.add_list(setup),
        SUN=image.add(dl.light((0, 1, 0), 155)),
        FOG=image.add(dl.fog(350, 544)),
        FLAME_W=119,
    )
    ptr.update({f"FLAME{i}": offsets[8 + i] | mode[8 + i] << 24 for i in range(4)})
    if encounter:
        ptr["FRAME"] = frame
    grid = np.ones((128, 128), dtype="uint8")
    gz, gx = np.mgrid[8:2048:16, 8:2048:16]

    def block(x, z, w, d):
        grid[(abs(gx - x) < w / 2 + 12) & (abs(gz - z) < d / 2 + 12)] = 0

    def room(i):
        cx, cz = center(i)
        style = (i * 3 + i // 4 + variant * 3) % 5
        high = [186, 142, 226, 164, 208][style]
        stone = [1, 2, 29, 28, 1][style]
        m = dl.Mesh()
        data = bytearray()

        def flush():
            nonlocal m
            if m.tris:
                data.extend(m.culled(image))
            m = dl.Mesh()

        def face(p, u, v, k, light=190, cells=(1, 1), fit=False):
            def lit(q):
                if k == 8 or k == 30:
                    return 255
                tx, ty, tz = q
                return (
                    light
                    + 22 * math.cos((tx + tz) * 0.018 + i)
                    + 15 * math.cos(ty * 0.043)
                    - max(0, ty - 120) * 0.35
                )

            m.quad(
                p,
                u,
                v,
                (128, 128) if fit else (math.dist(u, (0, 0, 0)), 128) if k == 11 else (math.dist(u, (0, 0, 0)), math.dist(v, (0, 0, 0))),
                k,
                lit,
                cells,
            )

        def slab(x, z, w, d, y, k, up=True, light=180, cells=(1, 1)):
            s = 1 if up else -1
            face((x - w / 2, y, z + s * d / 2), (w, 0, 0), (0, 0, -s * d), k, light, cells)

        def box(x, z, w, d, lo, hi, k, light=175, cap=False):
            for s in (-1, 1):
                face((x + s * w / 2, hi, z + s * d / 2), (-s * w, 0, 0), (0, lo - hi, 0), k, light)
                face((x + s * w / 2, hi, z - s * d / 2), (0, 0, s * d), (0, lo - hi, 0), k, light - 24)
            if cap:
                slab(x, z, w, d, hi, k)

        # Local coordinates on a wall: a increases to the viewer's right.
        for side, (dx, dz) in enumerate(((0, 1), (1, 0), (0, -1), (-1, 0))):

            def wall(a, b, lo, hi, k, inset=0, l=183, fit=False):
                face(
                    (cx + dx * (256 - inset) + dz * a, hi, cz + dz * (256 - inset) - dx * a),
                    (dz * (b - a), 0, -dx * (b - a)),
                    (0, lo - hi, 0),
                    k,
                    l,
                    (1, 1),
                    fit,
                )

            def barrier(a, b):
                wall(a, b, 0, high, stone)
                block(
                    cx + dx * 256 + dz * (a + b) / 2,
                    cz + dz * 256 - dx * (a + b) / 2,
                    abs(dz) * (b - a),
                    abs(dx) * (b - a),
                )
                wall(a, b, 0, 19, 3, 1, 157)
                wall(a, b, high - 22, high, 5, 1, 138)

            if not encounter and i + dx + 4 * dz in neighbors(i):
                barrier(-256, -80)
                barrier(80, 256)
                wall(-80, 80, 124, high, 2)
                wall(-80, 80, 124, 140, 4, 2, 218)
                for s in (-1, 1):
                    a = 80 if s == 1 else -108
                    wall(a, a + 28, 0, 140, 3, 2)
                    wall(a + 6, a + 22, 51, 103, 8, 3, 255, True)
            else:
                barrier(-256, 256)
                wall(-52, 52, 32, 136, 12 + i, 2, 242, True)
                for a in (-106, 90):
                    wall(a, a + 16, 45, 109, 8, 2, 255, True)
            flush()
        cells = (2, 2)
        # Cross the sump on two raised walkways. The furnace galleries have
        # a depressed middle and four sloping approaches from the thresholds.
        if style == 2:
            slab(cx, cz, 512, 512, -50, 30)
            slab(cx, cz, 152, 512, 0, 6)
            for sign in (-1, 1):
                slab(cx + sign * 166, cz, 180, 152, 0, 6)
                for other in (-1, 1):
                    x, z = cx + sign * 166, cz + other * 166
                    face((x + other * 90, 0, cz + other * 76), (-other * 180, 0, 0), (0, -50, 0), 4)
                    face((cx + sign * 76, 0, z - sign * 90), (0, 0, sign * 180), (0, -50, 0), 4)
                    face((x - other * 90, 0, cz + other * 256), (other * 180, 0, 0), (0, -50, 0), 29)
                    face((cx + sign * 256, 0, z + sign * 90), (0, 0, -sign * 180), (0, -50, 0), 29)
        elif style == 3:
            slab(cx, cz, 288, 288, -48, 0, True, 194, (2, 2))
            for dx, dz in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                m.poly(
                    [
                        (
                            (cx + dist * dx + offset * dz, y, cz + dist * dz - offset * dx),
                            (offset + 256, 256 - dist),
                            185,
                        )
                        for dist, offset, y in [
                            (256, -256, 0),
                            (256, 256, 0),
                            (144, 144, -48),
                            (144, -144, -48),
                        ]
                    ],
                    31,
                )
            for sx in (-1, 1):
                for sz in (-1, 1):
                    # Cover the four corner intersections with raised plinths.
                    x, z = cx + sx * 195, cz + sz * 195
                    box(x, z, 122, 122, -50, 10, 3, 166, True)
                    block(x, z, 122, 122)
        else:
            slab(cx, cz, 512, 512, 0, [0, 6, 29, 0, 6][style], True, 187, cells)
        slab(cx, cz, 512, 512, high, 5, False, 126, (1, 1))
        flush()
        for sx in (-1, 1):
            for sz in (-1, 1):
                x, z = cx + sx * 144, cz + sz * 144
                w, d = [(40, 40), (94, 74), (54, 54), (86, 64), (64, 72)][style]
                h = [high, 74, high, 48, high][style]
                block(x, z, w, d)
                box(
                    x,
                    z,
                    w,
                    d,
                    -50 if style in (2, 3) else 0,
                    h,
                    7 if h < high else 11,
                    194,
                    h < high,
                )
                if style == 4:
                    for sign in (-1, 1):
                        face(
                            (x + sign * 16, high - 24, z + sign * (d / 2 + 1)),
                            (-sign * 32, 0, 0),
                            (0, 48 - high, 0),
                            8,
                            252,
                            fit=True,
                        )
                if h < high and sx == sz:
                    box(x, z, 48, 48, h, h + 42, 7, 167, True)
                flush()
        for s in (-1, 1):
            x, z = cx + s * 144, cz
            if style in (0, 2, 4):
                box(x, z, 40, 304, high - 26, high - 2, 2)
                slab(x, z, 40, 304, high - 26, 3, False)
                slab(x, z, 20, 120, high - 27, 8, False)
            elif style == 1:
                slab(x, z, 88, 166, 1, 30)
            else:
                # Hot overhead conduits across the lowered floor.
                box(cx, z + s * 83, 510, 26, 117, 151, 3)
                slab(cx, z + s * 83, 510, 26, 117, 8, False)
            flush()
        if style == 2:
            # An upper service crossing visible even in the adjoining sector.
            box(cx, cz, 510, 94, 138, 158, 3)
            slab(cx, cz, 510, 94, 138, 2, False)
            for d in (-1, 1):
                box(cx, cz + d * 44, 510, 8, 177, 184, 4)
                for a in (-144, 144):
                    box(cx + a, cz + d * 44, 9, 9, 158, 177, 5)
            flush()
        if style in (0, 4):
            # Vault braces: a pair of diagonal gussets above each portal.
            for dx, dz in ((0, 1), (1, 0), (0, -1), (-1, 0)):
                for sign in (-1, 1):

                    def point(a, y):
                        return (cx + dx * 126 + dz * a * sign, y, cz + dz * 126 - dx * a * sign)

                    facepts = [
                        (point(127, high - 27), (0, 0), 204),
                        (point(32, high - 27), (96, 0), 184),
                        (point(127, 126), (0, 96), 127),
                    ]
                    m.poly(facepts if sign < 0 else facepts[::-1], 2)
            flush()
        return data

    # Changing rooms must not change the tessellation, vertex illumination
    # or fixtures in either shared room. Only the visibility list changes.
    if encounter:
        arena = image.add_list(room(0))
        encounter.finish(dest, image, ptr, offsets, pal, grid, arena)
        return
    rooms = [room(i) for i in range(16)]
    lists = [image.add_list(rooms[i] + b"".join(rooms[j] for j in neighbors(i))) for i in range(16)]
    keys = bytearray()
    for j, i in enumerate(route):
        a, b, c = map(center, (i, route[(j + 1) % 16], route[(j + 2) % 16]))
        ang = lambda p, q: math.atan2(q[0] - p[0], q[1] - p[1])
        yaw = ang(a, b)
        bend = math.remainder(ang(b, c) - yaw, math.tau)
        for f in range(96):
            t = f / 96
            ease = lambda u: u * u * (3 - 2 * u)
            mix = ease(max(0, (t - 0.72) / 0.28))
            x, z = [round(p + (q - p) * t) for p, q in zip(a, b)]
            assert grid[z // 16, x // 16]
            y = round(63 + 13 * math.sin(math.tau * t))
            view = yaw + bend * mix + (0.52 if j % 2 else -0.43) * math.sin(math.tau * t)
            keys += struct.pack(
                "<IIHHh",
                x << 8,
                z << 8,
                y << 8,
                round(view * 65536 / math.tau) & 65535,
                round(1750 * math.sin(math.tau * t)),
            )
    (dest / "route.bin").write_bytes(keys)
    (dest / "walk.bin").write_bytes(grid.tobytes())
    (dest / "ironworks_tour.bin").write_bytes(image.b)
    inc = [f"HALL_{k} = {v}" for k, v in ptr.items()]
    inc += [
        ".macro HALL_BAY_TABLES",
        "hall_near: .dword " + ",".join(map(str, lists)),
        ".endmacro",
        f"ROUTE_BYTES = {len(keys)}",
    ]
    inc += [
        f"FLY_{k} = {v}"
        for k, v in dict(
            TURN=560, LOOK=288, SPEED=1400, RISE=700, LOOK_MAX=7168, YMIN=4608, YMAX=27648
        ).items()
    ]
    (dest / "ironworks_tour.inc").write_text("\n".join(inc) + "\n")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
