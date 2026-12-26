# ALPENGLOW

**The last mail of the day.**

![ALPENGLOW: the title screen, PRESS START, and the little red plane takes off](../img/gif_alpenglow.gif)

It's sunset, and there's one sack of letters left. A little red mail plane takes it from the
busy city to a village in the mountains, two minutes and forty-nine seconds away.

Press START to take off. Press nothing at all and it leaves without you after half a minute.
There's nothing to steer, so enjoy the view. At the end, START flies it again.

    make alpenglow
    python3 tools/play.py build/alpenglow.sfc

The rest of this page is for people who want to know how it was made.

---

`game/alpenglow` is a film in nine scenes for the SuperFX. (Before 2026-12-23 the same name was a free flight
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

**It has to LOOK so, and for that the plan is no witness.** In the second version nose, path and bank agreed within 2 degrees on paper, and a viewer
still saw it slide. The renderer had got its yaw and its pitch with the wrong sign: wherever the camera looked 20 degrees aside the nose was drawn 20
degrees to the other side, and in a climb it pointed down. Straight from behind nobody could see it; over the interchange (nose 40 degrees off the way over the ground, on the
screen) and in the harbour (75) everybody did. Now `plane.attitude` makes the turn as a whole (roll about its own body, pitch, heading), takes it apart into the
renderer's three angles, and chooses the heading so that the nose lies along the way ON THE SCREEN, held up as it is (`TILT`). And the camera
looks aside less: 8 degrees over the interchange, 14 in the harbour (21 and 29 before), 3 after the balloon, not at all over the village; the horizon stays level until the turn
out of the pass is over, where it had begun to lean while the plane was already rolling back.

**The measure** (`tests/film_flight_probe.py`, `test_alpenglow_flight.py`) takes what the chip has drawn, the plane's corners and the floor's matrix rows, looks for the dot
of ground behind the plane again 0.2 s later, and says how fast the ground runs ACROSS the plane's body, dots a second:

| dots a second, rms (most) | interchange 25-40 s | harbour 45-62 s | balloon 74-79 s | out of the pass 117-123 s | village 141-155 s | turn over the freeway 65-75 s | canyon 104-115 s |
|---|---|---|---|---|---|---|---|
| the viewer said | not good | | | (one of these two: "on approach", not good) | | dialed in | good |
| before | 17.9 (32) | 25.4 (44) | 14.6 (22) | 16.2 (22) | 6.1 (13) | 12.7 (20) | 10.4 (25) |
| now | 2.2 (6) | 2.6 (9) | 3.2 (9) | 6.8 (13) | 0.1 (0) | 5.6 (13) | 5.0 (12) |

In a turn the land swings, and an eye that sees the bank forgives it: the test allows 9 in straight flight and up to 17 while the plane is banked or was within 1.6 s.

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
bands of eight lines are water, so it crosses from panorama to floor without a seam and comes nearer as the sea opens. Over the water it thins out toward
its near end, wherever that is just then (`Cast.ends`: where it ends, over how many lines): bars ever narrower, single dots at last, every two or three lines
one, now and then one out. From the pier on that end draws back (`down`), and when the lighthouse first shines the column stands in the sky's coloured
bands alone, 16 lines under the horizon: the floor's water begins at 32, but the sky's last 16 lines have the sea's own blue. While the lighthouse is lit the column is drawn last, or the beam
would cover it, and what is added in those cells is chosen so that it stays gold (`SUNNY`).

**Cars and lamps** have four sizes of art by their size on the screen; the two smallest are 8 x 8.

**The recorded valley.** `valley.py` flies the film's camera through walls the chip could not draw at that rate, over the
same painted ground, and makes each picture 128 lines of tiles: at most 294 new ones, in 64 colours of its own (where a picture has
more, the tiles that differ least are made alike: about 5 in 100 are touched). `lz.py` packs them to 3.7 KB at
most, 947 KB in all: each may copy from itself and from the picture before it (alone they would be a fifth more). So none may be left out,
and in these 12 s the film's clock waits for a late picture. (A 50 Hz console shows 25 a second,
and so is 2.3 s behind the song when the canyon ends; then its clock runs a tenth faster, for 22 s, and in the village they are together again.) In the ROM's last 30 banks they stand in no order; `ag_tape` knows where. On the console: ROM to WRAM, WRAM to the cart's RAM, the chip unpacks
and makes map and tiles beside the plane it draws (`unpack`, `video`), and a longer blank, under the lower black bar, copies them into
the VRAM where the floor was. Two halves take turns, so a picture is never seen half made. On the cart core too the chip has time
to spare (section 1): done by line 162 of 173 at the latest, simulated (before `v_both` 43 of 337 were late in the emulator already). BG1 shows them in Mode 1; the sky behind is
the backdrop and a table of light. (ONE backdrop for all of them: it goes up between two pictures, the table with its picture.) Beside the last 24 pictures the floor's own 32 KB return into the places those no longer use
(`Tape.loads`), so the first live picture follows the last recorded one like any other. `film.toml` may not change the camera there
without a new recording: the build stops and says so.

**Into the recording and out of it.** The walls before the canyon are live (`cliff`, eight pieces in turn, left and right, low from the last
ridges on). Those still in view when the recording begins are drawn into it by the chip's own arithmetic; within 1.3 s their flat
faces get what the recorded rock has: ledges, strata, buttresses, the last sun (`grown`), and the rock behind them comes out of the peaks and the sky
that stood there (`COME`). Behind the canyon the walls are
live again, black against what is left of the light, and run into the door: the ridge itself with a hole worn through.

**A wall is one wall.** Each piece runs to the very point where the next one of its side begins (`chain`); the first of a side has a front.
They are as high as the chip has time for: 15 % lower than they were is 30 lines less. The ridge with the hole goes on behind them on both sides.
In the first film each lay along the way at its own beginning, so in the bends they stood apart, and one looked through. `closed.py`
counts what is wrong in a picture: columns of the screen without rock between its edge and a side's innermost dot, holes with rock all
round, feet in the air. `test_alpenglow_walls.py` does it for the live pictures and for every recorded one.

**What flickered in the canyon (2026-12-24).** The hour's colours go up in pieces between two pictures (`fw_between`), and three
of them are not wanted while a recorded picture has its own. The byte that says so stood behind a pointer whose bank is written with 16
bits, so every recorded picture cleared it: at each step, 40 pictures apart, colours 32-63 were the evening's for one display frame, 64-95
a picture later. In the emulator as on the console; the tests looked once a picture, right after it came up. `test_alpenglow_canyon.py`
looks at every display frame, CGRAM and screen.

**Black is cheap.** A 16 x 16 cell that is all one colour takes no tiles of its own: the first such cell's unit serves all of them (`pack`,
`p_one`). So the walls can go down to the ground, and do. And who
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
with the sub screen). `cast.py` finds the longest cone each picture can bear, changing by one step at a time (`TIGHT`: what the bench says besides); while it
shines right at us it is another one, whose end lies behind the camera (`NEARBY`). What stands in it, the plane and the tower, takes OBJ palette 3
(`shine`): its own colours, a little brighter, and the light as sea and light together. Added like the rest, a red plane over a blue sea was pink. For as long as it is lit the
haze is the sea's own colour and the floor has no colour math.

**The flash.** When the light finds the plane a star runs along its upper wing from the left tip to the right one, 20 pictures, turned as the wings
are (`flare`), with its small sound. `test_alpenglow_harbour.py`.

**The village** is painted (houses of 24 px with light on the snow round them, lanes, lamps) and 23 of its houses, the church among them, stand. Two kinds of
windows are dark in some steps of the palettes, so the town blinks slowly. The plane rocks its wings, and the church's window
answers in the same rhythm (`answer`); the strip's lamps come on a pair after the other (`home`); one more window lights when the plane
has stopped (`last`), then the farewell, a letter after the other (`good`). The last picture stays until somebody presses Start; then it fades,
and the title is back.

**The village's lane** (`ground.LANE`) is trodden snow, and one line with the stream of the canyon: behind the arch the water freezes over between
trodden banks, its ice gets narrower for 150 px (`FROZEN`), and what is left is the lane, in the same bend. It passes the first house, crosses under us once, goes by the square
before the church and turns off into the street; its lamps stand where somebody wanted one (`LAMPS`). Nothing straight lies under us before the
runway, which alone is dark, has marks and two even rows of lamps.

**No tree stands on a way.** Whatever is driven, walked or landed on, or flows, marks its cells (`Ground.way`), and all trees are planted last (`plant`,
`hedge_trees`), never on such a cell or next to one. `test_alpenglow_ground.py` reads the painting.

**Traffic** keeps its distances and is drawn, not counted off; a car that would come onto a road or leave it in sight does not
exist, and a few are left out where a line of the screen would have too many sprites (`STAY`).

**Sound.** One song of six layers, written to the picture from the valley on and switched by the timeline: strings; from the narrowest place on
two held voices, two low notes of the piano a bar and a long bass; and at home the first tune again on the piano, half as fast. Nine quiet effects, none
of them noise: a wind and a motor alone, where the music rested, were heard as a fault. `make alpenglow-audio`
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

**The raised road is a road.** Deck, sides and markings are polygons, whole from one end to the other. A line on it that is less than one line
of the screen high breaks up and crawls, and until we are 110 px away every one is. So it is bare asphalt first; then the median comes
(`MEDIAN`), then dashes, wide and hardly paler than the asphalt (`DASHES`), and just before us fine ones and the edges (`EDGES`), in the quiet pale of
colour 10, never the bright ones. The road below, its cars and the slip roads end at one side and come out at the other. (First only its walls were, because a deck drawn as tiles of its
own was 112 units of 72; what lay between them was the ground's paint, the crossing road with it. Since a cell of one colour is free it is not dear.)

**How long the console's chip needs, we do not take from the emulator.** Mesen charges nothing for a GSU read of cart RAM, and here
everything lives there. A simulation that is not in this repository, called the bench here, runs our two jobs on the cart core's own published source, from the cart RAM each picture began with; the
output is Mesen's, byte for byte. Two runs on a console (2026-12-24, 1992 NTSC SNES, FXPak Pro, chip version 4, autosave
off, started over USB, results read from the save RAM) say that it is right:

- **the costs**: a probe of 50 small loops, each one kind of work (not in this repository), came out within 0.3 in 100 of
  what the source had predicted in every row: arithmetic 100 % of Mesen's time, cart RAM writes 117 %, reads 228 %, edge set-up 178 %, spans with PLOT 46 %;
- **the film** (`alpenglow_usb`, md5 37b08c84): 4,772 pictures whose end the 65816 saw, each against the bench. Whoever is done before the
  VBlank between his two frames is on the bench's line (0 in the middle). Whoever is done after it is **6 lines later**, 2 to 8 at
  most: in that VBlank the NMI takes the cart's RAM for 1 KB of matrix rows, and the chip waits. (Those done inside that VBlank are seen up to 15 lines late.
  They have a whole frame to spare.)

**The rule: the bench's line and 6 more, 8 to be safe, has to be below 201** (173 for a recorded picture). The film, by the console:

| scene | latest line of 201 | | scene | latest line of 201 |
|---|---|---|---|---|
| city | 178 | | valley | 198 (170 of a recorded one's 173: picture 3458) |
| highway | 65 | | arch | 188 |
| harbour | **200** (picture 1771) | | village | 188 |
| farms | 53 | | home | 67 |
| foothills | 188 | | | |

(That was the film of md5 e593df78. The final film, md5 40b0fce2, by the bench, without the 6 lines: city 163, highway 162 (1065, the overpass),
harbour 187 (picture 1761), farms 92, foothills 159, valley 165 and 162 of a recorded one's 173 (3224), arch 186, village 176, home 61. So none has fewer than
10 left before the 6 to 8 are taken off. It has not itself run on a console.) In the film of e593df78 none of 5,079 was late. Three had fewer than ten lines left: 1771 (one), 3458 (three) and 3175 (nine, a recorded one). The jobs take 1.16 to 1.42
times as long as in Mesen, 1.31 on average: most where there are many small faces. The film as it was before (md5 0217254e) had 32 pictures
too late by the bench among the 508 looked at, up to line 309.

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
Whether the plane seems to fly where it goes is asked of every 3rd picture, from the chip's RAM (`tests/test_alpenglow_flight.py`).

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

**The final film (md5 40b0fce2) has not itself run on a console.** Two earlier cuts have. The first (e593df78) ran whole, as the build that
saves its figures, 5,079 pictures and none late, and was watched on a television. What the viewer noted there, a flicker in the canyon, a
plane that seemed to slide, walls one could look through, is worked into the later cuts. The cut just before the final one (14321eac, as its
console build ba832ddc) was watched there on 2026-12-25: the canyon's flicker is gone. The final film differs from that cut only in the lane
lines of the raised road and in the lane from the arch into the village.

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

**What it said of the earlier cut** (e593df78, 2026-12-24, as in section 1): IT RAN SMOOTHLY. 5,079 of 5,079 pictures in 10,156 frames, none late in any scene, none held back or left
out, the ground's stream never behind, the chip never silent, the VBlank's work done by line 252 of 262 as in the emulator. After the last picture VRAM, CGRAM
and OAM held what they hold in the emulator, in the eight parts of ten that can be compared. So the image of 2 MB, two jobs a picture, the copies between cart RAM, WRAM and
VRAM, the packets and pieces, the recorded pictures' unpacking and the clock work there.

**Left to prove, for the final film:**

- a run on a console: that no picture is late, how it looks and how it sounds there;
- a 50 Hz console;
- the two pages of text, there.
