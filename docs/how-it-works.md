# Under the hood

You don't need any of this to play, or to make a game. It's here for the curious, and for
agents who like to know why.

- [Sharing out a small console](#sharing-out-a-small-console)
- [One cart, both regions](#one-cart-both-regions)
- [What each demo does](#what-each-demo-does)
- [How it is tested](#how-it-is-tested)
- [What is where](#what-is-where)

## Sharing out a small console

A SNES has very little of everything, and every part of a game wants some of it. Most
homebrew settles who gets what by convention. A tilemap sits at VRAM
word `$6000` because a comment says so. A subsystem takes direct-page bytes
`$A0`–`$AF` because nothing else looked like it was using them. HDMA channel 5
belongs to the gradient effect until the day two effects both want it. The
claims live in comments, header files and the author's memory, and nothing
checks them — so each feature works, and the *combination* is where they
collide, silently: a corrupted tilemap, a sprite that vanishes at one camera
position, a subsystem that works fine until another one is switched on.

So SuperForge asks each part of a game to write down what it needs, and works out the
seating plan itself.

- Features declare what they need in `feature.toml`; games in `game.toml` /
  `state.toml`; the machine's real limits live in `allocator/substrate.toml`.
  The main claim classes are `vram`, `wram`, `dp`, `cgram`, `oam`, `hdma`,
  `rom`, `dma`, `dma_init`, `reg`, `spc` and `sram`; the chip boards add
  `gsu_ram`, `iram`, `bwram`, `msu1` and `sffx_ram` — see `allocator/schemas.py`.
- `allocator/allocate.py` packs the claims and **emits symbols** into
  `build/*.inc` + `build/symbol_map.json`. Nothing is hand-placed.
- **If it does not all fit, the build stops** and says what collided. It is better to
  hear it then than to go looking for a garbled screen later. `make toy-bad` checks
  that the refusal still works: it passes only when the allocator says no.
- **A raw address literal stops the build** (`allocator/no_literals.py`). Addresses,
  channel numbers and register values come from the allocator, never from memory.

The developer's own game state is a first-class consumer of the same allocator,
at global or scene scope, handed back as named symbols — there is no hunting
for a free byte. Scene-scoped bytes are reused between scenes, which is why a
title screen does not have to reserve Mode 7's VRAM.

The hardest things to fit on this machine are split screens, big scrolling Mode 7 worlds
and proportional fonts. Each works alone, and each runs into something else the moment
it has company. All three are in `game/` and `engine/features/`, sharing nicely.

## One cart, both regions

In the 16-bit days a European console often played the American game as it was, and
played it at 83.2% of the speed.

Here one cartridge does both. A game states its per-frame rates against
a **tick**; `engine/features/region` reads the console's own region line once
at boot and `engine/features/tick_scale` scales that tick by the measured
frame ratio, carrying the fraction between frames. Everything downstream keeps
saying "move one step" — what a step *is* becomes a property of the timebase.
The same ROM then covers the same distance per **second** on both machines.

It is opt-in, per game. **36 of the 43 games compose it**, and 34 of those are
measured (`aurora` and `mill` are not), at a
real-time parity band of **0.994–1.027** against the **0.832** an uncompensated
game reads. The other seven decline in their own
`game.toml`: all are determinism trials whose frame-indexed sweeps are the
thing under test. NTSC does not move — the picture is pixel-identical against
every pre-change image, per game.
[`docs/98`](98_region_fleet_landing.md) has the band, the exemptions and
the two one-time deferrals with the addenda that converted them.

## What each demo does

The clips are recorded from the ROMs in this repository, at full speed, and cut so that they
loop: [`reports/gallery_loop_seams.md`](../reports/gallery_loop_seams.md) has the seams.
The showcases with a chip have pages of their own: [IRONWORKS](../game/ironworks/README.md),
[ALPENGLOW](alpenglow.md), [NIGHTWHEEL](nightwheel.md) and [LAST LIGHT](106_last_light.md).

### `mode7_flight` — "SKY RUNNER"

![mode7_flight: free flight over a Mode 7 floor](img/gif_mode7_flight.gif)

The d-pad turns, B is the throttle, L and R climb and dive.

Free flight over a Mode 7 perspective floor with **player-driven altitude**.
The exact pose table for 256 headings × 81 altitudes is 12.7 MB against a
512 KB ROM ceiling, so the pose is baked as the two factors it decomposes into
(~28 KB, exact on both axes) and joined per frame by one hardware multiply per
coefficient per scanline. 60 fps with **zero dropped ticks over 240 frames of
worst-case input**, and the whole join measured at well under half the frame —
both asserted live off the shipping binary in `tests/test_mode7_flight.py`.

| | | |
|---|---|---|
| ![spawn](img/m7f_01_spawn.png) | ![at the ceiling](img/m7f_02_ceiling.png) | ![the same world at night](img/m7f_07_night.png) |
| the spawn | climbing to the ceiling | the free-running day/night clock |

The clock is the one axis the clip cannot hold: a full cycle is 2,048 frames,
34 s at 1:1, so the stills carry the poles the loop has no room for.

### `m7_oshoot`

![m7_oshoot — a run-and-gun on a spinning Mode 7 arena](img/gif_m7_oshoot.gif)

A run-and-gun on a spinning Mode 7 arena. The pivot re-pins to the player every
frame; everything but the hero is projected onto the turning floor through the
render matrix's **transpose**, and the gameplay runs entirely in world space and
never reads the matrix.

### `split_v_fight`

![split_v_fight — a two-player fight whose camera splits with the fighters](img/gif_split_v_fight.gif)

A two-player fight on a shared stage, where the camera splits because the
fighters do. Two cameras onto **one** VRAM copy of the stage, clipped to
opposite screen halves by PPU window 1 and diverging with the fighters'
distance. Watch the divider: it grows out of nothing as the pair back off to
the arena walls, and the ridge and treeline on one side of it stop lining up
with the ones on the other — the two halves are looking at different stretches
of the same stage. Walking back in closes it to an invisible seam, where the
halves are pixel-identical. Then they trade, in close, where the separation is
small enough that the view stays merged: two pads, life bars, a 3-2-1-FIGHT
round start, a swing with active frames, and a jump that clears one.

### `split_h_2p_demo`

![split_h_2p_demo — two Mode 7 cameras over one plane, one frame](img/gif_split_h_2p_demo.gif)

Two **independent** Mode 7 cameras in a single frame, and neither one solves a
perspective matrix: each band streams a ROM-resident per-scanline pose table
straight through indirect HDMA, so the whole per-frame cost is a handful of
VBlank stores. The two floors turn opposite ways from their own world positions
while 24 entities — two tracking the cameras, 22 steering their own waypoint
loops — are projected into **both** bands every frame. One cart runs it at speed
on either console: a second baked movement table at the PAL magnitude, picked at
scene enter, puts PAL at a measured **0.9997–1.0009** of NTSC's real-time rate
with no repeated state step.

### `mode7_explore`

![mode7_explore — a streamed Mode 7 overworld and a town interior](img/gif_mode7_explore.gif)

A streamed Mode 7 overworld far larger than VRAM, a Mode 7 ⇄ Mode 1 swap into a
town interior, and a mosaic transition between them — three subsystems that
have to share the frame, VRAM and the DMA budget without a single hand-placed
address between them.

### `meteor_event`

![meteor_event — a mid-level Mode 1 to Mode 7 cutscene](img/gif_meteor_event.gif)

A mid-level Mode 1 ⇄ Mode 7 cutscene. The walking level freezes, its BG
platforms are **captured into sprites** so they survive the mode swap, and the
meteor grows on the affine plane behind them. The handover is a declared
40-slot OAM claim, not an unbounded trick.

### `boss_saucer`

![boss_saucer — the saucer is the Mode 7 background](img/gif_boss_saucer.gif)

The saucer *is* the Mode 7 background — it grows in out of the star field,
then dives at you, the matrix zooming it from a 71-pixel disc to a 141-pixel
one and back, four times a fight. At the top of each dive it aims a sight line
out of the glowing emitter at its own belly, straight down at the lane you are
standing in, and a beat later fires a lance along it: strafe out of the line
during the telegraph, and get back under the saucer, because your shots only
land from underneath. It reuses the scale-track feature the `boss` game
declares, with **zero edits to that feature**: composition, which is the whole
point.

### `railshooter`

![railshooter — depth from a decoupled pinhole projection](img/gif_railshooter.gif)

Depth from a decoupled pinhole (1/z) projection, explicitly *not* the Mode 7
matrix inverse: pre-drawn size tiers and a depth-sorted OAM emit that never
sorts.

### `racer`

![racer — a kart flat out on a streamed Mode 7 circuit](img/gif_racer.gif)

A kart on a Mode 7 perspective floor, flat out around a sixteen-corner circuit
sixteen times the size of the VRAM window it streams through. Course and
handling are one design: a 153 px full-speed turning circle against 232 px of
drivable road, so every corner is takeable at the cap and none of them is free.
The map is the collision ground truth — off the road the kart drags down to a
crawl — and a day-night wash walks the sky and the floor. It is also the
**channel-pressure** rail: seven of the eight HDMA channels live in one frame,
two of those numbers shared with claims that run in VBlank.

### `lakeside`

![lakeside — a lake you can see the bed through](img/gif_lakeside.gif)

A lakeshore where the water is really water. The bed is drawn once and the
surface is a second layer the hardware blends over it as the screen is
painted, so you look *through* the water rather than at a picture of it. A
wave shades the sand wet and the backwash gives it back dry, with no palette
repainted anywhere.

### `heathaze`

![heathaze — a desert road with the air shimmering over it](img/gif_heathaze.gif)

A desert road with the air shimmering over it. Every scanline below the
horizon is drawn from a slightly different row of the world, so the ground and
the road boil. The vertical axis is the whole trick — sliding rows sideways
only shears the picture. The sky and ridge above the band never move, which is
what makes it read as heat.

### `smelter`

![smelter — steel plates rising over molten metal, column by column](img/gif_smelter.gif)

A foundry floor where every eight-pixel column scrolls on its own, bent by a
**third background layer the hardware reads as data instead of drawing** — one
number per column, once a frame, no HDMA. Two neighbouring columns of molten
metal can be forty pixels apart. A knight rides one of the plates, colliding
against the same word the picture is drawn from.

### `mill`

![mill — a machine hall where each column moves on the axis its own word names](img/gif_mill.gif)

The same layer as data, one mode over. **Mode 4 fetches one word per column
and bit 15 picks that column's axis**, so a drop hammer pumps vertically while
the conveyor eight pixels right of it runs sideways — two adjacent numbers in
one 64-byte transfer. The rent: a vertically displaced column cannot carry a
floor, so the holes in the deck are what the effect costs.

### `aurora`

![aurora — a night sky and a cursive card, drawn without a palette](img/gif_aurora.gif)

An end-credits card in mode 3, built for the **absence** of a palette: its sky
is drawn from 2048 colours on a budget of zero, leaving all 256 CGRAM words to
the hills, figures and lettering. **161 of the sky's 166 distinct colours are
not in CGRAM at all.** The trade is paid in the open — nothing to *cycle*, so
colour animation is 311,296 B of CHR traffic.

`microzero` is the smallest complete game: title, a time trial, results, and back to the
title. Every game is built and checked by the `gates:` block of the
[`Makefile`](../Makefile), and `make rail-registered` stops the build if one is missing from
a place it has to be named.

## How it is tested

These are rules the tree is held to by a gate, not intentions.

- **Cycle-accurate, in lockstep.** Tests drive Mesen2 headless through a
  `Machine` API that is loaded parked and advances only by synchronous calls —
  no free-run, no wall-clock waits, no timeouts. Those properties are absent
  from the surface rather than policed by lint
  ([`docs/53`](53_deterministic_harness_settlement.md)).
- **Tests read the rendered output.** VRAM, OAM, CGRAM or screenshot pixels —
  never a proxy variable that "should be" a function of the picture. A test
  that passes while the feature is silently broken is worse than no test.
- **No test may be calibrated against the host clock.** Waits are in emulated
  frames; when the picture is the assertion, the capture lands on an absolute
  frame. `make time-check` enforces it, the baseline is empty, and the single
  override form requires a written reason
  ([`docs/45`](45_time_coupling_gate.md)).
- **The gates are falsified, not trusted.** `make falsify` plants a defect per
  guarded behaviour and requires the **artifact md5 to move** before it will
  even run the tests — a plant that never reached the binary used to read as a
  pass — then requires the named tests to go red and the tree to restore
  exactly ([`docs/46`](46_falsification_harness.md)).
- **The budgets are pins, and pins are tripwires.** VBlank 5,952 B/frame and a
  worst-case 60 fps frame of 305,348 master clocks are *measured* numbers in
  `allocator/substrate.toml`; `make measure` re-measures and fails on drift.
- **Landing evidence is a citable artifact, not a badge.** `make bare-check`
  runs every gate in `make gates` and the full test suite from a fresh clone of
  HEAD, and measures every ROM image against its own header. The images it
  demands are derived from what the gate block builds, so one that stops being
  built goes red by name. It records the result, with its SHA, in
  `build/bare_check.json`.

### The whole set of checks

```bash
make toy                # the allocator from end to end, and the toy ROM
make toy-bad            # passes only if the allocator refused
make width-check        # processor-width lint, no findings allowed
python3 -m pytest tests/ -q     # the tests, on the emulator
make bare-check         # everything, in a clean clone of HEAD
```

Run the tests on a machine that isn't busy: a few compare host speeds or drive a debugger in
real time, and can fail under load. [`docs/44`](44_bare_check_migration.md) says what
`make bare-check` does and doesn't cover.

## What is where

```
allocator/   the declarative allocator + the collision and no-literals gates
engine/      the 65816 engine — features/ (231 dirs), toy/ (the smallest thing
             the allocator can prove) and toy_bad/ (its infeasible twin)
game/        43 games and 17 chip ROMs — a game.toml, its scenes, and the
             game's own state.toml
tests/       pytest, driving ROMs on the cycle-accurate emulator
tools/       setup, the linters, asset generators, the render/capture scripts
vendor/      vendored and self-contained: the emulator harness, fonts, ROM
             headers, the CPU probes, the reference sources they measure, and
             sffx_chip/, the emulated SuperForge FX chip (GPL)
docs/        the hardware substrate, the feature register, and the gate and
             harness documents
```

Two files carry the working rules, in this order:

| file | job |
|---|---|
| [`CLAUDE.md`](../CLAUDE.md) | the **rules** — the seven non-negotiables |
| [`AGENTS.md`](../AGENTS.md) | the **operating manual** — what to run, how the allocator changes the way you write code, the anti-patterns already paid for |

Then [`docs/01`](01_substrate_reference.md) — the hardware budget and the
constraints the allocator solves against. What each feature supplies and claims
is [`docs/09`](09_feature_register.md), which `make register` gates against
the tree; [`docs/08`](08_feature_register_spec.md) is the spec that
register is written to. The design story — what this engine is, why it is
shaped this way, and what holds it true — is [`design.md`](../design.md).
