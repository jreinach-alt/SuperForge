#!/usr/bin/env python3
"""play.py - play a ROM of this repository in a window: picture, sound, keyboard, gamepad.

    python3 tools/play.py build/sffx_room.sfc

    arrows   the d-pad          Enter         START
    Z  B     X  A               right Shift   SELECT
    A  Y     S  X               F1            reset
    Q  L     W  R               Esc           leave

A gamepad is read beside the keyboard, plugged in before the start or later; that part has been
written but never tried with a pad in hand (2026-12-25). A battery save is kept in
build/player/Saves. A SuperForge FX game needs the core of `make sffx-core`; every other
game plays on that one or on the core tools/setup.sh built.

The emulator runs by itself here, on its own threads and at the console's speed. This
program only shows its pictures and passes the keys on. It is for playing: a test drives
vendor/machine.py, where every frame is counted.
"""
import argparse
import ctypes as C
import os
import re
import socket
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vendor"))
import sffx_core  # noqa: E402

# SNES button: (SDL scancode, SDL gamepad button, by its place on the pad)
KEYS = {"up": (82, 11), "down": (81, 12), "left": (80, 13), "right": (79, 14), "b": (29, 0), "a": (27, 1),
        "y": (4, 2), "x": (22, 3), "l": (20, 9), "r": (26, 10), "start": (40, 6), "select": (229, 4)}
STICK = {"left": (0, -1), "right": (0, 1), "up": (1, -1), "down": (1, 1)}     # axis, direction
ESC, F1 = 41, 58
QUIT, ARGB8888 = 0x100, 0x16362004
VIDEO_AUDIO_PAD, RESIZABLE, CENTRED = 0x20 | 0x10 | 0x2000, 0x20, 0x2FFF0000
REFRESH = 23                            # ConsoleNotificationType::RefreshSoftwareRenderer
SCALE = 3


class Surface(C.Structure):             # the first member of SoftwareRendererFrame
    _fields_ = [("buffer", C.c_void_p), ("width", C.c_uint32), ("height", C.c_uint32), ("dirty", C.c_bool)]


def bind_core(rom: Path):
    """The harness module, bound to a core that can play this ROM. A process holds one
    core, and importing the module loads it."""
    if sffx_core.is_sffx_rom(rom):
        os.environ["SF_MESEN_CORE"] = sffx_core.core_path()
    import mesen_runner as R
    if not Path(R._DEFAULT_CORE_PATH).is_file():
        raise RuntimeError("no emulator core has been built. Run `bash tools/setup.sh`")
    return R


def x_display() -> bool:
    """Is there an X display? The core opens one as soon as it is asked for keys, and
    crashes without. A local one is looked for first: Xlib itself waits minutes."""
    name = os.environ.get("DISPLAY", "")
    local = re.fullmatch(r"(?:unix)?:(\d+)(?:\.\d+)?", name)
    if not name:
        return False
    if local:
        for path in (f"\0/tmp/.X11-unix/X{local[1]}", f"/tmp/.X11-unix/X{local[1]}"):
            with socket.socket(socket.AF_UNIX) as s:
                try:
                    s.connect(path)
                    break
                except OSError:
                    pass
        else:
            return False
    try:
        x = C.CDLL("libX11.so.6")
    except OSError:
        return False
    x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = C.c_void_p, [C.c_char_p]
    return bool(x.XOpenDisplay(None))


class Core:
    """The emulator, running. picture() is its newest frame; press() a key of the pad."""

    def __init__(self, rom: Path, sound: bool = True):
        self.R = R = bind_core(rom)
        self.lib = lib = C.CDLL(R._DEFAULT_CORE_PATH)
        lib.InitializeEmu.argtypes = [C.c_char_p, C.c_void_p, C.c_void_p] + [C.c_bool] * 4
        lib.LoadRom.argtypes, lib.LoadRom.restype = [C.c_char_p, C.c_char_p], C.c_bool
        lib.SetKeyState.argtypes = [C.c_uint16, C.c_bool]
        lib.SetSnesConfig.argtypes = [R._SnesConfig]
        lib.SetInputOverrides.argtypes = [C.c_uint32, R.DebugControllerState]
        # the core's own key handling where it can work; else the debugger's, which costs about
        # a third of the speed
        self.keys, self.held = x_display(), {}
        self.lock, self.frame, self.count = threading.Lock(), None, 0
        self._callback = C.CFUNCTYPE(None, C.c_int, C.c_void_p)(self._note)     # kept: the core calls it
        home = ROOT / "build" / "player"
        home.mkdir(parents=True, exist_ok=True)
        lib.InitDll()
        # a handle that is not null switches the core's own picture, sound and input on; with the
        # software renderer nothing is ever drawn into it
        lib.InitializeEmu(str(home).encode(), 1, 1, True, not sound, False, not self.keys)
        lib.RegisterNotificationCallback(self._callback)
        cfg = R._make_base_snes_config()
        cfg.DisableFrameSkipping = False
        for n, button in enumerate(KEYS, 1):            # any numbers the core has no other use for
            setattr(cfg.Port1.Keys.Mapping1, button.capitalize(), n)
        lib.SetSnesConfig(cfg)
        if not lib.LoadRom(str(rom.resolve()).encode(), None):
            raise RuntimeError(f"the emulator does not take {rom}")
        if not self.keys:
            lib.InitializeDebugger()

    def _note(self, kind, what):
        if kind == REFRESH and what:
            s = C.cast(what, C.POINTER(Surface))[0]
            if s.buffer and s.width and s.height:
                data = C.string_at(s.buffer, s.width * s.height * 4)
                with self.lock:
                    self.frame, self.count = (s.width, s.height, data), self.count + 1

    def picture(self):
        """-> (number, (width, height, ARGB bytes) or None)"""
        with self.lock:
            return self.count, self.frame

    def press(self, button: str, down: bool):
        self.held[button] = down
        if self.keys:
            self.lib.SetKeyState(list(KEYS).index(button) + 1, down)
        else:
            self.lib.SetInputOverrides(0, self.R.DebugControllerState(**self.held))

    def reset(self):
        self.lib.Reset()

    def close(self):
        self.lib.Stop()


def play(rom: Path, sound: bool = True):
    sdl = C.CDLL("libSDL2-2.0.so.0")
    for f in ("SDL_CreateWindow", "SDL_CreateRenderer", "SDL_CreateTexture"):
        getattr(sdl, f).restype = C.c_void_p
    sdl.SDL_GetKeyboardState.restype = C.POINTER(C.c_uint8)
    sdl.SDL_GetError.restype = C.c_char_p
    sdl.SDL_GameControllerOpen.restype, sdl.SDL_GameControllerGetAxis.restype = C.c_void_p, C.c_int16
    if sdl.SDL_Init(VIDEO_AUDIO_PAD):
        raise RuntimeError(f"SDL does not start: {sdl.SDL_GetError().decode()}")
    core = Core(rom, sound)
    title = f"{rom.stem} - Z B  X A  A Y  S X  Q L  W R  Enter START  Esc leave"
    window = C.c_void_p(sdl.SDL_CreateWindow(title.encode(), CENTRED, CENTRED, 256 * SCALE, 239 * SCALE, RESIZABLE))
    screen = C.c_void_p(sdl.SDL_CreateRenderer(window, -1, 4) or sdl.SDL_CreateRenderer(window, -1, 0))   # 4: wait for the display
    if not window or not screen:
        raise RuntimeError(f"no window: {sdl.SDL_GetError().decode()}")
    keys, event = sdl.SDL_GetKeyboardState(None), (C.c_uint8 * 64)()
    seen, size, texture, down, f1, pad = 0, None, None, {}, False, None
    while True:
        while sdl.SDL_PollEvent(event):
            if int.from_bytes(bytes(event[:4]), "little") == QUIT:
                return core.close()
        if keys[ESC]:
            return core.close()
        if keys[F1] and not f1:
            core.reset()
        f1 = bool(keys[F1])
        if not pad or not sdl.SDL_GameControllerGetAttached(pad):
            pad = next((C.c_void_p(p) for i in range(sdl.SDL_NumJoysticks()) if sdl.SDL_IsGameController(i)
                        for p in [sdl.SDL_GameControllerOpen(i)] if p), None)
        for button, (scancode, place) in KEYS.items():
            is_down = bool(keys[scancode] or pad and sdl.SDL_GameControllerGetButton(pad, place))
            if pad and button in STICK:
                axis, way = STICK[button]
                is_down |= sdl.SDL_GameControllerGetAxis(pad, axis) * way > 16000
            if down.get(button, False) != is_down:
                down[button] = is_down
                core.press(button, is_down)
        n, frame = core.picture()
        if n == seen:
            sdl.SDL_Delay(1)
            continue
        seen = n
        w, h, data = frame
        if size != (w, h):
            texture = C.c_void_p(sdl.SDL_CreateTexture(screen, ARGB8888, 1, w, h))
            sdl.SDL_RenderSetLogicalSize(screen, 256, 239 if h % 239 == 0 else 224)
            size = (w, h)
        sdl.SDL_UpdateTexture(texture, None, data, w * 4)
        sdl.SDL_RenderClear(screen)
        sdl.SDL_RenderCopy(screen, texture, None, None)
        sdl.SDL_RenderPresent(screen)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom", type=Path)
    ap.add_argument("--mute", action="store_true", help="no sound")
    a = ap.parse_args()
    if not a.rom.is_file():
        raise SystemExit(f"{a.rom} is not there: build it first, make {a.rom.stem}")
    try:
        play(a.rom, not a.mute)
    except (sffx_core.SffxCoreError, RuntimeError, OSError) as e:
        raise SystemExit(f"play.py: {e}")
    sys.stdout.flush()
    os._exit(0)                         # the core's threads have no clean way down


if __name__ == "__main__":
    main()
