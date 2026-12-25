# SPEC_GP: the geometry processor

Contract for the reference model (`ref/`), the emulated chip (`mesen/src`) and the core on the cartridge. Where this text
and `ref/gp.py` disagree, that is a bug in one of them: report it, do not pick one.
Numbers in section 8 are the timing model; everything before it is exact behaviour.

## 1. State

| name | size | notes |
|---|---|---|
| program | 1,024 words x 36 bits | the default image at power-on; PLOAD replaces it (section 6) |
| data | 512 words x 32 bits | word 0 always reads 0; a write to word 0 is discarded |
| pc | 10 bits | wraps modulo 1,024 |
| call stack | 8 return addresses | a 9th nested CALL or a RET on an empty stack halts with error 1 |

A data word is a two's-complement 32-bit integer. **Every result is reduced modulo 2^32**
and then read as signed. There are no flags. GO sets pc = 0 and empties the call stack;
data, the renderer's stores and the colormap keep their contents. RESET stops the
GP, clears data to 0 and clears STATUS and ERROR. **RESET keeps the program that is loaded**, and
so does a reset of the console: only power-on (the core being loaded into the FPGA) and a PLOAD
change it. Store contents after RESET are undefined (the default program never reads a
store word it has not written).

## 2. Instruction word

    35..30  29..21  20..12  11..3  2..0
      op      d       a       b     m

A = data[a]. For the class marked "B" below, B = data[b] when m bit 0 is 0, and the
9-bit field b sign-extended (-256..255) when m bit 0 is 1. Unused fields are written 0
and ignored. An opcode not listed halts with error 1.

| op | name | result |
|---|---|---|
| $00 | HALT | the GP stops; BUSY clears |
| $01 | LI d, i18 | d = fields a:b (a is the high half) sign-extended from 18 bits |
| $02 | LIH d, i18 | d = (fields a:b) << 14, modulo 2^32 |
| $03 $04 | ADD, SUB (B) | A + B, A - B |
| $05 $06 $07 | AND, OR, XOR (B) | bitwise |
| $08 $09 | MIN, MAX (B) | signed |
| $0A $0B $0C | SHL, SHR, SAR (B) | shift count B AND 31; SHR fills with 0, SAR with the sign |
| $0D | ASH (B) | n = B AND 63 as a signed 6-bit number: n >= 0 is SAR by n (32 and over cannot occur), n < 0 is SHL by -n; n = -32 gives 0 |
| $0E | EXT d, a, pos, len | b field = pos + 32 x (len - 1), len 1..16: the len bits of A from bit pos, zero-extended; bits above 31 read 0 |
| $0F | EXTS | the same, sign-extended from the len-th bit |
| $10 | CLZ d, a | leading zeros of A as an unsigned word; 32 for 0 |
| $11 | MUL | (A x B as an exact signed 64-bit product) >> k, arithmetic (floor), low 32 bits. k by m: 0:0, 1:4, 2:8, 3:14, 4:16, 5:24. m = 7: B is the sign-extended field b, k = 0. m = 6 is illegal |
| $12 | DIV | quotient of (A << k) by B, truncated toward zero, k by m: 0:0, 1:16, 2:24, 3:30. The dividend is exact (up to 62 bits). A quotient outside the signed 32-bit range saturates to $7FFFFFFF or $80000000 by its true sign. B = 0 gives $7FFFFFFF when A >= 0, $80000000 when A < 0 |
| $13 | LDX d, base, b | d = data[(field a + data[b]) AND 511] |
| $14 | STX base, b, a | data[(field d + data[b]) AND 511] = A |
| $15 $16 $17 $18 | BEQ, BNE, BLT, BGE (B) | signed compare of A and B; taken: pc = field d + 512 x (m bit 2) |
| $19 $1A | JMP, CALL | pc = field d + 512 x (m bit 2); CALL pushes the address after it |
| $1B | RET | |
| $1C | JMPX a | pc = (field d + 512 x (m bit 2) + A) AND 1023 |
| $1D | ROMW d, a | d = the 16-bit little-endian word at ROM offset A AND $FFFFFE, zero-extended |
| $1E | ROMS d, a | the same, sign-extended |
| $1F | ROMD d, a | the 32-bit little-endian value at A AND $FFFFFE (two word reads, low word first) |
| $20 | RAMR d, a | d = the cart RAM byte at A AND $7FFFF, zero-extended |
| $21 | RAMW a, b | the cart RAM byte at A AND $7FFFF = data[b] AND $FF |
| $22 | IN d, port, a | read a port; index I = A >> (10 x (m AND 3)), logical |
| $23 | OUT port, a, b | write a port; the same index; the value is data[b], or the sign-extended field b when m bit 2 is 1 |
| $24 | SPAN a | step one active triangle and push its span (section 4) |
| $25 | - | reserved for PLANE; until it is defined it halts with error 1 like any unlisted opcode |

ROMW, ROMS, ROMD, RAMR and RAMW with m bit 0 = 1 also write A + (2, 2, 4, 1, 1) back to
word a. The write-back happens before d is written, so d = a keeps the loaded value. A
write-back to word 0 is discarded. ROM offsets past
the end of the loaded image read 0 in the models only. On the card they read whatever the
memory holds there: **content must not rely on it**, neither on the 0 nor on any other value.

## 3. Ports

The port number is the 9-bit field b (IN) or d (OUT): 16 x space + word.

| space | name | access | index I |
|---|---|---|---|
| 0 | ACT.w | read, write | active table word [(I AND 127) x 16 + w] |
| 1 | VTX.w, w = 0..2 | read, write | vertex store [I AND 1023], word w. 768 vertices exist; 768 to 1,023 read 0 and a write there is discarded |
| 2 | TRI | read, write | triangle store [I AND 511] |
| 3 | LNK | read, write | line/link store [I AND 511], 18 bits, zero-extended |
| 4 | CMAP | write | colormap [I AND 4095] = value AND $FF |
| 5 | CTL.w | see below | not used |
| 6 | ACTX | read, write | active table word [I AND 2047] |

The stores are 36 bits wide where the memory is; the GP reads and writes bits 31..0 and
bits 35..32 are written 0. A read of a write-only port or an unused number gives 0; a
write to a read-only or unused one does nothing.

| CTL word | name | direction | meaning |
|---|---|---|---|
| 0 | ERR | write | raise ERROR = value AND 15. The first error of a job is kept; STATUS bit 6 is set |
| 1 | LIST | read | the LIST register |
| 2 | LBEG | write | start line y = value. **Blocks** until line y-2 has left the resolve stage |
| 3 | LEND | write | every span of the current line has been pushed |
| 4 | PIC | write | W/8 in bits 5..0, H/8 in 13..8, layout in 17..16 |
| 5 | FBASE | write | cart RAM offset of the frame store |
| 6 | SYNC | read | **blocks** until every started line is in cart RAM; reads 0 |
| 7 | DONE | write | bit 0 sets FRAME DONE, bit 1 sets TABLES DONE |
| 8 | NSUB | write | PERF: triangles submitted |
| 9 | NKEPT | write | PERF: kept |
| 10 | NDROP | write | PERF: dropped for lack of space |
| 11 | NPEAK | write | PERF: peak active |
| 12 | PLOAD | write | load the program from the ROM offset and restart (section 6) |

## 4. SPAN

One instruction does the whole per-line step of a triangle, because it runs about ten
thousand times a picture. V = data[a]; slot = V AND 127; cutout = V bit 9. With T[w] the
slot's active words (layout in SPEC_PIXEL section 3):

    xl = T[12];  T[12] = xl + T[13]
    xr = T[14];  T[14] = xr + T[15]
    q  = T[10];  T[10] = q + T[11]
    xs = max(0, xl >> 16);   xe = min(W, xr >> 16)          (arithmetic shifts)
    if xs < xe:  push (slot, xs, xe - 1, q + xs x T[9])      (modulo 2^32)

Opaque spans go to the span engine's queue (4 entries; SPAN blocks while it is full).
Cutout spans go to the current line's cutout list: 32 entries, two words each, kept in
the triangle store at 384 + 64 x (y AND 1) + 2n: word 0 = slot + (xs << 8) + ((xe-1) << 16),
word 1 = the q value. A 33rd cutout span on a line is dropped and raises error 5.

## 5. Rules the program must keep

- ACT words 0..9 of a slot are read by the resolve stage. After the last line y on which a
  slot pushed a span, they may be rewritten only after LBEG(y+2) has returned.
- LBEG and LEND alternate, with y = 0, 1, .. H-1. SYNC comes after the last LEND.
- Between LBEG(0) and SYNC the program does not touch ROM or cart RAM. (The memory
  clients then never compete inside the chip.)
- The reference model checks these and stops with an exception if one is broken.
- **A program reads SYNC before it HALTs** once it has begun a picture. A HALT without it can end
  the job with no error while a byte of the frame store is still on its way, and no wait rule
  for the 65816 covers that (section 7). This is a rule for authors of programs of their own;
  the models do not check it. The default program keeps it: errors 3, 4 and 5 run on to the
  normal end of the picture, and error 2 and a bad command stop it outside a picture.
- **A program ends.** One that loops without asking for memory holds BUSY until the 65816 writes
  ABORT: error 6 watches requests for memory, not the program, and there is no other watchdog.
  This too is a rule for authors, not checked by the chip.

And the rules for the 65816, which no program can check:

- **The 65816 writes cart RAM only while BUSY is clear.** Reading it is free at any time. A
  write between GO and the end of the job, by the CPU or by DMA, breaks the rule; what the
  frame store and the job then hold is not specified. The models report it as a count of
  bytes written while busy (the reference: `busy_writes`, from the writes it is given); it is
  not visible to the 65816 and changes no register.
- **After it writes ABORT or RESET to CTRL, and after any job that ended with an error, whatever
  the code, it also waits ABORT_WAIT = 256 chip clocks** before it writes cart RAM: a write of
  the chip's may still be on its way (section 7 has the rule in full).
- **It does not write GO either within ABORT_WAIT of those same three moments** (section 7).
- **It keeps its own limit on how long BUSY may last**, in display frames, and writes ABORT when
  that has passed (SPEC_REGS section 3): the only way out of a program that does not end.

## 6. PLOAD

The GP stops; 1,024 program words are read from ROM, each as three 16-bit little-endian
words w0, w1, w2: instruction = w0 + (w1 << 16) + ((w2 AND 15) << 32). Execution then
restarts at pc 0 with the call stack empty. data word 511 is set to 1 so the new program
can tell a reload from GO; GO sets it to 0.

There is no second copy of the default program in the chip. A game that loads a program of its
own and wants the default one back carries the default image in its ROM too, and must expect
its own program still in place after a reset of the console. A job cut short in the middle of a
PLOAD (ABORT, RESET, error 6) leaves a mixture of both programs that only power-on or a PLOAD
repairs, and that no program is left to ask for: never abort such a job.

## 7. Error codes

0 none, 1 bad command or instruction, 2 bad pointer, 3 triangle store full, 4 vertex
store full, 5 active table or cutout list full, 6 memory timeout.

**Error 6.** The chip sees the end of an access (ready), not its slot. If the access that a
request asked for is not over 2^21 clocks (24.4 ms) after the request, the job ends there. In
slots: a slot at clock g serves a request made at clock t if g + 10 <= t + 2^21 for the ROM, g + 8 <=
t + 2^21 for cart RAM. A slot later than that, though still before the deadline, comes too late:
it is not counted in PERF, and the job ends at t + 2^21 all the same. The error is raised (as
always, an earlier one is kept), the GP and the pixel stages stop, BUSY clears, and FRAME DONE and
TABLES DONE are not set by it. The PERF counts are those the program had reported (0 before the
end of a picture). If several requests wait, the one that reaches its 2^21 clocks first ends the
job. What had been written to cart RAM stays; when a picture was being rendered, how
much of it was written is not specified (the reference works a line at a time). The next GO is
served normally. No slot pattern of section 8 comes near the bound.

The bound holds for **every request for memory, whoever makes it**: the geometry program (PLOAD
included), the texture stage, the frame store. The count starts at the clock in which the request
is first made, whether or not the memory can take it then. In particular a request of a new job
that has to wait behind an access left over from an earlier job is counted **from its own first
clock**, not from the end of the leftover, so a memory that never answers ends every job that
asks for it, one after the other. It is a bound on requests and nothing else: it is no watchdog
for a program that loops without touching memory (section 5).

(The reference works out all stores of a line before any fetch of the next line, though in time
they overlap, and names the first failure it meets, not the earliest. When both memories stop during a picture
within about a line of each other it can therefore end the job later than this section
says, by up to some 1,700 clocks in the cases tried. With one memory stopped, or outside a
picture, its clock is exact.)

**ABORT** stops the job at once. BUSY clears, the DONE bits and ERROR stay as they are, PERF keeps the
last job that ended by itself. Bytes already written stay. RESET (section 1) does the same and clears
data, STATUS and ERROR. GO in the same write as either is taken after it, but the
65816 must not use that (see "GO after a stop" below); GO alone while BUSY is
ignored. (The reference runs jobs whole and has no ABORT.)

**A request that outlives its job.** The cartridge logic around the chip (here: the shell) cannot be told to drop a request. One that was already
made when the job was stopped is served when a slot comes. A read is thrown away. A
**write lands: at most one byte of cart RAM changes after BUSY has cleared**, at the address the job
had asked for. It lands before any access of the next job, whose first request to the same
memory waits for it: the clocks of a job started in that time are not specified, its results are.

**ABORT_WAIT = 256 chip clocks** (64 master clocks, 3 microseconds). The 65816 must not write cart
RAM, by the CPU or by DMA, for that long after any of these:

- (a) its write of ABORT to CTRL, from the end of that write;
- (b) its write of RESET to CTRL, from the end of that write;
- (c) its first read of a STATUS that reports an error, **whatever the code**, from that read.
  Before that read it must not write cart RAM either. When the job stopped does not matter
  and gives no bound: with error 6 for want of a cart RAM slot, the slots are exactly what
  failed. The read shows that the console's clock runs, so slots come again.

RESET can leave a late byte exactly as ABORT can. The rule covers every error because the first
one is kept: a job that ran out of a store and then timed out reports 3, 4 or 5, and the 65816
never sees the 6. Derivation, from the stop: 1 clock for a last request to be on the wire, 192 for
the longest stretch without a cart RAM slot (the refresh pause during DMA from cart RAM,
found in simulation), 8 for the access, and 2 more when the stop is a 65816 write to CTRL: at most 203,
rounded up. Reading cart RAM needs no wait beyond that one byte.

**GO after a stop.** The 65816 must not write GO either within ABORT_WAIT, 256 chip clocks, of the same
three moments: its write of ABORT, its write of RESET, its first read of an error. The reason is
another one: a job that was stopped early leaves the line buffers to be wiped, and that takes
256 clocks. A program that draws at once could otherwise start before the wipe has ended. The
circuit holds such a GO until the wipe is over, so the job is served, but its clock count is
not specified. The emulator flags it as early_go. (The reference starts every job with clean
line buffers and does not check this.)

**Which jobs can leave an access behind.** ABORT and RESET; error 6; an instruction that halts
with error 1 while a picture is being rendered; and a HALT reached without reading SYNC. Each
can leave one cart RAM access waiting, which the shell serves at its next slot. A program that
has read SYNC after its last LEND, or renders nothing, and then HALTs leaves nothing. The last
of the four ends with no error, so no wait of the 65816's covers it: hence the rule for
programs in section 5, **SYNC before HALT**.

(The reference: job.late_write is the byte still to land after error 6. Told when the 65816 first
read STATUS, it counts in job.early_writes the bytes written too early after a job with an error,
case (c). It runs jobs whole, without ABORT or RESET in the middle, so it cannot check (a) and (b),
and it does not model an access left behind by error 1 or by a HALT without SYNC.)

PERF registers (SPEC_REGS section 2), little-endian, of the last finished job: $7020 clocks / 16
(24 bits), $7023 peak active (8), $7024 submitted, $7026 kept, $7028 dropped (16 each), $702A
ROM grants used, $702D cart RAM grants used (24 each). Counts that do not fit saturate.
GO clears STATUS and ERROR. Only the clocks and the time a grant is used may differ between
implementations; the numbers of grants used are part of the contract.

## 8. Timing model

Chip clock 85.867 MHz, 4 clocks per console master clock. Hardware may be faster than
this, never slower.

| instruction | clocks |
|---|---|
| all not listed | 3 |
| LDX, STX, IN from every port | 4 |
| MUL | 5 |
| DIV, k = 0 / 16 / 24 / 30 | 36 / 52 / 60 / 66 |
| SPAN | 14, plus the wait for a queue entry |
| ROMW, ROMS | 3, wait for a ROM grant, 10 |
| ROMD | 3, then twice (wait for a grant, 10) |
| RAMR, RAMW | 3, wait for a cart RAM grant, 8 |
| IN SYNC / OUT LBEG | 4 / 3, plus the wait |
| PLOAD | 3,072 ROM reads |

**Requests.** The ROM's 10 clocks and the cart RAM's 8 count from the slot to the first clock
after ready has returned. That clock is the earliest one on which the same client can raise
its next request, and the pixel clients do so: their next address (and byte) is in a
register before the current access ends. A request is never raised while an access is in
flight. A slot is an event: it goes to a request already waiting, or it is lost. The
GP's own requests come 3 clocks into the next instruction, as the table says.

**Slots.** Time is counted in chip clocks from GO, which is placed at the start of a console
scanline: line 0 of a display frame unless said otherwise. A scanline is 5,456 clocks, a
display frame 262 of them. The console makes one bus cycle every 32 clocks at 0, 32, ..
2,112, pauses for memory refresh from 2,144 to 2,303, and continues at 2,304, 2,336, ..
5,408: 165 cycles a line. A cycle gives each memory no, one or two slots: the first at its
start, the second 16 clocks later. An access takes the first unused slot at or after its
request; **a cart RAM write takes the first one after it**. A slot that opens in the very clock
in which the write is requested is lost to it (and to everyone), because the shell starts a read from
the request itself and a write only from the request it latched the clock before. This holds for
RAMW and for the bytes of the frame store. What a cycle gives is the slot **pattern**, one of:

| pattern | ROM and cart RAM slots a cycle | a display frame |
|---|---|---|
| **console** (the default) | code in SlowROM: 1 and 2. DMA from cart RAM: 2 and 1 | 59,614 and 70,076 |
| console-wram | code in WRAM: 2 and 2. DMA as above | 86,460 and 70,076 |
| floor | 1 and 1 | 43,230 and 43,230 |
| floor-2 | 2 and 2 | 86,460 each |
| floor-no-dma | none before clock 524,321 of the frame (96.1 lines), then 1 and 1 | 27,372 each |

The DMA of the first two is mode A's upload, a byte a cycle: 5,632 cycles from line 1, 5,632
from line 185, 5,120 from line 226 (a window runs on through whole lines of 165 cycles).

The rates by kind of cycle were measured in a simulation of the cartridge's unmodified logic
around a chip that never stops asking; the regular grid is this document's. The
console pattern leaves out what that simulation also found and a program cannot rely on: code in
ROM also makes WRAM and internal cycles (1.18 ROM slots a cycle, not 1), and HDMA takes 8
cycles of a picture line. So it gives 11 % fewer ROM slots and 2 % fewer cart RAM slots than
the simulated display frame. Code in FastROM is not among the patterns: 65816 code of a game
for this chip is SlowROM (SPEC_REGS section 1). The floor is the pattern in which clock counts are compared between implementations.

The pixel pipelines' timing is in SPEC_PIXEL section 8.

## 9. Measured on the reference model

Revision 2 of the contract, by tests/report.py, demo/hall.py and demo/full.py, with the timing of
section 8: model time, not measured on a console. "Hall" is the first scene, 240
pictures. "Full" is the same hall drawn with more detail:
three pictures that keep exactly 368 triangles, with 635 to 679 vertices and 121 to 128 active;
each started on console lines 0, 41 and 185.

| | value |
|---|---|
| program size | 1,004 of 1,024 words, 410 of 512 data words (1,002 before) |
| a vertex | 84 instructions, 518 clocks |
| a submitted triangle | 71, 286 (full); 91, 348 when all are kept (grid) |
| a clipped triangle, on top | about 880, 3,190 clocks |
| a setup | 261 to 266 instructions, 1,052 to 1,083 clocks |
| a line step | 7.6 instructions, 35 clocks |

| ms a picture (33.3 available) | console, the default | floor |
|---|---|---|
| hall: mean, worst of 240 | **19.5, 23.3** | 21.7, 25.1 |
| full, as a first picture (colormap loaded): mean, worst | **26.1, 27.3** | 28.1, 28.6 |
| full, following pictures | 25.2, 26.3 | 27.3, 27.8 |
| full with the simulation's recorded slots, first / following | 25.0, 25.6 / 24.2, 24.9 | - |
| a grid of 368 triangles and 216 vertices | 17.7 | 20.0 |
| full, console-wram / floor-2 / floor-no-dma, mean | 23.5 / 22.4 / 46.4 | |

In the default pattern about half of a full picture is the scene phase (12.3 to 13.9 ms, of
that 8 ms vertices). IN at 4 clocks costs the hall 0.1 ms. On twelve hall pictures the
console pattern gives 19.7 ms where the simulation's recorded slots give 18.6 to 19.1: it errs on
the slow side by 3 to 6 %.

**Stores.** The hall keeps 107 to 270 triangles, 218 to 504 vertices, 36 to 106 active. In
**full pictures of this scene the active table fills first**, not the vertex store. Of eight
hall pictures that could be drawn with exactly 368 stored triangles, five wanted 131 to 140
slots on one line (all within 768 vertices) and lost 3 to 17 triangles with error 5. A view
down a long room, where everything far away meets on the lines at the horizon, is the bad case.
Content should watch PERF's peak active as closely as its triangle count. A triangle lost
this way is in both the kept and the dropped count, because it had been stored.

**Texture precision** (floors with near = 1). Against exact planes through the same stored
vertices the arithmetic is within 0.12 texel up to z/near = 1,000 and within 1.3 texels up to
4,000. No per-triangle scale is needed. What dominates is the snapping of vertices to 1/16
pixel where a pixel covers many texels: against the floating-point renderer 98.6 to 100 % of
pixels are within one texel at 128 texels a floor segment, 85 to 89 % at 700. The aim
was 99.5 %: the first misses it in one of three cases, the second in all;
the room scenes of the test suite pass it. Without mip-mapping such surfaces shimmer
anyway: content should keep to about one texel a pixel.
