# Nightwheel — one enormous machine, turning live

> Status: STAGE 1, a running prototype (`game/nightwheel`, `make nightwheel`,
> `tests/test_nightwheel.py`). Stage 2 is §7. Built on the SA-1 board
> ([`sa1.md`](sa1.md)). Not yet run on a console (§6).

A great wheel comes forward out of the dark until it fills the screen, docks on
its bearing, takes up a pinion and runs, throwing sparks. The wheel and the
pinion are not stored frames: the SA-1 turns and scales their textures, every
picture, at whatever angle and size the show asks for.

## 1. The machine, and its 90 seconds

**What it is.** The engine under a hill that hauls the moon up every night. One
keeper tends it; he comes to work on a bicycle.

| s | what happens | what is live |
|---|---|---|
| 0-6 | **Asleep.** Lamps out. The keeper leans on a crank. Something turns, far down a bore | wheel, 0.36 size |
| 6-10 | **Wakes.** The lamps come up; steam | wheel |
| 10-20 | **Unfolds.** The wheel comes down the bore to the front, still turning, and docks: the picture jumps, steam bursts from the deck. Stillness | wheel, 0.36 to 1.0 |
| 20-35 | **Works.** The pinion bites; the wheel gathers speed; sparks fountain from the teeth and bounce on the deck | wheel + pinion |
| 35-65 | **Shows its scale.** The view climbs the chains to the open roof. The moon comes up behind the gantry, growing, slowly turning, until the keeper is a speck against it | the moon, 0.2 to 1.0 |
| 65-80 | **Holds.** The brake: a shower of sparks. The moon hangs in the roof and lights everything blue | moon, wheel |
| 80-90 | **Settles.** The view goes down; the lamps die; the wheel rolls back into the bore | wheel |

Stage 1 runs rows 1-4, the brake and the way back, as one 29-second loop, on its
own shorter clock.

**Why it reads as heavy.** Big things are slow (a turn takes 5.7 s; speed is
gained over 6 s) and small things are fast (sparks live half a second). A man
20 lines tall and his bicycle stand before a wheel 192 lines tall. The deck
hides the wheel's lowest part, so it goes on below the floor.

**The player.** It plays by itself. Touch the pad and the machine is yours: up
and down bring the wheel forward and send it back, left and right drive it
either way, A opens the valve (the brake, with steam). Six seconds after the
last touch the show carries on.

**Names.** *Moonhaul*, *Nightwheel*, *The Keeper's Engine*. (`nightwheel` is the
working name of the rail.)

## 2. What is on the screen

Mode 1; 200 lines of picture between two 12-line black bands.

| layer | what |
|---|---|
| BG1 | the wheel: 384 live 4bpp tiles, double-buffered, each buffer with its own tilemap |
| BG2 | the body: 768 tiles, drawn once. Tiles that stand before the wheel have the priority bit |
| OBJ | the live pinion (64 tiles, double-buffered); sparks, steam, the keeper, the bicycle |
| colour math | an amount per line taken from BG1 alone |

**The light stands still while the wheel turns.** The texture is drawn under
light that is the same from every side. The lamp's side is added on the screen:
each 8x8 cell takes one of three palettes (lit, half, shade) by where it is, and
an HDMA table takes more light away further down. A stored, pre-lit frame cannot
do this at any angle; a texture with its light baked in would carry its
highlight round.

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
place in BW-RAM. That is 14 cycles for two pixels, with no arithmetic per
pixel. Only tiles the circle covers are drawn (a table of half-widths per
radius), packed one after another.

**The delivery** (`engine/features/nw_scr`). 14,336 B a picture, over two
display frames, by character conversion, in three forced-blank windows a frame:

| window | carries | bytes |
|---|---|---|
| bottom band, IRQ at line 213 | OAM, one row of 32 wheel tiles | 544 + 1,024 |
| VBlank | five rows of wheel | 5,120 |
| top band, IRQ at line 1 | a row of pinion; or, while the wheel changes size, half its tilemap and a palette step | 1,024 / 1,152 |

The flip (BG1's tilemap, the pinion's sprite names) is in the second top band,
so no line ever shows two pictures.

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
