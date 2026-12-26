# Boost — the whole per-frame update on the SA-1

> Status: LIVE. Proven by `game/sa1_boost_demo` (`tests/test_sa1_boost_demo.py`).
> Feature: `engine/features/boost` (S-CPU half) + `engine/features/sa1/sa1_boost.asm`
> (SA-1 half). Builds on the SA-1 board (docs/notes/sa1.md). Where this file and
> the tree disagree, the tree wins.

`docs/notes/sa1.md` §7 left one thing for v2: running a game's **whole update** on
the SA-1, with the S-CPU doing only the commit. That is Boost. A game opts in
with two lines in `game.toml`; its update code does not change between a
plain cart and an SA-1 cart.

## 1. Declaring it

```toml
cart  = "sa1"    # the SA-1 board (docs/notes/sa1.md §2)
boost = true     # the update runs on the SA-1
globals = [..., "boost", ...]
```

`boost` is a boolean the allocator reads; the `boost` feature is what the
rail composes. The allocator CLI can override both, so ONE game builds two
ways:

| build | flags | update runs on | page | block |
|---|---|---|---|---|
| boosted | (none) | the SA-1, 10.74 MHz | I-RAM, 256 B, 256-aligned | BW-RAM, bank `$40` |
| plain | `--board plain` | the S-CPU, 3.58 MHz (FastROM) | S-CPU direct page | WRAM, bank `$7E` |

`--board plain` drops the cart and turns boost off (a plain LoROM cart).
`--boost on|off` flips boost alone. Two combinations are refused with a
legible error: `boost` on a board that is not `sa1`, and an `sa1` cart with
boost off (the S-CPU would run the update from slow ROM beside an idle SA-1,
a build nothing tests; the S-CPU build of a boost game is `--board plain`).

## 2. What the allocator moves

On a boosted build the allocator splits the composition:

- **The page** (class `bpage`, emitted like `dp`): every `[[claims.dp]]` with
  `boost = true`, and every `state.toml` scalar declared `@dp`. One 256-byte
  I-RAM claim (`ES_I_BOOST_PAGE`) backs it. Globals take the low bytes, each
  scene's copy follows.
- **The block** (class `bws`, emitted with `X`, `X_BANK`, `X_LONG`, `X_SIZE`):
  every `[[claims.wram]]` with `boost = true`, and every other `state.toml`
  variable. One BW-RAM claim (`ES_B_BOOST_WS`, a DMA source) backs it.
- Everything else stays where it was: S-CPU-only claims (the boost feature's
  own control words, the WRAM idle stub, the NMI's DMA list) keep `dp` / `wram`.

The globals include gains four constants the code assembles against:

| symbol | boosted | plain |
|---|---|---|
| `SF_BOOST` | 1 | 0 |
| `SF_BOOST_PAGE` | `$3000` + the page offset (the S-CPU's view of I-RAM) | 0 |
| `SF_BOOST_PAGE_SA1` | the page offset (the SA-1's view of I-RAM) | 0 |
| `SF_BOOST_DB` | `$40` (BW-RAM) | `$7E` (WRAM) |

On a plain build the same claims and variables place exactly as they did
before Boost existed: every pre-existing rail's allocator output and ROM are
byte-identical. A boost claim cannot be pinned with `at` (refused when the
feature loads; `test_a_pinned_boost_claim_is_refused`).

## 3. THE UPDATE CONTRACT

The game supplies two routines and names them:

```asm
boost_game_update  = play::update   ; one whole update
boost_game_present = play::present  ; S-CPU, after each publish
```

The update runs **A16 I16, D = the page, DB = the block's bank**, on
whichever CPU the build chose. It addresses page variables `z:US_X`, block
arrays `a:US_Y, x`, and reaches nothing else: no PPU, no WRAM, no S-CPU
direct page, no `f:` long addresses into either. Its inbox, written by the
S-CPU before each kick, sits in the page:

| word | meaning |
|---|---|
| `ES_BST_PAD` | the pad, as read this frame |
| `ES_BST_PRESS` | presses accumulated since the last update started |
| `ES_BST_DT` | frames between the last two update starts (how long the previous update took) |
| `ES_BST_OBUF` | the OAM image to write: offset 0 or 544 within `ES_BST_OAM` |

Its output is a whole 544-byte OAM image in the block. `bst_mul_q8` is a
multiply, `floor(v * k / 256)`, with identical bits on both CPUs: boosted, the
SA-1's maths unit; plain, the PPU's signed 16×8 multiplier (`$211B`/`$211C` →
`$2134-6`), which BG modes 0-6 leave free and which answers at once — the
S-CPU's fastest *general* multiply for this shape. It is still the engine's
generic multiply: the plain build is the same game code, with no hand
specialisation (see §5, "What the plain build is"). Its k operand is signed
8-bit, so for k ≥ 128 the routine adds v back. Both paths, and `tools/sbd_reference.py`, agree with `floor(v*k/256)`
on all 16,777,216 (v, k) pairs (checked by a numpy model of each path). On
the emulator the two builds' states match the reference at the snapshots of
§6. The plain path's one condition: nothing that can interrupt the update (an
NMI, HDMA or an IRQ) may write M7A-M7D or BG1HOFS/VOFS (`$210D`/`$210E`,
`$211B`-`$211E`). `$211B`/`$211C` take their two bytes through a write-twice
latch that those registers share, so a write between the two halves of the
multiplier's operand silently replaces its low byte and corrupts the plain
build's maths. A game that scrolls BG1 from its NMI or from HDMA would be
fine on the SA-1 cart and wrong on the plain one. **This is documented, not
enforced:** the `boost` feature claims only M7A and M7B, and the allocator
does not today refuse a feature that claims BG1HOFS/VOFS or M7C/M7D alongside
it (v2, §8).

## 4. The split tick

```
S-CPU main loop                       SA-1
  input_read, sm_tick
    boost_frame:
      busy and not done? -> return
      done -> publish (front = obuf, present)
      kick: inbox, obuf = front ^ 544,
            sa1_call(boost_game_update)  ->  sa1x_boost_enter:
  boost_frame_sync (WAI in WRAM)              D = page, DB = $40
NMI: boost_nmi_commit                         jsr update ... rts
     DMA 544 B front -> OAM                   mailbox done
```

- The update may span frames. The S-CPU keeps its 60 (50) Hz NMI and shows
  the last published image until the next is ready, so the player sees a lower
  frame rate, never a torn one: OAM only ever holds a whole image.
- `boost_frame_sync` waits for NMI on a stub copied into WRAM (`bst_idle`),
  so the S-CPU is not fetching from the cart while the SA-1 runs. On the
  emulator the SA-1 pays a wait when the S-CPU's last access was the same
  memory type, so this matters (docs/notes/sa1.md, paper cuts).
- On the plain build `boost_frame` calls `boost_run` (same D/DB setup,
  `jsr`) and publishes at once. The plain demo also jumps into the FastROM
  mirror at boot (only on a board without the SA-1: on an SA-1 cart bank
  `$80` is a Super MMC block, not a mirror), so the baseline is a 3.58 MHz
  S-CPU.
- Besides the update, the S-CPU does the commit every frame: the OAM DMA,
  one HUD text run, the present half after each publish, input.

### When the SA-1 fails

`boost_init`, `boost_run` and `boost_frame` pass the sa1 feature's carries up
(docs/notes/sa1.md §3): C SET means the update CPU failed them. Then:

| cause | `BST_STOP` | also |
|---|---|---|
| `sa1_boot` timed out (never signed in) | `0001` | sa1 `FLAG` bit 0 |
| `boost_run`: `sa1_call` refused, or `sa1_wait` timed out | `0002` | `FLAG` bit 3 or bit 1 |
| an update still running after `BST_TIMEOUT` (60) frames | `0004` | — |
| `boost_frame`: `sa1_call` refused the kick | `0008` | `FLAG` bit 3, `REF` + 1 |

Each failure counts once in `BST_SKIP`, and boost stops: no update is started
again, and **nothing a refused or abandoned update drew is published** — the
screen keeps the last update that finished. `BST_BUSY` is set only after
`sa1_call` returns C clear, and the inbox is written only after `sa1_poll`
says nothing is in flight, so a refusal can neither publish a buffer the SA-1
never wrote nor rewrite a running job's inputs.

## 5. The demo: `game/sa1_boost_demo`

Sparks on damped springs, each pulled toward its own point of a patch that a
moving attractor carries (the offset comes from the spark's index), reflected
off the screen edges. Per object: `SBD_SUBSTEPS` physics substeps per axis,
each two `bst_mul_q8` products, then one OAM entry.

At boot the game sweeps the object count. COARSE: it climbs by 8 while each
count holds one frame per update for 128 updates (one attractor period).
FINE, from the last count that held (or from 128): each count must hold for
384 updates; a miss before any count is confirmed steps down by one, a miss
after one ends the sweep on the confirmed count. The HUD shows the board,
the count now running, updates per second and the count the sweep found
(and, boosted, the failure readout of §7). The
D-pad changes the count: UP/DOWN by 1, R/L by 8, from 1 to 128 (the OAM's
limit).

`make sa1_boost_demo` builds both images: `build/sa1_boost_demo.sfc`
(SA-1) and `build/sa1_boost_demo_plain.sfc` (LoROM).

**Measured** (`tests/test_sa1_boost_demo.py`, Mesen2):

| region | **update time, Boost / plain** | most at full rate: plain / Boost | count ratio | at 128 objects: plain / Boost |
|---|---|---|---|---|
| NTSC | **0.26×** (27 vs 103 sparks per stretch) | 27 / 105 at 60 fps | 3.9× | 12.0 / 29.9 fps |
| PAL | **0.27×** (33 vs 124) | 32 / 126 at 50 fps | 3.9× | 12.6 / 25.2 fps |

- **Update time** is the figure to quote, for this
  workload (see "What the plain build is" below). Both builds
  start an update right after the NMI and are read at the same park
  scanline; the sparks each has finished by then (the update loop's own
  index, read off I-RAM or WRAM, the same count every update) are the sparks
  each CPU updates in the same real time. Their ratio is Boost's time per
  spark over plain's. The plain build's own per-frame progress (29 NTSC)
  agrees.
- **Most at full rate** is the boot sweep's count: it held one frame per
  update for three attractor periods, and the test confirms a new OAM image
  every frame there (OAM changes per real second, master clock). The edge is
  soft: the cost depends on the sparks' state (wall reflections), so a count
  or two above it drops a frame only now and then. The count ratio is larger
  than the inverse of the update-time ratio because the plain frame also
  holds the S-CPU's commit work, which Boost runs beside the update. It
  depends on the workload: this one is multiply-heavy (16 multiplies per
  spark per update).
- **At 128 objects** both builds take whole frames per update (NTSC plain 5,
  Boost 2; PAL plain 4, Boost 2), so that frame rate is the update time
  rounded up to frames.
- Before the plain baseline used the PPU multiplier (it made two 8×8 products on the
  S-CPU's unsigned unit), plain held 16 / 19 sparks and the counts read 6.5×;
  that compared against a slower S-CPU than necessary.

**What the plain build is, and what the ratio means.** The plain build runs
the same game code on the S-CPU (FastROM, 3.58 MHz fetches), calling the
engine's generic `bst_mul_q8` through the PPU's multiplier. It has no hand
specialisation. Both multiplies in the update loop have a constant k (`SBD_K`
= 8 and `SBD_DAMP` = 240), and a programmer writing the S-CPU version by hand
would replace them with shifts and one subtract (16 of these multiplies run
per spark per update). That variant was not built; the audit's rough
estimate is that it could roughly halve the plain update time. So the
**0.262× (NTSC) / 0.266× (PAL) update-time ratio is what this demo's code
measures, not the best an S-CPU could do**: a hand-tuned S-CPU build could be
roughly twice as fast, which would put the ratio nearer 0.5×. The same holds
for the count ratio and the 128-object figures. The comparison is "the same
source on each CPU", which is what Boost offers a game author; it is not a
claim about the SA-1 against an optimised S-CPU.

## 6. Tests

`tests/test_sa1_boost_demo.py` runs one subprocess per (build, region)
(`tests/sbd_probe.py`):

- **state**: the objects' positions and velocities read out of BW-RAM
  (boosted) or WRAM (plain) at two idle instants, against
  `tools/sbd_reference.py` stepped over the same updates — every word. Twice
  per run: at 3/4 of the best count (~150 updates apart, an update well inside
  a frame) and at 128 (240 frames, every update spanning several frames);
- **OAM**: every frame's 544 bytes read from OAM in both of those spans, each
  equal to the reference's image for some update, in order, never an older
  one than the frame before; at 128, at least 120 distinct sprite positions
  (every spark has its own target);
- **frame rate**: OAM changes per real second (master clock) at the count
  the game found, at that count + 1 and at 128;
- **the comparison**: update time per spark (above) at most 1/3 of plain's,
  the full-rate count at least 3× plain's, and at 128 at least twice the
  frame rate;
- **failure** (`tests/sbd_fault_probe.py`, both regions): after ~300 healthy
  updates the running ROM is patched so the SA-1 refuses the next kick, or
  never finishes the next update. The final OAM must be the reference image of
  the spark state in BW-RAM (the last update that finished, nothing stale),
  nothing must publish after the in-flight update, and the HUD rows read back
  from VRAM must show `SKIP 0001` and the `STOP` / `FLAG` / `REF` codes;
- **failure before the first publish** (same probe, both regions): the SA-1's
  reset handler, or the scene's `init` (the update's one-time setup job), is
  patched to `bra *` before frame 1. Boost must stop with `STOP 0001` /
  `0002`, count one skip, leave every OAM entry parked and the front image
  unflipped, keep the S-CPU's frame counter running, and the HUD rows read
  back from VRAM must show the cause;
- **HUD**: on healthy runs the diagnostic rows read back from VRAM are all
  zero, `WAIT` equal to the sa1 record;
- the SA-1's boot record; the allocator's two placements and its three
  refusals (boost off an SA-1 cart, an SA-1 cart with boost off, a pinned
  boost claim).

## 7. On a console

- `sa1_boost_demo` and its plain build both ran on a console, as earlier builds
  than today's. The HUD readings below were not written down (docs/notes/sa1.md §9).
  Use FXPak firmware v1.12.0 or later.
- **The HUD reads out failures** (boosted build, rows 4-5, hex):
  `FLAG` / `WAIT` / `REF` are the sa1 diagnostic record (docs/notes/sa1.md §9:
  flag bits, the boot job's poll count, `sa1_call` refusals), `SKIP` counts
  updates refused or abandoned, `STOP` is the cause above. Healthy:
  `FLAG 0000`, `WAIT` a small count (emulator `01DC`), `REF 0000`,
  `SKIP 0000`, `STOP 0000`. A frozen picture with `STOP` non-zero is a
  diagnosed failure, not a hang.
- Not measured on hardware: the S-CPU's OAM DMA from BW-RAM while the SA-1
  writes the other image in BW-RAM (the SA-1 waits during the DMA; the
  emulator models that, the board's exact stall is not measured); the WRAM
  idle stub keeping the S-CPU off the cart bus; and the SA-1's speed against
  the emulator's conflict model. The ratio on a console will differ from §5
  by however the board differs from the emulator.
- **Plain ROM, PPU multiplier.** The plain build's multiply reads `$2134-6`
  straight after writing `$211B`/`$211C`, relying on the multiplier having
  no read delay (fullsnes and the emulator agree; the emulator computes the
  product at read time, so it cannot show a delay). Check the plain ROM's
  HUD on the console: a hardware difference would show as the sparks
  wandering off the reference, not as a freeze. The boosted build does not
  use it.

## 8. Not done (v2+)

- Enforce the plain build's latch condition (§3): have `boost` also claim
  BG1HOFS/BG1VOFS and M7C/M7D, or have the allocator warn when a composed
  feature claims them.
- A strength-reduced S-CPU version of the demo, to measure the plain
  baseline's best case (§5).
- An SA-1 → S-CPU completion IRQ. The S-CPU polls the mailbox once a frame,
  so a publish can wait up to a frame after the SA-1 finishes.
- Other output kinds: scroll values, tilemap rows and palette writes built
  in the block and committed by the S-CPU. Only OAM is wired.
- Scene changes driven from inside the update (the scene manager is S-CPU
  code; the update can only signal one).
