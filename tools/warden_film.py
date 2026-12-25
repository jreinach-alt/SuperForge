#!/usr/bin/env python3
"""warden_film.py - a clip of Warden's ride, off the emulator's screen, 30 pictures a second.

    python3 tools/warden_film.py OUT.mp4 [BUILD]        BUILD: build/ if not given. Needs ffmpeg
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "tools")]
import sffx_core  # noqa: E402

PICTURES, SCALE = 512, 4                    # one round of the ride


def main():
    os.environ["SF_MESEN_CORE"] = sffx_core.core_path()     # before the harness binds one
    from machine import Machine
    from sffx.screen import screen
    out, build = sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "build")
    m = Machine(str(build / "warden.sfc"))
    pipe = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb24", "-s", "256x224", "-framerate", "30", "-i", "-",
         "-vf", f"scale={256 * SCALE}:{224 * SCALE}:flags=neighbor", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "18",
         "-preset", "veryfast", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for _ in range(PICTURES):
        m.advance(2)                        # a picture is up for two display frames
        pipe.stdin.write(screen(m).tobytes())
    pipe.stdin.close()
    m.close()
    raise SystemExit(pipe.wait())


if __name__ == "__main__":
    main()
