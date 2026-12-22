"""tools/gsu/opoly_ref.py — the reference the OBJ-mode SuperFX rail is held to.

No emulator. These check the reference against things it did not compute
itself: the PPU's OBJ tile order, the Mode 7 floor's own sampling (a solid's
ground point must be where the floor shows that world point), the sprite
size rule, and the per-line sliver budget.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.gsu import opoly_ref as R  # noqa: E402
from tools.gsu import poly_ref as P  # noqa: E402

RING = [(512, 520, 10), (480, 500, 16), (548, 494, 12), (500, 460, 20),
        (536, 440, 14), (458, 430, 18), (576, 420, 22), (516, 392, 24)]


@pytest.fixture(scope="module")
def meshes():
    return R.load_meshes()


def _objs(mset, spin=0):
    return [R.Obj(R.SETS[mset][k], 2 + 4 * k, 3 * spin + 17 * k, spin + 9 * k, *RING[k])
            for k in range(R.MAXOBJ)]


def test_obj_tile_order_is_the_ppu_2d_layout():
    # 16 tiles per OBJ row: a 16 x 16 sprite at tile t reads t, t+1, t+16, t+17
    for k in range(R.MAXOBJ):
        cx, cy = R.cells()[k]
        t = R.cell_tile(k)
        assert R.obj_tile(cx - 16, cy - 16) == t
        assert R.obj_tile(cx - 8, cy - 8) == t + 17           # the small sprite
        assert R.obj_tile(cx + 8, cy + 8) == t + 3 + 3 * 16   # the big one's last
    assert R.ATLAS_TILES == 128 and R.ATLAS_BYTES == 4096
    assert max(R.obj_tile(x, y) for x in range(R.ATLAS_W)
               for y in range(R.ATLAS_H)) == R.ATLAS_TILES - 1


def test_pack_unpack_round_trip(meshes):
    pix, _ = R.frame(meshes, _objs("fleet", 5), 512, 560, 3)
    assert any(any(r) for r in pix)
    assert R.unpack_obj(R.pack_obj(pix)) == pix


@pytest.mark.parametrize("mset", R.SET_ORDER)
@pytest.mark.parametrize("head", [0, 7, 21, 40, 58])
def test_drawing_stays_in_its_sprite(meshes, mset, head):
    """Every lit pixel of object k lies in the sprite its size bit names,
    so the OAM entry shows the whole solid and nothing of a neighbour."""
    for spin in (0, 11):
        objs = _objs(mset, spin)
        for k in range(R.MAXOBJ):
            alone = [o if i == k else R.Obj(o.mesh, o.base, o.a1, o.a2, 0, 0, 0)
                     for i, o in enumerate(objs)]
            # objects at the camera are culled (nearer than DMIN): k alone
            pix, res = R.frame(meshes, alone, 512, 560, head)
            vis, _, _, _, big = res[k]
            cx, cy = R.cells()[k]
            half = 16 if big else 8
            for y in range(R.ATLAS_H):
                for x in range(R.ATLAS_W):
                    if pix[y][x]:
                        assert vis
                        assert cx - half <= x < cx + half and cy - half <= y < cy + half


@pytest.mark.parametrize("head", [0, 3, 6, 58, 61])   # poses facing the ring
def test_ground_point_lands_on_the_floor(head):
    """A solid's ground point (h = 0) projected by `project` is the screen
    point where the Mode 7 floor (pose table, mode7_persp origin) shows the
    same world point — the reference's projection and the floor agree."""
    S = R.scales()
    KL, RK, SC = R.klut(S), R.rk32(S), R.sctab(S)
    camx, camy = 512, 560
    hits = 0
    for (wx, wy, _) in RING + [(530, 470, 0), (470, 520, 0)]:
        o = R.Obj("cube", 0, 0, 0, wx, wy, 0)
        vis, sx, sy, d, k, _ = R.project(o, camx, camy, head, S, KL, RK, SC)
        if not vis or not (0 <= sx < 256 and R.TOP <= sy < 224):
            continue
        fx, fy = R.floor_texel(sx, sy, camx, camy, head, S)
        dx = (fx - wx + 512) % 1024 - 512
        dy = (fy - wy + 512) % 1024 - 512
        # one screen pixel of the floor spans up to S[k]/256 world px
        tol = 1.5 * max(1.0, S[sy - R.TOP] / 256) + 1
        assert abs(dx) <= tol and abs(dy) <= tol, (head, wx, wy, sx, sy, fx, fy)
        hits += 1
    assert hits >= 4, "too few on-screen ground points: the test proves nothing"


@pytest.mark.parametrize("head", range(0, 64, 3))
def test_oam_respects_the_line_limits(meshes, head):
    pix, res = R.frame(meshes, _objs("geo"), 512, 560, head)
    ents, order = R.oam(res, R.MAXOBJ)
    for line in range(224):
        sprites = slivers = 0
        for x9, y, _, _, big in ents[:len(order)]:
            size = 32 if big else 16
            top = (y + 1) & 0xFF
            top = top - 256 if top + size > 256 else top
            if top <= line < top + size:
                sprites += 1
                x = x9 - 512 if x9 >= 256 else x9
                slivers += sum(1 for c in range(size // 8) if -8 < x + 8 * c < 256)
        assert sprites <= 32 and slivers <= 34


def test_oam_sorts_nearest_first_and_hides_the_rest(meshes):
    pix, res = R.frame(meshes, _objs("fleet"), 512, 560, 0)
    ents, order = R.oam(res, R.MAXOBJ)
    ds = [res[k][3] for k in order]
    assert ds == sorted(ds) and len(order) >= 4
    for e in ents[len(order):]:
        assert e[1] == R.OAM_HIDE_Y and e[4] == 0


def test_face_counts(meshes):
    assert R.face_counts(meshes, "geo", 8) == (640, 640)
    f, t = R.face_counts(meshes, "fleet", 8)
    assert (f, t) == (86, 104)
    assert R.face_counts(meshes, "ico", 8)[0] == 160


def test_sin64_matches_the_table_definition():
    import math
    for h in range(80):
        assert R.sin64(h) == round(256 * math.sin(2 * math.pi * h / 64))


def test_palette_is_the_poly_palette():
    assert len(P.palette_bgr15()) == 32
