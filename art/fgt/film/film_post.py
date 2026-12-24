#!/usr/bin/env python3
"""film_post.py - the racing film: renders to the picture the SNES shows.

    film_post.py stills OUTDIR PNG...                        each through its own palette
    film_post.py cut OUT.mp4 WAV DIR shot:first:last ...     a cut, one palette a shot, 30.05 fps
    film_post.py board OUT.png DIR                           the storyboard sheet (BOARD below)

The converter is the engine's own (tools/msu1_video8.py; --video8 PATH where this tree lacks it). Pictures
shown are msu1_video8.render()'s: what the PPU draws from the record, in its letterbox, at 8:7 pixels.
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "fgt"))
spec = importlib.util.spec_from_file_location("v8", os.environ.get("VIDEO8", ROOT / "tools" / "msu1_video8.py"))
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)


def grade(path, bright=1.0):
    """bloom round the lights, a firmer curve, a little more colour, a crisp half-size picture."""
    im = Image.open(path).convert("RGB")
    a = np.asarray(im, float) / 255
    k = im.width / 448
    hot = np.clip(a - .62, 0, 1) * 1.6
    h = Image.fromarray((np.clip(hot, 0, 1) * 255).astype(np.uint8))
    glow = sum(np.asarray(h.filter(ImageFilter.GaussianBlur(r * k)), float) / 255 * w for r, w in ((3, .45), (9, .40), (26, .45)))
    a = 1 - (1 - np.clip(a, 0, 1)) * (1 - np.clip(glow, 0, 1))
    a = np.clip(a * bright, 0, 1)
    a = np.where(a < .5, .5 * (2 * a) ** 1.06, a)
    g = a @ [.299, .587, .114]
    a = np.clip(g[..., None] + (a - g[..., None]) * 1.22, 0, 1)
    im = Image.fromarray((a * 255 + .5).astype(np.uint8)).resize((V.WIDTH, V.HEIGHT), Image.LANCZOS)
    return np.asarray(im.filter(ImageFilter.UnsharpMask(radius=.8, percent=55, threshold=0)))


class Pal(V.Palette):
    """the converter's palette with a lighter dither: its full amplitude reads as grain on dark film."""

    def __init__(self, frames):
        super().__init__(frames)
        self.amp *= .6


def shown(rec):
    """the 256x224 screen: the picture in its letterbox."""
    s = np.zeros((224, 256, 3), np.uint8)
    s[40:184, 16:240] = V.render(rec)
    return s


def tv(a, k=4):
    """nearest-neighbour, k lines a line, 8:7 pixels."""
    im = Image.fromarray(a)
    return im.resize((im.width * k, im.height * k), 0).resize((round(im.width * k * 8 / 7), im.height * k), Image.BILINEAR)


BOARD = [
    ("s01_ignite", "0:00", "Black. One flicker, then the headlights hit.", "slow push past the nose"),
    ("s02_wheel", "0:04", "The rear wheel lights up. Smoke.", "wheel height, locked"),
    ("s00_title", "0:07", "The title hangs in neon. The car goes under it.", "follows it under the sign"),
    ("s03_grid", "0:12", "Six cars under red lights.", "slides down the grid"),
    ("s04_launch", "0:15", "Green. They launch straight at us.", "on the road, zooming out"),
    ("s05a_fight", "0:19", "Door to door at 150 mph. They touch.", "races backwards ahead of them"),
    ("s05b_fight", "0:23", "The red car edges in front.", "off its flank, tilted"),
    ("s05c_fight", "0:26", "It's away, into the city.", "climbs from bumper height"),
    ("s06_crane", "0:30", "The whole pack, from the towers.", "swoops down the bridge"),
    ("s07_arches", "0:34", "Old-town cobbles, into the sun.", "chases through the arch"),
    ("s08_cobbles", "0:38", "They go over the lens.", "ground level, locked"),
    ("s09_ice", "0:41", "Sideways on the ice, under the moon.", "circles the nose in the snow"),
    ("s10_dam", "0:46", "Side by side in the wet on the dam.", "just behind, in the spray"),
    ("s11_drop", "0:50", "And how far down it is.", "flies out over the drop"),
    ("s12_train", "0:54", "Sunset. The car takes on the train.", "alongside, looking up"),
    ("s13_pack", "0:59", "The pack on a long lens. Red breaks out.", "long lens, racing backwards"),
    ("s15_stop", "1:03", "It throws itself sideways and stops.", "settles beside it"),
    ("s16_end", "1:07", "Engine off. The train goes home. THE END.", "holds, then fades to the card"),
]


def board(out, d):
    W, H, G = 512, 288, 16
    F, f = ImageFont.load_default(23), ImageFont.load_default(18)
    cols = 2
    rows = -(-len(BOARD) // cols)
    s = Image.new("RGB", (cols * (W + G) + G, rows * (H + 74 + G) + G + 44), (14, 14, 20))
    q = ImageDraw.Draw(s)
    q.text((G, 14), "LAST LIGHT (working name)  -  a racing film for the SNES, about 72 seconds", font=ImageFont.load_default(26), fill=(255, 200, 80))
    for i, (n, t, act, cam) in enumerate(BOARD):
        x, y = G + (i % cols) * (W + G), 44 + G + (i // cols) * (H + 74 + G)
        p = sorted(Path(d).glob(n + "_*.png"))
        if p:
            a = grade(p[0])
            r = V.encode(a, Pal([a]))
            s.paste(tv(V.render(r), 2).resize((W, H), Image.BILINEAR), (x, y))
        q.text((x, y + H + 6), f"{i + 1}.  {t}", font=F, fill=(255, 200, 80))
        q.text((x + 104, y + H + 8), act, font=f, fill=(240, 240, 245))
        q.text((x + 104, y + H + 34), "camera: " + cam, font=f, fill=(150, 160, 185))
    s.save(out)


def cut(out, wav, d, parts):
    hz = f"{V.NTSC_HZ / 2:.6f}"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1024x576", "-r", hz, "-i", "-", "-i", wav,
                          "-c:v", "libx264", "-crf", "15", "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "224k", "-shortest",
                          "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    k = 0
    for part in parts:
        n, a, b = part.split(":")
        fr = [grade(Path(d) / f"{n}_{i:04d}.png") for i in range(int(a), int(b) + 1)]
        pal = Pal(fr[::max(1, len(fr) // 12)])
        prev = None
        for a_ in fr:
            r = V.render(V.encode(a_, pal, k))
            p.stdin.write(tv(r, 4).resize((1024, 576), Image.BILINEAR).tobytes())
            k += 1
        print(f"{part}: {len(fr)} frames, dither {pal.amp:.1f}, {np.count_nonzero(pal.words)} colours")
    p.stdin.close()
    p.wait()
    print(k, "frames", round(k * 2 / V.NTSC_HZ, 3), "s;", k * V.REC_BYTES, "B of film")


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "board":
        board(sys.argv[2], sys.argv[3])
    elif c == "cut":
        cut(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
    else:
        o = Path(sys.argv[2])
        o.mkdir(parents=True, exist_ok=True)
        for q in sys.argv[3:]:
            a = grade(q)
            r = V.encode(a, Pal([a]))
            n = Path(q).stem
            Image.fromarray(shown(r)).save(o / f"{n}_snes.png")
            tv(V.render(r), 4).save(o / f"{n}_tv.png")
            subprocess.run([sys.executable, str(ROOT / "tools/fgt/ntsc_preview.py"), str(o / f"{n}_snes.png"), str(o / f"{n}_composite.png")], check=True)
