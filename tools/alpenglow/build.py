#!/usr/bin/env python3
"""build.py - alpenglow's ROM data: the film as its timeline, its painted way and its cast make it.
    build.py ART_DIR WAY.npz OUT_DIR           everything the GSU's program does not have to be there for
    build.py ART_DIR WAY.npz OUT_DIR after     the stage's events: they hold addresses behind that program

ART_DIR holds film_pano.npz (film_pano.py); WAY.npz is way.py's; OUT_DIR/light.npz is cast.py's.
Step k of the palettes, the haze and the light belongs to picture 40 k."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

import cast as K
import color as C
import film_pano as FP
import ground as GR
import haze as HZ
import light as LT
import pano_way as PW
import pool as PO
import rehearse as H
import scene_gen as G
import scene_ref as SR
import sprites as S
import tape as TP
import valley as VA
import view as VW
from sprites import planar

STEPS = 128                             # palette steps in the film
CAM_BANKS, MORE_BANKS, CAST_BANKS, WAY_BANKS, TAPE_BANKS = 5, 3, 2, 13, 30                 # engine/features/film_rom
TOPV, BOTV, TILT = 21, 201, 14
TITLE = "ALPENGLOW"


def font():
    """The cards' letters from the repository's one face (vendor/fonts, public
    domain): 96 as they are in colour 1, then 96 doubled with rounded steps,
    shaded top to bottom in colours 1-7 over a shadow (8). -> (480, 64)."""
    g = np.zeros((96, 8, 8), int)
    for ln in (Path(__file__).resolve().parents[2] / "vendor/fonts/unscii-8.hex").read_text().split():
        c, rows = ln.split(":")
        if 32 <= int(c, 16) < 128:
            g[int(c, 16) - 32] = np.unpackbits(np.frombuffer(bytes.fromhex(rows), np.uint8)).reshape(8, 8)
    p = np.pad(g, ((0, 0), (1, 1), (1, 1)))
    up, dn, lf, rt, me = p[:, :-2, 1:-1], p[:, 2:, 1:-1], p[:, 1:-1, :-2], p[:, 1:-1, 2:], g
    big = np.zeros((96, 16, 16), int)
    for dy, dx, v, h, w, i in ((0, 0, up, lf, dn, rt), (0, 1, up, rt, dn, lf), (1, 0, dn, lf, up, rt), (1, 1, dn, rt, up, lf)):
        big[:, dy::2, dx::2] = np.where((v == h) & (v != w) & (h != i), v, me)
    shade = np.where(big > 0, np.clip(np.arange(16) // 2 + 1, 1, 7)[None, :, None], 0)
    fall = np.zeros_like(big)
    fall[:, 1:, 1:] = big[:, :-1, :-1]
    big = np.where(shade > 0, shade, fall * 8)
    t = big.reshape(96, 2, 8, 2, 8).swapaxes(2, 3).reshape(384, 64)
    return np.concatenate([g.reshape(96, 64), t])


INK = [(0, 0, 0)] + [(222, 226, 246)] * 15                       # small letters, then the big ones: gold at sunset
INK += [(0, 0, 0)] + [(255, 250, 214), (255, 238, 176), (255, 220, 136), (255, 196, 104), (255, 168, 88), (250, 138, 92), (232, 112, 108), (18, 12, 44)] + [(0, 0, 0)] * 7


SLOTS, PLANE = 19, 3                    # records of solids a picture; the first are the plane's: shadow, propeller, itself
RAWS = 26                               # the title's letters and its line, 22, and the sun
TAPE_AT = 23552 - 4096                  # there, in the pool, a recorded picture's packed bytes wait for the chip
IMAGE = 23552                           # bytes of cart RAM for program, tables and pool (fly_scene: fs_img)


def stage(cast):
    """scene_gen's tables for the film's own cast."""
    G.LISTS, G.MAXDYN, G.MAXRAW, G.MAXGLINT = len(cast.cars) + 3, SLOTS, RAWS, 0
    at = 32 + 6 * RAWS
    G.FI = dict(CAMX=0, CAMY=2, HEAD=4, ALT=6, INV=8, LINES=10, SHIFT=12, REACH=14, LIGHT=16, AMB=22, AIM=24, NDYN=28, NRAW=30, RAWS=32, LIST=at)
    for i, k in enumerate(("STAT", "NSTAT", "TOP", "BOT", "FULL", "VID", "LEAN", "LEAN2", "LEAN3", "RISE", "PATH", "PATH_X", "PATH_WET", "PATH_T", "PATH_C", "PATH_L", "PATH_K", "GLOW")):
        G.FI[k] = at + 8 * G.LISTS + 2 * i
    G.FI["OWN"] = G.FI["GLOW"] + 26
    G.FI_OBJ = G.FI["OWN"] + 26
    G.FI_GLINTS = G.FI_BYTES = G.FI_OBJ + G.FR_BYTES * SLOTS
    G.meshes = lambda: {n: m for n, m in cast.meshes.items() if n in K.ALWAYS}


EFFECTS = ["start", "touch", "takeoff", "engine_off", "burner", "train", "glint", "engine", "bell"]      # audio/export's own order


def lit_steps(f):
    """The palettes' steps in which light is added, from, to."""
    a, b = (f.picture(q) // 40 for q in (f.lit, f.gone))
    return a, b


def rows(cast, st):
    """32 bytes a picture: camera, nose and step, panorama, the plane (U, height, D, yaw and pitch, roll and
    its shadow's heading), the shadow's U and D, the light's heading and the sun's or moon's y, its x ($8000: neither)."""
    f = cast.f
    out = np.zeros((f.n, 16), int)
    for p in range(f.n):
        _, _, h, inv, alt = st.cam(p)
        s, _, a = cast.plane(p)
        x, y, _ = st.heaven_at(p)
        c = round(-(f.heading[p] + f.north) * 65536 / 360) & 65535
        # (x and y as the ring has them: the PPU's centre and scroll have 13 bits and a sign, and lose each
        #   other where only one of the two has changed it)
        out[p] = [int(f.x[p]) & 1023, int(f.y[p]) & 1023, h, round(alt * 64), inv, round(f.nose[p]) & 255 | min(p // 40, STEPS - 1) << 8, VW.pano_x(c), a.x, a.h, a.y,
                  a.yaw & 255 | (a.pitch & 255) << 8, a.roll & 255 | (s.yaw & 255) << 8, s.x if s.size else 0x8000, s.y, c >> 8 | (y & 255) << 8, x if -32 < x < 256 else 0x8000]
    return out


def events(cast, first, end, light, ramps):
    """What changes on stage, picture by picture. A byte: 1 + slot, then its record; $40 + slot: it leaves;
    $80 + list, then its first record's address, how many; $C1, 12 words: the cells of light, $C0: none;
    $C5, how many, cells (row x 16 + column): what stands in the light; $C2, the song's channels; $C3, an effect; $C4, address, how many, bytes: a piece for the pool;
    0: that was the picture; $FF: next bank. -> the banks, the pool's first content."""
    f, banks, cur = cast.f, [], bytearray()
    shown, used = [(dict(cast.solids(p)), cast.lists(p)) for p in range(f.n)], {}
    for p, (solids, lists) in enumerate(shown):
        names = cast.names(p)
        for n in {r.mesh.name for r in solids.values()} | {names[k] for k, q in enumerate(lists) if q[0]}:
            used.setdefault(n, []).append(p)
    things = {n: (lambda at, m=m: PO.mesh(m, at)) for n, m in cast.meshes.items()} | {n: (lambda at, q=q: PO.sprites(q)) for n, q in cast.sprites.items()}
    worn = {}
    for n, ps in used.items():
        for rp in {q[0] for q in cast.meshes[n].faces} if n in cast.meshes else ():
            if rp not in SR.RAMPS:
                a, z = worn.get(rp, (f.n, 0))
                worn[rp] = min(a, ps[0]), max(z, ps[-1])
    for p, (solids, _) in enumerate(shown):                     # a tone of a few alone is a ramp like theirs
        for r in solids.values():
            if r.tone and r.tone not in SR.RAMPS:
                a, z = worn.get(r.tone, (f.n, 0))
                worn[r.tone] = min(a, p), max(z, p)
    PO.number(worn)
    a, b = cast.taped
    pool = PO.Pool({n: things[n] for n in used}, used, first, end, ramps, worn, [(TAPE_AT, end - TAPE_AT, a, b)])
    slot, free, on = {}, list(range(PLANE, SLOTS - 3)), {}      # the last three are the light's: on the water, the cone; and its flash on the plane
    most = 0
    for p, (now, lists) in enumerate(shown):
        b, names = bytearray(), cast.names(p)
        if p in pool.pieces:
            at, q = pool.pieces[p]
            b += bytes([0xC4, at & 255, at >> 8, len(q)]) + q
        for i in [i for i in slot if i not in now]:
            k = slot.pop(i)[0]
            if i < 9000:
                free.append(k)
                free.sort()
            b.append(0x40 + k)
        for i, r in now.items():
            w = (pool.at(r.mesh.name, p), r.x & 0xFFFF, r.y & 0xFFFF, r.h & 0xFFFF, r.yaw & 255 | (r.pitch & 255) << 8, r.roll & 255 | (r.lift & 255) << 8, r.size, 0xF000, r.fard & 0xFFFF, 1) if r.raw else \
                (pool.at(r.mesh.name, p), r.x, r.y, r.h & 0xFFFF, r.yaw & 255, 0, r.size, PO.NUMBER[r.tone] * 16 if r.tone else 0xF000, 0, 2 | 4)
            if i in slot and slot[i][1] == w:
                continue
            k = slot[i][0] if i in slot else SLOTS - 3 + i - 9000 if i >= 9000 else free.pop(0)
            slot[i] = k, w
            b.append(1 + k)
            b += b"".join(int(v).to_bytes(2, "little") for v in w)
        most = max(most, len(slot))
        for k, (recs, _, _) in enumerate(lists):
            at = next(i for i, q in enumerate(cast.sprites[names[k]]) if q is recs[0]) if recs else 0
            v = pool.at(names[k], p) + 8 * at if recs else 0, len(recs)
            if on.get(k, (0, 0)) != v:
                on[k] = v
                b += bytes([0x80 + k, v[0] & 255, v[0] >> 8, v[1]])
        if p in light:
            b.append(0xC1)
            b += b"".join(int(v).to_bytes(2, "little") for v in light[p][1])
            if (own := [r << 4 | c for r, m in enumerate(light[p][2]) for c in range(16) if m >> c & 1]):
                b += bytes([0xC5, len(own), *own])
        elif p - 1 in light:
            b.append(0xC0)
        for at, v in f.layers:
            if f.picture(at) == p:
                b += bytes([0xC2, sum({"f": 1, "w": 2, "h": 12, "r": 16, "g": 32}[q] for q in v)])
        for at, v in f.effects:
            if f.picture(at) == p:
                b += bytes([0xC3, EFFECTS.index(v)])
        b.append(0)
        if len(cur) + len(b) + 1 > 32768:
            banks.append(bytes(cur) + b"\xFF")
            cur = bytearray()
        cur += b
    banks.append(bytes(cur))
    print(f"cast: {len(cast.props)} props, at most {most} on stage beside the plane, {sum(map(len, banks))} bytes of events; lists {({n: len(q) for n, q in cast.sprites.items()})}")
    return banks, pool.image


def main():
    art, way, out = Path(sys.argv[1]), np.load(sys.argv[2]), Path(sys.argv[3])
    if sys.argv[4:] == ["after"]:
        return after(out)
    out.mkdir(parents=True, exist_ok=True)
    wr = lambda n, b: (out / n).write_bytes(bytes(b))      # noqa: E731
    sheet = lambda *pics: planar(np.concatenate(pics).reshape(-1, 8, 16, 8).swapaxes(1, 2).reshape(-1, 64), 4)      # noqa: E731
    who, pano = K.Cast(), np.load(art / "film_pano.npz")
    f = who.f
    stage(who)
    # ---- the Mode 7 plane as the first picture needs it: map in the low bytes, tiles in the high ones; then the stream
    m7 = np.zeros((16384, 2), np.uint8)
    m7[:, 0], m7[:, 1] = way["map0"], way["tiles0"].ravel()
    wr("ag_floor.bin", m7.tobytes())
    s = way["stream"].tobytes()
    assert len(s) <= WAY_BANKS * 32768, len(s)
    wr("way.bin", s.ljust(WAY_BANKS * 32768, b"\0"))
    m7[:, 0], m7[:, 1] = way["map1"], way["tiles1"].ravel()       # and as the first one behind the valley does
    wr("ag_floor2.bin", m7.tobytes())
    wr("ag_pano.bin", way["pano"].tobytes())                    # the panorama's VRAM at the first picture; the rest is in the stream
    # ---- sprites, letters
    wr("ag_sheet.bin", sheet(K.sheet(), S.end_sheet()))
    wr("ag_title.bin", sheet(K.sheet(S.title_sheet)))
    wr("ag_font.bin", planar(font(), 4))
    # ---- the hour, by steps of 40 pictures: palettes, haze, light
    bg, ob = np.zeros((3, 128, 3), np.uint8), S.palettes()
    ob[:, :16] = LT.solid_palettes()
    allp = np.concatenate([bg, ob], 1)
    pal, hz, light = bytearray(), bytearray(), bytearray()
    sky = PW.sky16(pano)[1]
    tape = TP.Tape(f)
    assert (way["tape"] == (tape.a, tape.b)).all()
    live = np.r_[f.nose[:tape.a], f.nose[tape.b:]]
    assert np.abs(np.round(live)).max() <= TILT, "a live floor cannot have the horizon so far off its place"
    hours, on = way["hour"], range(*lit_steps(f))
    for k in range(STEPS):
        t, lit = float(hours[min(k, len(hours) - 1)]), k in on
        fog = GR.colours(t)[GR.ID["sea"]].astype(float) if lit else way["haze"][min(k, len(way["haze"]) - 1)]
        c = C.mix(allp, t)
        c[:32], c[96:128] = C.mix(sky, t), FP.ink_colours(t, fog, float(f.fire[min(k * 40, f.n - 1)])).reshape(32, 3)
        c[32:96] = way["pals"][min(k, len(way["pals"]) - 1)]
        c[0] = C.snap(np.array(fog))                            # the backdrop: what shows where the land's edge leans away
        if k in tape.steps():
            c[0] = tape.sky(pano, k)[0] << 3                    # the valley's sky is made of it
        c[128 + 9], c[128 + 10] = C.snap(np.array(fog) * .82), C.snap(np.array(fog) * .95)      # a solid in the haze
        c[130:132] = LT.hills(c[130:132], t, K.in_hills(f, k * 40))
        c[144:160], c[160:176] = c[208:224].copy(), c[224:240].copy()              # sun and lamps once more, out of the math's reach
        c[192:208] = K.added(c[128:144])                  # the beam, and what stands in it
        if lit:
            c[176:192] = K.shine(c[128:144], fog)              # the plane and the tower in it
        pal += C.words(c).tobytes()
        hz += HZ.haze_table(fog, lit, t)
        for h in range(64):
            v, amb = LT.vector(t, h * 1024 + 512)
            light += bytes([v[0] & 255, v[1] & 255, v[2] & 255, amb])
    wr("ag_pals.bin", pal)
    wr("ag_light.bin", light)
    skies = len(hz) + len(HZ.TAIL)
    wr("ag_haze.bin", (hz + HZ.TAIL + b"".join(tape.sky(pano, k)[2] for k in tape.steps())).ljust(14214, b"\0"))
    # ---- the recorded valley
    banks, rows_ = tape.banks()
    assert len(banks) <= TAPE_BANKS and max(r[2] for r in rows_) <= 4096, (len(banks), max(r[2] for r in rows_))
    wr("tape.bin", b"".join(bytes(b).ljust(32768, b"\0") for b in banks).ljust(TAPE_BANKS * 32768, b"\0"))
    tab = np.array([(0x8000 + at, b, n, t) for b, at, n, t in rows_] + [(k, 0x8000 + 2 * at, 2 * n, at) for k, at, n in tape.loads()] + [(0xFFFF, 0, 0, 0)])
    assert tab.size * 2 <= 3072, tab.size * 2
    wr("ag_tape.bin", tab.astype("<u2").tobytes().ljust(3072, b"\0"))
    wr("ag_fire.bin", b"".join(C.words(tape.inks(k, way["hour"], way["haze"])).tobytes() for k in range(0, tape.n, 2)).ljust(11264, b"\0"))
    wr("ag_solid.bin", b"".join(planar(np.full((8, 8), c), 4) for c in range(16)))
    stg = H.Stage.__new__(H.Stage)
    stg.c, stg.f = who, f
    r = rows(who, stg)
    assert len(r) <= CAM_BANKS * 1024
    wr("film_cam.bin", (r & 0xFFFF).astype("<u2").tobytes().ljust(CAM_BANKS * 32768, b"\0"))
    more = np.zeros((f.n, 8), int)                              # (the light's colours: the lamps' two)
    for p in range(f.n):
        strong, x, wet, *_ = who.path(p)
        more[p] = [*SR.leaning(f.lean[p]), *stg.tilt(p)[:2], strong | (int(f.blade[p]) | int(f.bars[p]) << 2) << 8, x, wet]
    who.ends(0)
    pa, pz = min(k for k in who.column if k != "then"), who.column["then"]      # behind it: where the sun's column ends, and how it thins out
    ends = np.array([who.ends(p) for p in range(pa, pz)])
    assert who.ends(pa - 1) == (K.ALL, 0) and who.ends(pz) == (16, 0) and more.nbytes // 4 + ends.size * 2 <= MORE_BANKS * 32768 and len(more) * 16 >= 2 * 32768
    wr("film_more.bin", ((more & 0xFFFF).astype("<u2").tobytes() + ends.astype("<u2").tobytes()).ljust(MORE_BANKS * 32768, b"\0"))
    # ---- the GSU's program data, then the numbers the 65816 shares with all of it
    G.main(out)
    con = (out / "scene_const.gsu").read_text().split("\n") + [f"FS_TAPE = {TAPE_AT}"]
    con = [f"FS_DEEP = {(K.VIEW + SR.NEAR) * 4}" if q.startswith("FS_DEEP") else q for q in con]
    (out / "scene_const.gsu").write_text("\n".join(con))
    inc = {f"FI_{k}": v for k, v in G.FI.items()} | {f"FR_{k}": v for k, v in G.FR.items()}
    inc |= dict(PATH_FROM=pa, PATH_TO=pz, PATH_ENDS=len(more) * 16 - 2 * 32768, PATH_ALL=K.ALL, PATH_SKY=16,
                FI_OBJ=G.FI_OBJ, FI_BYTES=G.FI_BYTES, FI_ROWS=G.ROWS, FI_HIDE=SR.HIDE, FR_BYTES=G.FR_BYTES, FI_VMAP=8 * 768, FI_VTILES=22 * 768, FI_VON=1024,
                FS_SEAM=SR.SEAM, FS_PIVOT=SR.PIVOT, FS_TOPV=TOPV, FS_BOTV=BOTV, FS_TILT=TILT, FS_HAZE_ROWS=HZ.HAZE_ROWS, FS_EYEV=SR.EYE, FS_FOOT=FP.LATE,
                AG_STEPS=STEPS, AG_INK_PAL=2,
                FILM_N=f.n, **{f"FILM_S{i}": int(np.argmax(f.scene == i)) for i in range(1, len(f.names))}, GOOD_SHEET=f.picture(K.GOOD_SHEET), GOOD_FROM=f.picture(f.good), GOOD_PACE=K.GOOD_PACE, GOOD_LETTERS=len(S.END_AT), FILM_SLOTS=SLOTS, FILM_LANES=len(who.cars), MOON_FROM=int(np.argmax(f.hour >= 1)) // 40, TAPE_FROM=tape.a, TAPE_N=tape.n, TAPE_STEP=tape.steps()[0], TAPE_SKY=skies, TAPE_LOADS=8 * tape.n, FS_TAPE=TAPE_AT, V_HALF=VA.HALF, V_SOLID=VA.SOLID, BACK_PAL=(tape.b // 40 & 63) * 512 + 64, BACK_PAL_BANK=tape.b // 40 >> 6, LIT_FROM=on.start, LIT_TO=on.stop, FILM_LIFT=K.PL.LIFT, FILM_SUN=K.SUN, FILM_MOON=K.MOON,
                TITLE_LETTERS=2 * len(TITLE), TITLE_ALL=2 * len(TITLE) + len(S.PROMPT), **{f"FILM_LANE{i}": round(sum(q.v) * 256) for i, q in enumerate(who.cars)}, **{f"FILM_AXIS{i}": 2 * (q.v[0] == 0) for i, q in enumerate(who.cars)})
    tab = lambda n, v: [f"{n}:"] + ["    .word " + ", ".join(str(int(x) & 0xFFFF) for x in v[i:i + 16]) for i in range(0, len(v), 16)]   # noqa: E731
    raws = [(24 + 24 * i, 16 + 16 * j, S.w2(*S.SPOTS[2 * S.LETTERS.index(c) + j], 7)) for i, c in enumerate(TITLE) for j in range(2)]      # on whole cell rows: 18 slivers a line
    raws += [(96 + 16 * i, 54, S.w2(x, y, 7)) for i, (x, y) in enumerate(S.PROMPT)]
    ends = K.FAREWELL
    L = tab("ag_title_at", [v for r in raws for v in r]) + tab("ag_end_at", [v for r in ends for v in r]) + tab("ag_ink", C.words(C.snap(np.array(INK, float))))
    (out / "ag_tabs.inc").write_text("\n".join(L) + "\n")
    print(f"film: {f.n} pictures, the ground's stream {len(s) // 32768} banks")
    (out / "ag_data.inc").write_text("".join(f"{k} = {v}\n" for k, v in inc.items()))      # last: it is what make looks at


def after(out):
    """With the addresses the chip's program got: the events."""
    inc = dict(ln.split(" = ") for ln in (out / "scene.inc").read_text().splitlines() if " = " in ln)
    pool, ramps = (int(inc[f"FSJ_{q}"].replace("$", "0x"), 0) for q in ("POOL", "RAMPS"))
    who = K.Cast()
    light = K.load_light(who, out / "light.npz")
    a, z = lit_steps(who.f)
    light = {p: v for p, v in light.items() if a <= p // 40 < z}
    who.light_plan = {p: v for p, v in who.light_plan.items() if p in light}
    b, image = events(who, pool, IMAGE, light, ramps)
    img = bytearray((out / "scene.bin").read_bytes())
    img[ramps:ramps + 256] = b"".join(PO.ramp(n) for n in PO.FIRST).ljust(256, b"\0")
    assert len(img) == pool, (len(img), pool)
    (out / "image.bin").write_bytes(img + image)
    assert len(b) <= CAST_BANKS, len(b)
    (out / "cast.bin").write_bytes(b"".join(q.ljust(32768, b"\0") for q in b).ljust(CAST_BANKS * 32768, b"\0"))


if __name__ == "__main__":
    main()
