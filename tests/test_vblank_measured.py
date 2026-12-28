"""game.toml [vblank_measured] (docs/notes/vblank_measured.md): a game's
measured NMI peak decides its scenes' VBlank budget instead of the declared sum;
the table must say what measures it, name real scenes and give byte counts."""
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "allocator"))

from schemas import SchemaError, load_manifest  # noqa: E402

GAME = '''globals = ["scene_mgr"]

[[scene]]
id = "play"
features = []
'''


def manifest(tmp_path, extra):
    p = tmp_path / "game.toml"
    p.write_text(GAME + extra)
    return load_manifest(p)


def test_without_the_table_nothing_is_measured(tmp_path):
    m = manifest(tmp_path, "")
    assert m.vblank_measured == () and m.vblank_measured_source is None


def test_the_table_loads(tmp_path):
    m = manifest(tmp_path, '[vblank_measured]\nsource = "the replays"\nplay = 5440\n')
    assert dict(m.vblank_measured) == {"play": 5440}
    assert m.vblank_measured_source == "the replays"


@pytest.mark.parametrize("extra, why", [
    ('[vblank_measured]\nplay = 5440\n', "needs `source`"),
    ('[vblank_measured]\nsource = "the replays"\nmenu = 5440\n', "not declared"),
    ('[vblank_measured]\nsource = "the replays"\nplay = "5440"\n', "not a byte count"),
    ('[vblank_measured]\nsource = "the replays"\nplay = 0\n', "not a byte count"),
])
def test_a_bad_table_is_refused(tmp_path, extra, why):
    with pytest.raises(SchemaError, match=why):
        manifest(tmp_path, extra)
