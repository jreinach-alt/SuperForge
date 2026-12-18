"""tools/gsu/poly_ref.py — the reference renderer's own contracts.

The demo test (tests/test_gsu_demo.py) proves the GSU program equals this
reference bit for bit; these tests prove the reference keeps the promises
the GSU program relies on and does not check itself: the OBJ import, the
canvas bound (the rasteriser does not clip), and the bitmap packing.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.gsu import poly_ref as P  # noqa: E402


@pytest.fixture(scope="module")
def meshes():
    return P.load_meshes()


def test_obj_import_counts(meshes):
    # (polygons, triangles, vertices) of the four imported .obj solids
    want = {"icosahedron": (20, 20, 12), "cube": (6, 12, 8),
            "octahedron": (8, 8, 6), "prism": (8, 20, 12)}
    got = {k: (m.polygons, len(m.tris), len(m.verts)) for k, m in meshes.items()}
    assert got == want
    for m in meshes.values():
        assert len(m.verts) <= P.MAXV and len(m.normals) <= P.MAXN


def test_face_counts_scale_with_objects(meshes):
    assert P.face_counts(meshes, "ico", P.MAXOBJ) == (20 * P.MAXOBJ,) * 2
    assert P.face_counts(meshes, "mixed", 0) == (0, 0)


@pytest.mark.parametrize("mix", ["mixed", "ico"])
def test_every_slot_stays_inside_the_canvas(meshes, mix):
    """The GSU rasteriser does not clip: every projected vertex of every
    slot must land inside 256 x 128 at every angle pair (sampled on a
    grid; the full 256 x 64 sweep measured x 2..251, y 6..122)."""
    tabs = (P.sin_table(), P.recip_table(), P.inv_table())
    objs = P.object_table(mix)
    assert len(objs) == P.MAXOBJ
    for a1 in range(0, 256, 8):
        for a2 in range(0, 256, 16):
            for sv, _, (x0, y0, x1, y1), _ in P.project(meshes, objs, a1, a2, tabs):
                assert 0 <= x0 and x1 < P.SCREEN_W, (mix, a1, a2, x0, x1)
                assert 0 <= y0 and y1 < P.SCREEN_H, (mix, a1, a2, y0, y1)


def test_pack_unpack_round_trip(meshes):
    pix, _ = P.render(meshes, "mixed", 8, 40, 90)
    packed = P.pack_4bpp(pix)
    assert len(packed) == P.SCREEN_W * P.SCREEN_H // 2
    assert P.unpack_4bpp(packed) == pix
    assert any(any(row) for row in pix)


def test_palette_is_sixteen_bgr15_words():
    pal = P.palette_bgr15()
    assert len(pal) == 32
    assert all(int.from_bytes(pal[i:i + 2], "little") < 0x8000 for i in range(0, 32, 2))
