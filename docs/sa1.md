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
| `sa1_boot` | S-CPU | holds the SA-1 in reset, sets its reset/NMI/IRQ vectors, write-enables I-RAM and BW-RAM for the S-CPU, releases it with a message nibble, and blocks until the SA-1 signs a boot record in I-RAM |
| `sa1_call` | S-CPU | A = a bank-0 routine, X = a 16-bit argument. Queues the job and raises the SA-1's IRQ. Non-blocking |
| `sa1_poll` | S-CPU | Z set once the last call has finished |
| `sa1_wait` | S-CPU | blocks until it has |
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
call again only after `sa1_poll` reports done.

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
That is v2.

**The measured equivalent of "update time on a plain cart vs on the SA-1"**,
from `tests/test_sa1_demo.py` (VRAM changes per real second, same kernel,
same ROM, A switches the CPU):

| region | SA-1 | S-CPU | SA-1 time / S-CPU time | speed-up |
|---|---|---|---|---|
| NTSC | 4.02 frames/image (14.96 images/s) | 14.18 frames/image (4.24 images/s) | **0.28** | 3.53× |
| PAL | 3.00 frames/image (16.67 images/s) | 11.82 frames/image (4.23 images/s) | **0.25** | 3.94× |

The SA-1 figure includes everything a frame of it costs in this demo: the
maths-unit setup, the kernel from I-RAM, BW-RAM's 2-cycle writes, and the
waits the emulator charges against the S-CPU's bus. The S-CPU figure is the
same kernel from slow ROM with its direct page block.

## 8. Tests

- `tests/test_sa1_demo.py` (NTSC + PAL, one subprocess each,
  `tests/sa1_probe.py`): the boot record; the I-RAM sine table and kernel copy
  against ROM; the front bitmap against `tools/gen_sa1_demo_assets.py`'s
  re-render, exactly, in both modes; the VRAM CHR against the Python planar
  encoding of that re-render; the speed-up from VRAM per real second.
- `tests/test_sa1_cart.py`: the allocator's refusals and emission, the header
  bytes read out of the built images, and the literal gate over I-RAM,
  BW-RAM and the port window.

## 9. On a console

- **FXPak Pro needs firmware v1.12.0 or later.** That release fixes
  character-conversion type 1 and the maths unit, both of which this demo
  uses. On earlier firmware expect the converted image or the boot record to be wrong; that has not been tried.
- Known risks, not yet checked on hardware: the SA-1 drawing the BACK bitmap
  in BW-RAM while the S-CPU's conversion DMA reads the FRONT one (the
  documentation warns that BW-RAM use during a conversion may stall); the
  per-half restart of the conversion; whether SFR's conversion flag sets
  while its interrupt enable (SIE bit 5) is off — `sa1_cc1_open` polls it.
- The SA-1's speed relative to the S-CPU on a console will differ from the
  emulator's figure in §7 by however the emulator's conflict model differs
  from the board.
