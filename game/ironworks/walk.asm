; =============================================================================
; walk.asm - the player on foot, and the doors
; =============================================================================
turn_max:   .word 620, 900, 1200    ; 1/65,536 of a turn a step: 102, 148, 198 degrees a second
TURN_FIRST = 220                    ; a tap turns a little

; A = the zone: its tables, its doors, the player at its start. What the player carries is kept
zone_load:
    .a16
    .i16
    sta a:US_ZONE
    .repeat 6
    asl a
    .endrepeat
.assert ZT_BYTES = 64, error, "zone_load"
    tax
    ldy #0
:   lda f:TB_ZONES, x
    sta a:US_ZT, y
    inx
    inx
    iny
    iny
    cpy #ZT_BYTES
    bcc :-
    lda a:US_ZT + ZT_RAY
    sta z:ES_FPW_RAY
    lda a:US_ZT + ZT_RAY + 2
    sta z:ES_FPW_RAY + 2
    lda a:US_ZT + ZT_WALK
    sta z:ES_FPW_WALK
    lda a:US_ZT + ZT_WALK + 2
    sta z:ES_FPW_WALK + 2
    lda #1
    sta a:US_FRESH
    ; ---- the doors ---------------------------------------------------------------
    jsr fpw_doors_shut
    ldy #0
    ldx a:US_ZT + ZT_DOORS
@door:
    .a16
    lda f:iwf_tab + DR_FLAGS, x
    and #DOOR_STAYS
    beq :+
    lda #(1 << 15)
:   ora f:iwf_tab + DR_HIGH, x
    sta a:FPW_D_FULL, y
    txa
    clc
    adc #16
    tax
    iny
    iny
    tya
    lsr a
    cmp a:US_ZT + ZT_NDOORS
    bcc @door
    ; ---- the player ----------------------------------------------------------------
    lda a:US_ZT + ZT_X
    sta z:US_PX
    sta z:FPW_X
    lda a:US_ZT + ZT_Z
    sta z:US_PZ
    sta z:FPW_Z
    lda a:US_ZT + ZT_YAW
    sta z:US_YAW
    jsr fpw_walk_at
    lda z:FPW_H
    sta z:US_PY
    clc
    adc #EYE_UP
    sta z:US_EYE
    lda #FPW_B_GROUND
    sta z:US_PBF
    stz z:US_PVY
    stz z:US_TURN
    stz z:US_FWD
    stz z:US_SIDE
    stz z:US_BOB
    stz z:US_MVX
    stz z:US_MVZ
    stz z:US_OPEN
    stz z:US_STEPS
    stz a:US_SWITCH
    stz a:US_GLOW
    stz a:US_MSGT
    jmp find_room

; the room the player is in; between two (a corner of rock) the last one stays
find_room:
    .a16
    .i16
    lda z:US_PX
    sta z:FPW_X
    lda z:US_PZ
    sta z:FPW_Z
    jsr room_at
    cmp #255
    beq :+
    sta z:US_ROOM
:   lda z:US_ROOM
    asl a
    tax
    lda f:bits, x
    tsb z:US_HERE
    rts

; FPW_X, FPW_Z -> A = the room, or 255. Clobbers X, US_T
room_at:
    .a16
    .i16
    lda z:FPW_X                     ; a cell of 32 units: x >> 10, z >> 10
    xba
    and #$00FF
    lsr a
    lsr a
    sta z:US_T
    lda z:FPW_Z
    and #(63 << 10)
    lsr a
    lsr a
    lsr a
    lsr a
    ora z:US_T
    clc
    adc a:US_ZT + ZT_ROOMS
    tax
    lda f:iwf_tab, x
    and #$00FF
    rts

; ---- a step on foot ------------------------------------------------------------------
; a speed goes half of the way to what the pad wants
.macro PACE vel, plus, minus
    .local neg, go
    lda z:US_PAD
    bit #minus
    bne neg
    and #plus
    beq go
    lda z:US_K
    bra go
neg:
    .a16
    bit #plus
    bne :+
    lda #0
    sec
    sbc z:US_K
    bra go
:   lda #0
go: .a16
    sec
    sbc z:vel
    ASR16
    clc
    adc z:vel
    cmp #$FFFF                      ; (half of -1 is -1)
    bne :+
    lda #0
:   sta z:vel
.endmacro

; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
walk_step:
    .a16
    .i16
    ; ---- turning: a tap is a little, a held button gathers speed ---------------------
    lda f:US_OPT_LONG + OPT_TURN
    asl a
    tax
    lda f:turn_max, x
    sta z:US_K
    lda z:US_PAD
    bit #JOY_LEFT
    bne @left
    bit #JOY_RIGHT
    bne @right
    stz z:US_TURN
    bra @turned
@right:
    .a16
    lda z:US_TURN
    bmi @r0
    beq @r0
    clc
    adc #150
    cmp z:US_K
    bcc @turn
    lda z:US_K
    bra @turn
@r0:
    .a16
    lda #TURN_FIRST
    bra @turn
@left:
    .a16
    lda z:US_TURN
    beq @l0
    bpl @l0
    eor #$FFFF
    inc a
    clc
    adc #150
    cmp z:US_K
    bcc :+
    lda z:US_K
:   eor #$FFFF
    inc a
    bra @turn
@l0:
    .a16
    lda #.loword(-TURN_FIRST)
@turn:
    .a16
    sta z:US_TURN
    clc
    adc z:US_YAW
    sta z:US_YAW
@turned:
    .a16
    ; ---- how fast it wants to go -----------------------------------------------------
    lda #WALK
    sta z:US_K
    lda f:US_OPT_LONG + OPT_RUN
    bne @run
    lda z:US_PAD
    and #JOY_Y
    beq :+
@run:
    .a16
    lda #RUN
    sta z:US_K
:   PACE US_FWD, JOY_UP, JOY_DOWN
    PACE US_SIDE, JOY_R, JOY_L
    lda z:US_YAW
    jsr sffx_sin
    sta z:US_S
    lda z:US_YAW
    jsr sffx_cos
    sta z:US_C
    ; ---- along the world's axes ------------------------------------------------------
    SFFX_MUL14 z:US_S, z:US_FWD
    sta z:US_T
    SFFX_MUL14 z:US_C, z:US_SIDE
    clc
    adc z:US_T
    sta z:FPW_VX
    SFFX_MUL14 z:US_S, z:US_SIDE
    sta z:US_T
    SFFX_MUL14 z:US_C, z:US_FWD
    sec
    sbc z:US_T
    sta z:FPW_VZ
    lda z:US_PVY
    sta z:FPW_VY
    lda z:US_PBF
    sta z:FPW_BF
    bit #FPW_B_GROUND
    beq :+
    lda z:US_PRESS
    and #JOY_X
    beq :+
    lda #JUMP
    sta z:FPW_VY
:   lda z:US_PX
    sta z:FPW_BX
    lda z:US_PY
    sta z:FPW_BY
    lda z:US_PZ
    sta z:FPW_BZ
    jsr walk_bodies
    jsr fpw_move
    lda z:FPW_BF
    sta z:US_PBF
    bit #FPW_B_LANDED
    beq :+
    jsr walk_landed
:   lda z:FPW_BX                    ; how far it came, for the bob and for who shoots ahead of it
    sec
    sbc z:US_PX
    sta z:US_MVX
    ABS16
    sta z:US_T
    lda z:FPW_BZ
    sec
    sbc z:US_PZ
    sta z:US_MVZ
    ABS16
    cmp z:US_T
    bcs :+
    lda z:US_T
:   sta z:US_N
    lda z:FPW_BX
    sta z:US_PX
    lda z:FPW_BY
    sta z:US_PY
    lda z:FPW_BZ
    sta z:US_PZ
    lda z:FPW_VY
    sta z:US_PVY
    jsr walk_bob
    ; ---- the eye follows the feet up a step, and does not jump ------------------------
    lda z:US_PY
    clc
    adc #EYE_UP
    sec
    sbc z:US_EYE
    beq :+
    ASR16
    clc
    adc z:US_EYE
    sta z:US_EYE
:   jmp find_room

; US_N = the way of this step. A step is heard each half turn of the phase
walk_bob:
    .a16
    .i16
    lda z:US_PBF
    lsr a
    bcc @still
    lda z:US_N
    cmp #40
    bcc @still
    ldx z:US_BOB
    asl a
    asl a
    sta z:US_T
    asl a
    asl a
    clc
    adc z:US_T                      ; x 20: a pace is 51 units
    clc
    adc z:US_BOB
    sta z:US_BOB
    txa
    eor z:US_BOB
    bpl @x
    jmp walk_foot
@still:
    .a16
    lda z:US_BOB                    ; the arms come to rest: half of the way to a whole pace
    and #$7FFF
    beq @x
    lsr a
    cmp #256
    bcs :+
    lda #0
:   sta z:US_T
    lda z:US_BOB
    and #(1 << 15)
    ora z:US_T
    sta z:US_BOB
@x: .a16
    rts

; ---- the doors ------------------------------------------------------------------------
; Each step: what stands near a door that opens by itself keeps it open.
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
doors_step:
    .a16
    .i16
    ldy #0
@door:
    .a16
    tya
    asl a
    asl a
    asl a
    clc
    adc a:US_ZT + ZT_DOORS
    tax                             ; X = its row, Y = the door x 2
    lda f:iwf_tab + DR_ROOMS, x     ; nobody in either room: it shuts by itself
    and z:US_HERE
    beq :+
    phy
    jsr door_near
    ply
:    iny
    iny
    tya
    lsr a
    cmp a:US_ZT + ZT_NDOORS
    bcc @door
    jsr fpw_doors_step
    beq :+
    SND door_shut
:   ; ---- which are not quite shut ----------------------------------------------------
    stz z:US_OPEN
    ldx #(FPW_DOORS_MAX * 2 - 2)
:   lda a:FPW_D_POS, x
    cmp #1
    rol z:US_OPEN
    dex
    dex
    bpl :-
    rts

; X = a door's row, Y = the door x 2
door_near:
    .a16
    .i16
    lda f:iwf_tab + DR_FLAGS, x
    sta z:US_N
    HALF_DIFF z:US_PX, {f:iwf_tab + DR_X, x}, z:US_DX
    HALF_DIFF z:US_PZ, {f:iwf_tab + DR_Z, x}, z:US_DZ
    lda z:US_N
    and #DOOR_ONE_WAY
    beq :+
    lda z:US_DZ                     ; once through it stays shut
    bmi :+
    cmp #(40 * UNIT / 2)
    bcs @no
:   lda z:US_DX
    ABS16
    cmp #DOOR_REACH
    bcs @no
    lda z:US_DZ
    ABS16
    cmp #DOOR_REACH
    bcs @no
    lda z:US_N
    and #DOOR_AUTO
    bne @open
    jmp door_asks
@open:
    .a16
    tyx
    jsr fpw_door_open
    bcc @out
    jmp door_sounds
@no:
    .a16
    lda a:FPW_D_STATE, y            ; a door that stands open shuts on nobody, and one that
    beq @machine                    ;   opens by itself opens for the machines too
    lda a:FPW_D_FULL, y
    bpl @ask
@out:
    .a16
    rts
@machine:
    .a16
    lda z:US_N
    and #DOOR_AUTO
    beq @out
@ask:
    .a16
    tya
    lsr a
    eor z:US_STEPS                  ; one step in two
    lsr a
    bcs @out
    lda f:iwf_tab + DR_X, x
    sta z:US_DX
    lda f:iwf_tab + DR_Z, x
    sta z:US_DZ
    jsr door_held
    bcs @open
    rts
