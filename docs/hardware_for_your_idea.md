# Hardware for your idea

The SNES is a slow computer with a very good artist attached.

The computer runs your game. The artist draws the picture, 60 times a second, out of parts
you've laid out: backgrounds made of small tiles, 128 sprites and 256 colors. Your game
moves the parts around a little, and the artist draws again.

If your idea works like that, it'll fly. If it needs every dot worked out one at a time,
it'll walk. Here's how to tell.

## I want a 3D world

You get one flat picture that can turn, zoom and tip away toward the horizon. It's called
Mode 7. One picture is all there is, so the hills are painted on.

- `mode7_flight` flies over it. `racer` drives on it. `m7_oshoot` spins it.
- `railshooter` makes distance with sprites instead. It draws everything in four sizes.

For rooms and corridors, [put a chip on the cartridge](chips.md).

## I want a crowd

You have 128 sprites. The catch is that one line of the screen holds 32 of them, or 34
pieces eight pixels wide. Go over, and some disappear. Spread your crowd up and down the
screen and you'll be fine.

For something huge, use the background. The boss in `boss` is one.

## I want everything to change at once

You can only change the picture memory in the short gap between two pictures. About 6 KB
fits through, out of 64.

- For a new place, fade to black, change it all, and fade back in.
- For a long level, load a strip at a time as the player moves.
- For a wall of text, use pages. `rpg` does.

## I want a huge world

Keep it in the cartridge and load the edges as you go. `mode7_explore` walks across a map
512 tiles wide that way. The same goes for side-on levels: see `platformer_stream`.

## I want it to look good

- Change a few colors, and everything painted with them changes too. That's how
  `mode7_flight` gets its nights.
- Change a color a little on every line and you have a sunset.
- One layer can be see-through, like the water in `lakeside`.
- Lines can be moved one by one. That's the heat in `heathaze`.

## I want music

The sound has a computer of its own, with 64 KB. Music costs your game next to nothing.
If the songs and sounds don't fit, the build tells you. `room` is a good one to copy, and there
are [fifty instruments](../assets/audio/library/README.md) to start your own song with.

## I want something that isn't there

| You asked for | The nearest thing |
|---|---|
| Solid 3D without a chip | A Mode 7 floor with sprites on it |
| Online play | Two players on one screen, or a best time to beat, kept in a save |
| A camera that rolls or looks up | A floor that rolls instead: `mode7_chamber` |
| Text over a Mode 7 floor | Sprites, or a bar along the top like `microzero`'s |
| Two Mode 7 floors at once | Two views of the same one: `split_h_2p_demo` |
| Dice | The console has none. A few lines of arithmetic will do, stirred by when the player presses a button |

## I want it smooth

The console never waits for you. If your game isn't ready, the old picture stays up and the
player feels it. The cure is to work things out ahead of time and keep the answers in the
cartridge.

A European console shows 50 pictures a second instead of 60. The kit can keep your game at
the same speed on both. The picture there has a black border above and below.

Menus, puzzles, RPGs and anything that takes turns hardly tax this machine at all.

## The numbers on one napkin

| | |
|---|---|
| Time for your game | 28,000 to 37,000 processor cycles a picture |
| Picture memory | 64 KB. A Mode 7 floor takes half |
| New picture data | 5,952 bytes a picture |
| Sprites | 128, and 32 on a line |
| Colors | 256 at once |
| Sound memory | 64 KB |
| Cartridge | 512 KB for most games here |

Where the numbers come from is in [the notes](notes/hardware_for_your_idea.md).
