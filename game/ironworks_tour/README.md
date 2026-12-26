# IRONWORKS TOUR

Sixteen rooms of pipes, crates and bad lighting, seen from a slow ride. It lasts about 51
seconds, then goes round again. There are two maps, FOUNDRY and UNDERTOW.

Looking for the game with the guns? That's [IRONWORKS](../ironworks/README.md), which grew
out of this one. Codex, another AI agent, built the tour to see how big a place
[SuperForge FX](../../docs/sffx.md) could draw.

    make sffx-core                              # once
    make ironworks_tour                         # FOUNDRY
    python3 tools/play.py build/ironworks_tour.sfc

For UNDERTOW, build it in a folder of its own:

    WORKS=1 make ironworks_tour BUILD=build/undertow
    python3 tools/play.py build/undertow/ironworks_tour.sfc

## Taking the controls

Press SELECT during the ride.

| Button | |
|---|---|
| Up / Down | Fly forward and back |
| Left / Right | Turn |
| L / R | Slide sideways |
| X / B | Rise and sink |
| Y / A | Look up and down |
| START | See how the flight went |

You can't fly through walls. There's nobody home and no sound, so take your time.

## Good to know

- The chip draws the room you're in and the ones next door. Past those, a doorway may look
  into the dark.
- Now and then a view has too much in it for the chip. The flight stops there and says so.
- It has only run in the emulator.

To start a 3D game of your own, copy `game/sffx_room` instead.

How it was measured is in [the notes](../../docs/notes/ironworks_tour.md).
