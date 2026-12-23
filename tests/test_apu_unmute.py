"""runtime: ~35 s - lockstep only.

The console plays MSU-1 sound only when the S-DSP is OFF MUTE (docs/104 §9):
FLG bit 6 also silences the cartridge's sound input, it is SET at reset, and
no emulator models that. So a recording proves nothing here; these tests read
the DSP registers.

  * last_light and msu1_fmv_demo, from power-on: mute off, voices in reset,
    echo writes off, all four volumes 0, while the film plays, after it has
    started again, and (last_light) on its checks page;
  * the sound CPU is back in its boot loader, ready for another program;
  * CONTROL: the same ROM with the call taken out fails that check, on every
    power-on tried;
  * a sound CPU that never answers, at each kind of wait, does not hang the
    film;
  * the build refuses MSU-1 sound with nobody to unmute the console, and
    refuses `apu_unmute` beside the sound driver.
"""
import json
import shutil
import sys
from pathlib import Path

import pytest

from conftest import run_make

SUPERFORGE = Path(__file__).resolve().parent.parent
for d in ("vendor", "tools", "allocator"):
    sys.path.insert(0, str(SUPERFORGE / d))

from machine import Machine, MemoryType as T  # noqa: E402
from allocate import AllocationError, allocate  # noqa: E402
from schemas import (load_feature, load_manifest, load_state,  # noqa: E402
                     load_substrate)
import gen_msu1 as g  # noqa: E402
import msu1_video8 as v8  # noqa: E402

N = 8                                    # pictures in the synthetic film
GAMES = {"last_light": "ll", "msu1_fmv_demo": "mfd"}
MUTE = 0x40
OPEN = 0xA0                              # voices in reset, echo writes off
VOLUMES = (0x0C, 0x1C, 0x2C, 0x3C)       # MVOL L/R, EVOL L/R (fullsnes)
FLG = 0x6C
# The emulator starts the DSP with RANDOM registers, not the console's FLG =
# $E0, so "bit 6 is clear" can pass by luck on a ROM that writes nothing.
# Every check is on the exact five values, over several power-ons.
SEEDS = (0x5F0426, 1, 0xBEEF, 0x123456)


def _sym(sub, name):
    j = json.loads((SUPERFORGE / "build" / sub / "symbol_map.json").read_text())
    return next(p["start"] for p in j["scenes"]["film"]["placements"]
                if p["sym"] == name)


@pytest.fixture(scope="module")
def films(tmp_path_factory):
    out = {}
    recs = v8.encode_stream([v8.fixture_picture(k, N) for k in range(N)])
    for game in GAMES:
        r = run_make(game)
        assert r.returncode == 0, f"make {game} failed:\n{r.stdout}\n{r.stderr}"
        d = tmp_path_factory.mktemp(game)
        shutil.copy(SUPERFORGE / "build" / f"{game}.sfc", d)
        v8.write_file(d / f"{game}.msu", recs, recs)
        g.write_pcm(d / f"{game}-1.pcm", *v8.fixture_track(0.3, [0.0]))
        out[game] = d / f"{game}.sfc"
    return out


@pytest.fixture(autouse=True)
def hand_back_the_core():
    yield
    Machine.close_current()


def _shown(m, game):
    return m.read_u16(T.SnesWorkRam, _sym(GAMES[game], "ES_FV2_SHOWN"))


def _dsp(m):
    d = m.read_bytes(T.SpcDspRegisters, 0, 128)
    return d[FLG], [d[r] for r in VOLUMES]


def _open(m, when):
    flg, vol = _dsp(m)
    assert not flg & MUTE, f"{when}: FLG ${flg:02X}: the console is MUTED"
    assert (flg, vol) == (OPEN, [0, 0, 0, 0]), f"{when}: FLG ${flg:02X}, volumes {vol}"


@pytest.mark.parametrize("seed", SEEDS)
def test_every_power_on_ends_with_the_same_five_values(films, seed):
    _open(Machine(str(films["last_light"]), seed=seed).advance(30), f"seed {seed:#x}")


@pytest.mark.parametrize("game", list(GAMES))
def test_the_console_is_off_mute_whenever_the_film_plays(films, game):
    m = Machine(str(films[game]))
    m.run_until(lambda q: _shown(q, game) == 0, 60)
    _open(m, "first picture")
    m.run_until(lambda q: _shown(q, game) == N - 1, 60)
    _open(m, "last picture")
    if game == "last_light":
        m.run_until(lambda q: _shown(q, game) == 0, 200)
        _open(m, "after the loop")
        m.advance(60, pad1={"select": True})
        _open(m, "the checks page")
    else:
        m.advance(260)                   # its status screen
        _open(m, "the status screen")


def test_the_sound_cpu_is_left_in_its_boot_loader(films):
    """Read from sound RAM (a debugger read of $2140 returns 0). The jump to
    $FFC0 stores that address at $0000/$0001; the loader, starting again,
    clears $0001-$00EF and leaves $0000. Only the two together give C0 00."""
    m = Machine(str(films["last_light"])).advance(30)
    ram = m.read_bytes(T.SpcRam, 0, 0xF0)
    assert ram[0] == 0xC0 and not any(ram[1:]), ram[:8].hex()


def _call_site(rom):
    """The `jsr apu_unmute` in MAIN: found through the routine's own bytes
    (sep #$20 / jsr apu_ready / bcs / ldx #0 / lda #$F2 / sta $2142)."""
    at = [i for i in range(len(rom) - 20)
          if rom[i:i + 3] == b"\xE2\x20\x20" and rom[i + 5] == 0xB0
          and rom[i + 7:i + 15] == b"\xA2\x00\x00\xA9\xF2\x8D\x42\x21"]
    assert len(at) == 1, at
    jsr = b"\x20" + (0x8000 + at[0]).to_bytes(2, "little")
    assert rom.count(jsr) == 1
    return at[0], rom.index(jsr)


def _planted(films, tmp_path, name, edit, seed=SEEDS[0]):
    src = films["last_light"]
    rom = bytearray(src.read_bytes())
    edit(rom)
    d = tmp_path / name
    d.mkdir()
    for ext in (".msu", "-1.pcm"):
        shutil.copy(str(src)[:-4] + ext, d)
    (d / "last_light.sfc").write_bytes(rom)
    return Machine(str(d / "last_light.sfc"), seed=seed)


@pytest.mark.parametrize("seed", SEEDS)
def test_control_without_the_call_the_check_fails(films, tmp_path, seed):
    def nop(rom):
        i = _call_site(bytes(rom))[1]
        rom[i:i + 3] = b"\xEA\xEA\xEA"
    m = _planted(films, tmp_path, "nocall", nop, seed)
    m.run_until(lambda q: _shown(q, "last_light") == 3, 60)
    with pytest.raises(AssertionError):
        _open(m, "the control")


@pytest.mark.parametrize("wait", ["ready", "echo"])
def test_a_silent_sound_cpu_does_not_hang_the_film(films, tmp_path, wait):
    """The compare is made to look for an answer that never comes."""
    def deaf(rom):
        i = _call_site(bytes(rom))[0]
        old, new = {"ready": (b"\xAD\x41\x21\xC9\xBB", b"\xAD\x41\x21\xC9\xBC"),
                    "echo": (b"\x8D\x40\x21\xA0\x00\x00\xCD\x40\x21",
                             b"\x8D\x40\x21\xA0\x00\x00\xCD\x43\x21")}[wait]
        k = bytes(rom).index(old, i, i + 200)
        rom[k:k + len(old)] = new
    m = _planted(films, tmp_path, wait, deaf)
    m.run_until(lambda q: _shown(q, "last_light") == N - 1, 120)
    with pytest.raises(AssertionError):
        _open(m, "nothing was sent")     # the plant did stop the routine


# -- the build ------------------------------------------------------------------

def _allocate(tmp_path, drop=(), add=()):
    sub = load_substrate(SUPERFORGE / "allocator" / "substrate.toml")
    game = SUPERFORGE / "game" / "last_light"
    text = (game / "game.toml").read_text()
    for f in drop:
        text = text.replace(f', "{f}"', "")
    for f in add:
        text = text.replace('"apu_unmute"]', f'"apu_unmute", "{f}"]')
    p = tmp_path / "game.toml"
    p.write_text(text)
    feats = {}
    for t in (SUPERFORGE / "engine" / "features").glob("*/feature.toml"):
        f = load_feature(t, sub)
        feats[f.name] = f
    return allocate(sub, feats, load_state(game / "state.toml"), load_manifest(p))


def test_the_game_as_written_is_accepted(tmp_path):
    assert _allocate(tmp_path).spc_owner[0] == "apu_unmute"


def test_msu1_sound_with_nobody_to_unmute_is_refused(tmp_path):
    with pytest.raises(AllocationError) as e:
        _allocate(tmp_path, drop=["apu_unmute"])
    msg = str(e.value)
    assert "SILENCE" in msg and "`apu_unmute`" in msg and "`audio`" in msg


def test_apu_unmute_beside_the_sound_driver_is_refused(tmp_path):
    with pytest.raises(AllocationError) as e:
        _allocate(tmp_path, add=["audio"])
    assert "SPC RAM occupancy contention" in str(e.value)
