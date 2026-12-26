# The SuperFX

This is the chip that put solid 3D shapes on the SNES in 1993. It draws them into its own
memory while the console gets on with the game.

Pick it for spinning things, flying things and flat colors. For rooms with textures, see
[SuperForge FX](sffx.md).

## Try it

```bash
make gsu_demo
python3 tools/play.py build/gsu_demo.sfc
```

| Button | In `gsu_demo` |
|---|---|
| Up / Down | One shape more, one shape fewer |
| L or R | Change the chip's speed |
| SELECT | Mixed shapes, or all the same |
| START | Hold still |
| X | Check the picture. The screen goes black for a moment |

Then try `gsu_m7_demo`. Up and Down fly, Left and Right turn, and the shapes stand on the
floor. When you're ready for the big one, there's [ALPENGLOW](alpenglow.md).

## Which way to draw?

| | Copy | Good for |
|---|---|---|
| Shapes in one big picture | `gsu_demo` | A few things filling the screen |
| Shapes as sprites | `gsu_m7_demo` | Up to 8 things over a Mode 7 floor. It's the faster one |
| A whole scene | `alpenglow` | A film, or anything else that's planned in advance |

## How much can it draw?

These are for the chip at full speed, in the emulator. Half the sides of a solid shape face
away from you and cost very little, so count all of them.

| | At 60 pictures a second | At 30 |
|---|---|---|
| `gsu_demo`, small shapes | 140 sides | 420 sides |
| `gsu_m7_demo` | 320 sides | 640 sides, just over 30 |

Big sides take longer than small ones.

## Make your own

1. Copy `game/gsu_demo`, or `game/gsu_m7_demo` if you want the floor.
2. Put your shapes in the `meshes/` folder as `.obj` files. Any 3D program can write those.
3. Follow [lesson 4](lessons/04_scaffold_your_game.md) for the rest.

## House rules

- Check for a multiplayer adapter when the game starts, and leave the chip off if there is
  one. Together they can draw more power than the console likes. The demos show how.
- The cartridge holds 2 MB and no more.
- One chip to a cartridge. MSU-1 may come along: see `gsu_msu_proof`.
- Don't play `msu1_fmv2` films on a SuperFX cart. The picture came out wrong on our console,
  and we don't know why.
- Don't copy memory on DMA channel 5. The build won't let you anyway.

## On a real SNES

You need a flash cart with SuperFX. `gsu_demo` and `gsu_m7_demo` have both run on ours.
[The whole list](chips.md#what-has-run-on-a-real-console).

The assembler, the drawing code, the full speed tables and the timing are in
[the notes](notes/gsu.md). Agents should read them first.
