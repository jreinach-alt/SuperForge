; =============================================================================
; scenes/film.asm - the film: msu1_fmv2 in its letterbox, with the soundtrack
; =============================================================================
; The whole display is the feature's (mode 3, BG1, all of CGRAM). The scene
; adds the play loop around it:
;
;   * START the stream on the LL_SETTLE'th tick, then ARM the band IRQ
;     (irq.asm's sequence: timer, then NMITIMEN; MAIN's cli ran at boot).
;     Arming is post-switch scene code, never enter: a switch restores
;     NMITIMEN to NMI + joypad AFTER enter (irq.asm's header).
;   * THE LOOP: the last picture holds until the soundtrack has run out, then
;     LL_HOLD frames more, then the film starts again in place. The last
;     picture stays up until the first one replaces it: no cut to nothing.
;   * START starts it again at the stream's next frame boundary, so the shown
;     buffer is never left half-overwritten.
;   * SELECT goes to the notes scene (the player's checks), whose release
;     comes back here. EXIT adds the feature's checks to the game's totals
;     and disarms the band IRQ.
.scope film
.include "engine_state_film.inc"    ; GENERATED - this scene's map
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
    jmp mfv2_arm                    ; ...which zeroes the feature's checks

; --- exit: the checks added to the totals, then the IRQ disarmed --------------
; In/out: A16/I16, DB=0, forced blank + NMI masked (scene_mgr's switch).
.macro LL_ADD total, check
    lda f:ES_FV2_DIAG_LONG + check
    clc
    adc f:US_RPT_LONG + total
    sta f:US_RPT_LONG + total
.endmacro
exit:
    .a16
    .i16
    LL_ADD LL_R_FAILS, FV2_D_FAILS
    LL_ADD LL_R_SEQBAD, FV2_D_SEQBAD
    LL_ADD LL_R_LATEFL, FV2_D_LATEFL
    LL_ADD LL_R_RESYNC, FV2_D_RESYNC
    LL_ADD LL_R_LATE, FV2_D_LATE
    LL_ADD LL_R_FLIPS, FV2_D_FLIPS
    jmp mfv2_disarm

; --- start: cue the soundtrack, then start the stream from its first frame ----
; In/out: A16/I16, DB=0, main thread. The cue blocks on AUDIO BUSY (bounded);
; without the track the film plays silent.
start:
    .a16
    .i16
    stz z:US_HOLD
    stz z:US_AGAIN
    inc z:US_STARTS
    jsr mfv2_stop                   ; no window or re-seek while the chip is cued
    lda #LL_TRACK
    jsr msu1_cue                    ; C = 0: loaded, stopped, ready for msu1_go
    lda #0
    rol a
    eor #MFV2_PLAY_AUDIO            ; AUDIO when the cue succeeded
    jmp mfv2_play

; --- tick -------------------------------------------------------------------
; In/out: A16/I16, DB=0.
tick:
    .a16
    .i16
    lda z:US_LIVE
    cmp #LL_LIVE
    beq @running
    inc a
    sta z:US_LIVE
    cmp #LL_SETTLE
    bcc @rts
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
    lda #LL_LIVE
    sta z:US_LIVE
    rts
@running:
    .a16
    lda z:ES_INP_PRESS
    and #JOY_SELECT
    bne @to_notes
    lda z:ES_INP_PRESS
    and #JOY_START
    beq :+
    sta z:US_AGAIN                  ; asked for...
:   lda z:US_AGAIN
    beq @no_again
    jsr mfv2_at_boundary            ; ...and taken mid-stream only at a frame
    beq @restart                    ;   boundary
@no_again:
    .a16
    lda z:ES_FV2_STATE
    cmp #FV2_ST_DONE
    bne @rts
    jsr msu1_playing                ; the last picture holds while music runs
    bne @rts
    lda z:US_HOLD
    inc a
    sta z:US_HOLD
    cmp #LL_HOLD
    bcc @rts
@restart:
    .a16
    jmp start
@to_notes:
    .a16
    sep #$20
    .a8
    SM_SWITCH "FILM", "NOTES"
    rep #$20
    .a16
@rts:
    .a16
    rts

.endscope
