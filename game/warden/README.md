# WARDEN

One hall. One machine. No gun.

THE WARDEN patrols, turns to face you, and shoots at where you were standing. Your job is to
be somewhere else. It was built to try out a fight on the
[SuperForge FX](../../docs/sffx.md) chip. [IRONWORKS](../ironworks/README.md) has a Warden
too, and there you can shoot back.

    make sffx-core                          # once
    make warden
    python3 tools/play.py build/warden.sfc

It starts with a camera ride. Hold SELECT to take over.

| Button | |
|---|---|
| Up / Down | Fly forward and back |
| Left / Right | Turn |
| L / R | Slide sideways |
| X / B | Rise and sink |
| Y / A | Look up and down |
| START | See the results. Press it again to go back in |

## How to stay in one piece

- When its chest lights up, a shot is coming. Move sideways.
- The pillars stop shots. Stand behind one.
- You have five points of health. A hit turns the frame around the picture red.
- Lose all five and you get them back. `H` counts how often you've been hit.

You can't win, and there's no sound. You can fly straight through the Warden, which it finds
rude.

## Good to know

- The small numbers in the pillars are pictures a second on the left, and how late the
  picture was sent on the right. That one should stay under 36.
- `WARDEN_BAR=0 make warden BUILD=build/b0` leaves out the bar.
- It has only run in the emulator.

How it was measured is in [the notes](../../docs/notes/warden.md).
