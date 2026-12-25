"""The IRONWORKS sound bank, read off the S-DSP in the emulator.

A bare player ROM (tools/iwf_sound/player) is linked from the committed export, so what
is tested is what a game links. Test surface: ENVX and VOL of the eight voices.
  - every effect sounds on voice 6 or 7, ends, and leaves both to the music;
  - the Warden's second phase: voices 5-7 are silent under SET_MUSIC_CHANNELS $1F and
    sound under $FF;
  - an effect queued with a pan leans to that side.
"""
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "tools" / "iwf_sound")]
from machine import Machine, MemoryType          # noqa: E402  (before numpy)
import count                                     # noqa: E402

AUDIO = ROOT / "assets" / "audio_iwf"
W, DSP = MemoryType.SnesWorkRam, MemoryType.SpcDspRegisters
SFX, PAN, SONG, CMD, READY = 0x200, 0x201, 0x202, 0x203, 0x208
CHANNELS, TIMER = 12, 14
ENUM = (AUDIO / "export" / "tad_audio_enums.inc").read_text().split(".enum SFX")[1]
IDS = {n: int(i) for n, i in re.findall(r"^  (\w+) = (\d+)", ENUM, re.M)}


@pytest.fixture(scope="module")
def rom(tmp_path_factory):
    d = tmp_path_factory.mktemp("iwf")
    player = ROOT / "tools" / "iwf_sound" / "player"
    exp = AUDIO / "export"
    subprocess.run(["ca65", "-I", str(ROOT / "vendor" / "tad"), "-o", str(d / "p.o"), str(player / "player.asm")], check=True)
    subprocess.run(["ca65", "--bin-include-dir", str(exp), "-o", str(d / "d.o"), str(exp / "tad_audio_data.asm")], check=True)
    subprocess.run(["ld65", "-C", str(player / "player.cfg"), "-o", str(d / "p.sfc"), str(d / "p.o"), str(d / "d.o")], check=True)
    return d / "p.sfc"


def load(rom, song):
    m = Machine(str(rom))
    ready = lambda k: k.read_byte(W, READY) == 1
    m.run_until(ready, 900, "the first song")
    if song != 1:
        m.write_byte(W, SONG, song)
        m.run_until(lambda k: not ready(k), 60, "the load")
        m.run_until(ready, 900, "the song")
    return m


def voice(m, v):
    r = m.read_bytes(DSP, v * 16, 10)
    return r[8], r[0], r[1]                      # envelope, left, right


def test_every_channel_is_as_long_as_the_others():
    for mml in sorted((AUDIO / "mml").glob("*.mml")):
        _, d = count.lengths(mml)
        assert len(set(d.values())) == 1, (mml.name, d)


def test_every_effect_sounds_and_ends(rom):
    m, bad = load(rom, 0), []
    for name, i in IDS.items():
        m.write_bytes(W, SFX, bytes([i, 64]))
        loud, quiet = 0, 0
        for _ in range(220):
            m.advance(1)
            now = max(voice(m, v)[0] * max(voice(m, v)[1:]) for v in (6, 7))
            loud, quiet = max(loud, now), 0 if now else quiet + 1
            if loud and quiet > 14:
                break
        if loud < 127 * 5 or quiet <= 14:
            bad.append((name, loud, quiet))
    m.close()
    assert not bad


def test_pan_leans(rom):
    m = load(rom, 0)
    for pan, side in ((20, 1), (108, -1)):
        m.write_bytes(W, SFX, bytes([IDS["burst"], pan]))
        m.run_until(lambda k: max(voice(k, v)[0] for v in (6, 7)) > 60, 30, "the effect")
        _, left, right = max(voice(m, v) for v in (6, 7))
        assert (left - right) * side > 10, (pan, left, right)
        m.advance(60)
    m.close()


def test_the_wardens_second_phase(rom):
    m = load(rom, 2)
    m.write_bytes(W, CMD, bytes([CHANNELS, 0x1F, 0]))

    def heard(frames):
        seen = [0] * 8
        for _ in range(frames):
            m.advance(1)
            r = m.read_bytes(DSP, 0, 128)
            for v in range(8):
                seen[v] += r[v * 16 + 8] > 0 and max(r[v * 16], r[v * 16 + 1]) > 0
        return seen
    first = heard(600)
    assert all(first[:5]) and first[5:] == [0, 0, 0], first
    m.write_bytes(W, CMD, bytes([CHANNELS, 0xFF, 0]))
    m.advance(2)
    m.write_bytes(W, CMD, bytes([TIMER, 92, 0]))
    m.advance(2)
    second = heard(600)
    assert all(second), second
    m.close()
