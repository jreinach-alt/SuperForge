# The SuperForge FX chip, emulated

SuperForge FX is this project's own 3D coprocessor for the SNES. It draws textured,
depth-buffered triangles into cart RAM from a list the game writes. This folder is the
chip as programs: inside the Mesen2 emulator, and as a reference model in Python that
says what every byte has to be. **To make a game, start at
[`docs/sffx.md`](../../docs/sffx.md)**; you need from here only one command:

    make sffx-core

It fetches Mesen2 at a pinned commit, adds the lockstep patches of
[`vendor/mesen_patches`](../mesen_patches) and the chip, and compiles. It needs git,
clang or g++, make and SDL2 (`tools/setup.sh` installs SDL2). Expect some minutes to half
an hour the first time. The core is a drop-in: every other cartridge behaves as before.

## Licence: not the repository's

**The files of this folder are under the GNU GPL, version 2 or (at your option) any later
version** ([`COPYING`](COPYING)), not under the zlib licence of the rest of the repository.
Mesen2 is under the GPL, version 3; the core you build is both together and so, as a
whole, under version 3. `mesen/sfx_core_edits.patch` also carries lines of Mesen2 as context.

Nothing of this folder goes into a ROM, and no game is built from it: the build does without
it. Tests start the emulator as a separate program, and a few of them, and
`tools/sffx/sweep.py`, load the reference model while they run; the zlib licence allows that.
A game you make with SuperForge FX is yours.

Written for this project from the four specifications in `docs/`. The access times and the
slot patterns in it are measurements we made; no code of a cartridge's firmware is in it.

**What is not here:** the FPGA core that runs the chip on a cartridge.

## What is what

| file | what |
|---|---|
| `build.sh` | builds the emulator core |
| `docs/SPEC_REGS.md` | what the 65816 sees: cart, memory map, registers, detection |
| `docs/SPEC_DL.md` | the display list |
| `docs/SPEC_GP.md` | the geometry processor, the rules for cart RAM, errors, the timing model |
| `docs/SPEC_PIXEL.md` | the pixel rules |
| `ref/` | the reference model: `gp.py`, `chip.py`; `floatref.py`, a floating-point renderer that checks it |
| `gp/default.gp`, `tools/gpasm.py` | the geometry processor's program and its assembler |
| `mesen/src/` | the chip in C++, a port of `ref/`: `SfxGp.cpp`, `SfxPixel.cpp`, and `SfxChip.cpp`, the cartridge |
| `mesen/sfx_core_edits.patch` | the hooks in Mesen2 |
| `mesen/host/` | the C++ without an emulator, with checks for undefined behaviour |
| `tests/`, `demo/`, `snes/` | its tests, their scenes and a small boot program |

`make sffx-chip-test` runs the tests: the C++ and the emulator against the reference, all
512 KB of cart RAM, the counts and the clocks.

## Switches of the emulated chip

Environment variables, read at every start of a job.

| variable | values |
|---|---|
| `SFX_LOG` | a CSV file; gets a line a job: clocks, counts, `error`, `busy_writes`, `slots`, `rom_past` |
| `SFX_DUMP` | a directory; gets `job_NNNNN.sfxj` a job, about 1.1 MB: cart RAM and stores before and after |
| `SFX_DUMP_JOBS` | FIRST-LAST, the jobs to dump, counted from power-on |
| `SFX_SLOTS` | where the chip's memory accesses fit in: `bus` (default), the emulated console's own cycles; or a regular pattern of SPEC_GP section 8, whose clocks equal the reference's; or `none`: every job that asks for memory ends with error 6 |
| `SFX_SLOTS_PER_CYCLE` | for `bus`: 1 or 2 accesses a cycle for each memory. Unset: one, and a second for a memory the cycle does not address |
| `SFX_SLOTS_DMA` | for `bus`: 0 = none during DMA and HDMA |
| `SFX_SLOTS_IDLE` | for `bus`: 0 = none in the 65816's internal cycles |
| `SFX_TEST_NEVER_ENDS` | N: from job N on, a job takes GO and never finishes. For a game's own limit on waiting |

`busy_writes` counts bytes the 65816 wrote to cart RAM while a job ran. `early_writes` and
`early_go` count what it wrote too soon after ABORT, RESET or an error (SPEC_GP section 7).
All three must be 0: the write happens here, but on a cartridge the result is not defined.

## Where the documents are silent

What the emulator does; the cartridge's core does the same.

- GO while BUSY is ignored. RESET or ABORT in the same write acts first.
- LIST may be written while a job runs.
- Write-only and unassigned registers read 0.
- For the 65816 the image repeats at the next power of two; the chip reads 0 past its end.
- Cart RAM powers on random.
- A console reset stops the job and keeps the loaded geometry program.

## What the emulator is not

When in a bus cycle the chip's second access comes is a choice made here, not a measured
number, and an access that just misses its place costs a whole cycle. Keep a margin. A game
that runs here has not run on a console.
