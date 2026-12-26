# Making games for SuperForge FX

Welcome! By the end of section 0 you'll be walking round a small 3D room. After that it's
your room.

<img src="../img/gif_sffx_hall.gif" width="512" alt="sffx_hall: a flight through a hall of pillars, flames and stained glass, drawn by the chip as you go">

SuperForge FX is this project's own 3D chip for the SNES. A game hands it a short list of
what to draw; it draws textured, lit, depth-buffered triangles into cart RAM, a picture of
224 x 144 in 256 colours, 30 times a second. The console itself is unmodified: the chip
sits on the cartridge, as the coprocessors of the 1990s did.

**Where it runs.** In the emulator core you build from this repository, one command. And on
an FXPak Pro flash cart, where the chip is a core for the cart's FPGA. **That takes our core and a
firmware for the cart that knows it, and neither is published yet**, so for now you play what you
make in the emulator.

**What has run on a console.** Two ROMs, on one 1992 NTSC SNES (CPU version 2) with an FXPak Pro
(Rev D):

- `sffx_first` (section 8) on 2026-12-24, which flies through the lantern hall of `sffx_hall`: 30
  pictures a second, none late, and then flown freely with the pad; slowest picture 21.45 ms;
- `ironworks` on 2026-12-25, played for about eight minutes: PLAYED OK, 14,649 pictures, longest
  24.56 ms, 1 slow, 0 uploads late, 0 wrong words in the last picture.

Those two were earlier builds (`cdd2f36e…`, `06d150db…`) with the chip's old cart type (section 2) and black
bands made with HDMA. What this tree builds (`sffx_first`: `a530bd53…`, `ironworks`: `eb9ab8f9…`) ran there
as well, on 2026-12-25, and looked and played right; its numbers were not written down. Every other game here, and
every other number on this page, is the emulator's.

| piece | where |
|---|---|
| the smallest game, **the one to copy** | `game/sffx_room`, `tools/gen_sffx_room.py`, `tests/test_sffx_room.py` |
| a larger scene: levels of detail, sprites, a sky, moving parts | `game/sffx_hall`, `tools/gen_sffx_hall.py` |
| **a whole game on foot**: a level, doors, machines, weapons, a boss, sound (section 9) | `game/ironworks`, `tools/iwf_level.py`, `engine/features/fpw_*` |
| rooms by the dozen; a fight with a moving enemy, a frame and figures | `game/ironworks_tour`, `game/warden` |
| the cart: header, cart RAM, list builder, start / poll | `engine/features/sffx` |
| the pictures on the screen, and the pacing | `engine/features/sffx_view` |
| the same with a frame and a bar of the game's own | `engine/features/sffx_cockpit`, `tools/sffx/cockpit.py` |
| meshes, textures, images, the same lists on the PC | `tools/sffx/dl.py`, `tools/sffx/colour.py` |
| the linker config, the image's last step | `vendor/rom/sffx.cfg`, `tools/sffx/finish.py` |
| which emulator core is used | `vendor/sffx_core.py`; `python3 vendor/sffx_core.py` prints it |
| the emulated chip, its reference model, its specifications (GPL, see its README) | `vendor/sffx_chip` |

## 0. First picture

This is where the steps below end, the first screen of `sffx_room`:

![sffx_room: a brick room, a block in the middle, a green gem](../img/sffx_room.png)

**What it costs in time.** The emulator is compiled once: about 25 minutes of processor time.
On an idle machine with eight cores expect about 5 minutes, with two cores about 15; on a busy
one it has taken 46. That comes on top of the kit's normal emulator, which `tools/setup.sh`
builds, because this one is a build of its own. Everything after it takes seconds.

From a fresh clone:

```bash
bash tools/setup.sh                              # the toolchain, if you have not yet
make sffx-core                                   # the emulator core with the chip
make sffx_room                                   # the smallest game -> build/sffx_room.sfc
python3 tools/play.py build/sffx_room.sfc        # play it: a window, sound, keyboard or gamepad
python3 tools/shot_sffx.py build/sffx_room.sfc out.png
python3 tools/shot_sffx.py build/sffx_room.sfc out2.png --then 60 --then 120 up right
python3 -m pytest tests/test_sffx_room.py -q     # the whole game played and checked
```

`play.py` runs the emulator at the console's speed (its gamepad support has not been tried with a real
pad yet, the keyboard has); it needs a desktop, and on a machine
without one the screenshots are the way to look. `shot_sffx.py` plays a script from power-on:
display frames, and the buttons held during them. It says what else a screenshot does.

`out.png` shows a brick room, a block and a gem. **Change one thing:** in
`tools/gen_sffx_room.py` make the gem bigger (`9` and `15` in `world()`), or the light
warmer (`shade()`), `make sffx_room`, and take the picture again. The test still passes:
it compares with what the generator now says.

**Is the world too full anywhere?** `python3 tools/sffx/sweep.py sffx_room` draws it from every
place in every direction on the reference model and names the fullest views. The limit one
meets first is 128 triangles on one line of the screen (section 3), a screenshot does not
show how near it is, and a view down a long room or through several doors is where it lies.
Run it when the world has grown.

**A game of your own** starts as a copy:

```bash
python3 tools/sffx/new_game.py mygame "MY GAME"   # the game, its world, its test, its make target
make mygame                                      # another ROM with the same content
make rail-registered                             # every list that must know a game knows it
python3 -m pytest tests/test_mygame.py -q
```

Now change it. In this order: the world (`world()` in the generator, section 5), what moves (`build`
in `scenes/play.asm`, section 4), the rules of the game (`step`, ordinary 65816 code), and
its state (`state.toml`: add a line, use it as `US_NAME`). The test's `pilot` plays by the room's
rules, so it changes with `step`; the tests that compare pictures do not. Leave `status.asm`'s
first half alone: it is what a player without the chip sees.

## 1. Rules you must not break

**The 65816 writes cart RAM only while the chip is idle.** A console write just behind one of the
chip's own accesses has no proven timing margin on the cartridge's pins. The feature keeps the rule
for you: a list is built in WRAM, and `sffx_start` copies it to the cart and starts the job in one
call, or refuses (carry set, nothing written) while a job runs. `sffx_store` does the same for a
save. A store to an `ES_X_` symbol anywhere else stops the build (`no_literals`, class `sffx-ram`).
What the gate cannot see is a pointer you made yourself: do not. The emulator does see it: every job's
line in the `SFX_LOG` file counts the bytes written beside it (`busy_writes`, section 6). Reading cart RAM, by CPU or DMA, is
free at any time.

**After a job was cut short, wait.** One byte of the chip's may still be on its way after ABORT, after
RESET and after a job that ended with any error. For 256 chip clocks (64 master clocks) the 65816 must
not write cart RAM, nor GO: counted from the write to CTRL, or from the first read of STATUS that shows the
error, and nothing may be written before that read. The feature waits for you, inside `sffx_abort` and
`sffx_poll` (172 master clocks measured, with the call; 212 across a memory refresh), and both routines
that write cart RAM poll immediately before they write. A picture that ends well costs nothing. The
feature never writes RESET; code that adds it must call `sffx_wait` after it.

**Programs for this chip are SlowROM, always.** The console and the chip share the ROM, so a FastROM read
right behind one of the chip's accesses gets its byte about 108 ns after /RD at the slot (calculated),
inside the range the board's designer measured as too late, whichever build of the cartridge logic is
loaded. A build with the newer chip-select guard can also lose a FastROM read in a long bus cycle. The
allocator, `sffx.asm` and `finish.py` refuse a FastROM header, and `no_literals` (class
`sffx-slowrom`) refuses any store to `$420D` that is not plainly 0, with no override. Time-critical loops
can run from WRAM.

**No wait loops.** `sffx_poll` asks once. `sffx_view` bounds every job at 8 display frames, then stops
the chip and sets `ES_SFV_PROB`; a scene that sees it leaves for a screen that says so.

**Detect first.** `sffx_init` runs once, in MAIN, before anything touches cart RAM. If `ES_SFX_WHY`
is not 0, show a text screen and touch neither the chip nor `$70-$71`: there may be anything there.
`game/sffx_hall/scenes/status.asm` is that screen.

**No multiplayer adapter.** `mtap` does not compose, and `sffx_init` refuses when `tap_check` finds an
adapter at boot. This is the Super FX carts' power rule, kept here as a precaution: nobody has
measured what this chip draws. If a measurement clears it, the refusal in `allocate.resolve_cart` and
the test in `sffx_init` are the two places.

**No general-purpose DMA on channel 5**, as on every cart (docs/01).

**No HDMA in a scene with the chip's pictures.** Transfers run during the lines above and below the picture, and a
general DMA that ends just as HDMA starts can stop a console with a version 1 processor (the earliest ones; docs/01
has the source). The allocator refuses such a scene. Gradients, split screens and wavy lines belong in scenes
without `sffx_view` and `sffx_cockpit`, or into the picture.

## 2. The cart

`cart = "sffx"` in `game.toml` composes the feature; that makes the ROM this cart. **The header is the
chip's own**: map mode $20, type $F4 ($F5 is kept for carts with a battery), sub-type $53 at $FFBF, game code "SFXD" at
$FFB2, 128 KB of expansion RAM. A cart is ours only if all of that agrees; the allocator writes it. Our first ROMs
said $17 or $18, which is another chip's type: they do not start the chip any more, build them again. On the
FXPak Pro the chip's core is the file `/sd2snes/fpga_sffx.bi3`, and the firmware has to be one that knows the type;
neither is published yet.

**Where nobody knows the type**, another cartridge, older firmware, any other emulator, the ROM runs as a plain LoROM one.
The game then has to say so: `NO SUPERFORGE FX CHIP`, and what to do about it. `game/sffx_hall/scenes/status.asm`
has the page, and section 1 the rule behind it.

One coprocessor a cart: `sa1`, `gsu_ram` and `sram` claims are refused beside it. **The MSU-1 composes**: it
is no cart board, and the chip's shell keeps it. (The allocator proves the composition; no game has
played a track while pictures render.)

**ROM.** Up to 12 MB.

| image offset | 65816 | what |
|---|---|---|
| $000000-$07FFFF | banks $00-$0F at $8000, as every rail | the program: code and the allocator's `rom` claims |
| $080000-$3FFFFF | `$C8:0000`-`$FF:FFFF`, linear | chip data, segment `CHIP`; the 65816 can read it too |
| $400000-$BFFFFF | none | chip data only the chip can read: `finish.py --tail FILE` |

The chip addresses all of it by image offset, and that is the pointer a display list carries. So data
behind 4 MB needs nothing special in a list; the 65816 just cannot look at it. What the 65816 needs
from there, such as a height map, has to be stored a second time in the first 4 MB. `finish.py` pads
the image to a power of two and writes the size byte.

**Cart RAM.** 128 KB, claimed with `[[claims.sffx_ram]]`:

| kind | what | placed |
|---|---|---|
| `frames` | the two frame stores the chip draws into (`sffx` claims them) | $70:8000 and $71:0000, fixed by the chip |
| `list` | the display list (`sffx` claims it) | anywhere |
| `tables` | the chip's Mode 7 tables, an HDMA source | not across a bank |
| `data` | yours. `battery = true` is refused: **a game for this chip cannot save yet** (section 7) | anywhere; a save will be in the first 32 KB |

Each claim emits `ES_X_name` (with `_BANK`, `_LONG`), its chip offset `_OFS` and its list pointer `_PTR`.

## 3. What the chip draws, and how much

Triangles with vertices in 16-bit world units; textures of up to 256 x 256 texels, wrapped or clamped;
flat colours; cutouts (texel 0 is a hole); camera-facing sprites; light baked into the vertices or one
directional light; distance fog. All of it depth-tested per pixel and perspective-correct. No
transparency, no filtering, no mip-maps: keep textures near one texel a pixel or they shimmer.
`tools/sffx/mip.py` already makes the smaller copies a later chip will pick from, and `dl.material` takes their
mode byte; today's chip ignores both. `tools/sffx_shimmer.py` measures the shimmer: on `ironworks_tour`'s far floors a
step of a sixteenth of a unit changes the picture about 30 times more than the floor's movement would.

**Limits a picture** (one place holds the first three: `[sffx]` in `allocator/substrate.toml`, emitted
as `SF_SFFX_MAX_TRIANGLES`, `_VERTICES` and `_ACTIVE`):

- **368 triangles** (at 144 lines) and **768 vertices** that survive culling, clipping and back-face
  removal. Ordinary content has about 1.9 vertices a triangle, so the two run out together.
- **128 triangles crossing any one scanline** (error 5). A view down a long room can reach this before
  the stores fill, because everything far away sits on the few lines round the horizon. The demo's
  worst line has 108 with only 240 triangles in the picture. Coarser distant detail is the cure.
- 32 cutout spans on a line; 64 vertices a VERTS command.
- **A picture is at least 32 pixels wide.** The chip does not refuse a narrower one, so `SFFX_CMD_FRAME`
  and `dl.cmd` do. `SFFX_CMD` does not take FRAME, so the check cannot be passed by.
- 128 commands (END included) and 32 matrices a list, by `sffx`'s layout. Bulk goes into lists in ROM
  that yours CALLs; they do not count here.
- A texture may repeat over at most 767 texels within one triangle.

What does not fit is left out (errors 3, 4, 5): the picture still completes and is shown. After errors 1
(bad command), 2 (bad pointer) and 6 (the memory did not answer for 24 ms) it is broken off: it is not
shown and no further one is started. `ES_SFV_PROB` becomes `SFV_BAD_ERROR` either way, and the demos then
leave for their PROBLEM page. A game that would rather lose a triangle than stop defines `SFV_COUNT_LOST`
(section 4): errors 3, 4 and 5 are then counted and the flight goes on.

**Programs for the geometry processor.** The SDK ships none and has no assembler for them: every picture
runs the chip's built-in program. If you load your own (PROGRAM), it must read SYNC before it HALTs;
otherwise a byte can land after a job that reported no error, and no wait covers that.

**Time.** A picture is up for 33.3 ms, but the chip cannot use all of it: it starts right after a flip, or
later, and is only looked at twice a display frame. Measured with `ironworks_tour`'s ride on a chip slowed down step
by step (an emulator build that drops a share of its memory slots; 1,300 display frames each):

| the chip's times: mean, 95 % under, worst | slow pictures as it is | with `SFV_EARLY_GO` (section 4) |
|---|---|---|
| 26.2, 31.0, 32.6 ms | 0 of 646 | 0 of 646 |
| 28.5, 31.9, 34.7 ms | 38 of 626 | 0 of 645 |
| 30.7, 33.4, 36.5 ms | 120 of 585 | 7 of 642 |
| 32.1, 35.7, 38.8 ms | 320 of 485 | 26 of 632 |

`warden` behaves the same: with the option, no slow picture at a mean of 31.6 ms and a worst of 33.5,
where the old pacing shows 75 of 610.

So single pictures of 32 ms pass, because an upload does not begin until a display frame after the chip should
be done; it is the mean that counts: **up to 26 ms as it is, 30 with the option.** One case is tighter: started
in the other of its two steps, the old pacing shows one slow picture the first time a job takes more than
25.8 ms, and none after that.

What pictures cost, measured with
`sffx_hall`, 1,970 pictures of a flight with random buttons (66 s; 8 to 240 triangles, 458
vertices in the fullest pictures), by the chip's own clock counter:

| memory the console leaves the chip | emulator switches | mean | 95 % under | worst | pictures late |
|---|---|---|---|---|---|
| what a simulation of the cart's shell gives (the model's default) | none | 14.5 ms | 19.6 | **21.4** | 0 |
| one access a bus cycle, DMA included | `SFX_SLOTS_PER_CYCLE=1` | 16.3 ms | 20.6 | 22.3 | 0 |
| two a bus cycle | `SFX_SLOTS_PER_CYCLE=2` | 12.1 ms | 16.6 | 19.2 | 0 |
| one a bus cycle, none during DMA | `SFX_SLOTS_PER_CYCLE=1 SFX_SLOTS_DMA=0` | 22.0 ms | 27.5 | 34.8 | 44 |

Which row is true on a cartridge has not been measured. **Plan for 24 ms in the second row** and there is some
room for the last. The cheapest pictures of that flight, a wall close up with about ten triangles, took
9.4 ms in the first row; the rest is what visible pixels and triangles add. The line over the demo's picture shows every picture's real cost.

The 65816's side: the upload takes 16 KB a display frame, about 115 of 262 lines, all of it in
the black bands and VBlank; copying a list costs about 56 master clocks a byte (400 bytes: 16 lines).

## 4. A scene

```toml
cart = "sffx"
globals = ["scene_mgr", "input", "fade", "text_dp", "font_rom", "enter_scr"]
[[scene]]
id = "fly"
features = ["sffx_view"]
```

MAIN calls `tap_check_init`, then `sffx_init`. The ROM's IRQ vector goes to `sfv_irq`, its NMI hook calls
`sfv_nmi`. In the scene: `sfv_arm` at enter; on the first tick `sfv_start` and the band interrupt;
`sfv_disarm` at exit. Every tick:

```asm
    jsr sfv_can_build               ; C = 1: the last list still waits
    bcs @done
    jsr my_step                     ; one step of the game's world a picture
    lda z:ES_SFV_GO                 ; the number of the picture being built
    and #1
    jsr sffx_dl_begin               ; X = the cursor; keep it
    SFFX_CMD_FRAME 224, 144, 0      ; always first
    SFFX_CMD SFFX_PALETTE, 0, 0, MY_PALETTE
    lda z:ES_SFV_GO
    bne :+
    SFFX_CMD SFFX_CALL, 0, 0, MY_SETUP
:   jsr sffx_mtx_view               ; SFFX_YAW, _PITCH, _POSX/Y/Z -> a matrix
    SFFX_CMD_PTR SFFX_VIEW, 0, 0
    SFFX_CMD SFFX_CALL, 0, 0, MY_WORLD
    SFFX_CMD SFFX_DRAW, 0, 0, 0
    jsr sffx_dl_end
    jsr sfv_submit                  ; copied and started when the chip is free
@done:
```

- **The first list** after `sfv_start` sets COLORMAP, PROJ and every MATERIAL. The chip keeps them (and
  the light and fog) from then on. Baked into one list in ROM, that is one CALL.
- **Every list** sets FRAME and PALETTE first and ends with DRAW. A CALL never disturbs the caller.
- `SFFX_CMD op, p, w, pointer` takes the four fields of the table in
  [`vendor/sffx_chip/docs/SPEC_DL.md`](../../vendor/sffx_chip/docs/SPEC_DL.md) section 1, every command there is; `SFFX_CMD_PTR` takes the pointer
  from `ES_SFX_PTR`. All macros keep X as the cursor and use A.
- A moving object is a matrix and a CALL: put its place in the position words, its angle in A,
  `jsr sffx_mtx_yaw`, `SFFX_CMD_PTR SFFX_MODEL, 0, 0`, CALL. Do it after the camera's VIEW.
- A CULL in front of each piece of world skips it for 1 test instead of its vertices. `Mesh.culled`
  writes it. Pick levels of detail on the 65816, by distance, as `fly_list` does with its bays.

Three more commands, as a game writes them. The records are made on the PC and put into the
image; their offsets come from the generated `.inc`.

```asm
    SFFX_CMD SFFX_FOG, 0, 0, MY_FOG             ; img.add(dl.fog(160, 900)): full light up to 160
                                                ;   units, none from 900 on; dl.NO_FOG ends it
    SFFX_CMD SFFX_SPRITE, SLOT, 0, MY_FLAME     ; a picture that always faces the camera:
                                                ;   img.add(dl.sprite((x, y, z), 9, 30, (32, 64)))
                                                ;   foot, half width, height, texels; SLOT = its material
    SFFX_CMD_PTR SFFX_MATERIAL, SLOT, MY_FLAME_W ; another texture for a slot, from ES_SFX_PTR: that is
                                                ;   how a flame moves. MY_FLAME_W = log2 of its width
                                                ;   | log2 of its height << 4 | dl.CUTOUT and the like
```

`scenes/fly.asm` of `sffx_hall` uses all three. A cutout's holes are texel 0: hand `colour.make` the
texture as (RGB, mask).

**The line of text**, with `sffx_view`: 28 characters over the picture's top 8 rows, so keep nothing there that
matters. 32 tilemap words in `ES_SFV_TEXT`, of which the picture covers 28 from `SFV_COL0` = 2 on, then `ES_SFV_TEXTON` = 1; wait for it to be 0
before the next. Characters are `SFV_T_ATTR | SFV_FONT_TILE + c - 32`, space to underscore.

**Two choices**, made by a symbol in `main.asm`, outside every scope, before the scenes are included. Without
them `sffx_view` is byte for byte what it was.

- `SFV_EARLY_GO`: up to five more looks at the chip in mid-picture, while a job of an earlier display frame
  runs, so that a list that waits starts as soon as the chip is done and its frame store free. They cost
  about 2.5 lines of 65816 time a display frame. **New games should define it**; the value chooses the delay:
  - `1`: always 5 display frames from the pad to the screen, and the chip has all of its time. The game builds
    each list a display frame ahead, so however long its own step takes costs the chip nothing.
  - `2`: always 4 display frames, the most direct. The list is built just before the chip starts on it, so
    the time of the game's own step comes off the chip's.
- `SFV_COUNT_LOST = address`: the long address of a word of yours that counts pictures which lost triangles.

**A frame and a bar round the picture**, the layout for new games. `sffx_cockpit` in place of `sffx_view`, and in
`main.asm`, outside every scope, `SFV_COCKPIT = 8` (or `0`: no bar) and `SFV_EARLY_GO = 1` or `2`. The picture stays
224 x 144. The 16 pixels on each side of it and a bar of 8 lines right under it are the game's own tiles, loaded
once and drawn by the console, over the picture too where they are not clear. The black is 36 lines above and 36
below.

- **The frame** is an array of colour numbers 0-31, 152 lines of 256 (144 without the bar). `tools/sffx/cockpit.py`
  packs it; `tools/gen_warden_frame.py` is the example. Up to 256 different tiles, each in colours 1-15 or in 17-31. Its
  bank and address go to `sfv_arm` in place of the font's, its 32 colours to `colour.make(..., reserved=)`. The line of
  text is not there.
- **In play** two rows of 32 cells are live: the picture's last (row 0; its cells 2-29 lie over the picture, so keep
  them clear or small) and the bar (row 1). Write map words into `ES_SFV_TEXT`, 64 bytes a row, then
  `ES_SFV_TEXTON` = 1, and leave the words alone until it is 0 again.
- **A frame that changes colour** (a hit, an alarm) needs nothing sent: words 0-31 of the palette a picture comes with
  are the frame's. Keep one palette for each step, equal but for those words, and name it in the list's PALETTE.
- **Say what the picture shows.** A list is on screen two or three pictures after it was built, and the one that is up
  is number `ES_SFV_SHOWN` - 1. Keep the last four pictures' values, as `note_seen` in `game/warden/scenes/fly.asm`.

*Health, ammunition, a key and a weapon in the bar.* On the PC, `Frame.cell()` takes an 8 x 8 tile and returns its map
word; make one for each state and write the tables into the game's include
(`slot`, `lamp`, `letter` and `inset` draw such tiles in `gen_warden_frame.py`):

```python
w = {"BEAD": [f.cell(lamp(c)) for c in (UNLIT, TEAL, RED)],         # health: a cell a point
     "DIGIT": [f.cell(letter(str(d), TEXT)) for d in range(10)],    # ammunition: a cell a digit
     "KEY": [f.cell(slot()), f.cell(inset(KEY, AMBER))],            # a key: there or not
     "WEAPON": [f.cell(t) for gun in guns for t in halves(gun)]}    # a weapon: 16 x 8, two cells
```

On the 65816 every part is an index into its table, stored at its column:

```asm
    lda f:my_weapon                 ; 0, 1, 2 ...
    asl a
    asl a                           ; two cells of two bytes
    tax
    lda f:cell_weapon, x
    sta f:ES_SFV_TEXT_LONG + 64 + 20 * 2        ; row 1, column 20
    lda f:cell_weapon + 2, x
    sta f:ES_SFV_TEXT_LONG + 64 + 21 * 2
```

`put_digit` in `fly.asm` writes a number. 28 columns lie between the corners. Five of health, two for a weapon, three
for its ammunition, one a key, a sign in front of each and an iron cell between the parts leave room for a word of
eight. Warden's bar holds a shield, five lamps, the word, eight lamps and the hits.

*How it is sent, and what a game must leave alone.* `sffx_view` uploads in three windows a display frame. Here one
interrupt runs the transfers back to back through all the black, VBlank included, and what the seams took is the bar.
Tiles go on one DMA channel, the palette and the live rows on a second; the allocator gives them out and neither is 5.
For the game that means:

- **The NMI runs between two transfers.** What `warden` does there takes about a line, `scene_mgr`'s work included. Send
  nothing in your hook; count, and return.
- **Nothing may hold the interrupt up** for more than a line: no `sei`, no DMA of your own in play.
- **Interrupts set D themselves.** Your IRQ entry in front of `sfv_irq` may not use a `z:` address before it has set
  D to 0: the sound driver's loader runs in the main loop with D = $2100, and there an `inc z:` can hit the sound
  processor's ports. `hall_irq` in `game/warden/main.asm` shows it.
- A chain that ends late costs that frame the picture's first lines: they stay black. It is counted (`SFV_D_LATE`).
  The picture itself is whole, because the screen is blank until the last write.

*For the result page*, because a console can tell you what an emulator cannot. In `ES_SFV_DIAG`, at worst since
`sfv_start`: `SFV_D_END + 0`, the line on which the chain went on behind the NMI, below 233; `SFV_D_END + 4`, the line
on which the last write was over, below 36 (0 on a PAL console, where it is over in VBlank). At scene exit, before
`sfv_disarm`, `jsr sfv_verify` reads the last picture back out of VRAM and CGRAM and returns in A how many of its
16,384 words are not what the chip drew. `warden` shows all of them.

Measured with `warden` in the emulator, the worst of each run; no console has run it yet:

| | the NMI's line, below 233 | the last line, below 36 | |
|---|---|---|---|
| 7,500 pictures: random places, random hand play, all buttons at once | 227 | 30 | none late |
| 495 pictures with a sound driver, a song and an effect every 16 frames | 227 | 29 | none late, all equal |
| the interrupt, or the NMI, held up by 0 to 3.4 lines | 230 | 33 | none late |
| the NMI by 0 to 6.7 lines | 234 | 37 | one in five late, all whole |
| both by 0 to 6.7 lines | 241 | 44 | most late, all whole, still 30 a second |

And with an emulator made slower on purpose: every interrupt entered a line later and every transfer started a line
later, or every transfer 4 % slower, ends on line 34 at worst. Every transfer 8 % slower ends on line 37: late, and whole.

So five lines of delay fit in all. A copy of all sprites in the hook (544 bytes, 3.5 lines) leaves one or two. On a PAL
console there are 50 lines more, and 25 pictures a second (498 checked, all equal). The 65816 has about 128 lines of a
display frame to itself in `warden` after the game's step, eight more than with `sffx_view`'s windows as they were.

**What it cost**: `ES_SFV_DIAG` holds the last and the dearest picture (`SFV_D_CLOCKS`, `SFV_D_WORST`;
`sffx_hundredths` turns either into hundredths of a millisecond), pictures shown in the last second,
late windows, short transfers, slow pictures, the chip's last error.

**Latency**, from the tick that reads the pad to the first display frame of the picture: 5 display frames, or 6
if the first pictures were slow; always 5 with `SFV_EARLY_GO = 1` and always 4 with 2.

## 5. The world, on the PC

`tools/gen_sffx_room.py` is the short example, `tools/gen_sffx_hall.py` the long one, about 400 lines with
its textures.

```python
texels, colormap, palette = colour.make(textures, shade)   # RGB in, 255 texel values out
img = dl.Image()                                           # chip data from offset $080000
wall_tex = img.add(texels["wall"].tobytes())
m = dl.Mesh()
m.quad(corner, u, v, (128, 128), WALL, light, cells=(2, 2))
wall = img.add_list(m.culled(img))                         # -> what SFFX_CALL wants
```

- World space has y up. A quad's front is where u x v points; a polygon's corners run clockwise seen
  from its front.
- `shade(rgb, light)` is the look of the game: what a colour becomes in the dark and in full light.
  Palette words 0 to 2 are taken (black, the text line's ink and paper).
- Split big surfaces near the camera (`cells`) for baked light, not for texture: perspective is exact.
- The image's equates go into a generated `.inc`; `.incbin` the data in segment `CHIP` and assert it lies
  at `SF_SFFX_DATA_LONG`.

**A world larger than `sffx_room`.** Its place is a 16-bit number with 8 fraction bits, so it ends 127
units from the middle. Meshes reach 32,767 units, and a camera's position has 32 bits (24.8): give each
coordinate a second word, as `sffx_hall` does with `zl` and `zh` (`fly_step`), and test for walls in whole
units. Do not draw all of it: one list a room or a bay, each behind its CULL (`Mesh.culled`), and the 65816
CALLs only what can be seen from where the player stands. `sffx_hall` chooses by distance,
`game/ironworks_tour` draws the room one is in and its neighbours. For a game on foot do not write any of
this yourself: `fpw_world`, `fpw_body` and `fpw_ray` are the walls, the walking and the line of sight, and
`tools/sffx/fpw.py` works out what can be seen from where (section 9).

`dl.view_matrix`, `dl.yaw_matrix` and `dl.List` are the 65816 builder again in the same integers. A test
can fly the game, read its lists out of cart RAM and compare every byte.

## 6. Running and testing it

One process binds one emulator core. Both harness interfaces refuse a chip cart on a core without the
chip, naming what to do; without that check the game would only show its refusal screen.

    make sffx-core   builds the core with the chip, or says that it is there
    SF_SFFX_CORE     another core to use instead (vendor/sffx_core.py)

`tests/sffx_need.py` gives a test that core and the reference model, and skips the test, with the
command to run, when nobody has built it. `make gates` builds it first and lets nothing skip.

The core has to know revision 2 of the chip's contract; an older one is refused. `SFX_LOG=FILE` makes it
append a line a job: clocks, triangles, the busiest scanline, `error`, `busy_writes`. Delete the file
first, and assert that `error` and `busy_writes` are 0 in every line. `early_writes` must be 0 too: a wait
after ABORT or an error that was cut short gets a line of its own. `SFX_SLOTS=none` gives the chip no
memory, so that a job ends with error 6: the way to see your game's answer to a broken chip.

Start a child process with `sffx_core.child_env()` as its environment, as `tests/test_sffx_room.py` does
with `tests/sffx_probe.py`. Worth asserting in any game: the game played through from outside, by a pilot in
Python; VRAM and CGRAM against the reference model for a few pictures; no late window and no slow picture
over a long flight; the refusal screen on a cart without the chip. `build/sffx_hall_late.sfc` is the demo with
planted late windows: it proves the guards, and is not for playing. Nor are `sffx_hall_wait.sfc` and
`sffx_hall_nowait.sfc`: the first writes cart RAM in the next instruction after each wait, the second
does so with the wait taken out, which the emulator has to report.

`SFX_TEST_NEVER_ENDS=N` makes every job from number N on set BUSY and never finish, for a game's own bound on
waiting. `early_go` in the log counts GOs written inside the wait of section 1: 0 as well.

**Pictures and clips: take the screen, never video memory.** The emulator's harness stops at line 224, the picture's
lower edge, and there the next picture's upload has already begun. In the second of the two display frames a picture is
up, the first 92 of the tiles both buffers share are the next one's: a picture put together from video memory then
has a band of the next picture in lines 72 to 103. It looks exactly like a torn upload, and it never was on the screen.
`tools/sffx/screen.py` gives the display frame just run, and `tools/warden_film.py` makes a clip with it. A test that needs
video memory reads it at the first stop after `ES_SFV_SHOWN` has gone up, as `tests/sffx_probe.py` does, and only there.

## 7. What is open

- On hardware: two ROMs have run, on one console and one cart (above); today's display code has not. Its power draw has not been
  measured, and no PAL console has run anything.
- Whether the console leaves the chip memory accesses during DMA (the table in section 3).
- PAL runs by construction (25 pictures a second) and has not been measured.
- Only the 224 x 144 mode has presentation code. The chip's 60-a-second modes and its Mode 7 tables
  have none yet.
- **A game for this chip cannot save yet.** With the battery type $F5 the cartridge's firmware takes all 128 KB of
  cart RAM for the save, the frame stores included, and so it writes the card all through play. Until the save
  can be limited to the first 32 KB, carts are $F4 and the allocator refuses `battery = true`
  (`save_works` in `allocator/substrate.toml`).
- MSU-1 sound has not been played while pictures render. The console's own sound has, in `ironworks`;
  how it sounded on the console was not written down.

## 8. The first run on a console: `sffx_first`

`make sffx_first` builds the ROM for the chip's first run on real hardware. One launch, no buttons,
about 31 seconds, eight stages; the first one that fails ends the run (one exception below), and the screen that stays up
says PLAYED OK or PROBLEM and which stage. Nothing is saved, so that screen is the record. After PLAYED OK
START opens the hall for free flight. It ran on a console on 2026-12-24 (top of this page).

| stage | what it does | time |
|---|---|---|
| 1 ROM SUM | reads the whole image through `$00-$1F` and compares it with a sum stamped at build; the chip has not been touched | 2.2 s |
| 2 CART RAM | fills all 128 KB with a pattern in which every word is different, reads it back; then its complement | 2.0 s |
| 3 CHIP | identity, interface version, not busy, PROBE, four products of its multiplier | 0.1 s |
| 4 FIRST JOB | the smallest job there is: four lines of Mode 7 tables. Every byte, and the pattern round them | 0.1 s |
| 5 FIRST PICTURE | one picture, not shown; the sum of its frame store | 0.2 s |
| 6 PICTURES | 600 pictures on a fixed path, shown; six of them, three from each frame store: the store's sum, then VRAM and CGRAM against the store | 23 s |
| 7 ABORT | a picture stopped after 10 ms (after 5, then 2, if it was done by then), the next one's sum | 1.0 s |
| 8 AFTER | the ROM's sum again, and all 128 KB of cart RAM: stage 2's pattern in the 60 KB nobody writes to, stage 4's output, the last list, both frame stores | 2.4 s |

- The values come from the chip's reference model: `tools/gen_sffx_first.py expect` writes
  `game/sffx_first/expect.json`, which is committed with a hash of what it depends on. A build that would
  draw other pictures stops.
- **The sum**: A = A rotated left + the next word; every 32 bytes a second word adds A. Any one wrong word
  changes the first, words that changed places the second.
- **Late pictures** are counted, not judged, up to 60 of 600. The slowest memory the emulator can model
  (one access a bus cycle, none during DMA) makes 46 late and its default none, so more than 60 means the
  chip gets less memory than any case we know. A late picture is still a right picture, so too many do not
  end the run: stages 7 and 8 follow, and the verdict comes at the end.
- **The stops.** At the six checked pictures the flight stands still for 0.4 s: the frame store takes three
  display frames to add up, longer than it lives while pictures flow, and the read-back brings 4 KB of
  VRAM a VBlank. That comparison covers every byte of the six pictures as it lies in video memory, in both
  VRAM buffers, and their colours. It does not cover the 594 others, the registers that choose what is
  shown, or anything in time: a tear at the swap, a flicker. The ROM's README asks for eyes and a camera.
- **Waits.** Every wait for the chip or for a picture has a limit. The two without one in code wait for the
  console itself: its VBlank, and the end of its automatic pad read. The table below lists them all.
- **The bus never stands still.** The cart's ROM memory must not stay selected for more than 8 microseconds
  without a break, and gets one when address bit 1 changes. So this ROM has no DMA from a fixed address and
  no wait loop of two or three bytes; two tests scan the image for them. The one exception is the WAI that
  waits for VBlank, up to a display frame.
- A chip that finishes before all three aborts is not at fault: stage 7 reads NOT TESTED, under PLAYED OK.
- Stage 2 writes cart RAM directly: no job has been started since power-on or RESET, and nothing has been
  written to the chip. Stage 7 begins by putting the pattern into the list area the same way, the chip being
  idle. No other code besides `sffx` writes there.
- There is one build and no test hook. `tests/test_sffx_first.py` makes a fault in every stage from outside:
  a changed ROM byte, a stuck cart RAM bit, a dead address line, another core, the emulator's switches.

Every wait in the ROM:

| wait | where | limit |
|---|---|---|
| WAI for VBlank | `sm_frame_sync` | one display frame, 16.6 ms; none in code, the console's interrupt ends it |
| automatic pad read | `input_read`, polls `$4212` bit 0 | about three lines; none in code, the console ends it |
| a chip job, stages 4, 5 and 7 | `run_job`, one poll a frame | 8 display frames, then ABORT and THE CHIP DID NOT ANSWER |
| a chip job, stage 6 and the free flight | `sffx_view` | 8 display frames, then the same |
| no new picture, stage 6 and the free flight | `watch` | 60 display frames, then PICTURE nnn WAS NOT SHOWN, or LAST FLIGHT: STOOD STILL |
| a piece of a read-back | `read_back` | 60 display frames, then PICTURE nnn CANNOT BE READ |
| before the abort, stage 7 | `stage_abort`, reads `$4212` each pass | 10, 5 and 2 ms, once each at most |
| after an ABORT or a chip error | `sffx_wait`, straight-line code | 172 master clocks, 8 microseconds |
| boot settle; each fade | main loop, a WAI a frame | about 20 display frames; about 15 |
| the result screen | main loop, a WAI a frame | none, on purpose: it stays until power-off |

## 9. A game on foot

`game/ironworks` is the example: a first-person shooter with machines that hunt the player, doors, a key, a
boss and sound. Three features of it are the kit's, for any game of the kind:

| feature | what |
|---|---|
| `fpw_world` | what is at a place: floor, ceiling, slime, a ramp, a door; up to 16 doors that rise |
| `fpw_body` | a body in it: slides along walls, climbs kerbs and ramps, falls, lands |
| `fpw_ray` | a straight line through it: does a shot or a look get there |

**A level is two grids.** `tools/sffx/fpw.py` turns rectangles into 256 x 256 cells of 8 units, a byte each. The `ray` grid says what
stands in a cell. The `walk` grid says it for the middle of a body, with the walls already grown by its radius, so a body
is a point and a step on foot is two lookups. A byte is a class: a row with floor, ceiling, flags and door. Places are
u16, units x 32: the high byte of a coordinate is its cell.

**What can be seen is worked out on the PC, square by square.** This is what makes rooms affordable: the chip draws at most
128 triangles across one line, and every wall behind a wall counts. `World.view` looks along the grid from everywhere
in a square of 64 units and says which cells are seen, and through which doors. The generator makes a display list for
each square and set of open doors; the 65816 looks one up and CALLs it. In `ironworks`, with every door
open: 128 triangles and holes when whole rooms were drawn, 68 on the busiest line this way, and the dearest picture 16.5 ms
instead of 22. A test counts pixels nothing was drawn on (texel 0) at 300 random places: none.

**What the 65816 has left** beside the upload is about 145 lines of each display frame. What kept a crowd inside it: machines think in
every other step and go on in between; those nobody sees wait; one short list of who matters now, made once a step;
matrices for doors and turning things in ROM; the high word of the chip's multiplier instead of a shifted product.

**A step may take longer than a display frame.** `scene_mgr` skips its NMI hook in a frame the main loop has not finished, and the
pictures wait for that hook. `game/ironworks/main.asm` says in every band interrupt that the frame is ready, and waits for the next
display frame by its count.
