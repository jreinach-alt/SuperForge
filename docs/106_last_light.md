# LAST LIGHT

**Seventy seconds. No speed limit.**

![LAST LIGHT](img/last_light.png)

The city's asleep. Two cars aren't. Dim the lights, turn it up and press nothing. This one's
a film.

`last_light` is a 70 second racing film for a console with MSU-1: 224x144,
256 colours, 30 pictures a second (25 on a PAL console), with its own music
and effects. The film was modelled, rendered and scored in this repo. The
ROM is a small looping player built on `msu1_fmv2` ([`105`](105_msu1_fmv2.md)).

| piece | where |
|---|---|
| the player | `game/last_light/` |
| the shots, the sets, the cut, the sound | `art/fgt/film/` |
| the cars | `art/fgt/cars/`, `art/fgt/ui/blender/` |
| the tests | `tests/test_last_light.py` |

## Playing it

Three files, in one folder, with these names:

    last_light.sfc      the ROM (`make last_light`)
    last_light.msu      the pictures
    last_light-1.pcm    the sound

On a flash cart, copy all three to the card. In an emulator, open the `.sfc`.

- The film plays, holds its dark last picture for a second, and starts again.
- **START** starts it again at once.
- **SELECT**, held, shows the player's own checks: NO FAULTS or FAULTS FOUND,
  and the totals since power-on. Let go and the film starts from the top.
- Without the files, or on a cart without MSU-1, the ROM says what to do.

On the very first SNES consoles (CPU version 1) the player can crash
([`105`](105_msu1_fmv2.md) §9). Not tested there; our console is version 2.

## Getting the two big files

They come with the release, beside the ROM: `last_light.msu` (126 MB) and
`last_light-1.pcm` (12 MB). They are never committed. To make them yourself:

    make last_light last-light-content

That renders 2,096 pictures, makes the sound, and writes both files beside
`build/last_light.sfc`, plus an `.mp4` under `build/last_light_film/`. It
needs, beyond `tools/setup.sh`:

- Blender, on the PATH or named by `BLENDER=` (the film was made with 4.2);
- `ffmpeg`, for the `.mp4`;
- scipy, for the sound: `python3 -m pip install scipy`;
- time: about 7 s a picture on the 2019 graphics card it was made on, four
  hours in all; about four times that without a CUDA card. Under 1 GB of disk.

Every picture is written whole or not at all, so it can be stopped and run
again. `art/fgt/film/film_make.py --draft` makes a rough version of the whole
film to look at first.

## How the film is made

- `film_cut.py` is the one list everything reads: each shot, its first frame,
  and its length in beats. The music is 172 beats a minute, a cut falls on
  the film frame nearest its beat, so the longest any cut is off the beat is
  half a picture (17 ms).
- `film_shots.py` is one function a shot; `film_sets.py` holds the places,
  the cars, the camera and the particles. A shot is rendered at twice the
  screen's size, with the console's 8:7 pixels, at 16 samples a pixel.
- Every shot run also prints `HITS`: the frames where two cars' footprints
  overlap by more than 6 cm. The finished film has none but the door-to-door
  touch the story wants.
- `film_post.py` adds the glow and the contrast and hands each picture to
  the engine's encoder. A shot shares one palette, so its colours do not
  shimmer; each picture of a fade has its own.
- `film_sound.py` writes the whole soundtrack from the cut list: music,
  engines, tyres, the hit, the train. There are no recordings in it.
- PAL: the console shows 25 pictures a second, so its stream takes the
  nearest of the 30 at each instant. Both streams stay on the soundtrack.
- There are no slow streams (docs/105 §4). They would add two thirds to the
  file, and the one console this player has run on kept the normal rate.

## What is proven, and where

In the emulator, with the finished files, from power-on:

- all 2,096 pictures go up in order, each for exactly two display frames, and
  the film starts again by itself;
- from picture 17 (the ROM fades in over the ones before) to the last, a
  capture of the screen equals the file pixel for pixel, with a black
  letterbox: 2,110 captures, none different. After the loop the order and
  the fault totals were checked, not the pixels;
- every fault total (short transfers, order, late pictures, re-seeks,
  overruns, late bands) stays at zero throughout;
- the console's sound output is off mute at every display frame (read from
  the S-DSP: FLG = $A0, all four volumes 0);
- at cuts from the first to the last, the sound sits the same distance from
  the picture: 11.7 ms at the first, 11.6 ms at the last, under one display
  frame.

The tests (`tests/test_last_light.py`) prove the player on a 12 picture film,
so they need none of the big files. They also play a PAL stream; the finished film's own has
not been played.

**On a console** (one 1992 NTSC SNES with an FXPak Pro, 2026-12-22) this build
passed: picture and sound. The build before it showed the picture and played
**no sound**. The emulator had played the sound, and could not have shown the
fault: the ROM never took the console's sound chip off mute, and that mute
silences the cartridge too ([`104`](104_msu1.md) §9). `apu_unmute` now does it
at boot. A person watched and listened; no readings were written down. No PAL
console has run the film.
