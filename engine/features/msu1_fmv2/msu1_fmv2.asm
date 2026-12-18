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
;          +24 u16 record bytes / 256 (128)  +26..63 zero
;   record (32,768 B): tiles 0-343 (22,016 B) | tiles 344-503 (10,240 B) |
;                      the palette, 256 BGR555 words (512 B)
;
; Two streams in one file: the NTSC one at 30.05 fps (60.10 Hz / 2) and the
; PAL one at 25.00 fps (50.01 Hz / 2), each sampled from the same timeline by
; the encoder, so either console shows the picture the music is playing.
;
; THE DISPLAY FRAME, NTSC and PAL alike (the PAL VBlank is just longer):
;
;   content lines   0- 39   top band, forced blank (the gate)    W3: IRQ, line 2
;   content lines  40-183   the picture, 224x144, BG1 mode 3
;   content lines 184-223   bottom band, forced blank            W1: IRQ, line 185
;   VBlank                                                        W2: NMI hook
;
; THE VIDEO FRAME = six windows, in stream order (phase = this file's
; ES_FV2_PHASE; window type = phase mod 3):
;
;   phase 0  W1  5,632 B  tiles   0- 87   -> the HIDDEN buffer's exclusive region
;   phase 1  W2  5,120 B  tiles  88-167   -> exclusive
;   phase 2  W3  5,632 B  tiles 168-255   -> exclusive
;   phase 3  W1  5,632 B  tiles 256-343   -> exclusive
;   phase 4  W2  5,120 B  tiles 344-423   -> the SHARED region (chr_z)
;   phase 5  W3  5,120 B  tiles 424-503   -> shared, then 512 B palette -> CGRAM,
;                                            then the flip (BG1SC + BG12NBA);
;                                            frame 0's flip also starts the
;                                            soundtrack (msu1_go)
;
; Phases 0-3 run while the OTHER buffer is still being shown (they land in
; this buffer's own region). Phase 4 runs in the VBlank after the old
; picture's last line and phase 5 in the top band after that, so the shared
; region and CGRAM change only while no picture line is being drawn, and the
; flip lands before the new picture's first line. A buffer on screen is never
; written. Every park of the test harness (scanline 224) therefore sees the
; front buffer whole.
;
; WHY THE PHASE TYPE IS CHECKED PER WINDOW: a window that fires out of turn
; (the stream just started, or a window was missed) transfers nothing; the
; schedule waits for the next window of its type, so a lost window costs a
; display frame, never a misplaced byte.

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
FV2_PER_FRAME  = 2                             ; display frames a video frame

; the scanline IRQs (VTIME counts INTERNAL scanlines; content line L draws
; during internal line L+1 — irq.asm's header)
FV2_V_BOTTOM   = FV2_TOP + FV2_LINES + 1       ; 185: the bottom band's 1st line
FV2_V_TOP      = 1                             ; the top band, one line after the
                                               ;   gate's line-0 write
FV2_V_SPLIT    = 112                           ; an IRQ above it is the top one

; the windows' deadlines, for the overrun count (docs/105 §7)
FV2_DL_BOTTOM  = 224                           ; done before the harness park
FV2_DL_TOP     = FV2_TOP                       ; done before the gate opens

FV2_ST_OFF     = 0                             ; no valid stream
FV2_ST_IDLE    = 1                             ; armed, nothing streaming
FV2_ST_SEEK    = 2                             ; seek issued, DATA BUSY pending
FV2_ST_RUN     = 3                             ; streaming
FV2_ST_DONE    = 4                             ; the last frame is up, held

FV2_F_PAL      = 1                             ; ES_FV2_FLAGS bits
FV2_F_AUDIO    = 2

; ES_FV2_DIAG layout (words)
FV2_D_END      = 0                             ; +0/+2/+4: latest end line per
                                               ;   window type (max)
FV2_D_LATE     = 6                             ; DMA overruns past a deadline
FV2_D_IRQS     = 8                             ; scanline IRQs serviced
FV2_D_FLIPS    = 10                            ; flips
FV2_D_ENTRY    = 12                            ; +12/+14: entry line of the
                                               ;   last bottom / top IRQ

.assert FV2_P1 = FV2_X_TILES * FV2_TILE_BYTES, error, "msu1_fmv2: exclusive part not whole tiles"
.assert FV2_X_TILES + FV2_Z_TILES = FV2_TILES, error, "msu1_fmv2: the two parts must make one frame"
.assert FV2_P1 + FV2_P2 + FV2_PAL_BYTES = 32768, error, "msu1_fmv2: a record is 32 KB"
.assert FV2_WV = 5120, error, "msu1_fmv2: VBlank share drifted from feature.toml's vblank_bytes_per_frame"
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
.assert ES_FV2_DIAG_SIZE >= 16, error, "msu1_fmv2: diag claim size"

FV2_BQ_REGS = $4300 + ES_H_FV2_BQ_CH * 16
FV2_BC_REGS = $4300 + ES_H_FV2_BC_CH * 16
FV2_VQ_REGS = $4300 + ES_H_FV2_VQ_CH * 16

; ---- per-buffer tables (index = buffer: 0 = A, 2 = B) -----------------------
fv2_sc_tab:   .word ES_V_FV2_MAP_A_SC_BASE, ES_V_FV2_MAP_B_SC_BASE
fv2_nba_tab:  .word ES_V_FV2_CHR_X_NBA, ES_V_FV2_CHR_Y_NBA
fv2_excl_tab: .word ES_V_FV2_CHR_X, ES_V_FV2_CHR_Y
fv2_map_tab:  .word ES_V_FV2_MAP_A, ES_V_FV2_MAP_B
fv2_zoff_tab: .word (ES_V_FV2_CHR_Z - ES_V_FV2_CHR_X) / 32
              .word (ES_V_FV2_CHR_Z - ES_V_FV2_CHR_Y) / 32

; ---- per-phase tables (index = phase * 2) ------------------------------------
fv2_ph_type:  .word 0, 1, 2, 0, 1, 2                    ; window type
fv2_ph_z:     .word 0, 0, 0, 0, 1, 1                    ; 1 = shared region
fv2_ph_off:   .word 0                                   ; VRAM word offset
              .word FV2_WB / 2
              .word (FV2_WB + FV2_WV) / 2
              .word (FV2_WB + FV2_WV + FV2_WT) / 2
              .word 0
              .word FV2_WV / 2
fv2_ph_len:   .word FV2_WB, FV2_WV, FV2_WT, FV2_WB      ; VRAM bytes
              .word FV2_WV, FV2_WT - FV2_PAL_BYTES
fv2_deadline: .word FV2_DL_BOTTOM, 0, FV2_DL_TOP        ; per window type

; =============================================================================
; the transfers (A8/I16, DB=0; the data port positioned). DAS armed per
; transfer (single-shot).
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
    rts

; --- fv2_dma_pal: the 512 palette bytes -> CGRAM words 0-255 (band channel) --
fv2_dma_pal:
    .a8
    .i16
    stz a:$2121                     ; CGADD = 0
    ldx #FV2_PAL_BYTES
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
:   rep #$20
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
    lda #ES_V_FV2_CHR_Z
@based:
    .a16
    clc
    adc f:fv2_ph_off, x
    pha                             ; WIDTH-RISK: VMADD, pushed A16 (2 B)
    lda f:fv2_ph_len, x
    pha                             ; WIDTH-RISK: length, pushed A16 (2 B)
    ; ---- bookkeeping: the next phase -----------------------------------------
    lda z:ES_FV2_PHASE
    inc a
    cmp #6
    bcc :+
    lda #0
:   sta z:ES_FV2_PHASE
    ply                             ; length (A16 pull of the A16 push)
    plx                             ; VMADD
    sep #$20
    .a8
    lda z:ES_FV2_WIN
    cmp #1
    beq @vbl
    jsr fv2_dma_band
    bra @measured
@vbl:
    .a8
    jsr fv2_dma_vbl
@measured:
    .a8
    jsr fv2_vcount                  ; A16 = the line the DMA ended on
    .a16
    jsr fv2_note_end
    ; ---- phase 5 just ran? the palette, then the flip ------------------------
    lda z:ES_FV2_PHASE
    beq @flip
    sep #$20
    .a8
    rts
@flip:
    .a16
    sep #$20
    .a8
    jsr fv2_dma_pal
    rep #$20
    .a16
    lda z:ES_FV2_FRONT
    eor #2
    sta z:ES_FV2_FRONT
    tax
    sep #$20
    .a8
    jsr fv2_show                    ; before the picture's first line
    rep #$20
    .a16
    ; ---- the soundtrack starts with frame 0: right after its flip, a line
    ; or two before its first picture line is drawn (docs/105 §6) ---------
    lda z:ES_FV2_FRAME
    bne @no_go
    lda z:ES_FV2_FLAGS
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
    bcc :+
    lda #FV2_ST_DONE                ; the last frame: hold it
    sta z:ES_FV2_STATE
:   jsr fv2_vcount_a16
    jsr fv2_note_end                ; the flip's own end line (the deadline
    sep #$20                        ;   it must meet is the top band's)
    .a8
    rts

; --- fv2_vcount_a16: fv2_vcount from A16 -------------------------------------
fv2_vcount_a16:
    .a16
    .i16
    sep #$20
    .a8
    jmp fv2_vcount

; --- fv2_note_end: record a window's end line (A16 in), count an overrun -----
; In: A16/I16, A = the V counter, ES_FV2_WIN = the window type. Out: A16.
; Clobbers A, X. The VBlank window's end is in 225..261 when on time; a
; wrap past the frame's end reads as a small number and counts as late.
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
; mfv2_nmi — the VBlank window (and the seek's non-blocking wait)
; =============================================================================
; CONTRACT mfv2_nmi
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      SEEK: one DATA BUSY poll; ready -> RUN (the stream starts at
;             the next bottom band). RUN: the VBlank phase's transfer
;   clobbers: A, X, Y, N, Z, C
;   assumes:  called from sm_nmi_hook in VBlank; the only VRAM writer there
;   tail:     rts
mfv2_nmi:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "mfv2_nmi"
    lda z:ES_FV2_STATE
    cmp #FV2_ST_SEEK
    bne @run
    jsr msu1_data_ready             ; one poll: busy -> try next VBlank
    beq :+
    rts
:   lda #FV2_ST_RUN
    sta z:ES_FV2_STATE
    rts
@run:
    .a8
    lda #1
    jmp fv2_window

; =============================================================================
; mfv2_probe / mfv2_arm / mfv2_play — the main-thread API
; =============================================================================
; --- mfv2_probe: is there a valid v2 stream for this console? ----------------
; CONTRACT mfv2_probe
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      C = 0: a valid header with a non-empty stream for this
;             console's region; ES_FV2_COUNT / ES_FV2_BASE / ES_FV2_FLAGS
;             (b0) set from it. C = 1: none (no chip, no file, a v1 file,
;             a bad field, or zero frames)
;   clobbers: A, X, Y, N, Z, C
;   assumes:  main thread, no stream running (it seeks to offset 0, blocking)
;   tail:     rts
mfv2_probe:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "mfv2_probe"
    stz z:ES_FV2_COUNT
    stz z:ES_FV2_FLAGS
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
    lda z:ES_FV2_FLAGS
    and #FV2_F_PAL
    beq :+
    jsr @read16                     ; skip NTSC count + offset (6 B)
    jsr @read16
    jsr @read16
:   jsr @read16
    sta z:ES_FV2_COUNT
    jsr @read16
    sta z:ES_FV2_BASE
    jsr @read16
    sta z:ES_FV2_BASE + 2
    lda z:ES_FV2_COUNT
    beq @bad
    clc
    rts
@bad:
    .a16
    stz z:ES_FV2_COUNT
    sec
    rts
@read16:
    .a16
    jsr msu1_read
    pha
    jsr msu1_read
    xba
    ora 1, s
    sta 1, s
    pla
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
    ldx #(16 - 2)
:   lda #0
    sta f:ES_FV2_DIAG_LONG, x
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
    lda #$03
    sta a:$2105                     ; BGMODE 3: BG1 8bpp
    lda #$01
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
;   in:       A = non-zero: start the cued MSU-1 track (msu1_cue) right
;             after the first frame's flip, a line before it is drawn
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
    cpx #0
    beq :+
    ora #FV2_F_AUDIO
:   sta z:ES_FV2_FLAGS
    stz z:ES_FV2_PHASE
    stz z:ES_FV2_FRAME
    ldx z:ES_FV2_BASE
    ldy z:ES_FV2_BASE + 2
    jsr msu1_seek_start             ; non-blocking: the NMI waits it out
    lda #FV2_ST_SEEK
    sta z:ES_FV2_STATE
    clc
    rts
