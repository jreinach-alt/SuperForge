# Enhancement chips: SuperFX, SA-1 and MSU-1

> Status: LIVE. The engine models three cartridge chips. Each has its own
> guide; this page says which one to reach for, what every demo is, and what
> has been run on a real console. Where this page and the tree disagree, the
> tree wins.

A game opts into a chip by composing features. The allocator then derives the
cartridge header, hands out the chip's memory as claims, and refuses
compositions the board cannot run. A plain game declares none of this and its
ROM does not change.

## Which chip

| chip | what it adds | reach for it when | guide |
|---|---|---|---|
| **SuperFX** (GSU-2) | a second processor that plots pixels into cart RAM | you want solid 3D shapes | [`gsu.md`](gsu.md) |
| **SA-1** | a second, faster 65816, cart RAM, and a bitmap-to-tile converter | your update code does not fit the frame, or you draw into a bitmap | [`sa1.md`](sa1.md), [`sa1_boost.md`](sa1_boost.md) |
| **MSU-1** | CD-quality music and a 4 GB data file, streamed from the SD card | you want recorded music or full-motion video | [`104`](104_msu1.md), [`105`](105_msu1_fmv2.md), [`106`](106_last_light.md) |

SuperFX and SA-1 are two different boards, and a ROM is one board: composing
both is refused at build time. MSU-1 exists on flash carts and in emulators;
no cartridge from the console's own time carried it.

## The demos

| rail | what it shows | build |
|---|---|---|
| `gsu_demo` | up to 24 spinning flat-shaded solids on a background layer | `make gsu_demo` |
| `gsu_m7_demo` | up to 8 solids as sprites over a moving Mode 7 floor | `make gsu_m7_demo` |
| `gsu_copytest` | not a game: a hardware test (below) | `make gsu_copytest` |
| `sa1_demo` | a 128x128 rotozoom drawn by either CPU, so you can compare them | `make sa1_demo` |
| `nightwheel` | a 192-line wheel, its pinion and a moon turned and scaled live inside a tower the view climbs ( [`nightwheel.md`](nightwheel.md)) | `make nightwheel` |
| `sa1_boost_demo` | a game's whole update on the SA-1; also builds as a plain cart | `make sa1_boost_demo` |
| `msu1_demo` | looping CD-quality music, and a 224x128 video at 20 fps | `make msu1_demo msu1-content` |
| `msu1_fmv_demo` | a 40 s film, 224x144 in 256 colours at 30 fps, in sync with its music | `make msu1_fmv_demo msu1-fmv-content` |
| `last_light` | LAST LIGHT, a 70 s racing film, looping ([`106`](106_last_light.md)) | `make last_light last-light-content` |

These are technology demos. They prove the engine drives the chip; they are
not finished games. The `-content` targets record the music and video from this
tree's own games. The files are large, so they are not committed.

## What was measured, and where

Every frame rate, speed-up and timing margin in the chip guides was measured
in the Mesen2 emulator. No frame-rate or timing table has been taken on a
console.

MSU-1 sound has a trap there: a game that never starts the sound driver leaves
the console muted, cartridge sound included, and every emulator plays it
anyway. `apu_unmute` fixes that and the build now insists on it
([`104`](104_msu1.md) §9).

## What has run on a real console

One console: a 1992 NTSC SNES (CPU revision 2) with an FXPak Pro flash cart.
"Ran" means a person watched it and it looked right, unless the row says more.

| ROM | firmware | result |
|---|---|---|
| `gsu_demo` | 1.11.2 | ran |
| `gsu_copytest` | sd2snes+ 3.0.1 | ran, and stopped at Test 5 as described below |
| `gsu_m7_demo` | sd2snes+ 3.0.1 | ran. Its scene also ran as Test 1 of `gsu_copytest`: 600 pictures, no fault recorded. An earlier build gave a black screen (below) |
| `msu1_fmv_demo` | 1.11.2 | played to the end at 30 fps; the ROM's own fault counters all read zero (two builds were run; which one the counters came from was not recorded). Nobody reported on its sound, and those builds left the console muted |
| `last_light` | not recorded | picture, and **no sound**: the console was left muted. The fixed build has not run on a console |
| `msu1_demo` | sd2snes+ 3.0.1 | "worked fine"; the report did not mention its video |
| `sa1_demo` | not recorded | "worked great"; no on-screen readings were written down |
| `nightwheel` | - | not run yet ([`nightwheel.md`](nightwheel.md) §6 lists what is new to the console) |
| `sa1_boost_demo` and its plain comparison build | not recorded | ran; no on-screen readings were written down |

Two limits on that table:

- **Which builds.** `gsu_demo`, `gsu_m7_demo` and `gsu_copytest`
  build today to the bytes that ran. `msu1_fmv_demo` and `last_light` do not:
  both have since gained `apu_unmute`. The SA-1 ROMs and
  `msu1_demo` ran as earlier builds: the engine's per-frame HDMA code has
  changed since, and the current builds were checked in the emulator only.
- **One console, one cart, no PAL run.** It says nothing about other machines.

## The channel 5 fault, and how to test your console

An early `gsu_m7_demo` worked in every emulator and gave a black screen on the
console. The cause was a general-purpose DMA on **channel 5**: it never
finishes there, and the console hangs. HDMA on channel 5 is fine. It is not known
whether this is that one console, that cart, or something wider.

The allocator now refuses a general-purpose DMA on channel 5 in every game
([`01`](01_substrate_reference.md), "Erratum: GP-DMA on channel 5").

`gsu_copytest` is the ROM that found it, and it is kept so other people can
run it. It needs a flash cart with SuperFX support:

1. `make gsu_copytest`, then copy `build/gsu_copytest.sfc` to the card.
2. Launch it and do not press anything. It takes under 30 seconds.
3. Read the last line. `ALL 6 TESTS WORKED` means channel 5 is fine on your
   setup. If the screen freezes, the colour and the text name the test; a
   freeze on purple, Test 5, is the fault described here.

A frozen console needs a power cycle. The next launch shows the saved result
and does not run the tests again; delete the ROM's save file to start over.
