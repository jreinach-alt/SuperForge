; =============================================================================
; card - why there is no film: the chip is silent, or stopped, or a multitap is there
; =============================================================================
; Words on black, Mode 1, BG1 in the floor's VRAM. With the multitap there is nothing to do but
; unplug it (THE POWER RULE, game.toml); otherwise Start tries again.
.scope card

MAP_A    = ES_V_M7 + (1 << 13)
BIG      = 96                       ; the first tile of the 16 x 16 letters
INK      = (1 << 13) | (AG_INK_PAL << 10)       ; in front, two of the floor's palettes
INK_BIG  = (1 << 13) | ((AG_INK_PAL + 1) << 10)
SC_A     = MAP_A >> 8
R_BIG    = 13                       ; rows of the sentence
R_SMALL  = 20
.assert (MAP_A & $3FF) = 0 && ES_V_M7 = 0, error, "card: a tilemap starts on a whole KW, the letters at 0"

; a string into the line being built
.macro SAY str
    ldy #.loword(str)
    jsr put
.endmacro

; CONTRACT raise
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the case x 2: 0 the chip is silent, 2 a multitap
;   out:      US_CARD set, the text in VRAM, the screen fading in from black
;   clobbers: A, X, Y, N, Z, C
;   assumes:  the tick or the scene's enter, no picture on its way (or a chip that
;             never answers)
;   tail:     rts
raise:
    .a16
    .i16
    inc a
    sta f:US_CARD
    sep #$20
    .a8
    stz a:$4200                     ; no NMI, no V-timer until all of it is up
    jsr sm_blank_force
    stz a:$420C                     ; nor the sky's tables, which would write TM again
    stz z:FS_STATE
    stz z:ES_FADE_CTL
    stz z:ES_SM_NMI + 1
    lda #SC_A
    ldy #(FW_CHARS << 4)            ; BG1's tiles are the letters: at ES_V_M7, and that is 0
    jsr fw_bg1
    stz a:$210D                     ; BG1 where it lies
    stz a:$210D
    lda #.lobyte(-1)
    sta a:$210E
    sta a:$210E
    ; ---- no sprites, but the moon if it was up: the list keeps only palette 5 --------
    stz a:$2102
    stz a:$2103
    ldx #128
:   stz a:$2104
    lda #FI_HIDE
    sta a:$2104
    stz a:$2104
    stz a:$2104
    dex
    bne :-
    rep #$20
    .a16
    ; ---- letters, empty maps, ink ---------------------------------------------------
    sep #$20
    .a8
    lda #$80
    sta a:$2115
    lda #ES_D_FW_UP_DMAP
    sta a:FW_DREG + 0
    lda #ES_D_FW_UP_BBAD
    sta a:FW_DREG + 1
    rep #$20
    .a16
    FW_VRAM ES_V_M7, ag_font, ES_R_AG_FONT_SIZE
    lda #MAP_A
    sta a:$2116
    ldx #(1 << 10)
:   stz a:$2118
    dex
    bne :-
    sep #$20
    .a8
    lda #(AG_INK_PAL * 16)
    sta a:$2121
    ldx #0
:   lda a:ag_ink, x
    sta a:$2122
    inx
    cpx #64
    bne :-
    stz z:ES_SM_NMI + 2             ; nothing was ever drawn: words on black
    lda #1
    sta a:$2105
    sta a:$212C
    stz a:$2121
    stz a:$2122
    stz a:$2122
    jsr fs_no_math
    rep #$20
    .a16
    lda f:US_CARD
    dec a
    tax
    jsr (cases, x)
    sep #$20
    .a8
    jsr fade_start_in
    lda a:$4210                     ; (an NMI that waited is let go)
    lda #$81
    sta a:$4200
    rep #$20
    .a16
    rts

cases:  .word silent, multitap
.ifdef AG_CONSOLE
        .word check_page
.endif

; CONTRACT tick
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      Start: everything again
;   clobbers: A, N, Z
;   assumes:  raise has run
;   tail:     rts, or FROM_THE_TOP
tick:
    .a16
    .i16
    lda z:ES_INP_PRESS
    bit #JOY_START
    beq :+
    jmp FROM_THE_TOP
:   rts

; ---- the sentences ------------------------------------------------------------------
silent:
    .a16
    .i16
.ifdef AG_CONSOLE
    lda f:check_lost
    inc a
    sta f:check_lost
.endif
.ifdef AG_USB
    lda #2
    jsr save_block
.endif
    jsr new_line
    SAY s_noanswer
    ldx #R_BIG
    jsr big
    jsr new_line
    lda z:FS_SHOWN
    beq :+
    SAY s_stopped
    ldx #R_SMALL
    jmp small
:   SAY s_chip1
    ldx #R_SMALL
    jsr small
    jsr new_line
    SAY s_chip2
    ldx #(R_SMALL + 1)
    jmp small

multitap:
    .a16
    .i16
.ifdef AG_USB
    lda #4
    jsr save_block
.endif
    jsr new_line
    SAY s_multi
    ldx #R_BIG
    jsr big
    jsr new_line
    SAY s_unplug1
    ldx #R_SMALL
    jsr small
    jsr new_line
    SAY s_unplug2
    ldx #(R_SMALL + 1)
    jmp small

s_noanswer: .byte "No answer", 0
s_chip1:    .byte "The SuperFX chip in the", 0
s_chip2:    .byte "cartridge did not reply.", 0
s_stopped:  .byte "The SuperFX chip stopped.", 0
s_multi:    .byte "Multitap", 0
s_unplug1:  .byte "Please unplug the multitap,", 0
s_unplug2:  .byte "then switch off and on again.", 0

; ---- a line of text: built in US_LINE, then printed ----------------------------------------
new_line:
    .a16
    .i16
    lda #0
    sta f:US_LEN
    rts

; Y = a string, 0 ends it. Clobbers A X Y.
put:
    .a16
    .i16
    lda f:US_LEN
    tax
@c:
    .a16
    lda a:0, y
    and #$00FF
    beq @end
    jsr one
    iny
    bra @c
@end:
    .a16
    txa
    sta f:US_LEN
    rts
one:
    .a16
    .i16
    cpx #32
    bcs :+
    sep #$20
    .a8
    sta f:US_LINE, x
    rep #$20
    .a16
    inx
:   rts

; X = a row: the line in the middle of it, 8 x 8. Clobbers A X Y.
small:
    .a16
    .i16
    lda #32
    sec
    sbc f:US_LEN
    lsr a
    jsr at_row
letters:
    .a16
    .i16
    ldx #0
:   lda f:US_LINE, x
    and #$00FF
    sec
    sbc #' '
    ora #INK
    sta a:$2118
    inx
    txa
    cmp f:US_LEN
    bcc :-
    rts

; X = a row: the line in the middle of it and the next, 16 x 16. Clobbers A X Y.
big:
    .a16
    .i16
    phx
    ldy #0
    jsr @half
    plx
    inx
    ldy #2
@half:
    .a16
    lda #16
    sec
    sbc f:US_LEN
    jsr at_row
    tya
    sta f:US_HALF
    ldx #0
@c:
    .a16
    lda f:US_LINE, x
    and #$00FF
    sec
    sbc #' '
    asl a
    asl a
    adc #(BIG | INK_BIG)
    adc f:US_HALF
    sta a:$2118
    inc a
    sta a:$2118
    inx
    txa
    cmp f:US_LEN
    bcc @c
    rts

; VMADD = MAP_A + row X, column A
at_row:
    .a16
    .i16
    pha
    txa
    asl a
    asl a
    asl a
    asl a
    asl a
    clc
    adc 1, s
    adc #MAP_A
    sta a:$2116
    pla
    rts
.endscope
