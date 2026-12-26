#!/usr/bin/env python3
"""film_make.py - LAST LIGHT from nothing to the files beside the ROM (docs/notes/106).

    film_make.py --rom build/last_light.sfc         everything: render, score, encode -> .msu, -1.pcm, .mp4
    film_make.py --only render,encode ...           some of the steps
    film_make.py --draft ...                        a quick look: half size, 4 samples, every 4th frame, all under WORK/draft*

    BLENDER   the program that renders (default: blender on the PATH; made with 4.2). A CUDA card is used if there
              is one: about 6 s a frame, 2,096 frames. Without one, about 30 s a frame.
    ffmpeg    for the .mp4.
    Python    numpy, Pillow, scipy.

Every frame is a file, written whole or not at all: stop it and run it again, it goes on where it stopped.
The frames go to WORK (default build/last_light_film; 0.5 GB). After changing a shot, delete its frames.
"""
import argparse
import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT / "tools")]
import film_cut as C  # noqa: E402


def render(d, width, spp, step):
    for shot, first, n, _, _ in C.frames():
        want = [first + i for i in range(0, n, step)]
        if all((d / f"{shot}_{f:04d}.png").exists() for f in want):
            continue
        cmd = [os.environ.get("BLENDER", "blender"), "-b", "--factory-startup", "-P", str(HERE / "film_shots.py"), "--",
               shot, str(d), str(width), str(spp), f"{first}:{first + n - 1}:{step}"]
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT)
        print("\n".join(q for q in p.stdout.splitlines() if q.startswith(("TIME", "HITS"))), flush=True)
        if not all((d / f"{shot}_{f:04d}.png").exists() for f in want):
            sys.exit(f"film_make: {shot} did not render:\n" + p.stdout[-3000:])


def pictures(d, step):
    """-> one [(picture 224x144, palette key)] a shot, graded and faded."""
    import film_post as P
    for shot, first, n, _, _ in C.frames():
        up, grey, black = C.FADE.get(shot, (0, 0, 0))
        out, last = [], None
        for i in range(n):
            if i % step == 0:
                last = P.grade(d / f"{shot}_{first + i:04d}.png", C.BRIGHT.get(shot, 1.0)).astype(float)
            a, key = last, 0
            if i < up:
                a, key = grey + (a - grey) * ((i + .5) / up) ** 1.4, 1 + i
            if n - 1 - i < black:
                a, key = a * ((n - 1 - i) / black) ** 1.3, 1 + i
            out.append((np.clip(a + .5, 0, 255).astype(np.uint8), key))
        yield shot, out


def records(d, step):
    """the NTSC stream: one palette a shot, and one of its own for each frame of a fade."""
    import film_post as P
    k = 0
    for shot, fr in pictures(d, step):
        pal = {}
        for key in dict.fromkeys(q for _, q in fr):
            g = [a for a, q in fr if q == key]
            pal[key] = P.Pal(g[::max(1, len(g) // 12)])
        for a, q in fr:
            yield P.V.encode(a, pal[q], k)
            k += 1
        print(f"encoded {shot}: {len(fr)} frames, {len(pal)} palettes", flush=True)


def reseq(rec, k):
    import film_post as P
    at = P.V.P1_BYTES + P.V.P2_BYTES
    return rec[:at] + (k & P.V.SEQ_MASK).to_bytes(2, "little") + rec[at + 2:]


def pal_stream(ntsc):
    """25 fps on the same clock: the nearest of the 30 fps frames at each instant."""
    import film_post as P
    n = P.V.frames_for(len(ntsc) / C.FPS, P.V.PAL_HZ)
    return [reseq(ntsc[min(len(ntsc) - 1, round(t * C.FPS))], k) for k, t in enumerate(P.V.frame_times(P.V.PAL_HZ, n))]


def movie(recs, wav, out):
    """the converted frames as a television shows them, for sharing."""
    import film_post as P
    from PIL import Image
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1024x576", "-r", f"{C.FPS:.6f}", "-i", "-",
                          "-i", str(wav), "-threads", "3", "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-b:a", "224k", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    for r in recs:
        p.stdin.write(P.tv(P.V.render(r), 4).resize((1024, 576), Image.BILINEAR).tobytes())
    p.stdin.close()
    if p.wait():
        sys.exit("film_make: ffmpeg failed")


def pcm(wav, out):
    import gen_msu1 as G
    with wave.open(str(wav)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (G.PCM_RATE, 2, 2)
        G.write_pcm(out, np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2), 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", type=Path, default=ROOT / "build" / "last_light.sfc")
    ap.add_argument("--work", type=Path, default=ROOT / "build" / "last_light_film")
    ap.add_argument("--only", default="render,sound,encode,movie")
    ap.add_argument("--draft", action="store_true")
    a = ap.parse_args()
    steps = a.only.split(",")
    step, d = (4, a.work / "draft") if a.draft else (1, a.work / "frames")
    d.mkdir(parents=True, exist_ok=True)
    wav, base = a.work / "last_light.wav", str(a.rom.with_suffix(""))
    if "render" in steps:
        render(d, *((224, 4) if a.draft else (448, 16)), step)
    if "sound" in steps:
        subprocess.run([sys.executable, str(HERE / "film_sound.py"), "full", str(wav)], check=True)
    if "encode" in steps or "movie" in steps:
        ntsc = list(records(d, step))
        if a.draft:
            base = str(a.work / "draft")
        if "encode" in steps:
            import film_post as P
            pal = pal_stream(ntsc)
            P.V.write_file(Path(base + ".msu"), ntsc, pal)
            pcm(wav, Path(base + "-1.pcm"))
            print(f"{base}.msu: {len(ntsc)} NTSC + {len(pal)} PAL frames; {base}-1.pcm")
        if "movie" in steps:
            movie(ntsc, wav, a.work / ("draft.mp4" if a.draft else "last_light.mp4"))


if __name__ == "__main__":
    main()
