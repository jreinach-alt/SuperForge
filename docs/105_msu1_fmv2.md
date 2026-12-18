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
  console's region. `mfv2_play` (A = start the cued soundtrack with it)
  starts the stream; `ES_FV2_STATE` reads IDLE / SEEK / RUN / DONE (the last
  frame is held). `mfv2_nmi` goes in the NMI hook, `mfv2_irq` on the IRQ
  vector (`SF_IRQ_VECTOR`), armed with `irq_arm_v` at line 185 after enter.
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
  indirect* HDMA whose table is
  `[40 → $80] [72 → shadow] [72 → shadow] [127 → $80] [0]`: forced blank,
  then a POINTER to scene_mgr's own INIDISP shadow for the picture lines,
  then forced blank to the frame's end. The table never ends inside a frame
  (a mid-frame HDMA termination is the shape the S-CPU v1 DMA/HDMA hazard
  needs; see §9). The owner's value — its brightness, its fades — still
  reaches every shown line.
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

`tests/test_blank_bands_claim.py` holds the declarations to this (15 tests).
Every existing rail's ROM and emitted include is byte-identical with them
in (the `scene_mgr` change is one equate and one TOML key).

## 4. Bandwidth (NTSC and PAL)

A record is 32,768 B: tiles 0-343 (22,016 B), tiles 344-503 (10,240 B), the
palette (512 B). Two display frames a video frame, three windows each:

| window | when | bytes | lines used (measured, NTSC = PAL) |
|---|---|---|---|
| W1 | bottom band, IRQ at line 185 | 5,632 | 185 → 221 (36) |
| W2 | VBlank, NMI hook | 5,120 | ~226 → 257 (31) |
| W3 | top band, IRQ at line 1 | 5,632 (or 5,120 + palette 512 + flip) | ~2 → 38 / 39 |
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
| 4 | W2 | **shared** region, 0-5,119 — the old picture's last line is drawn |
| 5 | W3 | shared, 5,120-10,239; palette → CGRAM; **flip** (BG1SC + BG12NBA) |

Phases 0-3 write only the hidden buffer's own region while the other is
shown. Phases 4 and 5 write the shared region and CGRAM after the old
picture's last line and before the new picture's first line, and the flip
lands in the same window. No line is ever drawn from a half-written buffer
or a mismatched palette. A window checks that it is its phase's turn and
transfers nothing otherwise, so a lost window costs one display frame,
never a misplaced byte; each window does its bookkeeping before its DMA, so
an overrun into the next window costs time, not order.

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
| drift over 62 s (61 marks, 60 display frames apart) | **0.14 ms** worst |

The +4.87 ms is the emulator's own resolution, not the design's: Mesen2
starts an MSU-1 track on its per-frame audio-mix boundary. Moving the `$2007`
write a whole VBlank earlier (a scratch build) moved no onset by a single
sample. So in the emulator the offset is known only to within one frame
(16.6 ms). On the cart, the design offset is ~1 line (0.06 ms) plus the
cart's start latency, which this lane has not measured.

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
- A restarts at a frame boundary; no chip / a v1 file show the fallback
  text; the BUSY-SIM twin waits at every seek and still plays every frame
  whole.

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

`tools/gen_msu1_fmv_content.py` films eight rails at the NTSC frame rate
(1:1 crops, no scaling), cuts them on bar lines of the soundtrack (the beat
from spectral-flux autocorrelation), and draws a title card and an end card
in the tree's 8×8 font. The soundtrack is `drive_song` recorded from the SPC
and played once with a 2 s fade. PAL samples the same timeline on its own
clock (nearest filmed frame). The outputs are large and generated, so they
are never committed.

## 9. Real hardware (FXPak Pro): the risks, in order

1. **Sustained data rate.** 0.98 MB/s of video plus 176 KB/s of audio from
   the SD card through the cart's MSU-1 port, ~3.2× v1's video rate. The
   DMA does not wait for the port: it reads `$2001` at 8 master cycles a byte
   whatever the cart's buffer holds, so a card that cannot keep up shows as
   garbled tiles, not as a slower film. This is the first suspect for any
   artefact, and it is untested on the cart.
2. **S-CPU v1 DMA/HDMA hazard.** Early 5A22 revisions can hang when a GP-DMA
   ends just as HDMA runs. Here GP-DMA runs in the bands with the gate
   channel enabled every line. The gate's table only transfers at
   entry boundaries (lines 0, 40, 112, 184) and never terminates in-frame.
   W1 runs from 185 and W3 from 1, both clear of an entry boundary, so the
   exposure is the per-line HDMA overhead alone. Untested on a v1 console.
3. **Mid-frame forced blank and OAM.** Toggling forced blank mid-frame can
   disturb sprite evaluation. The film uses no sprites (TM = BG1), so
   nothing shows, but a game that puts sprites over the video must test it.
4. **Start latency.** The cart's time from `$2007` to sound (§6) is not
   measured. If it is long, the fix is one constant in the encoder: sample
   the timeline that much earlier.

## 10. Leftovers (v3)

- A **lower-rate mode** (e.g. 20 fps = three display frames a video frame,
  656 KB/s) as a fall-back for a card that cannot sustain 1 MB/s. The header
  already carries "display frames per video frame", but the engine accepts
  only 2.
- **Frame-delta compression** (skip unchanged tiles) would cut the SD rate
  for static shots. It costs deterministic seeking and is not needed for
  bandwidth.
- **Sprites/subtitles over the video** (OBJ in the bands is free time).
- **Measured cart start latency**, and an encoder constant for it.
- PAL footage is the NTSC-filmed frames sampled at 25 fps (nearest frame).
  Filming a PAL pass of each rail would remove the small judder.
