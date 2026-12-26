# Boost

Boost puts your whole game on the fast processor. The one in the console keeps the easy job
of sending sprites to the screen. You need an [SA-1](sa1.md) cartridge for it.

## Try it

```bash
make sa1_boost_demo
python3 tools/play.py build/sa1_boost_demo.sfc         # with Boost
python3 tools/play.py build/sa1_boost_demo_plain.sfc   # without
```

A swarm of sparks chases a point around the screen. When it starts, the game works out how
many it can manage at full speed. After that you're in charge.

| Button | |
|---|---|
| Up / Down | One spark more, one fewer |
| R / L | Eight more, eight fewer |

| In the emulator | Without | With Boost |
|---|---|---|
| Sparks at 60 pictures a second | 27 | 105 |
| Speed with all 128 | 12 | about 30 |

Both ROMs come from the same code. A plain version tuned by hand would do better than 27.

## Switch it on

Two lines at the top of your `game.toml`, and `"boost"` in the list below them:

```toml
cart  = "sa1"
boost = true
globals = ["boost"]    # and the rest of yours
```

Then give the game two routines. `game/sa1_boost_demo` has both.

| Routine | What goes in it |
|---|---|
| `boost_game_update` | One step of your game. It runs on the SA-1 |
| `boost_game_present` | Anything the console has to do after each step |

## House rules

- Your update can use its own variables and the cartridge. It can't touch the screen or the
  console's memory.
- Read the pad from `ES_BST_PAD`. It's put there for you before each step.
- The update hands back sprites and nothing else. Scrolling and colors are up to the console.
- The update can take longer than a frame. The last picture stays up until the next is
  finished, so the game slows down but never tears.
- Want a plain cartridge too? In that version, don't scroll the first background (BG1) from
  the NMI or with HDMA. It upsets the multiplying.

If the second processor stops answering, the demo keeps its last good picture and shows a
code beside `STOP`.

An earlier version has run on our console. We didn't write down its numbers.

The full rules for the update, the codes and the measurements are in
[the notes](notes/sa1_boost.md). Agents should read them first.
