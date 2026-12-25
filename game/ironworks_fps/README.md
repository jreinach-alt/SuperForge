# Ironworks, a first-person shooter for the SuperForge FX chip

One ROM, two zones, about four minutes for a slow test player who knows the way: THE FOUNDRY, ten rooms on foot, and THE CRUCIBLE, where the Warden
is. Everything in it is made from arithmetic in this repository: level, machines, textures, sound.

    make ironworks_fps              build/ironworks_fps.sfc (IWF_BAR=0: no bar under the picture)

    python3 tools/play.py build/ironworks_fps.sfc       play it, in a window

It needs the emulator with the chip, `make sffx-core` (docs/sffx.md). Without the chip it says so and touches nothing.
**It has run in the emulator only**, on no console so far. The part that sends the pictures to the screen follows
the rule the SNES development manual gives for the oldest SNES processors (docs/01); that too is written after the manual and
tested in the emulator only.

**Which bytes.** This tree builds md5 `ec5b449c…`. A first package for a console run, `06d150db…`, is the same
game with an earlier version of that sending part. No result of a console run is known for either.

| button | does |
|---|---|
| up, down | forward, back |
| left, right | turn; a tap turns a little |
| L, R | step aside |
| B | fire |
| Y | run while held (or always: options) |
| X | jump |
| A | use: the switch, a door that is locked, a wall that is none |
| SELECT | the other weapon |
| START | pause: options, and what the buttons do |

Doors open by themselves when somebody stands before them, for the machines too. The brass one wants its key.

| file | what |
|---|---|
| `scenes/play.asm` | the frame of it: time -> steps of 1/30 s -> a display list |
| `modes.asm` | title, play, pause, down, the change of zones, the result |
| `walk.asm`, `weapon.asm`, `items.asm` | the player: feet, hands, pockets; the doors |
| `actors.asm`, `warden.asm` | the machines; the boss |
| `fx.asm` | explosions, shots, sound, messages |
| `draw.asm`, `figures.asm` | the display list; the bar |
| `../../tools/iwf_level.py` | THE LEVEL: rooms, openings, boxes, who stands where. Start here |
| `../../tools/iwf_art.py`, `iwf_frame.py`, `iwf_sound/` | meshes and textures; the frame; sound and music |
| `../../tools/gen_iwf.py` | puts it all together |
| `../../engine/features/fpw_world`, `fpw_body`, `fpw_ray` | what any first-person game can use: docs/sffx.md, section 9 |

`tests/iwf_drive.py` has a player made of rules that walks, fights and finishes the game on the pad alone;
`tests/test_ironworks_fps.py` lets it, and `tools/iwf_film.py` films it with the cart's own sound.
