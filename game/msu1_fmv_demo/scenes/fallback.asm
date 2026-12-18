; =============================================================================
; scenes/fallback.asm — no film: say what was missing
; =============================================================================
; Mode 1, BG3 text over a black backdrop. Entered by MAIN when the chip did
; not answer or the .msu holds no v2 stream for this console's region.
.scope fallback
.include "engine_state_fallback.inc" ; GENERATED — this scene's map

TXT_ATTR = (7 << 10) | (1 << 13)    ; BG3 palette 7 (the text_pal claim), priority

; WIDTH-RISK: entry A16/I16, exit A16/I16 — the sep #$20 for the bank byte
; is undone before the macro ends; I width is never touched.
.macro FMD_PRINT str, row
    lda #.loword(str)
    sta z:ES_TXT_PTR
    sep #$20
    .a8
    lda #^str
    sta z:ES_TXT_PTR+2
    rep #$20
    .a16
    ldx #(ES_V_TEXT_MAP + (row) * 32 + FMD_COL)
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
:   lda f:fmd_text_pal, x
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
    FMD_PRINT s_title, FMD_ROW_TITLE
    lda z:US_WHY
    cmp #FMD_WHY_NO_CHIP
    bne @nostream
    FMD_PRINT s_nochip, FMD_ROW_WHY
    bra @hint
@nostream:
    .a16
    FMD_PRINT s_nostream, FMD_ROW_WHY
@hint:
    .a16
    FMD_PRINT s_hint, FMD_ROW_HINT
    rts

exit:
    .a16
    .i16
    rts

tick:
    .a16
    .i16
    rts

fmd_text_pal:                       ; BG3 palette 7: transparent, -, -, white
    .word $0000, $2952, $56B5, $7FFF
s_title:    .byte "SUPERFORGE  MSU-1 FMV", 0
s_nochip:   .byte "NO MSU-1 CHIP FOUND", 0
s_nostream: .byte "NO V2 VIDEO STREAM", 0
s_hint:     .byte "RUN WITH THE .MSU + -1.PCM", 0

.endscope
