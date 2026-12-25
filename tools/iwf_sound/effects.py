"""effects.py AUDIO_DIR ROM OUT_DIR [SONG]: every effect alone, through the emulator, one WAV each,
and a table: length, loudness (K-weighted, loudest 100 ms), peak, where the energy sits."""
import json, os, subprocess, sys, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import gen_project as G
import numpy as np

here, rom, out = Path(__file__).parent, sys.argv[2], Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
G.effects()
order = sum((x.split() for x in (G.HIGH, G.NORMAL, G.LOW)), [])
FPS = 60.0988
script, f = [[0, "song", 0 if len(sys.argv) < 5 else int(sys.argv[4])]], 30
where = {}
for i, n in enumerate(order):
    script.append([f, "sfx", i, 64]); where[n] = f
    f += int(G.FX[n].ticks * .008 * FPS) + 40
script.append([f, "end"])
(out / "all.json").write_text(json.dumps(script))
subprocess.run([sys.executable, str(here / "record.py"), rom, str(out / "all.wav"), str(out / "all.json")], check=True)
w = wave.open(str(out / "all.wav")); sr = w.getframerate()
x = np.frombuffer(w.readframes(1 << 30), "<i2").reshape(-1, w.getnchannels()).astype(float) / 32768
os.remove(out / "all.json")


def loud(y):
    f = np.fft.rfftfreq(len(y), 1 / sr); r = (f / 1700) ** 2
    g = f ** 4 / (f ** 4 + 38.0 ** 4) * (1 + 1.51 * r / (1 + r))
    p = (np.abs(np.fft.rfft(y, axis=0)) ** 2).sum(1) * 2 / len(y) ** 2
    return 10 * np.log10((p * g).sum() + 1e-12) - .7


print("effect          s  loud100  whole  peak   <200  -800  -3k   >3k (dB of its own energy)")
for n in order:
    a = int(where[n] / FPS * sr); b = a + int((G.FX[n].ticks * .008 + .25) * sr)
    y = x[a:b]
    e = np.abs(y).max(1); on = np.nonzero(e > .004)[0]
    if not len(on):
        print(f"{n:14s} SILENT"); continue
    h = int(.1 * sr)
    best = max(loud(y[k:k + h]) for k in range(0, len(y) - h, h // 4))
    P = (np.abs(np.fft.rfft(y, axis=0)) ** 2).sum(1); fr = np.fft.rfftfreq(len(y), 1 / sr)
    bands = [10 * np.log10(P[(fr >= lo) & (fr < hi)].sum() / P[fr > 20].sum() + 1e-9) for lo, hi in ((20, 200), (200, 800), (800, 3000), (3000, 20000))]
    print(f"{n:14s} {(on[-1]-on[0])/sr:.2f} {best:6.1f} {loud(y):6.1f} {e.max():5.2f}  " + " ".join(f"{q:5.0f}" for q in bands) + f"   starts {on[0]/sr*1000:.0f} ms")
    with wave.open(str(out / f"{n}.wav"), "wb") as o:
        o.setnchannels(2); o.setsampwidth(2); o.setframerate(sr)
        o.writeframes((y * 32767).astype("<i2").tobytes())
