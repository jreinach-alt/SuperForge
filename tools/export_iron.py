from pathlib import Path
import numpy as np
import pickle, sys, csv, hashlib, subprocess, json
from PIL import Image
from shutil import copyfile

root = Path(sys.argv[1])
root.mkdir(exist_ok=True, parents=True)
scores = []
for name, b in [("Foundry", Path("build/foundry")), ("Undertow", Path("build/undertow"))]:
    folder = b / "final"
    source = b / "ironworks_tour.sfc"
    data = pickle.loads((folder / "run.pickle").read_bytes())
    jobs = list(csv.DictReader((folder / "jobs.csv").open()))
    diag = data["rows"][-1]["diag"]
    assert len(jobs) >= 1536 and not any(diag[3:6])
    assert all(
        int(j[k]) == 0
        for j in jobs
        for k in ("error", "dropped", "broken", "busy_writes", "early_writes", "early_go", "rom_past")
    )
    assert set(2 * r["shown"] - r["frame"] for r in data["rows"][70:]) == {-5, -4}
    j = jobs[:1536]
    ms = np.array([int(row["clocks"]) for row in j]) * 15 / 1288000
    print(name, len(jobs), ms.mean(), np.percentile(ms, 95), ms.max(), ms.argmax())
    scores.append(
        dict(
            map=name,
            sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            jobs=len(jobs),
            tour=1536,
            mean_ms=ms.mean(),
            p95_ms=np.percentile(ms, 95),
            max_ms=ms.max(),
            worst_index=int(ms.argmax()),
            fps=diag[10],
            late=diag[3],
            failed=diag[4],
            slow=diag[5],
            **{
                k: max(int(r[k]) for r in j)
                for k in ("submitted", "kept", "peak_active", "error", "dropped")
            },
        )
    )
    copyfile(source, root / f"Ironworks-{name}.sfc")
    copyfile(folder / "jobs.csv", root / f"{name}.csv")
    p = subprocess.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "224x144",
            "-r",
            "30",
            "-i",
            "-",
            "-vf",
            "scale=672:432:flags=neighbor,setsar=1",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-maxrate",
            "1350k",
            "-bufsize",
            "1900k",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(root / f"{name}.mp4"),
        ],
        stdin=subprocess.PIPE,
    )
    lut = np.unpackbits(np.arange(256, dtype=np.uint8)[:, None], axis=1)
    for n in range(1536):
        d = data["shown"][n]
        tiles = (
            np.frombuffer(d["tiles"], np.uint8)
            .reshape(-1, 4, 8, 2)
            .transpose(0, 2, 1, 3)
            .reshape(-1, 8, 8)
        )
        indices = (
            (
                lut[tiles].astype(np.uint16).transpose(0, 1, 3, 2)
                @ np.array([1, 2, 4, 8, 16, 32, 64, 128], dtype=np.uint16)
            )
            .reshape(18, 28, 8, 8)
            .transpose(0, 2, 1, 3)
            .reshape(144, 224)
        )
        v = np.frombuffer(d["cgram"], "<u2").astype(int)
        rgb = (((v[:, None] >> [0, 5, 10]) & 31) * 255 // 31).astype("uint8")
        p.stdin.write(rgb[indices].tobytes())
    p.stdin.close()
    assert p.wait() == 0
(root / "results.json").write_text(json.dumps(scores, indent=2))
