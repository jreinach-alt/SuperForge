# SuperFX (GSU-2) — carts, runtime, and the polygon demo

The SuperFX is a 16-bit RISC coprocessor on the cartridge. It draws into a
PLOT bitmap in Game Pak RAM at 10.74 or 21.48 MHz while the 65816 runs the
game. This document covers what the engine ships for it:

- `tools/gsu/` — our own GSU-2 assembler (`asm.py`, `isa.py`), with a test
  for every opcode's encoding (`tests/test_gsu_asm.py`).
- The allocator's `gsu_ram` claim class, which also derives the cart header
  (`tests/test_gsu_ram_class.py`).
- `engine/features/gsu` — the runtime: canvas layer, start, collect, copy.
- `engine/features/gsu_poly` and `gpoly_rom` — a flat-shaded polygon
  renderer written in GSU assembly.
- `game/gsu_demo` — the rail that composes them.
- `tools/gsu/poly_ref.py` — the bit-exact Python reference renderer and the
  OBJ mesh importer.
- `tools/gsu/fps_table.py` — the faces-vs-fps measurement.

## 1. Hardware rules you must not break

**Power.** A running GSU raises the console's current draw. fullsnes ("GSU
Power Consumption") says software should check which controllers are
connected and refuse to start the GSU when a high-draw or unknown device is
attached. Standard pads are fine; a multiplayer adaptor is not. The demo
composes `mtap`, and if an adaptor answers at boot it never starts the GSU.
Instead the HUD reads `MULTITAP: GSU OFF (POWER)`. The test
`test_multitap_keeps_the_gsu_stopped` proves it: no copy is ever made and
Game Pak RAM never changes. Any game that composes `gsu` must make the
same check. **The rule is checked only at boot**: `mtap` detects the adaptor
once, in `mtap_init`. An adaptor plugged in after power-on is not seen, and
the GSU keeps running. A game that must cover hot-plugging has to re-run
the detection itself.

**A known chip, not power-on state.** `gsu_arm` writes SFR = 0 first. With
GO = 0 that stops the GSU, marks every cache line empty and resets CBR
(fullsnes "Writing to Code-Cache"). The `init` job's first instruction is
`RAMB` with R0 = 0, so RAMBR is 0 before any RAM access. Neither depends on
what a console or an FXPak leaves in the chip at reset.

**A job that never stops.** `gsu_run_sync` (scene enter) polls GO at most
8 x 65,536 times, about 146 NTSC frames (2.4 s). The slowest legal job, a
frame of 24 icosahedra at 10.74 MHz, takes 4. When the bound runs out it
writes GO = 0, sets `GSU_CTL_ERR` = 1, and `gpoly_arm` halts the demo. The
HUD then says `GSU STOPPED: GO TIMEOUT` and the self-check line shows
`GO 0001`. `test_a_job_that_never_stops_is_bounded_and_reported` patches
the `init` job into `bra *` and measures the bound: 152 frames from power-on.

**FXPak Pro.** `gsu_demo` ran on a 1992 NTSC SNES with firmware 1.11.2, and
`gsu_m7_demo` ran there on sd2snes+ 3.0.1 ([`chips.md`](chips.md)).
Other firmware has not been tried. The cart type is read from the header
below.

**The header.** The allocator derives it from the `gsu_ram` claims; nobody
writes it by hand:

| byte | value | meaning |
|---|---|---|
| `$FFD5` | `$20` | slow LoROM |
| `$FFD6` | `$14` | ROM + GSU + RAM ("SuperFX" chipset) |
| `$FFD8` | `$00` | no battery SRAM (a GSU cart's RAM is not SRAM) |
| `$FFDA` | `$33` | extended header present |
| `$FFBD` | `log2(RAM/1 KB)` | Game Pak RAM size, the smallest power of two that holds every placed claim (`$05` = 32 KB for the demo) |

ROM stays at 2 MB or less (LoROM, `vendor/rom/lorom_gsu_512k.cfg` for the
demo's 512 KB). Game Pak RAM is at `$70:0000` on the 65816 side.

**Banks $80-$BF are not ROM on a GSU cart.** Mesen mirrors LoROM into
$80-$BF for every cart, but on a GSU-2 board that range is "additional CPU
ROM, usually none" (fullsnes "GSU Memory Map"): no mirror. Today all code
and data sit in banks $00-$0F, so this does not bite. A long address into $80-$BF ("FastROM" banks) on a GSU cart
would work in the emulator and fail on hardware.
`allocate.py` refuses a `gsu_ram` claim beside an `sram` claim, a screen
pinned off the 1 KB boundary SCBR can address, an overlapping or
over-the-cap range, and a placement past the 65816's `$70` window.

## 2. Bus hand-off: who owns ROM and RAM when

The GSU's program runs **from Game Pak RAM** (PBR = `$70`), and RON stays 0.
Two consequences:

- The 65816 keeps the cart ROM and its real vectors while the GSU runs.
  There is no fake-vector stub, and the NMI and the game loop run normally.
- The GSU never fetches from ROM. So its own ROM-read stall (writing R14
  starts a read) never happens, and the program must not write R14.

RAN = 1 while a job runs, giving the GSU the RAM. The 65816 then touches
Game Pak RAM only after GO clears. While GO is set, the chip ignores 65816
writes to every port except SFR (`$3030`) and SCMR (`$303A`). Writing R15's
high byte (`$301F`) is the start.

The program is assembled **at** the Game Pak RAM offset its claim was placed
at (`asm.py --org-symbol ES_G_GPOLY_IMG --map symbol_map.json`). It is
copied there from ROM by a CPU loop at scene enter; DMA cannot copy A-bus
to A-bus. Two asserts in `gsu_poly.asm` catch drift: one checks that the
program's origin equals its claim, the other that its size fits both the
RAM and ROM claims.

## 3. The frame: one canvas, a forced-blank band, no tearing

The canvas is 256 x 128 at 16 colours: 16 KB in PLOT column order, where
tile = (x/8)·16 + y/8. Because BG1's map holds exactly that tile number at
(column, row), the copy to VRAM is one linear 16 KB DMA.

VBlank alone carries under 6 KB, so the copy runs inside a **forced-blank
band**. `gsu_nmi_collect` is the first thing in the NMI hook. When the job
has STOPped, it:

1. blanks the screen (`sm_blank_force`);
2. DMAs 16 KB (8 master clocks a byte);
3. records the line the copy ended on.

`sm_blank_release` then restores INIDISP after the HUD cells are
committed. The band runs about 99 lines past the NMI. The canvas is
positioned below it, at screen line 72 (BG1VOFS = 184), so the band only
ever blanks the empty top of the screen.
`test_band_release_is_above_the_canvas` puts a write breakpoint on INIDISP
for 120 frames at two loads (8 mixed solids at 21.48 MHz, a copy every
frame; 24 icosahedra at 10.74 MHz, a copy every fourth). Every release
lands on **line 64**, 8 lines above the canvas.

**Sprites on a GSU cart.** The PPU reloads the OAM address from OAMADD at
the start of line 225, but only when the display is not force-blanked
(fullsnes "2102h", Mesen `SnesPpu.cpp`). Writing INIDISP during line 225
while forced blank is on also triggers the reload. Today's band starts in
the NMI, just after that reload point, and is released at line 64, so the
reload happens every frame. It is skipped if forced blank is held across the
start of line 225 and not written during that line: a band that starts
before VBlank, one that runs past a whole frame, or a release moved off line
225 in a future design. The demo has no sprites (TM = BG1 + BG3), so nothing
depends on it yet. A GSU game that shows sprites should write OAMADD itself
before its OAM DMA rather than rely on the reload.

There is one Game Pak RAM buffer: cart RAM is the back buffer and VRAM the
front one. VRAM is written only while blanked, so a picture is never half
copied. If the GSU is still running at an NMI, the copy is skipped, the old
picture stays up, and the job carries on. The rate steps down 60 → 30 → 20
fps with no torn frame. The next job starts **after** the copy, at the end
of the NMI hook (`gpoly_nmi_start`), because a job started with RAN = 1
owns the RAM the copy reads.

The GSU therefore has from the end of the band to the next NMI each frame:
about 163 lines (≈ 222,000 master clocks) for 60 fps, or that plus one whole
frame for 30 fps.

## 4. The renderer (`engine/features/gsu_poly/poly.gsu`)

Each frame has three phases, and each phase begins with its own `CACHE`, so
its hot loop runs from the 512-byte instruction cache. A cached fetch costs
1 cycle at 21 MHz. An uncached byte costs 5, and a cache-line fill costs 80.
The phases are:

1. **clear** — only the columns each object's previous bounding box
   touched, by `STW` word stores; not the whole 16 KB.
2. **xform** — for each object: sin/cos, rotation by `FMULT`/`LMULT`
   (16x16 → 32 fixed point), a perspective reciprocal from a table, and
   screen vertices; then the shading level per face normal.
3. **fill** — for each triangle: back-face cull by a cross product (two
   8x8 `MULT`s), a sort by y, slopes as `LMULT`(2dx, 32768/dy from a table)
   + `MERGE` (no divide on the GSU), and spans
   drawn by `PLOT`. PLOT's 8-pixel cache coalesces each span into 4-byte
   column flushes.

Shading uses 3 hues x 4 shades in CGRAM 2..13, with POR dither, which gives
7 light levels per hue. A face's colour register holds two shades; dither
picks the high nibble where (x^y)&1, otherwise the low nibble.

**Correctness is bit-exact, not approximate.** `tools/gsu/poly_ref.py`
implements the same integer pipeline in Python: the same tables, the same
shifts, the same span rule ([hib L, hib R)) and the same cull and dither.
`test_bitmap_matches_reference_and_reaches_vram` pauses the demo, reads the
angles and object count back from its state, and compares all 16,384 bytes
of Game Pak RAM with the reference's packed bitmap. It also checks that VRAM
holds the same 16,384 bytes. `test_screenshot_shows_the_shapes` checks every
canvas pixel of a screenshot against the reference's palette colour.

**Meshes** are Wavefront `.obj` files (`game/gsu_demo/meshes/`), imported by
`poly_ref.py`. The importer scales each mesh to a 16-px radius, fan-triangulates
its polygons, and computes 32-px normals. `python3 tools/gsu/poly_ref.py
faces` prints the face counts. The rasteriser does **not** clip.
`test_every_slot_stays_inside_the_canvas` proves that every slot's projected
vertices stay inside 256 x 128 at every angle. A full sweep measured x 2..251
and y 6..122.

## 5. Faces vs fps (measured)

`python3 tools/gsu/fps_table.py`, on the Mesen2 core vendored here, with
its GSU clock-rate setting left at the default 100%. "faces" is every
polygon of every object in the scene, and "triangles" is what the polygons
split into. "drawn" is the mean number of front-facing triangles actually
filled, which is roughly half. fps is the number of pictures copied to VRAM
over a 120-frame window, divided by 2.

| solids | objects | faces | triangles | drawn (front) | fps @ 21.48 MHz | fps @ 10.74 MHz |
|---|---:|---:|---:|---:|---:|---:|
| mixed | 1 | 20 | 20 | 8 | 60 | 60 |
| mixed | 2 | 26 | 32 | 14 | 60 | 60 |
| mixed | 3 | 34 | 40 | 18 | 60 | 60 |
| mixed | 4 | 42 | 60 | 26 | 60 | 60 |
| mixed | 5 | 62 | 80 | 38 | 60 | 60 |
| mixed | 6 | 68 | 92 | 39 | 60 | 44 |
| mixed | 7 | 76 | 100 | 46 | 60 | 30 |
| mixed | 8 | 84 | 120 | 54 | 60 | 30 |
| mixed | 9 | 104 | 140 | 64 | 60 | 30 |
| mixed | 10 | 110 | 152 | 71 | 48.5 | 30 |
| mixed | 11 | 118 | 160 | 72 | 30 | 30 |
| mixed | 12 | 126 | 180 | 82 | 30 | 30 |
| mixed | 13 | 146 | 200 | 92 | 30 | 30 |
| mixed | 14 | 152 | 212 | 98 | 30 | 30 |
| mixed | 15 | 160 | 220 | 100 | 30 | 30 |
| mixed | 16 | 168 | 240 | 110 | 30 | 30 |
| mixed | 17 | 188 | 260 | 119 | 30 | 20 |
| mixed | 18 | 194 | 272 | 126 | 30 | 20 |
| mixed | 19 | 202 | 280 | 125 | 30 | 20 |
| mixed | 20 | 210 | 300 | 136 | 30 | 20 |
| mixed | 21 | 230 | 320 | 147 | 30 | 20 |
| mixed | 22 | 236 | 332 | 151 | 30 | 20 |
| mixed | 23 | 244 | 340 | 157 | 30 | 20 |
| mixed | 24 | 252 | 360 | 162 | 30 | 20 |
| ico | 1 | 20 | 20 | 9 | 60 | 60 |
| ico | 2 | 40 | 40 | 18 | 60 | 60 |
| ico | 3 | 60 | 60 | 27 | 60 | 60 |
| ico | 4 | 80 | 80 | 35 | 60 | 60 |
| ico | 5 | 100 | 100 | 46 | 60 | 30 |
| ico | 6 | 120 | 120 | 54 | 60 | 30 |
| ico | 7 | 140 | 140 | 64 | 60 | 30 |
| ico | 8 | 160 | 160 | 70 | 48 | 30 |
| ico | 9 | 180 | 180 | 80 | 30 | 30 |
| ico | 10 | 200 | 200 | 94 | 30 | 30 |
| ico | 11 | 220 | 220 | 99 | 30 | 30 |
| ico | 12 | 240 | 240 | 110 | 30 | 30 |
| ico | 13 | 260 | 260 | 119 | 30 | 23 |
| ico | 14 | 280 | 280 | 126 | 30 | 20 |
| ico | 15 | 300 | 300 | 138 | 30 | 20 |
| ico | 16 | 320 | 320 | 144 | 30 | 20 |
| ico | 17 | 340 | 340 | 154 | 30 | 20 |
| ico | 18 | 360 | 360 | 167 | 30 | 20 |
| ico | 19 | 380 | 380 | 170 | 30 | 20 |
| ico | 20 | 400 | 400 | 183 | 30 | 20 |
| ico | 21 | 420 | 420 | 191 | 30 | 16.5 |
| ico | 22 | 440 | 440 | 198 | 20 | 15 |
| ico | 23 | 460 | 460 | 212 | 20 | 15 |
| ico | 24 | 480 | 480 | 214 | 20 | 15 |

[exited with code 0]

Measured 2026-12-17. A fractional rate such as 48.5 is a scene on the 60/30
boundary: most frames make the NMI and some miss it.

Reading it. "Drawn" faces are the ones that reach the rasteriser; back faces
are culled and never filled, so quote the drawn count when you size a scene:

- **60 fps:** 7 icosahedra (140 faces, about 64 drawn) or 9 mixed solids
  (104 faces, about 64 drawn) at 21.48 MHz.
- **30 fps:** 21 icosahedra (420 faces, about 191 drawn) at 21.48 MHz. At 24
  objects (480 faces, 214 drawn) the rate is 20 fps.
- **10.74 MHz:** the slow clock roughly halves the drawing budget. 60 fps
  holds to 4 icosahedra (80 faces, 35 drawn), and 30 fps to 12 (240 faces,
  110 drawn).
- **Face size.** These faces are small: the solids have a 16-px radius, and
  a drawn face averages about **68 lit pixels** (computed with `poly_ref`).
  Filling is much of the cost, so bigger faces cost more.
- **Where it was measured.** All of these rates come from Mesen2's GSU model.
  No frame-rate table has been taken on a console.
- **What limits us:** the copy band (about 96 lines of every frame) and the
  60 → 30 step, not the rasteriser. A scene is held to 30 fps as soon as it
  misses one NMI, even if it needed only a few lines more (the 48 / 48.5
  rows). The IRQ-driven pipeline in §7 is the lever.

`test_fps_from_screenshots` checks three rows of this table against the
screen rather than the counter (60, 30 and 15 fps). It captures 20
consecutive frames and, for each step, asks whether the canvas rows changed.
Only display lines 72-199 are compared, so the HUD's digits never count.
The screen must change in exactly the steps after the runtime counted a
copy, with no tolerance.

**The HUD's fps** counts copies over one second of VBlanks: 60 on NTSC, 50
on PAL. `gsu_arm` reads the region from STAT78 ($213F bit 4).
`test_fps_window_is_one_second_per_region` boots the demo on both and reads
60 and 50.

## 5a. The self-check line (for a console run)

HUD row 25 reads `CRC rrrr vvvv MATCH    GO eeee`:

- `rrrr` is a CRC-16 of the canvas in Game Pak RAM, and `vvvv` the CRC of
  the canvas that reached VRAM. MATCH means the copy delivered the GSU's
  picture intact; MISMATCH means it did not.
- `eeee` is `GSU_CTL_ERR`: 0000, or 0001 when a job never stopped.

The check runs once at boot, on the first picture, while the screen is
still blank. Press **X** to run it again on the live pipeline. The demo
holds the GSU until the job in flight has been copied by the band, then
compares. The VRAM pass needs a blanked screen with the NMI masked, so the
screen goes black for about 25 frames (0.4 s). VRAM is read through
$2139/$213A after one dummy read: a read prefetches from the old address
before it steps (fullsnes "2139h"), so without it the first word arrives
twice.

Tests: the ROM's two CRCs equal Python's CRC of Game Pak RAM and of VRAM
(`test_x_self_check_equals_python_crc_of_both_memories`), and one damaged
VRAM byte turns the line to MISMATCH
(`test_x_self_check_reports_a_damaged_vram_canvas`).

## 6. Composing it

```toml
globals = [..., "mtap", "gpoly_rom"]      # mtap: the power rule
[[scene]]
features = ["bg_text", "gsu", "gsu_poly"]
```

The scene's enter code does the following:

1. writes BGMODE/TM;
2. calls `gsu_arm` (BG1 registers, map and the blank tile);
3. unless the power rule halted it, calls `gpoly_arm`. That copies the
   program and the palette, runs the init job, then draws and copies the
   first frame synchronously, so the fade-in reveals a picture;
4. runs the boot self-check (`gsu_crc_ram`, `gsu_crc_vram`, §5a) while the
   screen is still blank. It adds about 50 frames (0.8 s) of black at
   power-on.

The NMI hook order is the band itself:

```
gsu_nmi_collect -> text_vblank_commit -> sm_blank_release -> gpoly_nmi_start
```

## 7. Not in v1

Items 1 to 4 below shipped in v2 (§8): the sprite canvas over Mode 7, the
STOP-interrupt pipeline, double buffering, and edge clipping with depth
sorting.

- Polygons in a **sprite canvas** over a Mode 7 floor. The GSU can PLOT in
  OBJ order (SCMR's OBJ mode), but the OAM layout, the 16 KB-per-frame budget
  in OBJ VRAM and Mode 7's VRAM all need their own allocator work.
- A continuous pipeline driven by the GSU's IRQ at STOP, starting the next
  job without waiting for the NMI. That would recover the band's lines for
  drawing at 30 fps and below.
- Two Game Pak RAM buffers, so the GSU draws while the previous picture is
  copied. That only pays once the copy is no longer inside the band.
- Clipping, and z-sorting between overlapping objects (each object is
  convex and culled, but objects draw in slot order).
- A hardware faces-vs-fps table on an FXPak, to set beside §5.

## 8. v2: solids as sprites over a live Mode 7 floor (`gsu_m7_demo`)

`game/gsu_m7_demo` flies a camera over a wrapping 128 x 128-tile Mode 7
floor (`m7c_floor` + `mode7_persp`; Up/Down fly, Left/Right turn). Up to 8
flat-shaded solids stand on it, spinning and hovering. The GSU draws them
into **sprite tiles**, and OAM places them over the floor. A BG3 HUD band
(the top 32 lines, `split_band`) shows the faces, triangles, fps, the GSU
clock, the object count and the pipeline mode.

### 8.1 OBJ mode, and what the allocator does with it

SCMR HT1:HT0 = 3 is OBJ mode: PLOT tiles a 256 x 256 screen in the PPU's own
2-D OBJ order, with 16 tiles per OBJ row. A `[[claims.gsu_ram]]` screen
declares it as `height = "obj"`, with `obj_tiles` set to the prefix of that
order it owns. `gsu_obj` claims 128 tiles (the top-left 128 x 64 pixels) in
16 colours, double-buffered: 2 x 4 KB. The allocator emits SCMR (`$25`),
SCBR per buffer, the buffer size and the tile count. The schema refuses:

- anything but 16 colours: OBJ tiles are 4bpp only, so a 4-colour (2bpp)
  or 256-colour screen would plot tiles no OAM entry can name;
- partial OBJ rows;
- more than 512 tiles;
- buffers that are not whole KB (SCBR counts in 1 KB).

Because the claimed prefix is OBJ VRAM's own layout, each picture is one
linear 4 KB DMA to OBJ tiles 0..127. Nothing is re-tiled.

The atlas holds 8 cells of 32 x 32 pixels, one per object. Cell k's top-left
tile is `(k>>2)*64 + (k&3)*4`. OBSEL is size pair 3 (16/32). When the
object's drawn box fits the cell's centre 16 x 16, the sprite is small
(tile + 17); otherwise it is 32 x 32. The renderer makes that decision from
the transformed vertices' bounding box (`xbox`).

### 8.2 The pipeline

- **The 65816, each frame:** the tick's FIRST act is `gop_commit`, of the
  stage the previous tick built: an idle GSU is started straight from the
  stage, then the stage is published atomically (SEI + MVN to a snapshot)
  for the STOP handler. The tick then reads the pad, moves the camera and
  builds the next stage (8 object records: mesh, base colour, two angles,
  world x/y, height). Committing first starts a job right after the NMI
  rather than ~17 lines later; that is what keeps a job of almost a frame
  at 60 fps instead of locking to 30 (§8.4). The cost is one frame between
  the pad and the picture.
- **The STOP interrupt (`gobj_irq`, the rail's IRQ vector, CFGR IRQ
  unmasked):** collects the finished job's per-object results:
  - culls objects that are not visible or are off-screen;
  - depth-sorts nearest first, with ties in slot order (a stable insertion
    sort), so the nearer solid wins OBJ priority;
  - clips at the screen edges: X9 for the left edge, and entries entirely
    off-screen are dropped;
  - writes an 8-entry OAM image plus its high bits.

  In the pipelined mode (the default; X toggles it) it then starts the next
  job at once, into the buffer that is not waiting to be shown.
- **The NMI (`gobj_nmi_collect`, first in the hook):** when a picture is
  ready, clears RAN to park a job that is still running, copies the 4 KB
  atlas and the 34-byte OAM image, and then restores RAN.
- **The floor follows the picture.** Each buffer records the camera its
  job was drawn for, and the copy records it again as the SHOWN view
  (`gop_shown`, at the copy; reading a buffer's view later raced with the
  next job). The NMI sets the Mode 7 origin, and the pose when it changed,
  to the shown view, so solids never slide over a floor that has moved on
  while the GSU was still drawing. `test_floor_follows_the_shown_picture`
  checks the origin every frame while the live camera runs ahead, and
  `test_screen_rerendered_from_hardware_state` checks the floor's pixels.

### 8.3 VBlank budget: the tightest constraint in this rail

HDMA initialises at line 0 (hclock ~12). Everything the NMI does must be
done by then, and the last thing it does is the engine core's HDMAEN write
($420C): the test breaks on that write, so its line is the whole margin.

| Work (NTSC, SlowROM: GSU carts have no FastROM) | Cost |
|---|---|
| 4 KB atlas copy (one DMA; the A1T/DAS arm around it) | ~24 lines |
| OAM image (34 B, two DMAs) | ~1 line |
| SHOWN view record, Mode 7 origin | ~1.5 lines |
| a pose change (`persp_set_pose`) OR the HUD text commit | ~1.4 / ~0.8 line |
| the engine's HDMA re-arm (channels 4-7, unrolled; 1,872 mc with the core) | ~1.4 line |
| DMAP / BBAD / A1B of both channels, per copy | ~0.16 line |

What made room (audit-1 F2, the HDMAEN write was 1.65 lines before line 0):

- **`own_channel` and the engine's re-arm rule.** `gsu_obj`'s two GP-DMA
  channels are declared `own_channel = true`: the allocator keeps them off
  every HDMA channel of every scene in the build, re-placing or refusing
  when it cannot. Unpinned, that puts them above the last HDMA channel (it
  was ch4 and ch5 above ch0-3). This demo pins its own layout in `game.toml`'s
  `[channels]`: the atlas copy on ch1 and the OAM copy on ch2, HDMA on
  ch4-7. **Why:** on a 1992 NTSC SNES the ch5 / ch4 build died at its first
  copy while `gsu_demo`, which copies on ch1, ran. `game/gsu_copytest` then
  asked the console which difference it was: a GP-DMA on channel 5 never
  returns there, and this layout runs. The allocator now refuses channel 5 to
  every GP-DMA, so unpinned these two would get ch4 and ch7 (docs/01,
  "Erratum: GP-DMA on channel 5"). `gobj_copy` also writes its registers in
  `gsu_demo`'s order, from before the cause was known. Every frame
  `scene_mgr` re-arms only the channels that carry an ACTIVE claim in some
  scene (`ES_SM_REARM_MASK`, here $F0), writing their configuration (and
  DAS only where no scene runs the channel as indirect HDMA,
  `ES_SM_REARM_DAS_MASK`, here $40), never A2A/NLTR, with unrolled 16-bit
  moves. A vblank GP-DMA's channel is never in the mask, so `gsu_obj`
  composes with other vblank claims, `own_channel` or not (an `extra`
  CGDATA claim and `vwf` build and show the solids); what refuses a
  composition now is the VBlank byte budget (`dialog`: 122 B over) or OAM
  ownership (`oam_sprites`, below).
- **The guards (audit-2 N1).** Were the core to rewrite `gsu_obj`'s channels
  from its zero shadow every frame, the atlas DMA would go to INIDISP and
  the screen go black from a passing build. `gsu_obj.asm` asserts at
  assembly that both channels are outside `ES_SM_REARM_MASK`, and refuses
  `oam_sprites` by name. And each copy writes DMAP / BBAD / A1B again (~214
  master clocks over both channels), so the copy is
  right even if something else ever writes those registers
  (`test_the_copy_rearms_its_own_channel_registers`: with the mask doctored
  to $FF the shipped copy still shows the solids; a write-once control goes
  black).
- **Pose only on change.** `view_shown` skips `persp_set_pose` when the
  shown pose is the one in force. A VBlank whose copy did change the pose
  leaves the HUD text for the next VBlank, so the worst VBlank carries the
  larger of the two, not both.
- **The late-start guard.** `gobj_nmi_collect` latches the line the NMI
  entered on; at or past `GOBJ_LATEV` (NTSC 229, PAL 279: enter + 4 lines
  of slack) it skips the copy and counts `GOBJ_LATE`, and the picture goes
  up next VBlank. The tests hold `GOBJ_LATE` = 0 at every load; a test
  forces it to prove the skip.

Measured two ways. `test_hdmaen_lands_six_lines_before_hdma_starts` breaks
on every $420C write of 40 frames under every set at both clocks, pipelined
and flying, the heaviest set frame-paced, and parked: **6.14 lines** NTSC
(PAL 56.12).
That is a fixed set of loads. The worst case needs the pad-driven matrix
(audit-3 R1): every set x clock x pipeline cell, object counts 1-8, flying
patterns, pause, mode and clock toggles and the Y self-check, all pressed
through the game's own input path, two repetitions (4,653 NMIs, 4,532
HDMAEN writes NTSC; 2,313 NMIs PAL):

| Region | Worst HDMAEN line | Margin before line 0 |
|---|---|---|
| NTSC (262 lines) | 255, hclock 1250 | **6.09 lines** over the matrix (6.14 at the test's fixed loads; the same matrix read 6.05, and the fixed loads 6.10, with the old 8-byte re-arm copy). Under the engine's re-arm rule (rem-4): 6.09 over the matrix, 6.10 at the fixed loads |
| PAL (312 lines) | 255, hclock 1226 | 56.11 lines = 6.11 NTSC-equivalent (50 extra lines, same code) |

**Quote ~6.0 lines**: the worst matrix cell is 6.09, the margin is a
property of the load a game reaches, and the same code on a console is a few
tens of master clocks different. The longest copy NMI is 42,062 master
clocks (30.8 lines) from entry on line 225; an idle NMI is 4,408.

**The test's threshold is derived, not pinned.** `MARGIN_LINES` =
`GOBJ_LATE_SLACK` + 1.5 = **5.5 lines**. The late-start guard lets through an
NMI that entered up to 4 lines late (the last line below `GOBJ_LATEV`, to its
last hclock: just under 4.0); that NMI must still end before HDMA starts
with a line and a half over for the re-arm and the HDMAEN write behind the
copy, so a normal NMI needs 4 + 1.5. The measured worst sits 0.5 line (~680
master clocks) above that.

`gsu_obj` still owns OAM outright and does **not** compose with
`oam_sprites`: its 544-byte OAM DMA alone is ~3.5 lines of the 6, and it would
overwrite `gsu_obj`'s slots. The byte budget refuses it, and `gsu_obj.asm`
refuses it by name if the budget ever admits it. That refusal is per
**program**, not per scene: it keys on `oam_sprites`' emitted symbol, so in a
game whose scenes assemble as one unit it also fires when `oam_sprites` is
only in another scene (a menu, say), which would be safe. No game needs that
yet; scope the check when one does. Any new NMI work in this
rail is paid for out of the 6.

**The byte budget knows this.** The allocator's VBlank budget is kept in DMA
bytes (5,952 B). It charges what features declare moving, an arm cost per
transfer, `scene_mgr`'s own NMI time (its core and the re-arm: 1,872 mc =
234 B here) and each feature's declared NMI CPU time (`[claims.dma]
vblank_cpu_mc`, at 8 mc/B). `gsu_obj` moves 4,130 B in 3 transfers, and its
copy NMI's hook also spends CPU that moves no byte: it declares
`vblank_cpu_mc = 7360` (920 B), the whole game hook's CPU on the worst
frame, since nothing else in this rail declares. Measured with the pad
driving the game: `tools/sm_nmi_cost.py --hook` (14 held pad patterns)
7,126 mc; the edge-press matrix 7,150 mc NTSC (4,531 NMIs) and 7,210 PAL;
`gobj_nmi_collect` alone is at most 4,542 mc, the shown pose, HUD text, live
camera and Mode 7 origin the rest; plus 2%, the engine's convention. (The
earlier 5,000 subtracted the idle NMI on the premise that the budget already
held it; only `scene_mgr`'s part is charged, and the idle hook alone reaches
2,830 mc.) The allocator now admits **284 B** of extra `own_channel` DMA
beside `gsu_obj` (before the CPU term: 1,438 B, about 8.4 lines);
`test_the_admitted_extra_dma_stays_inside_the_measured_margin` runs that
limit: 284 B (+ the extra transfer's 128 B arm cost) at 8 mc/B is 3,296 mc,
inside the 8,184 mc margin, one byte more is refused naming the CPU term and
`scene_mgr`'s charge, and a real 284 B GP-DMA added after the copy lands
HDMAEN 4.16 lines before line 0 at the heaviest loads.

**A late re-arm no longer tears the floor.** The NMI core's re-arm copies
channel *configuration* (DMAP, BBAD, A1T, A1B, DASB), DAS only on a channel
no scene runs as indirect HDMA, and never A2A / NLTR. This demo has three
indirect channels among the four re-armed (the two Mode 7 matrices and TM).
`test_a_rearm_landing_late_never_tears_the_floor` holds the NMI until line
2, 20, 40 and 120 of the next frame (the re-arm and HDMAEN land there,
proven by the probe's V latch) and compares every screenshot row with the
undelayed run: 0 rows differ at every line. Two controls put back one
thing the rule forbids (`test_the_control_copies_do_tear_the_floor`): DAS on
the indirect channels tears 106 rows at line 40 and 36 at line 120; A2A +
NLTR (what the old 128-byte copy wrote beyond the configuration) tears 221
rows at line 2. So the probe is known to see a tear.

### 8.3a Hardening (v1's, ported to `gsu_obj`)

| Guard | What it does | Test |
|---|---|---|
| SFR = 0 at arm, `ramb` in the job | no stale GO / bank from a soft reset | (part of every picture test) |
| bounded `gobj_run_sync` | the enter job polls GO at most 8 x 65536 times (~2.5 s: 153 frames measured); then GO = 0, `GOBJ_ERR` = 1, the HUD says `GSU STOPPED: GO TIMEOUT` | `test_a_hung_enter_job_is_bounded_and_reported` |
| NMI watchdog | a job busy for 60 VBlanks (restarted per job) is stopped: GO = 0, RAN = 0, `GOBJ_ERR` = 2, nothing collected (`gobj_stopped` is not called), the 8 sprites hidden, `GO 0002` on the HUD; the floor flies on the live camera | `test_a_hung_job_at_run_time_is_stopped_by_the_watchdog` |
| region-aware fps | the fps window is 60 VBlanks NTSC, 50 PAL (STAT78 at arm) | `test_fps_window_is_one_second_per_region` (60/60, 50/50) |
| self-check line | HUD row 1: `CRC rrrr vvvv MATCH    GO eeee`. At boot, and on Y: the GSU is held, the last picture copied, then CRC-16 of the shown buffer in Game Pak RAM vs OBJ VRAM tiles 0..127 (VRAM read in forced blank with the NMI masked: 2-3 black frames) | `test_y_self_check_matches_python_crcs`, `..._reports_a_damaged_vram_byte` |

`GOP_HALT` has two bits: `GOP_OFF` (1: off for good, the power rule or a
GSU error; the floor follows the live camera and the HUD says why) and
`GOP_HOLD` (2: start no job, used by the self-check).

### 8.4 Faces vs fps (measured)

The camera is parked at the start pose with all 8 objects in view and
spinning. "fps" is pictures shown per second: the runtime's copy counter,
which the screenshot test cross-checks step for step.

**Every row is a cold start, and the table shows the minimum.** Each row
is measured from six different cold starts: a fresh machine per start,
each with its own power-on seed, the load written on its own frame (60,
61, 63, 66, 70 or 75), 40 frames to settle, then copies counted over 240
frames. (The first version of the tool wrote the load on frame 60 of one
seed and only moved the counting window, so its six "phases" shared one
initial condition: audit-2 N3.)
A table made by walking one booted machine from 1 object to 8 recorded a
history: audit-1 F4 found ico x6 @ 10.74 MHz at 60 fps that way and 30 fps
from a cold start. The rate locks into a frame phase. A job whose OAM image
is built just after the NMI waits a whole frame, every other frame. The fix
is the commit-first tick (§8.2): the job now starts right after the NMI. "GSU jobs/s"
is the GSU's own throughput: it is measured with `GOBJ_BENCH` set, so every
STOP starts the next job even with no new parameters. Faces are the meshes'
total; back faces are culled before the fill, so about half are drawn.

The meshes:

| Set | Meshes |
|---|---|
| fleet | darts, icosahedra, a cube, an octahedron, a prism |
| ico | icosahedra (20 faces) |
| geo | geospheres (80 faces) |

Reproduce with `python tools/gsu/opoly_fps_table.py` after
`make gsu_m7_demo`.

| set | objects | faces | triangles | fps @ 21.48 MHz | GSU jobs/s @ 21.48 | fps @ 10.74 MHz | GSU jobs/s @ 10.74 |
|---|---:|---:|---:|---:|---:|---:|---:|
| fleet | 1 | 8 | 8 | 60 | 352 | 60 | 270.5 |
| fleet | 2 | 28 | 28 | 60 | 240.5 | 60 | 173 |
| fleet | 3 | 34 | 40 | 60 | 200 | 60 | 140.5 |
| fleet | 4 | 42 | 48 | 60 | 177 | 60 | 122.5 |
| fleet | 5 | 50 | 56 | 60 | 155.5 | 60 | 107.5 |
| fleet | 6 | 58 | 76 | 60 | 132 | 60 | 90 |
| fleet | 7 | 66 | 84 | 60 | 121 | 60 | 82.5 |
| fleet | 8 | 86 | 104 | 60 | 106 | 60 | 71 |
| ico | 1 | 20 | 20 | 60 | 287.5 | 60 | 209 |
| ico | 2 | 40 | 40 | 60 | 209.5 | 60 | 145.5 |
| ico | 3 | 60 | 60 | 60 | 165.5 | 60 | 112 |
| ico | 4 | 80 | 80 | 60 | 136 | 60 | 90 |
| ico | 5 | 100 | 100 | 60 | 116 | 60 | 76 |
| ico | 6 | 120 | 120 | 60 | 101 | 60 | 66 |
| ico | 7 | 140 | 140 | 60 | 90 | 47 | 59 |
| ico | 8 | 160 | 160 | 60 | 81.5 | 52.5 | 53 |
| geo | 1 | 80 | 80 | 60 | 179.5 | 60 | 115 |
| geo | 2 | 160 | 160 | 60 | 111 | 60 | 68.5 |
| geo | 3 | 240 | 240 | 60 | 81 | 49.2 | 49.5 |
| geo | 4 | 320 | 320 | 60 | 63 | 39 | 39 |
| geo | 5 | 400 | 400 | 52.8 | 53 | 32.2 | 32 |
| geo | 6 | 480 | 480 | 45.8 | 46 | 27.5 | 27.5 |
| geo | 7 | 560 | 560 | 40 | 40 | 24 | 24 |
| geo | 8 | 640 | 640 | 35.8 | 36 | 21.2 | 21.5 |

fps is the minimum over the six cold starts (`tools/gsu/opoly_fps_table.py`
keeps every start's rate in its JSON); geo x5 @ 21.48 MHz reads 53.0 from all
six but 52.8 over audit-2's 13 other routes, so 52.8 is published. Every row is start-stable to 0.5 fps
except ico x7 @ 10.74 MHz, against the GSU's 59 jobs/s: 47.0-53.0 fps over
the six starts, and 48.2-55.0 over audit-2's 13 routes to the same load
(other write frames and seeds, A/B presses up and down, arriving at the
other clock): **47-55 fps depending on how the load was reached**. A load
just below 60 still loses some pictures to the frame phase; it cannot reach
60 in any case.

In summary:

- **At 21.48 MHz:** 60 fps holds to 320 faces (4 geospheres). 640 faces
  (8 geospheres) give 35.8 fps.
- **At 10.74 MHz:** 60 fps holds to 120 faces (6 icosahedra, 2 geospheres).
  640 faces give 21 fps.

Sprites are cheaper than the v1 BG canvas (§5). The GSU clears 4 KB rather
than 16 KB, each solid is drawn at sprite size, and the copy is outside any
forced-blank band. The display is capped at 60 by the one copy per VBlank.
Screenshot-counted rates (`test_fps_from_screenshots`):

```
GSU-M7-FPS fleet_21: 19 new pictures in 19 frame steps, 19 copies, counter fps 60
GSU-M7-FPS geo_10: 7 new pictures in 19 frame steps, 7 copies, counter fps 22
```

### 8.5 Per-line sprite limits

At most 8 entries, each 16 or 32 pixels wide. The worst line holds 8 x 4 =
32 slivers, inside the PPU's 34, and 8 sprites, inside its 32. `gsu_opoly.asm`
asserts this at build time. The tests also count it from OAM in every
scenario, and `tests/test_gsu_opoly_ref.py` counts it for the heaviest set
at 22 headings.

### 8.6 What the tests read

`tests/test_gsu_m7_demo.py` reads:

- **Game Pak RAM:** the atlas equals `tools/gsu/opoly_ref.py`'s render of
  the parameters the job itself read, and the per-object results equal the
  reference's projection.
- **OBJ VRAM:** it equals the reference atlas.
- **OAM:** slots 0..7 and their high bits equal the reference's sorted,
  clipped, sized entries, and the other 120 are parked. One scenario
  straddles the left edge (X9).
- **Screenshots:** every lit solid pixel is its palette colour; the floor
  shows around the solids; no solid shows in the HUD band.
- **The Mode 7 origin:** it equals the shown picture's camera.
- **fps:** counted from screenshots, step for step: a copy made in one
  frame step is a new picture in the next, with no tolerance.
- **The VBlank:** the line of the HDMAEN write, by breakpoint, NTSC and
  PAL; the late guard's skip; no WRAM or Game Pak RAM byte read before it
  is written (Mesen's access counters, type 28 for Game Pak RAM).
- **The first picture:** the enter job's atlas (buffer 0) and OBJ VRAM
  equal the reference, and so do both boot CRCs.
- **The screen from hardware state alone:** sprites re-rendered from OAM +
  OBJ VRAM + CGRAM and the floor from the ROM pose bins + Mode 7 VRAM at
  the shown view, against screenshots, 24 frames flying and turning.
- **The floor agreement on the ROM pose tables:** the shipped bins equal
  the reference's coefficients, and 5,000+ ground points on a grid land
  within p99 3 / worst 4 screen pixels of the floor (measured p99 2.9,
  worst 3.8: the solids' projection and the floor's quantised tables part
  by a few pixels at the horizon).
- **The hardening:** §8.3a.
- **The power rule:** with a multitap in port 2 the GSU never runs and Game
  Pak RAM is untouched, but the floor still flies.

`tests/test_gsu_opoly_ref.py` checks the reference against things it did
not compute itself:

- the PPU's 16-wide OBJ tile order;
- that each solid's ground point lands where the Mode 7 floor shows that
  world point;
- that every lit pixel lies inside the sprite its size bit names.

### 8.7 Hardware: what the console run showed, and what it did not

The demo ran on a 1992 NTSC SNES with an FXPak Pro on sd2snes+ 3.0.1. Its
scene also ran there as Test 1 of `gsu_copytest`: 600 pictures in ten seconds,
no fault recorded. So
the three items below worked on that console. They are still worth knowing on
another one. The build before it hung on its first atlas copy, because that
copy was a GP-DMA on channel 5 (docs/01, "Erratum: GP-DMA on channel 5").

- **RAN parking mid-job.** The copy clears RAN while a job may still be
  running. In Mesen2 the GSU then stalls on its next RAM access and resumes
  when RAN returns. Fullsnes describes the same wait.
- **The STOP IRQ** is emulated by Mesen2 (verified: the IRQ count advances
  once per job).
- **The 6-line VBlank margin** is measured in an emulator. A console
  whose DMA timing differs slightly eats into it; the late-start guard
  covers a late NMI, not a slow copy.

### 8.8 Still not done (v3)

- Moving the atlas copy out of the NMI: HDMA-driven, or split across two
  VBlanks with a third buffer. That would widen the VBlank margin and allow
  more than 128 tiles.
- More than 8 solids: more cells, or a second atlas page with OBJ name
  select.
- Per-object occlusion against the floor (a solid behind a hill). The floor
  is flat, so there is nothing to test yet.
- A console faces-vs-fps table on an FXPak, to set beside §8.4.

## 9. The SuperFX beside the MSU-1, in one ROM (`gsu_msu_proof`)

MSU-1 is not a cart board: the chip answers at $2000-$2007 on any layout and
nothing in the header names it (the cart finds it by the `.msu` file beside the
ROM). So it composes with a `gsu_ram` cart as it is: the allocator emits the
SuperFX header ($20 / $14 / $FFBD) and grants both I/O windows. What a cart
cannot hold is two coprocessors, and a `gsu_ram` claim beside the SA-1 board is
refused (`tests/test_chip_fold.py`).

`game/gsu_msu_proof` is the CONSOLE GATE for that combination: one launch, no
buttons, three scenes.

| scene | what runs | what it proves |
|---|---|---|
| `fly` | `gsu_m7_demo`'s scene, its own `fly.asm`; track 1 (eight tones); 64 KB read from the `.msu` into WRAM bank $7F, 1 KB a frame, in four seeks out of file order, every word checked; three times | GSU + music + data stream together at 60 fps |
| `film` | 5 s of 8bpp video, `msu1_fmv2` unchanged, track 2 as its soundtrack | the video player on a SuperFX cart |
| `result` | `PLAYED OK`, or `PROBLEM:` and the first thing that went wrong, over every counter | |

### 9.1 Measured costs (Mesen2)

| quantity | value | how |
|---|---|---|
| VBlank margin before HDMA starts, solids + load + music | **5.76 lines NTSC**, 55.71 PAL (bar: 5.5) | every HDMAEN write by breakpoint, `gsu_m7_demo`'s loads (`test_hdmaen_keeps_its_margin_while_the_msu1_loads`) |
| ...of which the letterbox gate costs | 41 B of the allocator's budget (328 mc, 0.24 line) | `bb_gate` on channel 3 adds one channel to the program's re-arm mask, in every scene (`scene_mgr` charge 234 -> 275 B) |
| MSU-1 audio, seeks, the load | **0 VBlank bytes, no DMA channel** | all main thread; the chip mixes the audio itself |
| `msu1_read_block`, 1 KB | 96,526 mc = 70.8 lines (94 mc a byte); 127,874 when the STOP interrupt lands inside | exec breakpoints at both ends, 192 calls |
| main loop done by line (of 262, NMI at 225) | 22 idle; 94 median / 115 worst reading 1 KB; 130 / 138 checking 512 B | exec breakpoint on `sm_frame_sync`, eight solids at 21.48 MHz |
| pictures while loading | 60 a second, a new one after every frame of a 200-frame load and check; 0 lost, 0 late | OBJ VRAM compared frame by frame |
| film windows' DMA ends | bottom band 221, VBlank 257, top band 39 (deadlines 224 / 262 / 40) | `ES_FV2_DIAG` |

So a scene like this one can read about 2 KB a frame (120 KB/s) and keep a
quarter of the frame free. A GP-DMA from the port would be eleven times
faster, but it needs its own channel and has not been tried on a console.

### 9.2 What a game built on this must know

- **Channels.** The whole program holds the plan 0-2 GP-DMA, 3-7 HDMA, none on
  5 or 6: `fv2_bq` + `fv2_vq` = 0, `gobjq` + `fv2_bc` = 1, `gobjo` = 2,
  `bb_gate` = 3, `m7ab` / `m7cd` / `bgm` / `tmi` = 4-7 (`[channels]` in its
  `game.toml`). The player's two band transfers (tiles, then the palette) cannot
  share a channel number, so the palette rides the atlas's. The mask is what
  the emulator's DMA controller saw, not only what was declared
  (`tests/test_gp_dma_seen.py`).
- **The re-arm mask is the program's.** Every HDMA channel any scene uses is
  re-armed in every scene's NMI: a new one costs every scene ~330 mc.
- **Compose `tap_check`, not `mtap`,** for the power rule (§1). `mtap` holds
  WRIO for the whole program, and the video player needs WRIO's bit 7 for its V
  counter: the two are refused in one scene. `tap_check` asks the same question
  once and declares its ports `boot = true`.
- **Leaving the solids' scene** needs `gobj_disarm` (`gsu_obj_exit.asm`) in the
  scene's exit: the cart holds the IRQ line until SFR is read. Re-entering is
  the scene's own enter; no ROM does it yet.
- **One IRQ vector, two owners.** The STOP interrupt and the film's scanline
  interrupt never share a scene, so the vector dispatches on the scene
  (`main.asm`, IRQ).
- **The video needs the header's first 40 bytes** of the `.msu`; a game's own
  data goes behind the streams, its offset in the header's tail (+40).
- **VRAM.** `fly`: floor $0000-$3FFF, atlas $4000-$47FF, text map $4800, font
  $5000; 12,432 words free. `film`: 29,216 of 32,768 words. All of WRAM bank $7F
  is this ROM's load buffer.

### 9.3 On a console, and what a console could do differently

It ran on a 1992 NTSC SNES with an FXPak Pro on sd2snes+ 3.0.1 and ended on PLAYED OK: solids
at 60 pictures a second, the music, and every word of the data file right. **The film at its
end was visibly wrong** (colours, full-width streaks) while every counter was clean and the
emulator shows it right. The cause is not known, so do not ship `msu1_fmv2` on a SuperFX
cart. The lesson for a test ROM: read the picture back, do not count pictures.

- The busy flags are real there: a seek takes milliseconds (`msu1_data_ready`
  polls once a frame; nothing is dropped, the load just starts later) and a
  track select may take longer at boot.
- The data port is read by the CPU while the GSU runs. No emulator models the
  cart's bus arbitration between its two cores.
- The film streams ~0.98 MB/s off the SD card, plus the audio.
