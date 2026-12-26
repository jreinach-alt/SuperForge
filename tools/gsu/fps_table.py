#!/usr/bin/env python3
"""Measure gsu_demo's faces-vs-fps table in the emulator (docs/notes/gsu.md).

For each mix (mixed solids / icosahedra), each GSU clock (CLSR 0 = 10.74 MHz,
1 = 21.48 MHz) and each object count 1..12, the demo's own state words are
set (the same words the d-pad / Select / L-R write), the demo settles, and
the runtime's copy counter (gsu_ctl+2: one count per bitmap shown) is read
over a 120-frame window. fps = copies / 2 on NTSC.

The face columns come from tools/gsu/poly_ref.py: TOTAL is every polygon of
every object in the scene; DRAWN is the mean front-facing triangle count over
the sampled angles (what the rasteriser actually fills).

Mesen's GSU clock-rate setting stays at its default 100%.

    python3 tools/gsu/fps_table.py [--rom build/gsu_demo.sfc] [--md OUT.md]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor"))
sys.path.insert(0, str(ROOT))

from machine import Machine, MemoryType  # noqa: E402
from tools.gsu import poly_ref as P  # noqa: E402

W = MemoryType.SnesWorkRam
WINDOW = 120
SETTLE = 20


def _sym(jm, name):
    for p in [*jm["globals"], *jm["scenes"]["play"]["placements"]]:
        if p["sym"] == name:
            return p["start"]
    raise KeyError(name)


def measure(rom, jm):
    gp, ctl = _sym(jm, "ES_GPOLY_ST"), _sym(jm, "ES_GSU_CTL")
    meshes = P.load_meshes()
    rows = []
    m = Machine(str(rom))
    try:
        m.advance(60)
        for mix in ("mixed", "ico"):
            m.write_bytes(W, gp + 6, (1 if mix == "ico" else 0).to_bytes(2, "little"))
            for clsr in (1, 0):
                m.write_byte(W, ctl + 1, clsr)
                for n in range(1, P.MAXOBJ + 1):
                    m.write_bytes(W, gp + 4, n.to_bytes(2, "little"))
                    m.advance(SETTLE)
                    a1 = int.from_bytes(m.read_bytes(W, gp, 2), "little")
                    a2 = int.from_bytes(m.read_bytes(W, gp + 2, 2), "little")
                    s0 = int.from_bytes(m.read_bytes(W, ctl + 2, 2), "little")
                    m.advance(WINDOW)
                    s1 = int.from_bytes(m.read_bytes(W, ctl + 2, 2), "little")
                    total, tris = P.face_counts(meshes, mix, n)
                    drawn = []
                    for k in range(4):     # spread over the window's angles
                        st = {}
                        P.render(meshes, mix, n, (a1 + 30 * k) & 255,
                                 (a2 + 60 * k) & 255, st)
                        drawn.append(tris - st["culled"])
                    rows.append({
                        "mix": mix, "mhz": 21.48 if clsr else 10.74, "n": n,
                        "faces": total, "tris": tris,
                        "drawn": round(sum(drawn) / len(drawn)),
                        "fps": (s1 - s0) * 60 / WINDOW,
                    })
    finally:
        m.close()
    return rows


def markdown(rows):
    out = ["| solids | objects | faces | triangles | drawn (front) "
           "| fps @ 21.48 MHz | fps @ 10.74 MHz |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    key = {(r["mix"], r["n"], r["mhz"]): r for r in rows}
    for mix in ("mixed", "ico"):
        for n in range(1, P.MAXOBJ + 1):
            f, s = key[(mix, n, 21.48)], key[(mix, n, 10.74)]
            out.append(f"| {mix} | {n} | {f['faces']} | {f['tris']} | {f['drawn']} "
                       f"| {f['fps']:g} | {s['fps']:g} |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(ROOT / "build" / "gsu_demo.sfc"))
    ap.add_argument("--map", default=str(ROOT / "build" / "gd" / "symbol_map.json"))
    ap.add_argument("--md")
    ap.add_argument("--json")
    a = ap.parse_args()
    rows = measure(a.rom, json.loads(Path(a.map).read_text()))
    md = markdown(rows)
    print(md)
    if a.md:
        Path(a.md).write_text(md + "\n")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
