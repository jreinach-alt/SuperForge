# SPEC_REGS: what the 65816 sees

The cart, the registers, and how a game starts, watches and refuses the chip.
`engine/features/sffx` in this repository does all of it; read this to check it, or to
write another one.

## 1. The cart

The header names the chip, and a cart is ours only if ALL of it agrees:

| at | byte | what |
|---|---|---|
| $FFB2 | "SFXD" | game code |
| $FFBD | $07 | expansion RAM: 128 KB |
| $FFBF | $53 | sub-type |
| $FFD5 | $20 | map mode: LoROM, slow |
| $FFD6 | $F4, or $F5 with a battery | a chip of its own + RAM (+ battery) |

Until 2026-12-25 the type was $17 or $18. Those are another chip's, and a ROM that carries them
is not ours any more, whatever its other bytes say. On the FXPak Pro the chip's core is the file
`/sd2snes/fpga_sffx.bi3`, and the firmware has to know the type.

**Use $F4 for now.** With $F5 the cartridge's firmware takes all 128 KB of cart RAM for the save,
frame stores included, and writes the card all through play. $F5 is for the day the save's size
can be limited to the first 32 KB.

A cartridge or an emulator that does not know the type takes the ROM for a plain LoROM one.
The program then runs, finds no chip (section 4) and says so.


| who | where | what |
|---|---|---|
| 65816 | $C0-$FF:0000-FFFF | the first 4 MB of the image, linear |
| 65816 | $40-$6F:0000-FFFF | the first 3 MB again |
| 65816 | $00-$3F and $80-$BF:8000-FFFF | the first 2 MB, 32 KB a bank (the reset vector is at image offset $7FFC) |
| 65816 | $70-$71:0000-FFFF | cart RAM, 128 KB of the chip's 512 |
| 65816 | $00-$3F and $80-$BF:7000-73FF | the registers (repeated up to $7FFF) |
| 65816 | $00-$3F and $80-$BF:2000-2007 | MSU-1 |
| chip | ROM offsets $000000-$BFFFFF | the whole image, up to 12 MB |
| chip | cart RAM offsets $00000-$7FFFF | all 512 KB |

**65816 code is SlowROM:** the fast bit of MEMSEL is never set. Console and chip share the
ROM, and a FastROM read just behind one of the chip's accesses has too little time.
Time-critical loops can run from WRAM.

## 2. Registers

| address | name | access | meaning |
|---|---|---|---|
| $7000 | CTRL | write | bit 0 GO: start the display list at LIST; bit 1 ABORT; bit 7 RESET |
| $7001 | STATUS | read | bit 0 BUSY, bit 1 FRAME DONE, bit 2 TABLES DONE, bit 6 ERROR. Writing 1 to bit 1 or 2 clears it; GO clears STATUS and ERROR |
| $7002 | ERROR | read | the codes of SPEC_GP section 7 |
| $7004-$7007 | LIST | read, write | pointer to the top display list (SPEC_DL) |
| $7010-$7013 | MULA, MULB | write | two signed 16-bit numbers |
| $7014-$7017 | MULR | read | their signed 32-bit product, free for game code |
| $7020-$702F | PERF | read | what the last finished job took (SPEC_GP section 7) |
| $70F0-$70F3 | ID | read | "SFX" and the interface version, 1 |
| $70F4 | PROBE | read, write | reads back the complement of the last byte written |
| $70F5-$70F7 | BUILD | read | the core's build number and capacity bits |
| $7100-$73FF | | read | $00 |

No register changes because it was read. The chip has no interrupt: poll STATUS from an
interrupt the game already has.

## 3. Starting a picture

1. Build the list in WRAM. Wait until BUSY is clear, with a bound.
2. Copy the list to cart RAM, write LIST, write GO.
3. Poll STATUS. When FRAME DONE is set, upload that frame store.
4. If BUSY is still set after a number of display frames you choose, write ABORT and show
   an error. A chip that never answers must end in words on the screen, not in a hang.

When cart RAM and GO may be written, and when not, is in SPEC_GP sections 5 and 7.

## 4. Detection and refusal

Before anything else touches the chip or cart RAM:

1. read $70F0-$70F3 and expect the ID;
2. write $5A to $70F4 and expect $A5; write $C3 and expect $3C.

Plain memory returns what was written, open bus returns neither, another chip returns its
own registers. If the test fails, show a text screen, and touch neither the registers nor
$70-$71 again.
