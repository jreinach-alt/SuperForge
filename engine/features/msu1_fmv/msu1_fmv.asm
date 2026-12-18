; =============================================================================
; msu1_fmv.asm — full-motion video streamed from the MSU-1 data port
; =============================================================================
; docs/104 §5. The file (tools/gen_msu1.py): a 64-byte header, then one
; record per frame, [CHR 14336][TILEMAP ROWS 1024][PALETTES 192]:
;
;   header +0 "SFMV"  +4 u16 version (1)  +6 u16 frame count
;          +8 u8 width tiles (28)  +9 u8 height tiles (16)
;          +10 u8 vblanks per frame (3)  +11 u8 bpp (4)
;          +12..63 zero
;
; THE CYCLE (three VBlanks a frame, 20 fps on NTSC):
;   VBlank 0  if the hidden buffer holds a whole frame: its 192 palette bytes
;             -> CGRAM words 32-127, then BG1SC/BG12NBA flip to it (the same
;             VBlank, so a frame is never shown under another's palette).
;             If that was the last frame, seek back to frame 0. Then CHR
;             chunk 0 (4992 B) of the next frame into the (new) hidden buffer
;   VBlank 1  CHR chunk 1 (5120 B)
;   VBlank 2  CHR chunk 2 (4224 B) + the tilemap rows (1024 B)
; Any VBlank that finds DATA BUSY after a seek transfers nothing and tries
; again next VBlank — the cart's seek latency costs frames, never bytes.

MFV_W_TILES   = 28
MFV_H_TILES   = 16
MFV_TILES     = MFV_W_TILES * MFV_H_TILES      ; 448
MFV_CHR_BYTES = MFV_TILES * 32                 ; 14336
MFV_ROW0      = 6                              ; first window row (8 px rows)
MFV_MAP_BYTES = MFV_H_TILES * 32 * 2           ; 1024: whole 32-wide rows
MFV_PAL_BYTES = 6 * 16 * 2                     ; 192: palettes 2-7
MFV_REC_BYTES = MFV_CHR_BYTES + MFV_MAP_BYTES + MFV_PAL_BYTES
MFV_HDR_BYTES = 64
MFV_BLANK     = MFV_TILES                      ; tile 448: zero, never streamed
MFV_VERSION   = 1
MFV_VBLANKS   = 3

; The three CHR chunks (bytes); chunk 2 shares its VBlank with the map rows.
MFV_C0 = 156 * 32                              ; 4992: 156 tiles
MFV_C1 = 160 * 32                              ; 5120: 160 tiles
MFV_C2 = MFV_CHR_BYTES - MFV_C0 - MFV_C1       ; 4224
.assert MFV_C2 + MFV_MAP_BYTES = 5248, error, "msu1_fmv: worst VBlank drifted from feature.toml's vblank_bytes_per_frame"
.assert MFV_PAL_BYTES + MFV_C0 <= 5248, error, "msu1_fmv: the flip VBlank exceeds the declared budget"
.assert ES_C_FMV_PAL = 32, error, "msu1_fmv: palettes must start at word 32 (palette 2)"
.assert ES_C_FMV_PAL_WORDS = MFV_PAL_BYTES / 2, error, "msu1_fmv: palette claim size"

MFV_CHR_REGS = $4300 + ES_H_FMV_VQ_CH * 16
MFV_PAL_REGS = $4300 + ES_H_FMV_CQ_CH * 16

; --- mfv_dma_vram: stream Y bytes from the data port to VRAM word X ---------
; In: A8/I16, DB=0, VBlank or forced blank, the data port readable.
; Clobbers A. DAS armed here, per transfer (single-shot).
mfv_dma_vram:
    .a8
    .i16
    stx a:$2116                     ; VMADD
    lda #$80
    sta a:$2115                     ; VMAIN: +1 word after the high byte
    sty a:MFV_CHR_REGS + 5          ; DAS
    ldx #ES_H_FMV_VQ_SRC
    stx a:MFV_CHR_REGS + 2          ; A1T = the data port
    lda #ES_H_FMV_VQ_SRC_BANK
    sta a:MFV_CHR_REGS + 4          ; A1B
    lda #ES_H_FMV_VQ_DMAP
    sta a:MFV_CHR_REGS + 0          ; DMAP: mode 1, A-bus FIXED
    lda #ES_H_FMV_VQ_BBAD
    sta a:MFV_CHR_REGS + 1          ; BBAD: VMDATAL
    lda #(1 << ES_H_FMV_VQ_CH)
    sta a:$420B
    rts

; --- mfv_dma_pal: the 192 palette bytes -> CGRAM words 32-127 -----------------
; In: A8/I16, DB=0, VBlank or forced blank. Clobbers A, X.
mfv_dma_pal:
    .a8
    .i16
    lda #ES_C_FMV_PAL
    sta a:$2121                     ; CGADD
    ldx #MFV_PAL_BYTES
    stx a:MFV_PAL_REGS + 5          ; DAS
    ldx #ES_H_FMV_CQ_SRC
    stx a:MFV_PAL_REGS + 2
    lda #ES_H_FMV_CQ_SRC_BANK
    sta a:MFV_PAL_REGS + 4
    lda #ES_H_FMV_CQ_DMAP
    sta a:MFV_PAL_REGS + 0          ; DMAP: mode 0, A-bus FIXED
    lda #ES_H_FMV_CQ_BBAD
    sta a:MFV_PAL_REGS + 1          ; BBAD: CGDATA
    lda #(1 << ES_H_FMV_CQ_CH)
    sta a:$420B
    rts

; --- mfv_show: point BG1 at the buffer in X (0 = A, 2 = B) --------------------
; In: A8/I16. Clobbers A.
mfv_show:
    .a8
    .i16
    lda f:mfv_sc_tab, x
    sta a:$2107                     ; BG1SC
    lda f:mfv_nba_tab, x
    sta a:$210B                     ; BG12NBA (BG2 unused: high nibble 0)
    rts

mfv_sc_tab:   .word ES_V_FMV_MAP_A_SC_BASE, ES_V_FMV_MAP_B_SC_BASE
mfv_nba_tab:  .word ES_V_FMV_CHR_A_NBA, ES_V_FMV_CHR_B_NBA
mfv_chr_tab:  .word ES_V_FMV_CHR_A, ES_V_FMV_CHR_B
mfv_map_tab:  .word ES_V_FMV_MAP_A, ES_V_FMV_MAP_B

; --- mfv_arm: blank both buffers, read + check the header, show frame 0 ------
; CONTRACT mfv_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      both tilemaps filled with the blank tile, both blank tiles
;             zeroed, the BG1 scroll pinned, BG1 on buffer A. With a valid
;             stream: frame 0 drawn into buffer A with its palettes, the
;             stream positioned at frame 1, ES_MFV_ON = 1. Otherwise
;             ES_MFV_ON = 0 and BG1 shows only blank tiles
;   clobbers: A, X, Y, N, Z, C
;   assumes:  forced blank AND the NMI masked (the scene_mgr enter contract);
;             msu1_init has run
;   tail:     rts
mfv_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "mfv_arm"
    stz z:ES_MFV_ON
    stz z:ES_MFV_PHASE
    stz z:ES_MFV_READY
    stz z:ES_MFV_SEEKP
    stz z:ES_MFV_SHOWN
    stz z:ES_MFV_FRAME
    stz z:ES_MFV_COUNT
    lda #2
    sta z:ES_MFV_BACK               ; frame 0 goes to A, so B is hidden
    sep #$20
    .a8
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    ; ---- both tilemaps: every cell the blank tile, palette 0 ---------------
    lda #ES_V_FMV_MAP_A
    jsr @fill_map
    lda #ES_V_FMV_MAP_B
    jsr @fill_map
    ; ---- both blank tiles: 16 zero words each ------------------------------
    lda #(ES_V_FMV_CHR_A + MFV_BLANK * 16)
    jsr @zero_tile
    lda #(ES_V_FMV_CHR_B + MFV_BLANK * 16)
    jsr @zero_tile
    ; ---- the scroll pin: row r of the map = lines 8r..8r+7 (maze_bg's -1) --
    sep #$20
    .a8
    stz a:$210D                     ; BG1HOFS = 0
    stz a:$210D
    lda #<-1
    sta a:$210E                     ; BG1VOFS = -1
    sta a:$210E
    ldx #0
    jsr mfv_show                    ; BG1 on buffer A
    rep #$20
    .a16
    ; ---- the header ---------------------------------------------------------
    lda z:ES_MSU_ON
    beq @off
    ldx #0
    ldy #0
    jsr msu1_seek                   ; offset 0, blocking (DATA BUSY waited)
    bcs @off
    ldx #0
@magic:
    .a16
    jsr msu1_read
    sep #$20
    .a8
    cmp f:mfv_magic, x
    rep #$20
    .a16
    bne @off
    inx
    cpx #4
    bcc @magic
    jsr @read16
    cmp #MFV_VERSION
    bne @off
    jsr @read16
    beq @off                        ; zero frames
    sta z:ES_MFV_COUNT
    jsr @read16
    cmp #(MFV_W_TILES | (MFV_H_TILES << 8))
    bne @off
    jsr @read16
    cmp #(MFV_VBLANKS | (4 << 8))
    bne @off
    ldx #(MFV_HDR_BYTES - 12)       ; skip the reserved bytes
@skip:
    .a16
    jsr msu1_read
    dex
    bne @skip
    ; ---- frame 0, whole, under the forced blank ----------------------------
    sep #$20
    .a8
    ldx #ES_V_FMV_CHR_A
    ldy #MFV_CHR_BYTES
    jsr mfv_dma_vram
    ldx #(ES_V_FMV_MAP_A + MFV_ROW0 * 32)
    ldy #MFV_MAP_BYTES
    jsr mfv_dma_vram
    jsr mfv_dma_pal
    rep #$20
    .a16
    lda #1
    sta z:ES_MFV_FRAME              ; the next frame to stream
    sta z:ES_MFV_ON
    cmp z:ES_MFV_COUNT              ; a one-frame file loops on itself
    bcc @off_done
    stz z:ES_MFV_FRAME
    ldx #MFV_HDR_BYTES
    ldy #0
    jsr msu1_seek
@off_done:
    .a16
    rts
@off:
    .a16
    stz z:ES_MFV_ON
    rts

@fill_map:
    .a16
    sta a:$2116
    ldx #ES_V_FMV_MAP_A_WORDS           ; the whole 32x32 map
    lda #MFV_BLANK
:   sta a:$2118
    dex
    bne :-
    rts
@zero_tile:
    .a16
    sta a:$2116
    ldx #16
:   stz a:$2118
    dex
    bne :-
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

mfv_magic:
    .byte "SFMV"

; --- mfv_nmi: one VBlank of the stream --------------------------------------
; CONTRACT mfv_nmi
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      at most one flip (palettes + BG1SC/BG12NBA) and one chunk
;             transfer, per the cycle in this file's header
;   clobbers: A, X, Y, N, Z, C
;   assumes:  called from sm_nmi_hook, in VBlank, before any other VRAM
;             writer that does not program its own VMADD (it programs its own)
;   tail:     rts
mfv_nmi:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "mfv_nmi"
    lda z:ES_MFV_ON
    bne :+
    rts
:   lda z:ES_MFV_READY
    beq @no_flip
    ; ---- the flip: the hidden buffer's palettes, then show it --------------
    jsr mfv_dma_pal
    ldx z:ES_MFV_BACK
    jsr mfv_show
    rep #$20
    .a16
    lda z:ES_MFV_BACK
    eor #2
    sta z:ES_MFV_BACK               ; the shown buffer becomes the hidden one
    lda z:ES_MFV_FRAME
    dec a
    bpl :+
    lda z:ES_MFV_COUNT              ; frame 0 next means the last just showed
    dec a
:   sta z:ES_MFV_SHOWN
    stz z:ES_MFV_READY
    lda z:ES_MFV_FRAME
    bne @no_loop
    ; ---- the loop: back to frame 0, non-blocking ---------------------------
    ldx #MFV_HDR_BYTES
    ldy #0
    jsr msu1_seek_start
    lda #1
    sta z:ES_MFV_SEEKP
@no_loop:
    .a16
    sep #$20
    .a8
@no_flip:
    .a8
    lda z:ES_MFV_SEEKP
    beq @chunk
    jsr msu1_data_ready             ; one poll: busy -> try next VBlank
    beq :+
    rts
:   stz z:ES_MFV_SEEKP
@chunk:
    .a8
    ldx z:ES_MFV_BACK
    rep #$20
    .a16
    lda f:mfv_chr_tab, x
    tax
    lda z:ES_MFV_PHASE
    beq @c0
    cmp #1
    beq @c1
    ; ---- chunk 2 + the tilemap rows, then the frame is whole ---------------
    txa
    clc
    adc #((MFV_C0 + MFV_C1) / 2)
    tax
    sep #$20
    .a8
    ldy #MFV_C2
    jsr mfv_dma_vram
    rep #$20
    .a16
    ldx z:ES_MFV_BACK
    lda f:mfv_map_tab, x
    clc
    adc #(MFV_ROW0 * 32)
    tax
    sep #$20
    .a8
    ldy #MFV_MAP_BYTES
    jsr mfv_dma_vram
    rep #$20
    .a16
    stz z:ES_MFV_PHASE
    lda #1
    sta z:ES_MFV_READY
    lda z:ES_MFV_FRAME
    inc a
    cmp z:ES_MFV_COUNT
    bcc :+
    lda #0                          ; past the last: frame 0 is next (the
:   sta z:ES_MFV_FRAME              ;   flip that shows this one seeks back)
    sep #$20
    .a8
    rts
@c1:
    .a16
    txa
    clc
    adc #(MFV_C0 / 2)
    tax
    sep #$20
    .a8
    ldy #MFV_C1
    jsr mfv_dma_vram
    lda #2
    sta z:ES_MFV_PHASE
    rts
@c0:
    .a16
    sep #$20
    .a8
    ldy #MFV_C0
    jsr mfv_dma_vram
    lda #1
    sta z:ES_MFV_PHASE
    rts
