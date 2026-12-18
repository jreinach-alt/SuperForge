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

**FXPak Pro.** SuperFX support needs FXPak firmware **v1.12.0 or later**.
Earlier firmware will not boot the image. The cart type is read from the
header below.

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

## 5a. The self-check line (for the first console run)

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
