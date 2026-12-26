# 105 — MSU-1 FMV v2: 8bpp video in a forced-blank letterbox, in sync

v1 (docs/104 §5) streams a 224×128, 4bpp, 90-colour picture at 20 fps inside
the ordinary VBlank. v2 is the item its §10.1 left open: a **224×144, 8bpp,
256-colour picture at 30 fps (25 on PAL), in a forced-blank letterbox, with
its soundtrack in sync**. It is three pieces:

| piece | what | where |
|---|---|---|
| `blank_bands` | the letterbox: a scene owns black bands above and below its picture, declared to the allocator, never written behind `scene_mgr`'s back | `engine/features/blank_bands/` |
| `msu1_fmv2` | the stream: 32 KB a frame off the MSU-1 data port through three windows a display frame, double-buffered, soundtrack started on frame 0 | `engine/features/msu1_fmv2/` |
| `msu1_fmv_demo` | the rail: a ~40 s film of this tree's own rails with a title card, an end card and its music | `game/msu1_fmv_demo/` |

The encoder is `tools/msu1_video8.py` (CLI: `tools/gen_msu1.py fixtures8`),
the film `tools/gen_msu1_fmv_content.py` (`make msu1-fmv-content`).

## 1. What a game gets

- `mfv2_arm` (scene enter): both tilemaps, the blank tile, CGRAM black,
  mode 3 with BG1 alone, the letterbox gate, and the header probe for this
  console's region. `mfv2_play` starts the stream; A's bits:
  `MFV2_PLAY_AUDIO` (start the cued soundtrack with frame 0) and
  `MFV2_PLAY_SLOW` (the slow stream, §4). `ES_FV2_STATE` reads IDLE / SEEK /
  RUN / DONE (the last frame is held) / RESYNC (a re-seek is due, §9).
  `mfv2_nmi` goes in the NMI hook, `mfv2_irq` on the IRQ vector
  (`SF_IRQ_VECTOR`), armed with `irq_arm_v` at line 185 by post-switch scene
  code (a switch restores NMITIMEN after enter). `mfv2_stop` stops the
  stream (before a re-cue); `mfv2_at_boundary` (Z) says a restart now would
  not leave the shown buffer half-written (nothing of the hidden frame is
  in the shared region yet); `mfv2_disarm` goes in the
  scene's EXIT: the stream OFF and the band IRQ disarmed (`irq_disarm`:
  VTIME = 511, never reached, and TIMEUP acknowledged), so no band window
  can fire in the next scene (audit-1 F6).
- `ES_FV2_DIAG` (36 B) carries the checks a console run reads (§9): the
  short transfers (count, window code, DAS left, frame), sequence-word
  mismatches (count, the last word read), late flips, re-seeks, overruns,
  and the top-band steps the late-start guard skipped (count, line; §4).
- `msu1_cue` / `msu1_go` (`engine/features/msu1/msu1_av.asm`): load a track
  and wait it out (main thread), then start it with one register write at a
  chosen instant. The split is what makes sync possible: the blocking part
  is done before the film, the instant is the film's.

## 2. Geometry

224×144 at 8:7 pixels is 16:9 (224 × 8/7 = 256; 256/144 = 16/9). 28×18 =
504 tiles of 64 B, mode 3 BG1, a 256-colour palette **per frame**:

```
content line   0- 39   top band      forced blank      40 lines
              40-183   the picture   BG1, mode 3      144 lines
             184-223   bottom band   forced blank      40 lines
              VBlank   (NTSC 225-261, PAL 225-311)
columns 16-239 picture; 0-15 and 240-255 the blank tile (black)
```

Lines blanked: 80 of the 224 shown (36 %). The picture is placed by its
tilemap (rows 5-22, columns 2-29, BG1VOFS = -1); every other cell names a
zeroed tile, so nothing outside the window is ever drawn.

## 3. The letterbox, declared

INIDISP belongs to `scene_mgr` (`sm_display`): it commits brightness and
forced blank every NMI, and fades run through that shadow. A letterbox has
to drive INIDISP per scanline, so a rail cannot just write it. Two
declarations make the band an engine feature instead:

- **`HdmaClaim.gate_of`** — `blank_bands`' INIDISP channel is an *active,
  indirect* HDMA, **BBAD $FF, transfer pattern 1** (each transfer writes
  `$21FF` — no register — then `$2100`), whose table is
  `[40 → $8F,$8F] [72 → pair] [72 → pair] [127 → $8F,$8F] [0]`: forced
  blank, then a POINTER to the pair `ES_SM_GATE_PAIR` for the picture
  lines, then forced blank to the frame's end. The pair is two bytes of DP
  that **scene_mgr itself** writes `[v, v]` in the same breath as its
  commit of `v` to `$2100` (and zeroes at `sm_init`, with the shadow it
  mirrors); the allocator places it only when a composition gates INIDISP,
  and every line of it in scene_mgr is under `.ifdef`, so no other ROM
  moves. The owner's value — its brightness, its fades — reaches every
  shown line, exactly as committed to INIDISP that VBlank, and scene_mgr
  stays the only writer of brightness.

  Why that shape (audit-1 F1): on the 5A22 version 2 ("S-CPU-A"), "a
  recent HDMA transfer to/from INIDISP (Meaning that BBADn is set to zero
  $00) can make a DMA transfer fail. Nothing will happen and the DMA size
  registers (DASnL, DASnH) will be unchanged." The workaround: "Set BBADn to
  $ff instead, and set the transfer pattern to 1. This will cause HDMA to
  write to $21ff (nothing) and then $2100 (INIDISP). Both bytes should be
  set to the same value to prevent the INIDISP early read bug." (SNESdev
  wiki, *Errata*.) **Every entry's two bytes are equal**: the bands' ($8F,
  $8F, a ROM word) and the picture's (`[v, v]`, the owner's pair). Equal
  bytes are the workaround's own countermeasure for a second, PPU-side
  glitch on every revision: the PPU "erroneously latches the data-bus too
  early during a write to INIDISP" (undisbeliever's INIDISP page), so for
  about a dot INIDISP holds the byte the `$21FF` write left on the bus.
  (Until remediation 2 the picture pair was (nmi_ready, shadow), which let
  INIDISP read `$00`/`$01` for that dot at lines 40 and 112 — audit-2
  §3.1.) `tests/test_msu1_fmv_demo.py` reads the gate's table in WRAM and
  the two bytes behind every pointer, at every park through the fade-in,
  the film and the fade-out. The allocator refuses a `$00`-BBAD gate behind
  band transfers (`check_blank_bands`, citing the erratum).

  Why `$8F`, not `$80` (audit-1 F12): the same page — brightness changes
  are "not instant ... on a 1-chip SNES it may be a gradual fade that takes
  72 pixels or more", and it recommends forcing blank with `$8F` (or `$80`
  ORed with the brightness). At full brightness the picture's first line
  starts at the level the band carried.
- **`RegClaim.gates`** — the owner's consent: `sm_display` declares
  `gates = ["INIDISP"]`. The allocator (`check_reg_ownership`) accepts a gate
  only if it names an owner composed into the scene, the owner consents for
  every register the gate drives, and there is ONE gate per register per
  scene. Every other transfer on an owned port still refuses.

And a phase for what runs inside the bands:

- **`phase = "blank"`** — GP-DMA fired from a scanline IRQ inside the
  forced-blank bands. May read the MSU-1 data port (`source = "msu1_data"`),
  shares channels and registers with the VBlank queue (both are serialised
  GP-DMA), and may **not** share a channel number with any active-phase HDMA
  claim, whatever the bands: an HDMA channel's state is live on every line
  (fullsnes: do not use channels for GP-DMA that are enabled in HDMAEN).
  VERIFY re-checks it on the emitted map.
- **the kit** (`check_blank_bands`, audit-1 F4/F5) — a scene holding a
  blank-phase claim must also compose exactly one INIDISP gate (in the
  erratum shape above), the scanline timer's owner (`HVIRQ`, the `irq`
  feature), and a **band budget**: `[claims.dma] blank_bytes_per_frame` +
  `blank_lines_per_frame` in the owning feature, checked against
  `substrate.toml`'s measured `frame.ntsc.band_bytes_per_line = 156`
  (5,632 B over lines 185→221). `msu1_fmv2` declares 11,776 B in 78 lines
  (capacity 12,168 B) and asserts both numbers against its own constants.
  Each missing piece refuses with its own sentence; band bytes without a
  band claim refuse too.

`tests/test_blank_bands_claim.py` holds the declarations to this (29
tests). Every other rail's ROM and emitted include is byte-identical with
them in, except the two that link `irq.asm` (it gained `irq_disarm`).

## 4. Bandwidth (NTSC and PAL)

A record is 32,768 B: tiles 0-343 (22,016 B), tiles 344-503 (10,240 B), the
palette (512 B). Two display frames a video frame, three windows each:

| window | when | bytes | lines used (measured, NTSC = PAL) |
|---|---|---|---|
| W1 | bottom band, IRQ at line 185 | 5,632 | 185 → 221 (36) |
| W2 | VBlank, NMI hook | 5,120 | ~226 → 257 (31) |
| W3 | top band, IRQ at line 1 | 5,632 (or 5,120 + seq word + palette 510 + flip) | 1 → 37 / 39 |
| **display frame** | | **16,384** | |
| **video frame** | 2 display frames | **32,768** | |

| | NTSC | PAL |
|---|---|---|
| display rate | 60.0988 Hz | 50.0070 Hz |
| video rate | 30.049 fps | 25.0035 fps |
| data rate | 984,650 B/s | 819,316 B/s |
| + audio (44.1 kHz stereo) | 176,400 B/s | 176,400 B/s |
| blank lines a frame (bands + VBlank) | 40 + 37 + 40 = 117 | 40 + 87 + 40 = 167 |
| DMA rate per blank line | ~160 B measured (165.5 theoretical: (1364 − 40) / 8) | same |
| capacity used | 16,384 of ~19,300 B (85 %) | 16,384 of ~27,600 B (59 %) |

**Where W3 really starts** (audit-2 N2, remediation 2). W3 cannot start
before the NMI has returned: an IRQ that comes due while the NMI handler
runs waits for its `rti`. Until remediation 2 the VBlank transfer shared
channel 0 with the gate, so scene_mgr re-armed the whole 128-B HDMA
register shadow (an MVN) after it — and that ran past line 0: the NMI's
last write (HDMAEN) landed on **line 1, H≈746**, and W3 entered on line 2.
Now the VBlank transfer is `own_channel` (channel 1, never an HDMA
channel), the allocator emits `ES_SM_HDMA_REARM_BYTES = 16` and scene_mgr
re-arms only the gate's channel with unrolled word moves (the mechanism the
SuperFX v2 remediation introduced, ported unchanged). The allocator keeps
an `own_channel` claim above the re-arm span of EVERY scene — re-placing
it above the last HDMA channel of any scene, refusing a pin inside the span
(the SuperFX lane's audit-2 N1) — and `msu1_fmv2.asm` asserts its channel
is above the span at build time. A vblank claim that is NOT `own_channel`,
anywhere in a composition with an INIDISP gate, is now refused by the
allocator (audit-3 R3; it was a `.warning` that said "the film still
plays", which was wrong: with the whole-block re-arm back, the bands start
past their first lines and the gated scene stays black). Its transfers
write DMAP/BBAD/A1T/A1B/DAS every time regardless, so no register is ever
assumed to survive an NMI.

**What the short re-arm writes** (audit-3 R1, engine-wide). An HDMA
channel's registers are two kinds: its CONFIGURATION — DMAP, BBAD, A1T,
A1B (bytes 0-4) and the indirect bank DASB (byte 7) — and its WORKING
STATE — the indirect address DAS (5-6), the table address A2A (8-9) and
the line counter NLTR (10), which the PPU loads itself at HDMA init (line
0) and advances every line. Remediation 2 re-armed bytes 0-7; the shadow
holds $0000 at 5-6, and an NMI that ran past line 0 wrote that over the
gate's live indirect address: the gate wrote INIDISP from the wrong bytes,
lit a band, the band's VRAM writes were dropped and the picture tore (448-
576 B of extra NMI work). The re-arm now writes configuration only (bytes
0-4 and 7 of each channel in the span): before line 0 that is everything
init needs, after it nothing running is touched. That rule then broke the
seam-IRQ pairs (audit-4 N1/N2), whose mid-frame GP-DMA needs DAS back every
frame, and the full MVN copy that compositions with no `own_channel` claim
still used rewrote A2A/NLTR mid-frame (audit-4 N3). **The engine now has one
re-arm rule for every composition** (docs/01 "The per-frame re-arm",
scene_mgr.asm sm_nmi_core): configuration always, DAS too unless the
channel is indirect HDMA somewhere (the gate is: its DAS is spared), A2A and
NLTR never, and only channels with an active claim. The gate refusal above
stays for a different reason: a non-own vblank claim can still time-share
an HDMA channel when the pool is full.

**A channel enabled on an overrunning NMI** (audit-4 N6). HDMAEN is written
at the end of the re-arm. A bit GAINED there on an NMI that ended past line
0 — a scene's first armed frame — starts that channel mid-frame from
whatever A2A/NLTR it last held (fullsnes "Starting HDMA midframe"): one
frame from stale state, then line 0's init owns it. The film only gains its
bits on a scene's first armed frame; whether that frame can overrun line 0
is not measured (the sweeps run on a playing film).

**When the VBlank window misses VBlank** (audit-3). Extra NMI work AHEAD of
the film's hook pushes W2 toward line 0. Line 0's first HBlank opens the
gate, so a W2 still running then loses its last bytes to a drawn line with
DAS still 0 — nothing in the stream sees it (the sweep found the last 14 B
of the exclusive chunk and 2 B of the shared pair gone). Every window now
latches its end line, and a VBlank window that ended on a drawn line (or
a top-band window that ended on or past line 40) is a FAIL — counted, the
stream re-seeks, the picture fails closed exactly as for a skipped step. Measured with
breakpoints on the `$420C` write, mid-film: **line 258, H≈1184** — the NMI
now ends ~3.1 lines before line 0 and ~4.1 before the top IRQ, and W3
enters on **line 1** (`ES_FV2_DIAG`+14, every frame of 2,200 parks).

**Margins** (measured in Mesen2 on the real film, 2,200 parks a mode, and
at every window of the fixture film; the end line is the V counter latched
after the transfer — for the flip, after the picture registers are
written):

| window | ends | must end by | margin |
|---|---|---|---|
| W1 | line 221 (slow 209) | 224 (VBlank) | 3 lines (~470 B) |
| W2 | line 257; the NMI's last write line 258 | 262 (HDMA init, line 0) | ~3 lines |
| W3, no flip | line 37 | line 40 (the gate opens; line 41 is the picture's first fetch) | 3 lines |
| W3 + flip | line 39 | line 40 | **1 line clean, the 2nd fails** |

Measured by moving the top IRQ in the running ROM mid-film (`late` probe;
the ROM's own guard reports what it skips): entered on line 2, every flip
ends on line 40 and every picture is exact; entered on line 3, 4 or 5, the
flip could no longer make line 40, and the guard skips it (below) — no
mixed picture at any line. So the flip still has one line of IRQ lateness
to spare, as before.

**Extra NMI work, measured** (audit-3 R2; this replaces a "~4 lines"
estimate). `tools/nmi_overrun_probe.py` adds N bytes of GP-DMA ahead of the
game's NMI in the running ROM (`test_extra_nmi_work_across_line_0_never_
tears`, 0-1,216 B): up to **576 B** (+ the probe's ~390 mc of setup, 4,996
mc ≈ 3.7 lines; the NMI then ends on line 1) every frame plays and every
picture is exact; from **592 B** W2 misses VBlank, every frame fails (FAILS
on the status screen) and the screen holds the last whole picture or black
until the work stops — never a torn or mixed picture at any load. A
544-B OAM DMA is NOT admitted beside the film (audit-4 N5: this read
"fits"; with a second transfer's arm cost it is over the budget). The film
declares the measurement to the allocator (`vblank_cpu_mc` in its
`[claims.dma]`): the VBlank budget charges a feature's NMI CPU time beside
its DMA bytes, and scene_mgr's own core + re-arm time separately (107 B for
this ROM), so the film's figure is the rest of the measured NMI CPU (804 mc)
plus one scanline of margin — 2,168 mc. The most VBlank DMA the allocator
admits beside the film is then 326 B in one more queued transfer (3,632 mc
with its arm cost), a whole line inside the measured 4,996 mc. Work AFTER the NMI instead holds
the top IRQ off — the late start the guard below catches (the same test's
tail phase).

**The late-start guard.** Nothing in the stream can see a transfer that
ran into the picture: the DMA still completes (DAS 0), the PPU just drops
the VRAM/CGRAM writes it gets in a drawn line (audit-2: line 5 → picture
rows 72-79 wrong on both display frames). So before each top-band step —
the tile transfer, the palette, the show — the CPU reads the V counter
(inline, ~0.1 line from SlowROM; `$2137` latches only while WRIO bit 7 is
1, so the feature owns WRIO and writes it `$FF` at arm) and compares it
with the first line on
which that step can no longer end by line 40, reckoned at the band rate the
allocator's budget uses (`ES_BAND_BYTES_PER_LINE`, emitted for blank-band
scenes): line 4 for a 5,632-B window, 37 for the palette, 41 for the show.
A step that is too late is not run: counted (`ES_FV2_DIAG`+32, its line
+34, and LATE — OVERRUN on the status screen), and the stream re-seeks.
What the screen shows meanwhile is §5's fail-closed rule: an exclusive
window skipped leaves the shown picture whole and up; once the shared pair
has begun the picture is already hidden. A *systematic* lateness (a
composition that holds the top IRQ past line 2 every frame) therefore
freezes the film on its last good frame or black — never a torn picture —
and says so in OVERRUN.

**The slow stream** (audit-1 F2's fallback): the same record format and
the same file, a second stream per region sampled every 3 display frames
(20.03 fps NTSC, 16.67 fps PAL), played with `MFV2_PLAY_SLOW` (the demo:
hold B at power-on, or B on the status screen). Nine phases of seven
exclusive chunks (2,646 / 2,644 / 3,642 / 3,640 / 3,640 / 2,902 / 2,902 B)
then the same shared pair and flip as the normal run: 10,922-10,924 B a
display frame, **2/3** of the normal 16,384. Measured: W1 ends at 209 (15
lines spare), W2 at 257, W3 at 25 (39 with the flip, the same flip).

| | normal | slow |
|---|---|---|
| NTSC data rate | 984,650 B/s | 656,439 B/s |
| PAL data rate | 819,316 B/s | 546,210 B/s |

PAL uses the same three windows: its VBlank is longer, not its bands, so it
has headroom it does not spend; the 25 fps is the display rate halved, and a
separate PAL stream (sampled on the PAL clock) keeps the picture on the
music. The alternative — playing the NTSC stream at 25 fps — would run the
film 17 % slow against the chip's own-clock audio.

Why not bigger: 256×144 needs 36,864 B + palette a frame (99 % of the NTSC
capacity, with no margin for the IRQ entry and DMA setup); 224×160 needs
36,352 B and two more picture rows out of the bands. 224×144 at 85 % is the
largest picture with a margin.

## 5. Double buffering in 64 KB of VRAM

Two whole 8bpp frames are 2 × 32,256 B: they do not fit beside two tilemaps.
So the buffers **share** a region:

```
fv2_chr_x  $0000-$2AFF  buffer A's tiles 0-343        (exclusive)
fv2_map_a  $2C00-$2FFF  buffer A's tilemap
fv2_chr_y  $3000-$5AFF  buffer B's tiles 0-343        (exclusive)
fv2_map_b  $5C00-$5FFF  buffer B's tilemap
fv2_chr_z  $6000-$741F  tiles 344-503 of BOTH, + the blank tile (shared)
```

(word addresses, placed by the allocator; `msu1_fmv2.asm` asserts the shared
region sits above both exclusive ones and within the 1,024 tiles an 8bpp
tilemap can name from either character base.) The schedule makes sharing
safe:

| phase | window | destination |
|---|---|---|
| 0 | W1 (bottom band) | hidden buffer's exclusive region, bytes 0-5,631 |
| 1 | W2 (VBlank) | exclusive, 5,632-10,751 |
| 2 | W3 (top band) | exclusive, 10,752-16,383 |
| 3 | W1 | exclusive, 16,384-22,015 |
| 4 | W2 | **shared** region, 0-5,119 — the old picture's last line is drawn; TM = 0 (hidden) |
| 5 | W3 | shared, 5,120-10,239; palette → CGRAM; **flip** (BG1SC + BG12NBA; TM = BG1 again) |

Phases 0-3 write only the hidden buffer's own region while the other is
shown. Phases 4 and 5 write the shared region and CGRAM after the old
picture's last line and before the new picture's first line, and the flip
lands in the same window. No line is ever drawn from a half-written buffer
or a mismatched palette. A window checks that it is its phase's turn and
transfers nothing otherwise, so a lost window costs one display frame,
never a misplaced byte; each window does its bookkeeping before its DMA, so
an overrun into the next window costs time, not order.

**Fail closed** (audit-2 N1, remediation 2). The shared region is drawn by
the picture on screen too, so a shared transfer that came back short (or a
palette, or a flip the guard skipped, or a lost top-band window) would
leave the old picture up with the next frame's tiles in its last rows or
the next frame's colours (audit-2 measured 2,161 wrong pixels for 4 display
frames). So the first shared write also writes **TM = 0** (the backdrop:
CGRAM word 0, always black), and only a good flip — palette whole, on time,
the right sequence word — writes TM = BG1 again. The shared pair runs in
the VBlank and the top band, where no picture line is drawn, so a flip on
time shows nothing of this. On any failure from phase 4 on the screen is
black until the stream has re-seeked and flipped a whole frame (4 display
frames in the tests and on the real film); a failure in an exclusive phase
wrote only the hidden buffer, so the old picture stays up, whole. A
re-seek that lands past the film's end holds the last frame — black, if it
was hidden.

## 6. A/V sync

**Lockstep, on the console's clock.** `msu1_cue` loads the soundtrack and
waits out AUDIO BUSY in the main thread before the film. `msu1_go` (one
`$2007` write) runs inside frame 0's flip, a line before frame 0's first
picture line is drawn. From there, frame k goes up exactly 2k display frames
later. The encoder samples the film's timeline at those instants: the NTSC
stream at `2k / 60.0988 s`, the PAL stream at `2k / 50.007 s`.

Measured (`tests/test_msu1_fmv_audio.py`, recording what the emulator
played against the frames it showed):

| | Mesen2 |
|---|---|
| sync marks 8 display frames apart in the track | arrive 8 display frames apart: later marks to the sample, the first within 7 samples (0.15 ms, the emulator resampler's start phase) |
| video − audio, every mark | **+4.87 ms**, identical for all marks (< one frame) |
| the soundtrack against the display clock over 62 s (61 marks, 60 display frames apart) | **0.14 ms** worst |

**The clock, checked at every flip** (audit-1 F7). Frame 0's flip records
`ES_SM_FRAME` (scene_mgr's VBlank count, which counts every NMI whether or
not the main loop kept up). Frame k's flip must land at exactly
`clock0 + PF·k` (PF = 2, or 3 slow). A flip that does not — a window lost
to a short transfer, a bad sequence word, a lag frame — is counted (LATE)
and the stream RE-SEEKS to the frame the clock says is due: the NMI points
the data port at that record, waits out DATA BUSY, and starts the run
exactly on the display frame that puts that record up on time (if the
seek takes longer than allowed, a slack word grows and it seeks one frame
further). So a fault costs skipped frames and never sync: video stays on
the console's clock, and the soundtrack — started on frame 0 — is on it
too. The tests assert every flip after a forced fault lands on
`clock0 + 2k` exactly.

The +4.87 ms is the emulator's own resolution, not the design's: Mesen2
starts an MSU-1 track on its per-frame audio-mix boundary. Moving the `$2007`
write a whole VBlank earlier (a scratch build) moved no onset by a single
sample. So in the emulator the offset is known only to within one frame
(16.6 ms). On the cart, the design offset is ~1 line (0.06 ms) plus the
cart's start latency, which this lane has not measured. The offset has
not been measured on a console (§9).

**Drift on hardware.** The video clock is the console's crystal and the audio
clock is the cart's. Both are ordinary crystal oscillators; at a typical
±50 ppm each, the worst case is ~100 ppm = 6 ms per minute. Over the ~40 s
film that is ≤ 4 ms, far inside what anyone notices (lip-sync tolerance is
tens of ms). A film long enough to matter would re-sync at cuts (re-cue at
a known offset); v2 does not need to.

## 7. What the tests read

`tests/test_msu1_fmv_demo.py` uses lockstep (`Machine`, every read at the
scanline-224 park), with lossless fixtures (`fixtures8`: ≤ 255 BGR555 colours
a picture, a palette per frame, the PAL stream tagged):

- at **every** park, the buffer BG1 shows holds the shown frame's 504 tiles
  and CGRAM holds its palette, byte for byte against the file (no partial
  frame ever, at any park, including the ones straight after a flip);
- frames 0..15 in order, each up for exactly 2 parks (30.05 fps); PAL in a
  child process: its own stream, each frame 2 parks (25.00 fps);
- the screenshot's window equals the source picture pixel for pixel, the
  bands and side columns are black;
- the windows' diagnostics (`ES_FV2_DIAG`: the V counter latched after each
  DMA): bottom ends before 224, VBlank before 262, top before line 40, zero
  overruns;
- A restarts MID-STREAM at a frame boundary (pressed at frame ~8 of 16,
  frame 0 is back before frame 15 ever went up, then 0..15 whole); no chip
  / a v1 file show the status screen's reason; the BUSY-SIM twin waits at
  every seek and still plays every frame whole;
- a **forced short transfer**: the band DMA's MDMAEN immediate patched to
  0 in the running ROM for one top-band window (the erratum's signature:
  nothing moves, DAS unchanged) — counted, code W3 and DAS $1600 recorded,
  re-seeked, every later frame whole and each flip on `clock0 + 2k`; the
  status screen reads `DMA FAIL 0001 W3 DAS 1600`;
- a **bad sequence word** (record 6's patched in the file): counted, the
  word recorded, re-seeked, every later flip on the clock;
- **the gate's equal pairs**: the gate's table in WRAM and the two bytes
  behind each pointer (DP pair or ROM word), at every park through the
  fade-in, the film and the fade-out to the status screen — equal in every
  entry, the picture's tracking the fade;
- **fail closed**: the shared W3 transfer or the palette forced to fail
  once (MDMAEN immediate patched to 0): every screenshot after it is the
  exact source picture or wholly black, never a mix; black from the failed
  flip until the re-seek's first flip, then exact to the end;
- **the late guard**: the top IRQ moved to line 2 for the flip's window —
  nothing skipped, every picture exact; to lines 5, 6, 8 and 20 — skipped
  and counted (GUARD, LATE), black, never mixed, then exact again; lines 3
  and 4 (the guard's edge) either, never mixed. The deadlines test also
  asserts the top IRQ enters on line 1 and nothing is skipped;
- **extra NMI work across line 0** (`tools/nmi_overrun_probe.py`): 0-1,216
  B of GP-DMA ahead of the game's NMI, then a CPU delay after it, 6 parks
  each and 6 without: no park is ever mixed; the NMI end crosses line 0;
  up to the measured slack every park is exact and flips are counted, past
  it every value fails closed (FAILS or GUARD) and recovers; the most
  VBlank DMA the allocator admits beside the film fits inside the slack
  (§4);
- every record of the four streams carries its index as its sequence word;
- **slow**: B at power-on plays the slow stream, each frame 3 parks, no
  overrun or late flip, the windows' end lines inside their deadlines;
- **no band IRQ after the film**: MAIN's IRQ vector stub counts every
  entry; on the status screen the count stands still for 120 frames; B
  there replays the film (slow) and the IRQs come back;
- the status screen shows `CPU REV n  PPU2 REV n` from the boot reads.

`tests/test_msu1_fmv_audio.py` measures the soundtrack against the frames
(offset, lock) and against the display clock over 62 s (the 16-frame
fixture film is half a second, so the long run measures the audio's side
of the clock; the video's side is the per-flip clock check above).

## 8. The encoder and the film

`tools/msu1_video8.py`, deterministic end to end:

- **palette** — weighted k-means over the BGR555 colours present in a
  palette group (the caller groups frames: one palette a second of each
  shot, and its own palette for each frame of a dissolve or fade), seeds
  spread over the weight-sorted luminance order, a fixed iteration count. A
  group with ≤ 255 colours is coded losslessly. Colour 0 is black.
- **dither** — 8×8 ordered (Bayer), amplitude scaled to the palette's
  median nearest-neighbour gap (0 when lossless). Ordered dither stays
  still from frame to frame; error diffusion's noise crawls in motion.
- **no frame-delta compression** — every frame is a full record. The
  bandwidth fits (§4), and a full record makes any frame a seek point.
- **four streams** — per region, the normal one (every 2 display frames)
  and the slow one (every 3); the header's +26..+39 name the slow pair.
  Each record's palette word 0 is its **sequence word** (its index, 15
  bits); colour 0 is black by construction, since the console never sends
  word 0 to CGRAM.

`tools/gen_msu1_fmv_content.py` films eight rails at the NTSC frame rate
(1:1 crops, no scaling), cuts them on bar lines of the soundtrack (the beat
from spectral-flux autocorrelation), and draws a title card and an end card
in the tree's 8×8 font. The soundtrack is `drive_song` recorded from the SPC
and played once with a 2 s fade. PAL samples the same timeline on its own
clock (nearest filmed frame). The outputs are large and generated, so they
are never committed.

## 9. Real hardware (FXPak Pro): the result, then the risks in order

**The console run.** The film played to the end at 30 fps on a 1992 NTSC SNES
with an FXPak Pro on firmware 1.11.2. The status screen then read `CPU REV 2`,
`PPU2 REV 3`, `FLIPS 049D` (all 1,181), and zero in every fault counter: no
short transfer, no stale record, no late flip, no overrun. That answers risks
1, 2 and 5 below for that console and that SD card. It is one machine, and
two builds of the film were run; which one the counters were read from was not
recorded ([`chips.md`](notes/chips.md)). **Nobody reported on its sound.** Those
builds left the console's sound output muted (docs/104 §9), so it was very
likely silent. `apu_unmute` was added on 2026-12-22. This demo has not run
since, but `last_light`, the same player with it, has: picture and sound
([`106`](notes/106_last_light.md)).

1. **Sustained data rate and the cart's buffer.** 0.98 MB/s of video plus
   176 KB/s of audio from the SD card through the cart's MSU-1 port, ~3.2×
   v1's video rate. No published sustained-rate figure for the cart exists
   (an earlier "~1.16 MB/s available" figure in this lane's reports had no
   source and is withdrawn). The arithmetic that matters is the cart's
   buffer: its firmware's MSU data buffer is 16,384 B, double-buffered by
   8 KB halves (`MSU_DATA_BUFSIZE`, audit-1 §3.4), refilled by the MCU when
   the read pointer crosses into the other half; DATA BUSY is raised only
   by a seek. The normal stream reads **16,384 B a display frame — the whole
   buffer every 16.7 ms**: each half must be back within ~13 ms of being
   drained, with no spare, while the audio's 2 KB buffer refills about 3
   times a frame. The slow stream reads 10,923 B a display frame — the
   buffer turns over every 1.5 display frames (25 ms). The DMA does not wait
   for the port: a refill that slips is read as stale bytes, not as a
   slower film. So every record carries a **sequence word** (palette word
   0), checked at every flip: SEQ BAD on the status screen counts the
   records that came back stale, and the stream re-seeks on the clock.
   The console run read SEQ BAD 0 at 30 fps. On a slower card, a non-zero
   SEQ BAD at 30 fps and zero at 20 fps would point here.
2. **S-CPU-A (5A22 version 2): the INIDISP-HDMA erratum** (audit-1 F1).
   Quoted in §3: an HDMA to INIDISP with BBAD $00 can make a later GP-DMA
   not happen, DAS unchanged. The gate now uses the workaround shape (BBAD
   $FF, pattern 1). Belt and braces: every band and VBlank transfer reads
   its channel's DAS afterwards; non-zero = a short transfer, counted with
   its window and the DAS left (DMA FAIL on the status screen), and the
   stream re-seeks to the frame due — and if the shared region had begun,
   the picture is black until then (§5, fail closed). The boot logs `$4210 & $0F` (the
   5A22's version) and `$213F & $0F` (PPU2's) and the status screen shows
   both. The 1992 console in the run above has
   version 2.
3. **5A22 version 1 ("S-CPU"): DMA ending just before HDMA** (audit-1 F3,
   corrected). The published version-1 hazard is that the chip "can crash
   if DMA finishes right before HDMA happens" — any line's HDMA, not only a
   table's termination (this section said otherwise before). Here the gate
   channel is enabled on every line and the band DMAs end wherever their
   bytes run out, so the exposure is real on version 1. It is very unlikely
   to matter: fullsnes places version 1 only on the earliest board (the
   audit, §3.3), and a 1992 console is very unlikely to carry it. If the
   status screen ever reads `CPU REV 1`, that is the first suspect for a
   hang. Untested on a version-1 console. ([`01`](01_substrate_reference.md), "Erratum",
   has the window from the SNES development manual and the other games it concerns: LAST LIGHT,
   which plays through this feature, NIGHTWHEEL and ALPENGLOW.)
4. **HDMA after a DMA ending at line 0.** The same page: HDMA can fail if
   a DMA ends at the start of line 0 with a last byte read of 0. W2 (the
   only DMA near line 0) ends at line 257, ~4 lines clear (§4). The gate's
   `$21FF` write needs that address unmapped by the cart; the FXPak's
   MSU-1 decodes `$2000-$2007`, which should leave it alone (unverified).
5. **The top band's line of margin.** The emulator's timing is the
   console's (DMA, refresh, IRQ latency are deterministic), so the shipped
   demo should land on the same lines. If the console's OVERRUN is
   non-zero, the guard has been skipping flips (black or frozen frames, no
   torn ones): report the count.
6. **Mid-frame forced blank and OAM.** Toggling forced blank mid-frame can
   disturb sprite evaluation. The film uses no sprites (TM = BG1), so
   nothing shows, but a game that puts sprites over the video must test it.
7. **Start latency.** The cart's time from `$2007` to sound (§6) is not
   measured. If it is long, the fix is one constant in the encoder: sample
   the timeline that much earlier.

**What to read off the screen.** The film plays to its end card,
holds it until the music ends, then fades to the status screen (Start
goes there at once): `CPU REV` / `PPU2 REV`, `MODE 30 FPS` or `20 FPS`,
`DMA FAIL nnnn Wn DAS nnnn`, `SEQ BAD nnnn`, `FLIPS nnnn RESYNC nnnn`,
`LATE nnnn OVERRUN nnnn` (hex). A plays again at 30 fps, B at 20 fps.

## 10. Leftovers (v3)

- **Frame-delta compression** (skip unchanged tiles) would cut the SD rate
  for static shots. It costs deterministic seeking and is not needed for
  bandwidth.
- **Sprites/subtitles over the video** (OBJ in the bands is free time).
- **Measured cart start latency**, and an encoder constant for it.
- PAL footage is the NTSC-filmed frames sampled at 25 fps (nearest frame).
  Filming a PAL pass of each rail would remove the small judder.
