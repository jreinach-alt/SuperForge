"""sffx_core.py - which emulator core a SuperForge FX cart needs (docs/notes/sffx.md).

`make sffx-core` builds it from vendor/sffx_chip: a drop-in for the lockstep core that
also has the coprocessor. The other cores load such a cart as a plain one, and a game on
it then says "no chip" - a verdict about the core, not about the ROM. So both harness
interfaces (Machine, MesenRunner) call require() on every load, and a cart with the chip
on a core without it is an error.

One process binds one core, at import. A test therefore drives a chip cart in a
CHILD process, whose environment child_env() makes:

    subprocess.run([sys.executable, "tests/sffx_probe.py", ...],
                   env=sffx_core.child_env())

SF_SFFX_CORE names the core; without it the two places `make sffx-core` writes are tried.
`python3 vendor/sffx_core.py` prints the one that would be used.
"""
import hashlib
import mmap
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = (Path("/tmp/Mesen2-sffx/InteropDLL/obj.linux-x64/MesenCore.so"),
          ROOT / "tools" / "Mesen" / "MesenCore-sffx.so")
CHIP = ROOT / "vendor" / "sffx_chip"    # the chip's sources and its reference model (GPL)
_MARK = b"SuperForge FX (cart type $F4)"    # in the core's log line: a core that still knows
                                        # the chip under its first cart type is refused too
_HOW = "Run `make sffx-core` (docs/notes/sffx.md, section 0)"


class SffxCoreError(RuntimeError):
    pass


class SffxCoreAbsent(SffxCoreError):
    """Nobody built the core, or the chip's folder is not in this tree. Tests skip on
    this one and on no other (tests/sffx_need.py)."""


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


def sources() -> str:
    """What build.sh writes beside a core: the sum of the files it was built from. "" when
    the chip's folder is not here to compare with."""
    lock = ROOT / "vendor" / "mesen_patches"
    files = [*sorted((CHIP / "mesen/src").glob("*")), CHIP / "mesen/sfx_core_edits.patch", CHIP / "gp/default.gp",
             CHIP / "tools/gpasm.py", *sorted(lock.glob("Lockstep*")), lock / "lockstep_core_edits.patch"]
    if not (CHIP / "build.sh").is_file():
        return ""
    return hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()


def is_ours(core: Path) -> bool:
    """/tmp is everybody's: a core that another checkout left there is not taken for this one's."""
    want, stamp = sources(), Path(f"{core}.sources")
    return not want or (stamp.is_file() and stamp.read_text().strip() == want)


def core_path() -> str:
    """The chip-enabled core, or SffxCoreError saying how to get one."""
    named = os.environ.get("SF_SFFX_CORE", "").strip()
    if named and not Path(named).is_file():
        raise SffxCoreError(f"no SuperForge FX emulator core: {named} does not exist (from SF_SFFX_CORE). {_HOW}")
    p = Path(named) if named else next((p for p in PLACES if p.is_file() and is_ours(p)), None)
    if p is None and any(p.is_file() for p in PLACES):
        raise SffxCoreError(f"the SuperForge FX emulator core on this machine was built from other sources than "
                            f"these: {', '.join(str(p) for p in PLACES if p.is_file())}. {_HOW}")
    if p is None:
        why = _HOW if (CHIP / "build.sh").is_file() else "vendor/sffx_chip, which builds it, is not in this tree"
        raise SffxCoreAbsent(f"no SuperForge FX emulator core has been built. {why}")
    if not has_chip(p):
        raise SffxCoreError(f"{p} is an emulator core without the SuperForge FX chip, or with an older contract of it. {_HOW}")
    return str(p)


def reference() -> Path:
    """The directory that holds ref/chip.py, the chip's reference model."""
    at = Path(os.environ.get("SF_SFFX_REF", "").strip() or CHIP)
    if not (at / "ref/chip.py").is_file():
        kind = SffxCoreError if os.environ.get("SF_SFFX_REF", "").strip() else SffxCoreAbsent
        raise kind(f"no reference model of the SuperForge FX chip: {at} has no ref/chip.py")
    return at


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


if __name__ == "__main__":
    try:
        print(core_path())
    except SffxCoreError as e:
        sys.exit(str(e))
