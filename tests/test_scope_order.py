"""No source names a scope before the text that opens it.

runtime: ~1 s - text only: no build, no emulator.

ca65 2.18, which Debian and Ubuntu ship as cc65 2.19, stops at `jmp fly::irq` when
`.scope fly` comes later in the file ("No such scope"); newer builds of ca65 resolve it at
the end. Nine games were written on a newer one and did not assemble with the package that
tools/setup.sh installs (2026-12-25). The way round: jump to a plain label and set it equal
to the scope's behind the include, `scene_irq = fly::irq`.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MAINS = sorted(p for p in (ROOT / "game").glob("*/main.asm"))
INCLUDE = re.compile(r'^\s*\.include\s+"([^"]+)"')
OPEN = re.compile(r"^\s*\.(?:scope|enum|struct)\s+(\w+)")
USE = re.compile(r"(?<![\w:])([A-Za-z_]\w*)::(?=\w)")


def lines(path, seen=()):
    """The file with its includes in place, as (file, line number, text). An include is
    looked for where a rail's own files can be; what is generated is not needed here."""
    for n, text in enumerate(path.read_text().splitlines(), 1):
        text = text.split(";", 1)[0]
        yield path, n, text
        m = INCLUDE.match(text)
        if m:
            near = [path.parent / m[1], MAIN_DIR[0] / m[1], *(ROOT / "game").glob(f"*/{m[1]}"),
                    *(ROOT / "engine/features").glob(f"*/{m[1]}"), ROOT / "vendor/tad" / m[1]]
            found = next((p for p in near if p.is_file()), None)
            if found and found not in seen:
                yield from lines(found, (*seen, path))


MAIN_DIR = [None]


def early(main):
    MAIN_DIR[0] = main.parent
    text = list(lines(main))
    opened = {}
    for i, (_, _, t) in enumerate(text):
        m = OPEN.match(t)
        if m:
            opened.setdefault(m[1], i)
    return [f"{p.relative_to(ROOT)}:{n}: {m[1]}::" for i, (p, n, t) in enumerate(text)
            for m in USE.finditer(t) if opened.get(m[1], -1) > i]


@pytest.mark.parametrize("main", MAINS, ids=lambda p: p.parent.name)
def test_no_scope_is_named_ahead_of_its_text(main):
    assert early(main) == []


def test_a_planted_one_is_found(tmp_path, monkeypatch):
    game = tmp_path / "game/x"
    (game / "scenes").mkdir(parents=True)
    (game / "main.asm").write_text('go:\n    jmp play::irq\n.include "scenes/play.asm"\n    jsr play::irq\n')
    (game / "scenes/play.asm").write_text(".scope play\nirq: rts\n.endscope\n")
    monkeypatch.setitem(globals(), "ROOT", tmp_path)
    assert early(game / "main.asm") == ["game/x/main.asm:2: play::"]
