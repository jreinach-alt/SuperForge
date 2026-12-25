# Ironworks, a first-person shooter for the SuperForge FX chip

One ROM, two zones, about four minutes for a slow test player who knows the way: THE FOUNDRY, ten rooms on foot, and THE CRUCIBLE, where the Warden
is. Everything in it is made from arithmetic in this repository: level, machines, textures, sound.

    make ironworks              build/ironworks.sfc (IWF_BAR=0: no bar under the picture)

    python3 tools/play.py build/ironworks.sfc       play it, in a window

It needs the emulator with the chip, `make sffx-core` (docs/sffx.md). Without the chip it says so and touches nothing.

**On a console** it needs an FXPak Pro with our core for the chip and a cart firmware that knows it. Neither is published yet.
An earlier build, md5 `06d150db…`, was played on 2026-12-25 on a 1992 NTSC SNES (CPU version 2) with
an FXPak Pro. Its last page said PLAYED OK:

| | |
|---|---|
| pictures | 14,649, about eight minutes at 30 a second |
| longest picture | 24.56 ms |
| slow pictures | 1 |
| late uploads | 0 |
| wrong words in the last picture | 0 |
| upload lines | 227 and 33, as that build has them in the emulator |

**This tree builds `eb9ab8f9…`, and that build has run in the emulator only.** The one that was played had the chip's old
cart type, black bands made with HDMA, the aiming mark a little higher and older models of the weapons. The part that
sends the pictures to the screen follows the rule the SNES development manual gives for the oldest SNES processors
(CPU version 1, docs/01): written after the manual, tested in the emulator only.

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
`tests/test_ironworks.py` lets it, and `tools/iwf_film.py` films it with the cart's own sound.
