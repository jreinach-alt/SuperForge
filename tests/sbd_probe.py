#!/usr/bin/env python3
"""sbd_probe.py — boot ONE sa1_boost_demo build under ONE console region and
report what it did. A helper for `tests/test_sa1_boost_demo.py`, not a test
module (the region is applied once per process — tests/region_probe.py).

    SF_REGION=pal python3 tests/sbd_probe.py '<json spec>'

Spec keys: rom, map, shot (screenshot path), window_s. Prints one
`SFSBD {json}` line:

  boost          the map places update state in I-RAM/BW-RAM
  sig            (boost) the SA-1's boot record, read from I-RAM
  sweep          the boot sweep's result as the game recorded it (best) and
                 the real seconds it took
  ref            the state check: update-state arrays read off the machine
                 (BW-RAM or WRAM) at two idle instants, against
                 tools/sbd_reference.py stepped between them; and every
                 frame's OAM (read from OAM memory) against the reference's
                 image for some update in that span
  ref_max        the same check at SBD_MAX, where an update spans several
                 frames (Boost 2, plain ~4-7): the publish/kick deferral
  rate           OAM changes per REAL second (master clock) at the game's
                 best count, at best+1, and at SBD_MAX — the frame rate the
                 player sees, never a game counter
  hud            the HUD's diagnostic rows (boosted build), read back from
                 the BG3 tilemap in VRAM, and the WRAM fields behind them
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
from pathlib import Path

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))
sys.path.insert(0, str(SUPERFORGE / "tools"))

MASTER_HZ = {"ntsc": 21_477_270, "pal": 21_281_370}
MT_IRAM = 27            # Mesen2 MemoryType::Sa1InternalRam
OAM_BYTES = 544
SBD_MAX = 128


def main() -> int:
    import machine as M
    import mesen_runner as _mr
    from mesen_runner import MemoryType
    import sbd_reference as R

    spec = json.loads(sys.argv[1])
    region = os.environ.get("SF_REGION", "").strip().lower()
    hz = MASTER_HZ.get(region)
    if hz is None:
        raise SystemExit("sbd_probe: SF_REGION must be ntsc or pal")
    jmap = json.loads((SUPERFORGE / spec["map"]).read_text())
    pool = list(jmap["globals"]) + [p for s in jmap["scenes"].values()
                                    for p in s["placements"]]
    sym = {p["sym"]: p for p in pool}
    boost = any(p["class"] == "bpage" for p in pool)
    page = sym["ES_I_BOOST_PAGE"]["start"] if boost else 0

    m = M.Machine(str(SUPERFORGE / spec["rom"]))
    lib = m._lib

    def clock():
        buf = (ctypes.c_uint8 * _mr._SNES_STATE_BUF_BYTES)()
        lib.GetConsoleState(ctypes.cast(buf, ctypes.c_void_p),
                            _mr._CONSOLE_TYPE_SNES)
        return int.from_bytes(bytes(buf)[0:8], "little")

    def pword(name, k=0):
        """A page word: I-RAM (boosted) or S-CPU DP in WRAM (plain)."""
        a = sym[name]["start"] + 2 * k
        if boost:
            return int.from_bytes(m.read_bytes(MT_IRAM, page + a, 2), "little")
        return int.from_bytes(m.read_bytes(MemoryType.SnesWorkRam, a, 2),
                              "little")

    def block(name):
        """A block array of SBD_MAX words: BW-RAM (boosted) or WRAM."""
        p = sym[name]
        mt = MemoryType.SnesSaveRam if boost else MemoryType.SnesWorkRam
        raw = m.read_bytes(mt, p["start"], p["size"])
        return [int.from_bytes(raw[2 * i:2 * i + 2], "little")
                for i in range(SBD_MAX)]

    def idle():
        """No update mid-flight: the arrays are a whole update's state."""
        if boost:
            mb = sym["ES_I_SA1_MBOX"]["start"]
            mbx = m.read_bytes(MT_IRAM, mb, 8)
            return mbx[4:6] == mbx[6:8]
        ctl = sym["ES_BST_CTL"]["start"]
        return m.read_bytes(MemoryType.SnesWorkRam, ctl + 2, 2) == b"\0\0"

    def snapshot():
        for _ in range(240):
            m.advance(1)
            if idle():
                return {"n": pword("US_N"), "upd": pword("US_UPD"),
                        "px": block("US_PX"), "py": block("US_PY"),
                        "vx": [R.s16(v) for v in block("US_VX")],
                        "vy": [R.s16(v) for v in block("US_VY")]}
        raise SystemExit("sbd_probe: no idle instant in 240 frames")

    def oam():
        return bytes(m.read_bytes(MemoryType.SnesSpriteRam, 0, OAM_BYTES))

    def rate(secs):
        """OAM changes per real second, and frames, over a window."""
        start, f0 = clock(), m.ppu_frame_count()
        last, changes = oam(), 0
        while (clock() - start) / hz < secs:
            m.advance(1)
            o = oam()
            changes += o != last
            last = o
        real = (clock() - start) / hz
        frames = m.ppu_frame_count() - f0
        return dict(changes=changes, frames=frames, real_s=real,
                    per_s=changes / real, per_frame=changes / frames)

    def press(btn, times=1):
        for _ in range(times):
            m.advance(1, pad1={btn: True})
            m.advance(2)

    out = dict(region=region, boost=boost, rom_md5=m.rom_md5)
    if boost:
        for _ in range(60):
            m.advance(1)
            sig = m.read_bytes(MT_IRAM, sym["ES_I_SA1_SIG"]["start"], 8)
            if sig[7] == 0xA5:
                break
        out["sig"] = sig.hex()

    # ---- the boot sweep ----------------------------------------------------
    t0 = clock()
    for _ in range(400):
        m.advance(30)
        if pword("US_SWEEP") == 1:
            break
    out["sweep"] = dict(done=pword("US_SWEEP"), best=pword("US_BEST"),
                        n=pword("US_N"), real_s=(clock() - t0) / hz)
    best = out["sweep"]["best"]
    m.advance(60)

    # ---- frame rate from OAM, at best, best+1, and the cap ---------------
    w = spec.get("window_s", 3.0)
    out["rate"] = {"best": dict(n=pword("US_N"), **rate(w))}
    m.screenshot(spec["shot"])
    press("up")
    m.advance(60)
    out["rate"]["best_plus_1"] = dict(n=pword("US_N"), **rate(w))
    if out["rate"]["best_plus_1"]["per_frame"] == 1.0:
        # a borderline edge: the sweep saw best + 1 miss somewhere in a whole
        # attractor period, this window did not; measure one count higher
        press("up")
        m.advance(60)
        out["rate"]["best_plus_2"] = dict(n=pword("US_N"), **rate(w))
    def set_n(target):
        """Drive the count with the D-pad (R/L = 8, UP/DOWN = 1)."""
        for _ in range(200):
            n = pword("US_N")
            if n == target:
                break
            btn = ("r" if target - n >= 8 else "l" if n - target >= 8
                   else "up" if target > n else "down")
            press(btn)
            m.advance(20)
        m.advance(60)
        return pword("US_N")

    def ref_check(span):
        """State + OAM against the reference over `span` frames at the
        current count: two idle snapshots, every frame's OAM in between."""
        s0 = snapshot()
        n = s0["n"]
        refs = [dict(px=list(s0["px"]), py=list(s0["py"]), vx=list(s0["vx"]),
                     vy=list(s0["vy"]), upd=s0["upd"])]
        for _ in range(span + 10):
            s = json.loads(json.dumps(refs[-1]))
            R.step(s, n)
            refs.append(s)
        parked = bytes([0, 0xF0, 0, 0]) * (SBD_MAX - n) + bytes(32)
        images = [R.oam_image(s, n) + parked for s in refs]
        # Match IN ORDER: a damped spark field driven by a periodic attractor
        # settles into a cycle, so whole images recur a period (128 updates)
        # apart and a global image->update lookup is ambiguous. Each frame
        # must show the same update as the frame before or a later one (a
        # short forward window); an image found only BEHIND the last match is
        # a backstep.
        seen, unmatched, lead, ks, back = 0, 0, 0, [], []
        first_back = None
        for _ in range(span):
            m.advance(1)
            o = oam()
            seen += 1
            cur = ks[-1] if ks else 0
            # a frame shows at most one update more than the frame before, so
            # a few updates of look-ahead suffice; a whole-cycle search would
            # alias (update -1, the lead frame's, equals update 127 once
            # locked)
            hit = next((j for j in range(cur, min(cur + 4, len(images)))
                        if images[j] == o), None)
            if hit is not None:
                ks.append(hit)
                continue
            old = next((j for j in range(cur - 1, max(cur - 9, -1), -1)
                        if images[j] == o), None) if ks else None
            if old is not None:
                back.append((cur, old))
                if len(back) == 1:
                    first_back = dict(frame=seen, recent=ks[-6:], old=old)
            elif ks:
                unmatched += 1      # after the first match: a real miss
            else:
                lead += 1           # still the update before s0's image
        s1 = snapshot()
        k1 = (s1["upd"] - s0["upd"]) & 0xFFFF
        want = refs[k1]
        arrays_ok = all(s1[a] == want[a] for a in ("px", "py", "vx", "vy"))
        first_bad = None
        if not arrays_ok:
            for a in ("px", "py", "vx", "vy"):
                for i in range(SBD_MAX):
                    if s1[a][i] != want[a][i]:
                        first_bad = [a, i, s1[a][i], want[a][i]]
                        break
                if first_bad:
                    break
        return dict(n=n, upd0=s0["upd"], updates=k1, arrays_ok=arrays_ok,
                    first_bad=first_bad, n_after=s1["n"],
                    frames=seen, oam_unmatched=unmatched,
                    oam_lead=lead,
                    oam_backsteps=back, oam_first_back=first_back,
                    oam_k_monotonic=all(a <= b for a, b in zip(ks, ks[1:])),
                    oam_k_first=ks[0] if ks else None,
                    oam_k_last=ks[-1] if ks else None,
                    oam_distinct=len(set(ks)),
                    moved=sum(1 for i in range(n)
                              if refs[0]["px"][i] != want["px"][i]),
                    # every live spark drawn at its own place (the per-spark
                    # targets are all different): distinct (x, y) in the last
                    # matched image
                    dots=len({(o[4 * i], o[4 * i + 1]) for i in range(n)}))

    # ---- the state + OAM check, at 3/4 of best: an update then ends well
    # inside a frame, so idle instants exist on both builds -------------
    out["ref_n"] = set_n(max(1, best * 3 // 4))
    out["ref"] = ref_check(150)

    for _ in range(80):                             # R until SBD_MAX
        if pword("US_N") >= SBD_MAX:
            break
        press("r")
        m.advance(20)
    m.advance(60)
    out["rate"]["max"] = dict(n=pword("US_N"), **rate(w))
    # ---- the update's own time at the cap, not quantised to frames --------
    # Both builds kick an update right after the NMI (the plain one waits
    # for it too) and every park point sits at the same scanline, so the
    # sparks an update has FINISHED by the first park after its kick
    # (US_I / 2, the loop's own index) are the sparks that build updates in
    # the same stretch of real time. The ratio of the two is the ratio of
    # update times per spark — what a player's frame budget buys — without
    # the whole-frame rounding of the OAM rate. The plain build's later
    # parks of the same update give its per-frame rate too (a cross-check).
    first, per_frame, prev = [], [], None
    for _ in range(120):
        m.advance(1)
        cur = (pword("US_UPD"), pword("US_I"))
        if prev is not None and cur[1] < 2 * SBD_MAX:
            if prev[1] == 2 * SBD_MAX:
                first.append(cur[1] // 2)
            elif prev[0] == cur[0] and cur[1] > prev[1]:
                per_frame.append((cur[1] - prev[1]) // 2)
        prev = cur
    first.sort()
    per_frame.sort()
    out["progress"] = dict(
        first=first, per_frame=per_frame,
        first_median=first[len(first) // 2] if first else None,
        per_frame_median=per_frame[len(per_frame) // 2] if per_frame else None)
    # ---- and at the cap, where every update spans several frames ---------
    out["ref_max"] = ref_check(240)
    if boost:
        vr = MemoryType.SnesVideoRam
        tmap = sym["ES_V_TEXT_MAP"]["start"]

        def hud_row(row):
            cells = m.read_bytes(vr, (tmap + row * 32) * 2, 64)
            return "".join(chr(32 + (cells[2 * c] | (cells[2 * c + 1] & 3)
                                     << 8) % 96) for c in range(32))
        ctl = sym["ES_BST_CTL"]["start"]
        dg = sym["ES_SA1_DIAG"]["start"]
        wr = MemoryType.SnesWorkRam
        out["hud"] = dict(
            row4=hud_row(4), row5=hud_row(5),
            diag=m.read_bytes(wr, dg, 12).hex(),
            skip=int.from_bytes(m.read_bytes(wr, ctl + 12, 2), "little"),
            stop=int.from_bytes(m.read_bytes(wr, ctl + 14, 2), "little"))
    out["hud_ups"] = int.from_bytes(m.read_bytes(
        MemoryType.SnesWorkRam, sym["ES_SBD_HUD"]["start"] + 6, 2), "little")
    m.close()
    print("SFSBD " + json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
