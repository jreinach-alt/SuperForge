"""MesenRunner's startup sweep of leaked per-process Mesen homes.

`_detect_home_dir` gives each process `/tmp/mesen_home_<pid>`, removed by
`atexit`. A core dump or a `timeout` kill skips atexit, and nothing swept the
leak (engine re-arm audit-2 paper cut). `_sweep_stale_homes` removes the homes
of DEAD pids at the next startup and must touch nothing else: a live
process's home is its Screenshots/ poll and battery file, and removing it
would reintroduce the cross-contamination the per-pid default exists to stop.

Test surface: the directories on disk. A real dead pid (a child that has
exited and been reaped), a real live pid (a child that is still sleeping), our
own pid, and the names the sweep must never match (the shared home, xdist's
`gwN`, a pid with trailing junk, a symlink named like a stale home).
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SUPERFORGE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SUPERFORGE / "vendor"))

from mesen_runner import _sweep_stale_homes  # noqa: E402

pytestmark = pytest.mark.skipif(os.name != "posix", reason="kill(pid, 0)")


def _make(base, name):
    d = base / name
    (d / "Screenshots").mkdir(parents=True)
    (d / "Screenshots" / "x.png").write_bytes(b"x")
    return d


def test_only_homes_of_dead_pids_are_removed(tmp_path):
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()                                      # exited AND reaped
    live = subprocess.Popen([sys.executable, "-c",
                             "import time; time.sleep(60)"])
    try:
        gone = _make(tmp_path, f"mesen_home_{dead.pid}")
        alive = _make(tmp_path, f"mesen_home_{live.pid}")
        mine = _make(tmp_path, f"mesen_home_{os.getpid()}")
        shared = _make(tmp_path, "mesen_home")
        xdist = _make(tmp_path, "mesen_home_gw0")
        junk = _make(tmp_path, f"mesen_home_{dead.pid}x")
        target = _make(tmp_path, "elsewhere")
        link = tmp_path / f"mesen_home_{dead.pid + 1000000}"
        link.symlink_to(target)

        removed = _sweep_stale_homes(str(tmp_path))

        assert removed == [str(gone)]
        assert not gone.exists(), "a dead pid's home was left behind"
        for keep in (alive, mine, shared, xdist, junk, target):
            assert keep.exists(), f"{keep.name} must not be swept"
        assert (target / "Screenshots" / "x.png").exists()
        assert link.is_symlink(), "a symlink named like a stale home was followed"
    finally:
        live.kill()
        live.wait()


def test_a_missing_base_is_not_an_error(tmp_path):
    assert _sweep_stale_homes(str(tmp_path / "nope")) == []
