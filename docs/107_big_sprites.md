# Big pre-rendered sprites

Model a thing once, render it from every side at every size, and let the cartridge do the
rest. That is how SUPERFORGE GT's cars were made, and it is all here: the Blender rig, the
converter, and the engine part that streams the frames.

Six objects on screen at once, each one of 33 view angles (the other half circle is
mirrored) in seven sizes, from 64x48 pixels down to 16x16. One model is about 160 KB of ROM
and none of it waits in video memory: an object owns one slot, and its next frame is copied
there while the screen is blank.

## 1. Render it

You need Blender, which is free (tested with 4.2). An agent asks before it installs it.

```
blender -b --factory-startup -P art/turntable/render.py -- --model pico --out build/turntable
python3 art/turntable/pixelate.py --model pico --work build/turntable
```

The first takes a few minutes, no graphics card needed. The second writes seven strips to
`art/turntable/frames/`, which you check in: the game's build never runs Blender. `pico` is
GT's little hatchback, and the pair of commands gives back its shipped pixels exactly.

For your own: write a function in `art/turntable/models.py` out of the parts in `carlib.py`
(boxes, cylinders, lofts, wheels), and give it five body colors in `palette.json`. The parts
wear **roles** ("body", "glass", "trim"), not colors: a sprite pixel takes the role most of
it covers, and the light picks the step on that role's ramp. That is what keeps a car
readable at 15 pixels. `rig.py` has the camera and the roles, and is the file to change for
something that isn't a car.

No Blender? Draw the strips yourself: 33 frames side by side, indexed, 15 colors and a clear
one. The next step cannot tell.

## 2. Convert it

```
python3 tools/big_sprites.py --models pico --out build/assets
```

It refuses a strip that is not right, in words, and prints the three sizes for your ROM
claims. Put them in `engine/features/big_sprites_rom/feature.toml` (it holds the example's).

## 3. Put it in the game

`tests/fixtures/big_sprites/` is a whole game that does nothing else: copy from its `main.asm`.

1. `game.toml`: `oam_sprites` and `big_sprites_rom` in the globals, `big_sprites` in the scene.
2. At scene enter: a model number in `BSP_ROW` for each object, then `jsr bsp_arm`.
3. Every frame, for each object: its ground point in `BSP_SX` and `BSP_SY`, its distance in
   `BSP_VK`, then `bsp_frame` with its heading in A and its size tier in Y. Then `jsr bsp_tick` once.
   To hide one, put `BSP_NONE` in both `BSP_WANT` and `BSP_VK`.
4. In `sm_nmi_hook`: `jsr oam_nmi_dma`, then `jsr yourscene::bsp_nmi`.

## What to watch

- **One frame of one object is copied a VBlank**, up to 1,536 bytes. Object 0 goes first, so make it
  the player; then the nearest. One that waits keeps its last picture and still moves.
- **The rest of your VBlank shares the time.** If a scrolling map needs a lot of it in some frame, skip
  `bsp_pick` in that frame, as GT does.
- **34 sprite tiles on a scanline is the console's limit.** Four of the biggest abreast is the most.
- Sprites 52 to 87 are taken. 0 to 51 are drawn in front of them: use those for the score.

GT's road projection (which size, which angle, where on the floor) stayed with GT:
`engine/features/fgt_cars` in [sf-gt](https://github.com/jreinach-alt/sf-gt) is the place to read it.
