; =============================================================================
; scenes/status.asm - the result, or why there is no game
; =============================================================================
; Plain text on BG3; no word of this scene touches the chip. With ES_SFX_WHY set
; (no chip, or a multiplayer adapter) it is the refusal screen and stays.
.scope status
.include "engine_state_status.inc"  ; GENERATED - this scene's map

TXT_ATTR = (7 << 10) | (1 << 13)    ; BG3 palette 7 (the text_pal claim), priority
TXT_COL  = 3

; WIDTH-RISK: A16/I16 in and out; the sep for the bank byte is undone inside
.macro ROOM_PRINT str, row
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

enter:
    .a16
    .i16
    stz z:US_UNUSED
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
    ROOM_PRINT s_title, 4
    lda z:ES_SFX_WHY
    bne :+
    jmp result
:   .a16
    cmp #SFFX_WHY_ADAPTER
    beq :+
    jmp no_chip
:   ROOM_PRINT s_adapter, 9
    ROOM_PRINT s_adapter2, 11
    ROOM_PRINT s_adapter3, 12
    rts

; a console, or an emulator, without the chip: what is missing, and what to do about it
no_chip:
    .a16
    .i16
    ROOM_PRINT s_nochip, 9
    ROOM_PRINT s_nochip2, 11
    ROOM_PRINT s_nochip3, 12
    ROOM_PRINT s_nochip4, 14
    ROOM_PRINT s_nochip5, 15
    ROOM_PRINT s_nochip6, 16
    ROOM_PRINT s_nochip7, 17
    ROOM_PRINT s_nochip8, 19
    ROOM_PRINT s_nochip9, 20
    rts

result:
    .a16
    lda f:US_RPT_LONG + RR_PROB
    beq :+
    ROOM_PRINT s_problem, 9
    bra @again
:   lda f:US_RPT_LONG + RR_GEMS
    cmp #ROOM_GEMS
    bcc :+
    ROOM_PRINT s_won, 9
    bra @again
:   ROOM_PRINT s_gaveup, 9
@again:
    .a16
    lda f:US_RPT_LONG + RR_LOST     ; for whoever builds the world: see
    beq :+                          ;   tools/sffx/sweep.py
    ROOM_PRINT s_lost, 14
:   .a16
    ROOM_PRINT s_again, 19
    rts

exit:
    .a16
    .i16
    rts

tick:
    .a16
    .i16
    lda z:ES_SFX_WHY
    bne :+                          ; nothing to play with: the screen stays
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
s_title:    .byte "THE GEM ROOM", 0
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
s_problem:  .byte "PROBLEM: THE CHIP STOPPED", 0
s_won:      .byte "ALL TEN GEMS FOUND", 0
s_gaveup:   .byte "THERE ARE GEMS LEFT", 0
s_lost:     .byte "SOME PICTURES WERE TOO FULL", 0
s_again:    .byte "START: PLAY AGAIN", 0
.endscope
