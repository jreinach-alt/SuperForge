# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""Every scene of the reference's own tests, for the implementations that follow it.

The scenes are caught while the test functions of test_pixel.py run, so a scene added there
is covered here without a list to keep up."""
import hashlib
import inspect
import pickle
import random
import zlib
from pathlib import Path

import scenes
import test_pixel
from demo import full
from demo import hall as H
from ref import build as B
from ref import chip as C

SKIP = {"test_planar_bytes",               # calls the store stage without a picture
        "test_the_hall_fills_the_stores"}  # its pictures are added below, all of them


class _Agrees:
    """Whatever is asked of it, yes."""
    __getattr__ = __getitem__ = lambda self, k: _Agrees()
    __eq__ = __ne__ = __lt__ = __le__ = __gt__ = __ge__ = lambda self, o: True
    __hash__ = None


class _Enough(Exception):
    pass


def _no_compare(chip, ptr, **kw):
    chip.run(ptr)
    raise _Enough


def catch():
    """[(name, rom, list pointer, cart RAM bytes at $1C000 or b"")], in order, no repeats."""
    out, seen, name = [], set(), [""]
    real = C.Chip.run

    def run(self, ptr, cpu_writes=()):
        """Notes the job and does not do it; the answer agrees with every assertion."""
        blob = bytes(self.ram[0x1C000:0x20000]) if ptr >> 24 == 1 else b""
        key = (bytes(self.rom), ptr, blob)
        if key not in seen:
            seen.add(key)
            out.append((f"{name[0]}#{len(out)}", key[0], ptr, blob))
        return _Agrees()
    init, base = scenes.Scene.__init__, scenes.Scene.__init__.__defaults__
    init.__defaults__ = base[:-1] + (0x8000,)  # room for 65816 code in front
    C.Chip.run = run
    compare, test_pixel.compare = test_pixel.compare, _no_compare
    try:
        for n, f in inspect.getmembers(test_pixel, inspect.isfunction):
            if not n.startswith("test_") or n in SKIP:
                continue
            for kw in _cases(f):
                name[0] = n[5:] + "".join(f"-{v}" for v in kw.values()).replace(" ", "")
                try:
                    f(**kw)
                except (AssertionError, _Enough):
                    pass                   # the runs that follow a result are not needed
        hall = H.Hall()                    # full pictures of ordinary content, and overfull ones
        for a in full.FULL + full.DEEP:
            name[0] = f"full-{a[0]}"
            c = C.Chip(hall.rom.bytes())
            blob = hall.picture_list(a[0], 0, True, *a[1:])
            c.ram[H.LIST:H.LIST + len(blob)] = blob
            c.run(B.RAM_SPACE | H.LIST)
    finally:
        C.Chip.run, test_pixel.compare = real, compare
        init.__defaults__ = base
    return out


def _cases(f):
    cases = [{}]
    for m in getattr(f, "pytestmark", []):
        if m.name != "parametrize":
            continue
        names = [s.strip() for s in m.args[0].split(",")]
        vals = [v if len(names) > 1 else (v,) for v in m.args[1]]
        cases = [{**c, **dict(zip(names, v))} for c in cases for v in vals]
    return cases


FILL = random.Random(1).randbytes(0x80000)  # cart RAM before a job: a stray write shows
CACHE = Path(__file__).resolve().parents[3] / "build" / "sffx_chip" / "refcache"
_stamp = hashlib.sha256(b"".join((C.ROOT / f).read_bytes() for f in (
    "ref/gp.py", "ref/chip.py", "tools/gpasm.py", "gp/default.gp"))).digest()


def before(blob):
    return FILL[:0x1C000] + blob + FILL[0x1C000 + len(blob):]


def reference(rom, ptr, blob, **kw):
    """(cart RAM after, results). Kept on disk: the reference takes seconds a picture."""
    key = hashlib.sha256(_stamp + rom + blob + repr((ptr, sorted(kw.items()))).encode()).hexdigest()
    f = CACHE / key
    if not f.exists():
        c = C.Chip(rom, **kw)
        c.ram[:] = before(blob)
        j = c.run(ptr)
        want = dict(status=j.status, error=j.error, clocks=j.clocks, rom_grants=j.rom_grants, ram_grants=j.ram_grants,
                    busy_writes=j.busy_writes, **{k: j.perf.get(k, 0) for k in ("submitted", "kept", "dropped", "peak_active")})
        CACHE.mkdir(parents=True, exist_ok=True)
        f.with_suffix(".tmp").write_bytes(zlib.compress(pickle.dumps((bytes(c.ram), want))))
        f.with_suffix(".tmp").rename(f)
    return pickle.loads(zlib.decompress(f.read_bytes()))


def first_difference(got, want, base=0x8000, W=224, H=144):
    """None, or a sentence naming the first differing byte and, in a picture, its pixel."""
    if bytes(got) == bytes(want):
        return None
    i = next(k for k, (a, b) in enumerate(zip(got, want)) if a != b)
    n = sum(a != b for a, b in zip(got, want))
    s = f"{n} bytes differ, first at ${i:05X}: {got[i]:02X}, reference {want[i]:02X}"
    a, b = C.picture(got, base, W, H), C.picture(want, base, W, H)
    for y in range(H):
        for x in range(W):
            if a[y][x] != b[y][x]:
                return s + f"; first pixel ({x}, {y}): {a[y][x]}, reference {b[y][x]}"
    return s


def cutout_piles():
    """Pictures 32 pixels wide of cutout quads that begin where the one before ends, a little
    behind it: their lines meet both cutout clock rules (SPEC_PIXEL section 8) through an
    ordinary display list. [(name, rom, list pointer)]"""
    out = []
    for seed in range(4):
        r = random.Random(seed)
        s = scenes.Scene(W=32, H=40, base=0x8000)
        mats = [s.tex(3, 3, B.CUTOUT | B.TWO_SIDED, seed=seed + k) for k in range(4)]
        s.view()
        for _ in range(10):
            x, y, z = r.randrange(1, 12), r.randrange(0, 12), 100
            for _ in range(3):
                w = r.randrange(1, 9)
                q = [(*s.screen(a, b, z), u, v, 200) for a, b, u, v in
                     ((x, y, 0, 0), (x + w, y, 40, 0), (x + w, y + 24, 40, 60), (x, y + 24, 0, 60))]
                m = r.choice(mats)
                s.raw(q, [(0, 1, 2, m), (0, 2, 3, m)])
                x, z = x + w - 1, z + r.randrange(-3, 20)
        s.done()
        out.append((f"cutout-pile-{seed}", s.rom.bytes(), s.ptr))
    return out


def check_piles(slots):
    """Waits and long tails the reference meets in them."""
    met = [0, 0]
    for _, rom, ptr in cutout_piles():
        st = C.Chip(rom, slots=slots)
        st = st.run(ptr).stats
        met = [met[0] + st["cut_waits"], met[1] + st["cut_tails"]]
    return met
