"""tools/sffx/new_game.py: a new SuperForge FX game as a copy of sffx_room.

runtime: ~1 s - files only: no build, no emulator. What is read is what the tool wrote:
the copied files and the two lists' files, in a copy of the few files it touches.
"""
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from sffx import new_game  # noqa: E402


@pytest.fixture
def tree(tmp_path):
    for d in ("game", "tools", "tests"):
        (tmp_path / d).mkdir()
    shutil.copytree(ROOT / "game/sffx_room", tmp_path / "game/sffx_room")
    for f in ("Makefile", "AGENTS.md", "tools/gen_sffx_room.py", "tests/test_sffx_room.py"):
        shutil.copy(ROOT / f, tmp_path / f)
    return tmp_path


def test_the_copy_names_only_itself(tree):
    new_game.make("cave_run", "CAVE RUN", tree)
    files = [p for p in (tree / "game/cave_run").rglob("*") if p.is_file()]
    assert len(files) == len([p for p in (ROOT / "game/sffx_room").rglob("*") if p.is_file()])
    for f in files + [tree / "tools/gen_cave_run.py", tree / "tests/test_cave_run.py"]:
        text = f.read_text()
        assert "sffx_room" not in text and "sfxr" not in text, f
        assert "GEM ROOM" not in text.upper() and "TO COPY" not in text.upper(), f
    read = lambda f: (tree / f).read_text()
    assert '.define SF_HDR_TITLE "CAVE RUN"' in read("game/cave_run/main.asm")
    assert '"CAVE RUN", 0' in read("game/cave_run/scenes/status.asm")
    for f in ("game/cave_run/game.toml", "game/cave_run/main.asm"):
        assert "cave_run - CAVE RUN." in read(f)
    assert read("game/cave_run/game.toml").count("cart = ") == 1
    for f in ("tools/gen_cave_run.py", "tests/test_cave_run.py"):
        compile(read(f), f, "exec")


def test_the_makefile_builds_it_apart_from_the_original(tree):
    """A block of its own, whose variables and directories are not the original's, and its
    name beside the original's in every list."""
    before = (tree / "Makefile").read_text()
    new_game.make("cave_run", "CAVE RUN", tree)
    text = (tree / "Makefile").read_text()
    block = text[text.index("# ---- cave_run:"):text.index("# ---- sffx_hall:")]
    assert "cave_run: $(BUILD)/cave_run.sfc" in block
    assert not re.search(r"SFXR|sfxr|sffx_room", block)
    own = before[before.index("# ---- sffx_room:"):before.index("# ---- sffx_hall:")]
    assert own in text                          # the original's block is untouched
    lists = len(re.findall(r"(?<![\w/])sffx_room(?=[ ;])", before.replace(own, "")))
    assert lists >= 4
    assert len(re.findall(r"sffx_room;? (?:run )?cave_run(?=[ ;])", text)) == lists
    assert re.search(r"^ +# +sffx_room cave_run ", (tree / "AGENTS.md").read_text(), re.M)


def test_what_exists_is_not_overwritten(tree):
    new_game.make("cave_run", "CAVE RUN", tree)
    was = (tree / "Makefile").read_text()
    for name in ("cave_run", "sffx_hall", "Cave", "../x"):
        with pytest.raises(SystemExit):
            new_game.make(name, "X", tree)
    with pytest.raises(SystemExit, match="21"):
        new_game.make("other", "A TITLE THAT IS TOO LONG", tree)
    assert (tree / "Makefile").read_text() == was and not (tree / "game/other").exists()
