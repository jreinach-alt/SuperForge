#!/usr/bin/env python3
"""way.py - the ground of the whole film as a stream: one Mode 7 map of 128 x 128 cells and
256 tiles that always holds what the next picture shows.     way.py OUT.npz [FROM_BAR]

Every picture of the film is known, so nothing is decided on the console. Here: which cells
each picture shows; at most TILES tiles at any moment (the least visible differences go
first); a slot for each tile and an entry for each colour for as long as they are needed; and
the packets, one a picture, that write a cell after the one it replaces has left the view and
before it comes into view itself.

A packet: a byte, how many chunks; each chunk VMAIN, B-bus address, VRAM word address, bytes,
then the bytes. $FF: the stream goes on at the next bank's beginning."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

import color as C
import film
import ground as G
import pano_way as PW
import scene_ref as S

TILES, COLOURS = 252, 64
LEAD = 30                               # pictures a tile may be there before it is seen
AHEAD = 45                              # ... and a cell
BUDGET, HEAD, STEADY = 525, 34, 230     # bytes a packet; what a chunk costs beside its bytes, as bytes; aimed at
CHUNKS = 9
PALETTE = 260                           # ... and less where the hour's palettes go up in the same VBlanks: from every 40th picture on
BANK = 32768
STEP = 40                               # pictures a step of the palettes
FIRST, LAST = S.SEAM + 2, 201           # screen lines that show floor (its first two are the haze's)
EYE_D = S.EYE_BACK                      # the eye is so far behind the camera's point


def corners(f, p):
    """The world points round what picture p shows of the floor, in order: along its leaning edge, then its last line."""
    lean, nose = np.tan(np.radians(f.lean[p])), round(f.nose[p])
    out = []
    for x, y in [(x, FIRST - 1 - x * lean) for x in np.linspace(-130, 130, 9)] + [(130, LAST + 1 - nose), (-130, LAST + 1 - nose)]:
        out.append(on_floor(f, p, x, max(y, S.EYE_LINE + 2 * abs(lean) * 130 if x * lean > 0 else 0)))     # (nearer the horizon than that a line comes back)
    return hull(out)


def on_floor(f, p, x, y):
    """The world point that picture p shows x px to the right of its middle, on line y (the nose taken off)."""
    a, k, lean = np.radians(f.heading[p]), f.alt[p] / 256, np.tan(np.radians(f.lean[p]))
    d = S.CAM_H * S.FOCAL / (y - S.EYE_LINE)                                    # from the eye, camera px
    r, w = x * d / S.FOCAL * k, (d * (1 - x * lean / (y - S.EYE_LINE)) - EYE_D) * k
    return f.x[p] + w * np.sin(a) + r * np.cos(a), f.y[p] - w * np.cos(a) + r * np.sin(a)


def hull(points):
    """The convex outline of points, going round. A corner within 1/200 px of the line between its neighbours is left
    out: `seen` asks each edge for a side, and an edge between two points in almost one place has none. (But only of
    the finished outline: on the way there, a point that seems to lie on a line may be its far end.)"""
    q = sorted({(round(float(x), 3), round(float(y), 3)) for x, y in points})
    turn = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])      # noqa: E731

    def side(q):
        keep = []
        for v in q:
            while len(keep) > 1 and turn(keep[-2], keep[-1], v) <= 0:
                keep.pop()
            keep.append(v)
        return keep[:-1]
    q = side(q) + side(q[::-1])
    while len(q) > 3:
        off = [turn(q[i - 1], v, w) / np.hypot(w[0] - q[i - 1][0], w[1] - q[i - 1][1]) for i, (v, w) in enumerate(zip(q, q[1:] + q[:1]))]
        if min(off) > .005:
            break
        del q[int(np.argmin(off))]
    return np.array(q)


def seen(q, W, H, margin=6.0):
    """The cells a convex quadrangle touches: rows, columns."""
    x0, y0 = np.maximum(np.floor(q.min(0) / 8).astype(int) - 1, 0)
    x1, y1 = np.minimum(np.ceil(q.max(0) / 8).astype(int) + 1, (W, H))
    yy, xx = np.mgrid[y0:y1, x0:x1]
    px, py = xx * 8 + 4.0, yy * 8 + 4.0
    ok, area = np.ones(yy.shape, bool), 0
    for (ax, ay), (bx, by) in zip(q, np.roll(q, -1, 0)):
        area += ax * by - bx * ay
    for (ax, ay), (bx, by) in zip(q, np.roll(q, -1, 0)):
        ok &= ((bx - ax) * (py - ay) - (by - ay) * (px - ax)) * np.sign(area) >= -margin * np.hypot(bx - ax, by - ay)
    return yy[ok], xx[ok]


def spans(f, W, H, p0, p1):
    """When each cell is in view: (cell, from, to), gaps of half a second joined."""
    a, b, out = np.full(H * W, -1, np.int32), np.full(H * W, -99, np.int32), []
    for p in range(p0, p1):
        y, x = seen(corners(f, p), W, H)
        c = y * W + x
        new = c[(b[c] < p - 60) & (a[c] >= 0)]
        out.append(np.stack([new, a[new], b[new]], 1))
        a[c[(b[c] < p - 60)]] = p
        b[c] = p
    k = np.nonzero(a >= 0)[0]
    out.append(np.stack([k, a[k], b[k]], 1))
    return np.concatenate(out)


def active(first, last, n):
    d = np.zeros(n + 2, int)
    np.add.at(d, np.maximum(first, 0), 1)
    np.add.at(d, last + 1, -1)
    return np.cumsum(d)[:n]


def tile_spans(T, sp, n):
    """(tile, from, to): while some visible cell uses it; gaps shorter than a second joined, LEAD before."""
    t = T[sp[:, 0]]
    o = np.lexsort((sp[:, 1], t))
    out, cur = [], None
    for q, a, b in zip(t[o], sp[o, 1], sp[o, 2]):
        if cur and cur[0] == q and a <= cur[2] + LEAD + 30:
            cur[2] = max(cur[2], b)
        else:
            cur = [q, a, b]
            out.append(cur)
    out = np.array(out)
    out[:, 1] -= LEAD
    return out


def reduce(T, tiles, sp, f, p0, p1, stride=12):
    """Through the film once: where more than TILES are needed, the tiles whose loss is seen least
    give way to their likest neighbour, in the cells that are seen about then."""
    T, moves = T.copy(), 0
    of = sp[:, 0]
    for p in range(p0, p1, stride):
        near = np.nonzero((sp[:, 1] - LEAD - stride <= p) & (sp[:, 2] + stride >= p))[0]
        size = np.where((sp[near, 1] <= p) & (sp[near, 2] >= p), 1.0, .5)
        while True:
            act, inv = np.unique(T[of[near]], return_inverse=True)
            if len(act) <= TILES - 4:
                break
            count = np.bincount(inv.ravel(), weights=size)
            lab = (C.to_lab(G.colours(float(f.hour[p]))) * [1.0, 1.3, 1.3]).astype(np.float32)
            v = lab[tiles[act]].reshape(len(act), -1)
            m = v.reshape(-1, 4, 2, 4, 2, 3).mean((2, 4)).reshape(len(act), -1)      # its look from afar counts too
            d = lambda q: np.maximum((q * q).sum(1)[:, None] + (q * q).sum(1)[None] - 2 * q @ q.T, 0)      # noqa: E731
            cost = (d(v) / 64 + 3 * d(m) / 16) * count[:, None]
            np.fill_diagonal(cost, np.inf)
            over, to, kept = min(len(act) - TILES + 4, max(4, len(act) // 12)), np.arange(len(act)), set()
            for i in np.argsort(cost.min(1)):
                if over == 0:
                    break
                k = int(cost[i].argmin())
                if i in kept or to[k] != k:
                    continue
                to[i] = k
                kept.add(k)
                over -= 1
            new = act[to[inv.ravel()]]
            moves += int((new != T[of[near]]).sum())
            T[of[near]] = new
    return T, moves


def slots(ts, count):
    """Interval colouring -> a slot for each span."""
    free, busy, out = list(range(count))[::-1], [], np.zeros(len(ts), int)
    for i in np.argsort(ts[:, 1], kind="stable"):
        for q in [q for q in busy if q[0] < ts[i, 1]]:
            busy.remove(q)
            free.insert(0, q[1])
        out[i] = free.pop()
        busy.append((ts[i, 2], out[i]))
    return out


class Way:
    """The ground of pictures p0 to p1 - 1."""
    def __init__(self, f, g, p0, p1, say=print):
        self.f, self.g = f, g
        W, H = self.W, self.H = g.W, g.H
        self.p0, self.p1 = p0, p1
        cells = g.m.reshape(H, 8, W, 8).swapaxes(1, 2).reshape(-1, 64)
        sp = spans(f, W, H, p0, p1)
        ring = lambda c: (c // W & 127) * 128 + (c % W & 127)      # noqa: E731
        # ---- two cells that want one place at a time: the later one waits (seen: none, or far corners)
        o = np.lexsort((sp[:, 1], ring(sp[:, 0])))
        sp = sp[o]
        r = ring(sp[:, 0])
        clash = np.nonzero((r[1:] == r[:-1]) & (sp[1:, 1] <= sp[:-1, 2] + 1))[0]
        say(f"{len(sp)} times a cell comes into view; {len(clash)} times its place is still seen elsewhere")
        prev = np.full(len(sp), p0 - 1000)
        prev[1:][r[1:] == r[:-1]] = sp[:-1, 2][r[1:] == r[:-1]]
        used, inv = np.unique(cells[sp[:, 0]], axis=0, return_inverse=True)
        T = np.zeros(H * W, int)
        T[sp[:, 0]] = inv.ravel()
        ts = tile_spans(T, sp, p1)
        say(f"{len(used)} different tiles on the way; most wanted at once {active(ts[:, 1], ts[:, 2], p1).max()}")
        before = T.copy()
        T, moves = reduce(T, used, sp, f, p0, p1)
        ts = tile_spans(T, sp, p1)
        need = active(ts[:, 1], ts[:, 2], p1)
        say(f"{moves} of {len(np.unique(sp[:, 0]))} cells show a likeness of theirs; {len(np.unique(T[sp[:, 0]]))} tiles stay, at most {need.max()} at once, {len(ts)} loads")
        self.changed = before != T
        self.T, self.used = T, used
        sl = slots(ts, 256)
        # ---- colours: an entry for as long as a loaded tile has the ink; a step of the palettes early
        ink = []
        for t, a, b in ts:
            ink += [(k, a - STEP - 12, b) for k in np.unique(used[t])]
        ink = np.array(ink)
        o = np.lexsort((ink[:, 1], ink[:, 0]))
        out = []
        for k, a, b in ink[o]:
            if out and out[-1][0] == k and a <= out[-1][2] + 200:
                out[-1][2] = max(out[-1][2], b)
            else:
                out.append([k, a, b])
        ink = np.array(out)
        most = active(np.maximum(ink[:, 1], p0), ink[:, 2], p1)[p0:].max()
        say(f"{len(np.unique(ink[:, 0]))} colours by the hour, at most {most} at once")
        entry = slots(ink, COLOURS)
        assert entry.max() < COLOURS, entry.max()
        self.ink, self.entry = ink, entry
        # ---- what has to go up, by when: tiles (their data in the entries of that moment), cells
        of = {}
        for (k, a, b), e in zip(ink, entry):
            of.setdefault(k, []).append((a, b, e))
        base = 32
        jobs_t = []
        for (t, a, b), s in zip(ts, sl):
            lut = np.zeros(len(G.INK), np.uint8)
            for k in np.unique(used[t]):
                lut[k] = base + next(e for x, y, e in of[k] if x <= a and y >= b)
            jobs_t.append((a, a + LEAD - 1, s, lut[used[t]].astype(np.uint8).tobytes(), b))
        slot_at = {}
        for (t, a, b), s in zip(ts, sl):
            slot_at.setdefault(t, []).append((a, b, s))
        name = np.array([next(s for a, b, s in slot_at[T[c]] if a <= x and b >= y) for c, x, y in sp])
        self.sp, self.ring, self.name, self.prev, self.cells = sp, ring(sp[:, 0]), name, prev, cells
        self.lab_err = None
        # ---- the start: all that is in view then, and all that comes soon into places nobody uses
        self.map0, self.tiles0 = np.zeros(16384, np.uint8), np.zeros((256, 64), np.uint8)
        now = p0 + AHEAD
        first = {}
        for i in np.nonzero(sp[:, 1] <= now)[0]:
            if self.ring[i] not in first:
                first[self.ring[i]] = i
                self.map0[self.ring[i]] = name[i]
        left_c = [i for i in range(len(sp)) if first.get(self.ring[i]) != i]
        left_t, done = [], set()
        for j in sorted(jobs_t):
            if j[0] <= p0 + 6 and j[2] not in done:
                done.add(j[2])
                self.tiles0[j[2]] = np.frombuffer(j[3], np.uint8)
            else:
                left_t.append(j)
        # a slot's old tile has to have left the view
        ends = {}
        for j in sorted(jobs_t):
            ends.setdefault(j[2], []).append((j[0], j[4]))
        self.left = left_t, left_c, ends


class Whole:
    """Both grounds, before and behind the recorded valley, and the panorama of the whole film: one stream."""
    def __init__(self, say=print):
        f = self.f = film.Film()
        g = G.Ground(f)
        g.paint()
        self.a, self.b = (f.picture(q) for q in f.taped)
        self.ways = [Way(f, g, 0, self.a, say), Way(f, g, self.b, f.n, say)]
        self.pano, self.pano_jobs = PW.plan(f, 0, slots, say)
        self.pack(say)

    def pack(self, say):
        n, p0 = self.f.n, 0
        W = self.ways
        # cells of both under one numbering; nothing of the second before its first picture
        sp, prev = np.concatenate([w.sp for w in W]), np.concatenate([w.prev for w in W])
        ring, name = np.concatenate([w.ring for w in W]), np.concatenate([w.name for w in W])
        tiles, cells, at = [], [], 0
        for w in W:
            t, c, ends = w.left
            tiles += [(max([b + 1 for a, b in ends[s] if b < lo] + [lo - 60, w.p0]), hi, s, data) for lo, hi, s, data, _ in t]
            cells += [i + at for i in c]
            prev[at:at + len(w.sp)] = np.maximum(prev[at:at + len(w.sp)], w.p0 - 1)
            at += len(w.sp)
        tiles.sort()
        opens = np.maximum(prev + 1, sp[:, 1] - AHEAD)
        cells = sorted(cells, key=lambda i: opens[i])
        late_c = late_t = 0
        wait_t, wait_c, ti, ci = [], {}, 0, 0
        far, wait_x, late_x = sorted(self.pano_jobs, reverse=True), [], 0      # the panorama's: (from, by, VMAIN, port, address, bytes)
        packets = []
        for p in range(p0, n):
            assert p != self.a or not (wait_t or wait_c), "the ground before the valley is not complete"
            while ti < len(tiles) and tiles[ti][0] <= p:
                wait_t.append(tiles[ti])
                ti += 1
            while ci < len(cells) and opens[cells[ci]] <= p:
                wait_c[int(ring[cells[ci]])] = int(cells[ci])
                ci += 1
            while far and far[-1][0] <= p:
                wait_x.append(far.pop())
            wait_x.sort(key=lambda j: j[1])
            out, size = [], 1
            wait_t.sort(key=lambda j: j[1])
            due = {q: int(sp[i, 1]) - 1 for q, i in wait_c.items()}
            urgent = lambda by: any(j[1] <= by for j in wait_x) or any(j[1] <= by for j in wait_t) or any(v <= by for v in due.values())      # noqa: E731
            budget = BUDGET - PALETTE * ((p + 2) % 40 < 18)
            while (wait_t or wait_c or wait_x and wait_x[0][1] < p + 40) and len(out) < CHUNKS:
                if size >= STEADY and not urgent(p + 12):
                    break
                t_due = wait_t[0][1] if wait_t else 1 << 30
                c_at = min(due, key=due.get) if due else None
                if wait_x and wait_x[0][1] <= min(t_due, due[c_at] if due else 1 << 30):
                    _, by, vmain, port, at, data = wait_x[0]
                    if size + HEAD + len(data) > budget:
                        break
                    late_x += by < p
                    out.append((vmain, port, at, data))
                    size += HEAD + len(data)
                    wait_x.pop(0)
                    continue
                if wait_t and (c_at is None or t_due <= due[c_at] + 6):         # tiles, neighbours in one go
                    lo, hi, s, data = wait_t[0]
                    if size + HEAD + 64 > budget:
                        break
                    run = {j[2]: j for j in wait_t}
                    a = b = s
                    while b + 1 in run and size + HEAD + 64 * (b - a + 2) <= budget:
                        b += 1
                    while a - 1 in run and size + HEAD + 64 * (b - a + 2) <= budget:
                        a -= 1
                    late_t += sum(run[k][1] < p for k in range(a, b + 1))
                    out.append((0x80, 0x19, a * 64, b"".join(run[k][3] for k in range(a, b + 1))))
                    size += HEAD + 64 * (b - a + 1)
                    wait_t = [j for j in wait_t if not a <= j[2] <= b]
                    continue
                if size + HEAD + 1 > budget:
                    break
                y, x = divmod(c_at, 128)
                best = None
                for step, pos, line in ((1, x, y * 128), (128, y, x)):          # along the row, down the column
                    a = b = pos
                    room = budget - size - HEAD
                    while a > 0 and line + (a - 1) * step in wait_c and b - a + 1 < room:
                        a -= 1
                    while b < 127 and line + (b + 1) * step in wait_c and b - a + 1 < room:
                        b += 1
                    if best is None or b - a > best[2] - best[1]:
                        best = step, a, b, line
                step, a, b, line = best
                at = [line + k * step for k in range(a, b + 1)]
                late_c += sum(due[q] < p for q in at)
                out.append((0x00 if step == 1 else 0x02, 0x18, at[0], bytes(int(name[wait_c[q]]) for q in at)))
                size += HEAD + len(at)
                for q in at:
                    del wait_c[q], due[q]
            packets.append(out)
        self.packets = packets
        real = np.array([1 + sum(6 + len(c[3]) for c in q) for q in packets])
        cost = np.array([sum(HEAD + len(c[3]) for c in q) for q in packets])
        nt = sum(len(c[3]) // 64 for q in packets for c in q if c[1] == 0x19)
        say(f"stream: {real.sum() / 1024:.0f} KB; {nt} tiles and {sum(len(c[3]) for q in packets for c in q if c[1] == 0x18)} cells; a packet {real.mean():.0f} B, most {real.max()} B, most chunks {max(map(len, packets))}, dearest {cost.max()}")
        say(f"too late: {late_c} cells, {late_t} tiles, {late_x} of the panorama; left over {len(wait_c)} cells, {len(wait_t)} tiles")
        self.late = late_c, late_t, late_x

    def banks(self):
        out, cur = [], bytearray()
        for q in self.packets:
            b = bytearray([len(q)])
            for vmain, bbad, at, data in q:
                b += bytes([vmain, bbad, at & 255, at >> 8, len(data) & 255, len(data) >> 8]) + data
            if len(cur) + len(b) + 1 > BANK:
                out.append(bytes(cur) + b"\xFF")
                cur = bytearray()
            cur += b
        out.append(bytes(cur))
        return out

    def floor_colours(self, step):
        """The floor's 64 entries at a step of the palettes."""
        p = min(step * STEP, self.f.n - 1)
        w = self.ways[step * STEP + STEP > self.b]
        c, out, when = G.colours(float(self.f.hour[p]), step), np.zeros((64, 3), np.uint8), np.full(64, 1 << 30)
        for (k, a, b), e in zip(w.ink, w.entry):
            d = 0 if a <= p <= b else a - p if a > p else 1 << 29
            if d < when[e]:
                when[e], out[e] = d, C.snap(c[k])
        return out

    def camera(self):
        """(x, y, heading left of north 1/65536, height x 16, nose, hour) a picture."""
        f = self.f
        return np.stack([np.floor(f.x), np.floor(f.y), np.round(-f.heading * 65536 / 360) % 65536, np.round(f.alt * 16), np.round(f.nose)], 1).astype(int)


def main():
    w = Whole()
    f, (one, two) = w.f, w.ways
    n = len(one.used)                                       # the second's tiles are numbered behind the first's
    np.savez_compressed(sys.argv[1], pano=np.frombuffer(w.pano, np.uint8), map0=one.map0, tiles0=one.tiles0, map1=two.map0, tiles1=two.tiles0, tape=np.array([w.a, w.b]),
                        stream=np.frombuffer(b"".join(b.ljust(BANK, b"\0") for b in w.banks()), np.uint8),
                        pals=np.stack([w.floor_colours(s) for s in range(128)]), camera=w.camera(), hour=f.hour[::STEP], haze=f.haze[::STEP], first=0,
                        world=np.array([one.W, one.H]), span=np.concatenate([one.sp, two.sp]), shows=np.concatenate([q.T[q.sp[:, 0]] + k for q, k in ((one, 0), (two, n))]),
                        own=np.concatenate([~q.changed[q.sp[:, 0]] for q in (one, two)]), tiles=np.concatenate([one.used, two.used]),
                        ink=np.concatenate([np.column_stack([q.ink, q.entry]) for q in (one, two)]))
    print("into", Path(sys.argv[1]).name, len(w.banks()), "banks")


if __name__ == "__main__":
    main()
