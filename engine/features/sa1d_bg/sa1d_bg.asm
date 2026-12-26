; =============================================================================
; sa1d_bg.asm — BG1: the bitmap's tiles, the static map, the present
; =============================================================================
; Scene-scoped (included inside the play scene's .scope): the VRAM, CGRAM and
; channel claims are scene symbols.

SA1D_BG_REGS = $4300 + ES_H_RZQ_CH * 16

; --- sa1d_bg_arm: palette, scroll pin, CHR cleared, the tilemap -------------
; CONTRACT sa1d_bg_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      CGRAM words 0-15 = the demo palette (word 0 the backdrop);
;             BG1 scroll pinned (HOFS 0, VOFS -1: screen y = tilemap y); BOTH
;             CHR sets zero (257 tiles each) and set 0 on screen (BG12NBA);
;             the map's 16x16 block names tiles 0-255 in bitmap order, every
;             other cell the blank tile 256
;   clobbers: A, X, Y, N, Z, C
;   assumes:  forced blank with NMI masked (scene_mgr's enter contract) —
;             ~9,300 VRAM word writes by CPU
;   tail:     rts
sa1d_bg_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1d_bg_arm"
    sep #$20
    .a8
    lda #ES_C_SA1D_PAL
    sta a:$2121                 ; CGADD
    ldx #0
@pal:
    .a8
    lda f:sa1d_pal_bin, x
    sta a:$2122
    inx
    cpx #(ES_C_SA1D_PAL_WORDS * 2)
    bcc @pal
    stz a:$210D                 ; BG1HOFS = 0 (write-twice)
    stz a:$210D
    lda #$FF
    sta a:$210E                 ; BG1VOFS = -1: the first active line shows
    sta a:$210E                 ;   tilemap line 0
    lda #ES_V_SA1D_CHR0_NBA
    sta a:$210B                 ; BG12NBA: CHR set 0 on screen (BG2 unused)
    lda #$80
    sta a:$2115                 ; VMAIN: word step after the high byte
    rep #$20
    .a16
    ldx #ES_V_SA1D_CHR0
    stx a:$2116
    ldy #ES_V_SA1D_CHR0_WORDS
@chr0:
    .a16
    stz a:$2118
    dey
    bne @chr0
    ldx #ES_V_SA1D_CHR1
    stx a:$2116
    ldy #ES_V_SA1D_CHR1_WORDS
@chr1:
    .a16
    stz a:$2118
    dey
    bne @chr1
    ; ---- the map: row by row, 32 cells each ---------------------------------
    ldx #ES_V_SA1D_MAP
    stx a:$2116
    ldx #0                      ; X = tile row 0..31
@mrow:
    .a16
    ldy #0                      ; Y = tile column 0..31
@mcol:
    .a16
    txa
    sec
    sbc #SA1D_TY
    cmp #16
    bcs @blank                  ; row outside the block (unsigned wrap)
    asl a
    asl a
    asl a
    asl a
    sta z:ES_TXT_TMP            ; row * 16 (borrowed scratch, enter only)
    tya
    sec
    sbc #SA1D_TX
    cmp #16
    bcs @blank
    clc
    adc z:ES_TXT_TMP            ; tile = row * 16 + column
    bra @put
@blank:
    .a16
    lda #SA1D_BLANK_TILE
@put:
    .a16
    sta a:$2118
    iny
    cpy #32
    bcc @mcol
    inx
    cpx #32
    bcc @mrow
    rts

; --- sa1d_present_half: one VBlank of a present (sm_nmi_hook) ---------------
; CONTRACT sa1d_present_half
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       US_PHASE (1 or 2 = which half is due), US_FRONT
;   out:      the due half of the front bitmap converted to 128 planar tiles
;             and DMA'd into CHR set US_FRONT — the set NOT on screen (half 0
;             -> tiles 0-127, half 1 -> 128-255); after half 1, BG12NBA flips
;             to that set, so the whole new image appears at once. US_PHASE
;             advanced (2 -> 0 = present complete). A no-op when US_PHASE = 0
;   clobbers: A, X, Y, N, Z, C
;             On a conversion timeout (SFR.5 never rose) the DMA still runs,
;             so the present's cost is up to SA1_CC_POLLS polls longer —
;             measured to still end inside VBlank (docs/notes/sa1.md §9)
;   assumes:  VBlank, from the rail's sm_nmi_hook (A8/I16). The SA-1 armed
;             DCNT (sa1d_init_job). The S-CPU reads no other BW-RAM while a
;             conversion is open
;   tail:     rts
sa1d_present_half:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "sa1d_present_half"
    lda z:US_PHASE
    bne :+
    rts
:   rep #$20
    .a16
    ; X = the half's BW-RAM offset: front bitmap + (phase - 1) * 4096
    ldx #ES_B_SA1D_BMP0_OFS
    lda z:US_FRONT
    beq :+
    ldx #ES_B_SA1D_BMP1_OFS
:   lda z:US_PHASE
    cmp #2
    bne :+
    txa
    clc
    adc #SA1D_HALF_BYTES
    tax
:   sep #$20
    .a8
    lda #SA1D_CDMA
    ldy #ES_I_SA1D_CCBUF_OFS
    jsr sa1_cc1_open            ; BW-RAM at $40:X now reads as planar tiles
                                ; C set = SFR.5 never rose (the diag record
                                ;   counts it) — and the DMA runs ANYWAY: the
                                ;   self-check then reads MATCH (the flag is
                                ;   gated, the conversion works) or MISMATCH
                                ;   (the conversion is dead): one console
                                ;   pass tells them apart. The present still
                                ;   advances either way
    lda #$80
    sta a:$2115                 ; VMAIN: word step after the high byte
    rep #$20
    .a16
    lda #ES_V_SA1D_CHR0
    ldy z:US_FRONT
    beq :+
    lda #ES_V_SA1D_CHR1
:   ldy z:US_PHASE
    cpy #2
    bne :+
    clc
    adc #(SA1D_HALF_BYTES / 2)  ; half 1 lands 2048 words in
:   sta a:$2116                 ; VMADD
    stx a:SA1D_BG_REGS + 2      ; A1T = the half's address in the $40 bank
    lda #SA1D_HALF_BYTES
    sta a:SA1D_BG_REGS + 5      ; DAS (re-armed every transfer)
    sep #$20
    .a8
    lda #ES_H_RZQ_DMAP
    sta a:SA1D_BG_REGS + 0      ; DMAP: mode 1 (VMDATAL/H pairs)
    lda #ES_H_RZQ_BBAD
    sta a:SA1D_BG_REGS + 1      ; BBAD: VMDATAL
    lda #ES_B_SA1D_BMP0_BANK
    sta a:SA1D_BG_REGS + 4      ; A1B: BW-RAM's bank (both bitmaps share it)
    lda #(1 << ES_H_RZQ_CH)
    sta a:$420B                 ; fire
    lda #SA1D_CDMA
    jsr sa1_cc1_close
    lda z:US_PHASE
    inc a
    cmp #3
    bcc @more
    lda #ES_V_SA1D_CHR0_NBA     ; both halves landed: show the new set
    ldx z:US_FRONT
    beq :+
    lda #ES_V_SA1D_CHR1_NBA
:   sta a:$210B                 ; BG12NBA (BG2's nibble unused, 0)
    lda #0                      ; present complete
@more:
    .a8
    sta z:US_PHASE
    rts

SA1D_BW_BASE = ES_B_SA1D_BMP0_LONG - ES_B_SA1D_BMP0_OFS ; BW-RAM offset 0
SA1D_BMP_ROW = 64               ; packed bytes per bitmap row (128 px)

; --- sa1d_cc_check: does the on-screen CHR equal the front bitmap? ---------
; CONTRACT sa1d_cc_check
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       US_FRONT (with US_PHASE = 0: CHR set US_FRONT is on screen and
;             holds the conversion of the front bitmap)
;   out:      A = US_CHK_TILES = how many of the 256 tiles differ in ANY word
;             from a software planar encoding of the front bitmap — written
;             from the PPU's 4bpp tile format (planes 0/1 interleaved in
;             words 0-7, planes 2/3 in words 8-15, the left pixel in bit 7)
;             and the packed bitmap's layout (left pixel in the low nibble),
;             never from the SA-1's conversion. 0 = the hardware conversion
;             delivered exactly the bitmap the SA-1 drew
;   clobbers: A, X, Y, N, Z, C; VMAIN, VMADD; US_CHK_T/VM/BAD/P01/P23
;   assumes:  FORCED BLANK set by the caller (VRAM is read through the
;             port), the main thread inside a tick (the NMI is unarmed, so
;             it touches neither VRAM nor BW-RAM), no present in flight
;             (US_PHASE = 0) and no conversion open. Measured: 16 frames
;             (NTSC, either CPU drawing) — about a quarter of a second
;   tail:     rts
sa1d_cc_check:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1d_cc_check"
    sep #$20
    .a8
    lda #$80
    sta a:$2115                 ; VMAIN: step after the high byte ($213A)
    rep #$20
    .a16
    lda #ES_V_SA1D_CHR0
    ldx #ES_B_SA1D_BMP0_OFS
    ldy z:US_FRONT
    beq :+
    lda #ES_V_SA1D_CHR1
    ldx #ES_B_SA1D_BMP1_OFS
:   sta z:US_CHK_VM             ; tile 0's first word
    stz z:US_CHK_TILES
    lda #256
    sta z:US_CHK_T
@tile:
    .a16
    stz z:US_CHK_BAD
    phx                         ; X = the tile's top row in the bitmap
    ldy #0                      ; Y = the row, 0-7
@row:
    .a16
    sep #$20
    .a8
    lda f:SA1D_BW_BASE + 0, x   ; four packed bytes = the row's 8 pixels
    jsr cc_px2
    lda f:SA1D_BW_BASE + 1, x
    jsr cc_px2
    lda f:SA1D_BW_BASE + 2, x
    jsr cc_px2
    lda f:SA1D_BW_BASE + 3, x
    jsr cc_px2
    rep #$20
    .a16
    tya
    clc
    adc z:US_CHK_VM
    sta a:$2116                 ; VMADD: the row's planes 0/1 word (the
    lda a:$2139                 ;   write prefetches it; 16-bit read =
    cmp z:US_CHK_P01            ;   $2139 then $213A)
    beq :+
    inc z:US_CHK_BAD
:   tya
    clc
    adc z:US_CHK_VM
    clc
    adc #8
    sta a:$2116                 ; VMADD: the row's planes 2/3 word
    lda a:$2139
    cmp z:US_CHK_P23
    beq :+
    inc z:US_CHK_BAD
:   txa
    clc
    adc #SA1D_BMP_ROW
    tax
    iny
    cpy #8
    bcc @row
    plx
    lda z:US_CHK_BAD
    beq :+
    inc z:US_CHK_TILES
:   lda z:US_CHK_VM
    clc
    adc #16                     ; the next tile: 16 words on in VRAM...
    sta z:US_CHK_VM
    txa
    clc
    adc #4                      ; ...4 bytes on in the bitmap
    tax
    dec z:US_CHK_T
    beq @done
    lda z:US_CHK_T
    and #15
    bne @tile
    txa                         ; a whole tile row done: the next one
    clc                         ;   starts 8 bitmap rows below this one
    adc #(SA1D_BMP_ROW * 7)
    tax
    bra @tile
@done:
    .a16
    lda z:US_CHK_TILES
    rts

; cc_px2: one packed byte (two pixels) into the row's four plane bytes.
; In: A8 = the byte (left pixel = low nibble). Each `rol` shifts the pixel's
; plane bit in from the right, so after 8 pixels the left one is bit 7.
cc_px2:
    .a8
    lsr a
    rol z:US_CHK_P01            ; plane 0
    lsr a
    rol z:US_CHK_P01 + 1        ; plane 1
    lsr a
    rol z:US_CHK_P23            ; plane 2
    lsr a
    rol z:US_CHK_P23 + 1        ; plane 3
    lsr a                       ; the right pixel (high nibble)
    rol z:US_CHK_P01
    lsr a
    rol z:US_CHK_P01 + 1
    lsr a
    rol z:US_CHK_P23
    lsr a
    rol z:US_CHK_P23 + 1
    rts

; --- sa1d_speedup: the HUD's images-per-second gain, one hardware divide -----
; CONTRACT sa1d_speedup
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the S-CPU's frames per image x10, X = the SA-1's (x10)
;   out:      A = A * 10 / X (the pipeline's images/s gain x10); 0 until both are measured,
;             or when X does not fit the divider's 8-bit divisor
;   clobbers: A, X, N, Z, C; ES_TXT_PTR (borrowed scratch)
;   assumes:  the main thread (ALU is this feature's)
;   tail:     rts
sa1d_speedup:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1d_speedup"
    cpx #1
    bcc @none
    cpx #256
    bcs @none                   ; the divider takes an 8-bit divisor
    cmp #1
    bcc @none
    cmp #6554
    bcs @none                   ; x10 must fit 16 bits
    asl a
    sta z:ES_TXT_PTR
    asl a
    asl a
    clc
    adc z:ES_TXT_PTR            ; x10
    sta a:$4204                 ; WRDIVL/H: the dividend
    txa
    sep #$20
    .a8
    sta a:$4206                 ; WRDIVB: starts the 16-cycle divide
    rep #$20
    .a16
    nop                         ; 8 NOPs = 16 cycles
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    lda a:$4214                 ; RDDIV: the quotient
    rts
@none:
    .a16
    lda #0
    rts

.assert ES_B_SA1D_BMP0_BANK = ES_B_SA1D_BMP1_BANK, error, "the bitmaps must share a BW-RAM bank"
