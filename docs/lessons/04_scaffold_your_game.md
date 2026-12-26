# Lesson 4: Start your own

Say this to your agent:

> Scaffold a new game under `game/` for my idea, with a first scene that boots and a
> test that proves it.

This is the lesson with the most parts. Don't start from an empty folder. Copy a game that
works.

| You're making | Copy |
|---|---|
| Almost anything | `game/microzero`, a small complete game |
| A 3D game | `game/sffx_room`. One command does the copying: see [the guide](../sffx.md) |

## What goes in the folder

| File | What it's for |
|---|---|
| `game/NAME/game.toml` | Your scenes, the parts each one uses, and how you get from one to the next |
| `game/NAME/state.toml` | Your variables: score, lives, where the player is |
| `game/NAME/main.asm` | The start of the ROM. Copy it and change the names |
| `game/NAME/scenes/*.asm` | One file for each scene |
| `engine/features/NAME_*/` | Parts only your game needs, like its backgrounds and sprites |
| `tools/gen_NAME_assets.py` | Makes your art, if you have any |
| `tests/test_NAME.py` | Starts the game and looks at the picture |

It needs a block in the `Makefile` too. Copy `microzero`'s.

## Building it

```bash
make NAME                # builds it
make rail-registered     # is it on every list it should be on?
make register            # is every new part written up?
python3 -m pytest tests/test_NAME*.py -q
```

- If the build stops, it names the two things that want the same space. Make one smaller,
  drop it, or move it to another scene.
- A new game has to be named in ten places, and nobody remembers all ten.
  `rail-registered` prints the ones you missed. Work down the list.
- Never pick a memory address yourself. Add a line to `state.toml`, build again, and use
  the name it gives you.

When it builds, find `allocation_report.txt` in your game's folder under `build/`. It's a
map of everything in your game and where it went.

## Scenes you can't build yet

Put up a card with the name of what's missing, and keep going. You'll see it every time you
play, which is a good way to remember.

You're done when your game starts, shows its first scene and passes its test.

Next: [make it fun](05_prove_the_mechanic.md).

*For agents: [the long version](../notes/lessons/04_scaffold_your_game.md). It has the
steps in full.*
