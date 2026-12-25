"""readable.py AUDIO_DIR FX_DIR MUSIC.wav : does each effect stand out over the music?

For each effect's loudest 100 ms: its loudness against the music's median and loudest tenth, and the
margin in the third-octave band where it stands out most (against the music's median in that band).
A margin over about 6 dB is heard; one near 0 is hidden."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import gen_project as G
from songs import read, spectrum

EDGES = 100 * 2 ** (np.arange(-1, 21) / 3)


def bands(y, sr):
    f, _, W = spectrum(y, sr)
    return np.array([W[(f >= a) & (f < b)].sum() for a, b in zip(EDGES, EDGES[1:])] ) + 1e-12, W.sum()


m, sr = read(sys.argv[3]); h = int(.1 * sr)
M = [bands(m[k:k + h], sr) for k in range(0, min(len(m), 90 * sr) - h, h)]
mb = 10 * np.log10(np.median([b for b, _ in M], 0)); ml = np.sort([10 * np.log10(w) for _, w in M])
print(f"music, 100 ms at a time: median {np.median(ml):.1f}, loudest tenth {ml[int(.9 * len(ml))]:.1f}")
for n in sum((x.split() for x in (G.HIGH, G.NORMAL, G.LOW)), []):
    x, sr = read(f"{sys.argv[2]}/{n}.wav")
    x = np.pad(x, ((0, h), (0, 0)))
    b, w = max((bands(x[k:k + h], sr) for k in range(0, len(x) - h, h // 4)), key=lambda q: q[1])
    d = 10 * np.log10(b) - mb; loud = 10 * np.log10(w); i = d.argmax()
    print(f"{n:14s} {loud:6.1f}  over median {loud - np.median(ml):+5.1f}  over loudest tenth {loud - ml[int(.9 * len(ml))]:+5.1f}   best band {EDGES[i]*1.12:5.0f} Hz {d[i]:+5.1f}, bands over +6 dB: {(d > 6).sum()}")
