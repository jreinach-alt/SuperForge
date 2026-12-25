"""film_frame_probe.py - every display frame of alpenglow, 60 a second, not every picture.

    python tests/film_frame_probe.py ROM OUT.npz [FROM TO]

A picture stands for two frames. Says: which pictures change while they stand (dots, by how much), which colours change
and change back within four frames, and which pictures did not stand two frames. AG_BUILD: the ROM's own build tree."""
import os
import sys
import tempfile

from film_probe import CG, Probe, np

from PIL import Image


def main():
    a = Probe(rom=sys.argv[1])
    lo, hi = (int(v) for v in sys.argv[3:5]) if len(sys.argv) > 4 else (0, a.f.n - 1)
    a.begin()
    a.go_to(lo)
    shot = os.path.join(tempfile.mkdtemp(), "f.png")
    pic, cg, dots, most, last = [], [], [], [], None
    while (p := a.u16("US_SHOWN")) < hi:
        cg.append(np.frombuffer(a.m.read_bytes(CG, 0, 512), "<u2"))
        a.m.take_screenshot(shot)
        im = np.asarray(Image.open(shot).convert("RGB")).astype(np.int16)
        same = pic and pic[-1] == p
        d = np.abs(im - last).max(2) if same else np.zeros((1, 1))
        pic.append(p)
        dots.append(int((d > 9).sum()))
        most.append(int(d.max()))
        last = im
    pic, cg, dots, most = map(np.array, (pic, cg, dots, most))
    np.savez(sys.argv[2], pic=pic, cg=cg, dots=dots, most=most)
    n, c = np.unique(pic, return_counts=True)
    print(len(pic), "frames,", len(n), "pictures; not two frames:", [(int(p), int(k)) for p, k in zip(n[1:-1], c[1:-1]) if k != 2][:20])
    print("change while they stand by more than a shade:", [(int(pic[i]), int(dots[i]), int(most[i])) for i in np.flatnonzero(dots)][:60])
    part = lambda v: np.stack([v & 31, v >> 5 & 31, v >> 10 & 31], -1).astype(int)      # noqa: E731
    back = []
    for k in (1, 2, 3, 4):                                  # there, away, there again
        for i in range(1, len(cg) - k):
            e = np.flatnonzero((cg[i - 1] == cg[i + k]) & (cg[i] != cg[i - 1]))
            if len(e) and (m := np.abs(part(cg[i][e]) - part(cg[i - 1][e])).max()) > 1:
                back.append((int(pic[i]), k, len(e), int(m)))
    print("colours that change and change back (picture, frames, colours, shades):", back[:60], len(back))
    j = np.abs(part(cg[1:]) - part(cg[:-1])).max((1, 2))
    print("largest change of a colour from one frame to the next, outside a change of scene:", [(int(pic[i + 1]), int(j[i])) for i in np.argsort(-j)[:12]])


if __name__ == "__main__":
    main()
