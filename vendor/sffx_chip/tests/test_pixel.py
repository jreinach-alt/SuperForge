# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The pixel rules, on pictures (docs/SPEC_PIXEL.md, docs/SPEC_DL.md)."""
import math
import random
import struct

import numpy as np
import pytest

from ref import build as B
from ref import chip as C
from ref.floatref import compare
from scenes import H, Scene, W, grid, lattice, room


# ---- the reference against the floating-point renderer ---------------------
@pytest.mark.parametrize("cut", [False, True])
def test_room_against_float(cut):
    s = room(cut=cut)
    r = compare(s.chip(), s.ptr)
    assert r["job"].error == 0
    # the float renderer calls no pixel a cutout triangle lies on, nor one beside an edge
    assert r["compared"] > (0.5 if cut else 0.8) * r["covered"]
    assert r["coverage_bad"] == 0
    assert r["texel_within_1"] >= 0.995, r["texel_max"]
    assert r["vertex_max"] <= 1 / 16                     # on either axis
    assert r["depth_max"] < 3e-3                         # vertices snap to 1/16 pixel
    assert r["light_max"] < 8                            # half a colormap row


def test_large_polygons_around_the_camera():
    """Ground and walls far wider than the guard band, single quads, camera close to them."""
    s = Scene()
    a, b = s.tex(6, 6, seed=1), s.tex(7, 5, seed=2)
    s.view((5, 9, 0), (40, -30, 300), -0.2)
    m = B.Mesh()
    m.quad((-700, 0, -300), (1400, 0, 0), (0, 0, 900), 700, 450, a, (0, 1, 0))
    m.quad((-30, -10, -200), (0, 300, 0), (0, 0, 800), 300, 700, b, (1, 0, 0))
    m.quad((-600, 200, 590), (1200, 0, 0), (0, -400, 0), 600, 200, b, (0, 0, -1))
    s.mesh(m)
    s.done()
    # the wall goes through the floor: along that line the depths cross, and the vertex
    # grid moves depth by up to 0.1 % on surfaces seen at a grazing angle
    r = compare(s.chip(), s.ptr, tie=1e-3)
    assert r["job"].error == 0 and r["covered"] > 25000
    assert r["compared"] > 0.8 * r["covered"]
    assert r["coverage_bad"] == 0
    assert r["texel_within_1"] >= 0.995, r["texel_max"]


# ---- coverage -----------------------------------------------------------
@pytest.mark.parametrize("seed", range(6))
def test_shared_edges_are_watertight(seed):
    c = lattice(seed).go()
    assert c.job.stats["span_pixels"] == W * H           # no pixel twice
    assert c.job.stats["covered"] == W * H               # none missing


def test_fill_rule_on_pixel_centres():
    """A square whose corners are exactly on pixel centres: left and top in, right and
    bottom out."""
    s = Scene()
    m = s.flat(9)
    s.view()
    q = [(*s.screen(x + .5, y + .5), 0, 0, 255) for x, y in ((50, 40), (58, 40), (58, 46), (50, 46))]
    s.raw(q, [(0, 1, 2, m), (0, 2, 3, m)])
    c = s.done().go()
    hit = [(x, y) for y in range(H) for x in range(W) if c.rows[y][x]]
    assert hit == [(x, y) for y in range(40, 46) for x in range(50, 58)]
    assert c.job.stats["span_pixels"] == 48


def test_culling_side_and_two_sided():
    for flags, order, want in ((0, (0, 1, 2), 1), (0, (0, 2, 1), 0), (B.TWO_SIDED, (0, 2, 1), 1)):
        s = Scene()
        m = s.flat(9, flags)
        s.view()
        s.raw([(*s.screen(x, y), 0, 0, 255) for x, y in ((50, 40), (90, 40), (60, 80))], [(*order, m)])
        assert s.done().go().job.perf["kept"] == want


# ---- texture addressing, light, depth --------------------------------------
@pytest.mark.parametrize("lg", range(9))
@pytest.mark.parametrize("clamp", [0, 1])
def test_wrap_and_clamp_every_size(lg, clamp):
    """A flat-on quad at one texel a pixel, coordinates from -40 to 60."""
    s = Scene()
    size = 1 << lg
    base = s.rom.add(bytes(max(1, i & 255) for i in range(size)))
    m = s.material(lg | (B.CLAMP_S | B.CLAMP_T if clamp else 0), base)
    s.cm = s.rom.add(bytes(range(256)) * 16)
    s.view()
    x0 = 20
    q = [(*s.screen(x, y), u, 0, 255) for x, y, u in
         ((x0, 40, -40), (x0 + 100, 40, 60), (x0 + 100, 50, 60), (x0, 50, -40))]
    s.raw(q, [(0, 1, 2, m), (0, 2, 3, m)])
    c = s.done().go()
    for i in range(100):
        u = i - 40
        t = min(max(u, 0), size - 1) if clamp else u & size - 1
        got = {c.rows[45][x0 + i], }
        # half a texel from each edge: exact
        assert got == {max(1, t & 255)}, (i, u)


def test_light_rows_and_dither():
    s = Scene()
    m = s.flat(5)
    s.cm = s.rom.add(bytes(16 * r + 1 if t == 5 else 0 for r in range(16) for t in range(256)))
    s.view()
    for k, l in enumerate((0, 7, 100, 233, 247, 255)):
        q = [(*s.screen(x, y), 0, 0, l) for x, y in ((8 + 32 * k, 8), (32 + 32 * k, 8),
                                                   (32 + 32 * k, 32), (8 + 32 * k, 32))]
        s.raw(q, [(0, 1, 2, m), (0, 2, 3, m)])
    c = s.done().go()
    bayer = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
    for k, l in enumerate((0, 7, 100, 233, 247, 255)):
        for y in range(8, 32):
            for x in range(8 + 32 * k, 32 + 32 * k):
                assert c.rows[y][x] == 16 * min(15, (l + bayer[y & 3][x & 3]) >> 4) + 1


def quad_at(s, z, mat, x0=60, x1=120, y0=40, y1=90):
    s.raw([(*s.screen(x, y, z), 0, 0, 255) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))],
          [(0, 1, 2, mat), (0, 2, 3, mat)])


def test_depth_and_ties():
    s = Scene()
    a, b, c_ = s.flat(10), s.flat(20), s.flat(30)
    s.cm = s.rom.add(bytes(range(256)) * 16)
    s.view()
    quad_at(s, 200, a)
    quad_at(s, 160, b, 80, 100)
    quad_at(s, 200, c_, 100, 140, 40, 90)              # same plane, same first line as a
    quad_at(s, 200, a, 10, 40, 40, 90)
    quad_at(s, 200, b, 10, 40, 42, 90)                 # same plane, starts lower
    r = s.done().go().rows
    assert r[60][70] == 10 and r[60][90] == 20
    assert r[60][110] == 30                             # later submitted wins on one first line
    assert r[60][20] == 10                              # the earlier first line wins


def test_cutouts_over_and_under():
    s = Scene()
    s.cm = s.rom.add(bytes(range(256)) * 16)
    wall, front = s.flat(10), s.flat(20)
    tex = s.rom.add(bytes(99 if (x + y) & 1 else 0 for y in range(8) for x in range(8)))
    cut = s.material(3 | 3 << 4 | B.CUTOUT, tex)
    s.view()
    quad_at(s, 300, wall, 40, 140)
    quad_at(s, 100, front, 90, 140)
    s.raw([(*s.screen(x, y, 200), x - 60, y - 40, 255) for x, y in
           ((60, 40), (120, 40), (120, 90), (60, 90))], [(0, 1, 2, cut), (0, 2, 3, cut)])
    c = s.done().go()
    row = c.rows[60]
    assert set(row[62:88]) == {10, 99} and set(row[92:118]) == {20}
    assert all((c.rows[y][x] == 99) == bool((x + y) & 1) for y in range(41, 89) for x in range(61, 89))


# ---- capacities ------------------------------------------------------------
def many(n_tri, per_vertex=False, **kw):
    """n_tri small separate triangles."""
    s = Scene(**kw)
    m = s.flat(9)
    s.view()
    k = 0
    while k < n_tri:
        vs, ts = [], []
        for _ in range(min(16, n_tri - k)):
            x, y = (k % 40) * 5 + 4, (k // 40) * 6 + 4
            i = len(vs)
            if per_vertex or not vs:
                vs += [(*s.screen(x + dx, y + dy), 0, 0, 255) for dx, dy in ((0, 0), (4, 0), (0, 4))]
            else:
                i = 0
            ts.append((i, i + 1, i + 2, m))
            k += 1
        s.raw(vs, ts)
    return s.done()


def test_triangle_store_limit():
    c = many(368).go()
    assert (c.job.error, c.job.perf["kept"], c.job.perf["dropped"]) == (0, 368, 0)
    c1 = many(369).go()
    assert (c1.job.error, c1.job.perf["kept"], c1.job.perf["dropped"]) == (3, 368, 1)
    assert c1.job.perf["submitted"] == 369
    assert c1.rows == c.rows                                       # the picture is otherwise intact


@pytest.mark.parametrize("h,room_", [(160, 352), (144, 368), (128, 384), (112, 384), (72, 384)])
def test_triangle_store_by_picture_height(h, room_):
    j = many(390, H=h).go().job
    assert (j.error, j.perf["kept"], j.perf["dropped"]) == (3, room_, 390 - room_)


@pytest.mark.parametrize("kw,n", [({}, 368), (dict(cols=16, rows=12, W=176, H=112), 384)])
def test_a_full_picture_of_a_grid(kw, n):
    s = grid(**kw)
    c = s.go()
    assert (c.job.error, c.job.perf["kept"], c.job.stats["covered"]) == (0, n, s.W * s.H)
    assert c.job.stats["span_pixels"] == s.W * s.H


def test_the_hall_fills_the_stores():
    """The full pictures of ordinary content are what they claim to be."""
    from demo import full, hall
    h = hall.Hall()
    rom = h.rom.bytes()
    assert len(full.FULL) >= 3
    for a in full.FULL:
        c = full.run(h, rom, a)
        assert (c.job.error, c.job.perf["kept"], c.job.perf["dropped"]) == (0, 368, 0)
        assert 600 < c.gp.data[hall.reg("nvtx")] <= 768
        assert full.peak_active(c, 368) == c.job.perf["peak_active"] <= 128


def test_vertex_store_limit():
    c = many(256, per_vertex=True).go()
    assert (c.job.error, c.job.perf["dropped"]) == (0, 0)          # 768 vertices
    c1 = many(258, per_vertex=True).go()
    assert (c1.job.error, c1.job.perf["kept"], c1.job.perf["dropped"]) == (4, 256, 2)
    assert c1.rows == c.rows                                       # the rest is intact


def test_every_material_reaches_its_triangle():
    """The material travels in the link word: 32 of them on one first line."""
    s = Scene()
    s.cm = s.rom.add(bytes(range(256)) * 16)
    m = [s.flat(100 + i) for i in range(32)]
    s.view()
    for i in range(32):
        quad_at(s, 150, m[i], 4 + 6 * i, 9 + 6 * i, 40, 60)
    c = s.done().go()
    assert [c.rows[50][6 + 6 * i] for i in range(32)] == [100 + i for i in range(32)]


def test_active_limit():
    def stack(n):
        s = Scene()
        m = [s.flat(1 + i) for i in range(8)]
        s.view()
        for i in range(n):
            quad = [(*s.screen(x, y, 100 + i), 0, 0, 255) for x, y in ((40, 40), (90, 40), (40, 90))]
            s.raw(quad, [(0, 1, 2, m[i % 8])])
        return s.done().go()
    a, b = stack(128), stack(129)
    assert (a.job.error, a.job.perf["peak_active"]) == (0, 128)
    assert (b.job.error, b.job.perf["peak_active"], b.job.perf["dropped"]) == (5, 128, 1)


def test_cutout_limit():
    s = Scene()
    m = s.tex(3, 3, B.CUTOUT)
    s.view()
    for i in range(33):
        s.raw([(*s.screen(x, y, 100 + i), 0, 0, 255) for x, y in ((40, 40), (90, 40), (40, 90))],
              [(0, 1, 2, m)])
    c = s.done().go()
    assert c.job.error == 5 and c.job.stats["cut_spans"] <= 32 * 50


def test_bad_lists():
    s = Scene()
    s.view()
    assert s.done(B.cmd(77)).go().job.error == 1
    s = Scene()
    assert s.done(B.cmd(B.CALL, 0, 0, 2 << 24)).go().job.error == 2
    s = Scene()
    here = len(s.rom.b)
    s.rom.add(B.cmd(B.CALL, 0, 0, here))
    assert s.done(B.cmd(B.CALL, 0, 0, here)).go().job.error == 1
    assert s.chip().run(5 << 24).error == 2


# ---- lists, matrices, culling, buffers ----------------------------------------
def test_model_matrix_equals_baked_vertices():
    """A rotated, moved, lit object against the same object baked into world space."""
    a = 0.7
    R = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    P = np.array([5.0, -3.0, 220.0])
    out = []
    for baked in (False, True):
        s = Scene()
        s.cm = s.rom.add(bytes(max(1, 16 * r + (t >> 4)) for r in range(16) for t in range(256)))
        m = s.tex()
        s.l += B.cmd(B.LIGHT, 30, 0, s.rom.add(B.light((0.3, 0.8, -0.6), 200)))
        s.view((0, 20, 0), (0, 0, 220))
        if not baked:
            s.l += B.cmd(B.MODEL, 0, 0, s.rom.add(B.matrix(R, P)))
        mesh = B.Mesh()
        T = (lambda v: R @ v + P) if baked else (lambda v: v)
        D = (lambda v: R @ v) if baked else (lambda v: v)
        e = 60.0
        for o, u, v, n in (((-e, -e, -e), (2 * e, 0, 0), (0, 2 * e, 0), (0, 0, -1)),
                           ((-e, -e, -e), (0, 0, 2 * e), (0, 2 * e, 0), (-1, 0, 0)),
                           ((e, -e, -e), (0, 0, 2 * e), (0, 2 * e, 0), (1, 0, 0)),
                           ((-e, e, -e), (2 * e, 0, 0), (0, 0, 2 * e), (0, 1, 0))):
            o, u, v, n = (np.array(k, float) for k in (o, u, v, n))
            mesh.quad(T(o), D(u), D(v), 64, 64, m, D(n))
        s.mesh(mesh, lit=True)
        out.append(s.done().go())
    a, b = (np.array([list(r) for r in c.rows]) for c in out)
    assert (a > 0).sum() > 3000
    assert ((a > 0) != (b > 0)).mean() < 0.01
    both = (a > 0) & (b > 0)
    assert (np.abs((a[both] >> 4) - (b[both] >> 4)) <= 1).mean() > 0.99      # the light row


def test_cart_ram_list_and_buffer_1():
    s = room()
    want = s.go()
    c = s.chip()
    l = bytearray(s.rom.bytes()[s.ptr:])
    l[1] = 1                                              # FRAME: buffer 1
    c.ram[0x1C000:0x1C000 + len(l)] = l
    j = c.run(B.RAM_SPACE | 0x1C000)
    assert j.error == 0 and j.status == 2
    assert c.ram[0x10000:0x17E00] == want.ram[0x8000:0xFE00]
    assert not any(c.ram[0x8000:0x10000]) and not any(c.ram[0x17E00:0x1C000])


def test_cull_skips_only_what_is_off_screen():
    s = Scene()
    s.view()
    m = s.flat(9)
    kept = 0
    for k, (x, y, z, vis) in enumerate(((0, 0, 100, 1), (0, 0, -40, 0), (400, 0, 100, 0),
                                        (-400, 0, 100, 0), (0, 300, 100, 0), (0, -300, 100, 0),
                                        (80, 0, 100, 1), (0, -52, 100, 1))):
        me = B.Mesh()
        me.quad((x - 8, y - 8, z), (16, 0, 0), (0, 16, 0), 8, 8, m, (0, 0, -1))
        body = me.emit(s.rom, False)
        s.l += B.cmd(B.CULL, 0, len(body) // 8, s.rom.add(me.sphere())) + body
        kept += 2 * vis
    j = s.done().go().job
    assert j.perf["submitted"] == kept


def test_palette_and_state_kept_between_pictures():
    s = room()
    pal = bytes(i * 7 & 255 for i in range(512))
    p = s.rom.add(pal)
    second = s.rom.add(B.cmd(B.FRAME, 1, W // 8 | H // 8 << 8, 0) + B.cmd(B.PALETTE, 0, 0, p)
                       + s.l[-32:] + B.cmd(B.DRAW) + B.cmd(B.END))
    c = s.chip()
    c.run(s.ptr)
    j = c.run(second)
    assert j.error == 0 and c.ram[0x10000 + 32256:0x18000] == pal


# ---- output layouts and timing -------------------------------------------------
@pytest.mark.parametrize("size,layout", [((224, 144), 1), ((128, 88), 2), ((128, 72), 1), ((256, 160), 0)])
def test_layouts(size, layout):
    s = room(W=size[0], H=size[1], layout=layout)
    chunky = room(W=size[0], H=size[1], layout=2).go()
    c = s.go()
    assert c.job.error == 0
    mask = 15 if layout == 1 else 255
    assert [bytes(v & mask for v in r) for r in chunky.rows] == [bytes(r) for r in c.rows]
    n = size[0] * size[1] // (2 if layout == 1 else 1)
    if n < 32768:                                       # nothing outside the picture
        assert not any(c.ram[0x8000 + n:0x10000])


def test_planar_bytes():
    """One known pixel: colour $A5 at x = 10, y = 9."""
    ram = bytearray(65536)
    s = Scene()
    c = s.chip()
    c.W, c.H, c.layout, c.fbase = 224, 144, 0, 0x8000
    c.rom_grants = c.ram_grants = C.Grants()
    c.cpu = []
    line = bytearray(224)
    line[10] = 0xA5
    c._store(9, 224, line, 0)
    tile = 28 + 1
    want = {tile * 64 + (b >> 1) * 16 + 2 + (b & 1) for b in (0, 2, 5, 7)}
    got = {i for i in range(0x8000) if c.ram[0x8000 + i]}
    assert got == want and {c.ram[0x8000 + i] for i in got} == {0x20}


def test_bytes_do_not_depend_on_grants():
    s = room(cut=True)
    a = s.go()
    r = random.Random(4)
    odd = [sorted(r.sample(range(200000), 9000)) for _ in range(2)]      # with long droughts
    for kw in (dict(slots="console-wram"), dict(slots="floor"), dict(slots="floor-2"),
               dict(slots="floor-no-dma"), dict(go_line=185), dict(slots=(*odd, 700000))):
        b = s.go(**kw)
        assert b.ram == a.ram and b.job.perf == a.job.perf
        assert (b.job.rom_grants, b.job.ram_grants) == (a.job.rom_grants, a.job.ram_grants)
        assert b.job.clocks != a.job.clocks


def test_a_picture_that_loses_its_memory():
    """Slots stop in the middle of a picture: error 6, no FRAME DONE, and the next is right."""
    s = room()
    want = s.go()
    for stop in (100_000, 400_000):
        for mem in (0, 1):
            t = [list(range(0, 4_000_000, 16)), list(range(0, 4_000_000, 16))]
            t[mem] = [x for x in t[mem] if x < stop]
            c = s.chip(slots=(*t, 1 << 40))
            j = c.run(s.ptr)
            assert (j.error, j.status) == (6, 64) and stop < j.clocks < stop + (1 << 21) + 200_000
            c.slots = "console"
            j = c.run(s.ptr)
            assert (j.error, j.status) == (0, 2) and c.ram == want.ram


def test_tables():
    """The Mode 7 matrices against the ground plane they describe."""
    s = Scene()
    pitch, yaw, height, f, cy, first, n = 0.5, 0.8, 60.0, 200.0, 112, 20, 200
    q = lambda v: int(round(v * 65536))
    a = lambda y: (math.sin(pitch) * f + (y - cy) * math.cos(pitch)) / height
    b = lambda y: math.cos(pitch) * f - (y - cy) * math.sin(pitch)
    rec = struct.pack("<I7i", n << 24 | 0x18000, q(a(first)), q(a(1) - a(0)), q(b(first)),
                      q(b(1) - b(0)), 256, q(math.cos(yaw)), q(math.sin(yaw)))
    ptr = s.rom.add(B.cmd(B.TABLES, 0, 0, s.rom.add(rec)) + B.cmd(B.END))
    c = s.chip()
    j = c.run(ptr)
    assert j.error == 0 and j.status == 4

    def lines(at):
        out = []
        while c.ram[at]:
            k = c.ram[at] & 127
            at += 1
            for _ in range(k):
                out.append(struct.unpack_from("<2h", c.ram, at))
                at += 4
        return out
    ab, cd = lines(0x18000), lines(0x18400)
    assert len(ab) == len(cd) == n
    for i in range(n):
        y = first + i
        sc, d = 1 / a(y), b(y) / a(y)
        for x in (-128, 0, 127):
            want = (sc * x * math.cos(yaw) - d * math.sin(yaw), sc * x * math.sin(yaw) + d * math.cos(yaw))
            got = ((ab[i][0] * x + ab[i][1] * (256 + i)) / 256, (cd[i][0] * x + cd[i][1] * (256 + i)) / 256)
            assert abs(got[0] - want[0]) < 3 and abs(got[1] - want[1]) < 3, (i, x)
