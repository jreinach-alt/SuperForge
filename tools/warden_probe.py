"""Drive Warden in the chip-enabled Mesen core, preserving game state and displayed VRAM.

    python3 tools/warden_probe.py SCENARIO [BUILD]      quick, tour, stand, dodge, cover, close
"""

import csv, sys, json, pickle, subprocess, os
from pathlib import Path

sys.path.insert(0, "vendor")
sys.path.insert(0, "tests")
import sffx_core, sffx_probe

if not sys.argv[1].startswith("{"):
    import numpy as np
if not sys.argv[1].startswith("{"):
    from PIL import Image

SPLIT = {144: (344, 160), 136: (323, 153), 128: (301, 147)}         # sffx_view.asm: SFV_X_TILES, SFV_Z_TILES
fields = "xh manual ex ey ez heading cycle shot bx by bz vx vy vz px py pz hurt hp hits blocks shots whiffs".split()


def picture(d):
    tiles = (
        np.frombuffer(d["tiles"], np.uint8).reshape(-1, 4, 8, 2).transpose(0, 2, 1, 3).reshape(-1, 8, 8)
    )
    ids = (
        np.packbits(np.unpackbits(tiles[:, :, ::-1, None], axis=3).transpose(0, 1, 3, 2), axis=-1)
        .reshape(-1, 28, 8, 8)
        .transpose(0, 2, 1, 3)
        .reshape(-1, 224)
    )
    v = np.frombuffer(d["cgram"], "<u2").astype(int)
    return ((((v[:, None] >> [0, 5, 10]) & 31) * 255 // 31)[ids]).astype("uint8")


def test(which, b=Path("build")):
    lines = int((b / "ward_gen/warden.inc").read_text().split("SFV_PICTURE = ")[1].split()[0])
    dest = b / "warden-tests" / which
    dest.mkdir(exist_ok=True, parents=True)
    takeover = [[8, {}], [8, dict(select=True)]]
    script = dict(
        quick=[[160, {}]],
        tour=[[1040, {}]],
        stand=takeover + [[680, {}]],
        dodge=takeover + [[54, {}], [40, dict(l=True)], [55, {}], [90, dict(r=True)], [120, {}]],
        cover=takeover + [[66, dict(l=True)], [330, {}]],
        close=takeover + [[130, dict(up=True)], [100, dict(right=True)], [150, dict(down=True)]],
    )[which]
    spec = dict(
        rom=str((b / "warden.sfc").resolve()),
        map=str(b / "ward"),
        out=str(dest),
        script=script,
        keep="all", keep_hud=True, split=SPLIT[lines],
    )
    log = dest / "jobs.csv"
    log.write_text("")
    subprocess.run(
        [sys.executable, __file__, json.dumps(spec)],
        env=sffx_core.child_env(SFX_LOG=log.resolve()),
        check=True,
    )
    data = pickle.loads((dest / "run.pickle").read_bytes())
    jobs = list(csv.DictReader(log.open()))
    seq = data["lists"]
    with (dest / "combat.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["frame", "pad"] + fields)
        w.writeheader()
        w.writerows({k: r[k] for k in w.fieldnames} for r in seq)
    print(
        which,
        len(jobs),
        {k: seq[-1][k] for k in fields[-6:]},
        "max",
        [
            (k, max(int(r[k]) for r in jobs))
            for k in ("submitted", "kept", "peak_active", "dropped", "error", "clocks")
        ],
    )
    print(
        "changes",
        [
            (i, r["hits"], r["blocks"], r["whiffs"])
            for i, r in enumerate(seq)
            if i and any(seq[i - 1][k] != r[k] for k in fields[-4:])
        ][:18],
    )
    frames = list(data["shown"].values())
    thumb = np.vstack(
        [
            np.hstack([picture(frames[int(len(frames) * (4 * i + j) / 16)]) for j in range(4)])
            for i in range(4)
        ]
    )
    Image.fromarray(thumb).save(dest / "proof.png")
    assert not any(data["rows"][-1]["diag"][3:6])
    assert len(set(2 * r["shown"] - r["frame"] for r in data["rows"][70:])) == 2     # 30 a second, no slip
    assert all(
        int(r[k]) == 0
        for r in jobs
        for k in ("dropped", "error", "broken", "rom_past", "early_writes", "early_go", "busy_writes")
    )

    last = seq[-1]
    assert len(jobs) == data["rows"][-1]["done"]
    if which == "tour":
        assert last["shots"] == 8 and 0 < last["hits"] < last["shots"]
    if which == "stand":
        assert last["hits"] == last["shots"] == 5 and min(r["hp"] for r in seq) == 0
    if which in ("cover", "dodge"):
        assert last["hits"] == 0 and last["shots"] >= 3
    if which == "cover":
        assert last["blocks"] == last["shots"]
        assert any(
            r["blocks"] > prev["blocks"] and r["shot"] == 0 and prev["shot"] > 17
            for prev, r in zip(seq, seq[1:])
        )


if __name__ == "__main__":
    if sys.argv[1].startswith("{"):
        sffx_probe.FLY += tuple(fields)
        sffx_probe.main()
    else:
        test(sys.argv[1], *map(Path, sys.argv[2:]))
