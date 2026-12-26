# Which chip do I need?

In the 1990s some cartridges carried a chip of their own to help the console out. Yours can,
too. Most games don't need one. If yours does, this page helps you pick.

| Chip | Pick it when | Copy | Read |
|---|---|---|---|
| **SuperForge FX** | You want a 3D world to walk around in, with textures and light | `sffx_room` | [Guide](sffx.md) |
| **SuperFX** | You want solid 3D shapes in flat colors | `gsu_demo` | [Guide](gsu.md) |
| **SA-1** | Your game is too much work for one processor, or you want to draw your own pictures dot by dot | `sa1_demo` | [Guide](sa1.md), and [Boost](sa1_boost.md) |
| **MSU-1** | You want CD music or a movie | `msu1_demo` | [Guide](104_msu1.md), and [movies](105_msu1_fmv2.md) |

A cartridge has room for one chip. MSU-1 is the exception, and goes with any of the others.

## Before you pick

- SuperForge FX is our own chip. On an FXPak Pro it needs our core and a firmware that knows
  it. **Neither is published yet**, so for now you play its games in the emulator that
  `make sffx-core` builds. Anywhere else they put up a page that says NO SUPERFORGE FX CHIP.
- Games for SuperForge FX can't save yet.
- MSU-1 never came on a cartridge you could buy in a shop. You'll need a flash cart or an
  emulator that has it.
- Unplug your multiplayer adapter before you start a SuperFX or SuperForge FX game. Those
  chips stay switched off while one is plugged in.

## The demos

| Build it with | What it is |
|---|---|
| `sffx_room` | SuperForge FX: walk around a room and find ten gems |
| `sffx_hall` | SuperForge FX: fly through a hall of lanterns |
| `ironworks` | SuperForge FX: the shooter. [It has a manual](../game/ironworks/README.md) |
| `ironworks_tour` | SuperForge FX: [a ride](../game/ironworks_tour/README.md) through sixteen rooms |
| `warden` | SuperForge FX: [one hall, one machine](../game/warden/README.md), and nothing to shoot back with |
| `gsu_demo` | SuperFX: up to 24 spinning shapes |
| `gsu_m7_demo` | SuperFX: fly over a floor with shapes standing on it |
| `alpenglow` | SuperFX: [the film with the little red plane](alpenglow.md) |
| `sa1_demo` | SA-1: a turning picture, drawn by either processor. Press A to swap |
| `sa1_boost_demo` | SA-1: a swarm of sparks. Add more until it slows down |
| `nightwheel` | SA-1: [the wheel, the moon and the keeper](nightwheel.md) |
| `msu1_demo` | MSU-1: music that loops, and a small video |
| `msu1_fmv_demo` | MSU-1: a 40-second film with music |
| `last_light` | MSU-1: [a 70-second racing film](106_last_light.md) |

The music and films are too big to come with the kit, so you make them yourself:
`make msu1-content`, `make msu1-fmv-content` or `make last-light-content`.

Three more ROMs are for testing a console: `sffx_first`, `gsu_msu_proof` and
`gsu_copytest`.

## What has run on a real console

We have one console: a 1992 American SNES (CPU version 2) with an FXPak Pro.

| ROM | How it went |
|---|---|
| `ironworks` | Played on 2026-12-25. It looked and ran right |
| `sffx_first` | Ran on 2026-12-24 and 2026-12-25 |
| `alpenglow` | The version just before this one was watched on 2026-12-25, and looked right. This one has different road markings and one new lane, and hasn't been there yet |
| `nightwheel` | Watched, and the picture is right. That was the version before this one, which differs only on a PAL console |
| `last_light` | Picture and sound both right |
| `gsu_demo`, `gsu_m7_demo` | Ran |
| `gsu_copytest` | Ran, and found the fault it looks for (see below) |
| `gsu_msu_proof` | The shapes and the music were right. **The film at the end was not**, and we don't know why. Leave `msu1_fmv2` films off SuperFX carts |
| `msu1_demo` | An earlier version ran |
| `msu1_fmv_demo` | An earlier version showed the whole film, almost certainly without sound. That's repaired, but only checked in the emulator |
| `sa1_demo` | An earlier version ran, with a fault that was easy to miss. The repaired one hasn't been there |
| `sa1_boost_demo` | An earlier version ran |

`sffx_room`, `sffx_hall`, `ironworks_tour` and `warden` have only run in the emulator. No
chip game has been tried on a PAL console.

## If your SNES is one of the very first

ALPENGLOW, NIGHTWHEEL, LAST LIGHT and `msu1_fmv_demo` may crash on a console with CPU
version 1. Ours is version 2, so we can't check. The last page of `msu1_fmv_demo` shows
your version as `CPU REV`.

## The channel 5 test

On our console, an ordinary memory copy (general DMA) on channel 5 never finishes, and the
console hangs. No emulator shows it. The kit won't let your game do that, so you don't have
to think about it.

We'd like to know if yours does the same. You need a flash cart with SuperFX.

1. `make gsu_copytest`, and copy `build/gsu_copytest.sfc` to your card.
2. Start it and keep your hands off the pad. It takes less than 30 seconds.
3. `ALL 6 TESTS WORKED` means channel 5 is fine. If it freezes on a purple screen, Test 5,
   you have what we have. Switch the console off and on again.

To run it again, delete its save file first.

Versions, dates and checksums are in [the notes](notes/chips.md).
