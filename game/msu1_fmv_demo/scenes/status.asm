; =============================================================================
; scenes/status.asm — the status screen: the console, the last film's checks
; =============================================================================
; Mode 1, BG3 text over a black backdrop, drawn once at enter (forced blank).
; Two uses:
;
;   * AT BOOT WITHOUT A FILM (US_WHY != 0): what was missing — no chip, or no
;     v2 stream for this region. The screen stays.
;   * BETWEEN FILMS: what the owner reads off a console run (docs/105 §9) —
;
;       CPU REV n  PPU2 REV n      $4210 & $0F, $213F & $0F at boot
;       MODE 30 FPS / 20 FPS       the stream the last film played
;       DMA FAIL nnnn W n DAS nnnn short transfers (the S-CPU-A check), the
;                                  last one's window (1 W1, 2 W2, 3 W3,
;                                  4 palette) and the DAS it left
;       SEQ BAD nnnn               sequence-word mismatches (stale/underrun)
;       FLIPS nnnn RESYNC nnnn     frames put up; re-seeks after a failed check
;       LATE nnnn OVERRUN nnnn     flips off the clock; windows past deadline
;
;     (numbers in hex). A plays the film again at 30 fps, B at 20 fps; after
;     FMD_STATUS_HOLD frames it plays again in the same mode.
.scope status
.include "engine_state_status.inc" ; GENERATED — this scene's map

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
    stz z:US_TIMER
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
    beq @report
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
@report:
    .a16
    ; ---- the console -------------------------------------------------------
    jsr ln_start
    ldy #(s_cpu - strs)
    jsr ln_str
    lda z:US_CPUREV
    jsr ln_hex1
    ldy #(s_ppu - strs)
    jsr ln_str
    lda z:US_PPUREV
    jsr ln_hex1
    ldx #(ES_V_TEXT_MAP + FMD_ROW_REV * 32 + FMD_COL)
    jsr ln_put
    ; ---- the mode ----------------------------------------------------------
    jsr ln_start
    ldy #(s_mode30 - strs)
    lda f:US_RPT_LONG + FMD_R_FLAGS
    and #film::FV2_F_SLOW
    beq :+
    ldy #(s_mode20 - strs)
:   jsr ln_str
    ldx #(ES_V_TEXT_MAP + FMD_ROW_MODE * 32 + FMD_COL)
    jsr ln_put
    ; ---- the short transfers (the S-CPU-A erratum's check) -----------------
    jsr ln_start
    ldy #(s_fail - strs)
    jsr ln_str
    lda f:US_RPT_LONG + FMD_R_FAILS
    jsr ln_hex4
    ldy #(s_win - strs)
    jsr ln_str
    lda f:US_RPT_LONG + FMD_R_FCODE
    jsr ln_hex1
    ldy #(s_das - strs)
    jsr ln_str
    lda f:US_RPT_LONG + FMD_R_FDAS
    jsr ln_hex4
    ldx #(ES_V_TEXT_MAP + FMD_ROW_FAIL * 32 + FMD_COL)
    jsr ln_put
    ; ---- the sequence word (the cart's underrun signal) --------------------
    jsr ln_start
    ldy #(s_seq - strs)
    jsr ln_str
    lda f:US_RPT_LONG + FMD_R_SEQBAD
    jsr ln_hex4
    ldx #(ES_V_TEXT_MAP + FMD_ROW_SEQ * 32 + FMD_COL)
    jsr ln_put
    ; ---- frames and re-seeks -------------------------------------------------
    jsr ln_start
    ldy #(s_flips - strs)
    jsr ln_str
    lda f:US_RPT_LONG + FMD_R_FLIPS
    jsr ln_hex4
    ldy #(s_resync - strs)
    jsr ln_str
    lda f:US_RPT_LONG + FMD_R_RESYNC
    jsr ln_hex4
    ldx #(ES_V_TEXT_MAP + FMD_ROW_WHY * 32 + FMD_COL)
    jsr ln_put
    ; ---- the clock and the deadlines ----------------------------------------
    jsr ln_start
    ldy #(s_late - strs)
    jsr ln_str
    lda f:US_RPT_LONG + FMD_R_LATEFL
    jsr ln_hex4
    ldy #(s_over - strs)
    jsr ln_str
    lda f:US_RPT_LONG + FMD_R_LATE
    jsr ln_hex4
    ldx #(ES_V_TEXT_MAP + FMD_ROW_LATE * 32 + FMD_COL)
    jsr ln_put
    FMD_PRINT s_again, FMD_ROW_HINT
    stz z:US_TIMER                  ; the cursor scratch, back to the timer
    rts

; --- the line builder: ASCII into US_TXT, then text_puts ----------------------
; ln_start: empty the line. Out: Y... ; all A16/I16. The cursor is X during
; a build (ln_str / ln_hex* advance it); ln_put terminates and prints at the
; VRAM word address X.
ln_start:
    .a16
    .i16
    lda #0
    sta f:US_TXT_LONG
    sta z:US_TIMER                  ; scratch: the cursor (enter only)
    rts

; ln_str: append the bank-$00 ROM string at Y (0-terminated). Clobbers A, Y.
ln_str:
    .a16
    .i16
    phx
    lda z:US_TIMER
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
    sta z:US_TIMER
    plx
    rts

; ln_hex4 / ln_hex1: append A as 4 / 1 hex digits. Clobbers A.
ln_hex4:
    .a16
    .i16
    pha                             ; WIDTH-RISK: pushed A16 (2 B)
    xba
    lsr a
    lsr a
    lsr a
    lsr a
    jsr ln_hex1
    lda 1, s
    xba
    jsr ln_hex1
    lda 1, s
    lsr a
    lsr a
    lsr a
    lsr a
    jsr ln_hex1
    pla                             ; WIDTH-RISK: pulled A16 (the 2 B pushed)
    ; fall into ln_hex1 for the last digit
ln_hex1:
    .a16
    .i16
    phx
    and #$000F
    tax
    lda f:hexdig, x
    pha                             ; WIDTH-RISK: pushed A16 (2 B)
    lda z:US_TIMER
    tax
    pla                             ; WIDTH-RISK: pulled A16 (the 2 B pushed)
    sep #$20
    .a8
    sta f:US_TXT_LONG, x
    rep #$20
    .a16
    inx
    txa
    sta z:US_TIMER
    plx
    rts

; ln_put: terminate the line and print it at VRAM word X. Clobbers A, Y.
ln_put:
    .a16
    .i16
    phx
    lda z:US_TIMER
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

; --- tick: A = 30 fps, B = 20 fps, or the same mode after the hold ----------
tick:
    .a16
    .i16
    lda z:US_WHY
    bne @rts                        ; no film: the screen stays
    lda z:ES_INP_PRESS
    and #JOY_A
    beq :+
    stz z:US_SLOW
    bra @go
:   lda z:ES_INP_PRESS
    and #JOY_B
    beq :+
    lda #1
    sta z:US_SLOW
    bra @go
:   lda z:US_TIMER
    inc a
    sta z:US_TIMER
    cmp #FMD_STATUS_HOLD
    bcc @rts
@go:
    .a16
    sep #$20
    .a8
    SM_SWITCH "STATUS", "FILM"
    rep #$20
    .a16
@rts:
    .a16
    rts

fmd_text_pal:                       ; BG3 palette 7: transparent, -, -, white
    .word $0000, $2952, $56B5, $7FFF
hexdig:     .byte "0123456789ABCDEF"
.assert ^strs = 0, error, "status: ln_str reads its strings through DB = 0"
strs:
s_title:    .byte "SUPERFORGE  MSU-1 FMV", 0
s_nochip:   .byte "NO MSU-1 CHIP FOUND", 0
s_nostream: .byte "NO V2 VIDEO STREAM", 0
s_hint:     .byte "RUN WITH THE .MSU + -1.PCM", 0
s_cpu:      .byte "CPU REV ", 0
s_ppu:      .byte "  PPU2 REV ", 0
s_mode30:   .byte "MODE 30 FPS", 0
s_mode20:   .byte "MODE 20 FPS (SLOW)", 0
s_fail:     .byte "DMA FAIL ", 0
s_win:      .byte " W", 0
s_das:      .byte " DAS ", 0
s_seq:      .byte "SEQ BAD ", 0
s_flips:    .byte "FLIPS ", 0
s_resync:   .byte " RESYNC ", 0
s_late:     .byte "LATE ", 0
s_over:     .byte " OVERRUN ", 0
s_again:    .byte "A: 30 FPS   B: 20 FPS", 0

.endscope
