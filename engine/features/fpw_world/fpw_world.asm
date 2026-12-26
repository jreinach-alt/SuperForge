; =============================================================================
; fpw_world.asm - what is at a place in a first-person level; its doors
; =============================================================================
; docs/notes/sffx.md, section 9. Coordinates are u16, world units x 32, so a level is 2,048
; units on a side and the high byte of a coordinate is its cell. Heights are s16 in the
; same unit.
;
; THE GAME SUPPLIES, before it includes this file:
;   fpw_classes   the class table (tools/sffx/fpw.py class_table), a long address
;   FPW_PASS      how high a door has risen, in units, when a body fits under it
;   FPW_DOOR_STEP units a step it moves
;   FPW_DOOR_STAY steps it stays open with nobody near
FPW_X   = ES_FPW_AT + 0
FPW_Y   = ES_FPW_AT + 2
FPW_Z   = ES_FPW_AT + 4
FPW_H   = ES_FPW_IS + 0
FPW_TOP = ES_FPW_IS + 2
FPW_FL  = ES_FPW_IS + 4
FPW_MV  = ES_FPW_IS + 6

FPW_SOLID   = 1 << 0                ; the classes' flags: tools/sffx/fpw.py
FPW_HURT    = 1 << 1
FPW_DOOR    = 1 << 2
FPW_EXIT    = 1 << 3
FPW_QUARTER = 1 << 4                ; a ramp: rises 1 in 4, not 1 in 2
FPW_NEG     = 1 << 5                ;   falls as the coordinate grows
FPW_AXIS_Z  = 1 << 6                ;   that coordinate is z, not x
FPW_SLOPE   = 1 << 7

FPW_DOORS_MAX = 16
FPW_D_POS   = ES_FPW_DOORS + 0      ; units it has risen
FPW_D_STATE = ES_FPW_DOORS + 32     ; FPW_SHUT...
FPW_D_TIME  = ES_FPW_DOORS + 64     ; steps until it shuts
FPW_D_FULL  = ES_FPW_DOORS + 96     ; units it rises; bit 15: it stays open
.assert ES_FPW_DOORS_SIZE = FPW_DOORS_MAX * 8, error, "fpw_world: the doors' claim"
.assert ES_FPW_DOORS < (31 << 8), error, "fpw_world: the doors must lie in low WRAM (DB = 0)"
FPW_SHUT    = 0
FPW_RISING  = 2
FPW_OPEN    = 4
FPW_FALLING = 6

; CONTRACT fpw_walk_at
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       FPW_X, FPW_Z
;   out:      C = 1: no body can stand here (rock, or a door that is not up). C = 0: FPW_H
;             the floor, FPW_TOP the ceiling, FPW_FL the flags
;   clobbers: A, X, Y, N, V, Z, C, ES_FPW_T
;   tail:     into fpw_class
fpw_walk_at:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fpw_walk_at"
    lda z:FPW_X
    xba
    and #$00FF
    sta z:ES_FPW_T
    lda z:FPW_Z
    and #(255 << 8)
    ora z:ES_FPW_T
    tay
    lda [ES_FPW_WALK], y
; CONTRACT fpw_class
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A's low byte = a class; FPW_X, FPW_Z for a ramp
;   out:      as fpw_walk_at
;   clobbers: A, X, N, V, Z, C, ES_FPW_T
;   tail:     rts
fpw_class:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fpw_class"
    and #$00FF
    asl a
    asl a
    asl a
    tax
    lda f:fpw_classes + 4, x
    sta z:FPW_FL
    lsr a                           ; FPW_SOLID
    bcs @x
    lda f:fpw_classes + 0, x
    sta z:FPW_H
    lda f:fpw_classes + 2, x
    sta z:FPW_TOP
    lda z:FPW_FL
    bit #(FPW_DOOR | FPW_SLOPE)
    bne @more
    clc
@x: .a16
    rts
@more:
    .a16
    bit #FPW_DOOR
    beq @slope
    lda f:fpw_classes + 6, x
    sta z:FPW_MV
    tax
    lda a:FPW_D_POS, x
    cmp #FPW_PASS
    bcs :+
    sec
    rts
:   clc
    rts
@slope:
    .a16
    bit #FPW_AXIS_Z
    bne :+
    lda z:FPW_X
    bra :++
:   lda z:FPW_Z
:   lsr a
    sta z:ES_FPW_T
    lda z:FPW_FL
    bit #FPW_QUARTER
    beq :+
    lsr z:ES_FPW_T
:   bit #FPW_NEG
    bne :+
    lda z:FPW_H
    clc
    adc z:ES_FPW_T
    sta z:FPW_H
    clc
    rts
:   lda z:FPW_H
    sec
    sbc z:ES_FPW_T
    sta z:FPW_H
    clc
    rts

; CONTRACT fpw_doors_shut
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      every door down; FPW_D_FULL is the game's to fill
;   clobbers: X, N, Z
;   tail:     rts
fpw_doors_shut:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fpw_doors_shut"
    ldx #(FPW_DOORS_MAX * 8 - 2)
:   stz a:ES_FPW_DOORS, x
    dex
    dex
    bpl :-
    rts

; CONTRACT fpw_door_open
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       X = the door x 2. Call it on every step something stands near it: it
;             opens a door that is shut or falling and keeps an open one open
;   out:      C = 1: it has just begun to rise
;   clobbers: A, N, Z, C
;   tail:     rts
fpw_door_open:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fpw_door_open"
    lda #FPW_DOOR_STAY
    sta a:FPW_D_TIME, x
    lda a:FPW_D_STATE, x
    cmp #FPW_RISING
    beq @no
    cmp #FPW_OPEN
    beq @no
    lda #FPW_RISING
    sta a:FPW_D_STATE, x
    sec
    rts
@no:
    .a16
    clc
    rts

; CONTRACT fpw_doors_step
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      every door one step on. A = the doors (bits) that began to fall
;   clobbers: A, X, N, Z, C, ES_FPW_T
;   tail:     rts
fpw_doors_step:                               ; TICK: ok -- a step is the game's fixed 1/30 s, not a display frame
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fpw_doors_step"
    stz z:ES_FPW_T
    ldx #(FPW_DOORS_MAX * 2 - 2)
@door:
    .a16
    asl z:ES_FPW_T
    lda a:FPW_D_STATE, x
    beq @next                       ; shut
    cmp #FPW_OPEN
    beq @open
    bcs @fall
    lda a:FPW_D_FULL, x
    and #$7FFF
    sta z:ES_FPW_T + 2
    lda a:FPW_D_POS, x
    clc
    adc #FPW_DOOR_STEP
    cmp z:ES_FPW_T + 2
    bcc :+
    lda #FPW_OPEN
    sta a:FPW_D_STATE, x
    lda z:ES_FPW_T + 2
:   sta a:FPW_D_POS, x
    bra @next
@open:
    .a16
    lda a:FPW_D_FULL, x
    bmi @next                       ; it stays
    dec a:FPW_D_TIME, x
    bpl @next
    lda #FPW_FALLING
    sta a:FPW_D_STATE, x
    inc z:ES_FPW_T
    bra @next
@fall:
    .a16
    lda a:FPW_D_POS, x
    sec
    sbc #FPW_DOOR_STEP
    bpl :+
    lda #0
:   sta a:FPW_D_POS, x
    bne @next
    stz a:FPW_D_STATE, x
@next:
    .a16
    dex
    dex
    bpl @door
    lda z:ES_FPW_T
    rts
