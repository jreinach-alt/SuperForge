; =============================================================================
; result.asm — the screen the test ends on: the verdict, the counters under it
; =============================================================================
; A plain text scene (BG3, mode 1), painted once at enter. Green behind the
; text for PLAYED OK, red for PROBLEM. The numbers are decimal.
.scope result
.include "engine_state_result.inc"  ; GENERATED — this scene's map

GMR_COL = 2
TXT_ATTR = (7 << 10) | (1 << 13)    ; BG3 palette 7 (text_pal), priority

; one number: the value in A, at (row, col of the text)
; WIDTH-RISK: entry A16/I16, exit A16/I16; no width change inside
.macro GMR_NUM row, col
    ldx #(ES_V_TEXT_MAP + (row) * 32 + GMR_COL + (col))
    jsr number
.endmacro

enter:
    .a16
    .i16
    lda z:US_GMP_PROB
    bne :+
    inc z:US_GMP_PROB               ; nothing went wrong: GMP_P_OK
:   .a16
    ; ---- colours + BG3 + the mode ----------------------------------------------
    sep #$20
    .a8
    lda #ES_C_BACKDROP_COLOR
    sta a:$2121
    ldx #0                          ; dark green
    lda z:US_GMP_PROB
    cmp #GMP_P_OK
    beq :+
    ldx #2                          ; dark red
:   lda f:back_tab, x
    sta a:$2122
    lda f:back_tab + 1, x
    sta a:$2122
    lda #ES_C_TEXT_PAL
    sta a:$2121
    ldx #0
:   lda f:text_colours, x
    sta a:$2122
    inx
    cpx #8
    bcc :-
    lda #ES_V_TEXT_MAP_SC_BASE
    sta a:$2109                     ; BG3SC
    lda #ES_V_TEXT_CHR_NBA
    sta a:$210C                     ; BG34NBA
    stz a:$2111                     ; BG3HOFS
    stz a:$2111
    lda #<-1
    sta a:$2112                     ; BG3VOFS = -1: row r = lines 8r..8r+7
    sta a:$2112
    lda #$09                        ; BGMODE 1, BG3 priority high
    sta a:$2105
    lda #$04                        ; TM: BG3 only
    sta a:$212C
    rep #$20
    .a16
    ldx #ES_V_TEXT_CHR
    ldy #.loword(font_bin)
    lda #^font_bin
    jsr text_upload_font
    lda #TXT_ATTR
    ldx #ES_V_TEXT_MAP
    ldy #ES_V_TEXT_MAP_WORDS
    jsr text_clear_map
    ; ---- the text ---------------------------------------------------------------
    stz z:US_ROW
@line:
    .a16
    ldx z:US_ROW
    lda f:lines + 2, x
    tay
    lda f:lines, x
    tax
    jsr puts
    lda z:US_ROW
    clc
    adc #4
    sta z:US_ROW
    cmp #(lines_end - lines)
    bcc @line
    ; ---- the verdict: gmp_lines' own words -----------------------------------------
    lda z:US_GMP_PROB
    asl a
    tax
    lda f:gmp_lines, x
    tay
    ldx #(ES_V_TEXT_MAP + 6 * 32 + GMR_COL)
    lda #GMP_LINE_CH
    jsr putn
    ldy #.loword(s_yes)
    lda z:ES_MSU_ON
    bne :+
    ldy #.loword(s_no)
:   .a16
    ldx #(ES_V_TEXT_MAP + 9 * 32 + GMR_COL + 18)
    jsr puts
    ldy #.loword(s_yes)
    lda z:US_GMP_MSU
    bne :+
    ldy #.loword(s_no)
:   .a16
    ldx #(ES_V_TEXT_MAP + 10 * 32 + GMR_COL + 18)
    jsr puts
    ; ---- the counters ---------------------------------------------------------------
    lda z:US_GMP_LOST
    GMR_NUM 13, 7
    lda z:US_GMP_LATE
    GMR_NUM 13, 18
    lda z:US_GMP_LOADS
    GMR_NUM 15, 17
    lda z:US_GMP_BAD
    GMR_NUM 16, 12
    lda f:US_GMP_REP_LONG + GMP_R_FPS
    GMR_NUM 12, 15
    lda f:US_GMP_REP_LONG + GMP_R_FLIPS
    GMR_NUM 18, 20
    lda f:US_GMP_REP_LONG + GMP_R_FAILS
    GMR_NUM 19, 8
    lda f:US_GMP_REP_LONG + GMP_R_SEQBAD
    GMR_NUM 19, 20
    lda f:US_GMP_REP_LONG + GMP_R_LATE
    GMR_NUM 20, 8
    lda f:US_GMP_REP_LONG + GMP_R_RESYNC
    GMR_NUM 20, 20
    lda f:US_GMP_REP_LONG + GMP_R_ERR
    GMR_NUM 22, 24
    lda f:US_GMP_REP_LONG + GMP_R_REV
    and #15
    GMR_NUM 22, 4
    lda f:US_GMP_REP_LONG + GMP_R_REV
    xba
    and #15
    GMR_NUM 22, 14
    ; ---- the tones again: the track change back from the film's ------------------
    lda z:US_GMP_MSU
    beq :+
    lda #MSU1_VOL_FULL
    jsr msu1_volume
    lda #GMP_TRACK
    ldx #MSU1_CTL_LOOP
    jsr msu1_play
:   .a16
    rts

exit:
tick:
    .a16
    .i16
    rts

; a 0-terminated string at Y (this bank) -> VRAM word X. Forced blank.
puts:
    .a16
    .i16
    jsr ptr
    jmp text_puts

ptr:
    .a16
    .i16
    sty z:ES_TXT_PTR
    sep #$20
    .a8
    lda #^gmp_lines
    sta z:ES_TXT_PTR + 2
    rep #$20
    .a16
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    rts

; A characters at Y (this bank; not terminated) -> VRAM word X. Forced blank.
putn:
    .a16
    .i16
    pha
    jsr ptr
    sep #$20
    .a8
    lda #$80
    sta a:$2115                     ; VMAIN: word step after the high byte
    rep #$20
    .a16
    stx a:$2116
    ldy #0
@ch:
    .a16
    lda [<ES_TXT_PTR], y
    and #127
    sec
    sbc #' '
    ora z:ES_TXT_TMP
    sta a:$2118
    iny
    tya
    cmp 1, s
    bcc @ch
    pla
    rts

; A (binary) as four decimal digits at VRAM word X. Forced blank.
number:
    .a16
    .i16
    phx
    tax
    lda #0
    cpx #0
    beq @done
    sed
:   clc
    adc #1
    dex
    bne :-
    cld
@done:
    .a16
    plx
    pha
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    pla
    jmp text_put_hex4

back_tab:     .word $0140, $000C        ; green, red (BGR555, dark)
text_colours: .word $0000, $2952, $56B5, $7FFF
lines:
    .word ES_V_TEXT_MAP + 3 * 32 + GMR_COL, .loword(t0)
    .word ES_V_TEXT_MAP + 9 * 32 + GMR_COL, .loword(t1)
    .word ES_V_TEXT_MAP + 10 * 32 + GMR_COL, .loword(t2)
    .word ES_V_TEXT_MAP + 12 * 32 + GMR_COL, .loword(t3)
    .word ES_V_TEXT_MAP + 13 * 32 + GMR_COL, .loword(t4)
    .word ES_V_TEXT_MAP + 15 * 32 + GMR_COL, .loword(t5)
    .word ES_V_TEXT_MAP + 16 * 32 + GMR_COL, .loword(t6)
    .word ES_V_TEXT_MAP + 18 * 32 + GMR_COL, .loword(t7)
    .word ES_V_TEXT_MAP + 19 * 32 + GMR_COL, .loword(t8)
    .word ES_V_TEXT_MAP + 20 * 32 + GMR_COL, .loword(t9)
    .word ES_V_TEXT_MAP + 22 * 32 + GMR_COL, .loword(t10)
    .word ES_V_TEXT_MAP + 25 * 32 + GMR_COL, .loword(t11)
lines_end:
t0: .byte "SUPERFX + MSU-1 GATE", 0
t1: .byte "1 MSU-1 CHIP", 0
t2: .byte "2 TONES, TRACK 1", 0
t3: .byte "3 SOLIDS   FPS 0000", 0
t4: .byte "  LOST 0000  LATE 0000", 0
t5: .byte "4 64 KB    LOADS 0000", 0
t6: .byte "  BAD WORDS 0000", 0
t7: .byte "5 FILM     PICTURES 0000", 0
t8: .byte "  SHORT 0000  ORDER 0000", 0
t9: .byte "  LATE  0000  SEEKS 0000", 0
t10: .byte "CPU 0000  PPU 0000  GSU 0000", 0
t11: .byte "THE TEST IS OVER", 0
s_yes: .byte "OK", 0
s_no:  .byte "MISSING", 0
.endscope
