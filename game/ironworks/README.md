<p align="center">
  <img src="../../docs/img/gif_ironworks.gif" alt="Ironworks: a machine goes up in flames in front of the player" width="512">
</p>

<h1 align="center">IRONWORKS</h1>

<p align="center"><b>Turn off the heat.</b></p>

## Welcome to the night shift

The furnaces have been burning all night, and nobody told them to. The machines have the
works to themselves and they like it that way.

Start in THE FOUNDRY. It has ten rooms, a brass door that wants a brass key, and a lift at
the far end. Take the lift down to THE CRUCIBLE. Something large is waiting there, and it
has heard you coming.

### Controls

| Button | |
|---|---|
| Up / Down | Walk forward and back |
| Left / Right | Turn. Tap for a small turn |
| L / R | Sidestep |
| B | Fire. Hold it down |
| Y | Hold to run |
| X | Jump |
| A | Use a switch, or try a wall that looks odd |
| SELECT | Swap weapons |
| START | Pause, options, and these buttons again |

Doors open by themselves when you walk up to them. They do that for the machines, too.

### Your tools

| | |
|---|---|
| **THE TACKER** | Fires tacks, and plenty of them. You start with this one. |
| **THE BREAKER** | Slow, loud and very persuasive up close. It's in THE FOUNDRY somewhere. |

Pick up repairs, tacks and charges as you go. The Warden's floor restocks itself with
ammunition, but not with repairs.

### Who's on shift

| | |
|---|---|
| **STOKER** | Has a furnace in its chest and wants to show you. Harmless at a distance. |
| **RIVETER** | Shoots from across the room and backs off if you come near. |
| **THE WARDEN** | Runs the place. |

### Tips from the night shift

- A STOKER is nearly as fast as you walk. Run.
- CHARGE means the Warden is winding up. DODGE! means it has picked a spot, and you're
  standing on it. Step aside or get behind a pillar.
- Halfway through, the Warden loses its armor. That makes it faster, not nicer.
- The green pools burn.
- There's one secret. Knock on the walls.
- If you're scrapped, press B or START. You go back to the start of the zone with whatever
  you brought into it.
- Too easy? Too hard? Set SKILL on the title screen.

## How to play it

IRONWORKS needs our 3D chip, SuperForge FX. The emulator for it comes with the kit:

```bash
make sffx-core                              # once
make ironworks
python3 tools/play.py build/ironworks.sfc
```

**On a real SNES** you need an FXPak Pro with our chip and a firmware that knows it. Neither
is out yet. Without them the game shows a page that says what's missing, and does no harm.

We've played it on a 1992 American SNES (CPU version 2) with an FXPak Pro, on 2026-12-25:

- **This version** (md5 `eb9ab8f9…`): played, and it looked and ran right.
- **The one before it** (md5 `06d150db…`): played for about eight minutes. Its last page
  said PLAYED OK, with 14,649 pictures, 1 slow and none late.

## For the workshop

Everything here is made by scripts in this repository: the level, the machines, the
textures and the sound.

| File | What's in it |
|---|---|
| `../../tools/iwf_level.py` | **The level.** Rooms, doors, boxes and who stands where. Start here |
| `../../tools/iwf_art.py`, `iwf_frame.py` | Models and textures; the frame round the picture |
| `../../tools/iwf_sound/` | Music and effects |
| `../../tools/gen_iwf.py` | Puts it all together |
| `scenes/play.asm` | One frame of the game, from the clock to the list of things to draw |
| `modes.asm` | Title, play, pause, falling, changing zones, the result |
| `walk.asm`, `weapon.asm`, `items.asm` | The player's feet, hands and pockets; the doors |
| `actors.asm`, `warden.asm` | The machines and their boss |
| `fx.asm`, `draw.asm`, `figures.asm` | Explosions, messages and sound; drawing; the bar |
| `../../engine/features/fpw_*` | Parts any first-person game can use: [the chip guide](../../docs/notes/sffx.md), section 9 |

`IWF_BAR=0 make ironworks` leaves out the bar under the picture.

`tests/iwf_drive.py` is a robot player that finishes the game with nothing but the pad.
`tests/test_ironworks.py` runs it, and `tools/iwf_film.py` films it with the game's own sound.
