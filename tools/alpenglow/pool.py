"""pool.py - the end of the chip's 23 KB image as a stage store: a mesh or a list of sprites is there only
while somebody shows it. What the first picture needs is in the image; everything else goes up piece by
piece, one of CHUNK bytes a picture at most, before it comes on."""
from __future__ import annotations

import struct

import scene_ref as S

CHUNK, LEAD = 128, 2                    # bytes a picture; pictures between the last piece and the first use
NUMBER, FIRST = {}, []                  # which of the 16 ramps a name is; who has them at the beginning
APART = 150                             # pictures without it after which a thing goes and comes again


def ramp(name):
    return bytes(S.pair(name, i) for i in range(16))


def number(worn):
    """worn: {ramp: (first picture, last)}. Those of the plane and the haze keep theirs, the others share."""
    NUMBER.clear()
    NUMBER.update({n: i for i, n in enumerate(S.RAMPS)})
    FIRST[:] = list(S.RAMPS)
    free = [-99] * (16 - len(S.RAMPS))
    for n, (a, z) in sorted(worn.items(), key=lambda q: (q[1], q[0])):
        k = next((i for i, end in enumerate(free) if end + 12 < a), None)
        assert k is not None, f"no number for the ramp {n}, pictures {a} to {z}: {worn}"
        if len(FIRST) == len(S.RAMPS) + k:
            FIRST.append(n)
        NUMBER[n], free[k] = len(S.RAMPS) + k, z
    print("ramps:", NUMBER)


def mesh(m, at):
    """The mesh as the chip reads it, for that address."""
    assert len(m.verts) <= 64 and 0 < len(m.faces) < 128, m.name                # (the chip counts behind its first face)
    faces, verts = at + 10, at + 10 + 8 * len(m.faces)
    polys, b, end = {}, b"", verts + 6 * len(m.verts)
    for _, _, i in m.faces:
        if tuple(i) not in polys:
            polys[tuple(i)] = end + len(b)
            b += bytes([len(i), *[4 * k for k in i], *[4 * k for k in i]])
    w = [round(m.radius * 4) << 2, len(m.verts), verts, len(m.faces), faces]
    for rp, n, i in m.faces:
        w += [NUMBER[rp] * 16 | (n[0] & 255) << 8, (n[1] & 255) | (n[2] & 255) << 8, S.plane_of(m, n, i), polys[tuple(i)]]
    w += [c for v in m.verts for c in v]
    b = struct.pack(f"<{len(w)}H", *[int(v) & 0xFFFF for v in w]) + b
    return b + bytes(len(b) & 1)


def sprites(recs, at=0):
    return b"".join(struct.pack("<4H", x & 0xFFFF, y & 0xFFFF, h | f << 8, t) for x, y, h, f, t in recs)


class Pool:
    """things: {name: (address -> bytes)}; used: {name: sorted pictures}."""
    def __init__(self, things, used, first, end, ramps, worn, kept=()):
        self.first, self.end = first, end
        stays = []                                              # (first picture, last, name)
        for n, ps in used.items():
            a = last = ps[0]
            for p in ps[1:]:
                if p - last > APART:
                    stays.append((a, last, n))
                    a = p
                last = p
            stays.append((a, last, n))
        # the pieces: each as late as it can be, the last of all things first
        self.when, busy = {}, set()
        self.pieces = {}
        for n, (a, z) in sorted(worn.items()):
            if FIRST[NUMBER[n]] != n:                          # a ramp takes the place of one that is worn no more
                p = max(z_ for m, (_, z_) in worn.items() if NUMBER[m] == NUMBER[n] and z_ < a) + 2
                while p in busy:
                    p += 1
                assert p < a - LEAD, n
                busy.add(p)
                self.pieces[p] = ramps + 16 * NUMBER[n], ramp(n)
        for a, z, n in sorted(stays, reverse=True):
            q, left = a - LEAD, -(-len(things[n](0)) // CHUNK)
            while left and q > 0:
                if q not in busy:
                    left -= 1
                    self.when.setdefault((n, a), []).append(q)
                q -= 1
            if left:                                            # it cannot come in time: it is there from the beginning
                self.when[n, a] = []
            busy.update(self.when[n, a])
        # places
        self.stays, there = {}, list(kept)                      # kept: (address, bytes, from, to) for somebody else
        for a, z, n in sorted(stays, key=lambda s: (min(self.when[s[2], s[0]], default=0), s)):
            size, t0 = len(things[n](0)), min(self.when[n, a], default=0)
            at = first
            for x, y in sorted((x, x + w) for x, w, f, l in there if f <= z and l >= t0):
                if at + size <= x:
                    break
                at = max(at, y)
            assert at + size <= end, f"no room for {n} ({size} bytes) from picture {t0} to {z}: {at + size - end} too many"
            there.append((at, size, t0, z))
            self.stays.setdefault(n, []).append((a, z, at))
        self.image = bytearray(end - first)
        for n, q in self.stays.items():
            for a, z, at in q:
                b, w = things[n](at), sorted(self.when[n, a])
                if not w:
                    self.image[at - first:at - first + len(b)] = b
                for i, p in enumerate(w):
                    self.pieces[p] = at + i * CHUNK, b[i * CHUNK:(i + 1) * CHUNK]
        self.most = max(x + w for x, w, _, _ in there) - first
        print(f"pool: {len(stays)} stays of {len(things)} things, {self.most} of {end - first} bytes, {len(self.pieces)} pieces under way")

    def at(self, name, p):
        return next(at for a, z, at in self.stays[name] if a <= p <= z)
