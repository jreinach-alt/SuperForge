"""iwf_solid.py - are the weapons and the things to pick up closed from every side they can be seen from?

A picture of a model with ALL its faces, those that look away too: where the nearest one looks away, or where
the chip's near plane has cut the nearest away and one that looks away is behind it, a player sees into a hole.
    python3 tests/iwf_solid.py [SHEET.png]        every pose, and the worst place of each
"""
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "vendor")]
import iwf_art as art  # noqa: E402

W, H, FOCAL, NEAR = 224, 144, 140, 8.0                      # gen_iwf.py: dl.projection
FINE = 2                                                    # samples a pixel along each axis


def faces(name, pose):
    """[(corners, texture, texel corners, light)], in the model's own units."""
    return [(np.array([v[:3] for v in c], float), t, np.array([v[3:5] for v in c], float), c[0][5]) for t, c in art.MODELS[name][pose]]


def look(fs, at, scale, near=NEAR, colours=False, turn=None):
    """-> (hole mask, covered mask[, colours]). at: where the model stands, in units before the eye."""
    w, h = W * FINE, H * FINE
    gx, gy = (np.arange(w) + .5) / FINE - W / 2, H / 2 - (np.arange(h) + .5) / FINE
    zi, near_by, seen = np.zeros((h, w)), np.zeros((2, h, w)), np.zeros((h, w, 3))      # near_by: the nearest that looks here, that looks away
    for p, tex, uv, light in fs:
        q = (p if turn is None else p @ turn.T) * scale + at
        for i in range(1, len(q) - 1):
            a, b, c = q[0], q[i], q[i + 1]
            n = np.cross(b - a, c - a)
            d = n @ a
            if abs(d) < 1e-9:
                continue
            # the ray (gx, gy, FOCAL) meets the plane at 1/z = n . ray / (d * FOCAL); inside: by edges
            m = np.array((np.cross(b, c), np.cross(c, a), np.cross(a, b)))
            det = a @ m[0]
            if abs(det) < 1e-9:
                continue
            pts = q[[0, i, i + 1]]
            if (pts[:, 2] > .5).all():
                sx, sy = pts[:, 0] / pts[:, 2] * FOCAL, pts[:, 1] / pts[:, 2] * FOCAL
                x0, x1 = np.searchsorted(gx, (sx.min(), sx.max()))
                y0, y1 = np.searchsorted(-gy, (-sy.max(), -sy.min()))
            else:
                x0, x1, y0, y1 = 0, w, 0, h
            if x0 >= x1 or y0 >= y1:
                continue
            X, Y = np.meshgrid(gx[x0:x1], gy[y0:y1])
            k = [(v[0] * X + v[1] * Y + v[2] * FOCAL) / det for v in m]
            inv = sum(k) / FOCAL                            # 1 / z (k: weights over the ray's length)
            inside = (k[0] >= -1e-9) & (k[1] >= -1e-9) & (k[2] >= -1e-9) & (inv > 0) & (inv <= 1 / near)
            new = inside & (inv > zi[y0:y1, x0:x1])
            zi[y0:y1, x0:x1][new] = inv[new]
            side = near_by[int(d > 0), y0:y1, x0:x1]        # corners run so that a face that looks here has n . p < 0
            side[inside] = np.maximum(side, inv)[inside]
            if colours and new.any():
                s = sum(k) + 1e-12
                t = sum(k[j][..., None] / s[..., None] * uv[r] for j, r in enumerate((0, i, i + 1)))[new]
                T = art.TEXTURES[tex][0] if isinstance(art.TEXTURES[tex], tuple) else art.TEXTURES[tex]
                px = T[np.clip(t[:, 1].astype(int), 0, T.shape[0] - 1), np.clip(t[:, 0].astype(int), 0, T.shape[1] - 1)] * light / 200
                seen[y0:y1, x0:x1][new] = (255, 0, 255) if d > 0 else np.clip(px, 0, 255)
    return (near_by[1] > near_by[0] * 1.002, zi > 0) + ((seen,) if colours else ())     # (closer than that: one edge of both)


def table(name):
    src = (ROOT / "game/ironworks/draw.asm").read_text()
    return [int(v) for v in re.search(rf"^{name}:\s+\.(?:word|byte) ([\d, ]+)", src, re.M)[1].split(",")]


def moves(gun):
    """Every (pose, right, up, ahead in units) the game can put the weapon at: tables of draw.asm, the sway around them."""
    import gen_iwf
    k = getattr(gen_iwf, "SWAY", 1)                         # what the tables are worth beside the first ones
    kick, dips = table("kick_t" if gun == "tacker" else "kick_b"), table("dips")
    shown = table("pose_t" if gun == "tacker" else "pose_b")
    names = ("idle", "fire0", "fire1", "idle", "idle", "idle") if gun == "tacker" else ("idle", "fire0", "fire1", "load0", "load1", "load2")
    out = set()
    for step, pose in enumerate(shown):
        back = kick[step] if step < len(kick) else 0
        for dip in (dips if step >= 25 or gun == "tacker" else (0,)):
            for x in (-128 * k, 0, 128 * k):
                for y in (-256 * k, 0):
                    out.add((names[pose], x / 256, (y + back // 2 - dip) / 256, -back / 256))
    return sorted(out)


def rot(ax, ay):
    return art.rot((0, 1, 0), ay) @ art.rot((1, 0, 0), ax)


def survey(gun, margin=(0, 12), near=NEAR):
    """{pose: (holes at worst, where, how many views)}: every place, and there turned by the margin each way about its middle."""
    import gen_iwf
    scale, worst = 1 / gen_iwf.GUN_SCALE, {}
    for pose, x, y, z in moves(gun):
        fs = faces(gun, pose)
        mid = np.mean([p.mean(0) for p, *_ in fs], 0)
        for m in margin:
            for ax, ay in ((0, 0),) if not m else ((m, 0), (-m, 0), (0, m), (0, -m)):
                R = rot(ax, ay)
                at = np.array((x, y, z)) + (mid - R @ mid) * scale
                hole, _ = look(fs, at, scale, near, turn=R)
                n = int(hole.sum()) // FINE ** 2
                was = worst.get(pose, (-1, None, 0))
                worst[pose] = (n, (round(x, 2), round(y, 2), round(z, 2), ax, ay), was[2] + 1) if n > was[0] else (*was[:2], was[2] + 1)
    return worst


def nearest(gun):
    """How near its nearest corner ever comes to the eye: at 8 units the chip would cut it off."""
    import gen_iwf
    return min(p[:, 2].min() / gen_iwf.GUN_SCALE + z for pose, _x, _y, z in moves(gun) for p, *_ in faces(gun, pose))


THINGS = ("health", "health_big", "tacks", "charges", "key", "breaker_item")


def things():
    """A thing on the floor, from all round and from the heights an eye can have over it (and a little under)."""
    worst = {}
    for name in THINGS:
        fs = [(p / 4, t, uv, l) for p, t, uv, l in faces(name, "idle")]
        for yaw in range(0, 360, 15):
            for high in (-4, 10, 40, 58, 106):
                a, e = np.radians(yaw), np.arctan2(high, 70)
                R = art.rot((1, 0, 0), -np.degrees(e)) @ art.rot((0, 1, 0), np.degrees(a))
                mid = np.array((0, 10, 0))
                hole, _ = look(fs, np.array((0, 0, 60)) - R @ mid, 1, turn=R)
                worst[name] = max(worst.get(name, (0,)), (int(hole.sum()) // FINE ** 2, yaw, high))
    return worst


def main():
    for gun in ("tacker", "breaker"):
        print(gun, "nearest corner", round(nearest(gun), 2), "units;", "holes, where, views:", survey(gun), flush=True)
    print("things: holes, turned, seen from this high:", things())
    if len(sys.argv) > 1:
        import gen_iwf
        from PIL import Image
        rows = []
        for gun, poses in (("tacker", ("idle", "fire0", "fire1")), ("breaker", ("idle", "fire0", "fire1", "load0", "load1", "load2"))):
            for pose in poses:
                pics = []
                for ax, ay, z in ((0, 0, 0), (0, 0, -600 / 256 if gun == "breaker" else -230 / 256), (12, 0, 0), (-12, 0, 0), (0, 12, 0), (0, -12, 0), (0, 40, 0), (0, 150, 0)):
                    fs = faces(gun, pose)
                    mid, R, s = np.mean([p.mean(0) for p, *_ in fs], 0), rot(ax, ay), 1 / gen_iwf.GUN_SCALE
                    z *= getattr(gen_iwf, "SWAY", 1)
                    hole, cov, pic = look(fs, np.array((0, 0, z)) + (mid - R @ mid) * s, s, colours=True, turn=R)
                    pic[~cov] = (40, 60, 90)
                    pics.append(pic[60:, 180:])
                rows.append(np.concatenate(pics, 1))
        Image.fromarray(np.concatenate(rows).astype(np.uint8)).save(sys.argv[1])


if __name__ == "__main__":
    main()
