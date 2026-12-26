"""Faces vs fps for gsu_m7_demo (docs/notes/gsu.md §8.4): mesh sets x objects x both
GSU clocks, every row from a COLD start. Run after `make gsu_m7_demo`.

    python tools/gsu/opoly_fps_table.py [out.json] [--sets fleet,ico,geo]
        [--objs 1-8] [--starts 6]

Why cold starts, and several different ones (audit-1 F4). A rate measured by
walking one booted machine from 1 object to 8 depends on the history: the
frame phase the pipeline settled into. The same load could read 60 fps when
objects were added one at a time and 30 fps from a cold start. So each row
boots a fresh machine per START and counts the runtime's copies over 240
frames. The starts are genuinely different initial conditions (audit-2 N3:
the first version only moved the counting window over one run): each boots
with its own power-on seed (RAM, the GSU's RAM and the CPU/PPU phase come up
different) and writes the load on its own frame, 60..75, so the job pipeline
meets the NMI at a different point. The table publishes the MINIMUM over the
starts; the JSON keeps every start's rate.

Columns: pictures shown per second (normal mode), and the GSU's own jobs per
second with GOBJ_BENCH set (every STOP starts the next job; measured once per
row, after the first phase).
"""
import argparse
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor"))
sys.path.insert(0, str(ROOT))
from machine import Machine, MemoryType as T  # noqa: E402
from tools.gsu import opoly_ref as R  # noqa: E402

W = T.SnesWorkRam
# the starts: (frame the load is written on, power-on seed); None = the
# harness default seed
STARTS = ((60, None), (61, 0x13579B), (63, 0x2468AC), (66, 0x0BADF0),
          (70, 0x5EED01), (75, 0x7A11E5))
SETTLE = 40                              # frames after the write, uncounted
WINDOW = 240                             # frames counted per run (4 s)
SHOWN, DRAWN, CLSR, BENCH = 6, 14, 3, 22  # gsu_obj ctl offsets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?")
    ap.add_argument("--sets", default=",".join(R.SET_ORDER))
    ap.add_argument("--objs", default="1-8")
    ap.add_argument("--starts", type=int, default=len(STARTS))
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.objs.split("-"))
    jm = json.loads((ROOT / "build/gm7/symbol_map.json").read_text())
    ps = {p["sym"]: p["start"]
          for p in [*jm["globals"], *jm["scenes"]["fly"]["placements"]]}
    ctl, mset_at, nobj_at = ps["ES_GOBJ_CTL"], ps["US_MSET"], ps["US_NOBJ"]
    meshes = R.load_meshes()
    rom = str(ROOT / "build/gsu_m7_demo.sfc")
    rows = []
    for mset in a.sets.split(","):
        si = R.SET_ORDER.index(mset)
        for n in range(lo, hi + 1):
            faces, tris = R.face_counts(meshes, mset, n)
            row = {"set": mset, "n": n, "faces": faces, "tris": tris}
            for clsr, mhz in ((1, 21), (0, 10)):
                fps, jobs = [], None
                for at, seed in STARTS[:a.starts]:
                    m = Machine(rom) if seed is None else Machine(rom, seed=seed)

                    def u16(addr):
                        return int.from_bytes(m.read_bytes(W, addr, 2), "little")
                    m.advance(at)
                    m.write_bytes(W, mset_at, si.to_bytes(2, "little"))
                    m.write_bytes(W, nobj_at, n.to_bytes(2, "little"))
                    m.write_bytes(W, ctl + CLSR, bytes([clsr]))
                    m.advance(SETTLE)
                    s0 = u16(ctl + SHOWN)
                    m.advance(WINDOW)
                    fps.append(round((u16(ctl + SHOWN) - s0) * 60 / WINDOW, 1))
                    if jobs is None:
                        m.write_bytes(W, ctl + BENCH, b"\x01")
                        m.advance(20)
                        d0 = u16(ctl + DRAWN)
                        m.advance(120)
                        jobs = round((u16(ctl + DRAWN) - d0) / 2, 1)
                    Machine.close_current()
                row[f"{mhz}_fps"] = min(fps)
                row[f"{mhz}_fps_max"] = max(fps)
                row[f"{mhz}_fps_starts"] = fps
                row[f"{mhz}_jobs"] = jobs
            rows.append(row)
            print(json.dumps(row), flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
