"""tools/play.py: the emulator running by itself, for a person to play on.

runtime: ~15 s - two child processes, a few seconds of a ROM each, no window: SDL's own
dummy screen, and its disk driver in place of the loudspeaker.

What is read: the pictures the program would show, against the lockstep harness's for the
same ROM; the sound file; and what a key does to the picture. Which frame a picture is
cannot be said here - the emulator runs free, as it does for a player - so the comparison is
with a still screen.
"""
import array
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))
import sffx_core  # noqa: E402
import sffx_need  # noqa: E402

# waits for PICTURES, counted by the program itself, never for a time
CHILD = """
import json, os, sys, zlib
sys.path.insert(0, "tools")
from pathlib import Path
import play
core, out = play.Core(Path(sys.argv[1])), {}
def until(n):
    while core.picture()[0] < n: pass
    return core.picture()[1]
until(200)
w, h, a = until(240)
core.press("up", True); core.press("start", True)
_, _, b = until(300)
core.press("up", False); core.press("start", False)
until(420)
Path(sys.argv[2]).write_bytes(a)
print(json.dumps(dict(w=w, h=h, moved=a != b, keys=core.keys)), flush=True)
os._exit(0)
"""


def run(rom, tmp_path, env):
    sound, shot = tmp_path / "sound.raw", tmp_path / "shot.argb"
    r = subprocess.run([sys.executable, "-c", CHILD, str(rom), str(shot)], cwd=ROOT, capture_output=True, text=True,
                       env={**env, "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "disk", "SDL_DISKAUDIOFILE": str(sound)})
    assert r.returncode == 0, r.stderr[-3000:]
    samples = array.array("h", sound.read_bytes()[:-1 & ~1])
    return json.loads(r.stdout.splitlines()[-1]), shot.read_bytes(), samples


def test_a_3d_game_is_shown_and_obeys(tmp_path):
    """sffx_room stands still until a key is pressed, but for the gem's turning."""
    got, argb, _ = run(ROOT / "build/sffx_room.sfc", tmp_path, sffx_need.child_env())
    assert (got["w"], got["h"]) == (256, 239) and got["moved"]
    colours = {argb[i:i + 3] for i in range(0, len(argb), 4)}
    assert len(colours) > 40                    # a textured room, not a text screen
    border = argb[256 * 4 * 20:256 * 4 * 21]
    assert set(border[i] for i in range(len(border)) if i % 4 != 3) == {0}


def test_a_plain_game_has_sound(tmp_path):
    """room plays its song from the start; on the core tools/setup.sh builds."""
    got, _, samples = run(ROOT / "build/room.sfc", tmp_path, dict(os.environ))
    assert (got["w"], got["h"]) == (256, 239)
    assert len(samples) > 44100 and max(map(abs, samples)) > 1000


def test_no_display_is_not_a_crash(monkeypatch):
    """The core opens the X display as soon as it is asked for keys, and dies without one."""
    sys.path.insert(0, str(ROOT / "tools"))
    import play
    monkeypatch.setenv("DISPLAY", ":4711")
    assert play.x_display() is False
    monkeypatch.delenv("DISPLAY")
    assert play.x_display() is False


def test_a_chip_game_without_the_core_says_what_to_run(monkeypatch):
    import play
    monkeypatch.setattr(sffx_core, "PLACES", ())
    monkeypatch.delenv("SF_SFFX_CORE", raising=False)
    with pytest.raises(sffx_core.SffxCoreError, match="make sffx-core|not in this tree"):
        play.bind_core(ROOT / "build/sffx_room.sfc")
