; =============================================================================
; nw_scr.asm — the machine's screen, and the live picture's way into VRAM
; =============================================================================
; Scene-scoped. feature.toml says what the three windows carry.

NW_BQ  = $4300 + ES_H_NW_BQ_CH * 16
NW_BC  = $4300 + ES_H_NW_BC_CH * 16
NW_BO  = $4300 + ES_H_NW_BO_CH * 16
NW_VQ  = $4300 + ES_H_NW_VQ_CH * 16
NW_UPR = $4300 + ES_D_NW_UP_CH * 16

NW_TOP     = 12               ; forced-blank lines above the picture
NW_LINES   = 200
NW_V_BOT   = NW_TOP + NW_LINES + 1 ; W1's internal scanline
NW_V_TOP   = 0                         ; W3's: HDMA's own start on this line is
                                       ;   over before the handler's first DMA
NW_V_SPLIT = 112
NW_ROW     = 32 * 32            ; one row of 32 tiles, bytes
NW_CDMA    = (5 << 2) | 1     ; character conversion: 32 tiles wide, 4bpp
NW_VOFS    = 0 - NW_TOP - 1 ; the first shown line is map line 0

NW_M_NONE = 0                 ; what a picture brings beside its wheel
NW_M_MAP  = 1
NW_M_PIN  = 2

NW_D_W1 = 0
NW_D_W2 = 2
NW_D_W3 = 4
NW_D_FLIPS = 6
NW_D_LATE  = 8
NW_D_TICK  = 10               ; the line the main thread's work ends on, at most
NW_D_STAMP = 12
NW_D_PICS  = 14               ; pictures shown since the show last cleared this
NW_D_SLOW  = 16               ; ... of them, those that took more than 2 frames
NW_D_WORST = 18               ; ... the most frames one took
NW_D_AGAIN = 20               ; ... half pictures sent again
NW_D_USED  = 22               ; ... the most lines from asking for a picture to
                                ;   having it; 2 frames are 524 (NTSC)
NW_OK_W1 = 1                  ; the windows that carried their half whole
NW_OK_W2 = 2
NW_W3_LAST = 1                ; the last line on which W3 may start a transfer...
NW_FLIP_LAST = 8              ; ...or a flip
; one CHR space, three users (feature.toml): the live sets, BG2's own tiles, the
; tower's rows. BG1 numbers from its start, BG2 from 8K words in
NW_BG2_BASE  = ES_V_NW_CHR + (2 << 12)
NW_SLOT0     = (2 * NW_SET * 16 - (2 << 12)) / 16     ; BG2's number for slot 0's first tile: 192
NW_SLOTS     = 26               ; blocks of 32: a row more than can ever show
NW_T_DOWN    = 186              ; the chain running down (2 tiles), up (2), a blank:
NW_T_BLANK   = 191              ;   set 1's last 6 tiles, which no picture reaches
.assert NW_SLOT0 = 192 && ES_V_NW_CHR = 0, error, "nw_scr: the generator numbers tiles from this layout"
.assert ES_V_NW_CHR_WORDS = (2 * NW_SET + NW_SLOTS * 32) * 16, error, "nw_scr: the CHR claim is the sets and the slots"
NW_NONE      = $FFFF

; --- nw_vline: A = the scanline now -----------------------------------------
; in A8 I16, out A16 I16. Clobbers A
nw_vline:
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

; --- nw_note: keep the largest end line of window Y (a NW_D_* offset) -----
; in A8 I16, out A8 I16
nw_note:
    .a8
    .i16
    jsr nw_vline
    .a16
    tyx
    cmp f:ES_NW_DIAG_LONG, x
    bcc :+
    sta f:ES_NW_DIAG_LONG, x
:   sep #$20
    .a8
    rts

; --- nw_up_vram: one enter-time upload --------------------------------------
; CONTRACT nw_up_vram
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = source bank, X = source, Y = bytes; VMADD and VMAIN set
;   out:      the bytes in VRAM
;   clobbers: A, N, Z
;   assumes:  forced blank
;   tail:     rts
nw_up_vram:
    .a16
    .i16
    stx a:NW_UPR + 2
    sty a:NW_UPR + 5
    sep #$20
    .a8
    sta a:NW_UPR + 4
    lda #ES_D_NW_UP_DMAP
    sta a:NW_UPR + 0
    lda #ES_D_NW_UP_BBAD
    sta a:NW_UPR + 1
    lda #(1 << ES_D_NW_UP_CH)
    sta a:$420B
    rep #$20
    .a16
    rts

; --- nw_arm: everything the screen needs, under forced blank ----------------
; CONTRACT nw_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      VRAM, CGRAM, the layers, the OAM shadow (all parked), the
;             letterbox gate and the light's HDMA channel armed in scene_mgr's
;             shadow, the delivery idle
;   clobbers: A, X, Y, N, Z, C
;   assumes:  scene enter (forced blank, NMI masked)
;   tail:     rts
nw_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "nw_arm"
    stz z:ES_NW_PH
    stz z:ES_NW_BUF
    stz z:ES_NW_MODE
    stz z:ES_NW_LIVE
    stz z:ES_NW_PALK
    stz z:ES_NW_PALN
    stz z:ES_NW_SHAKE
    stz z:ES_NW_PINSET
    stz z:ES_NW_OK
    stz z:ES_NW_WATCH
    stz z:ES_NW_ENTRY
    stz z:ES_NW_PLACE
    lda #262                    ; lines a frame, for the clock
    ldx z:ES_RGN_PAL
    beq :+
    lda #312
:   sta z:ES_NW_LINES
    lda #1
    sta z:ES_NW_FRESH
    stz z:ES_NW_CHAINP
    lda #NW_CAM_HALL
    sta z:ES_NW_CAM
    sta z:ES_NW_CAMN
    lda #NW_NONE
    sta z:ES_NW_ROW
    sta z:ES_NW_FRAME
    lda #.loword(0 - NW_CAM_HALL)
    sta z:ES_NW_B1V
    stz z:ES_NW_B1H
    lda #NW_MATH_HALL
    sta z:ES_NW_MATH
    ldx #(ES_NW_DIAG_SIZE - 2)
    lda #0
:   sta f:ES_NW_DIAG_LONG, x
    dex
    dex
    bpl :-
    sep #$20
    .a8
    ldx #0
:   lda f:nw_idle_rom, x
    sta f:ES_NW_IDLE_LONG, x
    inx
    cpx #(nw_idle_end - nw_idle_rom)
    bcc :-
    lda #$FF
    sta a:$4201                 ; WRIO: $2137 may latch
    lda #$09
    sta a:$2105                 ; BGMODE 1, BG3 high (unused)
    lda #ES_V_NW_WMAP0_SC_BASE
    sta a:$2107
    lda #ES_V_NW_BMAP_SC_BASE
    sta a:$2108
    lda #(ES_V_NW_CHR_NBA | ((ES_V_NW_CHR_NBA + 2) << 4))
    sta a:$210B
    lda #((1 << 5) | (ES_V_NW_OCHR >> 13)) ; OBSEL: 8x8 and 32x32
    sta a:$2101
    lda #%00010011
    sta a:$212C                 ; TM: BG1 BG2 OBJ
    stz a:$2130                 ; CGWSEL: math everywhere, fixed colour
    jsr nw_scroll
    lda #$80
    sta a:$2115                 ; VMAIN: word step after the high byte
    rep #$20
    .a16
    ; ---- the wheel's tiles and maps start clear -----------------------------
    ldx #ES_V_NW_CHR
    stx a:$2116
    ldx #ES_V_NW_CHR_WORDS
:   stz a:$2118
    dex
    bne :-
    ldx #ES_V_NW_WMAP0
    stx a:$2116
    lda #NW_BLANK_TILE
    ldx #(ES_V_NW_WMAP0_WORDS + ES_V_NW_WMAP1_WORDS)
:   sta a:$2118
    dex
    bne :-
    ldx #ES_V_NW_OCHR
    stx a:$2116
    ldx #(128 * 16)
:   stz a:$2118
    dex
    bne :-
    ; (VMADD now stands on name 128)
    lda #ES_R_NW_OCHR_BANK
    ldx #ES_R_NW_OCHR_ADDR
    ldy #ES_R_NW_OCHR_SIZE
    jsr nw_up_vram
    ; ---- the hall's 25 rows and the one above, which the docking's jolt shows;
    ; the chain ---------------------------------------------------------------
    lda #(NW_CAM_HALL / 8 - 1)
:   pha
    sta z:ES_NW_ROW
    jsr nw_row_cells
    jsr nw_row_src              ; X = source, A = bank
    ldy #(32 * 32)
    jsr nw_up_vram
    jsr nw_row_map
    lda #.loword(ES_NW_CELLS)
    tax
    lda #ES_NW_CELLS_BANK
    ldy #64
    jsr nw_up_vram
    pla
    inc a
    cmp #(NW_CAM_HALL / 8 + 25)
    bcc :-
    lda #NW_NONE
    sta z:ES_NW_ROW
    ldx #(NW_BG2_BASE + NW_T_DOWN * 16)
    stx a:$2116
    lda #ES_R_NW_CHAIN_BANK
    ldx #ES_R_NW_CHAIN_ADDR
    ldy #128
    jsr nw_up_vram
    ; ---- every sprite parked -------------------------------------------------
    ldx #0
:   lda #$F000
    sta f:ES_NW_OAM_LONG, x
    lda #0
    sta f:ES_NW_OAM_LONG + 2, x
    inx
    inx
    inx
    inx
    cpx #NW_OAM_LOW
    bcc :-
:   sta f:ES_NW_OAM_LONG, x
    inx
    inx
    cpx #NW_OAM_ALL
    bcc :-
    sep #$20
    .a8
    jsr nw_send_pal
    lda #1
    sta z:ES_NW_OAMALL
    jsr nw_send_oam
    ; ---- the light's channel -------------------------------------------------
    ldx #(ES_H_NW_LIGHT_CH * 16)
    lda #ES_H_NW_LIGHT_DMAP
    sta f:ES_SM_HDMA_LONG + 0, x
    lda #ES_H_NW_LIGHT_BBAD
    sta f:ES_SM_HDMA_LONG + 1, x
    lda #ES_R_NW_COLD_BANK
    sta f:ES_SM_HDMA_LONG + 4, x
    rep #$20
    .a16
    lda #ES_R_NW_COLD_ADDR
    sta f:ES_SM_HDMA_LONG + 2, x
    lda #NW_TOP
    ldx #NW_LINES
    jsr bb_arm
    sep #$20
    .a8
    lda z:ES_SM_NMI + 2
    ora #(1 << ES_H_NW_LIGHT_CH)
    sta z:ES_SM_NMI + 2
    rep #$20
    .a16
    rts

; --- nw_scroll: both layers' offsets from the camera, thrown by the shake; the
; blender's layer ----------------------------------------------------------------
; in/out A8 I16. Clobbers A
nw_scroll:
    .a8
    .i16
    lda z:ES_NW_MATH
    sta a:$2131                 ; CGADSUB
    lda z:ES_NW_B1H
    sta a:$210D
    lda z:ES_NW_B1H + 1
    sta a:$210D
    stz a:$210F
    stz a:$210F
    rep #$20
    .a16
    lda z:ES_NW_SHAKE
    clc
    adc z:ES_NW_CAM
    clc
    adc #.loword(NW_VOFS)
    pha
    sep #$20
    .a8
    sta a:$2110
    xba
    sta a:$2110
    rep #$20
    .a16
    pla
    clc
    adc z:ES_NW_B1V
    sep #$20
    .a8
    sta a:$210E
    xba
    sta a:$210E
    rts

; --- the tower's rows ------------------------------------------------------------
; Row r (0-82) shows from map row r mod 32 and keeps its 32 tiles in slot r mod 26.

; --- nw_row_cells: a row's 32 map words, ready for the bottom band ----------------
; CONTRACT nw_row_cells
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       ES_NW_ROW = the tower row, 0-82
;   out:      ES_NW_CELLS = its map words: each cell's own tile in the row's slot,
;             the chain's shared tiles, or the blank
;   clobbers: A, X, Y, N, Z, C; ES_NW_OFS
;   assumes:  the main thread or scene enter
;   tail:     rts
nw_row_cells:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "nw_row_cells"
    lda z:ES_NW_ROW
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    tax                         ; the row's cells in ROM
    lda z:ES_NW_ROW
    jsr nw_slot
    asl a
    asl a
    asl a
    asl a
    asl a
    clc
    adc #NW_SLOT0
    sta z:ES_NW_OFS             ; the first tile's number
    ldy #0
@cell:
    .a16
    lda f:nw_cells_bin, x
    bpl @own
    cmp #NW_NONE
    beq @clear
    and #((1 << 15) - 1)        ; names its tile itself: the chain
    bra @put
@clear:
    .a16
    lda #NW_T_BLANK
    bra @put
@own:
    .a16
    clc
    adc z:ES_NW_OFS
@put:
    .a16
    phx
    tyx
    sta f:ES_NW_CELLS_LONG, x
    plx
    inc z:ES_NW_OFS
    inx
    inx
    iny
    iny
    cpy #64
    bcc @cell
    rts
; A mod 26
nw_slot:
    .a16
:   cmp #NW_SLOTS
    bcc :+
    sbc #NW_SLOTS
    bra :-
:   rts
; nw_row_src: VMADD = the row's slot; A = its tiles' bank, X = their address
nw_row_src:
    .a16
    .i16
    lda z:ES_NW_ROW
    jsr nw_slot
    xba
    asl a                       ; x 512 words
    clc
    adc #(ES_V_NW_CHR + 2 * NW_SET * 16)
    sta a:$2116
    lda z:ES_NW_ROW
    and #31
    xba
    asl a
    asl a                       ; x 1,024 bytes
    clc
    adc #ES_R_NW_ROWS0_ADDR
    tax
    lda z:ES_NW_ROW
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    clc
    adc #ES_R_NW_ROWS0_BANK
    rts
; nw_row_map: VMADD = the row's place in BG2's map
nw_row_map:
    .a16
    .i16
    lda z:ES_NW_ROW
    and #31
    asl a
    asl a
    asl a
    asl a
    asl a
    clc
    adc #ES_V_NW_BMAP
    sta a:$2116
    rts

; --- nw_band_from: one GP-DMA to VMADD on the band channel ----------------------
; in A8 I16: A = bank, X = address, Y = bytes, VMADD set. Clobbers A
nw_band_from:
    .a8
    .i16
    sta a:NW_BQ + 4
    stx a:NW_BQ + 2
    sty a:NW_BQ + 5
    lda #ES_H_NW_BQ_DMAP
    sta a:NW_BQ + 0
    lda #ES_H_NW_BQ_BBAD
    sta a:NW_BQ + 1
    lda #(1 << ES_H_NW_BQ_CH)
    sta a:$420B
    rts

; --- nw_job: what the top band has time for when no pinion rides in it: the row
; the camera is waiting for, else one picture of the keeper -----------------------
; in/out A8 I16
nw_job:
    .a8
    .i16
    lda #$80
    sta a:$2115
    ldx z:ES_NW_ROW
    cpx #NW_NONE
    beq @keeper
    rep #$20
    .a16
    jsr nw_row_src
    ldy #(32 * 32)
    sep #$20
    .a8
    jsr nw_band_from
    ldx #NW_NONE
    stx z:ES_NW_ROW             ; its cells went in at the bottom band
    rts
@keeper:
    .a8
    ldx z:ES_NW_FRAME
    cpx #NW_NONE
    beq @rts
    ; ---- 4 name rows of 4: ES_NW_FRAME = picture, ES_NW_FRAMET = first name ----
    rep #$20
    .a16
    txa
    xba
    asl a                       ; x 512
    clc
    adc #ES_R_NW_KEEP_ADDR
    tax
    lda z:ES_NW_FRAMET
    asl a
    asl a
    asl a
    asl a
    clc
    adc #ES_V_NW_OCHR
    sta z:ES_NW_OFS
    lda #4
    sta z:ES_NW_OFS + 2
:   lda z:ES_NW_OFS
    sta a:$2116
    clc
    adc #(16 * 16)
    sta z:ES_NW_OFS
    ldy #128
    sep #$20
    .a8
    lda #ES_R_NW_KEEP_BANK
    jsr nw_band_from
    rep #$20
    .a16
    txa
    clc
    adc #128
    tax
    dec z:ES_NW_OFS + 2
    bne :-
    sep #$20
    .a8
    ldx #NW_NONE
    stx z:ES_NW_FRAME
@rts:
    .a8
    rts

; --- nw_send_pal: palette step ES_NW_PALK -> CGRAM ------------------------
; in/out A8 I16. Forced blank
nw_send_pal:
    .a8
    .i16
    stz a:$2121
    lda #ES_H_NW_BC_DMAP
    sta a:NW_BC + 0
    lda #ES_H_NW_BC_BBAD
    sta a:NW_BC + 1
    rep #$20
    .a16
    lda z:ES_NW_PALK
    xba
    asl a                       ; x 512
    clc
    ldy z:ES_NW_PLACE
    beq :+
    adc #ES_R_NW_ROOF_ADDR
    ldy #ES_R_NW_ROOF_BANK
    bra :++
:   adc #ES_R_NW_HALL_ADDR
    ldy #ES_R_NW_HALL_BANK
:   sta a:NW_BC + 2
    sep #$20
    .a8
    tya
    sta a:NW_BC + 4
    rep #$20
    .a16
    lda #(ES_C_NW_PAL_WORDS * 2)
    sta a:NW_BC + 5
    sep #$20
    .a8
    lda #(1 << ES_H_NW_BC_CH)
    sta a:$420B
    rts

; --- nw_send_oam: the shadow -> OAM: all of it, or the entries the hall uses and
; the size bits (what the letters and the stars do not need, the bands do) --------
; in/out A8 I16. Forced blank
nw_send_oam:
    .a8
    .i16
    lda #ES_H_NW_BO_DMAP
    sta a:NW_BO + 0
    lda #ES_H_NW_BO_BBAD
    sta a:NW_BO + 1
    lda #ES_NW_OAM_BANK
    sta a:NW_BO + 4
    ldx #0
    stx a:$2102
    ldx #ES_NW_OAM
    stx a:NW_BO + 2
    ldx #NW_OAM_ALL
    lda z:ES_NW_PH              ; (never all of it beside a wheel row)
    dec a
    beq @part
    lda z:ES_NW_OAMALL
    bne :+
@part:
    .a8
    ldx #(NW_O_TEXT * 4)
:   stx a:NW_BO + 5
    lda #(1 << ES_H_NW_BO_CH)
    sta a:$420B
    cpx #NW_OAM_ALL
    beq :+
    ldx #(NW_OAM_LOW / 2)
    stx a:$2102
    ldx #(ES_NW_OAM + NW_OAM_LOW)
    stx a:NW_BO + 2
    ldx #32
    stx a:NW_BO + 5
    lda #(1 << ES_H_NW_BO_CH)
    sta a:$420B
:   rts

; --- nw_src: X = the picture's BW-RAM offset + A ----------------------------
; in A16 I16 (A = an offset into the picture), out X. Clobbers A
nw_src:
    .a16
    .i16
    ldx z:ES_NW_BUF
    beq :+
    clc
    adc #(ES_B_NW_PIC1_OFS - ES_B_NW_PIC0_OFS)
:   clc
    adc #ES_B_NW_PIC0_OFS
    tax
    rts

; --- nw_band_tiles: X = BW-RAM offset, ES_NW_OFS = VRAM word, +2 = bytes --
; one conversion and one GP-DMA on the band channel. in/out A8 I16
nw_band_tiles:
    .a8
    .i16
.ifdef NW_CORE
    jsr nw_core_x
.endif
    lda #NW_CDMA
    ldy #ES_I_NW_CCBUF_OFS
    jsr sa1_cc1_open
    jsr nw_band_copy
    lda #NW_CDMA
    jmp sa1_cc1_close
; the same without a conversion: BW-RAM bytes as they stand
nw_band_copy:
    .a8
    .i16
    lda #$80
    sta a:$2115
    ldy z:ES_NW_OFS
    sty a:$2116
    lda #ES_H_NW_BQ_DMAP
    sta a:NW_BQ + 0
    lda #ES_H_NW_BQ_BBAD
    sta a:NW_BQ + 1
    stx a:NW_BQ + 2
    lda #ES_B_NW_PIC0_BANK
    sta a:NW_BQ + 4
    ldy z:ES_NW_OFS + 2
    sty a:NW_BQ + 5
    lda #(1 << ES_H_NW_BQ_CH)
    sta a:$420B
    rts

; --- nw_wrow: where the current half's rows live ----------------------------
; in A16 I16, A = 0 (W1: row 0) or NW_ROW (W2: rows 1-5, then 6-10). Out: X = the BW-RAM
; offset, ES_NW_OFS = the VRAM word
nw_wrow:
    .a16
    .i16
    ldy z:ES_NW_PH
    cpy #2
    bne :+
    clc
    adc #(NW_ROW * 5)          ; rows 6-10: the second W2 has no W1 before it
:   pha
    lsr a                       ; bytes -> VRAM words
    clc
    adc #ES_V_NW_CHR
    ldy z:ES_NW_BUF
    beq :+
    clc
    adc #(NW_SET * 16)
:   sta z:ES_NW_OFS
    pla
    jmp nw_src

; =============================================================================
; nw_irq — the scanline IRQ: W1 below the picture, W3 above it
; =============================================================================
; The rail supplies band_hold / band_release (NMITIMEN is scene code's to write):
; no NMI, and what came due meanwhile, at once.
; WIDTH-RISK: interrupt entry, width unknown. Full push, DB = D = 0, full
; restore. Which band fired is read off the V counter, never remembered.
nw_irq:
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
.ifdef NW_STRAIN
    lda a:ES_SM_FRAME           ; every 16th frame both bands start ~5 lines late
    and #15
    cmp #5
    bne :++
    ldx #(5 << 5)
:   dex
    bne :-
:
.endif
    jsr nw_vline
    .a16
    cmp #NW_V_SPLIT
    bcs @bottom
    ; ---- W3: the top band ----------------------------------------------------
    sta z:ES_NW_ENTRY
    pha
    lda #NW_V_BOT
    jsr irq_arm_v
    pla
    cmp #(NW_V_TOP + 2)
    bcc :+
    lda f:ES_NW_DIAG_LONG + NW_D_LATE
    inc a
    sta f:ES_NW_DIAG_LONG + NW_D_LATE
:   sep #$20
    .a8
    jsr nw_w3
    ldy #NW_D_W3
    jsr nw_note
    lda #1
    sta z:ES_NW_LIVE
    bra @out
@bottom:
    .a16
    lda #NW_V_TOP
    jsr irq_arm_v
    sep #$20
    .a8
    jsr band_hold               ; W1 may run past line 225: the NMI waits, or it
    jsr nw_w1                   ;   would take VMADD from under it
    jsr band_release
    ldy #NW_D_W1
    jsr nw_note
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
; A window says in ES_NW_OK that it carried its share whole. The top band
; moves on only when both have; otherwise the same half is sent again, into
; tiles nobody sees, and the picture on screen stays up a little longer.
nw_w1:
    .a8
    .i16
    stz z:ES_NW_OK
    stz z:ES_NW_ROWM
    lda z:ES_NW_PH
    beq @oam
    cmp #2
    beq @second
    rep #$20
    .a16
    lda #NW_ROW
    sta z:ES_NW_OFS + 2
    lda #0
    jsr nw_wrow
    sep #$20
    .a8
    jsr nw_band_tiles
    bra @check
@second:
    .a8
    lda z:ES_NW_MODE
    cmp #NW_M_PIN
    bne @sent                   ; nothing of this picture's rides here
    jsr nw_pin_row
@check:
    .a8
    ldy a:NW_BQ + 5           ; DAS: 0 once every byte has gone
    bne @oam
@sent:
    .a8
    lda #NW_OK_W1
    sta z:ES_NW_OK
@oam:
    .a8
    ldx z:ES_NW_ROW             ; the camera waits for a row, and the top band to come
    cpx #NW_NONE                ; is the picture's: then the sprites wait too, or they
    beq @send                   ; would stand a line off the tower
    lda z:ES_NW_PH
    cmp #1
    bne @send
    lda z:ES_NW_MODE
    bne @wait
@send:
    .a8
    jsr nw_send_oam
@wait:
    .a8
    lda #$80
    sta a:$2115
    ; ---- the chain's four tiles, where they have run to ------------------------
    rep #$20
    .a16
    lda #(NW_BG2_BASE + NW_T_DOWN * 16)
    sta a:$2116
    lda z:ES_NW_CHAINP
    and #$0F00                  ; 16 places, 8.8
    lsr a                       ; x 128 bytes
    clc
    adc #ES_R_NW_CHAIN_ADDR
    tax
    ldy #128
    sep #$20
    .a8
    lda #ES_R_NW_CHAIN_BANK
    jsr nw_band_from
    ; ---- the cells of the row the camera waits for: nobody sees them yet -------
    ldx z:ES_NW_ROW
    cpx #NW_NONE
    beq :+
    rep #$20
    .a16
    jsr nw_row_map
    ldx #.loword(ES_NW_CELLS)
    ldy #64
    sep #$20
    .a8
    lda #ES_NW_CELLS_BANK
    jsr nw_band_from
    lda #1
    sta z:ES_NW_ROWM            ; ...and they are in
:   rts

; --- nw_pin_row: the pinion's row for this half (32 names) -------------------
nw_pin_row:
    .a8
    .i16
    rep #$20
    .a16
    lda #NW_ROW
    sta z:ES_NW_OFS + 2
    lda #ES_V_NW_OCHR
    ldx z:ES_NW_BUF
    beq :+
    clc
    adc #(64 * 16)
:   ldx z:ES_NW_PH
    cpx #2
    bne :+
    clc
    adc #(32 * 16)
:   sta z:ES_NW_OFS
    lda #(NW_PIN_TILE * 32)
    cpx #2
    bne :+
    lda #(NW_PIN_TILE * 32 + NW_ROW)
:   jsr nw_src
    sep #$20
    .a8
    jmp nw_band_tiles

; --- W2 (the NMI hook): five wheel rows ---------------------------------------
; CONTRACT nw_nmi
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      the VBlank window's 5,120 B of the picture being delivered, if
;             one is; nothing otherwise
;   clobbers: A, X, Y, N, Z, C
;   assumes:  sm_nmi_hook, in VBlank
;   tail:     rts
nw_nmi:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "nw_nmi"
.ifdef NW_STRAIN
    lda a:ES_SM_FRAME           ; every 32nd VBlank carries nothing
    and #31
    cmp #9
    beq @none
.endif
    lda z:ES_NW_PH
    beq @none
    rep #$20
    .a16
    lda #NW_ROW
    jsr nw_wrow
    sep #$20
    .a8
.ifdef NW_CORE
    jmp nw_core_w2
.endif
    lda #NW_CDMA
    ldy #ES_I_NW_CCBUF_OFS
    jsr sa1_cc1_open
    lda #$80
    sta a:$2115
    ldy z:ES_NW_OFS
    sty a:$2116
    lda #ES_H_NW_VQ_DMAP
    sta a:NW_VQ + 0
    lda #ES_H_NW_VQ_BBAD
    sta a:NW_VQ + 1
    stx a:NW_VQ + 2
    lda #ES_B_NW_PIC0_BANK
    sta a:NW_VQ + 4
    ldy #(NW_ROW * 5)
    lda z:ES_NW_PH
    cmp #2
    bne :+
    ldy #(NW_ROW * 5 - 6 * 32)  ; the set's last six tiles are not a picture's
:   sty a:NW_VQ + 5
    lda #(1 << ES_H_NW_VQ_CH)
    sta a:$420B
    lda #NW_CDMA
    jsr sa1_cc1_close
    ldy a:NW_VQ + 5
    bne :+                      ; bytes left behind: not sent
    jsr nw_vline
    .a16
    cmp #225                    ; past line 0: its last bytes fell on a drawn line
    sep #$20
    .a8
    bcc :+
    lda #NW_OK_W2
    tsb z:ES_NW_OK
:   ldy #NW_D_W2
    jsr nw_note
@none:
    .a8
    rts

.ifdef NW_CORE
; --- the console's board, played in the emulator ----------------------------------
; There a conversion told bank 0 keeps only the low 13 bits: it reads the first 8 KiB
; of BW-RAM, whatever was asked for. X = the offset, in and out. A8 I16
nw_core_x:
    .a8
    .i16
    rep #$20
    .a16
    txa
    and #$1FFF
    tax
    sep #$20
    .a8
    rts
nw_core_w2:                     ; W2's five rows: in two pieces where the 8 KiB end
    .a8
    .i16
    ldy #(NW_ROW * 5)
    lda z:ES_NW_PH
    cmp #2
    bne :+
    ldy #(NW_ROW * 5 - 6 * 32)
:   jsr nw_core_x
    phy                         ; the bytes to go
    rep #$20
    .a16
    txa
    and #$1FFF
    eor #$FFFF
    clc
    adc #((1 << 13) + 1)        ; to the 8 KiB's end
    cmp 1, s
    bcc :+
    lda 1, s
:   sta z:ES_NW_OFS + 2
    pha
    sep #$20
    .a8
    jsr nw_core_send
    rep #$20
    .a16
    lda 3, s
    sec
    sbc 1, s
    beq @whole
    sta z:ES_NW_OFS + 2
    lda 1, s
    lsr a
    clc
    adc z:ES_NW_OFS
    sta z:ES_NW_OFS
    ldx #0
    sep #$20
    .a8
    jsr nw_core_x
    jsr nw_core_send
    rep #$20
    .a16
@whole:
    .a16
    pla
    pla
    sep #$20
    .a8
    lda #NW_OK_W2
    tsb z:ES_NW_OK
    rts
nw_core_send:
    .a8
    .i16
    lda #NW_CDMA
    ldy #ES_I_NW_CCBUF_OFS
    jsr sa1_cc1_open
    jsr nw_band_copy
    lda #NW_CDMA
    jmp sa1_cc1_close
.endif

; --- W3: the pinion's first row, or half the tilemap; the palette when there is
; time for it (never beside the pinion); the flip ----------------------------------
nw_w3:
    .a8
    .i16
    jsr nw_w3_send
    ; ---- the camera moves unless the row it needs is still outside -------------
    ldx z:ES_NW_ROW
    cpx #NW_NONE
    bne :+
    ldx z:ES_NW_CAMN
    stx z:ES_NW_CAM
:   jmp nw_scroll

nw_w3_send:
    .a8
    .i16
    lda z:ES_NW_ENTRY
    cmp #(NW_W3_LAST + 1)
    lda z:ES_NW_PH
    bne :+
    bcs @rts
    jmp nw_spare
@rts:
    .a8
    rts
:   bcs @late
    lda z:ES_NW_OK
    cmp #(NW_OK_W1 | NW_OK_W2)
    bne @again
    lda z:ES_NW_MODE
    beq @quiet
    cmp #NW_M_MAP
    bne :+
    jmp @map
:   lda z:ES_NW_PH
    cmp #2
    beq @quiet
    jsr nw_pin_row
    jmp @flip
@late:
    .a8
    ; ---- entered late: only a flip that needs nothing more still fits ---------
    lda z:ES_NW_ENTRY
    cmp #(NW_FLIP_LAST + 1)
    bcs @again
    lda z:ES_NW_OK
    cmp #(NW_OK_W1 | NW_OK_W2)
    bne @again
    lda z:ES_NW_PH
    cmp #2
    bne @again
    lda z:ES_NW_MODE
    cmp #NW_M_MAP
    bne @flip
@again:
    .a8
    rep #$20
    .a16
    lda f:ES_NW_DIAG_LONG + NW_D_AGAIN
    inc a
    sta f:ES_NW_DIAG_LONG + NW_D_AGAIN
    sep #$20
    .a8
    rts
@map:
    .a8
    rep #$20
    .a16
    lda #(NW_WBANDS * 32)     ; half the rows: 10 x 64 B
    sta z:ES_NW_OFS + 2
    lda #(ES_V_NW_WMAP0 + NW_MAP_ROW * 32)
    ldx z:ES_NW_BUF
    beq :+
    lda #(ES_V_NW_WMAP1 + NW_MAP_ROW * 32)
:   ldx z:ES_NW_PH
    cpx #2
    bne :+
    clc
    adc #(NW_WBANDS * 16)
:   sta z:ES_NW_OFS
    lda #NW_MAP_OFS
    cpx #2
    bne :+
    lda #(NW_MAP_OFS + NW_WBANDS * 32)
:   jsr nw_src
    sep #$20
    .a8
    jsr nw_band_copy
    jsr nw_pal_due
    bra @flip
@quiet:
    .a8
    jsr nw_spare
@flip:
    .a8
    lda z:ES_NW_PH
    cmp #2
    beq :+
    inc z:ES_NW_PH
    rts
:   lda #ES_V_NW_WMAP0_SC_BASE
    ldx z:ES_NW_BUF
    beq :+
    lda #ES_V_NW_WMAP1_SC_BASE
:   sta a:$2107                 ; the whole new picture, at once:
    lda z:ES_NW_MODE
    cmp #NW_M_PIN
    beq :+
    jmp @shown
:   ; ---- ...the pinion's four sprites to its new set, in the shadow and in OAM -
    lda z:ES_NW_BUF
    beq :+
    lda #64
:   sta z:ES_NW_PINSET
    ldx #(NW_O_PIN * 2)
    stx a:$2102                 ; OAMADD, in words
    clc
    .repeat 4, N
    sta f:ES_NW_OAM_LONG + (NW_O_PIN + N) * 4 + 2
    pha
    .repeat 4, B
    lda f:ES_NW_OAM_LONG + (NW_O_PIN + N) * 4 + B
    sta a:$2104
    .endrepeat
    pla
    adc #4
    .endrepeat
@shown:
    .a8
    stz z:ES_NW_PH
    rep #$20
    .a16
    lda f:ES_NW_DIAG_LONG + NW_D_FLIPS
    inc a
    sta f:ES_NW_DIAG_LONG + NW_D_FLIPS
    lda f:ES_SM_FRAME_LONG
    tax
    sec
    sbc f:ES_NW_DIAG_LONG + NW_D_STAMP
    ldy z:ES_NW_FRESH           ; the first of a scene follows a pause, not a delay
    beq :+
    stz z:ES_NW_FRESH
    lda #2
:   cmp f:ES_NW_DIAG_LONG + NW_D_WORST
    bcc :+
    sta f:ES_NW_DIAG_LONG + NW_D_WORST
:   cmp #3
    bcc :+
    lda f:ES_NW_DIAG_LONG + NW_D_SLOW
    inc a
    sta f:ES_NW_DIAG_LONG + NW_D_SLOW
:   lda f:ES_NW_DIAG_LONG + NW_D_PICS
    inc a
    sta f:ES_NW_DIAG_LONG + NW_D_PICS
    txa
    sta f:ES_NW_DIAG_LONG + NW_D_STAMP
    sep #$20
    .a8
    rts

; --- nw_spare: a top band with nothing of the picture's in it: the palette if it
; is due, else a job. A row whose cells are not in yet waits ------------------------
nw_spare:
    .a8
    .i16
    ldx z:ES_NW_ROW
    cpx #NW_NONE
    beq :+
    lda z:ES_NW_ROWM
    beq @rts
    jmp nw_job                  ; the camera goes first
:   lda z:ES_NW_PALK
    cmp z:ES_NW_PALN
    bne nw_pal_due
    jmp nw_job
@rts:
    .a8
    rts

; --- nw_pal_due: send the palette step if it is not the one in CGRAM -----------
nw_pal_due:
    .a8
    .i16
    lda z:ES_NW_PALK
    cmp z:ES_NW_PALN
    beq :+
    sta z:ES_NW_PALN
    jmp nw_send_pal
:   rts

; --- nw_ask: a picture was just asked for; note when --------------------------
; CONTRACT nw_ask
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the line and frame of the asking; the sleep stub watches for the
;             SA-1's answer to the call just made
;   clobbers: A, N, Z
;   assumes:  straight after an accepted sa1_call
;   tail:     rts
nw_ask:
    .a16
    .i16
    sep #$20
    .a8
    jsr nw_vline
    .a16
    sta z:ES_NW_ASK
    lda f:ES_SM_FRAME_LONG
    sta z:ES_NW_ASKF
    lda a:ES_I_SA1_MBOX + 4     ; the call's number: the SA-1 shows its low
    and #$000F                  ;   nibble when it is done
    ora #$0080
    sta z:ES_NW_WATCH
    rts

; --- nw_answer: it is done; keep the longest time one took, in lines ------------
; CONTRACT nw_answer
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      ES_NW_DIAG's NW_D_USED at least the lines this picture took
;   clobbers: A, X, N, Z, C
;   assumes:  sa1_poll said done, once per nw_ask
;   tail:     rts
nw_answer:
    .a16
    .i16
    lda z:ES_NW_WATCH
    beq @seen
    stz z:ES_NW_WATCH         ; not seen while waiting: it ended just now
    sep #$20
    .a8
    jsr nw_vline
    .a16
    sta z:ES_NW_DONE
    lda f:ES_SM_FRAME_LONG
    sta z:ES_NW_DONEF
@seen:
    .a16
    lda z:ES_NW_DONEF
    sec
    sbc z:ES_NW_ASKF
    and #$00FF
    ldx z:ES_NW_DONE
    cpx #225                    ; the NMI counts the frame at line 225, not at 0
    bcc :+
    dec a
:   tax
    lda z:ES_NW_DONE
    sec
    sbc z:ES_NW_ASK
@frame:
    .a16
    dex
    bmi :+
    clc
    adc z:ES_NW_LINES
    bra @frame
:   cmp f:ES_NW_DIAG_LONG + NW_D_USED
    bcc :+
    sta f:ES_NW_DIAG_LONG + NW_D_USED
:   rts

; --- nw_sync: sleep in WRAM until the NMI and W3 have both run --------------
; CONTRACT nw_sync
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
nw_sync:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "nw_sync"
    sep #$20
    .a8
    ldy #NW_D_TICK
    jsr nw_note
    stz z:ES_NW_LIVE
    lda #1
    sta z:ES_SM_NMI
    jsl ES_NW_IDLE_LONG
    rep #$20
    .a16
    rts
; entered A8, D = DB = 0. The band IRQ can only set LIVE after the NMI cleared
; nmi_ready: W3 is the first window after VBlank. While it waits it watches the
; SA-1's message nibble and notes the line on which a picture was finished: the
; only clock the console gives us for how hard the chip is working. No `wai`:
; every fetch is WRAM, every read a register, so nobody else's bus is touched.
nw_idle_rom:
    .a8
    .i16
    lda z:ES_NW_LIVE
    beq @watch
    lda z:ES_SM_NMI
    bne @watch
    rtl
@watch:
    .a8
    lda z:ES_NW_WATCH         ; $80 | the nibble it will show, 0 = nothing asked
    beq nw_idle_rom
    eor a:$2300
    and #$0F
    bne nw_idle_rom
    stz z:ES_NW_WATCH
@clock:
    .a8
    lda a:ES_SM_FRAME
    sta z:ES_NW_DONEF
    sei                         ; (the band IRQ reads the same counter)
    lda a:$2137
    lda a:$213F
    lda a:$213D
    sta z:ES_NW_DONE
    lda a:$213D
    cli
    and #1
    sta z:ES_NW_DONE + 1
    lda a:ES_SM_FRAME           ; an NMI in between: line and frame disagree
    cmp z:ES_NW_DONEF
    bne @clock
    bra nw_idle_rom
nw_idle_end:
.assert ES_SM_FRAME_BANK = $7E && (ES_SM_FRAME >> 13) = 0, error, "nw_scr: the stub reads the frame counter with DB = 0"
.assert nw_idle_end - nw_idle_rom <= ES_NW_IDLE_SIZE, error, "nw_scr: the idle stub outgrew its claim"
