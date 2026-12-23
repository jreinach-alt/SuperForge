# Nightwheel — one enormous machine, turning live

> Status: STAGE 2 (`game/nightwheel`, `make nightwheel`, `tests/test_nightwheel.py`).
> Built on the SA-1 board ([`sa1.md`](sa1.md)). An earlier build, without the
> climb, the moon and the sound, was prepared for a first console run; no result
> is recorded here yet (§6).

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
| 31-55 | **The moon** comes up behind the gantry, growing and turning, and its light spreads over the iron | moon, 0.3 to 1.0 |
| 55-61 | **It hangs.** The chain stops; he looks at it | moon |
| 61-75 | **Down again**, and the wheel rolls back into its bore | wheel |
| 75-82 | **He rides home.** Lamps down; he walks to his bicycle, rings the bell and goes | wheel |
| 82-87 | **The ending**, in two lines of words: the moon is up, and whether every picture came on time | - |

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

**Late, never wrong.** Each window says whether it carried its share whole (the
DMA's byte counter at zero, VBlank not over). The top band moves on only if both
others did and it started in time; otherwise the same half is sent again, into
tiles nobody sees. A picture the SA-1 has not finished is not sent at all. So a
slow chip or a late interrupt costs frames, not picture. `nightwheel_strain.sfc`
is a build with a chip up to twice too slow, late bands and missing VBlanks; the
test holds every frame of it to one whole picture.

## 4. Numbers

Measured in Mesen2 (NTSC), in emulated time, with the S-CPU delivering and
playing the show as it always does. `NW_BENCH` builds the measuring ROM: the
SA-1 draws without waiting and counts.

**What the SA-1 can draw**

| wheel across | tiles | frames a picture | |
|---|---|---|---|
| 112 | 164 | 0.83 | 60 fps |
| 128 | 200 | 0.95 | 60 fps |
| 152 | 272 | 1.17 | 30 fps |
| **192** (this machine) | 384 | 1.52 | 30 fps |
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

**The show, over a whole loop** (1,790 display frames): after the first, every
one of the 891 pictures took exactly two display frames; none was late. The
VBlank window ends on line 258 of 261, the top band's on line 11 of 12.

**Is the picture right?** 1,749 consecutive screenshots of that loop (567
wheel angles, 182 sizes from 0.36 to 1.0, 299 pinion angles) were compared pixel
by pixel with an independent floating-point rotation of the source art: 44.4
million wheel pixels and 2.9 million pinion pixels, none wrong. "Right" allows
the texel beside the exact one, because the ROM rounds twice; 93 % of the pixels
have the exact texel's colour. (The wheel's own check covers the light, the
body in front of it, the scaling and the flip, so a torn frame would fail it.)

## 5. Which part suits which method

| method | good for | why not for the wheel |
|---|---|---|
| **live part (SA-1)** | up to about 190 lines across at 30 fps, several with their own centres, in front of and behind a full 16-colour picture | - |
| Mode 7 | one plane, any size, 60 fps, free | it is the only background: the body would have to be sprites. 256 tiles is 128x128 pixels of art |
| BG layers | the body, the roof | do not turn |
| stored sprites | the keeper, steam, sparks | the wheel at 64 angles alone is 768 KB, at one size |
| palettes, HDMA | lamps, the light on the wheel, depth | - |

Considered and not used: a Mode 7 body (too little art for a screen-filling
machine); parts updated in turn (30 fps holds without it, but it is how stage 2
adds a third part); mirror symmetry (halves the drawing, not the delivery, and
the delivery is the limit; it would also stop the light and the red spoke from
telling the truth).

## 6. What has not run on a console

- character conversion inside the forced-blank bands, and three conversions a
  frame (`sa1_demo` ran one, in VBlank)
- a conversion 32 tiles wide (`sa1_demo`: 16)
- the SA-1 pushing pixels through the stack into its `$6000` BW-RAM window
- code written into I-RAM and run there (`sa1_demo` ran a copied routine)
- the SA-1 reading ROM through banks `$C0` up
- the SA-1 at 93 % load while the S-CPU reads BW-RAM by DMA. If the board makes
  the SA-1 wait longer than the emulator does, a picture takes three frames
  now and then: motion stutters, nothing tears

The bands, their HDMA gate and their IRQs are `msu1_fmv2`'s, which ran on a
console. General-purpose DMA uses channels 0-3 and 7, never 5.

## 7. Stage 2

1. The climb and the moon (§1, 35-80 s): a second scene body, the moon as the
   live part, the chains moving.
2. A connecting rod or governor as a third live part.
3. The timebase (`tick_scale`), so PAL runs at the same speed; sound.
4. A console run, first of all with a readout of dropped pictures.
