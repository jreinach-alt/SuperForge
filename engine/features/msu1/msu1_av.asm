; =============================================================================
; msu1_av.asm — the msu1 occupant's A/V-sync pair: cue a track, start it later
; =============================================================================
; docs/105 §6. msu1_play selects, waits and starts in one call, so the audio
; starts whenever the track happens to come ready. A picture synchronised to
; the music needs the START on a chosen VBlank instead: msu1_cue does the
; select + AUDIO BUSY wait + missing check (main thread, blocking, bounded),
; and msu1_go is the one $2007 write, cheap enough for an NMI hook, issued on
; the instant the video's first frame is flipped up.
;
; A separate file, included by the games that use it after msu1.asm, so a
; game that composes only msu1.asm assembles byte for byte what it did.

; --- msu1_cue: select a track and wait until it can start --------------------
; CONTRACT msu1_cue
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the track number
;   out:      C = 0: the track is loaded and STOPPED, ready for msu1_go.
;             C = 1: no chip, the track file is missing, or the chip timed
;             out; A = the status byte (0 with no chip). ES_MSU_TRK = the
;             track, ES_MSU_APOLLS = the audio wait's polls
;   clobbers: A, X, Y, N, Z, C
;   assumes:  main thread; nothing playing that must keep playing (the cue
;             stops the chip first: a selected track must not start before
;             the caller's $2007)
;   tail:     rts
msu1_cue:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_cue"
    sta z:ES_MSU_TRK
    lda z:ES_MSU_ON
    bne :+
    sec                             ; no chip: A = 0, C = 1
    rts
:   sep #$20
    .a8
    stz a:$2007                     ; stop
    lda z:ES_MSU_TRK
    sta a:$2004
    lda z:ES_MSU_TRK + 1
    sta a:$2005                     ; LOADS the track: AUDIO BUSY until ready
    lda #MSU1_ST_AUDIO_BUSY
    jsr msu1_wait
    pha
    lda z:ES_MSU_POLLS
    sta z:ES_MSU_APOLLS
    stz z:ES_MSU_APOLLS + 1
    pla
    bcs @fail
    bit #MSU1_ST_MISSING            ; valid only once the load is done
    bne @fail
    rep #$20
    .a16
    clc
    rts
@fail:
    .a8
    rep #$20
    .a16
    and #255
    sec
    rts

; --- msu1_go: start the cued track NOW ----------------------------------------
; CONTRACT msu1_go
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       A = MSU1_CTL_ONCE or MSU1_CTL_LOOP
;   out:      $2007 written (no-op without the chip)
;   clobbers: A, N, Z
;   assumes:  a successful msu1_cue since the last stop; NMI-hook safe (one
;             DP read, one port write, no wait)
;   tail:     rts
msu1_go:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "msu1_go"
    pha
    lda z:ES_MSU_ON
    beq @none
    pla
    sta a:$2007                     ; play (b0), repeat (b1)
    rts
@none:
    .a8
    pla
    rts
