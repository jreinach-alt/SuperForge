# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "tools", ROOT / "tests"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from mesen import emu  # noqa: E402,F401  the emulator core loads before numpy
