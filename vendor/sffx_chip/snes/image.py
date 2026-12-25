# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""Assembles a 65816 bank 0 and puts it in front of a chip image."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def tool(name):
    """ca65 and ld65: $CC65_BIN, or on PATH."""
    at = os.environ.get("CC65_BIN")
    p = str(Path(at) / name) if at else shutil.which(name)
    if not p or not Path(p).exists():
        raise SystemExit(f"{name} not found: put cc65 on PATH or set CC65_BIN")
    return p


def bank0(source: str, files=None) -> bytes:
    """32 KB. files: name -> text or bytes, written beside the object for .include/.incbin."""
    with tempfile.TemporaryDirectory() as d:
        for n, v in (files or {}).items():
            (Path(d) / n).write_bytes(v.encode() if isinstance(v, str) else v)
        o, out = Path(d) / "a.o", Path(d) / "a.bin"
        subprocess.run([tool("ca65"), "-I", str(HERE), "-I", d, "--bin-include-dir", d, "-o", str(o),
                        str(HERE / source)], check=True)
        subprocess.run([tool("ld65"), "-C", str(HERE / "bank0.cfg"), "-o", str(out), str(o)], check=True)
        return out.read_bytes()


def finish(rom: bytes) -> bytes:
    """Pads to 32 KB and fills in the header's size and checksum."""
    b = bytearray(rom) + bytes(-len(rom) % 0x8000)
    if len(b) > 12 << 20:
        raise SystemExit("an image holds at most 12 MB")
    b[0x7FD7] = max(7, (len(b) - 1).bit_length() - 10)
    b[0x7FDC:0x7FE0] = b"\xFF\xFF\0\0"
    s = sum(b) & 0xFFFF
    b[0x7FDC:0x7FE0] = bytes((~s & 255, ~s >> 8 & 255, s & 255, s >> 8))
    return bytes(b)
