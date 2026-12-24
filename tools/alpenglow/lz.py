"""lz.py - the packing of the recorded pictures. A picture: its plain length (u16), then runs: a byte, how many
literals << 4 | how much of a match - 4 (15 in either: another byte follows and is added, 255: one more); the literals; the
match's distance (u16): farther back than the picture's beginning means the picture before it, as if its BUF bytes stood
right in front. No match crosses from there into this one. The last run is literals alone. (scene.gsu, `unpack`)"""
from __future__ import annotations

BUF = 6016
LEAST, FAR = 4, 600                     # a match's least length; how many places are tried


def pack(d, prev=b""):
    last = len(prev)                                        # (behind it the cart holds whatever was there: 255 for `unpack`)
    size, d = len(d), prev.ljust(BUF, b"\0") + d
    out, heads, i, lit, end = bytearray(size.to_bytes(2, "little")), {}, BUF, BUF, len(d)
    for k in range(len(prev) - LEAST + 1):
        heads.setdefault(d[k:k + LEAST], []).append(k)

    def more(n):
        n -= 15
        while n >= 0:
            out.append(min(n, 255))
            n -= 255

    def run(a, b, dist, n):
        out.append(min(b - a, 15) << 4 | (min(n - LEAST, 15) if n else 0))
        more(b - a)
        out.extend(d[a:b])
        if n:
            out.extend(dist.to_bytes(2, "little"))
            more(n - LEAST)
    while i < len(d):
        best, src = 0, 0
        for j in reversed(heads.get(d[i:i + LEAST], [])[-FAR:]):
            k, most = 0, end - i if j >= BUF else min(end - i, last - j)
            while k < most and d[j + k] == d[i + k]:
                k += 1
            if k > best:
                best, src = k, j
        n = best if best >= LEAST else 1
        for k in range(i, min(i + n, len(d) - LEAST + 1)):
            heads.setdefault(d[k:k + LEAST], []).append(k)
        if best >= LEAST:
            run(lit, i, i - src, best)
            lit = i + best
        i += n
    run(lit, len(d), 0, 0)
    return bytes(out)


def unpack(s, prev=b""):
    n, i, out = (s[0] | s[1] << 8) + BUF, 2, bytearray(prev.ljust(BUF, b"\xFF"))

    def more(v):
        nonlocal i
        if v == 15:
            while True:
                v += s[i]
                i += 1
                if s[i - 1] != 255:
                    break
        return v
    while True:
        t = s[i]
        i += 1
        a = more(t >> 4)
        out += s[i:i + a]
        i += a
        if len(out) >= n:
            return bytes(out[BUF:])
        d = s[i] | s[i + 1] << 8
        i += 2
        for _ in range(more(t & 15) + LEAST):
            out.append(out[-d])
