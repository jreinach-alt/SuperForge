# The SA-1

The SA-1 is a second processor on the cartridge. It speaks the same language as the one in
the console, and it's a good deal faster.

Pick it when your game has more thinking to do than the console has time for. It's also good
at drawing: it can paint a picture dot by dot and have it turned into tiles on the way to
the screen.

It can't touch the screen, the sprites or the console's own memory. It works at its own desk
and hands the results over.

## Try it

```bash
make sa1_demo
python3 tools/play.py build/sa1_demo.sfc
```

A picture turns and zooms. Press **A** to swap processors, and watch the numbers. In the
emulator the SA-1 gets through about three and a half times as many pictures.

For something with more brass on it, see [NIGHTWHEEL](nightwheel.md).

## Two ways to use it

| | Good for | Start with |
|---|---|---|
| Send it one job at a time | Drawing, unpacking, finding a path | This page, and `game/sa1_demo` |
| Give it the whole game | Lots of moving things | [Boost](sa1_boost.md), and `game/sa1_boost_demo` |

## Sending it a job

Put `cart = "sa1"` in the part that needs the chip, or simply use the `sa1` part. The kit
makes the ROM an SA-1 cartridge.

| Call | What it does |
|---|---|
| `sa1_boot` | Wakes it up. Do this once |
| `sa1_call` | Hands it a job, and comes straight back |
| `sa1_poll` | Is it done yet? |
| `sa1_wait` | Waits for it. For short jobs only |

Ask once a frame with `sa1_poll` and do something else in the meantime.

## House rules

- One job at a time. A second one is turned away until the first is done.
- Don't change what a job is working on while it's working.
- Put its things in the cartridge, in I-RAM or in BW-RAM. Your parts ask for those the way
  they ask for anything else, with `[[claims.iram]]` and `[[claims.bwram]]`.
- A save goes in BW-RAM as well.
- Keep its busiest loop in I-RAM. It runs faster there.

## On a real SNES

You need a flash cart with SA-1. On an FXPak, use firmware 1.12.0 or later.

NIGHTWHEEL has been read back and watched on our console, and the picture is right. An early
`sa1_demo` ran there too, with a fault nobody noticed at the time. It's repaired, but the
repaired demo hasn't been back. [The whole list](chips.md#what-has-run-on-a-real-console).

Memory maps, the tile converter, the timing and the messages on the demo's screen are in
[the notes](notes/sa1.md). Agents should read them first.
