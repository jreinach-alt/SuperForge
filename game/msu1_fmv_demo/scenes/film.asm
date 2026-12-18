; =============================================================================
; scenes/film.asm — the film: msu1_fmv2 in its letterbox, with the soundtrack
; =============================================================================
; The whole display is the feature's (mode 3, BG1, all of CGRAM). The scene
; adds the play loop around it:
;
;   * START on the FMD_SETTLE'th tick — at boot, the auto-joypad read has
;     then seen the pad, so B held at power-on picks the slow stream — then
;     ARM the band IRQ (irq.asm's sequence: timer, then NMITIMEN; MAIN's cli
;     ran at boot). Arming is post-switch scene code, never enter: a switch
;     restores NMITIMEN to NMI + joypad AFTER enter (irq.asm's header).
;   * A restarts at once — at the next frame boundary of the stream, so a
;     restart never leaves the shown buffer half-overwritten.
;   * The end card holds until the soundtrack has run out, then FMD_HOLD
;     frames more, then the scene fades to the status screen (Start goes
;     there at once). EXIT copies
;     the feature's checks into the game's report and disarms the band IRQ.
.scope film
.include "engine_state_film.inc"    ; GENERATED — this scene's map
.include "blank_bands.asm"          ; the letterbox gate (scene-scoped claims)
.include "msu1_fmv2.asm"            ; the stream (scene-scoped claims)

; --- enter ------------------------------------------------------------------
; In/out: A16/I16, DB=0, forced blank + NMI masked (scene_mgr enter contract).
enter:
    .a16
    .i16
    stz z:US_HOLD
    stz z:US_AGAIN
    stz z:US_LIVE
    jmp mfv2_arm

; --- exit: the report, then the IRQ disarmed ----------------------------------
; In/out: A16/I16, DB=0, forced blank + NMI masked (scene_mgr's switch).
exit:
    .a16
    .i16
    lda z:ES_FV2_FLAGS
    sta f:US_RPT_LONG + FMD_R_FLAGS
    lda f:ES_FV2_DIAG_LONG + FV2_D_FAILS
    sta f:US_RPT_LONG + FMD_R_FAILS
    lda f:ES_FV2_DIAG_LONG + FV2_D_FCODE
    sta f:US_RPT_LONG + FMD_R_FCODE
    lda f:ES_FV2_DIAG_LONG + FV2_D_FDAS
    sta f:US_RPT_LONG + FMD_R_FDAS
    lda f:ES_FV2_DIAG_LONG + FV2_D_FFRAME
    sta f:US_RPT_LONG + FMD_R_FFRAME
    lda f:ES_FV2_DIAG_LONG + FV2_D_SEQBAD
    sta f:US_RPT_LONG + FMD_R_SEQBAD
    lda f:ES_FV2_DIAG_LONG + FV2_D_LATEFL
    sta f:US_RPT_LONG + FMD_R_LATEFL
    lda f:ES_FV2_DIAG_LONG + FV2_D_RESYNC
    sta f:US_RPT_LONG + FMD_R_RESYNC
    lda f:ES_FV2_DIAG_LONG + FV2_D_LATE
    sta f:US_RPT_LONG + FMD_R_LATE
    lda f:ES_FV2_DIAG_LONG + FV2_D_FLIPS
    sta f:US_RPT_LONG + FMD_R_FLIPS
    inc z:US_PLAYS
    jmp mfv2_disarm

; --- start: cue the soundtrack, then start the stream from its first frame ----
; In/out: A16/I16, DB=0, main thread. The cue blocks on AUDIO BUSY (bounded);
; without the track the film plays silent.
start:
    .a16
    .i16
    stz z:US_HOLD
    stz z:US_AGAIN
    jsr mfv2_stop               ; no window or re-seek while the chip is cued
    lda #FMD_TRACK
    jsr msu1_cue                ; C = 0: loaded, stopped, ready for msu1_go
    lda #0
    rol a
    eor #MFV2_PLAY_AUDIO        ; AUDIO when the cue succeeded
    ldx z:US_SLOW
    beq :+
    ora #MFV2_PLAY_SLOW
:   jsr mfv2_play
    rts

; --- tick -------------------------------------------------------------------
; In/out: A16/I16, DB=0.
tick:
    .a16
    .i16
    lda z:US_LIVE
    cmp #FMD_LIVE
    beq @running
    inc a
    sta z:US_LIVE
    cmp #FMD_SETTLE
    bcc @rts
    ; ---- the first start: at boot, B held picks the slow stream ------------
    lda z:US_PLAYS
    bne @go
    lda z:ES_INP_CUR
    and #JOY_B
    beq @go
    lda #1
    sta z:US_SLOW
@go:
    .a16
    jsr start
    ; ---- the ARM SEQUENCE (irq.asm's contract): timer -> enable ------------
    lda #FV2_V_BOTTOM
    jsr irq_arm_v
    sep #$20
    .a8
    lda #((1 << 7) | (1 << 5) | 1)  ; NMITIMEN: NMI + V-IRQ + auto-joypad
    sta a:$4200
    rep #$20
    .a16
    lda #FMD_LIVE
    sta z:US_LIVE
    rts
@running:
    .a16
    lda z:ES_INP_PRESS
    and #JOY_START              ; the status screen now (the checks so far)
    bne @to_status
    lda z:ES_INP_PRESS
    and #JOY_A
    beq :+
    sta z:US_AGAIN              ; a replay is requested...
:   lda z:US_AGAIN
    beq @no_a
    jsr mfv2_at_boundary        ; ...and taken mid-stream only at a frame
    beq @restart                ;   boundary
@no_a:
    .a16
    lda z:ES_FV2_STATE
    cmp #FV2_ST_DONE
    bne @rts
    jsr msu1_playing            ; the end card holds while the music runs
    bne @rts
    lda z:US_HOLD
    inc a
    sta z:US_HOLD
    cmp #FMD_HOLD
    bcc @rts
@to_status:
    .a16
    sep #$20
    .a8
    SM_SWITCH "FILM", "STATUS"  ; the report screen (exit copies the checks)
    rep #$20
    .a16
    rts
@restart:
    .a16
    jmp start
@rts:
    .a16
    rts

.endscope
