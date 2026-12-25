; =============================================================================
; figures.asm - the two live rows: health, key, the Warden's health, weapon, ammunition
; =============================================================================
; With a bar (SFV_COCKPIT = 8) the lower row is the bar and the upper one, the picture's last,
; stays clear; without one both lie over the picture. The tiles say which (tools/iwf_frame.py).
FIG_LOW = 64                        ; the second row
.if ::SFV_COCKPIT
FIG_LAMPS = 9 * 2 + FIG_LOW
.else
FIG_LAMPS = 10 * 2
.endif

; A = a map word at column col of row row
.macro FIG col, row
    sta f:ES_SFV_TEXT_LONG + (row) * 64 + (col) * 2
.endmacro

figures:
    .a16
    .i16
    lda z:ES_SFV_TEXTON             ; the last rows still wait
    bne @out
    lda z:ES_SFV_SHOWN
    cmp z:US_DRAWN
    bne :+
@out:
    .a16
    rts
:   sta z:US_DRAWN
    lda f:TB_CELL_CLEAR             ; the picture's 28 columns clear, the bar as it is drawn
    ldx #(27 * 2)
:   sta f:ES_SFV_TEXT_LONG + 4, x
    dex
    dex
    bpl :-
    ldx #(27 * 2)
:   lda f:TB_CELL_ROW + 4, x
    sta f:ES_SFV_TEXT_LONG + FIG_LOW + 4, x
    dex
    dex
    bpl :-
    lda z:US_MODE
    cmp #MODE_PLAY
    beq @play
    cmp #MODE_PAUSE
    beq @play
    jmp @send
@play:
    .a16
    lda f:TB_CELL_ICON_HEALTH
    FIG 2, 1
    ldy #0
    lda a:US_HP
    cmp #36                         ; red figures when it is time to look for repairs...
    bcs :+
    ldy #40                         ; red figures
:   ldx #(3 * 2)
    jsr three
    lda a:US_KEY
    beq :+
    lda f:TB_CELL_ICON_KEY
    FIG 7, 1
:   lda a:US_GUN
    bne @breaker
    lda f:TB_CELL_ICON_GUN_T
    FIG 22, 1
    lda f:TB_CELL_ICON_GUN_T + 2
    FIG 23, 1
    lda f:TB_CELL_ICON_TACKS
    FIG 25, 1
    lda a:US_TACKS
    bra @ammo
@breaker:
    .a16
    lda f:TB_CELL_ICON_GUN_B
    FIG 22, 1
    lda f:TB_CELL_ICON_GUN_B + 2
    FIG 23, 1
    lda f:TB_CELL_ICON_CHARGES
    FIG 25, 1
    lda a:US_CHARGES
@ammo:
    .a16
    ldy #0
    cmp #13                         ; ...or for ammunition (the breaker's has its own limit)
    bcs :+
    ldx a:US_GUN
    beq @few
    cmp #4
    bcs :+
@few:
    .a16
    ldy #40
:   ldx #(26 * 2)
    jsr three
    ; ---- the Warden's health: twelve lamps over the picture's lower edge ----------------
    lda a:US_ZONE
    beq @send
    lda a:US_A_STATE
    cmp #A_WALK
    bcc @send
    cmp #A_DIE
    bcs @send
    lda a:US_A_HP                   ; x 12 x 65,536 / all of it, / 65,536
    sta a:SFFX_MULA
    lda f:US_OPT_LONG + OPT_SKILL
    asl a
    tax
    lda f:lamp_part, x
    sta a:SFFX_MULB
    lda a:SFFX_MULR + 2
    sta z:US_K
    ldx #0
    ldy #0
:   lda f:TB_CELL_BEAD + 4
    cpy z:US_K
    bcc :+
    beq :+
    lda f:TB_CELL_BEAD
:   sta f:ES_SFV_TEXT_LONG + FIG_LAMPS, x
    inx
    inx
    iny
    cpy #12
    bcc :--
@send:
    .a16
    lda #1
    sta z:ES_SFV_TEXTON
    rts

lamp_part: .word 873, 561, 393      ; 786,432 / 900, 1,400, 2,000 (warden_health)

; A = 0..999 as up to three figures at offset X; Y = 0, or 40 for the red ones
three:
    .a16
    .i16
    sty z:US_T
    ldy #0
:   cmp #100
    bcc :+
    sbc #100
    iny
    bra :-
:   sta z:US_K
    tya
    sta z:US_N                      ; not 0: the next one shows even if it is 0
    beq :+
    jsr figure
:   inx
    inx
    lda z:US_K
    ldy #0
:   cmp #10
    bcc :+
    sbc #10
    iny
    bra :-
:   sta z:US_K
    tya
    ora z:US_N
    beq :+
    tya
    jsr figure
:   inx
    inx
    lda z:US_K
; A = 0..9 at X: two tiles high
figure:
    .a16
    .i16
    asl a
    asl a
    clc
    adc z:US_T
    phx
    tax
    lda f:TB_CELL_DIGIT + 2, x
    tay
    lda f:TB_CELL_DIGIT, x
    plx
    sta f:ES_SFV_TEXT_LONG, x
    tya
    sta f:ES_SFV_TEXT_LONG + FIG_LOW, x
    rts
