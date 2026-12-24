"""film_cut.py - LAST LIGHT's cut: every shot in order, its first frame and its length in beats (172 BPM).

The sound, the renders and the encoder all read this one list. A cut falls on the film frame nearest its beat.
"""
BPM = 172.0
BEAT = 60 / BPM
FPS = 21477272.7 / 357366.0 / 2          # msu1_video8.NTSC_HZ / 2

CUT = [                                   # shot, first frame, beats
    ("s01_ignite", 0, 8), ("s02_wheel", 0, 4), ("s00_title", 0, 8), ("s03_grid", 0, 6), ("s20_rivals", 0, 2),
    ("s04_launch", 3, 4), ("s21_side", 0, 4),
    ("s05a_fight", 0, 8), ("s05b_fight", 0, 4), ("s05c_fight", 0, 8), ("s22_tail", 0, 4), ("s06_crane", 4, 4),
    ("s23_tunnel", 0, 4), ("s24_tunnel", 0, 4),
    ("s07_arches", 0, 6), ("s25_market", 0, 6), ("s26_jump", 0, 4), ("s08_cobbles", 0, 4),
    ("s27_moon", 0, 4), ("s09_ice", 0, 8), ("s28_fan", 0, 4),
    ("s10_dam", 0, 6), ("s29_edge", 0, 6), ("s11_drop", 0, 4),
    ("s14_sun", 0, 4), ("s12_train", 0, 8), ("s13_pack", 0, 6), ("s31_duel", 0, 6), ("s30_nose", 0, 4), ("s32_past", 0, 4),
    ("s15_stop", 0, 12), ("s16_end", 0, 16), ("s40_card", 0, 16),
]
FADE = {                                  # shot: (frames it comes up over, the grey it comes up from, frames to black at its end)
    "s01_ignite": (24, 0, 0), "s07_arches": (9, 255, 0), "s16_end": (0, 0, 26),
}

BRIGHT = {"s07_arches": 1.30, "s25_market": 1.20, "s26_jump": 1.10, "s08_cobbles": 1.15, "s10_dam": 1.08, "s29_edge": 1.12, "s11_drop": 1.20, "s32_past": 1.12}


def frames():
    """-> [(shot, first, count, film frame it starts on, beat it starts on)]"""
    out, b = [], 0
    for s, a, n in CUT:
        k0, k1 = round(b * BEAT * FPS), round((b + n) * BEAT * FPS)
        out.append((s, a, k1 - k0, k0, b))
        b += n
    return out


def at(shot):
    """a shot's first beat."""
    return next(b for s, a, n, k, b in frames() if s == shot)


TOTAL = sum(n for _, _, n in CUT)
SECONDS = TOTAL * BEAT

if __name__ == "__main__":
    for s, a, n, k, b in frames():
        print(f"{s} {a}:{a + n - 1}  film {k}  beat {b}  bar {b / 4:g}  {b * BEAT:.2f} s")
    print(TOTAL, "beats", round(SECONDS, 2), "s", sum(q[2] for q in frames()), "frames")
