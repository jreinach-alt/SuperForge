"""runtime: ~1 min — four ROMs, each broken on every GP-DMA it fires.

No GP-DMA on a channel the hardware errata refuse (docs/01, "Erratum: GP-DMA on
channel 5"), read from the DMA CONTROLLER: every $420B write of the MSU-1 video
players and of the SuperFX + MSU-1 ROM, with the registers of each channel it
started. The allocator and no_literals say the same thing about declarations
and source text (tests/test_gp_dma_errata.py); this says it about what ran.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import run_make

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "allocator"))
from schemas import load_substrate  # noqa: E402

BUILD = SUPERFORGE / "build"
REFUSED = set(load_substrate(SUPERFORGE / "allocator/substrate.toml").gp_dma_refused)
MSU_PORT = [0x00, 0x2001]               # the chip's data port, bank and address
VMDATAL = 0x18

# rom: how its side files are made, the fires to stop at, the frames to watch,
# the fires that must be seen at least, and how many different channels must be
# seen streaming the data port (tiles and palettes). The film fires 7 a picture
# and the test film has 16. gsu_msu_proof is watched through its last scene
# change: ~700 frames of two copies each, then the film.
CASES = {
    "msu1_demo": ("fixtures", 300, 1200, 300, 2),
    "msu1_fmv_demo": ("fixtures8", 300, 300, 112, 2),
    "gsu_msu_proof": ("proof", 4000, 950, 1500, 2),
}


def _run(rom, fires, frames):
    r = subprocess.run(
        [sys.executable, str(SUPERFORGE / "tests" / "mdmaen_probe.py"),
         json.dumps(dict(rom=str(rom), fires=fires, max_frames=frames))],
        capture_output=True, text=True, cwd=str(SUPERFORGE), timeout=900)
    line = next((x for x in r.stdout.splitlines() if x.startswith("SFMDM ")), None)
    if line is None:
        pytest.fail(f"probe failed:\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    return json.loads(line[len("SFMDM "):])


def _side_files(kind, d, base):
    tool = {"fixtures": ["gen_msu1.py", "fixtures"],
            "fixtures8": ["gen_msu1.py", "fixtures8"],
            "proof": ["gen_gsu_msu_proof.py", "fixtures"]}[kind]
    r = subprocess.run([sys.executable, str(SUPERFORGE / "tools" / tool[0]),
                        tool[1], str(d), base],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("rom", list(CASES))
def test_no_refused_channel_is_ever_fired(rom, tmp_path):
    kind, fires, frames, least, streams = CASES[rom]
    m = run_make(rom)
    assert m.returncode == 0, f"make {rom} failed:\n{m.stdout}\n{m.stderr}"
    shutil.copy(BUILD / f"{rom}.sfc", tmp_path / f"{rom}.sfc")
    _side_files(kind, tmp_path, rom)
    out = _run(tmp_path / f"{rom}.sfc", fires, frames)
    print(f"\n{rom}: {out['fired']} GP-DMAs in {out['frames']} frames")
    for mask, chans, n in out["seen"]:
        print(f"  ${mask:02X} x{n}: " + ", ".join(
            f"ch{c} DMAP ${dm:02X} -> $21{bb:02X} from ${bk:02X}"
            + (f":{at:04X} fixed" if at >= 0 else "")
            for c, dm, bb, bk, at in chans))
    assert out["fired"] >= least, f"only {out['fired']} fires seen"
    used = {c for _, chans, _ in out["seen"] for c, *_ in chans}
    assert not used & REFUSED, f"GP-DMA on refused channel(s) {used & REFUSED}"
    port = {c for _, chans, _ in out["seen"]
            for c, dm, bb, bk, at in chans if [bk, at] == MSU_PORT}
    assert len(port) == streams, \
        f"data-port streams on channels {sorted(port)}, expected {streams}"


def test_the_probe_sees_a_channel_5_fire(tmp_path):
    """The control: gsu_copytest exists to fire channel 5 (tests 5 and 6). A
    probe that could not see one would pass everything above."""
    m = run_make("gsu_copytest")
    assert m.returncode == 0, m.stdout + m.stderr
    shutil.copy(BUILD / "gsu_copytest.sfc", tmp_path / "ct.sfc")
    # its own emulator home: the ROM saves its result in battery RAM and shows
    # it at the next boot instead of running, so a kept .srm would fire nothing
    home = tmp_path / "home"
    home.mkdir()
    r = subprocess.run(
        [sys.executable, str(SUPERFORGE / "tests" / "mdmaen_probe.py"),
         json.dumps(dict(rom=str(tmp_path / "ct.sfc"), fires=4000,
                         max_frames=4000, until=sorted(REFUSED)[0]))],
        capture_output=True, text=True, cwd=str(SUPERFORGE), timeout=900,
        env=dict(os.environ, SF_MESEN_HOME=str(home)))
    line = next((x for x in r.stdout.splitlines() if x.startswith("SFMDM ")), None)
    assert line, r.stdout[-2000:] + r.stderr[-2000:]
    out = json.loads(line[len("SFMDM "):])
    used = {c for _, chans, _ in out["seen"] for c, *_ in chans}
    assert REFUSED <= used, f"channels seen: {sorted(used)}"
