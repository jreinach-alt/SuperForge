# The SA-1 board — a second 65816 on the cart

> Status: LIVE. Proven by `game/sa1_demo` (`tests/test_sa1_demo.py`,
> `tests/test_sa1_cart.py`). Feature: `engine/features/sa1`. Where this file and
> the tree disagree, the tree wins.

The SA-1 is a second 65816 on the cartridge, clocked at 10.74 MHz, with its
own 2 KiB of fast RAM (I-RAM), the cart's RAM (BW-RAM, up to 256 KiB), a
multiply/divide unit, a DMA unit and a **character conversion** unit that
turns a packed bitmap into SNES tiles on the fly. This engine models it as a
board a feature declares, so a rail opts in by composing one feature.

## 1. When to reach for it

- Work that is **arithmetic-heavy and does not need the PPU**: software
  rendering into a bitmap, physics over many objects, path-finding,
  decompression. The SA-1 runs it while the S-CPU keeps its frame.
- Anything that wants a **bitmap** rather than tiles: draw into BW-RAM as
  linear pixels and let character conversion hand the PPU tiles.

It does not help PPU-bound work (VRAM bandwidth, HDMA, OAM). The SA-1 cannot
reach the PPU, WRAM or the S-CPU's direct page; everything it reads or writes
lives in ROM, I-RAM or BW-RAM.

## 2. The board in the allocator

A feature declares the board with a top-level key:

```toml
name = "sa1"
role = "feature"
cart = "sa1"
```

Composing any such feature (directly or through `depends`) makes the whole ROM
an SA-1 cart. From then on:

| what | where it comes from |
|---|---|
| map mode `$23` at `$FFD5`, chipset `$34` at `$FFD6` | `SF_HDR_MAP_MODE`, `SF_HDR_CART_TYPE` in the globals inc; `vendor/rom/header.inc` picks them up |
| BW-RAM size at `$FFD8` | the sum of the composition's `bwram` claims, rounded to `1024 << n` |
| `$420D` = 0 (the S-CPU stays on slow ROM) | `SF_HDR_MEMSEL`; `vendor/rom/init.inc` writes it |
| `$2200-$23FF` literal ports | opened in the map's `io_allowed`, and in any feature file whose `feature.toml` declares the board |
| the link | `vendor/rom/sa1_512k.cfg` — the 512 KiB LoROM layout plus one exported symbol, `SF_LD_CART_SA1`, which `sa1.asm` imports: linking the feature against a plain config fails |

Two new claim classes, both program-wide (the board is a ROM-lifetime fact,
so placement is one free list over every scene's closure):

```toml
[[claims.iram]]          # SA-1 I-RAM: $3000-$37FF from both CPUs
name = "mbox"
bytes = 8
at = 0x700               # optional pin (offset into I-RAM)

[[claims.bwram]]         # BW-RAM: $40:0000+ from both CPUs
name = "bitmap"
bytes = 8192
dma_source = true
```

Emitted symbols: `ES_I_<NAME>` (the `$3xxx` address both CPUs use),
`ES_I_<NAME>_OFS`; `ES_B_<NAME>` (16-bit), `_BANK`, `_LONG` (`$40xxxx`),
`_OFS`, and the SA-1-only bitmap views `_BMP4_LONG` / `_BMP2_LONG` at `$60`.

**Refusals** (`allocator/allocate.py: resolve_cart`): an `iram`/`bwram` claim
in a composition that is not an SA-1 cart (those memories are open bus
anywhere else); an `sram` claim on an SA-1 cart (it has no `$70` window — a
save belongs in a `bwram` claim); demand over the chip (2 KiB I-RAM,
256 KiB BW-RAM); more than one board. `no_literals` refuses a hand-written
`$3xxx` inside an iram claim and a `$40xxxx` / `$60xxxx` inside a bwram claim,
naming the symbol.

**Memory map**, both CPUs (default Super MMC banks, which `sa1_boot` writes
explicitly): ROM 0-2 MiB at `$00-$3F:$8000-$FFFF` exactly as LoROM, so every
existing ROM placement means the same thing on this board; I-RAM at
`$00-$3F:$3000-$37FF`; BW-RAM at `$40-$4F`. The SA-1 also sees I-RAM at
`$0000-$07FF` — its direct page and stack live there — and BW-RAM as a 2- or
4-bit bitmap at `$60-$6F`.

## 3. Boot and the call-a-routine API

All in `engine/features/sa1/sa1.asm`; every routine carries a CONTRACT.

| routine | CPU | what |
|---|---|---|
| `sa1_boot` | S-CPU | holds the SA-1 in reset, sets its reset/NMI/IRQ vectors, write-enables I-RAM and BW-RAM for the S-CPU, releases it with a message nibble, and waits (at most 65,536 polls) for the SA-1 to sign a boot record in I-RAM. C set = timed out |
| `sa1_call` | S-CPU | A = a bank-0 routine, X = a 16-bit argument. Queues the job and raises the SA-1's IRQ. Non-blocking. **Refuses** (C set, nothing written) while the last job is still in flight |
| `sa1_poll` | S-CPU | Z set once the last call has finished |
| `sa1_wait` | S-CPU | waits until it has, at most 65,536 polls (~0.7 s; C set = timed out): for short jobs only, a frame-scale job is polled |
| `sa1x_dma_rom_iram` | SA-1 | normal DMA, cart ROM → I-RAM, from a 7-byte descriptor |
| `sa1x_cc1_arm` | SA-1 | puts the DMA unit in character-conversion type 1 |
| `sa1_cc1_open` / `sa1_cc1_close` | S-CPU | run one conversion (§5) |

**The job contract.** The SA-1 sits in `WAI`. `sa1_call` writes the routine
and argument to the mailbox (`ES_I_SA1_MBOX`), bumps a call sequence and
writes CCNT with the IRQ bit. The SA-1's IRQ handler acknowledges, runs the
routine with **A16 I16 DB=0**, X = the argument and an **undefined D** — the
routine sets its own D, because on the SA-1 `D = $0000` IS I-RAM offset 0 —
then publishes the sequence as done and writes its low nibble to SCNT (readable
at `$2300`; no S-CPU IRQ is raised, completion is polled). One job at a time:
call again only after `sa1_poll` reports done — `sa1_call` refuses a second
call while one is in flight (it would overwrite the routine pointer under the
running job) and counts the refusal in the diagnostic record (§9). The
refusal protects the mailbox only: **do not write the job's parameters (its
I-RAM inputs) while a job is in flight** — poll first, then write, then call;
a caller that writes before calling has already rewritten a running job's
inputs when the refusal comes back. `sa1_demo` branches on the returned carry,
skips the image on a refusal and counts it (`US_SKIPS`).

The boot record (`ES_I_SA1_SIG`) is the proof the SA-1 ran: `"S1"`, a signed
product from the SA-1's maths unit (an SA-1-side port the S-CPU cannot use),
the S-CPU's boot message read back through CFR, and a ready byte written last.

**Width discipline** is per CPU: both are 65816s and neither assumes the
other's P. The reset handler forces native A16/I16 first thing; the IRQ
handler states its widths, pushes everything and forces A16/I16/DB=0 before
publishing so a sloppy job cannot corrupt the handshake.

**One boot hazard, now designed out**: a reset leaves the SA-1's own I-RAM
write protection at "all protected", so until CIWP is written, a push to the
I-RAM stack is dropped. The reset handler therefore writes CIWP with a LONG
store before it touches the stack or DB (the earlier `pea`/`plb` order loaded
DB from random power-on I-RAM, and the boot hung on some power-on seeds).

## 4. The shared bus

- **The S-CPU stays on slow ROM.** The board's ROM interface is shared; the
  allocator emits `MEMSEL = 0` for an SA-1 cart.
- The SA-1 waits a cycle whenever both CPUs want the same memory at once. In
  the emulator this is charged against the S-CPU's LAST access, so an S-CPU
  idling in `WAI` after a ROM fetch still costs the SA-1 a cycle on every ROM
  access. The cure the demo uses is to run the SA-1's hot loop **from I-RAM**:
  `sa1d_init_job` DMAs the kernel (`rz_rows`, position-independent) into an
  iram claim and the job calls the copy. That took the SA-1 from 5.0 to 4.0
  frames per image.
- Poll from the frame loop, not in a tight loop: `sa1_poll` once per tick
  costs nothing; `sa1_wait` spins on I-RAM from ROM.
- BW-RAM costs the SA-1 two cycles per access; I-RAM and ROM one.

## 5. Character conversion — type 1

**We use type 1** (the S-CPU-driven, "automatic" conversion): the SA-1 never
touches the pixels a second time. The bitmap is packed 4-bit linear in BW-RAM
(left pixel in the low nibble, 64 bytes per 128-pixel row). To present half of
it (64 rows = 128 tiles), in VBlank:

1. `sa1_cc1_open` — A = CDMA (`$11`: 4bpp, 16 tiles per bitmap row), X = the
   half's BW-RAM offset, Y = a 64-byte I-RAM buffer's offset (pinned to a
   64-aligned slot by its claim). It writes CDMA, SDA, then DDA, and waits for
   SFR bit 5.
2. A GP-DMA reads **BW-RAM at the bitmap's address** — `$40:X` — into
   VMDATA. While the conversion is open, those reads return planar tiles in
   tile order instead of bitmap bytes. 4096 B per VBlank on a declared
   VBlank channel, into the CHR set NOT on screen; after the second half,
   BG12NBA flips to that set, so no frame shows half of one image over half
   of another (two 257-tile CHR claims).
3. `sa1_cc1_close` — CDMA bit 7 ends it, SIC acknowledges.

**The source address names bank `$40`.** `sa1_cc1_open` writes it as the third byte
(`$2234`). Until 2026-12-22 it wrote 0, which emulators accept and the FXPak core
(sd2snes+ 3.0.1) does not: it then keeps the low 13 bits and reads the first 8 KiB of
BW-RAM, whatever was asked for. NIGHTWHEEL broke on a console this way
([`nightwheel.md`](nightwheel.md) §10). `sa1_demo`'s second bitmap starts at `$2000`, so
its earlier builds showed the first one instead there; the image turns slowly, which
hides it. `tests/test_sa1_source_bank.py` holds the byte in the built ROMs. Its other
half runs the check ROM on an emulator that plays the board's rule; that needs an
optional core, built by hand from `vendor/mesen_patches/sa1_cart_rule.patch`, and is
**skipped** after a normal setup. Confirmed on a console on 2026-12-24
(NTSC, FXPak Pro, results read back over USB): a source in bank 0 brought 1,280 of 3,328
tiles wrong, the same source in bank `$40` none, with the SA-1 drawing or asleep, and with the
cart's autosave off or on. The normal DMA
(`sa1x_dma_rom_iram`) takes a whole 24-bit ROM address and is not affected.

The SA-1 arms the unit once (`sa1x_cc1_arm`, DCNT = `$B0`). Each half is its
own open/close pair rather than one continuous 8 KiB pass: each conversion
starts at an SDA the hardware is documented to accept (aligned to a bitmap
tile-row), so nothing depends on how real silicon counts past the first.

The test compares the VRAM CHR with tiles Python builds from its own re-render
of the kernel, encoded from the PPU's tile format — not from the conversion
algorithm — so a match is a statement about the chip.

## 6. Maths unit and DMA

- **Maths unit** (`$2250-$2254`, result `$2306-$230A`): signed 16×16 multiply
  in 5 SA-1 cycles. The demo's per-image matrix (`rz_mul`) uses it on the
  SA-1; the S-CPU path uses a shift-add with the same bits out.
- **Normal DMA** ROM → I-RAM at 10.74 MHz: the sine table and the kernel copy
  at boot (`sa1x_dma_rom_iram`).

## 7. Running the game's update on the SA-1

The mailbox is enough to put a rail's **per-frame update** on the SA-1: the
tick calls `sa1_call(update_job)` early and `sa1_poll`s before the frame sync,
or — as the demo does — lets the job span frames and picks the result up when
it is done. The constraint is the memory model, not the API: the job's state
must live where the SA-1 can address it — **I-RAM or BW-RAM claims**, not
`state.toml`'s DP/WRAM words — and its output reaches the PPU through the
S-CPU (an NMI-hook DMA from BW-RAM, or character conversion).

What this engine does **not** do is run an *unmodified* rail's update on the
SA-1: scene state is S-CPU direct page and WRAM by construction, which the
SA-1 cannot see, and the PPU is the S-CPU's. Doing that ("the whole update,
no code changes") needs the allocator to place a scene's state in BW-RAM and
the engine to split each tick into an SA-1 half and an S-CPU commit half.
That is **Boost** (docs/notes/sa1_boost.md): `cart = "sa1"` plus `boost = true`
moves a game's state into I-RAM and BW-RAM, runs its whole update on the
SA-1, and leaves the S-CPU the commit (the OAM DMA, the HUD, the game's present half); `--board plain` builds the same
game for a LoROM cart. The update must still be written to Boost's contract
(D = the page, DB = the block, no PPU); an unmodified rail does not boost.

**What the demo measures, and what it does not.** `tests/test_sa1_demo.py`
reads two figures off the emulator, same kernel, same ROM, A switching the
CPU. Read them for what they are:

- **It is the demo PIPELINE's throughput**, images presented per real
  second (VRAM changes counted every frame), not a CPU-speed ratio. Each
  image is also two VBlanks of presenting, and the two modes pay for that
  differently: the S-CPU draws only once the previous present has finished
  (its overrunning tick would hold the NMI hook off between the halves), so
  ~2 of its frames per image are presenting, not drawing; the SA-1 is polled
  once per tick, so it sits idle from its job's end to the next poll.
- **The SA-1 is busy about 3 of every 4 frames** on NTSC (2 of 3 on PAL):
  the rest is waiting for the poll and the present.
- **The S-CPU baseline is a SLOW-ROM S-CPU** (2.68 MHz ROM access): an SA-1
  board forbids FastROM (`MEMSEL = 0`, §4). That is the fair baseline for
  this board, but it is not what a FastROM plain cart would run.

| region | SA-1 frames/image | S-CPU frames/image | images/s, SA-1 vs S-CPU | **pipeline gain** (images/s) | compute frames/image, SA-1 vs S-CPU | **compute ratio** |
|---|---|---|---|---|---|---|
| NTSC | 4.02 | 14.18 | 14.96 vs 4.24 | **3.5×** | 3.02 vs 12.18 | **≈4.0×** |
| PAL | 3.00 | 12.56 | 16.67 vs 3.98 | **4.2×** | 2.00 vs 10.50 | **≈5.3×** |

"Compute frames" are sampled once per frame over the 4-second window (the
SA-1's mailbox has a call in flight; the S-CPU's kernel block has rows left
to draw), so each figure is good to about a frame per image — the SA-1's
3.02 and 2.00 are upper bounds of a job that ends somewhere inside its last
sampled frame, which is why the compute ratio is a floor. The S-CPU's
images/s varies between runs by one image in the window (PAL measured 4.23
images/s before this table's run); the compute figures do not. The HUD's
"IMAGES/S GAIN X10" line is the pipeline figure, from its own
frames-per-image windows.

The SA-1 figure includes everything a frame of it costs in this demo: the
maths-unit setup, the kernel from I-RAM, BW-RAM's 2-cycle writes, and the
waits the emulator charges against the S-CPU's bus. The S-CPU figure is the
same kernel from slow ROM with its direct page block.

## 8. Tests

- `tests/test_sa1_demo.py` (NTSC + PAL, one subprocess each,
  `tests/sa1_probe.py`):
  - the boot record;
  - the I-RAM sine table against ROM, and the I-RAM kernel copy against the
    ROM bytes between the `rz_rows` / `rz_rows_end` labels (`make sa1_demo`
    also builds `build/sa1_demo.lbl`, the labelled twin, `cmp`-checked);
  - the front bitmap against `tools/gen_sa1_demo_assets.py`'s re-render,
    exactly, in both modes;
  - the VRAM CHR against the Python planar encoding of that re-render. The
    texture's texel bytes are two half-texel samples, so ~950 of the 8,192
    bitmap bytes carry two different pixels: the test fails on a conversion that
    reads the left pixel from the wrong nibble;
  - **no torn frame**: 16 consecutive frames per CPU per region, each
    frame's 128×128 block read off the screenshot must equal exactly one
    angle's whole render;
  - the pipeline gain from VRAM per real second, and the compute ratio from
    the per-frame busy samples;
  - the **self-check** (§9): MATCH on honest runs in both modes, and, on a
    run corrupted on purpose while in progress, exactly the 3 corrupted
    tiles counted and MISMATCH read back from the HUD's tilemap;
  - the **diagnostic record** (§9): no bounded wait timed out.
- `tests/test_sa1_cart.py`: the allocator's refusals and emission, the header
  bytes read out of the built images, and the literal gate over I-RAM,
  BW-RAM and the port window.

## 9. On a console

- **It ran.** `sa1_demo`, `sa1_boost_demo` and Boost's plain comparison build
  ran on a 1992 NTSC SNES with an FXPak Pro. The firmware was not recorded, nor
  were the HUD readings below, so the questions they answer are still open. All
  three were earlier builds than today's ([`chips.md`](chips.md)).
- **What that run does not show.** That `sa1_demo` was reported as working, but
  it had the source-bank fault of §5: by the cart core's own source, its second
  bitmap was never sent, and the first was sent in its place. Nobody saw it, because the image turns
  slowly. So it is no evidence that conversion works from every address. The
  repaired `sa1_demo` itself has not run on a console, and the self-check below was
  not read. Its fix is the shared `sa1_cc1_open`, which a NIGHTWHEEL check confirmed
  there: wrong with bank 0 as predicted, right with `$40`.
- **Confirmed since, by `nightwheel`** (2026-12-24, results read back over USB): conversions
  keep up with an SA-1 that draws; the ready flag rises with SIE bit 5 off, after 0 to 2
  polls; a conversion can be opened and closed several times a frame. An SA-1 image with
  chipset `$35` has its BW-RAM saved by the cart, all of it, on the way back to the menu;
  one with `$34` has not.
- **Use firmware v1.12.0 or later.** Its release notes list fixes to
  character-conversion type 1 and the maths unit, both of which this demo
  uses.
- **Nothing waits forever.** Every hardware wait in `sa1` is bounded and
  reports into a diagnostic record in WRAM (`ES_SA1_DIAG`), which the demo
  shows on its HUD (rows 2-3, hex):

  | field | meaning | emulator baseline |
  |---|---|---|
  | `FLAG` | bit 0 the READY wait timed out; bit 1 an `sa1_wait` timed out; bit 2 a conversion's ready flag (SFR bit 5) never rose within the bound (the present ran its DMA anyway); bit 3 `sa1_call` refused a call (a job in flight) | `0000` |
  | `BOOT` | polls the READY wait took (`FFFF` = timed out) | `0005` |
  | `WAIT` | polls the boot job's `sa1_wait` took (`FFFF` = timed out) | `000D`-`000E` |
  | `CCPK` | the most first-tile polls any conversion needed (the bound is 24 polls, ~2.1 NTSC lines) | `0000` — the emulator converts the first tile instantly |
  | `CCTO` | conversions whose ready flag never rose in time (the DMA ran regardless) | `0000` |

  If the SA-1 never signs in or its boot job never ends, the demo starts
  with the S-CPU drawing so the screen and HUD still run.
- **The conversion self-check** (HUD rows 4-5) is the decisive readout for
  the conversion-timing risk the emulator cannot show (its conversion is
  instantaneous; silicon has to keep up with a GP-DMA reading a byte every 8
  master cycles while the SA-1 writes the other bitmap). It runs on the 8th
  image, then every 256th, and on an **X** press (hold it for a moment in
  S-CPU mode, whose ticks are long): under a quarter-second of forced blank
  the S-CPU reads the on-screen CHR set back out of VRAM and compares every
  word with a software planar encoding of the front bitmap in BW-RAM. It
  shows `MATCH` or `MISMATCH`, then in decimal the checks run, the checks
  that failed, and how many of the 256 tiles differed in the last one. A
  MISMATCH with a handful of tiles points at conversion lag; every tile
  points at the conversion itself (pixel order, plane layout); a check that
  never runs means no image was ever presented.
- **Reading CCTO together with the self-check** (one console pass answers
  the open SIE-bit-5 question). A timed-out conversion still runs its DMA,
  so the self-check judges the data, not the flag:

  | HUD shows | meaning |
  |---|---|
  | `CCTO` stays `0000`, `MATCH` | healthy: the flag rose, the tiles are right |
  | `CCTO` counts up (`FLAG` bit 2 set), `MATCH` | the flag never rises while SIE bit 5 is off, but **the conversion works** — the tiles in VRAM are right. Arm SIE bit 5 with the IRQ masked, or stop gating on SFR.5 |
  | `CCTO` counts up, `MISMATCH` (every tile, or most) | the conversion is **dead** (never started, wrong registers, wrong BW-RAM offset) |
  | `CCTO` `0000`, `MISMATCH` with a handful of tiles | conversion lag (see the self-check above) |

  Emulator proof of the first two rows: a copy of the ROM with the flag test
  forced off (`tests/test_sa1_demo.py::test_a_conversion_ready_timeout_still_presents`)
  shows `CCTO` rising and `MATCH`, on both regions.
- **VBlank fit, measured** (Mesen2, `sa1d_bg/feature.toml`): the present's
  hook ends on scanline 252 and the whole NMI on 257, on both regions — 9
  lines of VRAM window to spare on NTSC, 59 on PAL. A present that spills
  past VBlank would drop VRAM writes, and the self-check would show it.
  **On the timeout path** the DMA runs too, after up to `SA1_CC_POLLS` polls
  (~122 master cycles each): with the ready flag forced off, the hook ends
  on line 254 and the NMI on **259** on both regions (inside NTSC's 261).
  That is why the bound is 24 polls — the first tile is due in 2-5, and at
  the earlier 256 the NMI ended past VBlank on NTSC (hook end wrapped to
  line 13 of the next frame, 134 tiles dropped).
- The SA-1's speed relative to the S-CPU on a console will differ from the
  emulator's figures in §7 by however the emulator's conflict model differs
  from the board.
- The S-CPU-mode kernel runs for ~12 frames with D pointed at its direct-page
  block, and the engine's NMI core uses whatever D it interrupts. That is
  only safe because the block is pinned at DP `$00` (`sa1d_rz/feature.toml`,
  `.assert` in `play.asm`); do not copy the `tcd` pattern to a block that
  is not.
