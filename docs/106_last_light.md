# LAST LIGHT

A racing film, 70 seconds long, with music. It plays on a loop from an MSU-1 cartridge.
Nobody drives, so you may as well sit back.

| Button | |
|---|---|
| START | Play it again from the top |
| SELECT | Hold it to see if anything went wrong. Let go, and the film starts over |

## Making the film

The film is too big to come with the kit, and we haven't put it up anywhere. You make your
own, from the scripts in `art/fgt/`:

    make last_light last-light-content

You'll need these, on top of what `tools/setup.sh` gives you:

- Blender. We used 4.2. If it isn't on your path, name it with `BLENDER=`
- ffmpeg
- scipy: `python3 -m pip install scipy`
- time. It took four hours on a 2019 graphics card. Without a CUDA card, allow four times
  that
- nearly 1 GB of disk.

You can stop it and start it again, and it carries on where it left off. For a quick rough
version first, use `python3 art/fgt/film/film_make.py --draft`.

## Playing it

You get three files. Keep them together, and don't change their names.

| File | What it is |
|---|---|
| `last_light.sfc` | The player |
| `last_light.msu` | The pictures, 126 MB |
| `last_light-1.pcm` | The sound, 12 MB |

In an emulator with MSU-1, open the `.sfc`. For a flash cart, copy all three to the card. If
a file is missing, the ROM tells you what to do.

## Making a film of your own

| File in `art/fgt/film/` | What's in it |
|---|---|
| `film_cut.py` | The list of shots, counted in beats of the music. Start here |
| `film_shots.py` | What happens in each shot |
| `film_sets.py` | The places, the cars and the camera |
| `film_post.py` | The glow, and the colors for the SNES |
| `film_sound.py` | The music and the noises |

The player is in `game/last_light/`, and it'll play other films too.
[How the format works](105_msu1_fmv2.md).

## On a real SNES

It has run on our 1992 American SNES with an FXPak Pro, picture and sound. It hasn't been
tried on a PAL console. On the very first SNES consoles (CPU version 1) it may crash.

How the film was made and checked is in [the notes](notes/106_last_light.md).
