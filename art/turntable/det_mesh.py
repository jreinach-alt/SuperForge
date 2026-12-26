"""det_mesh.py — make the car models build the same mesh every run (Blender).

Found while checking that two runs of the showroom build are byte-identical:
they were not, for AEGIR LM. `carlib.ellipsoid` makes its mesh with
`bmesh.ops.create_uvsphere`, whose faces come out in a different order, with a
different first corner, from one Blender process to the next (the vertices do
not change). A quad's first corner decides which diagonal it is split along
for rendering, and the EXACT boolean that cuts the wheel arches out of AEGIR's
four fender humps passes the scrambled order on to its result — so a few raw
samples along those edges differed between runs, and now and then one sprite
pixel with them.

`install()` wraps `carlib.ellipsoid` (and the name `models` imported) so
every ellipsoid's mesh is rebuilt in a canonical order before anything else
uses it: vertices sorted by (z, y, x), each face rotated to start at its
lowest vertex, faces sorted. The shape is untouched.
"""
from __future__ import annotations

import bpy

import carlib as CL
import models


def canonicalise(ob, smooth=60.0):
    me = ob.data
    co = [tuple(v.co) for v in me.vertices]
    order = sorted(range(len(co)), key=lambda i: (co[i][2], co[i][1], co[i][0]))
    new_index = {old: new for new, old in enumerate(order)}
    polys = []
    for p in me.polygons:
        idx = [new_index[i] for i in p.vertices]
        k = idx.index(min(idx))
        polys.append((tuple(idx[k:] + idx[:k]), p.material_index))
    polys.sort()
    new = bpy.data.meshes.new(me.name)
    new.from_pydata([co[i] for i in order], [], [p[0] for p in polys])
    for m in me.materials:
        new.materials.append(m)
    for p, (_, mi) in zip(new.polygons, polys):
        p.material_index = mi
    CL.finish_mesh(new, smooth)
    ob.data = new
    bpy.data.meshes.remove(me)


def install():
    if getattr(CL.ellipsoid, "_canonical", False):
        return
    original = CL.ellipsoid

    def ellipsoid(*args, **kwargs):
        out = original(*args, **kwargs)
        for ob in out:
            canonicalise(ob)
        return out

    ellipsoid._canonical = True
    CL.ellipsoid = ellipsoid
    models.ellipsoid = ellipsoid
