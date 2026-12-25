"""film.py - game/alpenglow/film.toml, read: the plane's flight, and the camera that follows it.

A picture is two frames of the console, 60.0988 a second: the song goes by seconds, and so they keep
step (a 50 Hz console shows fewer pictures of the same film).

THE PATH IS THE PLANE'S. Its place is the integral of its speed along its course, and everything else
about it follows from that: the bank is the one its turn needs at its speed (tan = v w / g), and the three
come one after the other, as they do in the air: it banks, the nose comes round, the path bends.

THE CAMERA COMES AFTER. It stands behind the plane on a line that swings round later than the plane has
turned, and it looks round later still: in a turn one first sees the plane go, then the land swing. It
leans a little into the turn, last of all. The ground is painted along the plane's path (ground.py)."""
from __future__ import annotations

import tomllib
from pathlib import Path

import numpy as np

TOML = Path(__file__).resolve().parents[2] / "game/alpenglow/film.toml"
FPS = 60.0988 / 2
PX = 2.4                                # px a metre
G = 9.81 * PX
BACK = 180 * (135 + 180 * 135 / 780) / 256      # scene_ref.EYE_BACK: the eye is so far behind the camera's point, at height 256


def track(keys, bars):
    """[[bar, value], ...] at the given bars, eased between the keys."""
    b, v = (np.array(q, float) for q in zip(*keys))
    assert (np.diff(b) > 0).all(), "a track's keys have to follow each other"
    i = np.clip(np.searchsorted(b, bars, "right") - 1, 0, len(b) - 2)
    f = np.clip((bars - b[i]) / (b[i + 1] - b[i]), 0, 1)
    return v[i] + (v[i + 1] - v[i]) * f * f * (3 - 2 * f)


def late(v, seconds):
    """v, followed softly: twice through a lag, half the time each."""
    k = 1 - np.exp(-2 / (seconds * FPS))
    for _ in range(2):
        out, s = np.empty(len(v)), v[0]
        for i, q in enumerate(v):
            s += (q - s) * k
            out[i] = s
        v = out
    return v


class Film:
    def __init__(self, path=TOML):
        d = tomllib.loads(Path(path).read_text())
        self.bar = d["bar"]
        self.names = [s["name"] for s in d["scene"]]
        self.starts = np.cumsum([0] + [s["bars"] for s in d["scene"]])          # bars
        n = int(self.starts[-1] * self.bar * FPS)
        self.n, self.at = n, np.arange(n) / FPS / self.bar                      # pictures; the bar each is in
        cam, pl, h = d["camera"], d["plane"], d["light"]["house"]
        on = lambda t, sec=0.0: track(t, self.at + sec / self.bar)      # noqa: E731
        self.layers, self.effects = d["sound"]["layers"], d["sound"]["effects"]
        self.north = cam["north"]
        # ---- the plane
        self.course, self.speed, self.over = on(pl["course"]), on(pl["speed"]), on(pl["over"])
        a, v = np.radians(self.course), self.speed / FPS
        x, y = np.cumsum(v * np.sin(a)), np.cumsum(-v * np.cos(a))              # east, south
        self.s = np.cumsum(v)                                                   # px of way behind it
        rate = np.gradient(on(pl["course"], pl["bank_leads"])) * FPS            # degrees a second, a little ahead
        self.turn_bank = np.degrees(np.arctan(np.radians(rate) * self.speed / G))
        shake = on(pl["tremble"]) * np.where(np.arange(n) % 5 < 2, 1, -.4)
        self.bank = self.turn_bank + on(pl["rock"]) + np.where(np.arange(n) % 7 < 3, .8, -.5) * on(pl["tremble"])
        self.blade = np.floor(np.cumsum(on(pl["spin"]))).astype(int) & 3
        self.yaw = on(pl["course"], pl["nose_leads"])
        self.climb = np.gradient(self.over) * FPS / np.maximum(self.speed, 8)   # px up a px ahead
        self.pitch = np.degrees(np.arctan(self.climb)) + on(pl["pitch"]) + shake
        # ---- the camera
        self.alt, self.nose, self.bars = on(cam["height"]), on(cam["nose"]), np.round(on(cam["bars"])).astype(int)
        self.taped, self.fire, self.moon = tuple(d["valley"]["recorded"]), on(d["valley"]["fire"]), on(d["light"]["moon"]["line"])
        stand, look = late(self.course, cam["stands_late"]) + on(cam["orbit"]), late(self.course, cam["looks_late"]) + on(cam["orbit"]) + on(cam["pan"])
        self.heading = look                                                     # degrees clockwise from the map's north
        most = on(cam["lean_most"])
        self.lean = most * np.tanh(late(self.turn_bank, cam["leans_late"]) * cam["lean"] / most)       # degrees, + = into a right turn
        back, gap = BACK * self.alt / 256, on(cam["gap"])
        ex, ey = x - (back + gap) * np.sin(np.radians(stand)), y + (back + gap) * np.cos(np.radians(stand))
        cx, cy = ex + back * np.sin(np.radians(look)), ey - back * np.cos(np.radians(look))
        # ----
        self.hour = track(d["light"]["hour"], self.at)
        self.strip_on, self.home_on, self.answer, self.late_light, self.good = (d["light"]["strip"][k] for k in ("on", "home", "answer", "last", "good"))
        self.lit, self.meets, self.gone = h["lit"], h["meets"], h["gone"]
        self.path_reach, self.path_strength = d["light"]["path"]["reach"], d["light"]["path"]["strength"]
        self.path_narrow = d["light"]["path"]["narrow"]
        self.haze = np.stack([track([[b, c[i]] for b, c in d["light"]["haze"]], self.at) for i in range(3)], 1)
        m = 640                                                                 # what can be seen past the way's ends
        self.x0, self.y0 = (q[0] - np.ceil((q[0] - min(q.min(), c.min()) + m) / 8) * 8 for q, c in ((x, cx), (y, cy)))      # (it stands on a tile's corner)
        self.px, self.py, self.x, self.y = x - self.x0, y - self.y0, cx - self.x0, cy - self.y0
        self.w, self.h = (int(np.ceil((q.max() + m) / 64)) * 64 for q in (np.maximum(self.px, self.x), np.maximum(self.py, self.y)))
        self.scene = np.clip(np.searchsorted(self.starts, self.at, "right") - 1, 0, len(self.names) - 1)

    def picture(self, bar):
        """The picture that is on when that bar begins."""
        return round(bar * self.bar * FPS)

    def where(self, bar):
        """px of the plane's way at that bar."""
        return float(np.interp(bar, self.at, self.s))

    def seen(self, p):
        """The plane from the camera's point: px to the right, ahead (world px)."""
        a, dx, dy = np.radians(self.heading[p]), self.px[p] - self.x[p], self.py[p] - self.y[p]
        return dx * np.cos(a) + dy * np.sin(a), dx * np.sin(a) - dy * np.cos(a)

    def honest(self):
        """Every picture in the air: slip (nose against path), and bank against the one the turn needs, degrees."""
        vx, vy = np.gradient(self.px), np.gradient(self.py)
        path = np.degrees(np.unwrap(np.arctan2(vx, -vy)))
        need = np.degrees(np.arctan(np.radians(np.gradient(path) * FPS) * np.hypot(vx, vy) * FPS / G))
        air = (self.over > 2) & (self.speed > 20)
        return ((self.yaw - path + 180) % 360 - 180)[air], (self.turn_bank - need)[air], need[air]


if __name__ == "__main__":
    f = Film()
    print(f.n, "pictures,", round(f.n / FPS, 1), "s,", round(f.s[-1]), "px of way in a world of", f.w, "x", f.h)
    print("largest turn of the view a picture", np.abs(np.diff(f.heading)).max().round(3), "degrees; largest lean", np.abs(f.lean).max().round(2))
    print({n: round(f.where(b)) for n, b in zip(f.names, f.starts)})
    s, b, need = f.honest()
    print(f"slip: at most {np.abs(s).max():.1f}, rms {np.sqrt((s * s).mean()):.2f}; bank against its turn: at most {np.abs(b).max():.1f}, rms {np.sqrt((b * b).mean()):.2f}; steepest bank {np.abs(need).max():.0f}")
