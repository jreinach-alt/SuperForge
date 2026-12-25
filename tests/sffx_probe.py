#!/usr/bin/env python3
"""sffx_probe.py - fly one sffx_hall image on the chip-enabled core and write down
what the machine did. A helper for tests/test_sffx_hall.py, not a test module:
that core has to be the only one in its process (vendor/sffx_core.py).

    python3 tests/sffx_probe.py '<json spec>'      (environment: sffx_core.child_env())

Spec: rom, map (the allocator's output directory), out (a directory),
script [[frames, {button: true}], ...], keep (pictures whose VRAM and CGRAM are
kept: "all" or a list), split (tiles of a buffer's own and shared, at another height than 144), shoot (kept pictures to take a screenshot of), shots {name: frame}, tap (a four-pad adapter in port 2),
cart_ram (keep all of cart RAM as it was after the first frame and at the end).
Writes out/run.pickle: lists (every picture's list as it lies in cart RAM once
started, with the pad and the camera it was made from), shown (VRAM and CGRAM of the
kept pictures on the display frame they went up) and one row a display frame.
"""
import json
import pickle
import re
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))
FLY = ("yaw", "pitch", "x", "y", "zl", "zh", "vturn", "vlook", "vfwd", "vside", "vrise")


def symbols(directory) -> dict:
    out = {}
    for inc in ("engine_state_fly.inc", "engine_state_globals.inc", "engine_state_status.inc"):
        for name, v in re.findall(r"^(\w+) = (\$?[0-9A-Fa-f]+)\b", (Path(directory) / inc).read_text(), re.M):
            out.setdefault(name, int(v[1:], 16) if v[0] == "$" else int(v))
    return out


def main():
    import machine as M             # binds the core: only ever in the child
    MT = M.MemoryType
    spec = json.loads(sys.argv[1])
    sym, out = symbols(spec["map"]), Path(spec["out"])
    out.mkdir(parents=True, exist_ok=True)
    kw = dict(port2="multitap") if spec.get("tap") else {}
    m = M.Machine(spec["rom"], **kw)
    u16 = lambda name, off=0: m.read_u16(MT.SnesWorkRam, sym[name] + off)
    lists, shown, rows, n = [], {}, [], 0
    first = b""
    shots = {f: k for k, f in spec.get("shots", {}).items()}
    t0 = time.perf_counter()
    for count, pad in spec["script"]:
        for _ in range(count):
            m.advance(1, pad)
            n += 1
            if n == 1 and spec.get("cart_ram"):
                first = m.read_region(MT.SnesSaveRam)
            cur = m.read_byte(MT.SnesWorkRam, sym["ES_SM_CTL"])
            row = dict(frame=m.ppu_frame_count(), scene=cur, irqs=u16("US_IRQS"), why=u16("ES_SFX_WHY"))
            if cur == 0 and not row["why"] and u16("US_ARMED") and (
                    lists or u16("ES_SFV_GO") + u16("ES_SFV_READY") < 2):             # not power-on RAM
                row.update({k: u16("ES_SFV_" + k.upper()) for k in ("go", "ready", "done", "shown", "prob")})
                diag = m.read_bytes(MT.SnesWorkRam, sym["ES_SFV_DIAG"], sym["ES_SFV_DIAG_SIZE"])
                row["diag"] = [int.from_bytes(diag[i:i + 2], "little") for i in range(0, len(diag), 2)]
                if row["go"] + row["ready"] > len(lists):         # one more built
                    assert row["go"] + row["ready"] == len(lists) + 1, "a list went by unseen"
                    lists.append(dict(area=None, pad=u16("US_PAD"), frame=n,
                                      **{f: u16("US_" + f.upper()) for f in FLY}))
                area = m.read_bytes(MT.SnesSaveRam, sym["ES_X_SFX_LIST_OFS"], 2048)
                row.update(area=zlib.crc32(area), tail=int.from_bytes(area[-2:], "little"))
                if row["go"] and lists[row["go"] - 1]["area"] is None:  # one more started
                    lists[row["go"] - 1]["area"] = area
                k = row["shown"] - 1
                if k >= 0 and k not in shown and (spec["keep"] == "all" or k in spec["keep"]):
                    v = m.read_region(MT.SnesVideoRam)
                    x = 2 * sym["ES_V_SFV_CHR_Y" if k & 1 else "ES_V_SFV_CHR_X"]
                    z = 2 * sym["ES_V_SFV_CHR_Z"]
                    own, shared = spec.get("split", (344, 160))     # sffx_view: SFV_X_TILES, SFV_Z_TILES
                    shown[k] = dict(tiles=v[x:x + own * 64] + v[z:z + shared * 64], cgram=m.read_region(MT.SnesCgRam),
                                    frame=n)
                    if spec.get("keep_hud"):
                        start = 2 * sym["ES_V_SFV_MAP_TEXT"]
                        shown[k]["hud"] = v[start:start + 2048]
                    if k in spec.get("shoot", ()):
                        m.take_screenshot(str(out / f"picture{k}.png"))     # spends a frame
            rows.append(row)
            if n in shots:
                m.take_screenshot(str(out / (shots[n] + ".png")))
    seconds = time.perf_counter() - t0
    end = dict(first_ram=first, cart_ram=m.read_region(MT.SnesSaveRam) if spec.get("cart_ram") else b"",
               text=m.read_bytes(MT.SnesVideoRam, 2 * sym["ES_V_TEXT_MAP"], 2048),
               rpt=m.read_bytes(MT.SnesWorkRam, sym["US_RPT"], sym["US_RPT_SIZE"]),
               hud=m.read_bytes(MT.SnesVideoRam, 2 * sym["ES_V_SFV_MAP_TEXT"], 2048))
    (out / "run.pickle").write_bytes(pickle.dumps(dict(lists=lists, shown=shown, rows=rows, end=end, frames=n,
                                                       seconds=seconds)))
    print(json.dumps(dict(frames=n, seconds=round(seconds, 2), pictures=len(lists), last=rows[-1])))


if __name__ == "__main__":
    main()
