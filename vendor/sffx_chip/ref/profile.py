# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""Where the GP's clocks go: instructions and clocks by routine of gp/default.gp."""
from __future__ import annotations

from .chip import CHIP_HZ, ROOT, default_program  # noqa: F401
from . import chip as _c

# routine -> its labels' ranges (first label, label after the last)
PARTS = {
    "start, list walk, state": [("start", "c_cull"), ("c_frame", "xform")],
    "cull": [("c_cull", "c_frame")],
    "vertex: transform, light, project": [("xform", "c_tris")],
    "triangle: reject, sort, store": [("c_tris", "clip")],
    "clip": [("clip", "c_sprite")],
    "sprite": [("c_sprite", "c_draw")],
    "line step": [("c_draw", "event"), ],
    "edge change, retire": [("event", "edge")],
    "setup": [("edge", "c_tables")],
    "tables": [("c_tables", None)],
}


def labels():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gpasm", ROOT / "tools" / "gpasm.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    p = mod.assemble((ROOT / "gp" / "default.gp").read_text())
    return p.labels, len(p.words)


def profile(chip):
    """Of the chip's last job: {part: (words, instructions, clocks)}; the waits for the
    resolve stage are taken out of the line step."""
    lab, n = labels()
    out = {}
    for k, rs in PARTS.items():
        w = i = c = 0
        for a, b in rs:
            a, b = lab[a], lab[b] if b else n
            w += b - a
            i += sum(chip.gp.count[a:b])
            c += sum(chip.gp.clocks[a:b])
        out[k] = [w, i, c]
    out["line step"][2] -= chip.st["gp_wait"]
    out["counts"] = dict(vertices=chip.gp.count[lab["emit"]], submitted=chip.gp.count[lab["submit"]],
                         setups=chip.gp.count[lab["activate"]], steps=chip.gp.count[lab["dospan"]],
                         clips=chip.gp.count[lab["clip"]], culls=chip.gp.count[lab["c_cull"]])
    return out


def show(chip) -> str:
    p = profile(chip)
    n = p.pop("counts")
    per = {"vertex: transform, light, project": "vertices", "triangle: reject, sort, store": "submitted",
           "clip": "clips", "line step": "steps", "setup": "setups", "cull": "culls"}
    s = [f"{'part':36}{'words':>6}{'instr':>9}{'clocks':>9}{'ms':>7}   per item"]
    for k, (w, i, c) in p.items():
        t = f"{k:36}{w:6}{i:9}{c:9}{c / CHIP_HZ * 1000:7.2f}"
        if k in per and n[per[k]]:
            m = n[per[k]]
            t += f"   {m} {per[k]}: {i / m:.1f} instr, {c / m:.0f} clocks"
        s.append(t)
    return "\n".join(s)
