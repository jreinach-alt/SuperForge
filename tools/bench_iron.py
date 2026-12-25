import sys, json, subprocess, csv, pickle, statistics
from pathlib import Path

sys.path.insert(0, "vendor")
import sffx_core
from PIL import Image
import numpy as np

b = Path(sys.argv[1])
folder = b / sys.argv[2]
folder.mkdir(exist_ok=True)
manual = sys.argv[2] == "pad"
script = (
    [[3120, {}]]
    if not manual
    else [
        [20, {}],
        [18, dict(select=True)],
        [320, dict(up=True)],
        [110, dict(r=True)],
        [64, dict(right=True)],
        [140, dict(down=True)],
        [65, dict(y=True, x=True)],
        [80, dict(a=True, b=True)],
    ]
)
spec = dict(
    rom=str((b / "ironworks_tour.sfc").resolve()),
    map=str(b / "iron"),
    out=str(folder),
    script=script,
    keep="all",
)
log = folder / "jobs.csv"
subprocess.run(
    [sys.executable, "tests/sffx_probe.py", json.dumps(spec)],
    env=sffx_core.child_env(SFX_LOG=log.resolve()),
    check=True,
)
data = pickle.loads((folder / "run.pickle").read_bytes())
jobs = list(csv.DictReader(log.open()))
for key in ("kept", "peak_active", "submitted", "dropped", "error", "clocks"):
    a = [int(r[key]) for r in jobs]
    print(key, min(a), max(a), statistics.mean(a), a.index(max(a)))
print("diag", data["rows"][-1]["diag"], "shown", len(data["shown"]))
print("pace", sorted(set(2 * r["shown"] - r["frame"] for r in data["rows"][70:])))


def picture(d):
    a = np.frombuffer(d["tiles"], np.uint8).reshape(-1, 4, 8, 2).transpose(0, 2, 1, 3).reshape(-1, 8, 8)
    ids = (((a[:, :, :, None] >> np.arange(7, -1, -1)) & 1) << np.arange(8)[None, None, :, None]).sum(2)
    v = np.frombuffer(d["cgram"], "<u2").astype(int)
    rgb = (v[:, None] >> [0, 5, 10]) & 31
    return Image.fromarray(
        (rgb[ids.reshape(18, 28, 8, 8).transpose(0, 2, 1, 3).reshape(144, 224)] * 255 // 31).astype(
            "uint8"
        )
    )


thumb = Image.new("RGB", (896, 576))
for j in range(16):
    n = int(j * len(data["shown"]) / 16)
    thumb.paste(picture(data["shown"][n]), (224 * (j % 4), 144 * (j // 4)))
thumb.save(folder / "proof.png")


assert len(jobs) >= (400 if manual else 1536)
assert all(
    int(r[k]) == 0
    for r in jobs
    for k in ("dropped", "error", "broken", "rom_past", "early_writes", "early_go", "busy_writes")
)
assert not any(data["rows"][-1]["diag"][3:6])
assert set(2 * r["shown"] - r["frame"] for r in data["rows"][70:]) == {-5, -4}
if manual:
    assert any(r["pad"] & (1 << 13) for r in data["lists"])
    assert any(r["vfwd"] for r in data["lists"])
