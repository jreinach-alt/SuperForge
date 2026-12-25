"""iwf_film.py - a film of game/ironworks_fps: what the emulator puts out, 30 pictures a second, with the
cart's own sound.

    python3 tools/iwf_film.py OUT.mp4 zone1 | zone2 | all      (environment: vendor/sffx_core.py child_env())

The player made of rules in tests/iwf_drive.py plays. Every second display frame is a real screenshot, not put
together from video memory: that would be torn whenever the next picture's upload is half done. Needs ffmpeg.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "vendor")]
import machine  # noqa: E402
import mesen_runner as mr  # noqa: E402
import iwf_drive  # noqa: E402
from PIL import Image  # noqa: E402

TOP, LINES = 43, 152                        # the picture and its bar in the emulator's 239 lines


class Film:
    def __init__(self, path, scale=4):
        self.path, self.wav, self.shot = path, path + ".wav", path + ".png"
        self.lib = mr._global_initialize(machine._default_core_path(), mr._DEFAULT_HOME_DIR, True)
        self.pipe = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb24", "-s", f"256x{LINES}", "-framerate", "30", "-i", "-", "-vf",
             f"scale={256 * scale}:{LINES * scale}:flags=neighbor", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "24", "-preset", "veryfast",
             "-threads", "2", path + ".silent.mp4"], stdin=subprocess.PIPE)
        self.n, self.taking = 0, None

    def start(self, game):
        self.machine, self.advance = game.m, game.m.advance
        game.m.advance = self.step
        self.lib.WaveRecord(self.wav.encode())

    def step(self, frames=1, pad=None):
        if self.taking is not None:                     # the frame a screenshot takes: with the player's buttons
            return self.advance(1, self.taking)
        for _ in range(frames):
            self.n += 1
            if self.n % 2:
                self.advance(1, pad)
                continue
            self.taking = pad or {}
            self.machine.take_screenshot(self.shot)
            self.taking = None
            self.pipe.stdin.write(Image.open(self.shot).convert("RGB").crop((0, TOP, 256, TOP + LINES)).tobytes())

    def close(self):
        self.lib.WaveStop()
        self.pipe.stdin.close()
        self.pipe.wait()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", self.path + ".silent.mp4", "-i", self.wav, "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                        "-shortest", "-movflags", "+faststart", self.path], check=True)
        for p in (self.wav, self.shot, self.path + ".silent.mp4"):
            Path(p).unlink()
        print(f"{self.path}: {self.n / 60:.0f} s")


def main():
    out, what = sys.argv[1:3]
    film = Film(out)
    g = iwf_drive.Bot()
    g.fights = True
    film.start(g)
    g.run(420 if what != "zone2" else 100)
    g.press("b")
    g.run(80)
    if what != "zone2":
        for _attempt in range(3):                   # it may fall, and starts again like anybody
            done = iwf_drive.play_zone1(g)
            print("zone 1", done, g.frames, "health", g.u16("US_HP"), "falls", g.u16("US_DEATHS"), "slow", g.diag()[5])
            if done or g.u16("US_MODE") != 6:
                break
            g.run(100)
            g.press("b")
            g.run(100)
        g.run(150)
    else:
        g.poke("US_GUNS", 3), g.poke("US_CHARGES", 24), g.poke("US_TACKS", 90), g.poke("US_LEAD", 4), g.poke("US_OVER", 0), g.poke("US_MODE", 8)
        g.run(80)
    if what != "zone1":
        print("the Warden", iwf_drive.play_warden(g), g.frames)
        g.run(600)
    film.close()


if __name__ == "__main__":
    main()
