#!/usr/bin/env python3
"""sffx_first_probe.py - one run of sffx_first on the chip-enabled core, with things
done to the machine from outside. A helper for tests/test_sffx_first.py, not a test
module (the core has to be the only one in its process).

    python3 tests/sffx_first_probe.py '<json spec>'

Spec: rom, map (the allocator's output directory), out (a directory), max (display
frames), after ([frames, {button: true}] pairs to go on with once the result stands;
30 frames of nothing without it), shots
{name: frame}, stops {name: pictures shown} (a screenshot and the frame store, once,
while stage 6 stands at that picture), end (a name: a screenshot of the last frame), tap (an adapter in port 2), faults: a list of
  {stage, env: {name: value}}       set in this process's environment, once, when that
                                    stage begins (the core reads its switches at GO)
  {stage, once: bool, ram: [address, and, or]}    cart RAM bytes changed after every
  {stage, once: bool, rom: [address, and, or]}    frame of that stage, or after one;
                                                  the same for the ROM image
  {stage, once: bool, vram / cgram: [address, and, or]}    and for the video memory
  (free: 1 in any of them: only while the owner flies)
  {stage, tied: bit}                every frame of the stage, cart RAM as it would read
                                    with that address line stuck at 1
Writes out/run.pickle: a row a display frame (stage, scene, failed), the text off VRAM
at the end, and cart RAM.
"""
import json
import os
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "tests")]


def main():
    import machine as M             # binds the core: only ever in the child
    from sffx_probe import symbols
    MT = M.MemoryType
    spec = json.loads(sys.argv[1])
    sym, out = symbols(spec["map"]), Path(spec["out"])
    m = M.Machine(spec["rom"], **(dict(port2="multitap") if spec.get("tap") else {}))
    word = lambda name: m.read_u16(MT.SnesWorkRam, sym[name])
    shots = {f: k for k, f in spec.get("shots", {}).items()}
    rows, done, over, stops = [], set(), False, {}
    after = [pad for n, pad in spec.get("after", [[30, {}]]) for _ in range(n)]
    t0 = time.perf_counter()
    while len(rows) < spec["max"] and (after or not over):
        over = over or bool(rows) and rows[-1]["stage"] == 9 and rows[-1]["scene"] == 1
        m.advance(1, after.pop(0) if over and after else {})
        n = len(rows) + 1
        row = dict(frame=m.ppu_frame_count(), shown=word("ES_SFV_SHOWN"), stage=word("US_STAGE"), failed=word("US_FAILED"),
                   scene=m.read_byte(MT.SnesWorkRam, sym["ES_SM_CTL"]), free=word("US_FREE"))
        if n < 4:                   # not yet MAIN's
            row["stage"] = 0
        rows.append(row)
        for i, f in enumerate(spec.get("faults", ())):
            if f["stage"] != row["stage"] or i in done or f.get("free") and not (row["free"] and row["scene"] == 0):
                continue
            if "env" in f:
                os.environ.update(f["env"])
                done.add(i)
            if f.get("once"):
                done.add(i)
            for key, kind in (("ram", MT.SnesSaveRam), ("rom", MT.SnesPrgRom),
                              ("vram", MT.SnesVideoRam), ("cgram", MT.SnesCgRam)):
                if key in f:
                    at, keep, put = f[key]
                    m.write_byte(kind, at, m.read_byte(kind, at) & keep | put)
            if "tied" in f:
                ram, bit = bytearray(m.read_bytes(MT.SnesSaveRam, 0, 0x20000)), 1 << f["tied"]
                for a in range(0, 0x20000, 2 * bit):
                    ram[a:a + bit] = ram[a + bit:a + 2 * bit]
                m.write_bytes(MT.SnesSaveRam, 0, bytes(ram))
        for name, shown in spec.get("stops", {}).items():
            if name not in stops and row["stage"] == 6 and row["shown"] == shown and word("US_BACK"):
                stops[name] = m.read_bytes(MT.SnesSaveRam, 0x8000 if shown & 1 else 0x10000, 0x8000)
                m.take_screenshot(str(out / f"{name}.png"))      # spends a frame
        if n in shots:
            m.take_screenshot(str(out / (shots[n] + ".png")))
    if "end" in spec:
        m.take_screenshot(str(out / (spec["end"] + ".png")))
    end = dict(text=m.read_bytes(MT.SnesVideoRam, 2 * sym["ES_V_TEXT_MAP"], 2048),
               ram=m.read_bytes(MT.SnesSaveRam, 0, 0x20000))
    (out / "run.pickle").write_bytes(pickle.dumps(dict(rows=rows, end=end, stops=stops, seconds=time.perf_counter() - t0)))
    print(json.dumps(dict(frames=len(rows), last=rows[-1])), flush=True)
    os._exit(0)     # everything is written; the core's own exit code crashed once in 60 runs


if __name__ == "__main__":
    main()
