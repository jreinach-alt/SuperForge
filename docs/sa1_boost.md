# Boost — the whole per-frame update on the SA-1

> Status: LIVE. Proven by `game/sa1_boost_demo` (`tests/test_sa1_boost_demo.py`).
> Feature: `engine/features/boost` (S-CPU half) + `engine/features/sa1/sa1_boost.asm`
> (SA-1 half). Builds on the SA-1 board (docs/sa1.md). Where this file and
> the tree disagree, the tree wins.

`docs/sa1.md` §7 left one thing for v2: running a game's **whole update** on
the SA-1, with the S-CPU doing only the commit. That is Boost. A game opts in
with two lines in `game.toml`; its update code does not change between a
plain cart and an SA-1 cart.

## 1. Declaring it

```toml
cart  = "sa1"    # the SA-1 board (docs/sa1.md §2)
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
`--boost on|off` flips boost alone; `boost` on a board that is not `sa1` is
refused with a legible error.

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
byte-identical. A boost claim cannot be pinned with `at`.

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
multiply with identical bits on both CPUs (the maths unit boosted; two 8×8
products and a rounding fix-up plain), so the two builds compute the same
game. The test proves that bit-for-bit (§6).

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
  memory type, so this matters (docs/sa1.md, paper cuts).
- On the plain build `boost_frame` calls `boost_run` (same D/DB setup,
  `jsr`) and publishes at once. The plain demo also jumps into the FastROM
  mirror at boot, so the baseline is a fair 3.58 MHz S-CPU.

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
the count now running, updates per second and the count the sweep found. The
D-pad changes the count: UP/DOWN by 1, R/L by 8, from 1 to 128 (the OAM's
limit).

`make sa1_boost_demo` builds both images: `build/sa1_boost_demo.sfc`
(SA-1) and `build/sa1_boost_demo_plain.sfc` (LoROM).

**Measured** (`tests/test_sa1_boost_demo.py`, Mesen2; frame rate counted from
OAM changes per real second, never a game counter):

| region | plain cart (S-CPU, FastROM) | Boost (SA-1) | Boost / plain | at 128 objects: plain / Boost | update time, Boost / plain |
|---|---|---|---|---|---|
| NTSC | **16** objects at 60 fps | **104** at 60 fps | **6.5×** | 8.6 / 29.9 fps | **0.29×** |
| PAL | **19** objects at 50 fps | **124** at 50 fps | **6.5×** | 8.3 / 25.2 fps | **0.33×** |

"At 60 fps" means the boot sweep's count: it held one frame per update for
three attractor periods, and the test confirms a new OAM image every frame
at that count. The edge is soft: the update's cost depends on the sparks'
state (wall reflections; on the plain build the multiply's sign), so a count
or two above it drops a frame only now and then. "Update time" is frames per
update on the plain build over frames per update on Boost at 128 objects,
both counted from OAM over 3 s; both are whole frames per update there, so
the figure moves by a few hundredths between runs (NTSC plain read 7.6 and
8.6 fps in two runs). The counts are the throughput figure. The same workload on both CPUs: the state after each
update is bit-identical between the builds (§6).

## 6. Tests

`tests/test_sa1_boost_demo.py` runs one subprocess per (build, region)
(`tests/sbd_probe.py`):

- **state**: the objects' positions and velocities read out of BW-RAM
  (boosted) or WRAM (plain) at two idle instants ~150 updates apart, against
  `tools/sbd_reference.py` stepped over the same updates — every word;
- **OAM**: every frame's 544 bytes read from OAM, each equal to the
  reference's image for some update, never an older one than the frame
  before;
- **frame rate**: OAM changes per real second (master clock) at the count
  the game found, at that count + 1 and at 128;
- **the ratio**: Boost's count at least 3× plain's, and at 128 objects the
  update's time at most 1/3 of plain's;
- the SA-1's boot record; the allocator's two placements and its refusal.

## 7. On a console

- Needs FXPak firmware v1.12.0 or later (docs/sa1.md §9).
- Not yet checked on hardware: the S-CPU's OAM DMA from BW-RAM while the SA-1
  writes the other image in BW-RAM (the SA-1 waits during the DMA; the
  emulator models that, the board's exact stall is not measured); the WRAM
  idle stub keeping the S-CPU off the cart bus; and the SA-1's speed against
  the emulator's conflict model. The ratio on a console will differ from §5
  by however the board differs from the emulator.

## 8. Not done (v2+)

- An SA-1 → S-CPU completion IRQ. The S-CPU polls the mailbox once a frame,
  so a publish can wait up to a frame after the SA-1 finishes.
- Other output kinds: scroll values, tilemap rows and palette writes built
  in the block and committed by the S-CPU. Only OAM is wired.
- Scene changes driven from inside the update (the scene manager is S-CPU
  code; the update can only signal one).
