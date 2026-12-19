; =============================================================================
; msu1_fmv2.asm — 8bpp FMV in a forced-blank letterbox, from the MSU-1 port
; =============================================================================
; docs/105 is the spec of record. The file (tools/gen_msu1.py video8):
;
;   header +0 "SFMV"  +4 u16 version (2)  +6 u16 0
;          +8 u8 width tiles (28)  +9 u8 height tiles (18)
;          +10 u8 display frames per video frame (2)  +11 u8 bpp (8)
;          +12 u16 NTSC frame count  +14 u32 NTSC stream offset
;          +18 u16 PAL frame count   +20 u32 PAL stream offset
;          +24 u16 record bytes / 256 (128)
;          +26 u8 the SLOW streams' display frames per video frame (3; 0 =
;             no slow streams)  +27 u8 0
;          +28 u16 NTSC slow count  +30 u32 offset
;          +34 u16 PAL slow count   +36 u32 offset   +40..63 zero
;   record (32,768 B): tiles 0-343 (22,016 B) | tiles 344-503 (10,240 B) |
;                      the palette, 256 BGR555 words (512 B). Palette word 0
;                      is the record's SEQUENCE WORD (its index in its stream,
;                      15 bits): the CPU reads it off the data port at the
;                      flip and checks it; the DMA sends words 1-255 only, so
;                      CGRAM word 0 stays black (docs/105 §5).
;
; Four streams in one file: per region, the normal one (2 display frames a
; video frame: 30.05 fps NTSC, 25.00 PAL) and the slow fallback (3: 20.03 /
; 16.67 fps, 2/3 of the data per display frame), each sampled from the same
; timeline by the encoder, so either console shows the picture the music is
; playing.
;
; THE DISPLAY FRAME, NTSC and PAL alike (the PAL VBlank is just longer):
;
;   content lines   0- 39   top band, forced blank (the gate)    W3: IRQ, line 1
;   content lines  40-183   the picture, 224x144, BG1 mode 3
;   content lines 184-223   bottom band, forced blank            W1: IRQ, line 185
;   VBlank                                                        W2: NMI hook
;
; THE VIDEO FRAME = a run of PHASES, one window each, in stream order. The
; phase tables below hold two runs: the normal one (indices 0-5, six windows
; = two display frames) and the slow one (6-14, nine windows = three display
; frames). ES_FV2_PHASE is the absolute table index; the run's first and
; end index are in fv2_ctl. Normal:
;
;   phase 0  W1  5,632 B  tiles   0- 87   -> the HIDDEN buffer's exclusive region
;   phase 1  W2  5,120 B  tiles  88-167   -> exclusive
;   phase 2  W3  5,632 B  tiles 168-255   -> exclusive
;   phase 3  W1  5,632 B  tiles 256-343   -> exclusive
;   phase 4  W2  5,120 B  tiles 344-423   -> the SHARED region (chr_z)
;   phase 5  W3  5,120 B  tiles 424-503   -> shared, then the sequence word
;                                            (CPU), 510 B palette -> CGRAM 1-255,
;                                            the flip, then the sequence check
;                                            (BG1SC + BG12NBA); frame 0's flip
;                                            also starts the soundtrack
;
; Slow: the exclusive 22,016 B over seven windows sized so that every display
; frame moves 10,922-10,924 B (2/3 of 16,384), then the same shared pair.
;
; Exclusive phases run while the OTHER buffer is still being shown (they land
; in this buffer's own region). The shared pair runs in the VBlank after the
; old picture's last line and in the top band after that, so the shared
; region and CGRAM change only while no picture line is being drawn, and the
; flip lands before the new picture's first line. A buffer on screen is never
; written. Every park of the test harness (scanline 224) therefore sees the
; front buffer whole.
;
; WHY THE PHASE TYPE IS CHECKED PER WINDOW: a window that fires out of turn
; (the stream just started, or a window was missed) transfers nothing; the
; schedule waits for the next window of its type, so a lost window costs a
; display frame, never a misplaced byte. And the clock check at every flip
; (below) turns that display frame back into sync.
;
; THE THREE CHECKS (docs/105 §9, audit-1 F1, F2, F7). Every transfer's DAS
; is read back after it: 0 = the whole window moved. Anything else is the
; S-CPU-A erratum's signature (a GP-DMA after an INIDISP HDMA that "will not
; happen", DAS unchanged) or a short transfer; the data port has not been
; read where the schedule thinks, so the stream is RE-SEEKED instead of
; read on misaligned. The sequence word is compared at every flip: a
; mismatch is stale or underrun data from the cart (the FXPak has no
; underrun signal of its own), counted, and re-seeked. And every flip is
; compared against the CONSOLE'S CLOCK (scene_mgr's VBlank count since
; frame 0 went up with the soundtrack): a flip that is late — a lost window,
; a lag frame — re-seeks to the frame due, so a lost window costs a skipped
; frame, not a permanent A/V offset. A re-seek with the clock running starts
; the stream on the VBlank that puts the target frame up exactly on time.
;
; AND TWO RULES FOR WHAT THE SCREEN SHOWS WHILE IT RECOVERS (remediation 2,
; docs/105 §4-§5). FAIL CLOSED: from the first shared-region write until a
; good flip the picture is hidden (TM = 0), so a failure after the shared
; pair began shows black, never the old picture with the next frame's tiles
; or colours in it. THE LATE GUARD: before each top-band step the V counter
; is checked against the last line that step can start on and still end by
; the picture's first line; a step that is too late is skipped (counted,
; re-seeked), never run into a drawn line, where the PPU would drop its
; writes with DAS still 0.

FV2_W_TILES    = 28
FV2_H_TILES    = 18
FV2_TILES      = FV2_W_TILES * FV2_H_TILES     ; 504
FV2_TILE_BYTES = 64                            ; 8bpp
FV2_TOP        = 40                            ; content lines in the top band
FV2_LINES      = FV2_H_TILES * 8               ; 144
FV2_ROW0       = FV2_TOP / 8                   ; 5: map row at content line 40
FV2_COL0       = 2                             ; map column at x = 16
FV2_WB         = 88 * FV2_TILE_BYTES           ; 5632: the bottom band's share
FV2_WV         = 80 * FV2_TILE_BYTES           ; 5120: VBlank's
FV2_WT         = 88 * FV2_TILE_BYTES           ; 5632: the top band's
FV2_PAL_BYTES  = 256 * 2
FV2_P1         = 2 * FV2_WB + FV2_WV + FV2_WT  ; 22016: the exclusive part
FV2_P2         = FV2_WV + FV2_WT - FV2_PAL_BYTES ; 10240: the shared part
FV2_X_TILES    = FV2_P1 / FV2_TILE_BYTES       ; 344
FV2_Z_TILES    = FV2_P2 / FV2_TILE_BYTES       ; 160
FV2_BLANK      = FV2_Z_TILES                   ; chr_z slot 160: the blank tile
FV2_HDR_BYTES  = 64
FV2_MAP_CELLS  = 32 * 32                       ; a 32x32 tilemap
FV2_VERSION    = 2
; TICK: ok -- the film's pacing IS display frames a picture: each region
; plays its own stream, encoded at that region's rate (NTSC 30/20 fps, PAL
; 25 fps), so the display frame is the unit by design (docs/105 §6).
FV2_PER_FRAME  = 2                             ; display frames a video frame
FV2_PER_SLOW   = 3                             ; ...in the slow streams
FV2_REC_PAGES  = (FV2_P1 + FV2_P2 + FV2_PAL_BYTES) / 256 ; header +24: 128
FV2_SEQ_MASK   = $7FFF                         ; 15 bits, as a CGRAM word

; the slow run's exclusive chunks (bytes, even: VRAM takes words). Display
; frames A (flip W3 + W1 + W2), B, C (... + the shared W2) each move
; 10,922-10,924 B. See the header.
; Written as products of small numbers (no_literals reads a bare 4-digit
; number as an address), with S5 = S6 the remainder of P1.
FV2_S0 = 42 * 63                               ; W1 2,646
FV2_S1 = FV2_S0 - 2                            ; W2 2,644
FV2_S3 = 56 * 65                               ; W1 3,640
FV2_S2 = FV2_S3 + 2                            ; W3 3,642
FV2_S4 = FV2_S3                                ; W2 3,640
FV2_S5 = (FV2_P1 - FV2_S0 - FV2_S1 - FV2_S2 - FV2_S3 - FV2_S4) / 2 ; W3 2,902
FV2_S6 = FV2_S5                                ; W1 2,902

; the scanline IRQs (VTIME counts INTERNAL scanlines; content line L draws
; during internal line L+1 — irq.asm's header)
FV2_V_BOTTOM   = FV2_TOP + FV2_LINES + 1       ; 185: the bottom band's 1st line
FV2_V_TOP      = 1                             ; the top band, one line after the
                                               ;   gate's line-0 write
FV2_V_SPLIT    = 112                           ; an IRQ above it is the top one

; the windows' deadlines, for the overrun count (docs/105 §7)
FV2_DL_BOTTOM  = 224                           ; done before the harness park
FV2_DL_TOP     = FV2_TOP                       ; done before the gate opens

; THE LATE-START GUARD (rem-2 N2, docs/105 §4). The top band's window has
; about two lines to spare, and nothing in the stream can see a transfer
; that ran into the picture: the DMA still completes (DAS 0), the PPU just
; drops the VRAM/CGRAM writes it gets during a drawn line. So before each
; top-band step — the tile transfer, the palette, the show — the V counter
; is compared with the first line on which that step can no longer finish
; by the deadline (counted from ES_BAND_BYTES_PER_LINE, the rate the
; allocator's band budget uses), and a step that is too late is NOT run: it
; is counted (GUARD, and LATE: the status screen's OVERRUN) and the stream
; re-seeks. A deadline line itself is still clean (the picture's first line
; is fetched on the next one: audit-2's late-IRQ probe).
FV2_BAND_BPL   = ES_BAND_BYTES_PER_LINE        ; bytes a band line (156)
.define FV2_LINES_FOR(nbytes) (((nbytes) + FV2_BAND_BPL - 1) / FV2_BAND_BPL)
.define FV2_VLATE(nbytes) (FV2_DL_TOP + 1 - FV2_LINES_FOR(nbytes))
FV2_VLATE_PAL  = FV2_VLATE(FV2_PAL_BYTES)      ; the palette DMA's (37)
FV2_VLATE_SHOW = FV2_DL_TOP + 1                ; the show's: BG1SC/BG12NBA/TM
.assert FV2_VLATE_SHOW < FV2_V_SPLIT, error, "msu1_fmv2: the guard reads the V counter's low byte only"

; FV2_VLINE: A8 = the V counter's low 8 bits, now. Inline, because the guard
; runs on the top band's critical path from SlowROM: a subroutine call costs
; ~0.5 line there, this ~0.1. Every guarded step is in the top band (V < 112),
; so bit 8 is 0. Reads $213F first: it resets the OPVCT read toggle, so the
; low byte is the one read (fv2_vcount reads both and resets it too). $2137
; latches only while WRIO bit 7 is 1: the feature owns WRIO (fv2_latch, so
; no other writer composes) and mfv2_arm writes it $FF (audit-3 R7).
; WIDTH-RISK: A8 in, A8 out; clobbers A only.
.macro FV2_VLINE
    .a8
    lda a:$2137                     ; SLHV: latch H/V
    lda a:$213F                     ; reset the OPHCT/OPVCT read toggles
    lda a:$213D                     ; V low 8
.endmacro

FV2_TM_PICTURE = $01                           ; TM: BG1 alone (the picture)

FV2_ST_OFF     = 0                             ; no valid stream
FV2_ST_IDLE    = 1                             ; armed, nothing streaming
FV2_ST_SEEK    = 2                             ; seek issued, DATA BUSY pending
FV2_ST_RUN     = 3                             ; streaming
FV2_ST_DONE    = 4                             ; the last frame is up, held
FV2_ST_RESYNC  = 5                             ; a check failed: the next NMI
                                               ;   re-seeks (docs/105 §9)

FV2_F_PAL      = 1                             ; ES_FV2_FLAGS bits
FV2_F_AUDIO    = 2
FV2_F_SLOW     = 4                             ; this play is the slow stream
FV2_F_CLOCK    = 8                             ; frame 0 is up: the clock runs
FV2_F_SEQBAD   = $40                           ; (scratch, inside one flip)

MFV2_PLAY_AUDIO = 1                            ; mfv2_play's A bits
MFV2_PLAY_SLOW  = 2

; ES_FV2_DIAG layout (words)
FV2_D_END      = 0                             ; +0/+2/+4: latest end line per
                                               ;   window type (max)
FV2_D_LATE     = 6                             ; DMA overruns past a deadline
FV2_D_IRQS     = 8                             ; scanline IRQs serviced
FV2_D_FLIPS    = 10                            ; flips
FV2_D_ENTRY    = 12                            ; +12/+14: entry line of the
                                               ;   last bottom / top IRQ
FV2_D_FAILS    = 16                            ; transfers whose DAS was not 0
FV2_D_FCODE    = 18                            ; the last one: FV2_FC_*
FV2_D_FDAS     = 20                            ;   ...its DAS left
FV2_D_FFRAME   = 22                            ;   ...the frame being streamed
FV2_D_SEQBAD   = 24                            ; sequence-word mismatches
FV2_D_LATEFL   = 26                            ; flips off the console's clock
FV2_D_RESYNC   = 28                            ; re-seeks after a check failed
FV2_D_SEQGOT   = 30                            ; the last mismatched word read
FV2_D_GUARD    = 32                            ; top-band steps the late-start
                                               ;   guard skipped (rem-2 N2)
FV2_D_GLINE    = 34                            ; ...the V counter of the last
FV2_DIAG_BYTES = 36

FV2_FC_W1      = 1                             ; failure codes: which transfer
FV2_FC_W2      = 2
FV2_FC_W3      = 3
FV2_FC_PAL     = 4

; fv2_ctl layout (words; WRAM, long)
FV2_C_COUNT    = 0                             ; the region's normal stream
FV2_C_BASE     = 2                             ;   (+2 lo, +4 hi)
FV2_C_SCOUNT   = 6                             ; ...and its slow stream
FV2_C_SBASE    = 8                             ;   (+8 lo, +10 hi)
FV2_C_CLOCK0   = 12                            ; ES_SM_FRAME at frame 0's flip
FV2_C_PH0      = 14                            ; this play's first phase index
FV2_C_PHN      = 16                            ; ...and its end
; TICK: ok -- the play's copy of FV2_PER_FRAME / FV2_PER_SLOW (above): display
; frames a picture, per region's own stream by design.
FV2_C_PF       = 18                            ; display frames a video frame
FV2_C_SLACK    = 20                            ; VBlanks a re-seek is allowed
FV2_CTL_BYTES  = 22

.assert FV2_P1 = FV2_X_TILES * FV2_TILE_BYTES, error, "msu1_fmv2: exclusive part not whole tiles"
.assert FV2_X_TILES + FV2_Z_TILES = FV2_TILES, error, "msu1_fmv2: the two parts must make one frame"
.assert FV2_P1 + FV2_P2 + FV2_PAL_BYTES = 32768, error, "msu1_fmv2: a record is 32 KB"
.assert FV2_S0 + FV2_S1 + FV2_S2 + FV2_S3 + FV2_S4 + FV2_S5 + FV2_S6 = FV2_P1, error, "msu1_fmv2: the slow chunks must make the exclusive part"
.assert FV2_S0 <= FV2_WB && FV2_S3 <= FV2_WB && FV2_S6 <= FV2_WB, error, "msu1_fmv2: a slow W1 chunk exceeds the window"
.assert FV2_S1 <= FV2_WV && FV2_S4 <= FV2_WV, error, "msu1_fmv2: a slow W2 chunk exceeds the window"
.assert FV2_S2 <= FV2_WT && FV2_S5 <= FV2_WT, error, "msu1_fmv2: a slow W3 chunk exceeds the window"
.assert FV2_WV = 5120, error, "msu1_fmv2: VBlank share drifted from feature.toml's vblank_bytes_per_frame"
; the band budget feature.toml declares (allocator check_blank_bands): the
; two band windows' bytes, and the lines from each IRQ to its deadline
.assert FV2_WB + FV2_WT + FV2_PAL_BYTES = 11776, error, "msu1_fmv2: band bytes drifted from feature.toml's blank_bytes_per_frame"
.assert (FV2_DL_BOTTOM - FV2_V_BOTTOM) + (FV2_DL_TOP - FV2_V_TOP) = 78, error, "msu1_fmv2: band lines drifted from feature.toml's blank_lines_per_frame"
.assert ES_C_FV2_PAL = 0, error, "msu1_fmv2: an 8bpp BG reads CGRAM from word 0"
.assert ES_C_FV2_PAL_WORDS = 256, error, "msu1_fmv2: an 8bpp BG reads all 256 colours"
.assert ES_V_FV2_CHR_X_WORDS = FV2_X_TILES * 32, error, "msu1_fmv2: chr_x size"
.assert ES_V_FV2_CHR_Y_WORDS = FV2_X_TILES * 32, error, "msu1_fmv2: chr_y size"
.assert ES_V_FV2_CHR_Z_WORDS = (FV2_Z_TILES + 1) * 32, error, "msu1_fmv2: chr_z size"
; Tile numbers count up from a buffer's character base (BG12NBA): the shared
; region must sit ABOVE both exclusive regions, inside the 1024 tiles an 8bpp
; map can name.
.assert ES_V_FV2_CHR_Z > ES_V_FV2_CHR_X, error, "msu1_fmv2: chr_z below chr_x"
.assert ES_V_FV2_CHR_Z > ES_V_FV2_CHR_Y, error, "msu1_fmv2: chr_z below chr_y"
.assert (ES_V_FV2_CHR_Z - ES_V_FV2_CHR_X) / 32 + FV2_BLANK < 1024, error, "msu1_fmv2: chr_z out of buffer A's reach"
.assert (ES_V_FV2_CHR_Z - ES_V_FV2_CHR_Y) / 32 + FV2_BLANK < 1024, error, "msu1_fmv2: chr_z out of buffer B's reach"
.assert ES_FV2_DIAG_SIZE >= FV2_DIAG_BYTES, error, "msu1_fmv2: diag claim size"
.assert ES_FV2_CTL_SIZE >= FV2_CTL_BYTES, error, "msu1_fmv2: ctl claim size"

FV2_BQ_REGS = $4300 + ES_H_FV2_BQ_CH * 16
FV2_BC_REGS = $4300 + ES_H_FV2_BC_CH * 16
FV2_VQ_REGS = $4300 + ES_H_FV2_VQ_CH * 16
; fv2_vq is own_channel (feature.toml): with every vblank claim owned, the NMI
; core re-arms only channels 0..top from its shadow (ES_SM_HDMA_REARM_BYTES),
; which is what lets W3 start on line 1 (docs/105 §4). The channel must sit
; above that span (the allocator places it there or refuses: gsu_v2 audit-2
; N1); every transfer below still writes DMAP/BBAD/A1T/A1B/DAS, so a re-arm
; that did reach it would cost nothing but time.
.ifdef ES_SM_HDMA_REARM_BYTES
.assert ES_H_FV2_VQ_CH * 16 >= ES_H_SM_REARM_CH * 16 + ES_SM_HDMA_REARM_BYTES, error, "msu1_fmv2: fv2_vq's channel is inside scene_mgr's NMI re-arm span"
.else
; the allocator refuses an INIDISP gate beside a vblank claim that is not
; own_channel (_gate_needs_short_rearm, audit-3 R3): with the whole-block
; re-arm the film stays black. Reaching this is a build-system bug.
.error "msu1_fmv2: no short HDMA re-arm (a vblank claim is not own_channel): the allocator should have refused this composition (docs/105 sec. 4)"
.endif

; ---- per-buffer tables (index = buffer: 0 = A, 2 = B) -----------------------
fv2_sc_tab:   .word ES_V_FV2_MAP_A_SC_BASE, ES_V_FV2_MAP_B_SC_BASE
fv2_nba_tab:  .word ES_V_FV2_CHR_X_NBA, ES_V_FV2_CHR_Y_NBA
fv2_excl_tab: .word ES_V_FV2_CHR_X, ES_V_FV2_CHR_Y
fv2_map_tab:  .word ES_V_FV2_MAP_A, ES_V_FV2_MAP_B
fv2_zoff_tab: .word (ES_V_FV2_CHR_Z - ES_V_FV2_CHR_X) / 32
              .word (ES_V_FV2_CHR_Z - ES_V_FV2_CHR_Y) / 32

; ---- per-phase tables (index = phase * 2): normal 0-5, slow 6-14 -------------
FV2_PH_N0 = 0                                  ; the normal run
FV2_PH_NN = 6
FV2_PH_S0 = 6                                  ; the slow run
FV2_PH_SN = 15
fv2_ph_type:  .word 0, 1, 2, 0, 1, 2                    ; window type
              .word 0, 1, 2, 0, 1, 2, 0, 1, 2
fv2_ph_z:     .word 0, 0, 0, 0, 1, 1                    ; 1 = shared region
              .word 0, 0, 0, 0, 0, 0, 0, 1, 1
fv2_ph_off:   .word 0                                   ; VRAM word offset
              .word FV2_WB / 2
              .word (FV2_WB + FV2_WV) / 2
              .word (FV2_WB + FV2_WV + FV2_WT) / 2
              .word 0
              .word FV2_WV / 2
              .word 0
              .word FV2_S0 / 2
              .word (FV2_S0 + FV2_S1) / 2
              .word (FV2_S0 + FV2_S1 + FV2_S2) / 2
              .word (FV2_S0 + FV2_S1 + FV2_S2 + FV2_S3) / 2
              .word (FV2_S0 + FV2_S1 + FV2_S2 + FV2_S3 + FV2_S4) / 2
              .word (FV2_S0 + FV2_S1 + FV2_S2 + FV2_S3 + FV2_S4 + FV2_S5) / 2
              .word 0
              .word FV2_WV / 2
fv2_ph_len:   .word FV2_WB, FV2_WV, FV2_WT, FV2_WB      ; VRAM bytes
              .word FV2_WV, FV2_WT - FV2_PAL_BYTES
              .word FV2_S0, FV2_S1, FV2_S2, FV2_S3, FV2_S4, FV2_S5, FV2_S6
              .word FV2_WV, FV2_WT - FV2_PAL_BYTES
; the first V line on which a TOP-band phase can no longer start (the flip
; phases count the palette's bytes too: it follows in the same window). 0 for
; the other windows: the guard reads this only for the top band.
; (read as the low byte of each word: every value is < 112)
fv2_ph_vlate: .word 0, 0, FV2_VLATE(FV2_WT), 0, 0, FV2_VLATE(FV2_WT)
              .word 0, 0, FV2_VLATE(FV2_S2), 0, 0, FV2_VLATE(FV2_S5)
              .word 0, 0, FV2_VLATE(FV2_WT)
fv2_deadline: .word FV2_DL_BOTTOM, 0, FV2_DL_TOP        ; per window type
fv2_fcode:    .word FV2_FC_W1, FV2_FC_W2, FV2_FC_W3     ; per window type

; =============================================================================
; the transfers (A8/I16, DB=0; the data port positioned). DAS armed per
; transfer (single-shot). Each returns Y = the channel's DAS AFTER the
; transfer, Z set when it is 0 (the whole transfer moved).
; =============================================================================
; --- fv2_dma_band: Y bytes from the data port -> VRAM word X (band channel) --
fv2_dma_band:
    .a8
    .i16
    stx a:$2116                     ; VMADD
    lda #$80
    sta a:$2115                     ; VMAIN: +1 word after the high byte
    sty a:FV2_BQ_REGS + 5           ; DAS
    ldx #ES_H_FV2_BQ_SRC
    stx a:FV2_BQ_REGS + 2           ; A1T = the data port
    lda #ES_H_FV2_BQ_SRC_BANK
    sta a:FV2_BQ_REGS + 4
    lda #ES_H_FV2_BQ_DMAP
    sta a:FV2_BQ_REGS + 0           ; DMAP: mode 1, A-bus FIXED
    lda #ES_H_FV2_BQ_BBAD
    sta a:FV2_BQ_REGS + 1           ; BBAD: VMDATAL
    lda #(1 << ES_H_FV2_BQ_CH)
    sta a:$420B
    ldy a:FV2_BQ_REGS + 5           ; DAS left (0 = done; the S-CPU-A check)
    rts

; --- fv2_dma_vbl: the same, on the VBlank channel (NMI hook) -----------------
fv2_dma_vbl:
    .a8
    .i16
    stx a:$2116
    lda #$80
    sta a:$2115
    sty a:FV2_VQ_REGS + 5
    ldx #ES_H_FV2_VQ_SRC
    stx a:FV2_VQ_REGS + 2
    lda #ES_H_FV2_VQ_SRC_BANK
    sta a:FV2_VQ_REGS + 4
    lda #ES_H_FV2_VQ_DMAP
    sta a:FV2_VQ_REGS + 0
    lda #ES_H_FV2_VQ_BBAD
    sta a:FV2_VQ_REGS + 1
    lda #(1 << ES_H_FV2_VQ_CH)
    sta a:$420B
    ldy a:FV2_VQ_REGS + 5
    rts

; --- fv2_dma_pal: palette words 1-255 (510 B) -> CGRAM 1-255 (band channel) --
; Word 0 (the sequence word) has already been read off the port by the CPU.
fv2_dma_pal:
    .a8
    .i16
    lda #1
    sta a:$2121                     ; CGADD = 1: word 0 stays black
    ldx #(FV2_PAL_BYTES - 2)
    stx a:FV2_BC_REGS + 5
    ldx #ES_H_FV2_BC_SRC
    stx a:FV2_BC_REGS + 2
    lda #ES_H_FV2_BC_SRC_BANK
    sta a:FV2_BC_REGS + 4
    lda #ES_H_FV2_BC_DMAP
    sta a:FV2_BC_REGS + 0           ; DMAP: mode 0, A-bus FIXED
    lda #ES_H_FV2_BC_BBAD
    sta a:FV2_BC_REGS + 1           ; BBAD: CGDATA
    lda #(1 << ES_H_FV2_BC_CH)
    sta a:$420B
    ldy a:FV2_BC_REGS + 5
    rts

; --- fv2_vcount: A16 = the V counter now (latched) ----------------------------
; In: A8/I16, DB=0. Out: A16. Clobbers A.
fv2_vcount:
    .a8
    .i16
    lda a:$2137                     ; SLHV: latch H/V
    lda a:$213F                     ; reset the OPHCT/OPVCT read toggles
    lda a:$213D                     ; V low 8
    xba
    lda a:$213D                     ; V bit 8 (upper bits open bus)
    and #1
    xba
    rep #$20
    .a16
    rts

; --- fv2_show: point BG1 at buffer X (0 = A, 2 = B) ----------------------------
fv2_show:
    .a8
    .i16
    lda f:fv2_sc_tab, x
    sta a:$2107                     ; BG1SC
    lda f:fv2_nba_tab, x
    sta a:$210B                     ; BG12NBA (BG2 unused: high nibble 0)
    rts

; --- fv2_fail: a transfer came back short -------------------------------------
; In: A16/I16, A = FV2_FC_*, Y = the DAS it left. Out: A16. Clobbers A.
; Counts it, records it (the status screen shows the code), and hands the
; stream to the next NMI to re-seek: the data port was not read where the
; schedule needs it, so reading on would misalign every later window. What
; the screen shows meanwhile: an exclusive-phase failure wrote only the
; HIDDEN buffer, so the picture on screen stays whole and stays up; once the
; shared pair has begun (the VBlank before the flip), the picture is already
; HIDDEN (TM = 0, fail-closed — see fv2_window) and only a good flip shows
; it again (rem-2 N1).
fv2_fail:
    .a16
    .i16
    sta f:ES_FV2_DIAG_LONG + FV2_D_FCODE
    tya
    sta f:ES_FV2_DIAG_LONG + FV2_D_FDAS
    lda z:ES_FV2_FRAME
    sta f:ES_FV2_DIAG_LONG + FV2_D_FFRAME
    lda f:ES_FV2_DIAG_LONG + FV2_D_FAILS
    inc a
    sta f:ES_FV2_DIAG_LONG + FV2_D_FAILS
    lda #FV2_ST_RESYNC
    sta z:ES_FV2_STATE
    rts

; =============================================================================
; fv2_window — service one window of the schedule
; =============================================================================
; In: A8/I16, DB=0, A = this window's type (0 bottom, 1 VBlank, 2 top). Out:
; A8/I16. Clobbers A, X, Y. Transfers only if the stream runs and the
; current phase is of this type. BOOKKEEPING BEFORE THE TRANSFER: the phase
; advances first, so an NMI that lands right after a bottom-band DMA (one
; that overran into VBlank) finds the VBlank phase already current and does
; not run the bottom chunk twice — an overrun costs time, not order.
fv2_window:
    .a8
    .i16
    sta z:ES_FV2_WIN
    lda z:ES_FV2_STATE
    cmp #FV2_ST_RUN
    beq :+
    rts
:   rep #$20
    .a16
    lda z:ES_FV2_PHASE
    asl a
    tax                             ; X = phase * 2
    lda f:fv2_ph_type, x
    sep #$20
    .a8
    cmp z:ES_FV2_WIN
    beq :+
    rts                             ; not this window's turn
:   .a8                             ; A = the window type
    ; ---- the top band: too late to finish before the picture? (rem-2 N2) ---
    cmp #2
    bne @in_time
    FV2_VLINE
    cmp f:fv2_ph_vlate, x           ; (the word's low byte)
    bcc @in_time
    jmp fv2_guard_fail              ; skipped: nothing written; RESYNC (tail)
@in_time:
    .a8
    rep #$20
    .a16
    ; ---- the destination: region base + this phase's offset -----------------
    lda f:fv2_ph_z, x
    bne @shared
    phx
    lda z:ES_FV2_FRONT
    eor #2
    tax                             ; the HIDDEN buffer
    lda f:fv2_excl_tab, x
    plx
    bra @based
@shared:
    .a16
    ; FAIL CLOSED (rem-2 N1): the shared region is drawn by the picture on
    ; screen too, so from the first shared byte until the flip the screen
    ; shows the backdrop (TM = 0, CGRAM word 0 = black). The shared pair
    ; runs in the VBlank and the top band, where no picture line is drawn,
    ; so a flip on time shows nothing of this; a flip that never comes
    ; (a short transfer, the late guard, a lost window, a re-seek) leaves
    ; the screen black instead of a picture with new tiles in its last rows.
    sep #$20
    .a8
    stz a:$212C                     ; TM: nothing (the flip restores BG1)
    rep #$20
    .a16
    lda #ES_V_FV2_CHR_Z
@based:
    .a16
    clc
    adc f:fv2_ph_off, x
    pha                             ; WIDTH-RISK: VMADD, pushed A16 (2 B)
    lda f:fv2_ph_len, x
    pha                             ; WIDTH-RISK: length, pushed A16 (2 B)
    ; ---- bookkeeping: the next phase (wrapping to this run's first) ---------
    lda z:ES_FV2_PHASE
    inc a
    cmp f:ES_FV2_CTL_LONG + FV2_C_PHN
    bcc :+
    lda f:ES_FV2_CTL_LONG + FV2_C_PH0
:   sta z:ES_FV2_PHASE
    ply                             ; length (A16 pull of the A16 push)
    plx                             ; VMADD
    sep #$20
    .a8
    lda z:ES_FV2_WIN
    cmp #1
    beq @vbl
    jsr fv2_dma_band
    bra @moved
@vbl:
    .a8
    jsr fv2_dma_vbl
@moved:
    .a8                             ; Y = DAS left, Z = whole
    beq @whole
    rep #$20
    .a16
    lda z:ES_FV2_WIN
    and #$00FF
    asl a
    tax
    lda f:fv2_fcode, x
    jsr fv2_fail                    ; -> RESYNC: no flip, the NMI re-seeks
    sep #$20
    .a8
    rts
@whole:
    .a8
    ; ---- the run's last phase just ran? the palette, then the flip (whose
    ; end line is the window's: measured at the show) -------------------------
    rep #$20
    .a16
    lda z:ES_FV2_PHASE
    cmp f:ES_FV2_CTL_LONG + FV2_C_PH0
    beq fv2_flip
    sep #$20
    .a8
    jsr fv2_vcount                  ; A16 = the line the DMA ended on
    .a16
    jsr fv2_note_end                ; (keeps A = that line)
    ; ---- ENDED WHERE THE PPU STILL TAKES WRITES? (rem-3) --------------------
    ; DAS 0 says every byte LEFT the port, not that every byte LANDED: a
    ; VRAM write during a drawn line is dropped. The VBlank window's writes
    ; land only while V >= 225 (VBlank) — the V counter wraps to 0 at the
    ; frame's end, and line 0 is drawn as far as VRAM is concerned until the
    ; gate's first transfer blanks it (measured: a VBlank window that ran
    ; ~0.1 line into line 0 lost its last 14 bytes). The top band's land
    ; only before the gate opens the picture, during line FV2_DL_TOP's
    ; HBlank: an end latched ON that line may be either side of it, so it
    ; counts as past. Such a window moved whole but may have lost its tail,
    ; so it FAILS like a short one (DAS reported 0): no flip from it, the
    ; stream re-seeks, and a shared-region failure leaves the picture hidden.
    pha                             ; WIDTH-RISK: pushed A16 (2 B), pulled A16
    lda z:ES_FV2_WIN                ;   on both arms below
    and #$00FF
    cmp #1
    bne @not_vbl
    lda 1, s
    cmp #225
    bcs @landed                     ; still in VBlank: every write landed
    bra @dropped
@not_vbl:
    .a16
    cmp #2
    bne @landed                     ; the bottom band runs into VBlank: safe
    lda 1, s
    cmp #FV2_DL_TOP
    bcc @landed
@dropped:
    .a16
    pla                             ; WIDTH-RISK: pulled A16 (the 2 B pushed)
    lda z:ES_FV2_WIN
    and #$00FF
    asl a
    tax
    ldy #0                          ; DAS left: 0 (late, not short)
    lda f:fv2_fcode, x
    jsr fv2_fail                    ; -> RESYNC: no flip, the NMI re-seeks
    sep #$20
    .a8
    rts
@landed:
    .a16
    pla                             ; WIDTH-RISK: pulled A16 (the 2 B pushed)
    sep #$20
    .a8
    rts

; --- fv2_flip: the palette, the sequence check, the flip, the clock -----------
; In: A16/I16 (a tail of fv2_window, in the top band). Out: A8/I16. The
; picture is hidden on entry (TM = 0 since the shared pair began); only a
; flip whose palette moved whole, on time, with the right sequence word
; shows it again.
fv2_flip:
    .a16
    .i16
    sep #$20
    .a8
    FV2_VLINE
    cmp #FV2_VLATE_PAL              ; the palette DMA would reach the picture?
    bcc :+
    jmp fv2_guard_fail              ; skipped: CGRAM untouched, still hidden
:   .a8
    ; ---- the sequence word: palette word 0, read by the CPU off the data
    ; port (the DMA then sends words 1-255, so CGRAM word 0 — the backdrop
    ; and every index-0 pixel — is never anything but black) ----------------
    lda a:ES_H_FV2_BC_SRC           ; low byte
    xba
    lda a:ES_H_FV2_BC_SRC           ; high byte
    xba
    rep #$20
    .a16
    pha                             ; WIDTH-RISK: pushed A16 (2 B), pulled at
    sep #$20                        ;   @seq_ok or on the palette failure
    .a8
    jsr fv2_dma_pal
    beq @pal_ok
    rep #$20
    .a16
    pla                             ; WIDTH-RISK: pulled A16 (the 2 B pushed)
    lda #FV2_FC_PAL
    jsr fv2_fail                    ; no flip; the picture stays hidden (the
    sep #$20                        ;   shared region and CGRAM are mixed)
    .a8
    rts
@pal_ok:
    .a8
    FV2_VLINE
    cmp #FV2_VLATE_SHOW             ; the show itself past the deadline?
    rep #$20
    .a16
    bcc :+
    pla                             ; WIDTH-RISK: pulled A16 (the 2 B pushed)
    jmp fv2_guard_fail              ; no flip; still hidden (tail)
:   .a16                            ; (reached by bcc, A16)
    ; ---- the sequence check, BEFORE the show: a mismatch flips but keeps
    ; the picture hidden (stale or underrun data from the cart) -------------
    lda z:ES_FV2_FLAGS
    and #.loword(~FV2_F_SEQBAD)
    sta z:ES_FV2_FLAGS
    lda z:ES_FV2_FRAME
    and #FV2_SEQ_MASK
    cmp 1, s
    beq :+
    lda z:ES_FV2_FLAGS
    ora #FV2_F_SEQBAD
    sta z:ES_FV2_FLAGS
:   .a16                            ; (reached by beq, A16)
    ; ---- the flip ------------------------------------------------------------
    lda z:ES_FV2_FRONT
    eor #2
    sta z:ES_FV2_FRONT
    tax
    sep #$20
    .a8
    jsr fv2_show                    ; before the picture's first line
    lda z:ES_FV2_FLAGS
    and #FV2_F_SEQBAD
    bne :+
    lda #FV2_TM_PICTURE
    sta a:$212C                     ; TM: the picture again (fail-closed end)
:   .a8                             ; (reached by bne, A8)
    rep #$20
    .a16
    jsr fv2_vcount_a16              ; the top band's deadline is met HERE: the
    jsr fv2_note_end                ;   picture registers are set. What follows
                                    ;   is bookkeeping (CPU only, no PPU/DMA),
                                    ;   free to run into the picture's lines
    ; ---- the sequence mismatch's bookkeeping ---------------------------------
    lda z:ES_FV2_FLAGS
    and #FV2_F_SEQBAD
    beq @seq_ok
    lda 1, s
    sta f:ES_FV2_DIAG_LONG + FV2_D_SEQGOT
    lda f:ES_FV2_DIAG_LONG + FV2_D_SEQBAD
    inc a
    sta f:ES_FV2_DIAG_LONG + FV2_D_SEQBAD
@seq_ok:
    .a16
    pla                             ; WIDTH-RISK: pulled A16 (the 2 B pushed)
    ; ---- frame 0: the soundtrack starts and the clock with it, right after
    ; its flip, a line or two before its first picture line is drawn
    ; (docs/105 §6) -------------------------------------------------------
    lda z:ES_FV2_FRAME
    bne @no_go
    lda f:ES_SM_FRAME_LONG
    sta f:ES_FV2_CTL_LONG + FV2_C_CLOCK0
    lda z:ES_FV2_FLAGS
    ora #FV2_F_CLOCK
    sta z:ES_FV2_FLAGS
    and #FV2_F_AUDIO
    beq @no_go
    sep #$20
    .a8
    lda #MSU1_CTL_ONCE
    jsr msu1_go
    rep #$20
    .a16
@no_go:
    .a16
    lda f:ES_FV2_DIAG_LONG + FV2_D_FLIPS
    inc a
    sta f:ES_FV2_DIAG_LONG + FV2_D_FLIPS
    lda z:ES_FV2_FRAME
    sta z:ES_FV2_SHOWN
    inc a
    sta z:ES_FV2_FRAME
    cmp z:ES_FV2_COUNT
    bcc @more
    lda #FV2_ST_DONE                ; the last frame: hold it
    sta z:ES_FV2_STATE
    bra @measure
@more:
    .a16
    ; ---- on the clock? frame k is due PF * k VBlanks after frame 0 --------
    lda z:ES_FV2_SHOWN
    jsr fv2_times_pf
    clc
    adc f:ES_FV2_CTL_LONG + FV2_C_CLOCK0
    cmp f:ES_SM_FRAME_LONG
    beq @on_time
    lda f:ES_FV2_DIAG_LONG + FV2_D_LATEFL
    inc a
    sta f:ES_FV2_DIAG_LONG + FV2_D_LATEFL
    bra @resync
@on_time:
    .a16
    lda z:ES_FV2_FLAGS
    and #FV2_F_SEQBAD
    beq @measure
@resync:
    .a16
    lda #FV2_ST_RESYNC              ; the NMI re-seeks to the frame due
    sta z:ES_FV2_STATE
@measure:
    .a16
    sep #$20
    .a8
    rts

; --- fv2_times_pf: A16 = A16 x this play's display frames a video frame ------
; In: A16. Out: A16. Clobbers nothing else.
fv2_times_pf:
    .a16
    .i16
    pha                             ; WIDTH-RISK: pushed A16 (2 B)
    asl a                           ; x 2
    pha                             ; WIDTH-RISK: pushed A16 (2 B)
    lda f:ES_FV2_CTL_LONG + FV2_C_PF
    cmp #FV2_PER_SLOW               ; C = 1: three (pla keeps C)
    pla                             ; WIDTH-RISK: pulled A16 (x 2)
    bcc :+
    clc
    adc 1, s                        ; x 3
:   sta 1, s
    pla                             ; WIDTH-RISK: pulled A16 (the result)
    rts

; --- fv2_vcount_a16: fv2_vcount from A16 -------------------------------------
fv2_vcount_a16:
    .a16
    .i16
    sep #$20
    .a8
    jmp fv2_vcount

; --- fv2_guard_fail: a top-band step was too late to start (rem-2 N2) --------
; In: A8 or A16 (either: it sets its own), I16. Out: A8/I16 — a tail for
; fv2_window and fv2_flip. Counts it (GUARD, the line it was caught on, and
; LATE: the status screen's OVERRUN) and hands the stream to the NMI to
; re-seek; the caller writes nothing more. Clobbers A, X.
fv2_guard_fail:
    .i16
    sep #$20
    .a8
    jsr fv2_vcount                  ; A16 = V (just after the check)
    .a16
    sta f:ES_FV2_DIAG_LONG + FV2_D_GLINE
    lda f:ES_FV2_DIAG_LONG + FV2_D_GUARD
    inc a
    sta f:ES_FV2_DIAG_LONG + FV2_D_GUARD
    lda f:ES_FV2_DIAG_LONG + FV2_D_LATE
    inc a
    sta f:ES_FV2_DIAG_LONG + FV2_D_LATE
    lda #FV2_ST_RESYNC
    sta z:ES_FV2_STATE
    sep #$20
    .a8
    rts

; --- fv2_note_end: record a window's end line (A16 in), count an overrun -----
; In: A16/I16, A = the V counter, ES_FV2_WIN = the window type. Out: A16.
; Clobbers X; A is kept. The VBlank window's end is in 225..261 when on
; time; a wrap past the frame's end reads as a small number and counts as
; late. The top band's deadline line FV2_DL_TOP is ON time (rem-3, audit-3
; R8): the picture's first line is drawn on the next one, so the show's
; register writes (the end fv2_flip measures) still reach it whole. A top-
; band DMA that ends on that line is a different matter — the gate opens
; the picture in its HBlank — and fv2_window fails it as possibly dropped.
fv2_note_end:
    .a16
    .i16
    pha
    lda z:ES_FV2_WIN
    and #$00FF
    asl a
    tax                             ; X = type * 2
    lda 1, s
    cmp f:ES_FV2_DIAG_LONG + FV2_D_END, x
    bcc :+
    sta f:ES_FV2_DIAG_LONG + FV2_D_END, x   ; the latest end so far
:   cpx #2
    beq @vb_end
    lda 1, s
    cmp f:fv2_deadline, x
    bcc @ok
    cpx #4                          ; the top band: its deadline line itself
    bne @late                       ;   is on time (rem-3; see below)
    cmp #FV2_DL_TOP + 1
    bcc @ok
    bra @late
@vb_end:
    .a16
    lda 1, s
    cmp #225
    bcs @ok
@late:
    .a16
    lda f:ES_FV2_DIAG_LONG + FV2_D_LATE
    inc a
    sta f:ES_FV2_DIAG_LONG + FV2_D_LATE
@ok:
    .a16
    pla
    rts

; =============================================================================
; fv2_resync — re-seek the stream (NMI hook, state RESYNC)
; =============================================================================
; In/out: A16/I16, DB=0. Clobbers A, X, Y. The target: with the clock
; running, the first frame that can be put up ON TIME after the seek, given
; FV2_C_SLACK VBlanks for the chip to come ready (fv2_lead says why "+ 1 +
; PF"); before the clock runs (frame 0 not yet up), the frame that was being
; streamed. Past the stream's end: DONE, the shown frame held.
fv2_resync:
    .a16
    .i16
    lda z:ES_FV2_FRAME
    tay                             ; Y = the target, at least the current
    lda z:ES_FV2_FLAGS
    and #FV2_F_CLOCK
    beq @target
    ; R = (frame + 1 + PF + slack - clock0) - PF * target; step the target
    ; up one video frame while R > 0 (bounded by how late the stream is)
    lda f:ES_SM_FRAME_LONG
    sec
    adc f:ES_FV2_CTL_LONG + FV2_C_PF          ; + 1 + PF (carry set)
    clc
    adc f:ES_FV2_CTL_LONG + FV2_C_SLACK
    sec
    sbc f:ES_FV2_CTL_LONG + FV2_C_CLOCK0
    pha                             ; WIDTH-RISK: pushed A16 (2 B)
    tya
    jsr fv2_times_pf
    eor #$FFFF
    sec
    adc 1, s                        ; R = N - PF * target
    sta 1, s
@step:
    .a16
    lda 1, s
    bmi @done_step
    beq @done_step
    iny
    sec
    sbc f:ES_FV2_CTL_LONG + FV2_C_PF
    sta 1, s
    bra @step
@done_step:
    .a16
    pla                             ; WIDTH-RISK: pulled A16 (the 2 B pushed)
@target:
    .a16
    tya
    cmp z:ES_FV2_COUNT
    bcc :+
    lda #FV2_ST_DONE                ; past the end: hold what is shown
    sta z:ES_FV2_STATE
    rts
:   sta z:ES_FV2_FRAME
    lda f:ES_FV2_CTL_LONG + FV2_C_PH0
    sta z:ES_FV2_PHASE
    lda f:ES_FV2_DIAG_LONG + FV2_D_RESYNC
    inc a
    sta f:ES_FV2_DIAG_LONG + FV2_D_RESYNC
    jsr fv2_seek_frame
    lda #FV2_ST_SEEK
    sta z:ES_FV2_STATE
    rts

; --- fv2_seek_frame: seek the data port to record ES_FV2_FRAME ----------------
; In/out: A16/I16. Clobbers A, X, Y. offset = base + frame << 15.
fv2_seek_frame:
    .a16
    .i16
    lda z:ES_FV2_FRAME
    lsr a                           ; C = bit 0 -> offset bit 15
    tay                             ; Y = frame >> 1 (offset bits 16-31)
    lda #0
    ror a                           ; A = $8000 or 0
    clc
    adc z:ES_FV2_BASE
    tax
    tya
    adc z:ES_FV2_BASE + 2
    tay
    jmp msu1_seek_start

; --- fv2_lead: how a RUN started in THIS NMI lands against the clock ----------
; In/out: A16/I16. Out: A = signed VBlanks. A stream set running in the NMI
; hook of display frame n (ES_SM_FRAME = S, before this NMI's increment)
; flips its first frame in the top band of display frame n + 1 + PF (the
; hook returns without a window; phase 0 is the NEXT bottom band), when
; ES_SM_FRAME reads S + 1 + PF. That frame is due at clock0 + PF * frame.
; 0 = exactly on time; < 0 = early (wait a VBlank); > 0 = late.
fv2_lead:
    .a16
    .i16
    lda z:ES_FV2_FRAME
    jsr fv2_times_pf
    clc
    adc f:ES_FV2_CTL_LONG + FV2_C_CLOCK0
    pha                             ; WIDTH-RISK: pushed A16 (2 B)
    lda f:ES_SM_FRAME_LONG
    sec
    adc f:ES_FV2_CTL_LONG + FV2_C_PF          ; S + 1 + PF
    sec
    sbc 1, s
    ply                             ; WIDTH-RISK: drop the 2 B (Y is I16)
    tax                             ; set N/Z from A for the caller
    rts

; =============================================================================
; mfv2_irq — the scanline IRQ: the top and bottom bands' windows
; =============================================================================
; The composing ROM points the IRQ vector here (SF_IRQ_VECTOR). Which band
; fired is read off the V counter, not remembered, so a missed or extra IRQ
; cannot leave the two out of step; the handler re-arms the timer for the
; other band through the irq feature's own irq_arm_v.
; WIDTH-RISK: interrupt entry — width unknown. Full push, explicit widths,
; DB and D set to 0 here (template-wide anyway), full restore, rti.
mfv2_irq:
    rep #$30
    .a16
    .i16
    pha
    phx
    phy
    phb
    phd
    lda #0
    tcd                             ; D = $0000
    sep #$20
    .a8
    pha
    plb                             ; DB = $00
    lda a:$4211                     ; TIMEUP: acknowledge, or it re-fires
    rep #$20
    .a16
    lda f:ES_FV2_DIAG_LONG + FV2_D_IRQS
    inc a
    sta f:ES_FV2_DIAG_LONG + FV2_D_IRQS
    sep #$20
    .a8
    jsr fv2_vcount                  ; A16 = the entry line
    .a16
    cmp #FV2_V_SPLIT
    bcs @bottom
    sta f:ES_FV2_DIAG_LONG + FV2_D_ENTRY + 2
    lda #FV2_V_BOTTOM
    jsr irq_arm_v                   ; next: the bottom band
    sep #$20
    .a8
    lda #2
    jsr fv2_window
    bra @out
@bottom:
    .a16
    sta f:ES_FV2_DIAG_LONG + FV2_D_ENTRY
    lda #FV2_V_TOP
    jsr irq_arm_v                   ; next: the top band
    sep #$20
    .a8
    lda #0
    jsr fv2_window
@out:
    .a8
    rep #$30
    .a16
    .i16
    pld
    plb
    ply
    plx
    pla
    rti

; =============================================================================
; mfv2_nmi — the VBlank window, the seek's non-blocking wait, the re-seek
; =============================================================================
; CONTRACT mfv2_nmi
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      SEEK: one DATA BUSY poll; ready -> RUN (the stream starts at
;             the next bottom band) — with the clock running, only on the
;             VBlank that puts the target frame up on time (early: wait;
;             late: re-seek with more slack). RESYNC: the re-seek
;             (fv2_resync). RUN: the VBlank phase's transfer
;   clobbers: A, X, Y, N, Z, C
;   assumes:  called from sm_nmi_hook in VBlank; the only VRAM writer there
;   tail:     rts
mfv2_nmi:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "mfv2_nmi"
    lda z:ES_FV2_STATE
    cmp #FV2_ST_SEEK
    beq @seek
    cmp #FV2_ST_RESYNC
    beq @reseek
    lda #1
    jmp fv2_window
@seek:
    .a8
    jsr msu1_data_ready             ; one poll: busy -> try next VBlank
    beq :+
    rts
:   rep #$20
    .a16
    lda z:ES_FV2_FLAGS
    and #FV2_F_CLOCK
    beq @run
    jsr fv2_lead
    beq @run
    bmi @wait                       ; early: the data waits for the VBlank
    ; late: the seek took longer than its slack. Give the next one what
    ; this one needed, and re-seek.
    clc
    adc f:ES_FV2_CTL_LONG + FV2_C_SLACK
    sta f:ES_FV2_CTL_LONG + FV2_C_SLACK
    bra @reseek16
@wait:
    .a16
    sep #$20
    .a8
    rts
@run:
    .a16
    sep #$20
    .a8
    lda #FV2_ST_RUN
    sta z:ES_FV2_STATE
    rts
@reseek:
    .a8
    rep #$20
    .a16
@reseek16:
    .a16
    jsr fv2_resync
    sep #$20
    .a8
    rts

; =============================================================================
; mfv2_probe / mfv2_arm / mfv2_play / mfv2_stop / mfv2_at_boundary /
; mfv2_disarm — the main-thread API
; =============================================================================
; --- mfv2_probe: is there a valid v2 stream for this console? ----------------
; CONTRACT mfv2_probe
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      C = 0: a valid header with a non-empty normal stream for this
;             console's region; ES_FV2_COUNT / ES_FV2_BASE / ES_FV2_FLAGS
;             (b0) set from it, and fv2_ctl's copy of both of the region's
;             streams (the slow one's count 0 when the file has none).
;             C = 1: none (no chip, no file, a v1 file, a bad field, or
;             zero frames)
;   clobbers: A, X, Y, N, Z, C
;   assumes:  main thread, no stream running (it seeks to offset 0, blocking)
;   tail:     rts
mfv2_probe:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "mfv2_probe"
    stz z:ES_FV2_COUNT
    stz z:ES_FV2_FLAGS
    lda #0
    sta f:ES_FV2_CTL_LONG + FV2_C_COUNT
    sta f:ES_FV2_CTL_LONG + FV2_C_SCOUNT
    sep #$20
    .a8
    lda a:$213F                     ; STAT78: b4 = PAL console
    and #$10
    beq :+
    lda #FV2_F_PAL
    sta z:ES_FV2_FLAGS
:   rep #$20
    .a16
    lda z:ES_MSU_ON
    bne :+
    sec
    rts
:   ldx #0
    ldy #0
    jsr msu1_seek                   ; offset 0, DATA BUSY waited
    bcc :+
    rts
:   ldx #0
@magic:
    .a16
    jsr msu1_read
    sep #$20
    .a8
    cmp f:fv2_magic, x
    rep #$20
    .a16
    bne @bad
    inx
    cpx #4
    bcc @magic
    jsr @read16
    cmp #FV2_VERSION
    bne @bad
    jsr @read16                     ; +6 reserved
    jsr @read16
    cmp #(FV2_W_TILES | (FV2_H_TILES << 8))
    bne @bad
    jsr @read16
    cmp #(FV2_PER_FRAME | (8 << 8))
    bne @bad
    ; ---- +12: the NTSC stream, +18: the PAL stream ---------------------------
    ldx #FV2_C_COUNT
    jsr @stream                     ; -> fv2_ctl + 0..5
    jsr @read16                     ; +24 record bytes / 256
    cmp #FV2_REC_PAGES
    bne @bad
    ; ---- +26: the slow streams (+28 NTSC, +34 PAL), if the file has them ---
    jsr @read16
    cmp #FV2_PER_SLOW
    bne @no_slow                    ; 0 (an older v2 file) or unknown
    ldx #FV2_C_SCOUNT
    jsr @stream                     ; -> fv2_ctl + 6..11
@no_slow:
    .a16
    lda f:ES_FV2_CTL_LONG + FV2_C_COUNT
    beq @bad
    sta z:ES_FV2_COUNT
    lda f:ES_FV2_CTL_LONG + FV2_C_BASE
    sta z:ES_FV2_BASE
    lda f:ES_FV2_CTL_LONG + FV2_C_BASE + 2
    sta z:ES_FV2_BASE + 2
    clc
    rts
@bad:
    .a16
    stz z:ES_FV2_COUNT
    lda #0
    sta f:ES_FV2_CTL_LONG + FV2_C_COUNT
    sta f:ES_FV2_CTL_LONG + FV2_C_SCOUNT
    sec
    rts
; @stream: read an NTSC (count, offset) and a PAL one; keep this region's
; at fv2_ctl + X (count, base lo, base hi). Clobbers A, Y.
@stream:
    .a16
    lda z:ES_FV2_FLAGS
    and #FV2_F_PAL
    beq :+
    jsr @read16                     ; skip NTSC count + offset (6 B)
    jsr @read16
    jsr @read16
:   jsr @read16
    sta f:ES_FV2_CTL_LONG, x
    jsr @read16
    sta f:ES_FV2_CTL_LONG + 2, x
    jsr @read16
    sta f:ES_FV2_CTL_LONG + 4, x
    lda z:ES_FV2_FLAGS
    and #FV2_F_PAL
    bne :+
    jsr @read16                     ; skip PAL count + offset (6 B)
    jsr @read16
    jsr @read16
:   rts
@read16:
    .a16
    phx
    jsr msu1_read
    pha
    jsr msu1_read
    xba
    ora 1, s
    sta 1, s
    pla
    plx
    rts

fv2_magic:
    .byte "SFMV"

; --- mfv2_arm: the buffers, the gate, black, and the header ------------------
; CONTRACT mfv2_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      both tilemaps built (the picture's 504 cells name their
;             buffer's tiles, every other cell the blank tile), the blank tile
;             zeroed, CGRAM black, BG1 on buffer A in mode 3 alone on the main
;             screen, the letterbox gate armed (blank_bands), the diagnostics
;             zeroed. With a valid stream (mfv2_probe): ES_FV2_STATE = IDLE,
;             else OFF
;   clobbers: A, X, Y, N, Z, C
;   assumes:  scene enter (forced blank, NMI masked); msu1_init has run
;   tail:     rts
mfv2_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "mfv2_arm"
    lda #FV2_ST_OFF
    sta z:ES_FV2_STATE
    stz z:ES_FV2_PHASE
    stz z:ES_FV2_FRAME
    stz z:ES_FV2_FRONT              ; A on screen, B hidden
    stz z:ES_FV2_WIN
    lda #$FFFF
    sta z:ES_FV2_SHOWN
    ldx #(FV2_DIAG_BYTES - 2)
:   lda #0
    sta f:ES_FV2_DIAG_LONG, x
    dex
    dex
    bpl :-
    ldx #(FV2_CTL_BYTES - 2)
:   lda #0
    sta f:ES_FV2_CTL_LONG, x
    dex
    dex
    bpl :-
    ; ---- the two tilemaps ------------------------------------------------
    sep #$20
    .a8
    lda #$80
    sta a:$2115                     ; VMAIN: +1 word after the high byte
    rep #$20
    .a16
    ldx #0
    jsr @fill_map
    ldx #2
    jsr @fill_map
    ; ---- the blank tile: 32 zero words ---------------------------------------
    lda #(ES_V_FV2_CHR_Z + FV2_BLANK * 32)
    sta a:$2116
    ldx #32
:   stz a:$2118
    dex
    bne :-
    ; ---- CGRAM black (the first frame's palette replaces it at its flip) ----
    sep #$20
    .a8
    stz a:$2121
    ldx #FV2_PAL_BYTES
:   stz a:$2122
    dex
    bne :-
    ; ---- the display shape ---------------------------------------------------
    lda #$FF
    sta a:$4201                     ; WRIO: bit 7 = 1, so $2137 latches the
                                    ;   V counter the guard reads (R7)
    lda #$03
    sta a:$2105                     ; BGMODE 3: BG1 8bpp
    lda #FV2_TM_PICTURE
    sta a:$212C                     ; TM: BG1 alone
    stz a:$210D                     ; BG1HOFS = 0
    stz a:$210D
    lda #<-1
    sta a:$210E                     ; BG1VOFS = -1: map row r = lines 8r..8r+7
    sta a:$210E
    ldx #0
    jsr fv2_show                    ; BG1 on buffer A
    rep #$20
    .a16
    ; ---- the letterbox gate ---------------------------------------------------
    lda #FV2_TOP
    ldx #FV2_LINES
    jsr bb_arm
    ; ---- the stream ----------------------------------------------------------
    jsr mfv2_probe
    bcs :+
    lda #FV2_ST_IDLE
    sta z:ES_FV2_STATE
:   rts

; @fill_map: tilemap X (0 = A, 2 = B). Row-major over all 32x32 cells; the
; picture's cell i names tile i of the exclusive region (i < 344) or tile
; i - 344 of the shared region, counted from the buffer's character base.
@fill_map:
    .a16
    .i16
    lda f:fv2_map_tab, x
    sta a:$2116
    lda f:fv2_zoff_tab, x
    sta z:ES_FV2_WIN                ; scratch: the shared region's tile 0
    ldy #0                          ; Y = the picture cell index
    ldx #0                          ; X = the map cell index (0..1023)
@cell:
    .a16
    txa
    and #31                         ; the column
    cmp #FV2_COL0
    bcc @blank
    cmp #(FV2_COL0 + FV2_W_TILES)
    bcs @blank
    txa
    cmp #(FV2_ROW0 * 32)
    bcc @blank
    cmp #((FV2_ROW0 + FV2_H_TILES) * 32)
    bcs @blank
    tya
    cmp #FV2_X_TILES
    bcc :+
    clc
    adc z:ES_FV2_WIN
    sec
    sbc #FV2_X_TILES                ; shared tile (i - 344), from the base
:   sta a:$2118
    iny
    bra @next
@blank:
    .a16
    lda z:ES_FV2_WIN
    clc
    adc #FV2_BLANK
    sta a:$2118
@next:
    .a16
    inx
    cpx #FV2_MAP_CELLS
    bcc @cell
    rts

; --- mfv2_play: start the stream from its first frame ------------------------
; CONTRACT mfv2_play
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = MFV2_PLAY_* bits. AUDIO: start the cued MSU-1 track
;             (msu1_cue) right after the first frame's flip, a line before
;             it is drawn. SLOW: play the region's slow stream (3 display
;             frames a video frame) when the file has one; else the normal
;             stream (ES_FV2_FLAGS' SLOW bit says which plays)
;   out:      C = 0: the seek is issued (SEEK; the NMI hook polls DATA BUSY
;             and the windows run from the next bottom band). C = 1: no
;             valid stream (OFF)
;   clobbers: A, X, Y, N, Z, C
;   assumes:  main thread
;   tail:     rts
mfv2_play:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "mfv2_play"
    tax
    lda z:ES_FV2_STATE
    cmp #FV2_ST_OFF
    bne :+
    sec
    rts
:   lda #FV2_ST_IDLE
    sta z:ES_FV2_STATE              ; the windows stand still from here
    lda z:ES_FV2_FLAGS
    and #FV2_F_PAL
    sta z:ES_FV2_FLAGS              ; the clock stops: frame 0 restarts it
    txa
    and #MFV2_PLAY_AUDIO
    beq :+
    lda z:ES_FV2_FLAGS
    ora #FV2_F_AUDIO
    sta z:ES_FV2_FLAGS
    ; ---- which stream: the normal run (phases 0-5) or the slow one (6-14) -
:   lda #FV2_PH_N0
    sta f:ES_FV2_CTL_LONG + FV2_C_PH0
    lda #FV2_PH_NN
    sta f:ES_FV2_CTL_LONG + FV2_C_PHN
    lda #FV2_PER_FRAME
    sta f:ES_FV2_CTL_LONG + FV2_C_PF
    ldy #FV2_C_COUNT
    txa
    and #MFV2_PLAY_SLOW
    beq @chosen
    lda f:ES_FV2_CTL_LONG + FV2_C_SCOUNT
    beq @chosen                     ; no slow stream: the normal one plays
    lda #FV2_PH_S0
    sta f:ES_FV2_CTL_LONG + FV2_C_PH0
    lda #FV2_PH_SN
    sta f:ES_FV2_CTL_LONG + FV2_C_PHN
    lda #FV2_PER_SLOW
    sta f:ES_FV2_CTL_LONG + FV2_C_PF
    lda z:ES_FV2_FLAGS
    ora #FV2_F_SLOW
    sta z:ES_FV2_FLAGS
    ldy #FV2_C_SCOUNT
@chosen:
    .a16
    tyx
    lda f:ES_FV2_CTL_LONG, x
    sta z:ES_FV2_COUNT
    lda f:ES_FV2_CTL_LONG + 2, x
    sta z:ES_FV2_BASE
    lda f:ES_FV2_CTL_LONG + 4, x
    sta z:ES_FV2_BASE + 2
    lda #1
    sta f:ES_FV2_CTL_LONG + FV2_C_SLACK
    lda f:ES_FV2_CTL_LONG + FV2_C_PH0
    sta z:ES_FV2_PHASE
    stz z:ES_FV2_FRAME
    jsr fv2_seek_frame              ; non-blocking: the NMI waits it out
    lda #FV2_ST_SEEK
    sta z:ES_FV2_STATE
    clc
    rts

; --- mfv2_stop: stand the windows still (the main thread is about to use
; the chip, e.g. msu1_cue) ------------------------------------------------
; CONTRACT mfv2_stop
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      ES_FV2_STATE = IDLE unless OFF: no window transfers and the
;             NMI issues no seek until mfv2_play
;   clobbers: A, N, Z, C
;   tail:     rts
mfv2_stop:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "mfv2_stop"
    lda z:ES_FV2_STATE
    cmp #FV2_ST_OFF
    beq :+
    lda #FV2_ST_IDLE
    sta z:ES_FV2_STATE
:   rts

; --- mfv2_at_boundary: may the stream be restarted without a torn picture? ---
; CONTRACT mfv2_at_boundary
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      Z set: yes — the stream is not running, or nothing of the
;             hidden frame is in the SHARED region yet (the next window is
;             the first of a video frame, or the window that ran last wrote
;             only the hidden buffer's exclusive region). A restart there
;             leaves the picture on screen whole: the new stream's first
;             windows write the hidden buffer only.
;             (rem-2: "the next window is the first of a video frame" alone
;             was only ever seen by a main thread the top-band IRQ had held
;             up until after the flip; with the NMI's tail reclaimed the main
;             thread resumes before line 1, where phase 0 is never pending.)
;   clobbers: A, X, N, Z, C
;   tail:     rts
mfv2_at_boundary:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "mfv2_at_boundary"
    lda z:ES_FV2_STATE
    cmp #FV2_ST_RUN
    bne @yes
    lda z:ES_FV2_PHASE
    cmp f:ES_FV2_CTL_LONG + FV2_C_PH0
    beq @at_first                   ; Z set: a video frame's first window
    asl a
    tax
    lda f:fv2_ph_z - 2, x           ; the window that ran last: Z set when it
@at_first:                          ;   was exclusive
    .a16
    rts
@yes:
    .a16
    lda #0
    rts

; --- mfv2_disarm: the scene is leaving ----------------------------------------
; CONTRACT mfv2_disarm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      ES_FV2_STATE = OFF; the band IRQ's timer parked past every
;             frame's end (irq_disarm) — no band window fires again, whatever
;             the next scene enables in NMITIMEN (audit-1 F6)
;   clobbers: A, N, Z
;   assumes:  scene exit (scene_mgr's switch: forced blank, NMI masked);
;             the gate's channel is cleared by scene_mgr's shadow clear
;   tail:     rts
mfv2_disarm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "mfv2_disarm"
    lda #FV2_ST_OFF
    sta z:ES_FV2_STATE
    jmp irq_disarm
