# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The C++ model without an emulator, called like ref.chip.Chip."""
import ctypes
import subprocess
import sys
from pathlib import Path

from ref.gp import LINE_CLK, PATTERNS

ROOT = Path(__file__).resolve().parent.parent.parent
SRC, OUT = ROOT / "mesen" / "src", ROOT.parent.parent / "build" / "sffx_chip" / "host"      # nothing is written here
MAX_CLOCKS = 85_867_000                    # a second


def library():
    OUT.mkdir(parents=True, exist_ok=True)
    so = OUT / "libsfxhost.so"
    subprocess.run([sys.executable, str(ROOT / "mesen" / "gen_default.py"), str(OUT / "SfxDefaultGp.inc")], check=True)
    src = [ROOT / "mesen" / "host" / "sfxhost.cpp", SRC / "SfxGp.cpp", SRC / "SfxPixel.cpp"]
    deps = [*src, SRC / "SfxCore.h", Path(__file__), OUT / "SfxDefaultGp.inc"]
    if not so.exists() or so.stat().st_mtime < max(p.stat().st_mtime for p in deps):
        subprocess.run(["clang++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-shared", "-fPIC", "-fsanitize=undefined",
                        "-fsanitize-trap=undefined", "-I", str(OUT), "-o", str(so), *map(str, src)], check=True)
    lib = ctypes.CDLL(str(so))
    lib.sfx_new.restype = lib.sfx_ram.restype = lib.sfx_cmap.restype = lib.sfx_act.restype = lib.sfx_state.restype = ctypes.c_void_p
    lib.sfx_new.argtypes = [ctypes.c_char_p, ctypes.c_uint32]
    lib.sfx_free.argtypes = lib.sfx_ram.argtypes = lib.sfx_cmap.argtypes = lib.sfx_act.argtypes = lib.sfx_state.argtypes = [ctypes.c_void_p]
    lib.sfx_late.restype = ctypes.c_int64
    lib.sfx_late.argtypes = lib.sfx_reset.argtypes = [ctypes.c_void_p]
    lib.sfx_early.argtypes = lib.sfx_read_status.argtypes = [ctypes.c_void_p, ctypes.c_int64]
    lib.sfx_idle.argtypes = [ctypes.c_void_p, ctypes.c_int]
    lib.sfx_data.restype = ctypes.c_void_p
    lib.sfx_data.argtypes = [ctypes.c_void_p]
    lib.sfx_program.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint64)]
    lib.sfx_run.restype = ctypes.c_int64
    lib.sfx_run.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_int64, ctypes.c_int64]
    P, i64 = ctypes.POINTER, ctypes.c_int64
    lib.sfx_writes.argtypes = [ctypes.c_void_p, P(i64), P(ctypes.c_uint32), ctypes.c_char_p, ctypes.c_int]
    lib.sfx_slots.argtypes = [ctypes.c_void_p, P(i64), ctypes.c_int, P(i64), ctypes.c_int]
    lib.sfx_result.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int32)]
    return lib


_lib = None


class Model:
    def __init__(self, rom: bytes, slots="console", go_line: int = 0):
        """slots: a pattern's name, or (ROM clocks, cart RAM clocks) once, not repeated."""
        global _lib
        _lib = _lib or library()
        self.h = _lib.sfx_new(rom, len(rom))
        self.args = (0, 0)
        if isinstance(slots, str):
            self.args = (1 + PATTERNS.index(slots), go_line * LINE_CLK)
        else:
            self.set_slots(*slots[:2])
        self.data = (ctypes.c_int32 * 512).from_address(_lib.sfx_data(self.h))
        self.act = (ctypes.c_int32 * 2048).from_address(_lib.sfx_act(self.h))
        self.cmap = (ctypes.c_uint8 * 4096).from_address(_lib.sfx_cmap(self.h))
        self.ram = (ctypes.c_uint8 * 0x80000).from_address(_lib.sfx_ram(self.h))

    def __del__(self):
        if getattr(self, "h", None):
            _lib.sfx_free(self.h)

    def set_slots(self, rom, ram):
        a = [(ctypes.c_int64 * len(x))(*x) for x in (rom, ram)]
        _lib.sfx_slots(self.h, a[0], len(a[0]), a[1], len(a[1]))

    def program(self, words):
        words = list(words) + [0] * (1024 - len(words))
        _lib.sfx_program(self.h, (ctypes.c_uint64 * 1024)(*words))

    def late_write(self):
        v = _lib.sfx_late(self.h)
        return None if v < 0 else (v >> 8, v & 255)

    def idle(self, slots):
        _lib.sfx_idle(self.h, slots)

    def early(self, clocks):
        """Would a 65816 write to cart RAM that long after the last job break ABORT_WAIT?"""
        return bool(_lib.sfx_early(self.h, clocks))

    def read_status(self, clocks):
        """The 65816 first reads STATUS that long after the last job's end."""
        _lib.sfx_read_status(self.h, clocks)

    def reset(self):
        _lib.sfx_reset(self.h)

    def run(self, ptr: int, cpu_writes=(), abort_at: int = MAX_CLOCKS) -> dict:
        """abort_at: ABORT at that clock, should the job still run; clocks is then -1."""
        w = sorted(cpu_writes, key=lambda x: x[0])
        n = len(w)
        _lib.sfx_writes(self.h, (ctypes.c_int64 * n)(*(x[0] for x in w)), (ctypes.c_uint32 * n)(*(x[1] for x in w)),
                        bytes(x[2] for x in w), n)
        clocks = _lib.sfx_run(self.h, ptr, *self.args, abort_at)
        v = (ctypes.c_int32 * 10)()
        _lib.sfx_result(self.h, v)
        return dict(zip(("status", "error", "submitted", "kept", "dropped", "peak_active", "rom_grants",
                         "ram_grants", "broken", "busy_writes"), v), clocks=clocks)
