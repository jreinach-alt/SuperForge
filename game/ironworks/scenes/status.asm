; =============================================================================
; scenes/status.asm - the result of a flight, or why there is none
; =============================================================================
; Plain text on BG3; no word of this scene touches the chip. With ES_SFX_WHY set
; (no chip, or a multiplayer adapter) it is the refusal screen and stays.
.scope status
.include "engine_state_status.inc"  ; GENERATED - this scene's map

TXT_ATTR = (7 << 10) | (1 << 13)    ; BG3 palette 7 (the text_pal claim), priority
TXT_COL  = 3

; WIDTH-RISK: A16/I16 in and out; the sep for the bank byte is undone inside
.macro PAGE_PRINT str, row
    lda #.loword(str)
    sta z:ES_TXT_PTR
    sep #$20
    .a8
    lda #^str
    sta z:ES_TXT_PTR+2
    rep #$20
    .a16
    ldx #(ES_V_TEXT_MAP + (row) * 32 + TXT_COL)
    jsr text_puts
.endmacro

; "LABEL nnnnn": the number A behind a label
.macro PAGE_NUMBER str, row
    sta z:US_NUM
    PAGE_PRINT str, row
    ldx #(ES_V_TEXT_MAP + (row) * 32 + TXT_COL + 20)
    jsr number
.endmacro

enter:
    .a16
    .i16
    sep #$20
    .a8
    lda #ES_C_BACKDROP_COLOR
    sta a:$2121
    stz a:$2122
    stz a:$2122
    lda #ES_C_TEXT_PAL
    sta a:$2121
    ldx #0
:   lda f:text_pal, x
    sta a:$2122
    inx
    cpx #8
    bcc :-
    lda #ES_V_TEXT_MAP_SC_BASE
    sta a:$2109
    lda #ES_V_TEXT_CHR_NBA
    sta a:$210C
    stz a:$2111
    stz a:$2111
    lda #<-1
    sta a:$2112
    sta a:$2112
    lda #$09                        ; mode 1, BG3 in front
    sta a:$2105
    lda #$04                        ; BG3 alone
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
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    PAGE_PRINT s_title, 4
    lda z:ES_SFX_WHY
    beq @result
    cmp #SFFX_WHY_ADAPTER
    beq :+
    jmp no_chip
:   PAGE_PRINT s_adapter, 9
    PAGE_PRINT s_adapter2, 11
    PAGE_PRINT s_adapter3, 12
    rts
@result:
    .a16
    jsr verdict                     ; A = its string
    sta z:ES_TXT_PTR
    sep #$20
    .a8
    lda #^s_ok
    sta z:ES_TXT_PTR + 2
    rep #$20
    .a16
    ldx #(ES_V_TEXT_MAP + 8 * 32 + TXT_COL)
    jsr text_puts
    lda f:US_RPT_LONG + HR_SHOWN
    PAGE_NUMBER s_shown, 11
    lda f:US_RPT_LONG + HR_WORST
    jsr sffx_hundredths
    PAGE_NUMBER s_worst, 12
    lda f:US_RPT_LONG + HR_SLOW
    PAGE_NUMBER s_slow, 13
    lda f:US_RPT_LONG + HR_LATE
    PAGE_NUMBER s_late, 14
    lda f:US_RPT_LONG + HR_FAILS
    PAGE_NUMBER s_fails, 15
    lda f:US_RPT_LONG + HR_NMI
    PAGE_NUMBER s_nmi, 17
    lda f:US_RPT_LONG + HR_END
    PAGE_NUMBER s_end, 18
    lda f:US_RPT_LONG + HR_DIFF
    PAGE_NUMBER s_diff, 19
    lda a:$4210                     ; (NMI is masked in enter: nothing to miss)
    and #$000F
    PAGE_NUMBER s_cpu, 20
    PAGE_PRINT s_again, 22
    rts

; a console, or an emulator, without the chip: what is missing, and what to do about it
no_chip:
    .a16
    .i16
    PAGE_PRINT s_nochip, 9
    PAGE_PRINT s_nochip2, 11
    PAGE_PRINT s_nochip3, 12
    PAGE_PRINT s_nochip4, 14
    PAGE_PRINT s_nochip5, 15
    PAGE_PRINT s_nochip6, 16
    PAGE_PRINT s_nochip7, 17
    PAGE_PRINT s_nochip8, 19
    PAGE_PRINT s_nochip9, 20
    rts

; the first thing that was wrong, as a string's address
verdict:
    .a16
    .i16
    ldx #.loword(s_wait)
    lda f:US_RPT_LONG + HR_PROB
    cmp #play::SFV_BAD_WAIT
    beq @x
    ldx #.loword(s_error)
    cmp #play::SFV_BAD_ERROR
    beq @x
    ldx #.loword(s_list)
    cmp #play::SFV_BAD_LIST
    beq @x
    ldx #.loword(s_window)
    lda f:US_RPT_LONG + HR_LATE
    ora f:US_RPT_LONG + HR_FAILS
    bne @x
    ldx #.loword(s_wrong)
    lda f:US_RPT_LONG + HR_DIFF
    beq :+
    cmp #$FFFF
    bne @x
:   ldx #.loword(s_none)
    lda f:US_RPT_LONG + HR_SHOWN
    beq @x
    lsr a                           ; a crowd may hold up a picture now and then: one in 64
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    ldx #.loword(s_ok)
    cmp f:US_RPT_LONG + HR_SLOW
    bcs @x
    ldx #.loword(s_pace)
@x:
    .a16
    txa
    rts

; US_NUM in decimal, five places, at VRAM word X. Only a flight's result prints
; numbers, so the chip is there: its multiplier divides by ten
number:
    .a16
    .i16
    phx
    ldx #5
    sep #$20
    .a8
    lda #0
    sta f:US_TXT_LONG, x
    rep #$20
    .a16
:   dex
    lda z:US_NUM
    lsr a                           ; n / 2 is a positive s16
    sta a:SFFX_MULA
    lda #((51 << 8) + 52)                ; 13,108 = 65,536 / 5, up
    sta a:SFFX_MULB
    lda a:SFFX_MULR + 2
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    asl a
    asl a
    clc
    adc 1, s
    asl a
    eor #$FFFF
    sec
    adc z:US_NUM
    clc
    adc #'0'
    sep #$20
    .a8
    sta f:US_TXT_LONG, x
    rep #$20
    .a16
    pla
    sta z:US_NUM
    cpx #0
    bne :-
    lda #.loword(US_TXT_LONG)
    sta z:ES_TXT_PTR
    sep #$20
    .a8
    lda #^US_TXT_LONG
    sta z:ES_TXT_PTR + 2
    rep #$20
    .a16
    plx
    jmp text_puts

exit:
    .a16
    .i16
    rts

tick:
    .a16
    .i16
    lda z:ES_SFX_WHY
    bne :+                          ; nothing to fly with: the screen stays
    lda z:ES_INP_PRESS
    and #JOY_START
    beq :+
    sep #$20
    .a8
    SM_SWITCH "STATUS", "PLAY"
    rep #$20
    .a16
:   rts

text_pal:
    .word $0000, $2952, $56B5, $7FFF
s_title:    .byte "SUPERFORGE FX  IRONWORKS", 0
s_nochip:   .byte "NO SUPERFORGE FX CHIP", 0
s_nochip2:  .byte "THIS GAME DRAWS WITH A CHIP", 0
s_nochip3:  .byte "OF ITS OWN. TO PLAY IT:", 0
s_nochip4:  .byte "FXPAK PRO: INSTALL THE", 0
s_nochip5:  .byte "SUPERFORGE FX FIRMWARE AND", 0
s_nochip6:  .byte "COPY FPGA_SFFX.BI3 TO THE", 0
s_nochip7:  .byte "CARD'S SD2SNES FOLDER", 0
s_nochip8:  .byte "EMULATOR: THE ONE THAT COMES", 0
s_nochip9:  .byte "WITH THE SUPERFORGE KIT", 0
s_adapter:  .byte "MULTIPLAYER ADAPTER FOUND", 0
s_adapter2: .byte "UNPLUG IT WITH THE POWER", 0
s_adapter3: .byte "OFF, THEN START AGAIN", 0
s_ok:       .byte "PLAYED OK", 0
s_wait:     .byte "PROBLEM: CHIP TOO SLOW", 0
s_error:    .byte "PROBLEM: CHIP ERROR", 0
s_list:     .byte "PROBLEM: LIST TOO LONG", 0
s_window:   .byte "PROBLEM: LATE UPLOAD", 0
s_pace:     .byte "PROBLEM: SLOW PICTURES", 0
s_none:     .byte "PROBLEM: NO PICTURE", 0
s_shown:    .byte "PICTURES", 0
s_worst:    .byte "LONGEST, MS / 100", 0
s_slow:     .byte "SLOW PICTURES", 0
s_late:     .byte "LATE UPLOADS", 0
s_fails:    .byte "SHORT TRANSFERS", 0
s_nmi:      .byte "NMI LINE, BELOW 233", 0
s_end:      .byte "LAST LINE, BELOW 36", 0
s_diff:     .byte "WRONG WORDS", 0
s_cpu:      .byte "CPU VERSION", 0
s_wrong:    .byte "PROBLEM: WRONG PICTURE", 0
s_again:    .byte "START: BACK TO THE TITLE", 0
.endscope
