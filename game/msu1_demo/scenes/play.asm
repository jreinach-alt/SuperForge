; =============================================================================
; scenes/play.asm — the MSU-1 demo's one scene
; =============================================================================
; BG1 = the video (msu1_fmv), BG3 = the status text (bg_text), backdrop black.
; A fades the music out (or back in); X toggles half volume. The audio source
; was decided at boot (main.asm) and is only REPORTED here.
.scope play
.include "engine_state_play.inc"    ; GENERATED — this scene's map
.include "msu1_fmv.asm"             ; the video stream (scene-scoped claims)

TXT_ATTR = (7 << 10) | (1 << 13)    ; BG3 palette 7 (the text_pal claim), priority

; --- print: ES_TXT_PTR <- string, then text_puts at (row, col) --------------
; WIDTH-RISK: entry A16/I16, exit A16/I16 — the sep #$20 for the bank byte
; is undone before the macro ends; I width is never touched.
.macro MSD_PRINT str, row
    lda #.loword(str)
    sta z:ES_TXT_PTR
    sep #$20
    .a8
    lda #^str
    sta z:ES_TXT_PTR+2
    rep #$20
    .a16
    ldx #(ES_V_TEXT_MAP + (row) * 32 + MSD_COL)
    jsr text_puts
.endmacro

; --- enter ------------------------------------------------------------------
; In/out: A16/I16, DB=0, forced blank + NMI masked (scene_mgr enter contract).
enter:
    .a16
    .i16
    stz z:US_HALF
    stz z:US_FAIL_SHOWN
    ; ---- CGRAM: backdrop black + the text palette --------------------------
    sep #$20
    .a8
    lda #ES_C_BACKDROP_COLOR
    sta a:$2121
    stz a:$2122
    stz a:$2122
    lda #ES_C_TEXT_PAL
    sta a:$2121
    ldx #0
:   lda f:msd_text_pal, x
    sta a:$2122
    inx
    cpx #8
    bcc :-
    ; ---- BG3 + the mode ------------------------------------------------------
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
    lda #$05                        ; TM: BG1 (video) + BG3 (text)
    sta a:$212C
    rep #$20
    .a16
    ; ---- font + text ---------------------------------------------------------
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
    MSD_PRINT s_title, MSD_ROW_TITLE
    lda z:US_AUDIO_SRC
    cmp #MSD_SRC_NO_CHIP
    beq @a_nochip
    cmp #MSD_SRC_NO_TRACK
    beq @a_notrack
    MSD_PRINT s_a_msu, MSD_ROW_AUDIO
    bra @a_done
@a_nochip:
    .a16
    MSD_PRINT s_a_nochip, MSD_ROW_AUDIO
    bra @a_done
@a_notrack:
    .a16
    MSD_PRINT s_a_notrack, MSD_ROW_AUDIO
@a_done:
    .a16
    ; ---- the video: header check + frame 0 under this blank -----------------
    jsr mfv_arm
    lda z:ES_MFV_ON
    beq @v_none
    MSD_PRINT s_v_on, MSD_ROW_VIDEO
    bra @v_done
@v_none:
    .a16
    MSD_PRINT s_v_none, MSD_ROW_VIDEO
@v_done:
    .a16
    MSD_PRINT s_keys, MSD_ROW_KEYS
    rts

; --- exit: one scene, never left -----------------------------------------------
exit:
    .a16
    .i16
    rts

; --- tick -------------------------------------------------------------------
; In/out: A16/I16, DB=0. EDGE-triggered (ES_INP_PRESS): one action per press.
tick:
    .a16
    .i16
    lda z:ES_INP_PRESS
    and #JOY_A
    beq @no_a
    ; A: fade to silence, or (from silence or mid-fade down) back up
    lda z:ES_MSU_VTGT
    beq @up
    lda #0
    bra @fade
@up:
    .a16
    lda #MSU1_VOL_FULL
    ldx z:US_HALF
    beq @fade
    lda #MSD_VOL_HALF
@fade:
    .a16
    ldx #MSD_FADE_STEP
    jsr msu1_fade
@no_a:
    .a16
    lda z:ES_INP_PRESS
    and #JOY_X
    beq @no_x
    lda z:US_HALF
    eor #1
    sta z:US_HALF
    beq @full
    lda #MSD_VOL_HALF
    jsr msu1_volume
    bra @no_x
@full:
    .a16
    lda #MSU1_VOL_FULL
    jsr msu1_volume
@no_x:
    .a16
    jmp msu1_tick

; --- status_nmi: a stream failure onto the status line, in VBlank ----------------
; In/out: A8/I16, DB=0 (sm_nmi_hook's contract). Clobbers A/X/Y and the text
; pointer ES_TXT_PTR — main-thread text runs only in enter, under the NMI mask.
; Prints ONCE per new ES_MSU_FAIL code (msu1: sticky, 0 = none). VBlank has
; room: the code is set in a VBlank whose stream poll answered busy, so the
; video moved no bytes in it. One console run then says why a video froze.
; WIDTH-RISK: entry A8 (hook contract); A16 around text_puts, which needs it;
; exits A8. I width untouched.
status_nmi:
    .a8
    .i16
    lda z:ES_MSU_FAIL
    cmp z:US_FAIL_SHOWN
    bne :+
    rts
:   sta z:US_FAIL_SHOWN
    rep #$20
    .a16
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    MSD_PRINT s_v_seekfail, MSD_ROW_VIDEO   ; MSU1_FAIL_SEEK: the one code
    sep #$20
    .a8
    rts

; --- data ---------------------------------------------------------------------
msd_text_pal:                       ; BG3 palette 7: transparent, -, -, white
    .word $0000, $2952, $56B5, $7FFF
s_title:     .byte "SUPERFORGE  MSU-1", 0
s_a_msu:     .byte "AUDIO  MSU-1 TRACK 1, LOOPING", 0
s_a_nochip:  .byte "AUDIO  NO MSU-1: SPC SONG", 0
s_a_notrack: .byte "AUDIO  NO TRACK 1: SPC SONG", 0
s_v_on:      .byte "VIDEO  MSU-1 STREAM, 20 FPS", 0
s_v_none:    .byte "VIDEO  NO STREAM", 0
s_v_seekfail: .byte "VIDEO  E1 LOOP SEEK TIMEOUT ", 0   ; covers s_v_on
s_keys:      .byte "A FADE OUT/IN   X HALF VOLUME", 0

.endscope
