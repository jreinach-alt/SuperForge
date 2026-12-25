"""sffx_core.py - which emulator core a SuperForge FX cart needs (docs/sffx.md).

The chip exists only in a private emulator build: a drop-in for the lockstep
core that also has the coprocessor. The other cores load such a cart as a plain
one, and a game on it then says "no chip" - a verdict about the core, not about
the ROM. So both harness interfaces (Machine, MesenRunner) call require() on
every load, and a cart with the chip on a core without it is an error.

One process binds one core, at import. A test therefore drives a chip cart in a
CHILD process, whose environment child_env() makes:

    subprocess.run([sys.executable, "tests/sffx_probe.py", ...],
                   env=sffx_core.child_env())

SF_SFFX_CORE names the core; without it the well-known place below is tried.
"""
import mmap
import os
from pathlib import Path

WELL_KNOWN = Path.home() / "toolchains/mesen-sffx-f4/InteropDLL/obj.linux-x64/MesenCore.so"
_MARK = b"SuperForge FX (cart type $F4)"    # in the core's log line: a core that still knows
                                        # the chip under its first cart type is refused too
_HOW = ("Build it from the chip's repository (bash mesen/apply.sh DST) and set "
        "SF_SFFX_CORE to DST/InteropDLL/obj.linux-x64/MesenCore.so")


class SffxCoreError(RuntimeError):
    pass


def is_sffx_rom(path) -> bool:
    """The header the chip is recognised by, and ALL of it has to agree: "SFXD", 128 KB of expansion RAM,
    sub-type $53, slow LoROM, type $F4 or $F5. The types $17 and $18 of our first ROMs are another chip's."""
    with open(path, "rb") as f:
        f.seek(0x7FB0)
        h = f.read(0x30)
    return (len(h) == 0x30 and h[2:6] == b"SFXD" and h[0x0D] == 7 and h[0x0F] == 0x53 and h[0x25] == 0x20
            and h[0x26] in (0xF4, 0xF5) and h[0x2A] == 0x33)


_has: dict = {}


def has_chip(core) -> bool:
    core = os.path.realpath(str(core))
    if core not in _has:
        with open(core, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            _has[core] = m.find(_MARK) >= 0
    return _has[core]


def core_path() -> str:
    """The chip-enabled core, or SffxCoreError saying how to get one."""
    named = os.environ.get("SF_SFFX_CORE", "").strip()
    p = Path(named) if named else WELL_KNOWN
    if not p.is_file():
        raise SffxCoreError(f"no SuperForge FX emulator core: {p} does not exist"
                            f"{' (from SF_SFFX_CORE)' if named else ''}. {_HOW}")
    if not has_chip(p):
        raise SffxCoreError(f"{p} is an emulator core without the SuperForge FX chip, or with an older contract of it. {_HOW}")
    return str(p)


def child_env(**extra) -> dict:
    """os.environ for a child process that drives a chip cart."""
    return {**os.environ, "SF_MESEN_CORE": core_path(), **{k: str(v) for k, v in extra.items()}}


def require(rom, core) -> None:
    """Refuse a chip cart on a core that would silently run it without the chip."""
    if is_sffx_rom(rom) and not has_chip(core):
        try:
            hint = f"run this in its own process with SF_MESEN_CORE={core_path()} (sffx_core.child_env())"
        except SffxCoreError as e:
            hint = str(e)
        raise SffxCoreError(f"{rom} is a SuperForge FX cart, but this process is bound to {core}, "
                            f"which does not have the chip: the game would only report it missing. {hint}")
