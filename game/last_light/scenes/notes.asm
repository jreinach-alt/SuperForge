; =============================================================================
; scenes/notes.asm - a text screen: what is missing, or the player's checks
; =============================================================================
; Mode 1, BG3 text over a black backdrop, drawn once at enter (forced blank).
;
;   * AT BOOT WITHOUT A FILM (US_WHY != 0): what to do about it, in plain
;     words. The screen stays.
;   * WHILE SELECT IS HELD: a verdict (NO FAULTS / FAULTS FOUND), then the
;     totals since power-on it was read from. Letting go starts the film
;     from its beginning.
.scope notes
.include "engine_state_notes.inc"   ; GENERATED - this scene's map

TXT_ATTR = (7 << 10) | (1 << 13)    ; BG3 palette 7 (the text_pal claim), priority

; WIDTH-RISK: entry A16/I16, exit A16/I16 - the sep #$20 for the bank byte
; is undone before the macro ends; I width is never touched.
.macro LL_PRINT str, row
    lda #.loword(str)
    sta z:ES_TXT_PTR
    sep #$20
    .a8
    lda #^str
    sta z:ES_TXT_PTR+2
    rep #$20
    .a16
    ldx #(ES_V_TEXT_MAP + (row) * 32 + LL_COL)
    jsr text_puts
.endmacro

; --- enter ------------------------------------------------------------------
; In/out: A16/I16, DB=0, forced blank + NMI masked (scene_mgr enter contract).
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
:   lda f:ll_text_pal, x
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
    lda #$04                        ; TM: BG3 (text)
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
    LL_PRINT s_title, LL_ROW_TITLE
    lda z:US_WHY
    bne :+
    jmp @checks
:   cmp #LL_WHY_NO_CHIP
    bne @nofilm
    LL_PRINT s_chip1, LL_ROW_A
    LL_PRINT s_chip2, LL_ROW_A + 1
    bra @files
@nofilm:
    .a16
    LL_PRINT s_film1, LL_ROW_A
    LL_PRINT s_film2, LL_ROW_A + 1
@files:
    .a16
    LL_PRINT s_files1, LL_ROW_A + 3
    LL_PRINT s_files2, LL_ROW_A + 4
    LL_PRINT s_files3, LL_ROW_A + 5
    lda z:US_WHY
    cmp #LL_WHY_NO_CHIP
    bne :+
    LL_PRINT s_need1, LL_ROW_A + 7
    LL_PRINT s_need2, LL_ROW_A + 8
:   .a16
    rts
@checks:
    .a16
    ; ---- the verdict: any fault total not zero ------------------------------
    ldx #((LL_R_FAULTS - 1) * 2)
    lda #0
:   ora f:US_RPT_LONG, x
    dex
    dex
    bpl :-
    cmp #0
    bne @faults
    LL_PRINT s_clean, LL_ROW_A
    bra @totals
@faults:
    .a16
    LL_PRINT s_faults, LL_ROW_A
@totals:
    .a16
    jsr ln_start
    ldy #(s_shown - strs)
    jsr ln_str
    lda f:US_RPT_LONG + LL_R_FLIPS
    jsr ln_dec
    ldx #(ES_V_TEXT_MAP + (LL_ROW_B + 0) * 32 + LL_COL)
    jsr ln_put
    jsr ln_start
    ldy #(s_starts - strs)
    jsr ln_str
    lda z:US_STARTS
    jsr ln_dec
    ldx #(ES_V_TEXT_MAP + (LL_ROW_B + 1) * 32 + LL_COL)
    jsr ln_put
    jsr ln_start
    ldy #(s_short - strs)
    jsr ln_str
    lda f:US_RPT_LONG + LL_R_FAILS
    jsr ln_dec
    ldx #(ES_V_TEXT_MAP + (LL_ROW_B + 3) * 32 + LL_COL)
    jsr ln_put
    jsr ln_start
    ldy #(s_order - strs)
    jsr ln_str
    lda f:US_RPT_LONG + LL_R_SEQBAD
    jsr ln_dec
    ldx #(ES_V_TEXT_MAP + (LL_ROW_B + 4) * 32 + LL_COL)
    jsr ln_put
    jsr ln_start
    ldy #(s_late - strs)
    jsr ln_str
    lda f:US_RPT_LONG + LL_R_LATEFL
    jsr ln_dec
    ldx #(ES_V_TEXT_MAP + (LL_ROW_B + 5) * 32 + LL_COL)
    jsr ln_put
    jsr ln_start
    ldy #(s_seek - strs)
    jsr ln_str
    lda f:US_RPT_LONG + LL_R_RESYNC
    jsr ln_dec
    ldx #(ES_V_TEXT_MAP + (LL_ROW_B + 6) * 32 + LL_COL)
    jsr ln_put
    jsr ln_start
    ldy #(s_over - strs)
    jsr ln_str
    lda f:US_RPT_LONG + LL_R_LATE
    jsr ln_dec
    ldx #(ES_V_TEXT_MAP + (LL_ROW_B + 7) * 32 + LL_COL)
    jsr ln_put
    LL_PRINT s_let_go, LL_ROW_B + 9
    rts

; --- the line builder: ASCII into US_TXT, then text_puts ----------------------
; ln_start: empty the line. All A16/I16. The cursor is US_CUR (ln_str /
; ln_dec advance it); ln_put terminates the line and prints it at the VRAM
; word address X.
ln_start:
    .a16
    .i16
    lda #0
    sta f:US_TXT_LONG
    sta f:US_TXT_LONG + LL_TXT_SEEN
    sta z:US_CUR
    rts

; ln_str: append the bank-$00 ROM string at Y (0-terminated). Clobbers A, Y.
ln_str:
    .a16
    .i16
    phx
    lda z:US_CUR
    tax
    sep #$20
    .a8
@ch:
    .a8
    lda a:strs, y                   ; DB = 0: strs is in bank $00 (asserted)
    beq @end
    sta f:US_TXT_LONG, x
    inx
    iny
    bra @ch
@end:
    .a8
    rep #$20
    .a16
    txa
    sta z:US_CUR
    plx
    rts

; ln_dec: append A in decimal, no leading zeros (0..65535). Clobbers A, Y.
; By subtraction, a digit a power of ten: no hardware divider to claim.
ln_dec:
    .a16
    .i16
    phx
    sta f:US_TXT_LONG + LL_TXT_NUM  ; what is left of the number
    ldx #0                          ; the power
@digit:
    .a16
    ldy #0                          ; the digit
@sub:
    .a16
    lda f:US_TXT_LONG + LL_TXT_NUM
    cmp f:tens, x
    bcc @got
    sbc f:tens, x                   ; C = 1 from the compare
    sta f:US_TXT_LONG + LL_TXT_NUM
    iny
    bra @sub
@got:
    .a16
    tya
    bne @put
    cpx #(4 * 2)
    beq @put                        ; the last digit always shows
    lda f:US_TXT_LONG + LL_TXT_SEEN
    beq @next                       ; a leading zero
    tya
@put:
    .a16
    phx
    ora #'0'
    pha                             ; WIDTH-RISK: pushed A16 (2 B)
    lda z:US_CUR
    tax
    pla                             ; WIDTH-RISK: pulled A16 (the 2 B pushed)
    sep #$20
    .a8
    sta f:US_TXT_LONG, x
    rep #$20
    .a16
    inx
    stx z:US_CUR
    lda #1
    sta f:US_TXT_LONG + LL_TXT_SEEN
    plx
@next:
    .a16
    inx
    inx
    cpx #(5 * 2)
    bcc @digit
    plx
    rts

; ln_put: terminate the line and print it at VRAM word X. Clobbers A, Y.
ln_put:
    .a16
    .i16
    phx
    lda z:US_CUR
    tax
    sep #$20
    .a8
    lda #0
    sta f:US_TXT_LONG, x
    rep #$20
    .a16
    plx
    lda #.loword(US_TXT_LONG)
    sta z:ES_TXT_PTR
    sep #$20
    .a8
    lda #^US_TXT_LONG
    sta z:ES_TXT_PTR+2
    rep #$20
    .a16
    jmp text_puts

exit:
    .a16
    .i16
    rts

; --- tick: back to the film when SELECT is let go -----------------------------
tick:
    .a16
    .i16
    lda z:US_WHY
    bne @rts                        ; no film: the screen stays
    lda z:ES_INP_CUR
    and #JOY_SELECT
    bne @rts
    sep #$20
    .a8
    SM_SWITCH "NOTES", "FILM"
    rep #$20
    .a16
@rts:
    .a16
    rts

ll_text_pal:                       ; BG3 palette 7: transparent, -, -, white
    .word $0000, $2952, $56B5, $7FFF
tens:       .word 10000, 1000, 100, 10, 1
.assert ^strs = 0, error, "notes: ln_str reads its strings through DB = 0"
strs:
s_title:    .byte "LAST LIGHT", 0
s_chip1:    .byte "THE FILM CANNOT PLAY:", 0
s_chip2:    .byte "NO MSU-1 WAS FOUND.", 0
s_film1:    .byte "THE FILM CANNOT PLAY:", 0
s_film2:    .byte "LAST_LIGHT.MSU IS NOT USABLE.", 0
s_files1:   .byte "PUT LAST_LIGHT.MSU AND", 0
s_files2:   .byte "LAST_LIGHT-1.PCM IN THE SAME", 0
s_files3:   .byte "FOLDER AS LAST_LIGHT.SFC.", 0
s_need1:    .byte "THE CARTRIDGE OR EMULATOR", 0
s_need2:    .byte "MUST SUPPORT MSU-1.", 0
s_clean:    .byte "NO FAULTS", 0
s_faults:   .byte "FAULTS FOUND", 0
s_shown:    .byte "PICTURES SHOWN   ", 0
s_starts:   .byte "FILM STARTED     ", 0
s_short:    .byte "SHORT TRANSFERS  ", 0
s_order:    .byte "OUT OF ORDER     ", 0
s_late:     .byte "LATE PICTURES    ", 0
s_seek:     .byte "RE-SEEKS         ", 0
s_over:     .byte "OVERRUNS         ", 0
s_let_go:   .byte "LET GO OF SELECT FOR THE FILM", 0

.endscope
