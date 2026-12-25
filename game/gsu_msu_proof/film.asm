; =============================================================================
; film.asm — 5 s of 8bpp video on the SuperFX cart (msu1_fmv2, docs/105)
; =============================================================================
; The GSU is stopped (gobj_disarm, the solids' scene's exit). The video's three
; windows a frame stream the MSU-1's data port by GP-DMA on channel 0; its
; letterbox gate is HDMA on channel 3; the soundtrack is track 2, started on
; the first picture. The feature's own checks are copied out at exit.
.scope film
.include "engine_state_film.inc"    ; GENERATED — this scene's map
.include "blank_bands.asm"          ; the letterbox gate (scene-scoped claims)
.include "msu1_fmv2.asm"            ; the stream (scene-scoped claims)

enter:
    .a16
    .i16
    stz z:US_LIVE
    stz z:US_HOLD
    stz z:US_HEARD
    jsr msu1_stop
    lda #MSU1_VOL_FULL              ; the tones were faded out
    jsr msu1_volume
    jmp mfv2_arm

exit:
    .a16
    .i16
    jsr msu1_stop
    lda f:ES_FV2_DIAG_LONG + FV2_D_FLIPS
    sta f:US_GMP_REP_LONG + GMP_R_FLIPS
    lda f:ES_FV2_DIAG_LONG + FV2_D_FAILS
    sta f:US_GMP_REP_LONG + GMP_R_FAILS
    lda f:ES_FV2_DIAG_LONG + FV2_D_SEQBAD
    sta f:US_GMP_REP_LONG + GMP_R_SEQBAD
    lda f:ES_FV2_DIAG_LONG + FV2_D_RESYNC
    sta f:US_GMP_REP_LONG + GMP_R_RESYNC
    ora f:US_GMP_REP_LONG + GMP_R_SEQBAD
    ora f:US_GMP_REP_LONG + GMP_R_FAILS
    beq :+
    lda #GMP_P_FDATA
    jsr gmp_fail
:   .a16
    lda f:ES_FV2_DIAG_LONG + FV2_D_LATE
    clc
    adc f:ES_FV2_DIAG_LONG + FV2_D_LATEFL
    adc f:ES_FV2_DIAG_LONG + FV2_D_GUARD
    sta f:US_GMP_REP_LONG + GMP_R_LATE
    beq :+
    lda #GMP_P_FLATE
    jsr gmp_fail
:   .a16
    lda z:ES_FV2_COUNT              ; every picture of the stream went up
    cmp f:US_GMP_REP_LONG + GMP_R_FLIPS
    beq :+
    lda #GMP_P_FSTALL
    jsr gmp_fail
:   jmp mfv2_disarm

; TICK: ok — paced by VBlanks, the unit the video itself runs in
tick:
    .a16
    .i16
    inc z:US_LIVE
    lda z:US_LIVE
    cmp #GMF_SETTLE
    bcc @rts
    beq start
    ; ---- the soundtrack, by the chip's own status --------------------------
    lda z:US_HEARD
    beq @no_ear
    lda z:US_LIVE
    cmp #GMF_EAR0
    bcc @no_ear
    cmp #GMF_EAR1
    bcs @no_ear
    jsr msu1_playing
    bne @no_ear
    lda #GMP_P_FMUSIC
    jsr gmp_fail
@no_ear:
    .a16
    lda z:US_LIVE
    cmp #GMF_LIMIT
    bcs @stalled
    lda z:ES_FV2_STATE
    cmp #FV2_ST_DONE
    bne @rts
    inc z:US_HOLD                   ; the last picture, held
    lda z:US_HOLD
    cmp #GMF_HOLD
    bcs @leave
@rts:
    .a16
    rts
@stalled:
    .a16
    lda #GMP_P_FSTALL
    jsr gmp_fail
@leave:
    .a16
    sep #$20
    .a8
    SM_SWITCH "FILM", "RESULT"
    rep #$20
    .a16
    rts

; cue track 2, start the stream, then arm the band interrupt (irq.asm's order:
; timer, then NMITIMEN; post-switch scene code, never enter)
start:
    .a16
    .i16
    jsr mfv2_stop
    lda #GMP_TRACK_FILM
    jsr msu1_cue
    bcc :+
    lda #GMP_P_FTRACK
    jsr gmp_fail
    lda #0                          ; the film plays silent
    bra @play
:   .a16
    inc z:US_HEARD
    lda #MFV2_PLAY_AUDIO
@play:
    .a16
    jsr mfv2_play
    lda #FV2_V_BOTTOM
    jsr irq_arm_v
    sep #$20
    .a8
    lda #((1 << 7) | (1 << 5) | 1)  ; NMITIMEN: NMI + V-IRQ + auto-joypad
    sta a:$4200
    rep #$20
    .a16
    rts
.endscope
