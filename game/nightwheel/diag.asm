; =============================================================================
; diag.asm — the console check of the tile delivery (build/nightwheel_diag.sfc)
; =============================================================================
; Not part of the show: assembled with -D NW_DIAG, it takes the machine over after
; boot, under forced blank, with no interrupts and no sound. The same 416 tiles, which
; are known and all different, go from BW-RAM to VRAM in six ways, 8 times each, and
; are read back out of VRAM and compared (docs/notes/nightwheel.md §10):
;   1  as the show does: conversion, address bank 0, the SA-1 drawing
;   2  the same, the SA-1 asleep, its BW-RAM window left on the other picture
;   3  the same, asleep, the window put on the 8 KiB being sent
;   4  conversion with the full address, bank $40; the SA-1 drawing
;   5  the same, asleep
;   6  no conversion: a plain copy; the SA-1 drawing
; What the board does shows in which ways fail. It keeps 13 bits of a bank-0 address
; (what its core's source does, simulated): 1, 2 and 3, 1,280 tiles each, from tile 256.
; It follows the SA-1's window: 1 and 2. Its converter cannot keep up beside a busy
; SA-1: 1 and 4.
DG_TILES = 13 * 32
DG_PASS  = 8
DG_FONT  = 1 << 13              ; VRAM words: the letters, then their map
DG_MAP   = (1 << 13) + (3 << 11)
DG_BAD   = US_SL_LONG           ; 6 words: wrong tiles; 6 more: the first one's number
DG_1ST   = US_SL_LONG + 12
DG_BANK  = US_SL_LONG + 24
DG_ROWS  = US_LINE_LONG         ; a saving build's own three: 6 words each
DG_GOT   = US_LINE_LONG + 12
DG_WHERE = US_LINE_LONG + 24
DG_WAY   = US_CRANK
DG_LEFT  = US_CF
DG_SEG   = US_CV
DG_ANG   = US_ANG

; --- the known tiles: word n+1 = 5 * word n + a constant, a cycle of 65,536 ----------
.macro DG_NEXT                  ; WIDTH-RISK: A16 in and out
    sta z:US_TMP
    asl a
    asl a
    clc
    adc z:US_TMP
    clc
    adc #4951
.endmacro

diag:
    .a16
    .i16
.ifdef NW_SAVE
    jsr sv_begin                ; first of all: "started, not finished"
.endif
    sep #$20
    .a8
    lda #$80
    sta a:$2100                 ; REG-LINT: ok — a check ROM, no scene runs
    stz a:$4200
    stz a:$420C
    sta a:$2115
    lda #$09
    sta a:$2105                 ; REG-LINT: ok — a check ROM, no scene runs
    lda #(DG_MAP >> 8)
    sta a:$2107                 ; REG-LINT: ok — a check ROM, no scene runs
    lda #(DG_FONT >> 12)
    sta a:$210B                 ; REG-LINT: ok — a check ROM, no scene runs
    lda #1
    sta a:$212C                 ; REG-LINT: ok — a check ROM, no scene runs
    stz a:$212D                 ; REG-LINT: ok — a check ROM, no scene runs
    stz a:$2130                 ; REG-LINT: ok — a check ROM, no scene runs
    stz a:$2131                 ; REG-LINT: ok — a check ROM, no scene runs
    stz a:$210D                 ; REG-LINT: ok — a check ROM, no scene runs
    stz a:$210D                 ; REG-LINT: ok — a check ROM, no scene runs
    lda #$FF
    sta a:$210E                 ; REG-LINT: ok — a check ROM, no scene runs
    sta a:$210E                 ; REG-LINT: ok — a check ROM, no scene runs
    ; ---- letters and their colours --------------------------------------------
    ldx #(DG_FONT + 128 * 16)
    stx a:$2116
    rep #$20
    .a16
    lda #ES_R_NW_OCHR_BANK
    ldx #ES_R_NW_OCHR_ADDR
    ldy #ES_R_NW_OCHR_SIZE
    jsr nw_up_vram
    sep #$20
    .a8
    stz a:$2121
    ldx #0
:   lda f:nw_hall_bin + 15 * 512 + 176 * 2, x
    sta a:$2122
    inx
    cpx #32
    bcc :-
    stz a:$2121
    stz a:$2122                 ; a dark blue ground
    lda #$20
    sta a:$2122
    rep #$20
    .a16
    ldx #DG_FONT                ; name 0: clear
    stx a:$2116
    ldx #16
:   stz a:$2118
    dex
    bne :-
    stz z:DG_ANG
    jsr dg_fill
.ifdef NW_SAVE
    ldx #34
    lda #0
:   sta f:DG_ROWS, x
    dex
    dex
    bpl :-
.endif
dg_again:
    .a16
    ldx #22
    lda #0
:   sta f:DG_BAD, x
    dex
    dex
    bpl :-
.ifdef NW_SAVE
    lda a:ES_SA1_DIAG
    lsr a                       ; bit 0: the SA-1 never signed in
    bcc :+
    lda #SVE_BOOT
    bra dg_end
:
.endif
    jsr dg_clear
    ldx #.loword(dg_t_run)
    jsr dg_page
    ldx #60
    jsr dg_show
    lda #DG_PASS
    sta z:DG_LEFT
dg_pass:
    .a16
    stz z:DG_WAY
dg_way1:
    .a16
    jsr dg_poison
    jsr dg_send
    jsr dg_check
    inc z:DG_WAY
    lda z:DG_WAY
    cmp #6
    bcc dg_way1
.ifdef NW_SAVE
    lda f:SV_A + SV_DONE        ; one more pass: in the save too, should this be cut off
    inc a
    ldx #SV_DONE
    SV_PUT
    lda a:ES_SA1_DIAG
    and #SA1_DF_WAIT            ; no more of this: every wait would run out
    beq :+
    lda #SVE_LOST
    bra dg_end
:
.endif
    dec z:DG_LEFT
.ifdef NW_SAVE
    beq :+
    jmp dg_pass
:   lda #SVE_WHOLE
dg_end:
    .a16
    jsr sv_finish
    jsr dg_result
dg_stay:
    .a16
    ldx #60                     ; the page stays; nothing touches BW-RAM any more
    jsr dg_show
    bra dg_stay
.else
    bne dg_pass
    jsr dg_result
    ldx #(15 * 60)                  ; 15 seconds to read it, then again
    jsr dg_show
    bra dg_again
.endif

; --- dg_show: X frames of picture. A16 I16 ------------------------------------------
dg_show:
    .a16
    .i16
    sep #$20
    .a8
    jsr dg_vb
    lda #$0F
    sta a:$2100                 ; REG-LINT: ok — a check ROM, no scene runs
:   jsr dg_vb
    dex
    bne :-
    lda #$80
    sta a:$2100                 ; REG-LINT: ok — a check ROM, no scene runs
    rep #$20
    .a16
    rts
dg_vb:                          ; to the start of the next VBlank
    .a8
    .i16
:   lda a:$4212
    bmi :-
:   lda a:$4212
    bpl :-
    rts

; --- dg_fill: the bitmap whose tiles those are, into BW-RAM picture 0. A16 I16 -------
dg_fill:
    .a16
    .i16
    lda #1
    sta z:US_RNG
    stz z:US_TMP2               ; the tile
@tile:
    .a16
    ldx #0
    lda z:US_RNG
:   sta f:US_LINE_LONG, x
    DG_NEXT
    inx
    inx
    cpx #32
    bcc :-
    sta z:US_RNG
    lda z:US_TMP2               ; its place: 1,024 B a row of 32, 4 B across
    and #$FFE0
    asl a
    asl a
    asl a
    asl a
    asl a
    sta z:US_TMP
    lda z:US_TMP2
    and #31
    asl a
    asl a
    clc
    adc z:US_TMP
    tax                         ; X = the line's BW-RAM offset
    ldy #0                      ; Y = the line's planes
@line:
    .a16
    stx z:DG_SEG
    sep #$20
    .a8
    lda #4
    sta z:US_STM
    tyx
@byte:
    .a8
    jsr @pixel                  ; the left pixel is the low nibble
    sta z:US_SPK
    jsr @pixel
    asl a
    asl a
    asl a
    asl a
    ora z:US_SPK
    phx
    ldx z:DG_SEG
    sta f:ES_B_NW_PIC0_LONG, x
    inx
    stx z:DG_SEG
    plx
    dec z:US_STM
    bne @byte
    rep #$20
    .a16
    lda z:DG_SEG
    clc
    adc #124
    tax
    iny
    iny
    cpy #16
    bcc @line
    inc z:US_TMP2
    lda z:US_TMP2
    cmp #DG_TILES
    bcs :+
    jmp @tile
:   rts
@pixel:                         ; the leftmost pixel of the planes at X, shifted out
    .a8
    .i16
    stz z:US_TMP
    lda f:US_LINE_LONG + 17, x
    asl a
    sta f:US_LINE_LONG + 17, x
    rol z:US_TMP
    lda f:US_LINE_LONG + 16, x
    asl a
    sta f:US_LINE_LONG + 16, x
    rol z:US_TMP
    lda f:US_LINE_LONG + 1, x
    asl a
    sta f:US_LINE_LONG + 1, x
    rol z:US_TMP
    lda f:US_LINE_LONG + 0, x
    asl a
    sta f:US_LINE_LONG + 0, x
    rol z:US_TMP
    lda z:US_TMP
    rts

; --- dg_poison: what the last way left in VRAM goes. A16 I16 -------------------------
dg_poison:
    .a16
    .i16
    stz a:$2116
    lda #$A55A
    ldx #(DG_TILES * 16)
:   sta a:$2118
    dex
    bne :-
    rts

; --- dg_busy: the SA-1 drawing a whole picture into the other buffer. A16 I16 --------
dg_busy:
    .a16
    .i16
    jsr sa1_poll
    bne @rts                    ; still at it
    ldx #28
:   lda f:dg_job, x
    sta a:ES_I_NW_JOB, x
    dex
    dex
    bpl :-
    lda z:DG_ANG
    clc
    adc #37
    and #NW_TURN_MASK
    sta z:DG_ANG
    sta a:ES_I_NW_JOB + JB_WANG
    lda #nw_job_draw
    jsr sa1_call
    ldx #300
:   dex                         ; (past its first sums)
    bne :-
@rts:
    .a16
    rts
dg_job:                         ; JB_*: the docked wheel and its pinion, buffer 1
    .word 1, 0, NW_PIN_SX, NW_PIN_SY, 96, NW_WHEEL_CEN, NW_WTEX_BANK, 30, 1, 0, 0, 0, 0, 0, 20

; --- dg_send: every tile, the way DG_WAY says, in the show's pieces. A16 I16 ----------
dg_send:
    .a16
    .i16
    lda z:DG_WAY
    asl a
    tax
    ldy a:dg_pieces, x
    lda a:dg_banks, x
    sta f:DG_BANK, x
@piece:
    .a16
    lda a:0, y                  ; first row, rows; $FFFF = no more
    bpl :+
    rts
:   sta z:US_SPK
    lda a:2, y
    sta z:DG_SEG
    phy
    lda z:DG_WAY
    asl a
    tax
    lda a:dg_modes, x
    bne @asleep
    jsr dg_busy
    bra @go
@asleep:
    .a16
    pha
    jsr sa1_wait
    pla
    cmp #1
    bne :+
    ldx #3                      ; the window: on the other picture's pinion...
    bra @window
:   lda z:US_SPK                ; ...or on this piece's 8 KiB
    lsr a
    lsr a
    lsr a
    tax
@window:
    .a16
    lda #dg_job_window
    jsr sa1_call
    jsr sa1_wait
@go:
    .a16
    lda z:DG_SEG                ; rows -> bytes
    xba
    asl a
    asl a
    sta z:DG_SEG
    lda z:US_SPK
    xba
    asl a
    sta a:$2116                 ; (512 words a row)
    asl a
    tax                         ; the bitmap's offset
    lda z:DG_WAY
    cmp #5
    beq @plain
.ifdef NW_CORE
    jsr dg_core                 ; (the board's window, played in the emulator)
.endif
    lda z:DG_WAY
    asl a
    tay
    phx
    tyx
    lda f:DG_BANK, x
    plx
    sep #$20
    .a8
    ldy #ES_I_NW_CCBUF_OFS
    jsr dg_open
    jsr dg_dma
    lda #NW_CDMA
    jsr sa1_cc1_close
    bra @next
@plain:
    .a16
    sep #$20
    .a8
    jsr dg_dma
@next:
    .a8
    rep #$20
    .a16
    ply
    iny
    iny
    iny
    iny
    bra @piece
dg_dma:
    .a8
    .i16
    lda #ES_H_NW_BQ_DMAP
    sta a:NW_BQ + 0
    lda #ES_H_NW_BQ_BBAD
    sta a:NW_BQ + 1
    stx a:NW_BQ + 2
    lda #ES_B_NW_PIC0_BANK
    sta a:NW_BQ + 4
.ifdef NW_DIAG_SLIP
    lda z:DG_WAY                ; the checker's own check: way 4 loses its place
    cmp #3                      ; once a piece, before tile 7
    bne :+
    ldy #(7 * 32)
    sty a:NW_BQ + 5
    lda #(1 << ES_H_NW_BQ_CH)
    sta a:$420B
    ldy a:NW_BQ + 2
    dey
    sty a:NW_BQ + 2             ; (32 back: DMA took the address on)
    rep #$20
    .a16
    tya
    sec
    sbc #31
    sta a:NW_BQ + 2
    lda z:DG_SEG
    sec
    sbc #(7 * 32)
    sta a:NW_BQ + 5
    sep #$20
    .a8
    bra :++
:
.endif
    ldy z:DG_SEG
    sty a:NW_BQ + 5
:
    .a8
    lda #(1 << ES_H_NW_BQ_CH)
    sta a:$420B
    rts
; sa1_cc1_open with the address's bank in A
dg_open:
    .a8
    .i16
    pha
    lda #NW_CDMA
    sta a:$2231
    stx a:$2232
    pla
    sta a:$2234
    sty a:$2235
    phx
    ldx #400
:   dex
    beq :+
    lda a:$2300
    and #$20
    beq :-
:   plx
    rts
dg_job_window:                  ; on the SA-1: X = the 8 KiB block at $6000
    .a16
    .i16
    txa
    sep #$20
    .a8
    sta a:$2225
    rep #$20
    .a16
    rts
.ifdef NW_CORE
; the board as its core's source has it: with address bank 0 a conversion keeps only
; the address's low 13 bits. X = the offset, in and out. A16 I16
dg_core:
    .a16
    .i16
    lda z:DG_WAY
    cmp #3
    bcs :+
    txa
    and #$1FFF
    tax
:   rts
.endif
dg_banks:  .word 0, 0, 0, $40, $40, 0
dg_modes:  .word 0, 1, 2, 0, 1, 0        ; 0 the SA-1 drawing, 1 asleep, 2 with its window set
.ifdef NW_CORE
dg_pieces: .word @split, @split, @split, @show, @show, @show ; (the 13 bits wrap inside row 8)
.else
dg_pieces: .word @show, @show, @split, @show, @show, @show
.endif
@show:     .word 0, 1,  1, 5,  6, 5,  11, 1,  12, 1,  $FFFF ; the show's own pieces
@split:    .word 0, 1,  1, 5,  6, 2,  8, 3,  11, 1,  12, 1,  $FFFF

; --- dg_check: VRAM against what must be there. A16 I16 --------------------------------
dg_check:
    .a16
    .i16
    stz a:$2116
    lda a:$2139                 ; (the port reads one behind)
    ldy #0                      ; the tile
    ldx #0                      ; (the plain copy's place)
    lda #1
    sta z:US_RNG
@tile:
    .a16
    stz z:US_SPK                ; wrong words of this tile
    lda #16
    sta z:US_STM
@word:
    .a16
    lda z:DG_WAY
    cmp #5
    beq @plain
    lda a:$2139
    cmp z:US_RNG
    beq :+
.ifdef NW_SAVE
    jsr sv_note
.endif
    inc z:US_SPK
:   lda z:US_RNG
    DG_NEXT
    sta z:US_RNG
    bra @did
@plain:
    .a16
    lda a:$2139
    cmp f:ES_B_NW_PIC0_LONG, x
    beq :+
.ifdef NW_SAVE
    jsr sv_note
.endif
    inc z:US_SPK
:   inx
    inx
@did:
    .a16
    dec z:US_STM
    bne @word
    lda z:US_SPK
    beq @good
    phx
    lda z:DG_WAY
    asl a
    tax
    lda f:DG_BAD, x
    bne :+
    tya
    sta f:DG_1ST, x             ; the first wrong tile of all
    lda #0
:   inc a
    sta f:DG_BAD, x
.ifdef NW_SAVE
    jsr sv_row
.endif
    plx
@good:
    .a16
    iny
    cpy #DG_TILES
    bcc @tile
    rts

; --- the words -------------------------------------------------------------------------
dg_clear:
    .a16
    .i16
    lda #DG_MAP
    sta a:$2116
    ldx #(32 * 32)
:   stz a:$2118
    dex
    bne :-
    rts
; X = lines: a word of map offset, the text, 0; $FFFF ends
dg_page:
    .a16
    .i16
    lda a:0, x
    bpl :+
    rts
:   clc
    adc #DG_MAP
    sta a:$2116
    inx
    inx
    jsr dg_text
    bra dg_page
dg_text:                        ; X = text, moved past its 0
    .a16
    .i16
    lda a:0, x
    inx
    and #$00FF
    beq @rts
    jsr dg_char
    bra dg_text
@rts:
    .a16
    rts
dg_char:
    .a16
    .i16
    phx
    sec
    sbc #32
    tax
    lda f:nw_glyph_bin, x
    and #$00FF
    beq :+
    ora #256
:   sta a:$2118
    plx
    rts
dg_num:                         ; A in decimal, five places, no leading zeros
    .a16
    .i16
    ldy #0
    bra dg_num_from
dg_num3:                        ; ...or three
    .a16
    .i16
    ldy #4
dg_num_from:
    .a16
    .i16
    stz z:US_SPK
@digit:
    .a16
    ldx #0
:   cmp a:dg_tens, y
    bcc :+
    sbc a:dg_tens, y
    inx
    bra :-
:   pha
    txa
    bne @put
    cpy #8
    beq @put
    lda z:US_SPK
    bne @put
    lda #' '
    jsr dg_char
    bra @place
@put:
    .a16
    inc z:US_SPK
    txa
    clc
    adc #'0'
    jsr dg_char
@place:
    .a16
    pla
    iny
    iny
    cpy #10
    bcc @digit
    rts
dg_tens: .word 10000, 1000, 100, 10, 1

dg_result:
    .a16
    .i16
    jsr dg_clear
    ldx #.loword(dg_t_result)
    jsr dg_page
    ; ---- the verdict in words -------------------------------------------------------
    ldx #.loword(dg_t_none)
    lda f:DG_BAD + 5 * 2
    bne :+
    ldx #.loword(dg_t_plain)
:   lda f:DG_BAD + 4 * 2
    bne :+
    ldx #.loword(dg_t_sleep)
:   lda f:DG_BAD + 3 * 2
    bne :+
    ldx #.loword(dg_t_fix)
    lda f:DG_BAD + 0
    bne :+
    ldx #.loword(dg_t_well)
:   jsr dg_page
    ; ---- the six ways ---------------------------------------------------------------
    stz z:DG_WAY
@way:
    .a16
    lda z:DG_WAY
    asl a
    tax
    xba                         ; 64 words: two lines a way
    lsr a
    lsr a
    lsr a
    clc
    adc #(DG_MAP + 10 * 32 + 20)
    sta a:$2116
    lda f:DG_BAD, x
    bne @bad
    ldx #.loword(dg_t_clean)
    jsr dg_text
    bra @way_next
@bad:
    .a16
    phx
    jsr dg_num
    lda #' '
    jsr dg_char
    plx
    lda f:DG_1ST, x
    jsr dg_num3
@way_next:
    .a16
    inc z:DG_WAY
    lda z:DG_WAY
    cmp #6
    bcc @way
    rts

.define DG_AT(r, c) (r) * 32 + (c)
dg_t_run:
    .word DG_AT 11, 6
    .byte "NIGHTWHEEL CHECK", 0
    .word DG_AT 14, 6
    .byte "TESTING. PLEASE WAIT", 0
    .word $FFFF
dg_t_result:
    .word DG_AT 3, 2
    .byte "NIGHTWHEEL CHECK", 0
    .word DG_AT 8, 2
    .byte "WAY               WRONG 1ST", 0
    .word DG_AT 10, 2
    .byte "1 AS IN THE SHOW", 0
    .word DG_AT 12, 2
    .byte "2 CHIP ASLEEP", 0
    .word DG_AT 14, 2
    .byte "3 ASLEEP AND SET", 0
    .word DG_AT 16, 2
    .byte "4 FULL ADDRESS", 0
    .word DG_AT 18, 2
    .byte "5 FULL AND ASLEEP", 0
    .word DG_AT 20, 2
    .byte "6 PLAIN COPY", 0
    .word DG_AT 23, 2
    .byte "OF 3328 TILES EACH WAY", 0
    .word DG_AT 25, 2
    .byte "PLEASE PHOTOGRAPH THIS", 0
    .word $FFFF
dg_t_clean: .byte "CLEAN", 0
dg_t_fix:
    .word DG_AT 5, 2
    .byte "FAULT FOUND. WAY 4 CURES IT", 0
    .word $FFFF
dg_t_well:
    .word DG_AT 5, 2
    .byte "NO FAULT SEEN HERE", 0
    .word $FFFF
dg_t_sleep:
    .word DG_AT 5, 2
    .byte "FAULT FOUND. ONLY SLEEP HELPS", 0
    .word $FFFF
dg_t_plain:
    .word DG_AT 5, 2
    .byte "ONLY THE PLAIN COPY WORKS", 0
    .word $FFFF
dg_t_none:
    .word DG_AT 5, 2
    .byte "NO WAY WORKED", 0
    .word $FFFF
