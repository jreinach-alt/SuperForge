"""runtime: ~1 s, no emulator - MesenRunner.run_to_break returns only with the machine parked.

The core says "stopped" also while one of its own locks holds its thread, and a loaded host can take that thread off the
processor for the few reads that are to show the clock standing still. run_to_break used to return then, with
the machine running on: the next real break landed while the caller read its state, and the caller's next call took
it for the one it had been told of and resumed past it. Seen as a frame without a tick or without an NMI, one in some
tens of thousands, in tests/tw_rail_probe.py as it was. Here the core is a script, so that it happens every time.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor"))

from mesen_runner import MesenRunner  # noqa: E402


class Core:
    """A machine of breaks at given clocks. `pause`: at this clock its thread is held up once: the flag is up and
    the clock stands for a few reads, then it runs on."""

    def __init__(self, breaks, pause):
        self.breaks, self.pause = list(breaks), pause
        self.clock, self.stopped, self.held, self.skipped = 0, True, 0, []
        self.told = None

    def IsExecutionStopped(self):
        if not self.stopped:
            self._run()
        return self.stopped or self.held > 0

    def ResumeExecution(self):
        if self.stopped and self.clock in self.breaks and self.clock != self.told:
            self.skipped.append(self.clock)             # nobody had been told of this one
        self.stopped = False

    def _run(self):
        if self.held:
            self.held -= 1
            return
        self.clock += 5
        if self.pause and self.clock >= self.pause:
            self.pause, self.held = 0, 5
        elif self.clock in self.breaks:
            self.stopped = True


def runner(core):
    r = MesenRunner.__new__(MesenRunner)
    r._lib, r._frame_stepping = core, False
    r._require_breakpoint_api = lambda: None

    def clock():
        if not core.stopped:
            core._run()
        return core.clock
    r._master_clock = clock
    r.ppu_frame_count = lambda: core.clock // 1000
    return r


def follow(core, n):
    """A caller that reads for a while after each break it is told of, as a probe does."""
    r, seen = runner(core), []
    for _ in range(n):
        assert r.run_to_break(max_frames=60)
        seen.append(core.clock)
        core.told = core.clock if core.stopped else None
        for _ in range(100):                            # the host is slow here
            if not core.stopped:
                core._run()
    return seen


def test_every_break_is_told_of_when_the_flag_is_true():
    core = Core([200, 400, 600], pause=0)
    assert follow(core, 3) == [200, 400, 600] and not core.skipped


def test_a_pause_of_the_cores_thread_is_not_a_break_and_loses_none():
    core = Core([200, 400, 600], pause=300)
    assert follow(core, 3) == [200, 400, 600], "told of a break with the machine running"
    assert not core.skipped, f"resumed past the breaks at {core.skipped}"
