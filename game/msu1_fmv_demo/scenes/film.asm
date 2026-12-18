; =============================================================================
; scenes/film.asm — the film: msu1_fmv2 in its letterbox, with the soundtrack
; =============================================================================
; The whole display is the feature's (mode 3, BG1, all of CGRAM). The scene
; adds the replay: the end card holds until the soundtrack has run out, then
; FMD_HOLD frames more, then the soundtrack is
; cued again and the stream restarts from its title card. A restarts at once
; — at the next frame boundary of the stream (phase 0), so a restart never
; leaves the shown buffer half-overwritten.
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
    jmp mfv2_arm

; --- exit: one film, never left --------------------------------------------------
exit:
    .a16
    .i16
    rts

; --- start: cue the soundtrack, then start the stream from its first frame ----
; In/out: A16/I16, DB=0, main thread. The cue blocks on AUDIO BUSY (bounded);
; without the track the film plays silent.
start:
    .a16
    .i16
    stz z:US_HOLD
    stz z:US_AGAIN
    lda #FMD_TRACK
    jsr msu1_cue                ; C = 0: loaded, stopped, ready for msu1_go
    lda #0
    rol a
    eor #1                      ; A = 1 when the cue succeeded
    jsr mfv2_play
    rts

; --- tick -------------------------------------------------------------------
; In/out: A16/I16, DB=0.
tick:
    .a16
    .i16
    lda z:ES_INP_PRESS
    and #JOY_A
    beq :+
    sta z:US_AGAIN              ; a replay is requested...
:   lda z:US_AGAIN
    beq @no_a
    lda z:ES_FV2_STATE          ; ...and taken mid-stream only at a frame
    cmp #FV2_ST_RUN             ;   boundary (phase 0)
    bne @restart
    lda z:ES_FV2_PHASE
    beq @restart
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
@restart:
    .a16
    jmp start
@rts:
    .a16
    rts

.endscope
