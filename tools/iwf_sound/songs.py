"""songs.py ROM OUT_DIR [NAME...]: each piece through the emulator, with a table by section of eight bars."""
import json, subprocess, sys, wave
from pathlib import Path
import numpy as np
here, rom, out = Path(__file__).parent, sys.argv[1], Path(sys.argv[2])
SONGS = {"zone1": (1, 96.0, 19.2, 0), "warden": (2, 67.2, 12.8, 3.2), "title": (3, 9.6, 9.6, 0), "victory": (4, 9.6, 9.6, 0)}
FPS = 60.0988


def spectrum(x, sr):
    f = np.fft.rfftfreq(len(x), 1 / sr); r = (f / 1700) ** 2
    P = (np.abs(np.fft.rfft(x, axis=0)) ** 2).sum(1) * 2 / len(x) ** 2
    return f, P, P * f ** 4 / (f ** 4 + 38.0 ** 4) * (1 + 1.51 * r / (1 + r))


def loud(x, sr):
    return 10 * np.log10(spectrum(x, sr)[2].sum() + 1e-12) - .7


def read(p):
    w = wave.open(str(p)); sr = w.getframerate()
    return np.frombuffer(w.readframes(1 << 30), "<i2").reshape(-1, w.getnchannels()).astype(float) / 32768, sr


if __name__ == "__main__":
    out.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[3:] or SONGS:
        n, secs, part, lead = SONGS[name]
        extra = 12 if secs > 20 else 4
        js = out / "script.json"
        js.write_text(json.dumps([[0, "song", n], [int((secs + extra) * FPS), "end"]]))
        subprocess.run([sys.executable, str(here / "record.py"), rom, str(out / f"{name}.wav"), str(js)], check=True)
        js.unlink()
        x, sr = read(out / f"{name}.wav")
        print(f"{name}: {len(x)/sr:.1f} s, peak {np.abs(x).max():.2f}, full scale {int((np.abs(x) > .999).sum())}")
        t = lead
        while t + part <= secs + .01:
            y = x[int(t * sr):int((t + part) * sr)]
            f, P, _ = spectrum(y, sr)
            b = [10 * np.log10(P[(f >= lo) & (f < hi)].sum() / P[f > 20].sum() + 1e-9) for lo, hi in ((20, 120), (120, 500), (500, 2000), (2000, 5000), (5000, 16000))]
            print(f"  {t:5.1f} s  {loud(y, sr):6.1f}  peak {np.abs(y).max():.2f}   <120 -500 -2k -5k >5k: " + " ".join(f"{v:4.0f}" for v in b))
            t += part
