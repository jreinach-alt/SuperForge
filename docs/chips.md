# Which chip do I need?

In the 1990s some cartridges carried a chip of their own to help the console out. Yours can,
too. Most games don't need one. If yours does, this page helps you pick.

> Status: LIVE. The engine models four cartridge chips. Each has its own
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
| **SuperForge FX** (our own) | textured, lit, depth-buffered triangles into cart RAM, 224x144 in 256 colours, 30 pictures a second | you want a 3D world: rooms to walk through, a first-person view, textured objects | [`sffx.md`](sffx.md) |
| **SuperFX** (GSU-2) | a second processor that plots pixels into cart RAM | you want solid 3D shapes in flat colours, or a ROM for the original chip | [`gsu.md`](gsu.md) |
| **SA-1** | a second, faster 65816, cart RAM, and a bitmap-to-tile converter | your update code does not fit the frame, or you draw into a bitmap | [`sa1.md`](sa1.md), [`sa1_boost.md`](sa1_boost.md) |
| **MSU-1** | CD-quality music and a 4 GB data file, streamed from the SD card | you want recorded music or full-motion video | [`104`](104_msu1.md), [`105`](105_msu1_fmv2.md), [`106`](106_last_light.md) |

SuperForge FX, SuperFX and SA-1 are three different boards, and a ROM is one board:
composing two is refused at build time. MSU-1 exists on flash carts and in emulators;
no cartridge from the console's own time carried it. It goes with any of the three.

**Can I play it on hardware?** SuperFX, SA-1 and MSU-1 games run on a flash cart that has
those cores. SuperForge FX is our own design. On an FXPak Pro it needs **a core of its own
(`fpga_sffx.bi3`) and a firmware for the cart that knows it, and neither is published yet**,
so its games run in the emulator that `make sffx-core` builds. On any other cart, firmware
or emulator a game for it says NO SUPERFORGE FX CHIP.

**Which game to copy:** `sffx_room` for SuperForge FX, `gsu_demo` for SuperFX, `sa1_demo`
for SA-1, `msu1_demo` for MSU-1. Each is the smallest that shows a picture made with its chip.

## The showcases

One for each of the older chips. None is a game you can finish; NIGHTWHEEL can be played with.

| rail | what it is | what is live and what is not | build |
|---|---|---|---|
| `alpenglow` | **ALPENGLOW**, SuperFX: a film of 2:49, a mail plane's last flight of the day ([`alpenglow.md`](alpenglow.md)) | The SuperFX draws the solids live, up to 30 pictures a second, and places the sprites. The ground, the sky and the far peaks were painted in advance; they are streamed, turned (the ground), scrolled and coloured live. Cars, lamps, sun and moon are stored art. **The canyon is the exception:** for about 12 s its walls and its ground are finished pictures, drawn in advance and streamed from the ROM; the plane is still drawn live. What happens when is fixed: nobody steers | `make alpenglow` |
| `nightwheel` | **NIGHTWHEEL**, SA-1: a 192-line wheel, its pinion and a moon in a tower the view climbs ([`nightwheel.md`](nightwheel.md)) | Wheel, pinion and moon are turned and scaled live from textures in the ROM. The tower, the keeper, steam and sparks are stored art | `make nightwheel` |
| `last_light` | **LAST LIGHT**, MSU-1: a 70 s racing film, looping ([`106`](106_last_light.md)) | **Nothing is drawn live.** The film was rendered in advance on a PC; the console plays it from the cart | `make last_light` |

`last_light` needs `last_light.msu` (126 MB) and `last_light-1.pcm` (12 MB)
beside the ROM. They come with the release and are not in git.
`make last-light-content` renders them again, in hours.

## The demos

| rail | what it shows | build |
|---|---|---|
| `sffx_room` | SuperForge FX: a small complete game. Walk a room, find ten gems. **The one to copy** | `make sffx-core sffx_room` |
| `sffx_hall` | SuperForge FX: a nave of lanterns, flown freely | `make sffx_hall` |
| `ironworks` | SuperForge FX: **a first-person shooter** in two zones, with sound: ten rooms, two weapons, a key, a boss ([its page](../game/ironworks/README.md)) | `make sffx-core ironworks` |
| `ironworks_tour` | SuperForge FX: two maps of sixteen rooms, a camera ride and free flight | `make ironworks_tour` |
| `warden` | SuperForge FX: a fight with one machine; dodge or take cover | `make warden` |
| `sffx_first` | not a game: SuperForge FX's test on a console, 31 seconds, a result screen | `make sffx_first` |
| `gsu_demo` | up to 24 spinning flat-shaded solids on a background layer | `make gsu_demo` |
| `gsu_m7_demo` | up to 8 solids as sprites over a moving Mode 7 floor | `make gsu_m7_demo` |
| `gsu_copytest` | not a game: a hardware test (below) | `make gsu_copytest` |
| `gsu_msu_proof` | not a game: SuperFX and MSU-1 in one ROM, with a result screen | `make gsu_msu_proof gsu-msu-content` |
| `sa1_demo` | a 128x128 rotozoom drawn by either CPU, so you can compare them | `make sa1_demo` |
| `sa1_boost_demo` | a game's whole update on the SA-1; also builds as a plain cart | `make sa1_boost_demo` |
| `msu1_demo` | looping CD-quality music, and a 224x128 video at 20 fps | `make msu1_demo msu1-content` |
| `msu1_fmv_demo` | a 40 s film, 224x144 in 256 colours at 30 fps, in sync with its music | `make msu1_fmv_demo msu1-fmv-content` |

These are technology demos. They prove the engine drives the chip; they are
not finished games. The `-content` targets record the music and video from this
tree's own games. The files are large, so they are not committed.

## What was measured, and where

Every frame rate, speed-up and timing margin in the chip guides was measured
in the Mesen2 emulator. No frame-rate table has been taken on a
console. ALPENGLOW's film is the exception for timing: every picture was timed
there ([`alpenglow.md`](alpenglow.md) §1).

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
| `last_light` | not recorded | **passed**: picture and sound, today's build. Its first build had a picture and no sound, because the console was left muted ([`104`](104_msu1.md) §9) |
| `msu1_demo` | sd2snes+ 3.0.1 | "worked fine"; the report did not mention its video |
| `sa1_demo` | not recorded | an earlier build ran, and was reported as "worked great". **It had the addressing fault NIGHTWHEEL showed** ([`sa1.md`](sa1.md) §5): on this cart every second image would have been the one before it, which a slow turn hides. The repaired build itself has not run there; its fix is the same shared routine, `sa1_cc1_open`, that NIGHTWHEEL's run confirmed |
| `sffx_first` | our own core | ran twice. 2026-12-24, as md5 `cdd2f36e…`: its flight through the hall at 30 pictures a second, none late; then flown freely with the pad, slowest picture 21.45 ms. 2026-12-25, as `a530bd53…`, which this tree builds: reported as running well; its last screen was not recorded. The cart is an FXPak Pro Rev D |
| `ironworks`, **this tree's build** (md5 `eb9ab8f9…`) | our own core with 128 slots, as `fpga_sffx.bi3` | played on 2026-12-25; picture and play were right. The numbers of its last page were not recorded |
| `ironworks`, an earlier build (md5 `06d150db…`) | the same core, in the chip's old place | played for about eight minutes on 2026-12-25: PLAYED OK. 14,649 pictures at 30 a second; longest 24.56 ms, 1 slow, 0 uploads late, 0 wrong words in the last picture. The uploads ended on the lines the emulator gives for that build, 227 and 33. It had the old cart type, black bands made with HDMA, the aiming mark a little higher and older models of the weapons |
| `gsu_msu_proof` | sd2snes+ 3.0.1 | its result screen said PLAYED OK, with the solids at 60 pictures a second, the music and the data file right. **The film at its end was visibly wrong** (colours, streaks), which none of its counters saw; the cause is not known. Do not play `msu1_fmv2` film on a SuperFX cart |
| `nightwheel` | sd2snes+ 3.0.1 | **watched: the picture is right.** Also read back (2026-12-24): one whole round, 2,431 pictures, none late, no wrong tile, and the emulator's own pixels at all 12 places looked at ([`nightwheel.md`](nightwheel.md) §6). The build read back was the one before today's; today's differs only on a PAL console (when it takes the chip for stopped, and the rate of three sounds). The first build had drawn wheel, pinion and moon broken up; the fault and its cure are confirmed (§10) |
| `alpenglow` | sd2snes+ 3.0.1 | **the final film has not itself run there; the cut just before it was watched** (2026-12-25), and a flicker seen on an earlier cut is gone. The final one differs only in a road's lane lines and a painted lane. The earlier cut ran whole and was read back (2026-12-24): 5,079 of 5,079 pictures, none late. The chip's speed agreed with our simulation of it, and a probe read all of a 2 MB image right ([`alpenglow.md`](alpenglow.md) §1, §4, §5) |
| `sa1_boost_demo` and its plain comparison build | not recorded | ran; no on-screen readings were written down |

**Read back:** the ROM was started over the cart's USB link, and its counts came
back in battery RAM. Those builds differ from the ones they stand for only in
counting and saving.
`sffx_hall`, `sffx_room`, `ironworks_tour` and `warden` have run in the emulator only.

**The very first consoles.** ALPENGLOW, NIGHTWHEEL, LAST LIGHT and the MSU-1 film player copy data beside HDMA. On
the very first SNES consoles (CPU version 1) that can crash. Not tested there; our console
is version 2. `msu1_fmv_demo`'s last page shows the version as `CPU REV`. The SNES development
manual describes the fault; [`105`](105_msu1_fmv2.md) §9 and
[`01`](01_substrate_reference.md) ("Erratum") have the details and list who is exposed.
The SuperForge FX games use no HDMA while they send pictures. That way of doing it has run on
our version 2 console, in `ironworks` and `sffx_first`; on a version 1 it is written after the
manual and not tested.

Two limits on that table:

- **Which builds.** For `alpenglow` and `nightwheel` see their rows. `last_light`, `gsu_demo`, `gsu_m7_demo` and `gsu_copytest`
  build today to the bytes that ran. `sffx_first` and `ironworks`
  ran as the builds of this tree too. Their first builds (`cdd2f36e…`, `06d150db…`) had the chip's old
  cart type `$17` and do not start the chip in today's emulator: a cart of ours is type `$F4` now
  ([`sffx.md`](sffx.md) §2). The others ran as earlier builds.
  `msu1_fmv_demo` has since gained `apu_unmute`; the SA-1 ROMs have the
  addressing fix; they and `msu1_demo` have the engine's newer per-frame HDMA
  code. Those builds were checked in the emulator only.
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
