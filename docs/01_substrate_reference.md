# 01 — Substrate Reference (the hardware budget the allocator solves against)

> Status: LIVE — the hardware budget and constraints the allocator solves against

Derived from `fullsnes` (nocash), the SNES hardware reference. This is the
machine-readable *budget + constraints* the declarative allocator
(`allocator/`) packs claims into. Line cites are `fullsnes:NNN`.

**The rule:** numbers here that fullsnes states exactly are authoritative;
numbers marked **⟨measure⟩** must be pinned on the cycle-accurate emulator and
never estimated. `make measure` re-measures the pins and fails on drift.

---

## Spatial classes

### VRAM — 64 KB, word-addressed `fullsnes:466-533,887-905`
- **32 K words = 64 KB installed.** VMADD is a word address; **bit 15 is not
  connected → `$8000-$FFFF` mirror `$0000-$7FFF`.** (This is the wrap that made me
  mis-read the VWF base as `$B100` instead of effective `$3100`.)
- **Access only during VBlank or forced blank** `fullsnes:770,810`. Writes go
  through `$2116/17` (addr) + `$2118/19` (data), with VMAIN (`$2115`) increment
  step (1/32/128 words) + optional address translation.
- **BG tilemap base (`BGxSC` $2107-A):** granularity **1 K-word (2 KB) steps**;
  size 32×32 / 64×32 / 32×64 / 64×64 tiles. A 32×32 map = 2 KB.
- **BG CHR base (`BGxxNBA` $210B-C):** granularity **4 K-word steps**.
- **Tile sizes:** 4/16/256-color = **16 / 32 / 64 bytes** per 8×8 tile
  `fullsnes:1100`. OBJ tiles always 16-color (32 B).
- *Allocator constraints:* tilemap regions align to 2 KB; CHR bases align to 8 KB
  (4 K-word); the VMADD wrap means "nominal" bases must be reduced mod `$8000`.

### Mode 7 VRAM — the interleaved special case `fullsnes:898,1113-1125`
- Mode 7 **ignores `BGxSC`/`BGxxNBA`**: BG-map base is always 0, size always
  **128×128 tiles**, i.e. **1024×1024 px**.
- VRAM is split **BG map at EVEN byte addresses, CHR tiles at ODD byte addresses**;
  a Mode 7 tile = 8-bit pixels, **64 odd bytes within a 128-byte region**.
  → map = 128×128 = **16 KB (even)**, CHR = 256 tiles × 64 = **16 KB (odd)**,
  together **32 KB = half of VRAM**, interleaved.
- `M7SEL` ($211A) "Screen Over": **wrap within 128×128** (mode 0/1) — the torus the
  streamer rides. A 4096×4096 world (512×512 tiles ≈ **256 KB of map bytes**) is
  streamed into this 128×128 torus.
- *Allocator constraint:* Mode 7, when a scene declares it, claims a full 32 KB
  interleaved VRAM region; streaming writes go to EVEN addresses via VMAIN step.

### CGRAM — 512 bytes `fullsnes:541-554`
- 256 words (`$2121` addr, `$2122` data, word writes). Sub-palettes per BG depth.

### OAM — 544 bytes `fullsnes:434-461`
- `220h` bytes (128 sprites × 4 + 32-byte high table); `220-3FF` mirror `200-21F`.
- *Note:* the PPU destroys OAMADD during render; reload at VBlank start `fullsnes:444`.
- **PER-SCANLINE, and this is the limit the allocator DOES NOT MODEL:** at most
  **32 sprites** and **34 8×8 slivers** may be rendered on any one scanline; past
  either, the PPU drops sprites and raises `STAT77` (`$213E`) bit 6 (RANGE OVER)
  / bit 7 (TIME OVER) `fullsnes:1383-1385` (+`22935`) — note that `:455-461` is
  OAMADDR/RDOAM, not the per-scanline limit. A sprite contributes `width/8`
  slivers to every line it covers — so a 32×32 costs 4 and a 16×16 costs 2 — and
  the count is over **all 128 slots**, not one feature's window.
  `allocator/allocate.py::place_oam` checks only that the summed `sprites` fit
  the 128-entry table, so a composition that overruns a scanline **allocates
  cleanly and drops sprites at runtime**. Where this budget binds, the arithmetic
  has to be done by hand and written down — it was done that way for
  `railshooter` (measured worst case 22 slivers of 34, corroborated by STAT77
  never firing over 1,200 frames). **And when you do it, count sprite EXTENTS,
  not projected ground points:** a published bound in this project was once
  wrong for exactly that reason, and the error is invisible until the PPU starts
  dropping sprites on one line of one camera pose.

### WRAM — 128 KB ($7E-$7F), DP the scarce fast slice `fullsnes:413-419`
- **WRAM runs at 2.6 MHz (slow).** Faster tricks exist (seq `[$2180]`, the
  `$43x0-B` DMA regs as 8×12 scratch bytes) but the model treats WRAM as one slow
  128 KB pool.
- **DP (direct page):** 256 bytes, the fast/short-addressing page — its own
  scarce sub-allocation, shared engine+user, global/scene-scoped.
- **No WRAM↔WRAM DMA** `fullsnes:408`.

### SRAM — battery-backed cart RAM, the program-wide persistent class

Every statement below was verified against Mesen2 source at the cited
file:line.

- **Header encoding:** `$FFD8` holds an exponent — SRAM bytes = `1024 << N`,
  `$00` = none (`BaseCartridge.cpp:258-259`; Mesen caps the raw nibble at 8).
  The battery flag lives in `$FFD6` cart type (`$02` = ROM+RAM+battery). Mesen
  persists on the size byte alone; **bsnes and real hardware read the chipset
  byte**, so both must be set — the allocator derives BOTH from packed demand.
  No claims → `$00`/`$00`, byte-identical headers.
- **Mapping + mirroring:** with SRAM present, LoROM maps it at banks
  `$70-$7D` and `$F0-$FF`; the canonical window every mapper variant agrees on
  is **bank `$70`, offsets `$0000-$7FFF`** — hence the `[sram]` cap of one
  window (32 KiB). Handlers are 4 KiB chunks over the physical size, so a
  small SRAM **mirrors** across the window.
- **Speed:** bank `$70` is in the always-slow region — **8 mc/access,
  MEMSEL-independent**. Never quote /6 for a save copy.
- **Battery lifecycle (emulation):** the `.srm` is written at unload /
  power-off, **never on write**; loaded at `LoadRom` whenever size > 0. An
  in-process `load_rom` of the same path is a faithful power cycle.
- **Power-on: virgin SRAM is RANDOM garbage**, exactly like WRAM — and unlike
  WRAM it must **NOT** be blanket-initialised (that erases saves). The only
  honest read of raw SRAM is through an integrity gate (magic + version +
  CRC, verify-before-copy — the `save` feature's job, not the allocator's).
- *Allocator constraints:* `[[claims.sram]]` is a `BytesClaim` (bytes,
  optional `at` pin, **no** `dma_source`), placed **program-wide** — one free
  list over the union of all features' claims across globals + every scene,
  deduped by feature name, emitted once in the globals inc with
  `_BANK`/`_LONG`/`_SIZE` companions at bank `$70`. `[init] zero` structurally
  cannot name an sram claim. Layout stability across builds is the save
  FORMAT's job (version/CRC makes a moved layout detected-invalid, never
  silently mis-read); a game wanting manual stability pins with `at`.

---

## Temporal + bandwidth classes (where split-mode & streaming live)

### DMA / HDMA channels — 8, modeled by `(register, band, frame-phase)` `fullsnes:562,588-603`
- **8 channels total, shared between GP-DMA and HDMA.** `MDMAEN` ($420B) starts
  GP-DMA; `HDMAEN` ($420C) arms HDMA. **A channel armed for HDMA must not be used
  for GP-DMA *in the same scanline*** `fullsnes:600`. Order ch0→ch7; **HDMA > DMA
  priority**; **HDMA runs even in forced blank** `fullsnes:588-590`.
- **Time-phase sharing is real and load-bearing.** GP-DMA runs in VBlank; HDMA runs
  during active display — they are **time-disjoint**, so *one channel can serve
  both in a frame.* The vendored reference scene
  (`vendor/probe_ref/src/probe_scene_ref.asm`) uses **CH0 for VBlank OAM GP-DMA
  and active-display COLDATA-R HDMA**. A "CH0/CH1 reserved for VBlank DMA"
  convention — the usual hand-written arrangement — is a **crude convention, not
  a hardware limit**: this allocator, by modeling the frame-phase, reclaims those
  channels for active-display HDMA.
- **The reference scene's live map — a full racing HDMA set on 7 channels:**
  CH0/1/2 = RGB COLDATA gradient · CH3 = BGMODE (mode split) · CH4 = TM ·
  CH5 = M7A/B · CH6 = M7C/D (perspective), with streaming + OAM as VBlank
  GP-DMA. (`racer`'s all-8 saturation is a *different* scene; it also shows the
  ad-hoc "OR in the gradient channel without a conflict check" hazard the
  allocator exists to kill.)
- *Allocator resource:* 8 channels; the collision unit is `(register, band,
  frame-phase, channel)`, **reusable across disjoint bands** (NON-REPEAT tables)
  **and disjoint phases** (VBlank GP-DMA vs active HDMA).
- **The per-frame re-arm — what a channel must get back every NMI, and what
  it must never be given** (`scene_mgr.asm` sm_nmi_core; the allocator's
  `_rearm_lines`; `tests/test_hdma_rearm.py`). A channel's registers are
  CONFIGURATION — DMAP, BBAD, A1T, A1B (`$43x0-4`), DASB (`$43x7`) — and
  WORKING STATE — DAS (`$43x5-6`), A2A (`$43x8-9`), NLTR (`$43xA`). HDMA init
  (line 0, only while HDMAEN ≠ 0) copies A1T to A2A, loads NLTR from the
  table and, for an INDIRECT channel, DAS; a DIRECT channel never reads DAS.
  A GP-DMA (`$420B`) consumes DAS to 0 and advances A1T. So, for every
  channel that carries an active claim in some scene, every NMI: the
  configuration ALWAYS (a vblank GP-DMA that shared the channel overwrote
  it); DAS too unless the channel is indirect HDMA somewhere (a pre-armed
  mid-frame GP-DMA — `prearmed_gpdma` — needs its count back; an indirect
  channel's DAS is HDMA's own working state); A2A and NLTR NEVER (before
  line 0 init overwrites them, after it they belong to a running channel).
  Channels only GP-DMA uses are not touched. Time-sharing a channel between
  a vblank GP-DMA and an HDMA claim is the allocator's fallback, not its
  first choice: an NMI that ends past line 0 (the mill hall's ends on line
  6) would start the HDMA from the GP-DMA's registers. scene_mgr's own NMI
  time (core + this block) is charged to the VBlank budget, measured
  (`tools/sm_nmi_cost.py`). A channel ENABLED by an NMI that overran line 0
  starts mid-frame from whatever A2A/NLTR it last held (`fullsnes` "starting
  HDMA midframe") for that one frame; the next line 0 inits it properly.

### Erratum: GP-DMA on channel 5 — never use it (measured on a real console)

**What happened.** On a 1992 NTSC SNES (CPU rev 2) with an FXPak Pro flash cart,
a general-purpose DMA (`MDMAEN`, `$420B`) on **channel 5** never returned. It
was the first such copy, 4 KB from ROM to VRAM, with the SuperFX idle; the
machine stopped there. The same copy on channel 4 had just run 30 times, so
the channel was the only difference (`game/gsu_copytest`, tests 4 and 5,
2026-12-21). It is also what stopped `gsu_m7_demo` with a black screen; with
the copy on channel 1 that demo runs on the same console. **HDMA on channel 5
works there.** No emulator shows the fault.

**The rule.** `allocator/substrate.toml` states it once, as data
(`[[channels.gp_dma_errata]]`), and everything below reads that:

| channel | GP-DMA | HDMA |
|---|---|---|
| 0-4, 7 | yes | yes |
| 5 | **refused** | yes |
| 6 | **not proven**: nobody has tried it on that console. Allowed, but the allocator's last choice, after time-sharing a proven channel | yes |

- The allocator never places a GP-DMA on channel 5 and refuses a pin there:
  `phase = "vblank"` claims (with or without `own_channel`), `phase = "blank"`
  claims (the forced-blank bands of docs/105), pre-armed seam GP-DMAs
  (`prearmed_gpdma`) and `dma_init`, in a `feature.toml` or in a game's
  `[channels]` table. `verify` checks the finished map again.
- `no_literals`, which every rail runs, checks the emitted `symbol_map.json`
  and every hand-written `$420B` mask it can read: a literal with bit 5 set, or
  `1 << ES_H_<CLAIM>_CH` of an HDMA claim that sits on channel 5.
  `; CHANNEL-LINT: ok` does not excuse it.
- **What the gates cannot see:** a mask loaded from memory or computed, and
  code outside the scanned files. `python3 tools/mdmaen_census.py <rom>...`
  reads the built ROM, any project's, lists the channels each `$420B` store
  fires, and prints the ones it cannot resolve.
- A ROM whose purpose is to fire the bad channel names the claim and the reason
  in `game.toml`'s `[gp_dma_fault_test]`. Only `gsu_copytest` does. The claim must also be pinned there.
- A full pool: pin an HDMA claim to channel 5 to free a channel for a GP-DMA.

**What is not known.** One console and one cart were measured, so the cause may
be that console's CPU, that cart, or something wider. Public hardware
documentation lists no fault tied to one channel. The known CPU rev 2 DMA
erratum is a different fault: after an HDMA to `$2100` with BBAD = `$00`, a
GP-DMA silently does nothing and the program carries on. Neither ROM here runs
such an HDMA. At least one commercial game copies to VRAM by GP-DMA on
channel 5, so a fault in every console is unlikely. The rule costs one
channel out of eight for one kind of use, and needs no answer to that question.

### Erratum: a GP-DMA that ends as HDMA starts can stop a version 1 processor (documented)

**The source** is the SNES Development Manual, Book I, chapter 25 "Documented
Problems", 25.1 (page 2-25-1). If H-DMA starts at about the time a general DMA
finishes, the CPU may stop working properly or the H-DMA may not be carried out,
on **S-CPU version 1**. It names two moments, both only while H-DMA is in use:

- the general DMA ends in the **first 2.24 us of the H-blank of lines 0-224**
  (239). At 21.477 MHz that is 48 master clocks: dots 274 to 286, clocks 1,096
  to 1,144 of a line. HDMA itself starts at about dot 278;
- the general DMA ends **at the beginning of line 0** (HDMA's set-up, about
  dot 6). The manual gives no length.

The SNESdev wiki (Errata, Version differences) lists the same fault and says that
version 2 repairs it. A 2023 test on its forum (thread 24822) stopped a 1/1/1
console with a DMA that ended just after line 0 had begun. Nobody has published how often
it strikes, and no emulator shows it. `$4210` bits 0-3 give the version.

**What is safe**, by the same page: general DMA in VBlank only; HDMA that starts in the
MIDDLE of a general DMA; no HDMA in use. Where a long transfer ends depends on the
HDMA it was interrupted by, the refresh and the line it began on, so "it does not
end there" can be kept only for a short transfer with a fixed start.

**The rule.** A feature that fires general DMA outside VBlank and forced-blank scene
changes uses no HDMA, and says so: `[claims.dma] blank_by_cpu = true`. It blanks the
screen with `sm_blank_force` / `sm_blank_release`, and the allocator refuses every
active-phase HDMA claim in its scene (`check_blank_bands`).

| who fires general DMA on lines 0-224 | beside HDMA? | on version 1 |
|---|---|---|
| `sffx_view`, `sffx_cockpit` | no (`blank_by_cpu`) | safe by the manual |
| `gsu` (`gsu_demo`): one transfer from VBlank to about line 59 | no HDMA in its scene; nothing enforces it | safe as it is composed |
| `sit_cam`, `shg_cam` (`seam_irq_trial`, `split_h_irq_grad_demo`): 8 bytes at one line, fired behind that line's HDMA | yes | ends at clock 1,340 of the line at the earliest (trace, 480 transfers): 196 behind the window |
| **`msu1_fmv2`** with `blank_bands` (`msu1_fmv_demo`, `last_light`, `gsu_msu_proof`'s film) | **yes, on every line** | **exposed** |
| **`nw_scr`** with `blank_bands` (`nightwheel`): windows from line 213 and from line 0, in the same manner | **yes, on every line** | **exposed** |
| **`fly_scene`** (`alpenglow`): the copies at the top of the screen, lines 1 to 14 | **yes**; below the picture it switches HDMA off first | where they end has not been worked out: **take it as exposed** |

Everything else in `engine/features` fires in VBlank, inside the allocator's budget, or at
scene enter, where `scene_mgr` has switched HDMA off.

### GP-DMA cost — **8 master cycles / byte, fixed** `fullsnes:747`
- Cartridge/WRAM bytes transfer at a fixed 8 MC/byte. This is *the* bandwidth
  constant for the VBlank budget below.
- **Cannot cross a bank boundary:** A1B (bank, `$43x4`) is constant; only the low
  16 bits step `fullsnes:643`. → a single transfer stays within one 64 KB bank.
- Transfer-unit modes (`DMAPx` $43x0 bits 2-0) `fullsnes:618-630`:
  `0`=1 B (WRAM $2180) · `1`=2 B (VRAM $2118/19) · `2`=2 B same reg (OAM/CGRAM) ·
  `3`=4 B `xx,xx,xx+1,xx+1` (BGnxOFS, M7x) · `4`=4 B `xx..xx+3` (BGnSC, window).

### HDMA per-scanline `fullsnes:628,672-707`
- **One unit (≤4 bytes) per channel per scanline.** Table = `[line-count/repeat
  byte] + data` (direct) or `+ 16-bit ptr` (indirect); count byte `01-80h` = 1
  unit then pause, `81-FFh` = repeat. Arm HDMA in VBlank so the hardware reloads
  it at VBlank end; mid-frame arming needs manual register reload `fullsnes:712-741`.
- *Split-mode's model:* a split is a set of `(register, scanline-band, channel)`
  claims — e.g. an HDMA on BGMODE ($2105) toggling Mode 1↔Mode 7 at the band
  boundary, plus HDMA on M7A-D for the perspective floor. The allocator assigns
  channels and verifies no band-overlapping channel collision.

### VBlank bandwidth — the frame cycle budget
- NTSC: **262 scanlines/frame, ~1364 master cycles/line** (21.477 MHz ÷ 60 ÷ 262).
  Visible 224 (or 239) lines → **VBlank ≈ 38 lines ≈ 51.8 k MC** (224-line mode).
- At 8 MC/byte, that's a theoretical **~6.4 KB/VBlank**; realistic usable after
  register overhead + not overrunning active display is less, and the exact
  figure is **measured: 5,952 bytes** (`allocator/substrate.toml`,
  `vblank_usable_bytes` — `make measure` fails the build if it drifts). This
  is the number streaming + OAM + tilemap DMA are summed against. OAM DMA
  alone = 544 B; a Mode 7 row/col update = 128 map bytes, so 2 rows + 2 cols
  ≈ 512 B.
- CPU/frame: FastROM 3.58 MHz vs SlowROM 2.68 MHz → ~28-37 k cycles usable
  (`CLAUDE.md`). Perspective is **PPU-offloaded** (precomputed per-scanline pose LUT
  streamed through HDMA), so its steady-state CPU is ~nil: this repo's
  `split_h_2p_demo` runs **two** M7 perspective cameras + a 24-sprite inverse-LUT
  swarm at **60 fps for ~40 register stores/frame**
  (`test_split_h_2p_demo.py::test_cadence_true_60fps_in_situ`), vs a live-solve
  rail's measured **30 Hz**. **⟨measure⟩** the *combined*
  streaming+perspective+sprite path under a fast camera to confirm the pose-change
  amortization holds — the residual budget question, not the feature's steady-state cost.

### ROM banks
- LoROM/HiROM banked; **a DMA source cannot span a bank** (see above). The 256 KB
  4096² Mode 7 world map must be **bank-tiled** so any streamed row/col DMA stays in
  one bank. *Allocator sibling:* the ROM/asset layout tool checks this.

---

## The reference racing budget, recomputed with exact numbers

The whole combination is **already demonstrated, hand-built at 4096×4096** by
the vendored reference scene (`vendor/probe_ref/src/probe_scene_ref.asm`). The
table below is that scene's actual draw, not an estimate.

| Resource | Exact budget | Draw (reference scene) | Verdict |
|---|---|---|---|
| HDMA channels | **8** (`(register, band, phase)`) | gradient CH0/1/2 + BGMODE CH3 + TM CH4 + M7A/B CH5 + M7C/D CH6 = **7**; stream+OAM via VBlank GP-DMA (CH0 time-shares) | ✅ fits — this is its live map |
| VBlank DMA | **5,952 B** (measured pin — `allocator/substrate.toml`) | OAM 544 + stream ~512 (2 rows+2 cols ×128) + HUD ~300 ≈ **1.4 KB** | ✅ headroom to a fast camera |
| VRAM | 64 KB | Mode 7 **32 KB** + HUD BG/chr/font ~8–12 KB ≈ **~44 KB** | ✅ ~20 KB spare |
| CPU/frame | 28–37 k ⟨measure⟩ | **PPU-offloaded** persp (precomputed HDMA table) ≈ **0–1%** steady + stream + sprites | ✅ LUT+HDMA feature, not a CPU tax |

The verdict is **feasible and demonstrated.** Perspective is applied per-scanline by
the PPU's HDMA engine from a **precomputed, LUT-driven coefficient table** (sine LUT
+ linear `ZR_INC` slope), rebuilt only on a camera-pose change (the reference
scene's `pv_rebuild` runs *if angle changed*) — ~0–1%/frame steady, so streaming +
sprites + HUD have the rest of the frame. The RGB COLDATA gradient is a
**must-have and it fits** (CH0/1/2). The ⟨measure⟩ items are a **confirmation** of
the steady-state cost + the pose-change amortization on the real target — not a
go/no-go on an unproven combination. **The naive per-frame *software* perspective
rebuild (measured at 69–138%/frame) is the path to avoid, not the cost of the
feature.**

---

## What must be MEASURED (not estimated)

1. **Usable VBlank DMA bytes/frame** on the cycle-accurate target (the streaming
   bandwidth ceiling).
2. **CPU cycles/frame** for the racing worst case (fast camera: max row/col
   updates + perspective HDMA setup + sprite update).
3. The exact **Mode 7 streaming update cost** (cycles per row/col treadmill step).

Everything else here is fullsnes-exact and can be encoded directly into the
allocator's substrate model.
