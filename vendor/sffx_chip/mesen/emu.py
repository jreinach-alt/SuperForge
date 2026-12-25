# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""The emulator with the chip, driven a whole number of frames at a time.

    SFX_MESEN_CORE   the core that build.sh makes
    SFX_MESEN_HOME   its home directory (default: beside the core)

One emulator a process. Between calls it stands still, at scanline 224."""
import atexit
import ctypes
import os
from pathlib import Path

WRAM, CART_RAM, VRAM, CGRAM = 15, 16, 17, 19
PARK = 224


class _Port(ctypes.Structure):               # Core/Shared/SettingTypes.h
    _fields_ = [("keys", ctypes.c_uint16 * (4 * 123)), ("turbo", ctypes.c_uint32), ("type", ctypes.c_uint32)]


class _SnesConfig(ctypes.Structure):
    _fields_ = [("port", _Port * 10), ("region", ctypes.c_uint32), ("flags", ctypes.c_bool * 9),
                ("overscan", ctypes.c_uint32 * 4), ("interpolation", ctypes.c_uint32),
                ("volumes", ctypes.c_uint32 * 8), ("random_power_on", ctypes.c_bool), ("strict", ctypes.c_bool),
                ("ram_state", ctypes.c_uint32), ("spc_clock", ctypes.c_int32), ("extra_lines", ctypes.c_uint32 * 2),
                ("gsu_clock", ctypes.c_uint32), ("bsx_date", ctypes.c_int64)]


class _Pad(ctypes.Structure):
    _fields_ = [(n, ctypes.c_bool) for n in ("a", "b", "x", "y", "l", "r", "u", "d", "up", "down", "left", "right",
                                             "select", "start")]


_lib = None
_core = Path(os.environ.get("SFX_MESEN_CORE", ""))
# Loaded with this module, which must come before numpy: after numpy's own libraries the
# loader crashes in the core's start-up code.
_loaded = ctypes.CDLL(str(_core)) if _core.is_file() else None


def _library():
    global _lib
    if _lib:
        return _lib
    if not _loaded:
        raise RuntimeError("SFX_MESEN_CORE does not name a MesenCore.so (see build.sh)")
    home = Path(os.environ.get("SFX_MESEN_HOME") or _core.parent / "sfx-home")
    home.mkdir(parents=True, exist_ok=True)
    lib = _loaded
    lib.InitializeEmu.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4
    lib.LoadRomParked.argtypes = [ctypes.c_char_p]
    lib.RunFramesSync.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    lib.SetPowerOnSeed.argtypes = [ctypes.c_int64]
    lib.GetMemorySize.argtypes = [ctypes.c_uint32]
    lib.GetMemoryState.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    lib.SetMemoryValues.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_int32]
    lib.GetPpuState.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
    lib.TakeScreenshotToFile.argtypes = [ctypes.c_char_p]
    lib.TakeScreenshotToFile.restype = lib.FlushVideoFrame.restype = ctypes.c_bool
    lib.SetInputOverrides.argtypes = [ctypes.c_uint32, _Pad]
    lib.SetEmulationFlag.argtypes = [ctypes.c_uint32, ctypes.c_bool]
    lib.InitDll()
    lib.InitializeEmu(str(home).encode(), None, None, 1, 1, 1, 0)
    c = _SnesConfig()
    c.port[0].type = c.port[1].type = 1
    c.volumes[:] = [100] * 8
    c.flags[7] = True                        # draw every frame
    c.gsu_clock, c.bsx_date = 100, -1        # RAM powers on random
    lib.SetSnesConfig.argtypes = [_SnesConfig]
    lib.SetSnesConfig(c)
    atexit.register(lib.Stop, 0)             # a running core crashes the process's exit
    _lib = lib
    return lib


CURRENT = None                               # the last Emu made: the one that runs


class Emu:
    def __init__(self, rom, seed: int = 1):
        global CURRENT
        CURRENT = self
        self.lib = _library()
        self.lib.SetPowerOnSeed(seed)
        self._ok(self.lib.LoadRomParked(str(rom).encode()))
        self.lib.SetEmulationFlag(4, True)   # as fast as the host can

    @staticmethod
    def _ok(rc):
        if rc:
            raise RuntimeError(f"the emulator answered {rc}")

    def frames(self, n: int = 1, **pad):
        self.lib.SetInputOverrides(0, _Pad(**pad))
        self._ok(self.lib.RunFramesSync(n, PARK))

    def frame_count(self) -> int:
        b = (ctypes.c_uint8 * 16384)()
        self.lib.GetPpuState(b, 0)
        return int.from_bytes(bytes(b[8:12]), "little")

    def read(self, kind: int, at: int = 0, n: int = -1) -> bytes:
        size = self.lib.GetMemorySize(kind)
        b = (ctypes.c_uint8 * size)()
        self.lib.GetMemoryState(kind, b)
        return bytes(b[at:size if n < 0 else at + n])

    def write(self, kind: int, at: int, data: bytes):
        self.lib.SetMemoryValues(kind, at, (ctypes.c_uint8 * len(data)).from_buffer_copy(data), len(data))

    def screenshot(self, path):
        """Spends one frame; the picture is the frame that was current."""
        self.frames(1)
        if not self.lib.FlushVideoFrame(5000) or not self.lib.TakeScreenshotToFile(str(path).encode()):
            raise RuntimeError("no screenshot")
