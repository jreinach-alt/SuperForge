# alpenglow: "the last mail of the day", a film (SuperFX)

`game/alpenglow` is a film of 2:49 in nine scenes: a small red mail plane carries the evening
post from a busy city to a mountain village. Nobody steers. Start begins it (or half a minute's
patience does) and, at its end, begins it again. (Before 2026-12-23 the same name was a free flight
over a valley of 1,024 px. Its source is not in this repository.)

**State.** All nine scenes are staged, from the title to GOOD NIGHT.

**What is live and what is not.** The film is choreographed, so the camera of every picture, the light, the order in which the
ground goes up and who is on stage are worked out in advance and read from ROM. With that the chip draws the solids live,
corner by corner, and the floor is Mode 7: in every picture but 350. The ground, the sky and the far country are painted in advance
(`ground.py`, `film_pano.py`); what is live about them is that they are streamed, turned, scrolled and coloured picture by picture. **The valley's heart, bars 47.1 to 52.4 (12 s), is a
recording:** its rock and its ground were drawn in advance by `valley.py`, packed, and are played back at 30 pictures a second. The
plane is drawn live in them too, and the painted peaks and sky are placed and coloured live. Drawn live the walls would want a third more time than there is. No text may say otherwise.

## 0. How the film is made

**One table times it**: `game/alpenglow/film.toml`. Keys in bars of the music, eased between: the
plane's course, speed and height, how the camera follows, the hour, the haze, the
lighthouse, layers and effects of the sound. No code knows any of these numbers. `film.py` turns
them into 30.05 pictures a second (two frames of 60.0988 Hz; the song counts seconds). The clock on the console counts VBlanks, on
a 50 Hz one 1.2 of them each; a late picture makes the film leave one out, never run behind its music.

| tool | what it decides |
|---|---|
| `ground.py` | the whole way, painted by arithmetic from the camera's own path; the places things stand on |
| `way.py` | which cell is seen when; 252 tiles and 64 colours at any moment; one packet a picture that brings them |
| `pano_way.py` | which panorama columns and tiles are seen when; they go up in the ground's packets |
| `film_pano.py` | sky and far country, 1,024 px round (committed: `art/alpenglow/film_pano.npz`) |
| `cast.py` | who stands where, traffic, plane, the lighthouse's light |
| `rehearse.py` | the film on paper: any picture, and what it costs the chip |
| `valley.py`, `tape.py` | the recorded valley; where its pictures lie, and how the floor comes back |
| `pool.py` | which mesh is in the chip's RAM when |
| `build.py` | all of it as ROM data |

**The path is the plane's.** `film.py` integrates the plane's speed along its course; the bank is the one that turn needs at
that speed (tan = v w / g, 2.4 px a metre), and it comes first, then the nose, then the path. The camera stands behind on a line that
swings round half a second later, looks round later still, and leans last. (In the first version the path was the camera's
and the plane hung in front of it: its nose was up to 7.4 degrees off its way, its bank up to 25 off its turn. It slid.)

**The horizon sinks and leans.** Sinking is a shift of all tables. Leaning, up to 5.3 degrees, is a shear: a Mode 7 line can
follow a slanted line of the ground (M7A and M7C change, `scene_ref.rows`), and every corner and sprite gets the same
shear (`scene_ref.lean`), so floor and solids agree. Along a line the map goes by even steps, so things far to the side are spread
a little, all alike. The panorama stands in Mode 2, where each 8 px column has a height of its own; for that the sky became 4bpp,
one palette, on BG1, whose scroll is the floor's too and changes by HDMA where the floor begins.

**The land's edge leans with the sky.** A Mode 7 floor begins on one line all across. So it begins up to nine lines higher than its
middle (`land_edge`), a window whose left and right come by HDMA masks it where the horizon has not come down yet, and what shows
in its place is the backdrop, which has the haze's colour. Measured on the ROM's own screen (a line fitted to the strongest change
of colour in every second column): in the turn off the harbour the bands of the sky lean 4.7 to 5.3 degrees, the land's edge 4.6 to 4.8; in the
strongest turn of the start 4.9 to 5.3 and 5.5 to 5.7. The rest is steps: the sky leans in columns of 8 px, the edge in whole lines.

**The sun on the water** is drawn by the chip, behind everything else (`path` in scene.gsu): bars at fixed heights under
the horizon that run through a smooth noise, far ones slowly. The table says where the sun is, how strong the light is and which
bands of eight lines are water, so it crosses from panorama to floor without a seam and comes nearer as the sea opens.

**Cars and lamps** have four sizes of art by their size on the screen; the two smallest are 8 x 8.

**The recorded valley.** `valley.py` flies the film's camera through walls the chip could not draw at that rate, over the
same painted ground, and makes each picture 128 lines of tiles: at most 294 new ones, in 64 colours of its own (where a picture has
more, the tiles that differ least are made alike: about 4 in 100 are touched). `lz.py` packs them to 3.7 KB at
most, 940 KB in all: each may copy from itself and from the picture before it (alone they would be a fifth more). So none may be left out,
and in these 12 s the film's clock waits for a late picture. (A 50 Hz console shows 25 a second,
and so is 2.3 s behind the song when the canyon ends; then its clock runs a tenth faster, for 22 s, and in the village they are together again.) In the ROM's last 31 banks they stand in no order; `ag_tape` knows where. On the console: ROM to WRAM, WRAM to the cart's RAM, the chip unpacks
and makes map and tiles beside the plane it draws (`unpack`, `video`), and a longer blank, under the lower black bar, copies them into
the VRAM where the floor was. Two halves take turns, so a picture is never seen half made. On the cart core too the chip has time
to spare (section 1): done by line 158 of 173 at the latest (before `v_both` 43 of 337 were late in the emulator already). BG1 shows them in Mode 1; the sky behind is
the backdrop and a table of light. Beside the last 24 pictures the floor's own 32 KB return into the places those no longer use
(`Tape.loads`), so the first live picture follows the last recorded one like any other. `film.toml` may not change the camera there
without a new recording: the build stops and says so.

**Into the recording and out of it.** The walls before the canyon are live (`cliff`, eight pieces in turn, left and right, low from the last
ridges on). Those still in view when the recording begins are drawn into it by the chip's own arithmetic; within 1.3 s their flat
faces get what the recorded rock has: ledges, strata, buttresses, the last sun (`grown`). Behind the canyon the walls are
live again, black against what is left of the light, and run into the door: the ridge itself with a hole worn through.

**Black is cheap.** A 16 x 16 cell that is all one colour takes no tiles of its own: the first such cell's unit serves all of them (`pack`,
`p_one`). Under the black walls the ground is painted as black, so they need not be drawn down to their feet. And who
stands behind others, not a dot of him in view, is not on the stage (`plan_hidden`).

**Alpenglow.** The last sun on the far peaks is their palette: `[valley] fire`, new colours every second recorded picture. The line of sun
on the walls is in the recording and climbs off them.

**One view distance**, 480 px from the camera's point. The floor ends in the haze there, solids come out
of it in up to four tones (haze, a shade darker, the shaded faces, all faces) before they have colours and
windows, and nothing on the stage grows, sinks or is cut off. The largest thing that begins that way is a mountain, 75 x 51 px.

**The ground** is a ring of 128 x 128 cells in VRAM. Its worst VBlank is in the test; packets are smaller
where the hour's palettes go up in the same ones. About one cell in twenty shows a likeness of its own tile, most of them in
the woods. The eye stays below height 272 (51 m): from higher up the farthest line is wider than the ring.

**The stage store.** The chip's program, its tables and all meshes share 23 KB of Game Pak RAM.
Behind the program lies a pool: a mesh or a list of cars is there only while it is needed, and comes
in pieces of 128 bytes, one a picture, copied by the 65816 while the chip stands still. The colour ramps (16 a mesh can
name) change hands the same way.

**The light** of the lighthouse is a cone of polygons whose cells are ADDED to what is behind them (OBJ palette 4, colour math
with the sub screen). `cast.py` finds the longest cone each picture can bear, changing by one step at a time; it does
not hide its own tower. For as long as it is lit the haze is the sea's own colour and the floor has no colour math.

**The village** is painted (houses of 24 px with light on the snow round them, lanes, lamps) and 23 of its houses, the church among them, stand. Two kinds of
windows are dark in some steps of the palettes, so the town blinks slowly. The plane rocks its wings, and the church's window
answers in the same rhythm (`answer`); the strip's lamps come on a pair after the other (`home`); one more window lights when the plane
has stopped (`last`), then the farewell, a letter after the other (`good`). The last picture stays until somebody presses Start.

**Traffic** keeps its distances and is drawn, not counted off; a car that would come onto a road or leave it in sight does not
exist, and a few are left out where a line of the screen would have too many sprites (`STAY`).

**Sound.** One song of six layers, written to the picture from the valley on and switched by the timeline: strings, then only wind and
a motor, and at home the first tune again on the piano, half as fast. Nine quiet effects. `make alpenglow-audio`
writes the committed export again; the compiler has to be the pinned one.

**Two sentences** (`card.asm`): the chip does not answer, or stopped; a multitap has to be unplugged. Everything else is told by
the picture.

## 1. `fly_scene`: objects of any size, in true perspective

`gsu_opoly` draws each solid into a small cell and moves it as a flat picture.
`fly_scene` draws ALL objects into one 256 x 192 canvas in Game Pak RAM. Every
corner has its own depth; a polygon may be cut by any edge of the picture. Then
only the 16 x 16 cells that hold something become sprites.

Two GSU jobs a picture:

- **view**: the floor's matrix rows (1,024 headings, any height), which objects
  are in reach, far to near, the small sprites' places;
- **draw**: matrices, corners, faces (one plane test each, lit by the evening's
  own sun), polygons, packing, the OAM list.

`tools/alpenglow/scene_ref.py` is the same arithmetic in Python, and the test
compares tiles, OAM and rows byte for byte.

| Limit | |
|---|---|
| tiles | 72 units of 16 x 16 (9 KB) a picture |
| list | 128 entries; 34 slivers a line, counted by cell row |
| colours | one 15-colour palette for every solid |
| pictures | one every second frame |

**A picture is two frames.** The visible lines are 21-200. From line 201 on the
screen is blanked: the V-timer's IRQ copies up to 7 KB, the NMI sends OAM and
swaps the view's slot (rows, HDMA tables, scroll values), and the tick copies
the last 2 KB inside the upper black bar, lines 1-14, where HDMA is idle.

**One world, one projection.** A thing's turn is its yaw plus the heading, as ONE angle
of 1/1024 turn, so that all pieces of a thing are rounded alike. A face with a corner behind the near plane is cut
(`nears`), not dropped.

**The raised road has no surface.** Only its walls are polygons, the outside of each and
the inside; what lies between them is the floor's own paint. As a polygon it filled half a
picture when one flew over it (10,000 px, 112 units of 72).

**How long the console's chip needs, we do not take from the emulator.** Mesen charges nothing for a GSU read of cart RAM, and here
everything lives there. A simulation that is not in this repository, called the bench here, runs our two jobs on the cart core's own published source (a simulation, not the console), from the
cart RAM each picture began with; the output is Mesen's, byte for byte. On 2026-12-24 the console ran a probe of 50 small loops (not in
this repository), each one kind of work: every row agrees with what the same source had predicted, within 0.3 in 100
(arithmetic 100 %, cart RAM writes 117 %, reads 228 %, edge set-up 178 %, spans with PLOT 46 %). So the bench's costs are the console's;
the console and the chip wanting the cart's RAM at one moment is still not in either. Its figures:

- the jobs take 1.16 to 1.42 times as long as in Mesen, 1.31 on average: most where there are many small faces;
- the first console run is reproduced: 1,845 pictures and 105 late on the console, 1,852 and 94 on the bench,
  1,847 and 104 with a deadline 6 lines earlier. So we plan with line 185 and not with 201;
- not in it are the 6 to 7 lines in which the NMI between a picture's two frames takes the cart's RAM for the matrix rows;
- the film, all 5,080 pictures: none is late at line 201. All but four are done before line 185 (a recorded one before 157: its band begins 28 lines
  earlier); the four are 1771 (194 of 201), 3458 (163 of 173, the first live one behind the canyon), and 3175 and 3232 of the recorded ones (158 and 157 of 173). The dearest of each scene: city 171, highway 59, harbour 194, farms 50, foothills 184, valley 163 of 173, arch 182, village 181, home 61;
- the whole film, 65816 and chip together, on a Mesen core slowed to the same costs (reads, writes, refills, pixels beside the program): two
  pictures come late, 1771 and 3458, the two the bench calls the tightest, 56 s apart. If the console says 2, it is these;
- the film as it was before (md5 0217254e) would have been late at 32 of 508 pictures looked at: before the canyon (3000-3107,
  up to line 309), under the door (3630-3790), in the village (4170-4270), a few in the city and the harbour.

Two figures that stood here were wrong: "about 22 % slower" was no timing but inferred from that console run, and a flat factor cannot be right;
"the dearest picture is done by line 184 at that speed" came from a fit older than the renderer: in Mesen itself, at Mesen's speed, it
was line 193. `cost.py` is a new fit, to the bench, within 8 lines (rms), 31 at worst: for placing scenery, no more. The bench judges. Mesen's
own times, to set beside it:

```bash
python3 tests/film_chip_probe.py run build/alpenglow.sfc ROWS.npy
python3 tests/film_chip_probe.py table ROWS.npy 201
```

**What the time goes into** (cart core, clocks of 21.48 MHz; a picture has 623,000 from its beginning to line 201): 2,700 a 16 x 16 cell that is copied to its
tiles, 2,900 one of a colour that has its tile already (it is looked through and cleared), 1,100 an 8 x 8 one, 650 an edge, 1,100 a face, seen or not, 6,700 one that the near plane
cuts. Few big things are cheaper than many small ones, and nothing is dearer than what nobody sees: a house beside us, all of it
behind the picture's edge, cost 42 lines. `cast.py` leaves out whoever changes no dot of a picture (`plan_hidden`), the plane's shadow too.
`rehearse.py ART FROM TO EVERY` prints the line for any stretch of the film.

**Never a hole.** If a picture is short of a tile after all, `fs_irq` does not show it: the last one stays for two frames
more, and `FS_HELD` counts it. In the film none is.

**Three things that cost the most to learn** (each a factor, not a percent):
a loop is only fast if `cache` is executed in front of it and all of it lies
within 512 bytes; a polygon's edges cost more than its pixels, so whole
polygons are filled and not fans; an 8.8 edge needs no multiply, so a polygon that a side
of the canvas cuts counts its x from its own left end and has a loop with one clamp (there
are a thousand lines a picture; that took 26 lines off the arch). Two ideas that were
built or simulated and gained nothing: writing long spans as whole words (RAM is the
limit, not PLOT), and marking exactly the cells a polygon touches (10 of 89 at the arch).

## 2. The evening (`fly_world`)

The panorama is rendered at three hours, the ground painted at the same three, and both
are quantised JOINTLY (`tools/alpenglow/color.py`): a palette entry is its colour at
golden hour, dusk and night at once. 128 palettes between the hours are in ROM.
The floor's lamp entries do not fade: each is dark until its own step.

The panorama is 1,024 px round: sky on BG1, ranges on BG2, both 4bpp;
faceted shapes, few tones, no dither, so that nothing breaks into blocks on a
sharp screen. The sky is made the same way (`tools/alpenglow/sky2.py`): flat
bands that swell over the sunset and over the moonrise, and eight palettes that
are overlapping windows on the row of bands. Sun and moon are sprites between the two.

Dashes of light lie on the water from the camera's own point toward the sun, as many as the shore leaves.

## 3. Measured

`tests/test_alpenglow.py` runs the film from the first picture to the last one at the console's frame rate and compares every one with
the plan it was made from: all cells of the ground in view, the matrix, the hour's colours, tiles and sprite list of every 9th
picture byte for byte, every 40th whole screen, every 7th recorded picture as a whole, and all pictures beside its two seams. None may be late, held back or left out. `AG_UPTO=3740` stops before the door.

## 4. A 2 MB image

The ROM is 2 MB (`vendor/rom/lorom_gsu_2m.cfg`, size byte $0B): all a SuperFX reaches.
`make gsu_rom2m` proves the mapping (`tests/fixtures/gsu_rom2m`): four words of each of 63
banks, read by the 65816 at $01-$3F and at $40-$5F, by DMA into WRAM, and by the GSU's GETB
through both windows; a flipped bit is found by all five. The cartridge's core (v3.0.1)
says the same: `address.v` and `gsu.v` (ST_PRF_MEMORY) both take {bank, 15 bits} & ROM_MASK,
and the mask is the header's size - 1 (`memory.c`). Two things it wants: a header that tells
the truth, and ROMBR written BEFORE R14, which starts the fetch. The probe has no buttons,
only a green or a red screen, for a console. **A console says yes** (2026-12-24, 1992 NTSC SNES, FXPak Pro, chip version 4):
`gsu_rom2m_usb`, the same probe with its result in the save RAM, started over the cart's USB link and read with
`tools/gsu/save_decode.py`: all five ways, 252 of 252 words in both of the GSU's windows.

**What is left of it.** Two whole banks (10 and 63), 8 KB behind the stage's events, 17 KB behind the camera's second table, 11 KB in bank 9. The film
cannot grow longer than 5,120 pictures (39 more) without a bank for the camera and one for the light.

## 5. On a console

**The film ran on a console on 2026-12-24** (a 1992 NTSC SNES with an FXPak Pro), as the build that saves its figures: 5,079 of 5,079
pictures, none late. Nobody has watched the finished film there yet. The free flight before it, in a 512 KB ROM, was watched; it
showed faults that were then fixed, and it counted the late pictures section 1 compares its bench with.

**To ask it: `make alpenglow-console`.** The same film (`AG_CONSOLE`, `game/alpenglow/check.asm`; the shipping ROM has not a byte of
it), counted while it runs. Behind GOOD NIGHT it says IT RAN SMOOTHLY or how many pictures came late; SELECT shows one page of figures,
START plays again. *Came late* is what an eye could see: the picture before it stood longer than two frames. *Chip not done* and *Copy
began too late* are two reasons for that; with both at 0 it was the 65816. *Chip done* is the latest line of a picture's second frame, as
the idle 65816 saw it. *VBlank done* is taken at the end of the film's own VBlank work; the HDMA re-arm behind it is not in it.

**With nobody there: `make alpenglow-usb`** (AG_USB, `save.asm`). The console build again; it begins by itself, and when the film is over it
writes all of that, the line of every single picture and sums of VRAM, CGRAM and OAM into the save RAM, twice. `tools/gsu/save_decode.py
FILE.srm` puts them beside the bench's lines. Its header declares a battery, which the shipping film's does not, and the film changes cart RAM all the
time: with the cart's autosave on it would be read and saved again and again. So `EnableAutoSave: false` for this ROM, which is the shipping
film's condition anyway.

What the film uses there and no eye has checked:

- the V-timer's interrupt and the GSU's STOP on one IRQ line;
- two GSU jobs a picture, the first polled by the 65816;
- Game Pak RAM to WRAM (WMDATA) and WRAM to Game Pak RAM by DMA;
- a VRAM copy continued in lines 1-14 under forced blank, and forced blank from
  line 201 of every second frame;
- all eight channels in use; none of the GP-DMA is on channel 5.
- Mode 2's offset per column, changed every picture, and BG1's scroll by HDMA (channel 2);
- light added to the sub screen, with TM and TS from HDMA;
- the ground's packets, up to nine DMAs in one VBlank; pieces of meshes copied between two pictures;
- the sound chip's own clock against the picture's over a whole film.
- a window by HDMA on channel 0 (WH0, WH1), and all copies on channel 1;
- the recorded pictures: a blank from line 174 on with up to six DMAs in it, forced blank to line 36 under the upper bar, the GSU
  unpacking, 940 KB of the ROM's second half read by DMA;
- Mode 1 and Mode 7 in turn: BG1's map and tiles change place in one VBlank, twice in the film.
