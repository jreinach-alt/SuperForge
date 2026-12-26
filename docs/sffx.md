# Making games for SuperForge FX

Welcome! In a few minutes you'll be walking around a small 3D room. After that it's your
room.

<img src="img/gif_sffx_hall.gif" width="512" alt="sffx_hall: a flight through a hall of pillars, flames and stained glass, drawn by the chip as you go">

SuperForge FX is our own 3D chip for the SNES. It sits on the cartridge, the way the
special chips of the 1990s did. Your game hands it a list of things to draw, and it draws
them: textured, lit, and 30 times a second.

You'll play in the emulator for now. On a real console the chip needs an FXPak Pro, our core
and a firmware that knows it, and **neither of those is published yet**.
[What has run on ours](chips.md#what-has-run-on-a-real-console).

## First picture

Four commands. If you haven't run `bash tools/setup.sh` yet, do that first.

```bash
make sffx-core                                # the emulator with the chip in it. Once
make sffx_room                                # the smallest game
python3 tools/play.py build/sffx_room.sfc     # play it
python3 -m pytest tests/test_sffx_room.py -q  # let the computer play it
```

The first one takes 5 to 15 minutes on most machines, and longer on a busy one. The rest
take seconds.

![sffx_room: a brick room, a block in the middle, a green gem](img/sffx_room.png)

That's the room. There are ten gems, one after another.

| Button | Key | |
|---|---|---|
| Up / Down | Arrows | Walk |
| Left / Right | Arrows | Turn |
| L / R | Q / W | Sidestep |
| START | Enter | Give up |

No desktop? Take a photo instead:
`python3 tools/shot_sffx.py build/sffx_room.sfc out.png`.

## Change something

Open `tools/gen_sffx_room.py`. The room is made there.

- In `world()`, make the gem bigger. Look for the `9` and the `15`.
- In `shade()`, make the light warmer.

Then `make sffx_room` and have another look.

## Start your own

```bash
python3 tools/sffx/new_game.py mygame "MY GAME"
make mygame
make rail-registered
python3 -m pytest tests/test_mygame.py -q
```

That gives you a copy of the room with your name on it. Change it in this order:

| | Where | What's there |
|---|---|---|
| 1 | `world()` in `tools/gen_mygame.py` | Walls, floors, things, textures |
| 2 | `build` in `game/mygame/scenes/play.asm` | What's drawn, and what moves |
| 3 | `step` in the same file | The rules of your game |
| 4 | `game/mygame/state.toml` | Your variables. Add a line, use it as `US_NAME` |

The test has a robot in it that plays by the room's rules. When you change the rules, teach
the robot.

Leave the first half of `status.asm` alone. It's the page people see when they don't have
the chip.

## How much can it draw?

| In one picture | At most |
|---|---|
| Triangles | 368 |
| Corners | 768 |
| Triangles across any one line of the screen | 128 |
| Size | 224 x 144, in 256 colors |

You'll meet the third one first. A long view through several doors piles everything up on
the same few lines. To find the crowded spots in your world before a player does:

```bash
python3 tools/sffx/sweep.py mygame
```

Too crowded? Use fewer triangles far away, or shut a door.

## House rules

- Copy how `sffx_room` talks to the chip. The two share some memory, and the 65816 may only
  write there while the chip is resting. The build catches most slips.
- Ask for the chip before you use it. `sffx_room` does.
- No multiplayer adapter.
- No HDMA effects in a scene with 3D in it. They're fine in your menus.
- No saves yet. MSU-1 music is allowed, but nobody has tried it with 3D on the screen.

## Where to go next

| You want | Look at |
|---|---|
| Something small to copy | `game/sffx_room` |
| Sprites, a sky, things that move | `game/sffx_hall` |
| A frame, a health bar and an enemy | `game/warden` |
| Lots of rooms | `game/ironworks_tour` |
| Doors, guns, stairs and a boss | [`game/ironworks`](../game/ironworks/README.md) |

Making a game on foot? Don't write the walls yourself. `fpw_world`, `fpw_body` and `fpw_ray`
in `engine/features/` do walls, walking and lines of sight, and IRONWORKS shows how.

Every command, limit and number is in [the notes](notes/sffx.md). Agents should read them
before writing code for the chip.
