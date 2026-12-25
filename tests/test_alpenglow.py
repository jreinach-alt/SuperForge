"""alpenglow: "the last mail of the day", the whole film in the emulator.

The ground is one streamed way; every picture is known in advance. So the test is the film:
each picture that comes on screen is compared with the plan it was made from - VRAM's cells and
tiles with the painted world, the matrix and the scroll with the camera, CGRAM with the hour."""
import json
import os
import subprocess
import sys

import pytest

from film_probe import BUILD, CG, OAM, V, Expect, Machine, Probe, ROOT, dearest, np, view_on_screen

import cast as K
import color as C
import ground as G
import rehearse as H
import scene_ref as S
from sprites import planar

ROM = BUILD / "alpenglow.sfc"
UPTO = int(os.environ.get("AG_UPTO", "99999"))      # a shorter look while working on it


SCREENS = 40, 30                                    # ... and the whole screen in every 40th, when the hour's palettes are all up


def compare_screen(a, st, p, path):
    """The picture a player sees, with the one the rehearsal composes: how many of its dots differ by more
    than a shade, and where the most of them are."""
    from PIL import Image
    a.m.take_screenshot(str(path))
    im = np.asarray(Image.open(path).convert("RGB")).astype(int)
    assert im.shape[1] == 256, ("picture", p, "a line in high resolution")
    im = im[(im.shape[0] - 224) // 2:][:224]
    want = st.picture(p)[0].astype(int)
    off = np.abs(im - want).max(2) > 12
    rise = S.land_edge(st.tilt(p)[1])[0]                  # (leaning, the ground begins so much higher)
    far = int(off[21:90 + round(st.f.nose[p]) - rise].sum())     # the panorama, and what stands before it: no likeness there
    return int(off[21:201].sum()), np.argsort(-off.sum(1))[:3].tolist(), far


SOME = 9                                            # solids and sprites are compared in every 9th picture


def compare_solids(a, st, p):
    """What the chip drew for picture p - the tiles it used, its sprite list - with the rehearsal's."""
    tiles, ents, info = st.solids(p)
    vram, oam, out = a.m.read_bytes(V, a.chr, 288 * 32), a.m.read_bytes(OAM, 0, 544), []
    want = np.frombuffer(planar(np.asarray(tiles)[:288].astype(int), 4), np.uint8).reshape(-1, 32)
    have = np.frombuffer(vram, np.uint8).reshape(-1, 32)
    used = {t for x, y, w, big in ents if w >> 9 & 7 in (0, 3, 4) and (w & 0x1FF) < 288 for t in ([w & 0x1FF] if not big else [(w & 0x1FF) + q for q in (0, 1, 16, 17)])}
    if (bad := [t for t in sorted(used) if (want[t] != have[t]).any()]):
        out.append((p, "tiles", bad[:6]))
    if a.u16("US_TITLE"):                                 # (its letters go out by the console's frames, not the film's)
        return out
    for i in range(128):
        x, y, w = oam[4 * i] | (oam[512 + i // 4] >> 2 * (i % 4) & 1) << 8, oam[4 * i + 1], oam[4 * i + 2] | oam[4 * i + 3] << 8
        big = oam[512 + i // 4] >> 2 * (i % 4) + 1 & 1
        e = ents[i] if i < len(ents) else None
        if e is None:
            if y != S.HIDE:
                out.append((p, "a sprite too many", i, x, y, hex(w)))
                break
        elif (x, y, w, big) != (e[0] & 511, e[1] & 255, e[2], e[3]):
            out.append((p, "sprite", i, (x, y, hex(w), big), (e[0], e[1], hex(e[2]), e[3])))
            break
    return out


@pytest.fixture(scope="module")
def film(tmp_path_factory):
    """Once from the beginning to the end; what every picture had to say."""
    a = Probe()
    e = Expect(a)
    r = dict(seen=0, cells=[], wrong=[], own=0, views=[], order=[], colours=[], n=a.f.n)
    r.update(solids=[], compared=0, marks=[(0, (0, 0, 0))])
    st = H.Stage(ROOT / "art/alpenglow", True)
    r["screens"], shot = [], tmp_path_factory.mktemp("film") / "p.png"
    K.load_light(st.c, BUILD / "ag/gen/light.npz")
    last, stop = -1, min(UPTO, a.f.n - 1)
    tape = a.z["tape"].tolist()
    r.update(taped=0, valley=[], seams=[])
    a.begin()
    for _ in range(3 * a.f.n):
        a.m.advance(1)
        p = a.u16("US_SHOWN")
        if p == last or p > a.f.n:
            continue
        last = p
        if (k := (a.u16("ES_FS_CTL", 26), a.u16("US_SKIPS"), a.u16("ES_FG_CTL", 8))) != r["marks"][-1][1]:
            r["marks"].append((p, k))
        r["order"].append((p, a.m.ppu_frame_count()))
        if (p % SOME == 4 or p in (3, 12, 28)) and p < a.f.n - 2:
            r["solids"] += compare_solids(a, st, p)
            r["compared"] += 1
        taped = tape[0] <= p < tape[1]
        r["taped"] += taped
        if not taped:
            c, bad = e.check(p, a.m.read_bytes(V, 0, 32768))
            r["seen"] += len(c)
            r["cells"].append((p, len(c)))
            r["own"] += int(e.is_own[c].sum())
            if bad.any():
                r["wrong"].append((p, int(bad.sum())))
            if (v := view_on_screen(a, p)):
                r["views"].append((p, v))
        elif (p - tape[0]) % 7 == 0 or min(p - tape[0], tape[1] - 1 - p) < 3:       # a recorded picture: rock, ranges, sky and plane
            n, rows, _ = compare_screen(a, st, p, shot)
            r["valley"].append((p, n, rows))
        if not taped and min(abs(p - tape[0]), abs(p - tape[1])) < 4:
            r["seams"].append((p, *compare_screen(a, st, p, shot)[:2]))
        if p % SCREENS[0] == SCREENS[1] and not taped and not a.u16("US_TITLE"):
            r["screens"].append((p, *compare_screen(a, st, p, shot)))
        if p % 40 == 30 and not taped:                                     # the hour's palette has long gone up
            cg = a.m.read_bytes(CG, a.floor_cg, 128)
            w = np.frombuffer(cg, "<u2")
            c5 = np.stack([w & 31, w >> 5 & 31, w >> 10 & 31], 1)
            want = C.snap(G.colours(float(a.f.hour[p // 40 * 40]), p // 40)) >> 3
            for k, x, y, en in a.z["ink"]:
                if x <= p <= y and (c5[en] != want[k]).any():
                    r["colours"].append((p, int(k), int(en)))
        if p >= stop:
            break
    r.update(late=a.u16("ES_FS_CTL", 26), held=a.u16("ES_FS_CTL", 30), err=a.u16("ES_FS_CTL", 22), behind=a.u16("ES_FG_CTL", 8), skips=a.u16("US_SKIPS"), last=last, stop=stop)
    yield r
    Machine.close_current()


def test_the_film_runs_to_its_last_picture_and_leaves_none_out(film):
    q = np.array(film["order"])
    assert film["last"] == film["stop"] and film["err"] == film["held"] == 0
    assert film["late"] == film["behind"] == 0, ("late, pictures skipped, stream behind, from picture", film["marks"])
    q = q[q[:, 0] >= 2]                                      # (the first two stand while the screen fades in)
    assert (np.diff(q[:, 0]) == 1).all(), "a picture was left out"
    assert (np.diff(q[:, 1]) == 2).all(), "a picture did not last two frames"


def test_every_cell_in_view_shows_the_painted_world(film):
    print(f"\nALPENGLOW: {film['seen']} cells in {len(film['order'])} pictures, {100 * film['own'] / film['seen']:.2f} % their own tile, the others a likeness")
    assert len(film["cells"]) == len(film["order"]) - film["taped"]
    assert not (few := [q for q in film["cells"] if q[1] < 1200]), ("next to nothing compared in", len(few), "pictures", few[:10])
    if film["stop"] == film["n"] - 1:                                      # (fewer the lower the eye is: a short run is all title and start)
        assert film["seen"] > 2500 * (len(film["order"]) - film["taped"])
    assert not film["wrong"], film["wrong"][:10]


def test_the_screen_is_the_rehearsed_picture(film):
    """All of it as a player sees it: sky, ranges, haze, ground, solids, sprites, added light. (3 % of the ground's
    cells show a likeness of their own tile, most of them in the woods: that is what may differ. A floor with a
    wrong matrix, which this test is here for, differs in a third of the screen.)"""
    q = film["screens"]
    print(f"\nALPENGLOW: {len(q)} whole screens compared; dots that differ: mean {np.mean([v[1] for v in q]):.0f}, most {max(v[1] for v in q)} of {180 * 256}")
    assert not [v for v in q if v[3]], ("the panorama differs", [v for v in q if v[3]][:8])
    assert len(q) >= film["stop"] // 90 and max(v[1] for v in q) < 180 * 256 // 33, sorted(q, key=lambda v: -v[1])[:8]


def test_the_valley_is_the_recorded_one_and_has_no_seam(film):
    """Every 7th recorded picture, whole, and all that stand beside a change from the live floor to a recorded
    picture or back."""
    v = film["valley"]
    if not v:
        pytest.skip("AG_UPTO ends before the valley")
    print(f"\nALPENGLOW: {len(v)} recorded pictures compared, {len(film['seams'])} live ones beside them; dots that differ: most {max(q[1] for q in v)}, {max((q[1] for q in film['seams']), default=0)}")
    assert not [q for q in v if q[1] > 8], [q for q in v if q[1] > 8][:8]
    assert not [q for q in film["seams"] if q[1] > 180 * 256 // 33], film["seams"]


def test_the_camera_on_screen_is_the_timelines(film):
    assert not film["views"], film["views"][:5]


def test_the_chip_draws_the_rehearsed_solids_and_sprites(film):
    print(f"\nALPENGLOW: solids and sprites compared in {film['compared']} pictures")
    assert not film["solids"], film["solids"][:8]


def test_the_ground_has_the_hours_colours(film):
    assert not film["colours"], film["colours"][:10]


@pytest.mark.parametrize("region,lines", [("ntsc", 262), ("pal", 312)])
def test_the_stream_fits_the_vblank(region, lines):
    """At the dozen pictures with the dearest packets, at eight where the hour's palettes go up beside dear ones, and no copy beside HDMA or on channel 5."""
    z = np.load(BUILD / "ag/gen/way.npz")
    a, b = z["tape"].tolist()                             # the recorded ones: the first, the fullest, those the floor comes back beside
    new = np.load(ROOT / "art/alpenglow/valley.npz")["new"]
    pr = json.dumps(dict(pictures=sorted({*dearest(z), *dearest(z, 8, with_palettes=True), a, a + int(new.argmax()), *range(b - 26, b + 3, 6)}), frames=12))
    r = subprocess.run([sys.executable, str(ROOT / "tests/film_vblank_probe.py"), pr], capture_output=True, text=True, timeout=1800, env=dict(os.environ, SF_REGION=region))
    line = next((x for x in r.stdout.splitlines() if x.startswith("SFVBL ")), None)
    assert line, f"probe failed:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}"
    rom, worst, seen = ROM.read_bytes(), (99.0, 0), 0
    for d in json.loads(line[6:]):
        armed, core = 0, []
        for ln, hc, pc, ch in d["hits"]:
            op = rom[pc - 0x8003: pc - 0x8000]
            if op == b"\x8d\x0c\x42":
                armed = 1
                core.append(ln + hc / 1364)
            elif op == b"\x9c\x0c\x42":
                armed = 0
            elif op == b"\x8d\x0b\x42":
                assert not ch & 1 << 5, "a GP-DMA on channel 5"
                assert not armed or 1 <= ln <= 60 or ln >= 225, f"picture {d['now']}: a GP-DMA starts on line {ln} beside HDMA"
        seen += len(core)                                 # (a break lost would be a VBlank nobody has looked at)
        whole = 12 - (d["hits"][0][0] < 225)              # (the PPU's frame begins with the VBlank: the first may lack its own)
        assert d["frames"] == 12 and len(core) == whole and min(core) >= 225 and d["late"] == d["behind"] == 0, d
        worst = min(worst, (lines - max(core), d["picture"]))
    print(f"\nALPENGLOW-VBLANK {region}: worst margin {worst[0]:.2f} lines, at picture {worst[1]}; {seen} VBlanks looked at, 11 or 12 at each of {len(json.loads(line[6:]))} places")
    assert worst[0] >= 7


def test_the_plane_flies_honestly():
    """ON PAPER it goes where its nose points, and banks as its turn asks for. Whether it looks so is another
    question, and test_alpenglow_flight.py's: this test was green while the nose was drawn mirrored."""
    import film as F
    f = F.Film()
    slip, _, _ = f.honest()
    need = np.degrees(np.arctan(np.radians(np.gradient(f.course) * F.FPS) * f.speed / F.G))
    lead = round(.45 * F.FPS)
    off = (f.turn_bank[:-lead] - need[lead:])[f.over[lead:] > 2]
    print(f"\nALPENGLOW: slip at most {np.abs(slip).max():.1f} degrees; the bank is the one of the turn 0.45 s later within {np.abs(off).max():.1f}")
    assert np.abs(slip).max() < 3 and np.abs(off).max() < 2
