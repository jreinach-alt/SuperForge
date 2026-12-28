# A game's measured VBlank peak (`[vblank_measured]`)

The allocator refuses a scene whose VBlank work can overrun line 0. It finds
the work by summing every feature's **declared peak**:
- the DMA bytes;
- 128 B of measured overhead per transfer after the first;
- each feature's declared NMI CPU time;
- scene_mgr's own NMI time.

The sum is safe, but it assumes every feature peaks in the same frame.

That assumption can refuse a game whose NMI fits. Take a scene that streams
sprite frames, palettes, a player frame, background columns and OAM. Each
feature declares its own worst frame, but those worst frames never happen
together. The declared sum then passes the budget although no real frame comes
near it.

## The option

A game may state, in its `game.toml`, the worst NMI it measured per scene, and
what measures it:

```toml
[vblank_measured]
source = "tests/test_replays.py: every replayed frame's NMI, from VBlank's start to the hook's end, plus scene_mgr's own time"
play = 5440        # scene id -> the worst NMI measured, in DMA-byte equivalents
```

For a scene listed there:
- **What decides:** the allocator, and its VERIFY step, check the measured
  figure against the VBlank budget (`[measured.vblank] usable_bytes_per_frame`)
  instead of the declared sum.
- **What it covers:** the figure stands for the whole NMI, from its entry to
  its end, scene_mgr's own time included, so nothing is added to it.
- **Too high a figure** is still refused.
- **The report** keeps the declared sum and adds that the measured peak
  decides, so a reader sees both.
- **Schema checks:** `source` is required, and so are scene ids that exist and
  positive byte counts (`tests/test_vblank_measured.py`).

A game that declares nothing allocates exactly as before.

## The game's side of the bargain

The figure is only as good as its measurement. The intended pattern:
- **Probe:** at the end of the NMI hook, latch the H/V counters
  (`$213F`, `$2137`, `$213C`, `$213D`) and keep the worst time since VBlank
  began.
- **Test:** the game's tests replay real play and assert that every frame's
  worst, converted to DMA-byte equivalents (8 master clocks a byte) plus
  scene_mgr's own time, stays within the declared figure.
- **Choosing the figure:** take the worst measured over the game's recorded
  play and add a margin.

If a later change makes the NMI heavier, those tests fail, though the
allocator stays satisfied.

## Why it matters

The scene_mgr NMI change that re-arms only the active HDMA channels made every
composition's real NMI shorter. Charging its now much smaller cost was right,
but it pushed games that sat just under the budget over it on paper. One game
that hit this:
- **Declared sum:** 45 B over the budget.
- **Measured worst NMI:** 5,366 B over all its recorded play, against a budget of 5,952 (it declares 5,568).
- **Cost of compliance otherwise:** cutting its declared peaks, which would
  have dropped sprite frames or background tiles in play.

This option lets such a game keep the true figure, backed by its own
measurement.
