# NIGHTWHEEL

**Somebody has to haul the moon up.**

![NIGHTWHEEL: a great wheel docks and turns](../img/gif_nightwheel.gif)

Under the hill there's an engine, and one keeper who looks after it. Every night he cycles to
work, wakes the great wheel and pulls the moon into the sky. Then he cycles home.

It runs by itself. Touch the pad and it's your shift:

| Button | |
|---|---|
| Left / Right | Drive the wheel. Up on the roof, that moves the moon |
| Up | Bring the wheel forward, then climb to the roof |
| Down | Come back down, and put the wheel to bed |
| A | Open the valve. Mind the steam |

Let go for six seconds and the keeper takes over again.

    make nightwheel
    python3 tools/play.py build/nightwheel.sfc

The rest of this page is for people who want to know how the machine works.

---


> Status: STAGE 2, **confirmed on a console, and watched there** (2026-12-24, an NTSC SNES with an FXPak
> Pro, read back over the cart's USB link: §6, §10). `game/nightwheel`, `make nightwheel`,
> `tests/test_nightwheel.py`, `tests/test_nightwheel_pal.py`. Built on the SA-1 board
> ([`sa1.md`](sa1.md)).

A great wheel comes forward out of the dark until it fills the screen, docks on
its bearing, takes up a pinion and runs. A chain runs up the tower; the view
follows the keeper's lift to the open roof, and the moon is hauled up into it.
The wheel, the pinion and the moon are not stored frames: the SA-1 turns and
scales their textures, every picture, at whatever angle and size the show asks.

## 1. The machine, and its 90 seconds

**What it is.** The engine under a hill that hauls the moon up every night. One
keeper tends it; he comes to work on a bicycle.

| s | what happens | what is live |
|---|---|---|
| 0-7 | **Asleep.** The title. Something turns, far down a bore; the lamps come up; the keeper cranks | wheel, 0.36 size |
| 7-14 | **Unfolds.** The wheel comes down the bore and docks: the picture jumps, steam bursts from the deck. Stillness | wheel, 0.36 to 1.0 |
| 14-23 | **Works.** The pinion bites, the chain runs, sparks fountain and bounce on the deck | wheel + pinion |
| 23-31 | **The climb.** Up the tower with the keeper on his lift, 464 lines | wheel, sinking away |
| 31-55 | **The moon** comes up behind the gantry, growing and turning; the stars drown in its light, and the iron takes it on | moon, up to 136 lines across |
| 55-61 | **It hangs.** The chain stops; he looks at it | moon |
| 61-75 | **Down again**, and the wheel rolls back into its bore | wheel |
| 75-82 | **He rides home.** Lamps down; he walks to his bicycle, rings the bell and goes | wheel |
| 82-87 | **The ending**, in two lines of words: THE MOON IS UP, GOOD NIGHT | - |

**Why it reads as heavy.** Big things are slow (a turn takes 5.7 s; speed is
gained over 6 s) and small things are fast (sparks live half a second). A man
20 lines tall and his bicycle stand before a wheel 192 lines tall. The deck
hides the wheel's lowest part, so it goes on below the floor.

**The player.** It plays by itself. Touch the pad and the machine is yours. Left and
right drive the wheel either way: in the hall it throws sparks, under the roof it
hauls the moon up or lets it down. Up brings the wheel forward and, once it is
docked, climbs to the roof; down comes back, and then sends the wheel into its
bore. A opens the valve (the brake, with steam). Six seconds after the last touch
the show carries on from where things stand.

## 2. What is on the screen

Mode 1; 200 lines of picture between two 12-line black bands.

| layer | what |
|---|---|
| BG1 | the live part: up to 346 tiles, double-buffered, each buffer with its own tilemap |
| BG2 | the tower, 256 x 664, of which the camera shows 200 lines. Tiles that stand before the live part have the priority bit |
| OBJ | the live pinion (44 tiles, double-buffered); sparks, steam, stars, the keeper, his bicycle, the words |
| colour math | an amount per line taken from the wheel (its light) or, under the roof, from the sky (the night) |

**The tower.** BG1 and BG2 share one 48 KB tile space: two live sets of 352, then 26
blocks of 32 tiles. A tower row keeps its tiles in block *row mod 26* and its map
words in map row *row mod 32*, so the row coming in always takes the place of one
that has just gone out of sight. One row (1,024 B and 64 B of map) comes in per 8
lines of climb, in a top band the live part does not need; if there is none, the
camera waits a frame. Halfway up only wall shows, drawn in two palettes both scenes
share: there the live part, the other palettes and the light change over.

**The light stands still while the wheel turns.** The texture is drawn under light
that is the same from every side. An HDMA table then takes more light from the
wheel further down the screen, and three palettes chosen by screen cell add a
slight warm-to-cool step from left to right, kept so small that no cell's edge
shows. The moon has one palette: a shadowed side by cells was tried, and its edge
was a staircase.

**Edges.** The textures' edges fall off into the dark behind them within the art, and
their wear is smoothed (`vendor/art/nightwheel/src/soft.py`). On a sharp scaler this
did far more than exact arithmetic would: measured against a 36-sample ideal, the
rounding error costs 22.2 against 19.8 for a perfectly placed nearest texel.

**Round on a television.** The console's pixels are 8:7 wide. The parts are
scaled by 7/8 across, so they are round on the screen, not on a square-pixel
screenshot. The rotation takes the two scales separately, so this is free.

## 3. How a picture is made

**The generated line** (`engine/features/nw_kern`). Along a line of a turned
picture the texture is read in the same pattern on every line; only the starting
texel moves. So once per picture the SA-1 writes that pattern into I-RAM as
straight-line code, for each pair of pixels

    lda f:TEX_LOW  + offset, x      ; the left texel, low nibble
    ora f:TEX_HIGH + offset, x      ; the right one, high nibble
    pha                             ; two pixels into BW-RAM

and runs it once per line, with X the line's texel and the stack pointer its
place in BW-RAM: 14 cycles for two pixels, with no arithmetic per pixel. At full
size 93 % of the pairs are neighbours in the texture (75 % at the worst angle), so
the ROM holds the wheel's sheet eight more times, each texel with one neighbour in
its high nibble: for those pairs one read does it, 9 cycles. Only tiles the circle
covers are drawn, and none that the bearing post hides.

**The delivery** (`engine/features/nw_scr`), by character conversion, over two
display frames, in three forced-blank windows a frame:

| window | first frame | second frame |
|---|---|---|
| bottom band, IRQ at line 213 | a row of 32 live tiles; sprites; the chain | the pinion's second row; sprites; the chain; a tower row's map words |
| VBlank | five rows | five rows |
| top band, IRQ at line 0 | the pinion's first row, or half the tilemap while the part changes size | the flip; a tower row, or a palette step, or a picture of the keeper |

**Late, never wrong** (in the emulator; §10). Each window says whether it carried its share whole (the
DMA's byte counter at zero, VBlank not over). The top band moves on only if both
others did and it started in time; otherwise the same half is sent again, into
tiles nobody sees. A picture the SA-1 has not finished is not sent at all. So a
slow chip or a late interrupt costs frames, not picture, as long as it is not late
every time (§4). `nightwheel_strain.sfc`
is a build with a chip up to twice too slow, late bands and missing VBlanks; the
test holds every frame of it to one whole picture. One flaw is known and allowed there: a top
band that comes late while the climb waits for a tower row holds the camera back
with the sprites already moved, so the pinion stands a line off the tower for one frame.

## 4. Numbers

Measured in Mesen2 (NTSC), in emulated time, with the S-CPU delivering and
playing the show as it always does.

**The show.** The docked wheel with its pinion is the most work a picture can be:
a picture takes 365 of the 524 scanlines it may, from asking to having it: 30 % spare
(it was 7 % in stage 1). Over a whole round, 5,222 frames, no picture came late. The
VBlank window ends on line 259 of 261 at the latest, the top band's on line 11 of 12.

**How close is 260 of 261?** (the console's figure). What varies is the wait for each
conversion's first tile. Lengthened on purpose in the emulator: with 10 polls at every
conversion all still fits; from 12 on the climb's fullest frames do not, and from 17 on no
picture gets through. The console needed 2, and in the simulation of the core (§10) a tile
never took longer than about two polls. So 260 is a safe figure there. **But it does not fail
softly.** A half that did not fit is sent again under the same conditions; if the lateness
is constant it never arrives, and the show stands still while its music plays. LATE does not
count such a picture, because it counts when a picture appears; AGAIN does.

The two tables below are stage 1's, from a build that drew without waiting
(`NW_BENCH`), before the neighbour sheets, with nothing skipped behind the post and
the pinion's whole box drawn. They are the plain cost of a live part.

**What the SA-1 can draw**

| wheel across | tiles | frames a picture | |
|---|---|---|---|
| 112 | 164 | 0.83 | 60 fps |
| 128 | 200 | 0.95 | 60 fps |
| 152 | 272 | 1.17 | 30 fps |
| **192** | 384 | 1.52 | 30 fps |
| **192, and the 64-line pinion** | 448 | **1.85** | **30 fps, 7 % spare** |

About 11 to 14 cycles a pixel, everything included: 25,000 to 29,000 pixels
turned and scaled in 1/30 s. Without the S-CPU working beside it the earlier
probe drew 484 tiles in 1.62 frames.

**What can reach VRAM.** Character-conversion DMA moves 163 B a line (7,168 B
in 44 lines). VBlank alone carries about 5 KB a frame beside the frame's other
work; the two 12-line bands add about 3 KB. So:

| rate | wheel tiles, at most | limit | VRAM for two buffers |
|---|---|---|---|
| 60 fps | about 200 (128 across) | SA-1 and delivery together | 13 KB |
| 30 fps | about 450 (200 across, or 192 and a pinion) | delivery, then the SA-1 | 28 KB |
| 20 fps | about 670 (a full 256x168) | delivery; VRAM next | 42 KB: the body would have to shrink |

The 60 and 20 fps rows of this second table are worked out from the measured
rates; the 60 fps drawing times above are measured, a 60 fps show was not built.

**Is the picture right?** Every second frame of a whole filmed round and the start of
the next (2,700 screenshots) was compared pixel by pixel with an independent
floating-point drawing of the tower, the turned parts and the light: 115 million
pixels, 17 million of them the live part's. The 29 frames of the two fades to and from
black do not match, because the drawing has no fade in it; in the other 2,671 no pixel
is wrong. Not compared: the chain, and a margin around every small sprite and letter.
About 81 % of the live pixels have the exact texel's colour.
"Right" allows the texel beside the exact one, because the ROM rounds a pixel's
place twice.

## 5. Which part suits which method

| method | good for | why not for the wheel |
|---|---|---|
| **live part (SA-1)** | up to about 190 lines across at 30 fps, several with their own centres, in front of and behind a full 16-colour picture | - |
| Mode 7 | one plane, any size, 60 fps, free | it is the only background: the body would have to be sprites. 256 tiles is 128x128 pixels of art |
| BG layers | the body, the roof | do not turn |
| stored sprites | the keeper, steam, sparks | the wheel at 64 angles alone is 768 KB, at one size |
| palettes, HDMA | lamps, the light on the wheel, depth | - |

Considered and not used: a Mode 7 body (too little art for a screen-filling
machine); mirror symmetry (halves the drawing, not the delivery, and it would stop
the red spoke from telling the truth); a shadowed side for the moon.

## 6. On a console

**Confirmed on 2026-12-24.** `nightwheel_show_usb.sfc` played one hands-off round on an
NTSC SNES with an FXPak Pro, compared its own live tiles with their bitmap, and saved the
result; the save was fetched over USB and read by `tools/nightwheel_decode.py`.

| | console | emulator | with the board's rule |
|---|---|---|---|
| pictures late | 0 of 2,431 | 0 of 2,428 | 0 of 2,428 |
| wrong tiles, 12 places | 0; pinion 0 of 64 | 0 | 0 |
| most lines a picture took, of 524 | 327 | 365 | 401 |
| halves sent again | 0 | 0 | 0 |
| most polls for a first tile | 2 | 0 | 0 |
| last line of the VBlank and top windows | 260, 11 | 259, 11 | 259, 11 |

The pixels of all twelve pictures (wheel, pinion, moon, both buffers) have the sums of the
same pictures drawn in the emulator. So these are no longer open:

- character conversion in the forced-blank bands, 32 tiles wide, three a frame, while the
  SA-1 draws, and its ready flag with SIE bit 5 off
- the SA-1 pushing pixels through the stack into its `$6000` window, running code it wrote
  into I-RAM, and reading ROM through the banks from `$C0` up
- the scanline IRQ on line 0; the NMI held off during the bottom band's work; the S-CPU
  watching the SA-1's message register from WRAM
- a 2 MB SA-1 image; the audio driver on an SA-1 cart (the music was heard on 2026-12-22)

**What ran.** The show as it was before its last change (md5 83753a35), plus the counting and saving.
Today's ROM (b0244342) differs from it only on a PAL console: the clock of the check for a stopped chip,
and the rate of three sounds. On NTSC the two draw the same pictures over 5,500 frames.

**Watched.** The repaired show was watched on a television from that console: the picture is right.

**Still open.** Any PAL console. Any other cartridge, and the original chip. The figures
come from one round on one console. General-purpose DMA uses channels 0-3 and 7, never 5.

## 7. Sound and time

`assets/audio/nightwheel`: seven instruments made from numbers
(`tools/gen_nightwheel_samples.py`), one song and ten sounds, for the engine's audio
driver. The song is one round long: 22 bars of four seconds, D minor while iron is
moving, D major from the moment the moon shows. It starts over with each round. The
sounds follow the machine, not the song: every other tooth, iron on every ninth, a
link of chain once the wheel is out of sight, the brake while it bites, the dock, the
lift, steam, a bicycle bell. To export again, build the driver's compiler as
`assets/audio/README.md` says and point it at `nightwheel.terrificaudio`.

On a PAL console the show takes a sixth step in every five frames, so it keeps its
time and stays with the music: over a whole round every step comes within 0.2 s of NTSC's.
Whatever is counted by the step (the script, the wheel's teeth) must not be compared with
what is counted by the frame. Until 2026-12-24 the check for a stopped SA-1 did, and told a
PAL player THE SECOND CHIP STOPPED from about 18 s on; the ticking ran a sixth slower than
the wheel for the same reason.

## 8. The figures behind Select

Hold Select while the ending's words are up:

    LATE 0 OF 2000      pictures that took more than two frames, this round
    USED 365 OF 524     the most scanlines from asking the SA-1 for a picture to
                        having it, of the two frames it may take
    AGAIN 0   WAIT 0    half pictures sent again; the longest wait for a
                        conversion's first tile, plus those that never came
    ENDS 258 AND 11     the last line the VBlank and top-band transfers ended on

If the SA-1 gives no picture for three seconds, the screen says so in words.

## 9. Not done

A third live part (a connecting rod or governor).

## 10. What the first console run showed, and why

**The fault.** A conversion's source address has three bytes. `sa1_cc1_open` wrote the
third as 0. The emulator takes the address as an offset into BW-RAM either way. The
cartridge's core (sd2snes+ 3.0.1, `sa1.v`) uses it whole only if it names bank `$40`;
for bank 0 it keeps 13 bits, so **every conversion reads the first 8 KiB of BW-RAM**.
A picture is 13 KB and there are two, so what was sent was:

| asked for | sent | seen |
|---|---|---|
| picture 0, tiles 0-255 | the right ones | whole pictures |
| picture 1, tiles 0-255 | picture 0's, by then the next picture | whole, unless the size changed enough to renumber the tiles: then rows shift to the right and wrap. Every other picture at most |
| tiles 256 up | tiles 0 up | the big wheel's lower rows wrong in every picture |
| the pinion (352 up) | the wheel's tiles 96 up | wrong always |

**How it was established.** The core's own source, simulated with this ROM running on it
(Icarus, `main.v` + `sa1.v`): bank 0 reads 3072 where 11264 was asked for; bank `$40`
gives every tile right. The same rule put into the emulator
(`vendor/mesen_patches/sa1_cart_rule.patch`) breaks the ROM that failed on the same 15
pictures as the 3-second clip of that console run, and its lower rows go wrong at the same picture.

**What it is not.** The conversion keeps up. In the simulation a tile takes 640 clocks
with the SA-1 idle and at most 841 with it drawing, of the 1,024 there are, and no
request is lost. Not in the simulation: the cart's own processor using the same memory.

**The cure.** `sa1_cc1_open` writes `$40`. On the emulator with the
board's rule the whole round is right: every picture of 5,400 frames, once each
(2,696 screenshots), against the independent drawing; only the 20 frames of the closing
fade differ, which the drawing does not have. The ROM that failed shows 108 wrong of
160 there, over the wheel's approach.

**A cost stock emulators do not show.** The core stops the SA-1 while a conversion is
open. With that played too, a picture takes 401 of its 524 lines at the
most: 23 % spare. The console itself needed 327, so it draws faster than either emulator.

**Confirmed.** The check below ran on that console on 2026-12-24, twice, with the
cart's autosave off and on: ways 1 to 3 1,280 wrong tiles from tile 256 on, ways 4 to 6
none. That is the rule above, and the cure.

**The check.** `make nightwheel_diag` builds `nightwheel_diag.sfc`
(`game/nightwheel/diag.asm`): 416 known tiles sent in six ways, 8 times each, read back
from VRAM and counted. Two controls show that it can fail: one loses a tile's place on
purpose, one plays the board's rule.

**The same check without eyes.** `build/nightwheel_check_usb.sfc` (`-D NW_SAVE`,
`game/nightwheel/save.asm`) is for a console driven over the cart's USB link. It declares
a battery (chipset `$35`; the show is `$34`, which the cart does not save), marks the run
as started, and when it is over, 12 s after boot, writes the result twice into the last
bytes of the two picture claims. The firmware writes all 32 KiB to the save file on the
way back to its menu. `tools/nightwheel_decode.py FILE.srm` prints the table and the
verdict. If the SA-1 hangs it says so, after 25 s at the most.

**The show, without eyes.** `build/nightwheel_show_usb.sfc` (`-D NW_SAVE -D NW_SNAP`,
`game/nightwheel/snap.asm`) plays one round, takes no buttons, and is done 91 s after boot.
At twelve places it stops time and compares the live tiles in VRAM with the bitmap they came
from: wheel, gear and moon, both picture buffers. The save then holds the figures of §8, the
wrong tiles, and sums that the same script compares with `tools/nightwheel_known.json`,
the emulator's. On the emulator with the board's rule the old address reads as broken at
eight of the twelve.
