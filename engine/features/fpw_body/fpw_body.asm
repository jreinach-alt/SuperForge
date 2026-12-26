; =============================================================================
; fpw_body.asm - one body, one step
; =============================================================================
; docs/notes/sffx.md, section 9. The walk grid has the body's radius built in, so a body is a
; point here. The two axes are tried one after the other: what a wall stops along one it
; does not stop along the other, and that is the slide.
;
; THE GAME SUPPLIES: FPW_TALL, what a body needs over its feet; FPW_CLIMB, the step it takes
; without a jump; FPW_FALL, what falling adds a step; FPW_FALL_MAX. All in units x 32.
; A move must be shorter than two cells (16 units) a step along each axis.
FPW_BX = ES_FPW_BODY + 0
FPW_BY = ES_FPW_BODY + 2
FPW_BZ = ES_FPW_BODY + 4
FPW_VX = ES_FPW_BODY + 6
FPW_VY = ES_FPW_BODY + 8
FPW_VZ = ES_FPW_BODY + 10
FPW_BF = ES_FPW_BODY + 12

FPW_B_GROUND = 1 << 0               ; it stands (in: it stood)
FPW_B_HITX   = 1 << 1               ; a wall stopped it along x, along z
FPW_B_HITZ   = 1 << 2
FPW_B_LANDED = 1 << 3               ; it came down in this step; FPW_VY = how fast

; CONTRACT fpw_try
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       FPW_X, FPW_Z: a place; FPW_BY: the feet
;   out:      C = 0: the body can be there. C = 1: rock, a shut door, a ledge too high or a
;             ceiling too low
;   clobbers: A, X, Y, N, V, Z, C, ES_FPW_T, ES_FPW_IS
;   tail:     rts
fpw_try:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fpw_try"
    jsr fpw_walk_at
    bcs @no
    lda z:FPW_H
    sec
    sbc z:FPW_BY
    bmi @under                      ; the floor is below the feet
    cmp #(FPW_CLIMB + 1)
    bcs @no
    lda z:FPW_TOP
    sec
    sbc z:FPW_H
    cmp #FPW_TALL
    bcc @no
    clc
    rts
@under:
    .a16
    lda z:FPW_TOP
    sec
    sbc z:FPW_BY
    bmi @no
    cmp #FPW_TALL
    bcc @no
    clc
    rts
@no:
    .a16
    sec
    rts

; CONTRACT fpw_move
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       FPW_BX .. FPW_BF: the body, what it wants to move by, and whether it stood
;   out:      the body one step on, FPW_BF anew; FPW_FL, FPW_H of where it is
;   clobbers: A, X, Y, N, V, Z, C, ES_FPW_T, ES_FPW_IS, ES_FPW_AT
;   tail:     rts
fpw_move:                               ; TICK: ok -- a step is the game's fixed 1/30 s, not a display frame
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fpw_move"
    lda z:FPW_BF
    and #FPW_B_GROUND
    sta z:FPW_BF
    lda z:FPW_BZ
    sta z:FPW_Z
    lda z:FPW_VX
    beq @z
    clc
    adc z:FPW_BX
    sta z:FPW_X
    jsr fpw_try
    bcs :+
    lda z:FPW_X
    sta z:FPW_BX
    bra @z
:   lda #FPW_B_HITX
    tsb z:FPW_BF
@z: .a16
    lda z:FPW_BX
    sta z:FPW_X
    lda z:FPW_VZ
    beq @y
    clc
    adc z:FPW_BZ
    sta z:FPW_Z
    jsr fpw_try
    bcs :+
    lda z:FPW_Z
    sta z:FPW_BZ
    bra @y
:   lda #FPW_B_HITZ
    tsb z:FPW_BF
@y: .a16
    lda z:FPW_BZ
    sta z:FPW_Z
    jsr fpw_walk_at                 ; the floor under it now
    bcc :+
    rts                             ; (a door came down on it: it stays as it is)
:
    lda z:FPW_BY
    sec
    sbc z:FPW_H
    beq @stand
    bmi @up                         ; a step up: the feet are on it
    cmp #(FPW_CLIMB + 1)            ; a small way down, and it stood: it stays on the floor
    bcs @air
    lda z:FPW_BF
    lsr a                           ; FPW_B_GROUND
    bcc @air
    lda z:FPW_VY
    beq @stand
@air:
    .a16
    lda #FPW_B_GROUND
    trb z:FPW_BF
    lda z:FPW_VY
    sec
    sbc #FPW_FALL
    bpl :+
    cmp #.loword(-FPW_FALL_MAX)
    bcs :+
    lda #.loword(-FPW_FALL_MAX)
:   sta z:FPW_VY
    clc
    adc z:FPW_BY
    sta z:FPW_BY
    clc                             ; its head against the ceiling
    adc #FPW_TALL
    sec
    sbc z:FPW_TOP
    bmi :+
    beq :+
    eor #$FFFF
    sec
    adc z:FPW_BY
    sta z:FPW_BY
    lda z:FPW_VY
    bmi :+
    stz z:FPW_VY
:   lda z:FPW_BY
    sec
    sbc z:FPW_H
    beq :+
    bpl @x
:   lda z:FPW_H                     ; it came down
    sta z:FPW_BY
    lda #(FPW_B_GROUND | FPW_B_LANDED)
    tsb z:FPW_BF
@x: .a16
    rts
@up:
    .a16
    lda z:FPW_VY
    beq @stand
    bpl @air                        ; on its way up past an edge
    lda z:FPW_H
    sta z:FPW_BY
    lda #(FPW_B_GROUND | FPW_B_LANDED)
    tsb z:FPW_BF
    rts
@stand:
    .a16
    lda z:FPW_VY
    beq :+
    bpl @air                        ; the first step of a jump
:   lda z:FPW_H
    sta z:FPW_BY
    stz z:FPW_VY
    lda #FPW_B_GROUND
    tsb z:FPW_BF
    rts
