"""engine/features/big_sprites and its art: what is on the screen is the picture in the PNG.

runtime: ~15 s (one ROM built from tests/fixtures/big_sprites, ~500 frames run).

  * tools/big_sprites.py: every frame read back through the directory; a wrong strip refused;
  * the console: each slot's tiles in VRAM are the strip's for the frame the slot says it holds,
    through more than one full turn, so mirrored and unmirrored angles alike;
  * the screen: every object's box, pixel for pixel, against the PNG, its palette and its anchor.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "vendor"), str(ROOT / "tools"), str(ROOT / "art" / "turntable")]
from machine import Machine, MemoryType  # noqa: E402  (before numpy)
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from PIL import Image  # noqa: E402
import big_sprites as BS  # noqa: E402
import rig  # noqa: E402

FRAMES = ROOT / "art" / "turntable" / "frames"
W, V = MemoryType.SnesWorkRam, MemoryType.SnesVideoRam
N, NONE = 6, 0xFFFF
SLOT_TILE = [0, 8, 96, 104, 256, 264]
SKY = (12, 14, 18)


@pytest.fixture(scope="module")
def strips():
    return [np.asarray(Image.open(FRAMES / f"pico_t{t}.png")) for t in range(rig.N_TIERS)]


@pytest.fixture(scope="module")
def game(tmp_path_factory):
    d = tmp_path_factory.mktemp("bsp")
    r = subprocess.run(["/bin/sh", str(ROOT / "tests/fixtures/big_sprites/build.sh"), str(d)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    found = {}

    def walk(o):
        if isinstance(o, dict):
            if "sym" in o:
                found[o["sym"]] = o["start"]
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(json.loads((d / "symbol_map.json").read_text()))
    return d / "big_sprites.sfc", found


def picture(strips, fid):
    """The strip's pixels for a frame id, as the screen shows them."""
    t, a = fid >> 8, fid & 0x7F
    w = rig.TIERS[t][0]
    px = strips[t][:, a * w:(a + 1) * w]
    return px[:, ::-1] if fid & 0x80 else px


def held(m, sym):
    """[(frame id the slot holds, screen x, screen y)] and the slot whose tiles only go out
    in the next VBlank (None: nothing is staged)."""
    b = m.read_bytes(W, sym["ES_BSP_CS"], 84)
    w = [b[i] | b[i + 1] << 8 for i in range(0, 84, 2)]
    up = m.read_bytes(W, sym["ES_BSP_DP"], 8)          # rows, source, bank, VRAM word
    at = (up[6] | up[7] << 8) - sym["ES_V_BSP_CHR"]
    return [(w[i], w[12 + i], w[18 + i]) for i in range(N)], SLOT_TILE.index(at // 16) if up[0] else None


def test_the_converter_refuses_a_strip_that_is_not_right(tmp_path):
    for t in range(rig.N_TIERS):
        im = Image.open(FRAMES / f"pico_t{t}.png")
        if t == 3:
            px = np.asarray(im).copy()
            px[:, 5 * 32:6 * 32] = 0
            im2 = Image.fromarray(px, "P")
            im2.putpalette(im.getpalette())
            im = im2
        im.save(tmp_path / f"pico_t{t}.png")
    with pytest.raises(BS.Bad, match="frame 5 touches no pixel"):
        BS.convert(tmp_path, ["pico"])
    with pytest.raises(BS.Bad, match="missing"):
        BS.convert(tmp_path, ["nobody"])


def test_every_slot_holds_the_strips_tiles_all_the_way_round(game, strips):
    rom, sym = game
    seen = set()
    with Machine(str(rom)) as m:
        m.advance(60)
        for _ in range(45):
            m.advance(9)
            objs, staged = held(m, sym)
            for i, (fid, _, _) in enumerate(objs):
                assert fid != NONE, i
                if i == staged:
                    continue
                t = fid >> 8
                bw, bh, _ = rig.TIERS[t]
                px = picture(strips, fid & ~0x80)
                want = np.frombuffer(BS.tiles_4bpp(px), np.uint8).reshape(bh // 8, bw // 8 * 32)
                base = sym["ES_V_BSP_CHR"] * 2 + SLOT_TILE[i] * 32
                for row in range(bh // 8):
                    got = m.read_bytes(V, base + row * 512, bw // 8 * 32)
                    assert bytes(got) == want[row].tobytes(), f"object {i}, frame {fid:04X}, tile row {row}"
                seen.add((i, fid & 0x7F, fid >> 7 & 1))
    assert {f for _, _, f in seen} == {0, 1} and len({a for i, a, _ in seen if i == 0}) > 15, sorted(seen)


def test_the_screen_shows_the_strips(game, strips, tmp_path):
    rom, sym = game
    pal = BS.load_indexed(FRAMES / "pico_t0.png", 64 * rig.N_ANGLES, 48)[1]
    with Machine(str(rom)) as m:
        for shot in (100, 40, 77, 90):
            m.advance(shot - 4)
            recent = []
            for _ in range(4):
                m.advance(1)
                recent.append(held(m, sym)[0])
            png = m.take_screenshot(str(tmp_path / f"{shot}.png"))
            im = np.asarray(Image.open(png).convert("RGB")).astype(int)
            top = (im.shape[0] - 224) // 2 if im.shape[0] != 224 else 0
            im = im[top:top + 224] >> 3
            for i in range(N):
                ok = []
                for objs in recent:
                    fid, x, y = objs[i]
                    ax, ay = rig.anchor(fid >> 8)
                    px = picture(strips, fid)
                    want = np.where(px[..., None] > 0, np.array(pal)[px] >> 3, SKY)
                    x0, y0 = x - ax, y - ay - 1         # (line 1 is the first the screen shows)
                    box = im[y0:y0 + px.shape[0], x0:x0 + px.shape[1]]
                    ok.append(int((box != want).any(-1).sum()))
                assert min(ok) == 0, f"shot {shot}, object {i}: {ok} pixels differ from its strip"
