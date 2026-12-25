<p align="center"><img src=".github/superforge-logo.svg" alt="SuperForge: build worlds in 16 bits" width="640"></p>

# What is SuperForge?

**Have an idea for an SNES game? Bring your imagination, your artwork, and your
AI coding agent. SuperForge provides the rest.**

SuperForge is an open-source SNES game development framework built for humans
**and AI agents**. Describe the game you want to make, supply your graphics and
creative direction, and let your agent work with a framework designed to turn
those ideas into real, playable Super Nintendo games.

## SuperForge FX: a 3D chip of our own

<img src="docs/img/gif_ironworks.gif" width="512" alt="Ironworks: a machine goes up in flames in front of the player, who takes a hit and then shoots a way past three more to the furnace hall">

***Ironworks**, a first-person shooter in two zones, with sound: machines that hunt
you, two weapons, a key, a boss. The chip draws every picture as you play
([its page](game/ironworks/README.md)).*

In the 1990s a cartridge could carry a processor of its own. We designed one for
the SNES, and a kit to make games for it.

- **What it draws.** Textured, lit, depth-buffered triangles: 224 x 144 pixels in
  256 colours, 30 pictures a second, up to 368 triangles in a picture. The
  console's own processor runs the game and hands the chip a list.
- **Where it has run.** In our build of the Mesen2 emulator, and on one console, a 1992
  SNES with an FXPak Pro flash cart (Rev D): our test ROM `sffx_first` on 2026-12-24,
  and on 2026-12-25 Ironworks, played for about eight minutes at 30 pictures a second,
  with no picture sent late. Both were earlier builds; what you build here has run in
  the emulator only ([details](docs/chips.md#what-has-run-on-a-real-console)).
- **On your own console: not yet.** The chip needs a core of its own for the FXPak Pro
  and a firmware for the cart that knows it. Neither is published yet.
- **How to try it.** `make sffx-core` builds the emulator (once, about 5 minutes on
  an idle machine with eight cores), `make ironworks` builds the game, and
  `python3 tools/play.py build/ironworks.sfc` opens it in a window.
- **How to make your own.** `make sffx_room` builds a small game that is there to be
  copied, and [`docs/sffx.md`](docs/sffx.md) takes you from there to a game of your own. Your agent can start from this: *"Make me a small 3D game on
  SuperForge FX."*

## Featured: ALPENGLOW

<img src="docs/img/gif_alpenglow.gif" width="420" alt="ALPENGLOW: a mail plane over the harbour at sunset, met by the lighthouse"> <img src="docs/img/gif_alpenglow_arch.gif" width="420" alt="ALPENGLOW: out of the valley, through the arch, into the moonlight">

A film of 2:49 for the SuperFX, the 3D chip of the original cartridges: a small
mail plane carries the evening post from a city to a mountain village, from
sunset to moonlight. The plane, the buildings and the cliffs are solids the chip
draws live. The ground, the sky and the far peaks were painted in advance; the
console streams, turns, scrolls and colours them live. In the canyon, for about
12 seconds, the rock walls and the ground are finished pictures, drawn in advance
and streamed from the ROM.

`make alpenglow` builds it, and [`docs/alpenglow.md`](docs/alpenglow.md) tells how
it is made. The cut just before this one was watched on a console on
2026-12-25; an earlier one ran there whole, 5,079 pictures, none late. The film as it
stands differs in the markings of one road and in a painted lane, and has not itself run
on one. (A warning for the very first consoles is [below](#enhancement-chips).)

## What your agent gets

You don't need to teach your agent the intricacies of 65816 assembly, manually
map out the SNES's limited memory, or explain how its graphics hardware works.
**We've already done the hard work of making the platform understandable to an
AI agent.**

SuperForge provides the building blocks, hardware constraints, resource
management, working examples, and automated tests that help an agent build
games for the actual SNES—not a browser simulation or a modern engine dressed
up in 16-bit graphics.

**And this isn't just a proof of concept.** The repository includes 43
games demonstrating everything from traditional 2D gameplay to Mode 7 flight,
split-screen effects, and other advanced SNES techniques, and seventeen more ROMs
that drive a chip on the cartridge: SuperFX, SA-1, MSU-1, and one of our own.
Each builds into a real `.sfc` ROM, with automated tests that boot the game in
an emulator and verify its output. One game made with the kit has a home of its
own: [sf-gt](https://github.com/jreinach-alt/sf-gt/releases/latest), a complete
career racing game for the stock SNES, with an optional MSU-1 build that adds an
intro film.

Under the hood, SuperForge uses a declarative resource allocator to manage the
SNES's notoriously constrained hardware. Your agent declares what each game
feature needs, and the build system checks whether those features can coexist
before generating the ROM. Instead of spending its time fighting memory
collisions and obscure hardware limitations, your agent can focus on building
your game.

**Your idea. Your art. Your agent. A real Super Nintendo game.**

## The games

`game/` holds **43 games and 17 ROMs for enhancement chips** built this way. Each
one composes declared features, builds to a ROM of 524,288 bytes (five small games:
65,536; `alpenglow`, `nightwheel` and the SuperForge FX ROMs: 1 to 4 MB), and ships
tests that boot that ROM on a cycle-accurate emulator and read the rendered output
back. The clips further down are theirs; this is one of them:

![mode7_flight — free flight over a Mode 7 floor](docs/img/gif_mode7_flight.gif)

*`mode7_flight` ("SKY RUNNER") — the d-pad turns, B throttles, L/R climb and
dive, and altitude drives the perspective scale.*

## The idea

SNES homebrew claims its scarce resources by convention. A tilemap sits at VRAM
word `$6000` because a comment says so. A subsystem takes direct-page bytes
`$A0`–`$AF` because nothing else looked like it was using them. HDMA channel 5
belongs to the gradient effect until the day two effects both want it. The
claims live in comments, header files and the author's memory, and nothing
checks them — so each feature works, and the *combination* is where they
collide, silently: a corrupted tilemap, a sprite that vanishes at one camera
position, a subsystem that works fine until another one is switched on.

SuperForge's answer: **you do not allocate resources, you declare them, and the
build proves the declaration.**

- Features declare what they need in `feature.toml`; games in `game.toml` /
  `state.toml`; the machine's real limits live in `allocator/substrate.toml`.
  The main claim classes are `vram`, `wram`, `dp`, `cgram`, `oam`, `hdma`,
  `rom`, `dma`, `dma_init`, `reg`, `spc` and `sram`; the chip boards add
  `gsu_ram`, `iram`, `bwram`, `msu1` and `sffx_ram` — see `allocator/schemas.py`.
- `allocator/allocate.py` packs the claims and **emits symbols** into
  `build/*.inc` + `build/symbol_map.json`. Nothing is hand-placed.
- **An infeasible composition stops the build.** That is the feature, not an
  obstacle: a design answer arriving at build time instead of as a corruption
  bug three sprints later. `make toy-bad` exists to prove the refusal still
  works, and it exits 0 only when the allocator *refused*, on the collision.
- **A raw address literal stops the build** (`allocator/no_literals.py`). You
  physically cannot hardcode an address, a channel number, or a register
  encoding. Collisions are unexpressible, not merely detected.

The developer's own game state is a first-class consumer of the same allocator,
at global or scene scope, handed back as named symbols — there is no hunting
for a free byte. Scene-scoped bytes are reused between scenes, which is why a
title screen does not have to reserve Mode 7's VRAM.

None of this is hypothetical damage. The three subsystems that are hardest to
land on this machine — split-mode rendering, large-world Mode 7 streaming, and
variable-width fonts — are precisely the ones that fail as *compositions*: each
works alone, and each collides with something else over a resource neither side
ever wrote down. Making the composition provable is the whole design, and all
three of them are in `game/` and `engine/features/` because of it.

## One cart, both regions

The 16-bit era's standard PAL conversion shipped the NTSC game unchanged and
let a 50 Hz console play it at 83.2% speed. European players spent a
generation complaining about it, and it is still the normal homebrew answer.

This kit's answer is a declared one. A game states its per-frame rates against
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
[`docs/98`](docs/98_region_fleet_landing.md) has the band, the exemptions and
the two one-time deferrals with the addenda that converted them.

## The showcase

Fourteen of the library's games, and what each one proves. Every clip is recorded
from the committed ROM at full gameplay speed, one GIF second to one gameplay
second, and cut so it rejoins itself — the loop points and their measured seams
are in [`reports/gallery_loop_seams.md`](reports/gallery_loop_seams.md).

### `mode7_flight` — "SKY RUNNER"

The clip above, under "The games", is this game.

Free flight over a Mode 7 perspective floor with **player-driven altitude**.
The exact pose table for 256 headings × 81 altitudes is 12.7 MB against a
512 KB ROM ceiling, so the pose is baked as the two factors it decomposes into
(~28 KB, exact on both axes) and joined per frame by one hardware multiply per
coefficient per scanline. 60 fps with **zero dropped ticks over 240 frames of
worst-case input**, and the whole join measured at well under half the frame —
both asserted live off the shipping binary in `tests/test_mode7_flight.py`.

| | | |
|---|---|---|
| ![spawn](docs/img/m7f_01_spawn.png) | ![at the ceiling](docs/img/m7f_02_ceiling.png) | ![the same world at night](docs/img/m7f_07_night.png) |
| the spawn | climbing to the ceiling | the free-running day/night clock |

The clock is the one axis the clip cannot hold: a full cycle is 2,048 frames,
34 s at 1:1, so the stills carry the poles the loop has no room for.

### `m7_oshoot`

![m7_oshoot — a run-and-gun on a spinning Mode 7 arena](docs/img/gif_m7_oshoot.gif)

A run-and-gun on a spinning Mode 7 arena. The pivot re-pins to the player every
frame; everything but the hero is projected onto the turning floor through the
render matrix's **transpose**, and the gameplay runs entirely in world space and
never reads the matrix.

### `split_v_fight`

![split_v_fight — a two-player fight whose camera splits with the fighters](docs/img/gif_split_v_fight.gif)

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

![split_h_2p_demo — two Mode 7 cameras over one plane, one frame](docs/img/gif_split_h_2p_demo.gif)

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

![mode7_explore — a streamed Mode 7 overworld and a town interior](docs/img/gif_mode7_explore.gif)

A streamed Mode 7 overworld far larger than VRAM, a Mode 7 ⇄ Mode 1 swap into a
town interior, and a mosaic transition between them — three subsystems that
have to share the frame, VRAM and the DMA budget without a single hand-placed
address between them.

### `meteor_event`

![meteor_event — a mid-level Mode 1 to Mode 7 cutscene](docs/img/gif_meteor_event.gif)

A mid-level Mode 1 ⇄ Mode 7 cutscene. The walking level freezes, its BG
platforms are **captured into sprites** so they survive the mode swap, and the
meteor grows on the affine plane behind them. The handover is a declared
40-slot OAM claim, not an unbounded trick.

### `boss_saucer`

![boss_saucer — the saucer is the Mode 7 background](docs/img/gif_boss_saucer.gif)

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

![railshooter — depth from a decoupled pinhole projection](docs/img/gif_railshooter.gif)

Depth from a decoupled pinhole (1/z) projection, explicitly *not* the Mode 7
matrix inverse: pre-drawn size tiers and a depth-sorted OAM emit that never
sorts.

### `racer`

![racer — a kart flat out on a streamed Mode 7 circuit](docs/img/gif_racer.gif)

A kart on a Mode 7 perspective floor, flat out around a sixteen-corner circuit
sixteen times the size of the VRAM window it streams through. Course and
handling are one design: a 153 px full-speed turning circle against 232 px of
drivable road, so every corner is takeable at the cap and none of them is free.
The map is the collision ground truth — off the road the kart drags down to a
crawl — and a day-night wash walks the sky and the floor. It is also the
**channel-pressure** rail: seven of the eight HDMA channels live in one frame,
two of those numbers shared with claims that run in VBlank.

### `lakeside`

![lakeside — a lake you can see the bed through](docs/img/gif_lakeside.gif)

A lakeshore where the water is really water. The bed is drawn once and the
surface is a second layer the hardware blends over it as the screen is
painted, so you look *through* the water rather than at a picture of it. A
wave shades the sand wet and the backwash gives it back dry, with no palette
repainted anywhere.

### `heathaze`

![heathaze — a desert road with the air shimmering over it](docs/img/gif_heathaze.gif)

A desert road with the air shimmering over it. Every scanline below the
horizon is drawn from a slightly different row of the world, so the ground and
the road boil. The vertical axis is the whole trick — sliding rows sideways
only shears the picture. The sky and ridge above the band never move, which is
what makes it read as heat.

### `smelter`

![smelter — steel plates rising over molten metal, column by column](docs/img/gif_smelter.gif)

A foundry floor where every eight-pixel column scrolls on its own, bent by a
**third background layer the hardware reads as data instead of drawing** — one
number per column, once a frame, no HDMA. Two neighbouring columns of molten
metal can be forty pixels apart. A knight rides one of the plates, colliding
against the same word the picture is drawn from.

### `mill`

![mill — a machine hall where each column moves on the axis its own word names](docs/img/gif_mill.gif)

The same layer as data, one mode over. **Mode 4 fetches one word per column
and bit 15 picks that column's axis**, so a drop hammer pumps vertically while
the conveyor eight pixels right of it runs sideways — two adjacent numbers in
one 64-byte transfer. The rent: a vertically displaced column cannot carry a
floor, so the holes in the deck are what the effect costs.

### `aurora`

![aurora — a night sky and a cursive card, drawn without a palette](docs/img/gif_aurora.gif)

An end-credits card in mode 3, built for the **absence** of a palette: its sky
is drawn from 2048 colours on a budget of zero, leaving all 256 CGRAM words to
the hills, figures and lettering. **161 of the sky's 166 distinct colours are
not in CGRAM at all.** The trade is paid in the open — nothing to *cycle*, so
colour animation is 311,296 B of CHR traffic.

---

The other 29 games are in `game/` — among them `microzero`, the smallest
complete game and the gate the whole architecture was bet on: title → a
single-track time-trial race → results → title, one 524,288-byte ROM, globals
surviving the scene edges and scene bytes reused across them. The `gates:` block
of the [`Makefile`](Makefile) is the working inventory — every one is built and
checked there. `make rail-registered` fails the build if a game is missing from
any of the places it has to be named.

## Enhancement chips

The engine can also build for carts that carry an extra chip. A game opts in by
composing the chip's feature; the allocator then derives the cartridge header,
hands out the chip's memory, and refuses what the board cannot run. A game that
does not opt in is an ordinary cart.

Four chips are supported, and a ROM can use one of the first three. MSU-1 goes with
any of them.

| chip | what it gives you | start with |
|---|---|---|
| **SuperForge FX** | textured, depth-buffered 3D: our own chip (top of this page) | `sffx_room` |
| **SuperFX** | solid shapes in flat colours, on real cartridges since 1993 | `gsu_demo` |
| **SA-1** | a second, faster processor for your game code or a bitmap | `sa1_demo` |
| **MSU-1** | recorded music and video from the flash cart's card | `msu1_demo` |

ALPENGLOW, NIGHTWHEEL, LAST LIGHT and the MSU-1 film player copy data beside HDMA. On
the very first SNES consoles (CPU version 1) that can crash. Not tested there; our console
is version 2 ([`docs/chips.md`](docs/chips.md)). The SuperForge FX games
do not do it.

### NIGHTWHEEL

![NIGHTWHEEL — a great wheel docks and turns](docs/img/gif_nightwheel.gif)

A machine that hauls up the moon, on the SA-1 (`make nightwheel`,
[`docs/nightwheel.md`](docs/nightwheel.md)). The great wheel, its pinion and the moon
are turned and scaled live, 30 pictures a second; the tower round them is stored
art. It plays by itself; touch the pad and you drive it.

### LAST LIGHT

![LAST LIGHT](docs/img/last_light.png)

A 70 second racing film for the MSU-1 (`make last_light`,
[`docs/106`](docs/106_last_light.md)). It was rendered in advance on a PC; the console
plays it at 30 pictures a second with its own soundtrack. It needs two big files
beside the ROM, `last_light.msu` (126 MB) and `last_light-1.pcm` (12 MB). They come
with the release and are not in git; `make last-light-content` renders them again.

### The smaller demos

| chip | demos | what they show |
|---|---|---|
| **SuperForge FX** | `ironworks`, `sffx_room`, `sffx_hall`, `ironworks_tour`, `warden` | a first-person shooter in two zones with sound, a small complete game to copy, a hall of pillars, flames and stained glass to fly through, two maps of sixteen rooms to fly through, and a fight with a machine that shoots back |
| **SuperFX** | `gsu_demo`, `gsu_m7_demo` | flat-shaded 3D solids, on a background layer and as sprites over a moving Mode 7 floor |
| **SA-1** | `sa1_demo`, `sa1_boost_demo` | a rotozoom drawn by either processor, and a game whose whole update runs on the second one |
| **MSU-1** | `msu1_demo`, `msu1_fmv_demo` | CD-quality music, and a 40 s film in 256 colours at 30 fps, in sync with its soundtrack |

Their speeds were measured in the emulator.

**On real hardware** (one 1992 NTSC SNES with an FXPak Pro flash cart):

- **SuperForge FX**: `sffx_first` ran, 30 pictures a second and none late, and the
  hall in it was then flown freely with the pad. Ironworks was played for about eight
  minutes. Both were earlier builds, with the chip's old cart type.
- **ALPENGLOW**: the cut just before this one was watched; an earlier one ran whole,
  5,079 pictures, none late. The final film has not itself run there.
- **NIGHTWHEEL** was watched, and a whole round counted: 2,431 pictures, none late.
  Since then it has had two repairs that only a PAL console would notice.
- **LAST LIGHT** was watched and heard: picture and sound are right.
- The smaller demos for the other three chips have all run there, several of them as
  earlier builds. No PAL console has run any of this.

[`docs/chips.md`](docs/chips.md) has the exact list, and says which chip to
reach for.

That console also turned up a fault no emulator shows: a general-purpose DMA
on channel 5 hangs it. The allocator now refuses one in every game, and
`gsu_copytest` is a ROM you can run to check your own console and cart.

## Quick start

```bash
bash tools/setup.sh     # ca65/ld65, libSDL2, MesenCore.so, Pillow, numpy, pytest, pyyaml
make toy                # the allocator end to end + the toy ROM -> 32,768 B
make microzero          # the smallest complete game             -> 524,288 B
make mode7_flight       # the showcase game                      -> 524,288 B
make sffx-core          # the emulator with our 3D chip (minutes, once)
make sffx_room          # the smallest 3D game for it          -> 1,048,576 B
python3 tools/play.py build/microzero.sfc   # play any of them: a window, sound, keyboard
make toy-bad            # the collision gate: passes iff the ALLOCATOR refused
make width-check        # width-tracking lint, strict, zero findings
python3 -m pytest tests/ -q             # the suite, on the emulator
make bare-check         # the landing gate: the whole block, in a clone of HEAD
```

Everything runs from the repo root and nothing outside it is required.
Run the tests on a machine that is not busy: a few of them compare host
speeds or drive a debugger in real time, and can fail under heavy load.
`make bare-check` is the landing gate — it clones HEAD into a scratch directory
and runs the whole gate block there, so the build sees only committed content
and none of your working tree's stale artifacts. What that does and does not
buy: [`docs/44`](docs/44_bare_check_migration.md).

## Try it

```bash
git clone https://github.com/jreinach-alt/SuperForge.git && cd SuperForge
```

Open the clone in your coding agent and walk through these prompts in order;
prompt 2 is where your own idea enters.

1. > Set up this repo (`bash tools/setup.sh`), then build the `mode7_flight`
   > game and capture screenshots of it running (`tools/shot_mode7_flight.py`).
   > Show me the pictures and tell me what I'm looking at.

2. > My game idea: *\<a few sentences — genre, camera, the core mechanic, one
   > signature moment\>*. Read this repo's docs and its game library, then
   > tell me honestly: (a) which parts of my idea this engine already proves —
   > name the game in `game/` that demonstrates each part; (b) which parts are
   > near — existing features composed in a new way; (c) which parts would be
   > new engine work, and what resources they would have to claim; (d)
   > anything that fights this hardware itself, and the design adjustment that
   > would fit it. Don't sell me — if a piece doesn't fit, say so and show me
   > the nearest thing that works.

3. > Take the library game nearest my idea and make a small visible change: a
   > palette, the backdrop gradient, a piece of HUD text. Rebuild it and show
   > me before/after screenshots. Tell me which files you touched and what the
   > allocator had to say about it.

4. > Scaffold a new game under `game/` for my idea: a `game.toml` composing
   > the features it needs, a first scene that boots and renders its world
   > (static is fine), my game's own state declared through the allocator, and
   > a test that boots the ROM and reads the rendered output back. Build it,
   > run the test, screenshot it. If a feature my idea needs doesn't exist
   > yet, stub the scene so the composition still allocates, and name the gap.

5. > Implement the first playable slice of my core mechanic: the one
   > interaction that makes it your game. Wire input, motion, and one
   > collision-or-feedback response. Hold 60 fps — prove it the way the
   > library games do, by measuring, not estimating — and show me screenshots
   > of the mechanic working.

Each prompt has a matching lesson in [`docs/lessons/`](docs/lessons/), and the
two companion docs carry the map:
[`docs/capability_envelope.md`](docs/capability_envelope.md) for what the
library already proves,
[`docs/hardware_for_your_idea.md`](docs/hardware_for_your_idea.md) for what
the machine itself will and will not do.

## How it is tested

These are rules the tree is held to by a gate, not intentions.

- **Cycle-accurate, in lockstep.** Tests drive Mesen2 headless through a
  `Machine` API that is loaded parked and advances only by synchronous calls —
  no free-run, no wall-clock waits, no timeouts. Those properties are absent
  from the surface rather than policed by lint
  ([`docs/53`](docs/53_deterministic_harness_settlement.md)).
- **Tests read the rendered output.** VRAM, OAM, CGRAM or screenshot pixels —
  never a proxy variable that "should be" a function of the picture. A test
  that passes while the feature is silently broken is worse than no test.
- **No test may be calibrated against the host clock.** Waits are in emulated
  frames; when the picture is the assertion, the capture lands on an absolute
  frame. `make time-check` enforces it, the baseline is empty, and the single
  override form requires a written reason
  ([`docs/45`](docs/45_time_coupling_gate.md)).
- **The gates are falsified, not trusted.** `make falsify` plants a defect per
  guarded behaviour and requires the **artifact md5 to move** before it will
  even run the tests — a plant that never reached the binary used to read as a
  pass — then requires the named tests to go red and the tree to restore
  exactly ([`docs/46`](docs/46_falsification_harness.md)).
- **The budgets are pins, and pins are tripwires.** VBlank 5,952 B/frame and a
  worst-case 60 fps frame of 305,348 master clocks are *measured* numbers in
  `allocator/substrate.toml`; `make measure` re-measures and fails on drift.
- **Landing evidence is a citable artifact, not a badge.** `make bare-check`
  runs every gate in `make gates` and the full test suite from a fresh clone of
  HEAD, and measures every ROM image against its own header. The images it
  demands are derived from what the gate block builds, so one that stops being
  built goes red by name. It records the result, with its SHA, in
  `build/bare_check.json`.

## The library

An allocator that refuses bad compositions is only worth something if good
compositions are plentiful, varied and hard. So the bar this engine is held to
is a library of finished games rather than a feature checklist. All 43 declare
their features in a `game.toml`, take every address from the allocator, build to
a byte-exact ROM, and are verified by booting that ROM and reading what the PPU
actually produced.

They crowd the hardware's hard corners on purpose — perspective and affine
Mode 7, world streaming larger than VRAM, window-clipped dual cameras, scanline
IRQs, mid-level video-mode swaps, per-scanline HDMA colour, sprite pools, SRAM
saves, audio — and, more to the point, they make those things share one frame,
one VRAM and one DMA budget at once. That is the case where convention fails
and a proof does not.

## The repo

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
| [`CLAUDE.md`](CLAUDE.md) | the **rules** — the seven non-negotiables |
| [`AGENTS.md`](AGENTS.md) | the **operating manual** — what to run, how the allocator changes the way you write code, the anti-patterns already paid for |

Then [`docs/01`](docs/01_substrate_reference.md) — the hardware budget and the
constraints the allocator solves against. What each feature supplies and claims
is [`docs/09`](docs/09_feature_register.md), which `make register` gates against
the tree; [`docs/08`](docs/08_feature_register_spec.md) is the spec that
register is written to. The design story — what this engine is, why it is
shaped this way, and what holds it true — is [`design.md`](design.md).

## Sponsor

SuperForge is free and zlib-licensed. If it is useful to you, you can
support its development at
[github.com/sponsors/jreinach-alt](https://github.com/sponsors/jreinach-alt).

## Licence

SuperForge's first-party code is under the zlib licence — see
[`LICENSE`](LICENSE) — with one folder apart: `vendor/sffx_chip/`, the emulated
SuperForge FX chip, is under the GNU GPL (version 2 or later) because it is built
into a GPL emulator. No ROM contains anything of it.
Vendored and generated components carry their own terms, recorded per component
in [`NOTICE`](NOTICE).
