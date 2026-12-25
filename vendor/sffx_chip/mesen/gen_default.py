# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""gp/default.gp as the C++ model's built-in program: gen_default.py OUT.inc"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gpasm

words = gpasm.assemble((ROOT / "gp" / "default.gp").read_text()).words
words = words + [0] * (gpasm.PROG_WORDS - len(words))
text = "// generated from gp/default.gp by mesen/gen_default.py\n" + "".join(
    "\t" + ", ".join(f"0x{w:09X}ull" for w in words[i:i + 8]) + ",\n" for i in range(0, len(words), 8))
out = Path(sys.argv[1])
if not out.exists() or out.read_text() != text:
    out.write_text(text)
