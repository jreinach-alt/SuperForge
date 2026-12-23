; =============================================================================
; colo_scr.asm — the machine's screen, and the live picture's way into VRAM
; =============================================================================
; Scene-scoped. feature.toml says what the three windows carry.

COLO_BQ  = $4300 + ES_H_COLO_BQ_CH * 16
COLO_BC  = $4300 + ES_H_COLO_BC_CH * 16
COLO_BO  = $4300 + ES_H_COLO_BO_CH * 16
COLO_VQ  = $4300 + ES_H_COLO_VQ_CH * 16
COLO_UPR = $4300 + ES_D_COLO_UP_CH * 16

COLO_TOP     = 12               ; forced-blank lines above the picture
COLO_LINES   = 200
COLO_V_BOT   = COLO_TOP + COLO_LINES + 1 ; W1's internal scanline
COLO_V_TOP   = 1                         ; W3's
COLO_V_SPLIT = 112
COLO_ROW     = 32 * 32            ; one row of 32 tiles, bytes
COLO_CDMA    = (5 << 2) | 1     ; character conversion: 32 tiles wide, 4bpp
COLO_VOFS    = 0 - COLO_TOP - 1 ; the first shown line is map line 0

COLO_M_NONE = 0                 ; what a picture brings beside its wheel
COLO_M_MAP  = 1
COLO_M_PIN  = 2

COLO_D_W1 = 0
COLO_D_W2 = 2
COLO_D_W3 = 4
COLO_D_FLIPS = 6
COLO_D_LATE  = 8
COLO_D_CAD   = 10
COLO_D_STAMP = 12
COLO_D_PICS  = 14               ; pictures shown since the show last cleared this
COLO_D_SLOW  = 16               ; ... of them, those that took more than 2 frames
COLO_D_WORST = 18               ; ... the most frames one took
COLO_D_AGAIN = 20               ; ... half pictures sent again
COLO_D_USED  = 22               ; ... the most lines from asking for a picture to
                                ;   having it; 2 frames are 524 (NTSC)
COLO_OK_W1 = 1                  ; the windows that carried their half whole
COLO_OK_W2 = 2
COLO_W3_LAST = 2                ; the last line on which W3 may start a transfer...
COLO_FLIP_LAST = 8              ; ...or a flip
.assert (ES_V_COLO_BCHR - ES_V_COLO_WCHR) = COLO_BLANK_TILE * 16, error, "colo_scr: BG1's blank tile is the body's tile 0"

; --- colo_vline: A = the scanline now -----------------------------------------
; in A8 I16, out A16 I16. Clobbers A
colo_vline:
    .a8
    .i16
    lda a:$2137                 ; latch H/V
    lda a:$213F                 ; reset the low/high flip-flops
    lda a:$213D
    xba
    lda a:$213D
    and #1
    xba
    rep #$20
    .a16
    rts

; --- colo_note: keep the largest end line of window Y (a COLO_D_* offset) -----
; in A8 I16, out A8 I16
colo_note:
    .a8
    .i16
    jsr colo_vline
    .a16
    tyx
    cmp f:ES_COLO_DIAG_LONG, x
    bcc :+
    sta f:ES_COLO_DIAG_LONG, x
:   sep #$20
    .a8
    rts

; --- colo_up_vram: one enter-time upload --------------------------------------
; in A16 I16: A = source bank, X = source, Y = bytes, VMADD set. Forced blank
colo_up_vram:
    .a16
    .i16
    stx a:COLO_UPR + 2
    sty a:COLO_UPR + 5
    sep #$20
    .a8
    sta a:COLO_UPR + 4
    lda #ES_D_COLO_UP_DMAP
    sta a:COLO_UPR + 0
    lda #ES_D_COLO_UP_BBAD
    sta a:COLO_UPR + 1
    lda #(1 << ES_D_COLO_UP_CH)
    sta a:$420B
    rep #$20
    .a16
    rts

; --- colo_arm: everything the screen needs, under forced blank ----------------
; CONTRACT colo_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      VRAM, CGRAM, the layers, the OAM shadow (all parked), the
;             letterbox gate and the light's HDMA channel armed in scene_mgr's
;             shadow, the delivery idle
;   clobbers: A, X, Y, N, Z, C
;   assumes:  scene enter (forced blank, NMI masked)
;   tail:     rts
colo_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "colo_arm"
    stz z:ES_COLO_PH
    stz z:ES_COLO_BUF
    stz z:ES_COLO_MODE
    stz z:ES_COLO_LIVE
    stz z:ES_COLO_PALK
    stz z:ES_COLO_PALN
    stz z:ES_COLO_SHAKE
    stz z:ES_COLO_PINSET
    stz z:ES_COLO_OK
    stz z:ES_COLO_WATCH
    stz z:ES_COLO_ENTRY
    ldx #(ES_COLO_DIAG_SIZE - 2)
    lda #0
:   sta f:ES_COLO_DIAG_LONG, x
    dex
    dex
    bpl :-
    sep #$20
    .a8
    ldx #0
:   lda f:colo_idle_rom, x
    sta f:ES_COLO_IDLE_LONG, x
    inx
    cpx #(colo_idle_end - colo_idle_rom)
    bcc :-
    lda #$FF
    sta a:$4201                 ; WRIO: $2137 may latch
    lda #$09
    sta a:$2105                 ; BGMODE 1, BG3 high (unused)
    lda #ES_V_COLO_WMAP0_SC_BASE
    sta a:$2107
    lda #ES_V_COLO_BMAP_SC_BASE
    sta a:$2108
    lda #(ES_V_COLO_WCHR_NBA | (ES_V_COLO_BCHR_NBA << 4))
    sta a:$210B
    lda #((1 << 5) | (ES_V_COLO_OCHR >> 13)) ; OBSEL: 8x8 and 32x32
    sta a:$2101
    lda #%00010011
    sta a:$212C                 ; TM: BG1 BG2 OBJ
    stz a:$2130                 ; CGWSEL: math everywhere, fixed colour
    lda #%10000001
    sta a:$2131                 ; CGADSUB: subtract, from BG1 alone
    jsr colo_scroll
    lda #$80
    sta a:$2115                 ; VMAIN: word step after the high byte
    rep #$20
    .a16
    ; ---- the wheel's tiles and maps start clear -----------------------------
    ldx #ES_V_COLO_WCHR
    stx a:$2116
    ldx #ES_V_COLO_WCHR_WORDS
:   stz a:$2118
    dex
    bne :-
    ldx #ES_V_COLO_WMAP0
    stx a:$2116
    lda #COLO_BLANK_TILE
    ldx #(ES_V_COLO_WMAP0_WORDS + ES_V_COLO_WMAP1_WORDS)
:   sta a:$2118
    dex
    bne :-
    ldx #ES_V_COLO_OCHR
    stx a:$2116
    ldx #(128 * 16)
:   stz a:$2118
    dex
    bne :-
    ; (VMADD now stands on name 128)
    lda #ES_R_COLO_OCHR_BANK
    ldx #ES_R_COLO_OCHR_ADDR
    ldy #ES_R_COLO_OCHR_SIZE
    jsr colo_up_vram
    ldx #ES_V_COLO_BCHR
    stx a:$2116
    lda #ES_R_COLO_BCHR_BANK
    ldx #ES_R_COLO_BCHR_ADDR
    ldy #ES_R_COLO_BCHR_SIZE
    jsr colo_up_vram
    ldx #ES_V_COLO_BMAP
    stx a:$2116
    lda #ES_R_COLO_BMAP_BANK
    ldx #ES_R_COLO_BMAP_ADDR
    ldy #ES_R_COLO_BMAP_SIZE
    jsr colo_up_vram
    ; ---- every sprite parked -------------------------------------------------
    ldx #0
:   lda #$F000
    sta f:ES_COLO_OAM_LONG, x
    lda #0
    sta f:ES_COLO_OAM_LONG + 2, x
    inx
    inx
    inx
    inx
    cpx #COLO_OAM_LOW
    bcc :-
:   sta f:ES_COLO_OAM_LONG, x
    inx
    inx
    cpx #COLO_OAM_ALL
    bcc :-
    sep #$20
    .a8
    jsr colo_send_pal
    jsr colo_send_oam
    ; ---- the light's channel -------------------------------------------------
    ldx #(ES_H_COLO_LIGHT_CH * 16)
    lda #ES_H_COLO_LIGHT_DMAP
    sta f:ES_SM_HDMA_LONG + 0, x
    lda #ES_H_COLO_LIGHT_BBAD
    sta f:ES_SM_HDMA_LONG + 1, x
    lda #ES_R_COLO_COLD_BANK
    sta f:ES_SM_HDMA_LONG + 4, x
    rep #$20
    .a16
    lda #ES_R_COLO_COLD_ADDR
    sta f:ES_SM_HDMA_LONG + 2, x
    lda #COLO_TOP
    ldx #COLO_LINES
    jsr bb_arm
    sep #$20
    .a8
    lda z:ES_SM_NMI + 2
    ora #(1 << ES_H_COLO_LIGHT_CH)
    sta z:ES_SM_NMI + 2
    rep #$20
    .a16
    rts

; --- colo_scroll: both layers' offsets, thrown by the shake -------------------
; in/out A8 I16. Clobbers A
colo_scroll:
    .a8
    .i16
    stz a:$210D
    stz a:$210D
    stz a:$210F
    stz a:$210F
    lda #<COLO_VOFS
    clc
    adc z:ES_COLO_SHAKE
    sta a:$210E
    pha
    lda #>COLO_VOFS
    sta a:$210E
    pla
    sta a:$2110
    lda #>COLO_VOFS
    sta a:$2110
    rts

; --- colo_send_pal: palette step ES_COLO_PALK -> CGRAM ------------------------
; in/out A8 I16. Forced blank
colo_send_pal:
    .a8
    .i16
    stz a:$2121
    lda #ES_H_COLO_BC_DMAP
    sta a:COLO_BC + 0
    lda #ES_H_COLO_BC_BBAD
    sta a:COLO_BC + 1
    lda #ES_R_COLO_PALS_BANK
    sta a:COLO_BC + 4
    rep #$20
    .a16
    lda z:ES_COLO_PALK
    xba
    asl a                       ; x 512
    clc
    adc #ES_R_COLO_PALS_ADDR
    sta a:COLO_BC + 2
    lda #(ES_C_COLO_PAL_WORDS * 2)
    sta a:COLO_BC + 5
    sep #$20
    .a8
    lda #(1 << ES_H_COLO_BC_CH)
    sta a:$420B
    rts

; --- colo_send_oam: the shadow -> OAM -----------------------------------------
; in/out A8 I16. Forced blank
colo_send_oam:
    .a8
    .i16
    stz a:$2102
    stz a:$2103
    lda #ES_H_COLO_BO_DMAP
    sta a:COLO_BO + 0
    lda #ES_H_COLO_BO_BBAD
    sta a:COLO_BO + 1
    lda #ES_COLO_OAM_BANK
    sta a:COLO_BO + 4
    ldx #ES_COLO_OAM
    stx a:COLO_BO + 2
    ldx #COLO_OAM_ALL
    stx a:COLO_BO + 5
    lda #(1 << ES_H_COLO_BO_CH)
    sta a:$420B
    rts

; --- colo_src: X = the picture's BW-RAM offset + A ----------------------------
; in A16 I16 (A = an offset into the picture), out X. Clobbers A
colo_src:
    .a16
    .i16
    ldx z:ES_COLO_BUF
    beq :+
    clc
    adc #(ES_B_COLO_PIC1_OFS - ES_B_COLO_PIC0_OFS)
:   clc
    adc #ES_B_COLO_PIC0_OFS
    tax
    rts

; --- colo_band_tiles: X = BW-RAM offset, ES_COLO_OFS = VRAM word, +2 = bytes --
; one conversion and one GP-DMA on the band channel. in/out A8 I16
colo_band_tiles:
    .a8
    .i16
    lda #COLO_CDMA
    ldy #ES_I_COLO_CCBUF_OFS
    jsr sa1_cc1_open
    jsr colo_band_copy
    lda #COLO_CDMA
    jmp sa1_cc1_close
; the same without a conversion: BW-RAM bytes as they stand
colo_band_copy:
    .a8
    .i16
    lda #$80
    sta a:$2115
    ldy z:ES_COLO_OFS
    sty a:$2116
    lda #ES_H_COLO_BQ_DMAP
    sta a:COLO_BQ + 0
    lda #ES_H_COLO_BQ_BBAD
    sta a:COLO_BQ + 1
    stx a:COLO_BQ + 2
    lda #ES_B_COLO_PIC0_BANK
    sta a:COLO_BQ + 4
    ldy z:ES_COLO_OFS + 2
    sty a:COLO_BQ + 5
    lda #(1 << ES_H_COLO_BQ_CH)
    sta a:$420B
    rts

; --- colo_wrow: where the current half's rows live ----------------------------
; in A16 I16, A = 0 (W1: row 0) or COLO_ROW (W2: rows 1-5, then 6-10). Out: X = the BW-RAM
; offset, ES_COLO_OFS = the VRAM word
colo_wrow:
    .a16
    .i16
    ldy z:ES_COLO_PH
    cpy #2
    bne :+
    clc
    adc #(COLO_ROW * 5)          ; rows 6-10: the second W2 has no W1 before it
:   pha
    lsr a                       ; bytes -> VRAM words
    clc
    adc #ES_V_COLO_WCHR
    ldy z:ES_COLO_BUF
    beq :+
    clc
    adc #(COLO_SET * 16)
:   sta z:ES_COLO_OFS
    pla
    jmp colo_src

; =============================================================================
; colo_irq — the scanline IRQ: W1 below the picture, W3 above it
; =============================================================================
; WIDTH-RISK: interrupt entry, width unknown. Full push, DB = D = 0, full
; restore. Which band fired is read off the V counter, never remembered.
colo_irq:
    rep #$30
    .a16
    .i16
    pha
    phx
    phy
    phb
    phd
    lda #0
    tcd
    sep #$20
    .a8
    pha
    plb
    lda a:$4211                 ; TIMEUP: acknowledge
.ifdef COLO_STRAIN
    lda a:ES_SM_FRAME           ; every 16th frame both bands start ~5 lines late
    and #15
    cmp #5
    bne :++
    ldx #(5 << 5)
:   dex
    bne :-
:
.endif
    jsr colo_vline
    .a16
    cmp #COLO_V_SPLIT
    bcs @bottom
    ; ---- W3: the top band ----------------------------------------------------
    sta z:ES_COLO_ENTRY
    pha
    lda #COLO_V_BOT
    jsr irq_arm_v
    pla
    cmp #(COLO_V_TOP + 2)
    bcc :+
    lda f:ES_COLO_DIAG_LONG + COLO_D_LATE
    inc a
    sta f:ES_COLO_DIAG_LONG + COLO_D_LATE
:   sep #$20
    .a8
    jsr colo_w3
    ldy #COLO_D_W3
    jsr colo_note
    lda #1
    sta z:ES_COLO_LIVE
    bra @out
@bottom:
    .a16
    lda #COLO_V_TOP
    jsr irq_arm_v
    sep #$20
    .a8
    jsr colo_w1
    ldy #COLO_D_W1
    jsr colo_note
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

; --- W1: one wheel row, or the pinion's second; the sprites ---------------------
; A window says in ES_COLO_OK that it carried its share whole. The top band
; moves on only when both have; otherwise the same half is sent again, into
; tiles nobody sees, and the picture on screen stays up a little longer.
colo_w1:
    .a8
    .i16
    stz z:ES_COLO_OK
    lda z:ES_COLO_PH
    beq @oam
    cmp #2
    beq @second
    rep #$20
    .a16
    lda #COLO_ROW
    sta z:ES_COLO_OFS + 2
    lda #0
    jsr colo_wrow
    sep #$20
    .a8
    jsr colo_band_tiles
    bra @check
@second:
    .a8
    lda z:ES_COLO_MODE
    cmp #COLO_M_PIN
    bne @sent                   ; nothing of this picture's rides here
    jsr colo_pin_row
    ; ---- the pinion's new set is whole: the coming flip's frame shows it ------
    ldy a:COLO_BQ + 5
    bne @oam
    lda z:ES_COLO_BUF
    beq :+
    lda #64
:   sta z:ES_COLO_PINSET
    clc
    .repeat 4, N
    sta f:ES_COLO_OAM_LONG + (COLO_O_PIN + N) * 4 + 2
    .if N < 3
    adc #4
    .endif
    .endrepeat
@check:
    .a8
    ldy a:COLO_BQ + 5           ; DAS: 0 once every byte has gone
    bne @oam
@sent:
    .a8
    lda #COLO_OK_W1
    sta z:ES_COLO_OK
@oam:
    .a8
    jmp colo_send_oam

; --- colo_pin_row: the pinion's row for this half (32 names) -------------------
colo_pin_row:
    .a8
    .i16
    rep #$20
    .a16
    lda #COLO_ROW
    sta z:ES_COLO_OFS + 2
    lda #ES_V_COLO_OCHR
    ldx z:ES_COLO_BUF
    beq :+
    clc
    adc #(64 * 16)
:   ldx z:ES_COLO_PH
    cpx #2
    bne :+
    clc
    adc #(32 * 16)
:   sta z:ES_COLO_OFS
    lda #(COLO_PIN_TILE * 32)
    cpx #2
    bne :+
    lda #(COLO_PIN_TILE * 32 + COLO_ROW)
:   jsr colo_src
    sep #$20
    .a8
    jmp colo_band_tiles

; --- W2 (the NMI hook): five wheel rows ---------------------------------------
; CONTRACT colo_nmi
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      the VBlank window's 5,120 B of the picture being delivered, if
;             one is; nothing otherwise
;   clobbers: A, X, Y, N, Z, C
;   assumes:  sm_nmi_hook, in VBlank
;   tail:     rts
colo_nmi:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "colo_nmi"
.ifdef COLO_STRAIN
    lda a:ES_SM_FRAME           ; every 32nd VBlank carries nothing
    and #31
    cmp #9
    beq @none
.endif
    lda z:ES_COLO_PH
    beq @none
    rep #$20
    .a16
    lda #COLO_ROW
    jsr colo_wrow
    sep #$20
    .a8
    lda #COLO_CDMA
    ldy #ES_I_COLO_CCBUF_OFS
    jsr sa1_cc1_open
    lda #$80
    sta a:$2115
    ldy z:ES_COLO_OFS
    sty a:$2116
    lda #ES_H_COLO_VQ_DMAP
    sta a:COLO_VQ + 0
    lda #ES_H_COLO_VQ_BBAD
    sta a:COLO_VQ + 1
    stx a:COLO_VQ + 2
    lda #ES_B_COLO_PIC0_BANK
    sta a:COLO_VQ + 4
    ldy #(COLO_ROW * 5)
    sty a:COLO_VQ + 5
    lda #(1 << ES_H_COLO_VQ_CH)
    sta a:$420B
    lda #COLO_CDMA
    jsr sa1_cc1_close
    ldy a:COLO_VQ + 5
    bne :+                      ; bytes left behind: not sent
    jsr colo_vline
    .a16
    cmp #225                    ; past line 0: its last bytes fell on a drawn line
    sep #$20
    .a8
    bcc :+
    lda #COLO_OK_W2
    tsb z:ES_COLO_OK
:   ldy #COLO_D_W2
    jsr colo_note
@none:
    .a8
    rts

; --- W3: the pinion's first row, or half the tilemap; the palette when there is
; time for it (never beside the pinion); the flip ----------------------------------
colo_w3:
    .a8
    .i16
    jsr colo_scroll
    lda z:ES_COLO_ENTRY
    cmp #(COLO_W3_LAST + 1)
    lda z:ES_COLO_PH
    bne :+
    bcs @rts
    jmp colo_pal_due
@rts:
    .a8
    rts
:   bcs @late
    lda z:ES_COLO_OK
    cmp #(COLO_OK_W1 | COLO_OK_W2)
    bne @again
    lda z:ES_COLO_MODE
    beq @quiet
    cmp #COLO_M_MAP
    beq @map
    lda z:ES_COLO_PH
    cmp #2
    beq @quiet
    jsr colo_pin_row
    bra @flip
@late:
    .a8
    ; ---- entered late: only a flip that needs nothing more still fits ---------
    lda z:ES_COLO_ENTRY
    cmp #(COLO_FLIP_LAST + 1)
    bcs @again
    lda z:ES_COLO_OK
    cmp #(COLO_OK_W1 | COLO_OK_W2)
    bne @again
    lda z:ES_COLO_PH
    cmp #2
    bne @again
    lda z:ES_COLO_MODE
    cmp #COLO_M_MAP
    bne @flip
@again:
    .a8
    rep #$20
    .a16
    lda f:ES_COLO_DIAG_LONG + COLO_D_AGAIN
    inc a
    sta f:ES_COLO_DIAG_LONG + COLO_D_AGAIN
    sep #$20
    .a8
    rts
@map:
    .a8
    rep #$20
    .a16
    lda #(COLO_WBANDS * 32)     ; half the rows: 10 x 64 B
    sta z:ES_COLO_OFS + 2
    lda #(ES_V_COLO_WMAP0 + COLO_MAP_ROW * 32)
    ldx z:ES_COLO_BUF
    beq :+
    lda #(ES_V_COLO_WMAP1 + COLO_MAP_ROW * 32)
:   ldx z:ES_COLO_PH
    cpx #2
    bne :+
    clc
    adc #(COLO_WBANDS * 16)
:   sta z:ES_COLO_OFS
    lda #COLO_MAP_OFS
    cpx #2
    bne :+
    lda #(COLO_MAP_OFS + COLO_WBANDS * 32)
:   jsr colo_src
    sep #$20
    .a8
    jsr colo_band_copy
@quiet:
    .a8
    jsr colo_pal_due
@flip:
    .a8
    lda z:ES_COLO_PH
    cmp #2
    beq :+
    inc z:ES_COLO_PH
    rts
:   lda #ES_V_COLO_WMAP0_SC_BASE
    ldx z:ES_COLO_BUF
    beq :+
    lda #ES_V_COLO_WMAP1_SC_BASE
:   sta a:$2107                 ; the whole new picture, at once
    stz z:ES_COLO_PH
    rep #$20
    .a16
    lda f:ES_COLO_DIAG_LONG + COLO_D_FLIPS
    inc a
    sta f:ES_COLO_DIAG_LONG + COLO_D_FLIPS
    lda f:ES_SM_FRAME_LONG
    tax
    sec
    sbc f:ES_COLO_DIAG_LONG + COLO_D_STAMP
    sta f:ES_COLO_DIAG_LONG + COLO_D_CAD
    cmp f:ES_COLO_DIAG_LONG + COLO_D_WORST
    bcc :+
    sta f:ES_COLO_DIAG_LONG + COLO_D_WORST
:   cmp #3
    bcc :+
    lda f:ES_COLO_DIAG_LONG + COLO_D_SLOW
    inc a
    sta f:ES_COLO_DIAG_LONG + COLO_D_SLOW
:   lda f:ES_COLO_DIAG_LONG + COLO_D_PICS
    inc a
    sta f:ES_COLO_DIAG_LONG + COLO_D_PICS
    txa
    sta f:ES_COLO_DIAG_LONG + COLO_D_STAMP
    sep #$20
    .a8
    rts

; --- colo_pal_due: send the palette step if it is not the one in CGRAM -----------
colo_pal_due:
    .a8
    .i16
    lda z:ES_COLO_PALK
    cmp z:ES_COLO_PALN
    beq :+
    sta z:ES_COLO_PALN
    jmp colo_send_pal
:   rts

; --- colo_ask: a picture was just asked for; note when --------------------------
; CONTRACT colo_ask
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the line and frame of the asking; the sleep stub watches for the
;             SA-1's answer to the call just made
;   clobbers: A, N, Z
;   assumes:  straight after an accepted sa1_call
;   tail:     rts
colo_ask:
    .a16
    .i16
    sep #$20
    .a8
    jsr colo_vline
    .a16
    sta z:ES_COLO_ASK
    lda f:ES_SM_FRAME_LONG
    sta z:ES_COLO_ASKF
    lda a:ES_I_SA1_MBOX + 4     ; the call's number: the SA-1 shows its low
    and #$000F                  ;   nibble when it is done
    ora #$0080
    sta z:ES_COLO_WATCH
    rts

; --- colo_answer: it is done; keep the longest time one took, in lines ------------
; CONTRACT colo_answer
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      ES_COLO_DIAG's COLO_D_USED at least the lines this picture took
;   clobbers: A, X, N, Z, C
;   assumes:  sa1_poll said done, once per colo_ask
;   tail:     rts
colo_answer:
    .a16
    .i16
    lda z:ES_COLO_WATCH
    beq @seen
    stz z:ES_COLO_WATCH         ; not seen while waiting: it ended just now
    sep #$20
    .a8
    jsr colo_vline
    .a16
    sta z:ES_COLO_DONE
    lda f:ES_SM_FRAME_LONG
    sta z:ES_COLO_DONEF
@seen:
    .a16
    lda z:ES_COLO_DONEF
    sec
    sbc z:ES_COLO_ASKF
    and #$00FF
    ldx z:ES_COLO_DONE
    cpx #225                    ; the NMI counts the frame at line 225, not at 0
    bcc :+
    dec a
:   tax
    lda z:ES_COLO_DONE
    sec
    sbc z:ES_COLO_ASK
@frame:
    .a16
    dex
    bmi :+
    clc
    adc #262
    bra @frame
:   cmp f:ES_COLO_DIAG_LONG + COLO_D_USED
    bcc :+
    sta f:ES_COLO_DIAG_LONG + COLO_D_USED
:   rts

; --- colo_sync: sleep in WRAM until the NMI and W3 have both run --------------
; CONTRACT colo_sync
;   entry:    A16 I16 DB=0 DP=0
;   exit:     A16 I16
;   out:      the NMI armed and consumed once, then this frame's top band
;             serviced: the tick that follows owns the OAM shadow until the
;             next W3
;   clobbers: A, N, Z
;   assumes:  the band IRQ is armed. The stub runs from WRAM: a sleeping S-CPU
;             still holds the memory it last fetched from, and the SA-1 would
;             wait a cycle on each of its ROM reads (docs/sa1.md §4)
;   tail:     rts
colo_sync:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "colo_sync"
    sep #$20
    .a8
    stz z:ES_COLO_LIVE
    lda #1
    sta z:ES_SM_NMI
    jsl ES_COLO_IDLE_LONG
    rep #$20
    .a16
    rts
; entered A8, D = DB = 0. The band IRQ can only set LIVE after the NMI cleared
; nmi_ready: W3 is the first window after VBlank. While it waits it watches the
; SA-1's message nibble and notes the line on which a picture was finished: the
; only clock the console gives us for how hard the chip is working. No `wai`:
; every fetch is WRAM, every read a register, so nobody else's bus is touched.
colo_idle_rom:
    .a8
    .i16
    lda z:ES_COLO_LIVE
    beq @watch
    lda z:ES_SM_NMI
    bne @watch
    rtl
@watch:
    .a8
    lda z:ES_COLO_WATCH         ; $80 | the nibble it will show, 0 = nothing asked
    beq colo_idle_rom
    eor a:$2300
    and #$0F
    bne colo_idle_rom
    stz z:ES_COLO_WATCH
    sei                         ; (the band IRQ reads the same counter)
    lda a:$2137
    lda a:$213F
    lda a:$213D
    sta z:ES_COLO_DONE
    lda a:$213D
    cli
    and #1
    sta z:ES_COLO_DONE + 1
    lda a:ES_SM_FRAME
    sta z:ES_COLO_DONEF
    bra colo_idle_rom
colo_idle_end:
.assert ES_SM_FRAME_BANK = $7E && (ES_SM_FRAME >> 13) = 0, error, "colo_scr: the stub reads the frame counter with DB = 0"
.assert colo_idle_end - colo_idle_rom <= ES_COLO_IDLE_SIZE, error, "colo_scr: the idle stub outgrew its claim"
