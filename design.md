# How SuperForge is built

[Under the hood](docs/how-it-works.md) is the short version. This one is for people who want
to add parts of their own, or who like to know why.

## The trouble with SNES games

Everything on a SNES is shared. A background wants some picture memory, a font wants some
more, and a sunset wants a channel. The old way was to pick a spot, write it in a comment
and hope.

That works until two parts pick the same spot. Then a sprite vanishes, but only in the third
level, and only on Tuesdays.

## What we do about it

Nobody picks a spot. Each part says what it needs, the kit finds room for everything, and
your code uses the names it gets back.

Here's a sunset asking for a channel to change the red on every line:

```toml
[[claims.hdma]]
name = "colr"
registers = ["COLDATA_R"]
mode = 0
indirect = true
band = "scene"
phase = "active"
channels = 1
```

It doesn't say which channel. The kit decides, and hands back a name:

```asm
ES_H_COLR_CH = 3
```

If you type an address by hand instead, the build stops and points at the line.

## What a part can ask for

| Ask for | You get |
|---|---|
| `vram` | Picture memory |
| `cgram` | Colors |
| `oam` | Sprites |
| `wram` | Ordinary memory |
| `dp` | Fast memory. There are only 256 bytes, so be polite |
| `hdma` | A channel that changes something on every line |
| `dma` | Copying time between two pictures |
| `dma_init` | A big copy while the screen is dark |
| `rom` | Room in the cartridge |
| `reg` | A hardware register to itself |
| `spc` | The sound computer, all of it |
| `sram` | Room in the save |

Cartridges with a [chip](docs/chips.md) have a few more.

## Scenes

A game is made of scenes, and each scene has its own list of parts. Two scenes can use the
same memory, because they're never on at the same time. Your title screen doesn't pay for
your race track.

Some parts belong to the whole game, like the pad and the music. Those are listed once, at
the top of `game.toml`.

Your own variables work the same way. Write `score = "u16"` in `state.toml` and use
`US_SCORE` in your code.

## What happens when you type make

1. The scripts make the art, the maps and the sound.
2. `allocator/allocate.py` reads all the lists and finds everything a place.
3. `allocator/no_literals.py` checks that nobody typed an address by hand.
4. The assembler and the linker make the ROM.

The kit leaves a map of what went where in `allocation_report.txt`, under `build/`.

## When it says no

```
ALLOCATION FAILED: VRAM overlap in scene 'bad': pin_b_map (engine:pin_b) pinned
at [$1000..$1400) collides with pin_a_map (engine:pin_a) at [$1000..$1400)
```

Two maps want the same spot, and you know which two. You can move one, shrink it, or put it
in another scene. `make toy-bad` shows you this message whenever you miss it.

## What it won't do for you

- It won't count the sprites on a line. 32 is the limit, and that sum is yours.
- Nothing is shared out while the game runs. It's all settled when you build.
- There's no script language. Games are written in 65816 assembly, which is the
  processor's own.
- A part can fit and still be wrong for the job. Read it before you use it.

## Checking the work

The tests start each game in an emulator, press the buttons, and look at the picture that
comes out. They count in frames, so a slow computer gives the same answer as a fast one.

| Command | What it does |
|---|---|
| `make gates` | Builds everything and runs every check |
| `make bare-check` | The same, from a fresh copy. About two hours |
| `make falsify` | Breaks things, to see if the tests notice |
| `make measure` | Times everything again in the emulator, in case our numbers have drifted |

The full design, with where each rule comes from, is in [the notes](docs/notes/design.md).
