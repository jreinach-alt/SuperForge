; =============================================================================
; fpw_ray.asm - a line through the ray grid, cell by cell enough
; =============================================================================
; docs/notes/sffx.md, section 9. The line goes in steps the caller gives; a cell in the same class
; as the last costs no row of the table.
;
; THE GAME SUPPLIES FPW_RAY_STEP, units x 32: the longest step fpw_ray_to takes along an axis.
; Less than the thinnest thing in the level is wide, or a line of sight steps over it.
FPW_RX = ES_FPW_STEP + 0
FPW_RY = ES_FPW_STEP + 2
FPW_RZ = ES_FPW_STEP + 4
FPW_RN = ES_FPW_RAY_N + 0
FPW_RC = ES_FPW_RAY_N + 2

; CONTRACT fpw_ray_go
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       FPW_X, FPW_Y, FPW_Z: from where; FPW_RX, _RY, _RZ: a step; A = how many
;   out:      C = 0: nothing in the way; FPW_X.. = the end. C = 1: something is, and
;             FPW_X.. = the last step before it
;   clobbers: A, X, Y, N, V, Z, C, ES_FPW_T, ES_FPW_IS, ES_FPW_RAY_N
;   tail:     rts
fpw_ray_go:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fpw_ray_go"
    sta z:FPW_RN
    lda #$FFFF
    sta z:FPW_RC
@step:
    .a16
    lda z:FPW_Y
    clc
    adc z:FPW_RY
    sta z:FPW_Y
    lda z:FPW_X
    clc
    adc z:FPW_RX
    sta z:FPW_X
    xba
    and #$00FF
    sta z:ES_FPW_T
    lda z:FPW_Z
    clc
    adc z:FPW_RZ
    sta z:FPW_Z
    and #(255 << 8)
    ora z:ES_FPW_T
    tay
    lda [ES_FPW_RAY], y
    and #$00FF
    beq @hit
    cmp z:FPW_RC
    beq @same
    sta z:FPW_RC
    jsr fpw_class
    bcs @hit
    lda z:FPW_FL
    bit #FPW_SLOPE
    beq @same
    lda #$FFFF                      ; a ramp: every step anew
    sta z:FPW_RC
@same:
    .a16
    lda z:FPW_Y
    sec
    sbc z:FPW_H
    bmi @hit
    lda z:FPW_TOP
    sec
    sbc z:FPW_Y
    bmi @hit
    dec z:FPW_RN
    bne @step
    clc
    rts
@hit:
    .a16
    lda z:FPW_X
    sec
    sbc z:FPW_RX
    sta z:FPW_X
    lda z:FPW_Y
    sec
    sbc z:FPW_RY
    sta z:FPW_Y
    lda z:FPW_Z
    sec
    sbc z:FPW_RZ
    sta z:FPW_Z
    sec
    rts

; CONTRACT fpw_ray_near
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       what fpw_ray_go left with C = 1
;   out:      FPW_X.. up to 3/4 of a step nearer to what was hit
;   clobbers: as fpw_ray_go, and the step
;   tail:     rts
fpw_ray_near:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fpw_ray_near"
    ldx #4
:   lda z:FPW_RX, x                 ; a quarter of the step
    cmp #(1 << 15)
    ror a
    cmp #(1 << 15)
    ror a
    sta z:FPW_RX, x
    dex
    dex
    bpl :-
    lda #3
    jmp fpw_ray_go

; CONTRACT fpw_ray_to
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       FPW_X, FPW_Y, FPW_Z: from where; FPW_RX, _RY, _RZ: to where, less than 1,024
;             units away along each axis
;   out:      as fpw_ray_go: C = 0: there is a clear line
;   clobbers: as fpw_ray_go, and the step
;   tail:     into fpw_ray_go
fpw_ray_to:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fpw_ray_to"
    lda z:FPW_RX
    sec
    sbc z:FPW_X
    sta z:FPW_RX
    lda z:FPW_RY
    sec
    sbc z:FPW_Y
    sta z:FPW_RY
    lda z:FPW_RZ
    sec
    sbc z:FPW_Z
    sta z:FPW_RZ
    ; ---- halve it until a step is FPW_RAY_STEP or less along x and z ---------------
    ldy #1
@half:
    .a16
    lda z:FPW_RX
    bpl :+
    eor #$FFFF
    inc a
:   cmp #(FPW_RAY_STEP + 1)
    bcs @more
    lda z:FPW_RZ
    bpl :+
    eor #$FFFF
    inc a
:   cmp #(FPW_RAY_STEP + 1)
    bcs @more
    tya
    jmp fpw_ray_go
@more:
    .a16
    ldx #4
:   lda z:FPW_RX, x
    cmp #(1 << 15)
    ror a
    sta z:FPW_RX, x
    dex
    dex
    bpl :-
    tya
    asl a
    tay
    bra @half
