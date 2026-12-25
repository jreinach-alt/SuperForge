import sys, struct, pickle, json, subprocess
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, "vendor")
import sffx_core


def decode(d):
    tiles = (
        np.frombuffer(d["tiles"], np.uint8).reshape(-1, 4, 8, 2).transpose(0, 2, 1, 3).reshape(-1, 8, 8)
    )
    ids = (
        np.packbits(np.unpackbits(tiles[:, :, ::-1, None], axis=3).transpose(0, 1, 3, 2), axis=-1)
        .reshape(18, 28, 8, 8)
        .transpose(0, 2, 1, 3)
        .reshape(144, 224)
    )
    v = np.frombuffer(d["cgram"], "<u2").astype(int)
    return ((((v[:, None] >> [0, 5, 10]) & 31) * 255 // 31)[ids]).astype("int16")


for arg in sys.argv[1:]:
    b = Path(arg)
    route = (b / "iron_gen/route.bin").read_bytes()
    rom = (b / "ironworks_tour.sfc").read_bytes()
    assert rom.count(route) == 1
    tests = bytearray()
    for n in range(48, 1536, 96):
        key = list(struct.unpack_from("<IIHHh", route, 14 * n))
        axis = 0 if key[0] % (512 * 256) == 0 else 1
        for shift in (-1, 0):
            pose = key.copy()
            pose[axis] += shift
            tests.extend(struct.pack("<IIHHh", *pose))
    dest = b / "seam"
    dest.mkdir(exist_ok=True)
    test = dest / "test.sfc"
    test.write_bytes(rom.replace(route, tests + route[len(tests) :]))
    subprocess.run(
        [sys.executable, "tools/fix_checksum.py", str(test)], check=True, stdout=subprocess.DEVNULL
    )
    spec = dict(
        rom=str(test.resolve()), map=str(b / "iron"), out=str(dest), script=[[76, {}]], keep="all"
    )
    subprocess.run(
        [sys.executable, "tests/sffx_probe.py", json.dumps(spec)],
        env=sffx_core.child_env(),
        check=True,
        stdout=subprocess.DEVNULL,
    )
    d = pickle.loads((dest / "run.pickle").read_bytes())["shown"]
    frames = np.stack([decode(d[i]) for i in range(32)])
    diff = np.abs(frames[::2] - frames[1::2])
    changed = (diff.max(axis=3) >= 32).sum(axis=(1, 2))
    print(arg, changed.tolist(), changed.sum(), diff.mean())
    Image.fromarray(
        np.vstack([np.hstack(frames[i : i + 2]) for i in (0, 2, 8, 14)]).astype("uint8")
    ).save(dest / "side.png")
