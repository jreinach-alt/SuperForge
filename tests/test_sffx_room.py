"""sffx_room, the smallest game on the SuperForge FX chip (docs/notes/sffx.md) - and the test to
copy with it.

runtime: ~30 s on an idle machine - one run of 25 s of the game in a child process on the emulator core with
the chip (`make sffx-core`), and the chip's reference model for five pictures. Without the
core the tests that need it skip and say so (tests/sffx_need.py).

What is read: the display lists out of cart RAM, VRAM and CGRAM of the pictures on the
frame they went up, a screenshot, the text line's and the result screen's tilemaps, and
the emulator's log of every job.
"""
import csv
import json
import math
import pickle
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "tools"), str(ROOT / "tests")]
import mesen_runner  # noqa: E402,F401  (before numpy: its loader note)
import gen_sffx_room as gen  # noqa: E402
import sffx_need  # noqa: E402
import sffx_probe  # noqa: E402
from sffx import dl  # noqa: E402

ROM, MAP = ROOT / "build/sffx_room.sfc", ROOT / "build/sfxr"
STATE = ("yaw", "x", "z", "gems", "place")


def run(out, script, **spec):
    """Plays the ROM: script is [[display frames, {button: true}], ...]. -> what
    sffx_probe.py wrote down, with the emulator's line for every job of the chip."""
    out.mkdir(exist_ok=True)
    spec = {**dict(rom=str(ROM), map=str(MAP), out=str(out), script=script, keep=[]), **spec}
    code = f"import sys; sys.argv[1:] = [sys.stdin.read()]; import sffx_probe as p; p.FLY = {STATE}; p.main()"
    r = subprocess.run([sys.executable, "-c", code], input=json.dumps(spec), cwd=ROOT / "tests", text=True,
                       capture_output=True, env=sffx_need.child_env(SFX_LOG=out / "jobs.csv"))
    assert r.returncode == 0, r.stderr[-3000:]
    got = pickle.loads((out / "run.pickle").read_bytes())
    log = out / "jobs.csv"
    got["jobs"] = list(csv.DictReader(log.open())) if log.exists() else []
    return got


def signed(v):
    return v - 0x10000 * (v >> 15)


def pilot(gems, pictures):
    """A player: the pad for each picture, by the game's own arithmetic in Python. Turns
    towards the gem and walks; goes round the block by way of a corner."""
    x, z, yaw, taken, place, pads = 0, gen.START_Z << 8, 0, 0, 0, []
    walk, block, reach = gen.WALK << 8, gen.KEEP << 8, gen.REACH << 8

    def ok(a, b):
        return -walk <= a < walk and -walk <= b < walk and not (-block <= a < block and -block <= b < block)

    def clear(a, b):
        return all(ok(int(x + (a - x) * i / 24), int(z + (b - z) * i / 24)) for i in range(25))
    corners = [(sx * 40 << 8, sz * 40 << 8) for sx in (-1, 1) for sz in (-1, 1)]
    while taken < gems and len(pads) < pictures:
        goal = tuple(v << 8 for v in gen.PLACES[place])
        if not clear(*goal):
            goal = min((c for c in corners if clear(*c)), key=lambda c: math.dist(c, goal) + math.dist(c, (x, z)) / 8)
        want = round(math.atan2(goal[0] - x, goal[1] - z) / (2 * math.pi) * 65536)
        off = signed((want - yaw) & 0xFFFF)
        pad = {}
        if abs(off) >= gen.TURN:
            pad["right" if off > 0 else "left"] = True
            yaw = (yaw + (gen.TURN if off > 0 else -gen.TURN)) & 0xFFFF
        if abs(off) < 4096:
            pad["up"] = True
            s, c = dl.sin(yaw), dl.cos(yaw)
            nx = x + ((s * gen.SPEED) >> 14)
            x = nx if ok(nx, z) else x
            nz = z + ((c * gen.SPEED) >> 14)
            z = nz if ok(x, nz) else z
        gx, gz = (v << 8 for v in gen.PLACES[place])
        if -reach <= x - gx < reach and -reach <= z - gz < reach:
            taken, place = taken + 1, (place + 1) % len(gen.PLACES)
        pads.append((pad, (yaw, x, z, taken)))
    return pads


@pytest.fixture(scope="module")
def game(tmp_path_factory):
    """Boot, stand still for a moment, then all ten gems; the result screen at the end."""
    out = tmp_path_factory.mktemp("room")
    boot = run(out / "boot", [[130, {}]], keep=[40], shoot=[40])        # (a screenshot spends a frame)
    at = [l["frame"] for l in boot["lists"][:40]]                       # which display frame builds which picture
    assert {b - a for a, b in zip(at[8:], at[9:])} == {2}
    n = next(i for i, f in enumerate(at) if f > 40)
    pads = pilot(gen.GEMS, 1500)
    script = [[at[n] - 2, {}]] + [[2, p] for p, _ in pads] + [[90, {}]]
    keep = [n, n + 50, n + 51, n + len(pads) // 2, n + len(pads) - 12]
    assert 40 not in keep
    return dict(run(out / "game", script, keep=keep), first=n, pads=pads, keep=keep, boot=boot, still=out / "boot/picture40.png")


@pytest.fixture(scope="module")
def pictures(game):
    """What the chip's reference model draws for the kept pictures: the frame stores."""
    chip, at = sffx_need.reference(), sffx_probe.symbols(MAP)["ES_X_SFX_LIST_OFS"]
    c, out = chip.Chip(gen.world()[0].rom()), {}
    for n in [0, 40] + game["keep"]:                    # list 0 loads what the chip keeps
        c.ram[at:at + dl.AREA] = (game["boot"] if n == 40 else game)["lists"][n]["area"]
        job = c.run(dl.RAM | at)
        assert job.error == 0 and job.perf["dropped"] == 0
        store = 0x8000 + 0x8000 * (n & 1)
        out[n] = bytes(c.ram[store:store + 0x8000]), chip.picture(c.ram, store, gen.W, gen.H)
    return out


def test_the_game_is_played_as_planned(game):
    """Angle, place and gems after every picture against the same step in Python, through
    walls, the block and all ten gems."""
    assert game["pads"][-1][1][3] == gen.GEMS
    for k, ((_, want), l) in enumerate(zip(game["pads"], game["lists"][game["first"]:])):
        assert (l["yaw"], signed(l["x"]), signed(l["z"]), l["gems"]) == want, f"picture {k}"


def test_the_lists_are_the_generators(game):
    """Every display list, byte for byte, against gen.picture: which is what
    tools/sffx/sweep.py looks at, so the sweep looks at the game's own pictures."""
    at, ram = gen.world()[1], sffx_probe.symbols(MAP)["ES_X_SFX_LIST_OFS"]
    done = [l for l in game["lists"] if l["area"] is not None]
    assert len(done) > len(game["pads"])
    for n, l in enumerate(done):
        c, m = gen.picture(at, signed(l["x"]), signed(l["z"]), l["yaw"], l["place"] // 4, n, ram).close()
        assert l["area"][:len(c)] == c, f"picture {n}: commands"
        assert l["area"][dl.MTX_AT:dl.MTX_AT + len(m)] == m, f"picture {n}: matrices"


def test_no_view_is_too_full():
    """Every place, every direction, on the reference model (coarser than the tool's own)."""
    sffx_need.reference_dir()
    from sffx import sweep
    views, _ = sweep.run("sffx_room", step=66, turns=8)
    assert len(views) >= 64 and views[0][2]["lost"] == 0, views[0]
    assert views[0][0] < 0.8, f"nearly full: {views[0]}"


def test_video_memory_holds_the_references_pictures(game, pictures):
    """VRAM and CGRAM of a picture, on the frame it goes up, are byte for byte what the
    reference model makes of the list the game wrote."""
    assert sorted(game["shown"]) == sorted(game["keep"])
    for n in game["keep"]:
        store, seen = pictures[n][0], game["shown"][n]
        assert seen["tiles"] == store[:32256] and seen["cgram"] == store[32256:], f"picture {n}"
    assert len({game["shown"][n]["tiles"] for n in game["keep"]}) == len(game["keep"])


def test_the_screen_shows_it(game, pictures):
    """The screenshot, pixel for pixel: the picture at its place, under the text line, and
    black round it."""
    from PIL import Image
    im = Image.open(game["still"]).convert("RGB")
    assert im.size == (256, 239)
    pal = pictures[40][0][32256:]
    rgb = [bytes((c << 3 | c >> 2) for c in (w & 31, w >> 5 & 31, w >> 10 & 31))
           for w in (int.from_bytes(pal[i:i + 2], "little") for i in range(0, 512, 2))]
    left, top, right, bottom = 16, 7 + 40, 240, 7 + 184     # 224 lines stand in the middle of 239
    want = b"".join(rgb[p] for row in pictures[40][1][8:] for p in row)
    assert im.crop((left, top + 8, right, bottom)).tobytes() == want
    for box in ((0, 0, 256, top), (0, bottom, 256, 239), (0, top, left, bottom), (right, top, 256, bottom)):
        assert set(im.crop(box).tobytes()) == {0}, box


def test_thirty_pictures_a_second(game):
    """A new picture every second display frame for the whole game, no job cut short, late
    or beside a write to cart RAM."""
    rows = [r for r in game["rows"] if "shown" in r and 30 < r["shown"] < game["first"] + len(game["pads"]) - 4]
    pace = {2 * r["shown"] - r["frame"] for r in rows}
    assert len(rows) > 1000 and max(pace) - min(pace) == 1
    assert rows[-1]["diag"][3:6] == [0, 0, 0] and rows[-1]["prob"] == 0
    assert len(game["jobs"]) > len(game["pads"])
    for j in game["jobs"]:
        assert not any(int(j[k]) for k in ("error", "dropped", "busy_writes", "early_writes", "early_go", "rom_past")), j


def words(raw, space):
    """A tilemap as text; space: the tile number of a space."""
    cells = [(int.from_bytes(raw[i:i + 2], "little") & 0x3FF) - space for i in range(0, 2048, 2)]
    return "".join(chr(c + 32) if 0 <= c < 64 else " " for c in cells)


def test_the_words_on_the_screen(game):
    assert "GEMS 00 OF 10" in words(game["boot"]["end"]["hud"], 2 * 344)
    assert "GEMS 10 OF 10" in words(game["end"]["hud"], 2 * 344)
    assert "ALL TEN GEMS FOUND" in words(game["end"]["text"], 0)


def test_without_the_chip_it_says_so(tmp_path):
    """The same program on a cart whose header does not name the chip."""
    plain = tmp_path / "plain.sfc"
    b = bytearray(ROM.read_bytes())
    b[0x7FBF] = b[0x7FD6] = 0
    plain.write_bytes(b)
    got = run(tmp_path / "none", [[90, {"start": True}], [10, {}]], rom=str(plain))
    text = words(got["end"]["text"], 0)
    assert "NO SUPERFORGE FX CHIP" in text and "FPGA_SFFX.BI3" in text and got["jobs"] == []
