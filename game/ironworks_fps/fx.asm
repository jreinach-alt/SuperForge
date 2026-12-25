; =============================================================================
; fx.asm - what flares up, what flies, sound, a line of text
; =============================================================================
; A = an SFX:: id. A16 I16 in and out; X and Y are kept
; WIDTH-RISK: sf_sfx_queue_c is another file's, entered and left in A8
sound:
    .a16
    .i16
    sep #$20
    .a8
    jsr sf_sfx_queue_c
    rep #$20
    .a16
    rts

; A = a Song:: id: it plays from its beginning, unless it plays already
; WIDTH-RISK: Tad_LoadSongIfChanged is another file's, entered and left in A8
song_wanted:
    .a16
    .i16
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    cmp #Song::warden
    beq :+
    lda #0
    bra :++
:   lda #1
:   sta f:US_WILDER_LONG
    pla
    sep #$20
    .a8
    jsr Tad_LoadSongIfChanged
    rep #$20
    .a16
    rts

; A = an SFX:: id, X = a machine: from its side. X is kept, Y not
; WIDTH-RISK: sf_sfx_queue is another file's, entered and left in A8
sound_from:
    .a16
    .i16
    pha                             ; WIDTH-RISK: A16 push, pulled below
    HALF_DIFF {a:US_A_X, x}, z:US_PX, z:US_DX
    HALF_DIFF {a:US_A_Z, x}, z:US_PZ, z:US_DZ
    SFFX_MUL14 z:US_DZ, z:US_S
    sta z:US_T
    SFFX_MUL14 z:US_DX, z:US_C
    sec
    sbc z:US_T                      ; to the right, 16 a unit
    .repeat 6
    ASR16
    .endrepeat
    bmi :+
    cmp #44
    bcc :++
    lda #44
    bra :++
:   cmp #.loword(-44)
    bcs :+
    lda #.loword(-44)
:   clc
    adc #64
    txy
    tax
    pla
    sep #$20
    .a8
    jsr sf_sfx_queue
    rep #$20
    .a16
    tyx
    rts

; A = a line of text (IW_T_*), for two seconds
say:
    .a16
    .i16
    sta a:US_MSG
    lda #60
    sta a:US_MSGT
    rts

; A = 0..65,535, as good as chance. X and Y are kept
random:
    .a16
    .i16
    lda f:US_RND_LONG
    asl a
    bcc :+
    eor #((16 << 8) + 45)
:   clc
    adc z:US_YAW
    sta f:US_RND_LONG
    rts

; A = FXK_*, at FPW_X, FPW_Y, FPW_Z. The oldest gives way. Clobbers A, X, Y
flare:
    .a16
    .i16
    pha                             ; WIDTH-RISK: A16 push, pulled below
    ldx #0
    txy                             ; Y = the one to take
    stz z:US_T
@look:
    .a16
    lda a:US_E_KIND, x
    bmi @this
    lda a:US_E_T, x
    cmp z:US_T
    bcc :+
    sta z:US_T
    txy
:   inx
    inx
    cpx #(FX_MAX * 2)
    bcc @look
    bra @take
@this:
    .a16
    txy
@take:
    .a16
    pla
    sta a:US_E_KIND, y
    stz z:US_T
    cmp #FXK_BURST                  ; two explosions at once: the second 10 steps after the first
    bne @alone
    ldx #(FX_MAX * 2 - 2)
@burst:
    .a16
    sty z:US_K
    cpx z:US_K
    beq :+
    lda a:US_E_KIND, x
    cmp #FXK_BURST
    bne :+
    lda a:US_E_T, x
    sec
    sbc #10
    bpl :+
    cmp z:US_T
    bcs :+
    sta z:US_T
:   dex
    dex
    bpl @burst
    lda z:US_T                      ; (0, or $FFF6.. : the most negative one)
@alone:
    .a16
    lda z:US_T
    sta a:US_E_T, y
    lda z:FPW_X
    sta a:US_E_X, y
    lda z:FPW_Y
    sta a:US_E_Y, y
    lda z:FPW_Z
    sta a:US_E_Z, y
    rts

; which picture a flare shows, by its age: FX numbers of tools/gen_iwf.py; $FF: it is over
flare_shows:
    .byte IW_FX_SPARK0, IW_FX_SPARK0, IW_FX_SPARK1, IW_FX_SPARK1, IW_FX_SPARK2, IW_FX_SPARK2, $FF, $FF
    .byte $FF, $FF, $FF, $FF, $FF, $FF, $FF, $FF
    .byte IW_FX_OIL0, IW_FX_OIL0, IW_FX_OIL0, IW_FX_OIL1, IW_FX_OIL1, IW_FX_OIL1, IW_FX_OIL1, $FF
    .byte $FF, $FF, $FF, $FF, $FF, $FF, $FF, $FF
    .byte IW_FX_BURST0, IW_FX_BURST0, IW_FX_BURST1, IW_FX_BURST1, IW_FX_BURST1, IW_FX_BURST2, IW_FX_BURST2, IW_FX_BURST2
    .byte IW_FX_BURST3, IW_FX_BURST3, IW_FX_BURST3, IW_FX_BURST3, $FF, $FF, $FF, $FF

fx_clear:
    .a16
    .i16
    ldx #(FX_MAX * 2 - 2)
    lda #$FFFF
:   sta a:US_E_KIND, x
    stz a:US_E_T, x
    dex
    dex
    bpl :-
    ldx #(SHOTS_MAX * 2 - 2)
:   stz a:US_S_T, x
    dex
    dex
    bpl :-
    rts

; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
fx_step:
    .a16
    .i16
    ldx #(FX_MAX * 2 - 2)
@one:
    .a16
    lda a:US_E_KIND, x
    bmi @next
    inc a:US_E_T, x
    ldy a:US_E_T, x
    bmi @next
    clc
    adc a:US_E_T, x
    phx
    tax
    lda f:flare_shows, x
    plx
    and #$0080
    beq @next
    lda #$FFFF
    sta a:US_E_KIND, x
@next:
    .a16
    dex
    dex
    bpl @one
    rts

; ---- what flies: a riveter's bolt, the Warden's orb -------------------------------------
; from FPW_X, _Y, _Z towards FPW_RX, _RY, _RZ (a place), US_K = the most it moves a step along
; an axis. Clobbers A, X, Y
launch:
    .a16
    .i16
    ldx #(SHOTS_MAX * 2 - 2)
:   lda a:US_S_T, x
    beq @free
    dex
    dex
    bpl :-
    rts                             ; the air is full
@free:
    .a16
    lda z:FPW_X
    sta a:US_S_X, x
    lda z:FPW_Y
    sta a:US_S_Y, x
    lda z:FPW_Z
    sta a:US_S_Z, x
    HALF_DIFF z:FPW_RX, z:FPW_X, z:US_DX
    HALF_DIFF z:FPW_RZ, z:FPW_Z, z:US_DZ
    lda z:FPW_RY
    sec
    sbc z:FPW_Y
    ASR16
    sta z:US_YY
@halve:
    .a16
    lda z:US_DX
    ABS16
    cmp z:US_K
    bcs @again
    lda z:US_DZ
    ABS16
    cmp z:US_K
    bcs @again
    lda z:US_DX
    sta a:US_S_VX, x
    lda z:US_DZ
    sta a:US_S_VZ, x
    lda z:US_YY
    sta a:US_S_VY, x
    lda #110
    sta a:US_S_T, x
    rts
@again:
    .a16
    lda z:US_DX
    ASR16
    sta z:US_DX
    lda z:US_DZ
    ASR16
    sta z:US_DZ
    lda z:US_YY
    ASR16
    sta z:US_YY
    bra @halve

SHOT_NEAR = 17 * UNIT
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
shots_step:
    .a16
    .i16
    ldx #(SHOTS_MAX * 2 - 2)
@one:
    .a16
    lda a:US_S_T, x
    jeq @next
    dec a:US_S_T, x
    phx
    lda a:US_S_X, x
    sta z:FPW_X
    lda a:US_S_Y, x
    sta z:FPW_Y
    lda a:US_S_Z, x
    sta z:FPW_Z
    lda a:US_S_VX, x
    sta z:FPW_RX
    lda a:US_S_VY, x
    sta z:FPW_RY
    lda a:US_S_VZ, x
    sta z:FPW_RZ
    lda #1
    jsr fpw_ray_go
    plx
    bcs @wall
    lda z:FPW_X
    sta a:US_S_X, x
    sec
    sbc z:US_PX
    clc
    adc #SHOT_NEAR
    cmp #(2 * SHOT_NEAR)
    bcs @far
    lda z:FPW_Z
    sec
    sbc z:US_PZ
    clc
    adc #SHOT_NEAR
    cmp #(2 * SHOT_NEAR)
    bcs @far
    lda z:FPW_Y
    sec
    sbc z:US_PY
    clc
    adc #(4 * UNIT)
    cmp #(74 * UNIT)
    bcs @far
    stz a:US_S_T, x
    phx
    lda #HURT_BOLT
    ldx a:US_ZONE
    beq :+
    lda #HURT_ORB                   ; the Warden's
:   jsr player_hurt
    plx
    bra @next
@far:
    .a16
    lda z:FPW_Y
    sta a:US_S_Y, x
    lda z:FPW_Z
    sta a:US_S_Z, x
    bra @next
@wall:
    .a16
    stz a:US_S_T, x
    phx
    lda #FXK_SPARK
    jsr flare
    plx
@next:
    .a16
    dex
    dex
    jpl @one
    rts
