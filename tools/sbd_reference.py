#!/usr/bin/env python3
"""sbd_reference.py — sa1_boost_demo's update, re-implemented in Python.

The oracle tests/test_sa1_boost_demo.py holds the ROM's BW-RAM / WRAM state
and its OAM against. It is written from the RULES in game/sa1_boost_demo/
sbd.inc's header (and the per-line comments of scenes/play.asm `update`), not
from the machine code: integer arithmetic on Python ints, then checked to stay
inside the 16-bit ranges the 65816 code assumes.

    state = initial(128)              # what `init` writes
    step(state, n)                    # one update, n sparks alive
    oam_words(state, n)               # the OAM image `update` writes

`state` is a dict: px/py/vx/vy (lists of 128 ints, signed for v), upd.
The boot sweep and the D-pad are not modelled: the tests compare spans of
updates over which n did not change, starting from state read off the
machine.
"""
from __future__ import annotations

SBD_MAX = 128
SBD_SUBSTEPS = 4
SBD_K = 8
SBD_DAMP = 240
SBD_XMAX = 247 * 128
SBD_YMAX = 215 * 128


def mul_q8(a: int, k: int) -> int:
    """floor(a * k / 256) — bst_mul_q8's contract (both CPUs)."""
    assert -32768 < a < 32768 and 0 <= k < 256
    return (a * k) >> 8


def tri(u: int) -> int:
    u &= 0xFF
    return u if u < 128 else 255 - u


def attractor(upd: int) -> tuple[int, int]:
    return 64 + tri(4 * upd), 48 + tri(2 * upd + 64)


def initial() -> dict:
    s = {"px": [], "py": [], "vx": [], "vy": [], "upd": 0}
    for i in range(SBD_MAX):
        s["px"].append((((i * 29) & 127) + 64) * 128)
        s["py"].append((((i * 41) & 127) + 48) * 128)
        s["vx"].append((((i * 13) & 63) - 32) * 8)
        s["vy"].append((((i * 7) & 63) - 32) * 8)
    return s


def _axis(p: int, v: int, target: int, pmax: int) -> tuple[int, int]:
    d = target - (p >> 7)
    v = mul_q8(v + mul_q8(d << 4, SBD_K), SBD_DAMP)
    q = p + v
    assert -32768 <= q < 32768, "position overflowed 16 bits"
    if q < 0:
        return 0, -v
    if q > pmax:
        return pmax, -v
    return q, v


def step(s: dict, n: int) -> None:
    """One update: the attractor from the update count, then every live
    spark through SBD_SUBSTEPS substeps. The count advances last."""
    ax, ay = attractor(s["upd"])
    for i in range(n):
        tx = ax + ((37 * i) & 127) - 64     # each spark its own target (37 odd)
        ty = ay + ((22 * i) & 63) - 32
        for _ in range(SBD_SUBSTEPS):
            s["px"][i], s["vx"][i] = _axis(s["px"][i], s["vx"][i], tx, SBD_XMAX)
            s["py"][i], s["vy"][i] = _axis(s["py"][i], s["vy"][i], ty, SBD_YMAX)
    s["upd"] = (s["upd"] + 1) & 0xFFFF


def oam_entry(s: dict, i: int) -> bytes:
    """The four OAM bytes `update` writes for spark i (PPU's own format:
    X low 8, Y, tile, attr vhoopppc)."""
    x, y = s["px"][i] >> 7, s["py"][i] >> 7
    speed = (abs(s["vx"][i]) + abs(s["vy"][i])) >> 8
    tile = min(speed, 3)
    attr = 0x30 | ((i & 3) << 1)
    return bytes([x, y, tile, attr])


def oam_image(s: dict, n: int) -> bytes:
    """The first n entries of the image (the rest are parked, and the hi
    table is zero: X9 = 0, size small)."""
    return b"".join(oam_entry(s, i) for i in range(n))


def u16(x: int) -> int:
    return x & 0xFFFF


def s16(x: int) -> int:
    return x - 0x10000 if x & 0x8000 else x
